"""Hidden group-only ultra-fast SoundCloud + YouTube full-audio player for BanShield AI v52.

Design:
  - Search uses SoundCloud first (fast, no cookies, skips <=35s Go+ previews), YouTube fallback
  - Download races YouTube (with cookies, strict short timeout) + SoundCloud direct in parallel:
      * Prefers YouTube if it finishes fast & succeeds
      * Otherwise sends the already-downloaded SoundCloud full track immediately (~5-10s total)
  - Skips slow ffmpeg MP3 re-encoding when the downloaded audio is already native .mp3 or .m4a
  - Fixed local cover thumbnail (assets/music_cover.jpg) on every track (zero thumbnail download)
  - Ultra-clean minimal caption: = @suraakibot - 2:22 <custom emoji>
  - Single full-width green Share button ("شاركها") with custom emoji icon
  - ZERO plain emojis anywhere in messages or buttons (verified custom emoji IDs)
  - Never exposes source names to regular users; dev-only /ytcheck & real error line in private/DEV
"""

from __future__ import annotations

import asyncio
import base64
import gzip
import html
import json
import logging
import os
import re
import shutil
import sqlite3
import tempfile
import time
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import aiohttp
from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

logger = logging.getLogger("banshield_music")

music_router = Router(name="hidden_music")

_USE_CUSTOM_EMOJI = os.getenv("USE_CUSTOM_EMOJI", "1").strip().lower() not in {"0", "false", "no"}
_SUPPORTS_STYLE = "style" in getattr(InlineKeyboardButton, "model_fields", {})
_SUPPORTS_ICON = "icon_custom_emoji_id" in getattr(InlineKeyboardButton, "model_fields", {})

# Verified custom emoji IDs from the user's packs (zero plain emojis used when enabled)
_CE: dict[str, tuple[str, str]] = {
    "sparkle": ("5895583431194054511", "✨"),
    "star_gold": ("5895511022340411227", "⭐"),
    "check_blue": ("5972185809300753162", "✅"),
    "close": ("6030565019127653313", "✖️"),
    "warn": ("5355007079109115286", "⚠️"),
    "bolt_blue": ("5852800639188341430", "⚡"),
    "tg_blue": ("5895735846698487922", "✈️"),
    "tg_outline": ("5852684155380304970", "✈️"),
    "refresh": ("5355264644002885848", "🔄"),
    "dots": ("5971795547097402781", "⏳"),
    "doc": ("6032735639764476339", "📄"),
    "shield": ("5976567925778158529", "✅"),
    "ban": ("5978911852640341293", "⛔"),
}
_TG_EMOJI_RE = re.compile(r'<tg-emoji\s+emoji-id="[^"]+">(.*?)</tg-emoji>')

_COVER_PATH = Path(__file__).resolve().parent / "assets" / "music_cover.jpg"
_STATIC_COVER_BYTES: bytes | None = _COVER_PATH.read_bytes() if _COVER_PATH.exists() else None


def _ce(key: str) -> str:
    emoji_id, fallback = _CE.get(key, ("", "•"))
    if _USE_CUSTOM_EMOJI and emoji_id:
        return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'
    return fallback


def _ce_id(key: str) -> str | None:
    if not _USE_CUSTOM_EMOJI:
        return None
    item = _CE.get(key)
    return item[0] if item else None


def _strip_ce(text: str) -> str:
    return _TG_EMOJI_RE.sub(r"\1", text)


def _dev_id() -> int:
    try:
        return int(os.getenv("DEV_ID", "8336708598") or "8336708598")
    except ValueError:
        return 8336708598


def _yt_proxy() -> str:
    return os.getenv("YT_PROXY", "").strip()


def _mbtn(
    text: str,
    *,
    callback_data: str | None = None,
    switch_inline_query: str | None = None,
    url: str | None = None,
    style: str | None = None,
    icon_key: str | None = None,
) -> InlineKeyboardButton:
    kwargs: dict[str, Any] = {"text": text}
    if callback_data is not None:
        kwargs["callback_data"] = callback_data
    if switch_inline_query is not None:
        kwargs["switch_inline_query"] = switch_inline_query
    if url is not None:
        kwargs["url"] = url
    if _SUPPORTS_STYLE and style is not None:
        kwargs["style"] = style
    if _SUPPORTS_ICON and icon_key:
        eid = _ce_id(icon_key)
        if eid:
            kwargs["icon_custom_emoji_id"] = eid
    return InlineKeyboardButton(**kwargs)


def _strip_kb(kb: InlineKeyboardMarkup | None) -> InlineKeyboardMarkup | None:
    if not kb:
        return None
    rows: list[list[InlineKeyboardButton]] = []
    for row in kb.inline_keyboard:
        new_row: list[InlineKeyboardButton] = []
        for b in row:
            kw: dict[str, Any] = {"text": b.text}
            if b.callback_data is not None:
                kw["callback_data"] = b.callback_data
            if b.switch_inline_query is not None:
                kw["switch_inline_query"] = b.switch_inline_query
            new_row.append(InlineKeyboardButton(**kw))
        rows.append(new_row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _safe_reply(message: Message, text: str, reply_markup: InlineKeyboardMarkup | None = None) -> Message:
    try:
        return await message.reply(text, reply_markup=reply_markup)
    except TelegramAPIError:
        try:
            return await message.reply(text, reply_markup=_strip_kb(reply_markup))
        except TelegramAPIError:
            return await message.reply(_strip_ce(text), reply_markup=_strip_kb(reply_markup))


@dataclass
class TrackItem:
    title: str
    artist: str
    duration_sec: int
    url: str
    source: str = "soundcloud"  # "soundcloud" or "youtube"
    artwork_url: str = ""


@dataclass
class SearchSession:
    chat_id: int
    requester_id: int
    requester_name: str
    query: str
    tracks: list[TrackItem]
    created_at: float
    request_msg_id: int = 0


_sessions: dict[str, SearchSession] = {}
_SESSION_TTL = 600.0
_cover_cache: dict[tuple[int, int], tuple[str, str]] = {}  # (chat_id, msg_id) -> (title, artwork_url)
_COVER_CACHE_MAX = 500

# --- Persistent SQLite Telegram file_id cache (auto-synced via cloud_sync.py) ---
def _cache_db_path() -> Path:
    return Path(os.getenv("DB_PATH", "spam_title_bot.db"))


def _init_music_cache() -> None:
    try:
        db = _cache_db_path()
        db.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(db) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS music_cache (
                    cache_key TEXT PRIMARY KEY,
                    file_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    artist TEXT NOT NULL,
                    duration_sec INTEGER NOT NULL DEFAULT 0,
                    artwork_url TEXT NOT NULL DEFAULT '',
                    created_at INTEGER NOT NULL
                )
                """
            )
            conn.commit()
    except Exception as err:
        logger.warning("music_cache init failed: %s", err)


def _norm_cache_key(title: str, artist: str = "") -> str:
    base = re.sub(r"[^\w\u0600-\u06FF]+", " ", f"{title} {artist}".lower()).strip()
    return " ".join(base.split())[:140]


def _cache_get(key: str) -> tuple[str, str, str, int, str] | None:
    if not key:
        return None
    try:
        _init_music_cache()
        with sqlite3.connect(_cache_db_path()) as conn:
            row = conn.execute(
                "SELECT file_id, title, artist, duration_sec, artwork_url FROM music_cache WHERE cache_key = ?",
                (key,),
            ).fetchone()
            if row and row[0]:
                return str(row[0]), str(row[1]), str(row[2]), int(row[3] or 0), str(row[4] or "")
    except Exception as err:
        logger.warning("music_cache get failed: %s", err)
    return None


def _cache_put(key: str, file_id: str, title: str, artist: str, duration_sec: int, artwork_url: str) -> None:
    if not key or not file_id:
        return
    try:
        _init_music_cache()
        with sqlite3.connect(_cache_db_path()) as conn:
            conn.execute(
                """
                INSERT INTO music_cache (cache_key, file_id, title, artist, duration_sec, artwork_url, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    file_id=excluded.file_id,
                    duration_sec=excluded.duration_sec,
                    artwork_url=COALESCE(NULLIF(excluded.artwork_url, ''), music_cache.artwork_url),
                    created_at=excluded.created_at
                """,
                (key, file_id, title[:90], artist[:70], int(duration_sec or 0), artwork_url[:400], int(time.time())),
            )
            conn.commit()
    except Exception as err:
        logger.warning("music_cache put failed: %s", err)


def _cache_delete(key: str) -> None:
    try:
        with sqlite3.connect(_cache_db_path()) as conn:
            conn.execute("DELETE FROM music_cache WHERE cache_key = ?", (key,))
            conn.commit()
    except Exception:
        pass


_UNTITLED_RE = re.compile(
    r"^(?:aud[-_ ]?|ptt[-_ ]?|audio[-_ ]?|track[-_ ]?|voice[-_ ]?|record(?:ing)?[-_ ]?|video[-_ ]?|clip[-_ ]?|sound[-_ ]?|song[-_ ]?|file[-_ ]?|doc(?:ument)?[-_ ]?|telegram[-_ ]?|unknown|untitled|new[-_ ]?record)\d*(?:\.(?:mp3|m4a|ogg|wav|flac|opus))?$",
    re.IGNORECASE,
)


def _is_valid_song_title(title: str | None) -> bool:
    t = (title or "").strip()
    if len(t) < 2:
        return False
    # Strip trailing audio extension for check
    t_no_ext = re.sub(r"\.(?:mp3|m4a|ogg|wav|flac|opus)$", "", t, flags=re.IGNORECASE).strip()
    if len(t_no_ext) < 2:
        return False
    if _UNTITLED_RE.match(t_no_ext):
        return False
    # Reject pure digits / punctuation
    if not re.search(r"[a-zA-Z\u0600-\u06FF]", t_no_ext):
        return False
    return True


def _cache_search(query: str, limit: int = 5) -> list[tuple[str, str, str, int, str]]:
    """Fuzzy search music_cache by query tokens. Returns [(cache_key, file_id, title, artist, duration_sec, artwork_url)]."""
    qnorm = _norm_cache_key(query)
    if not qnorm:
        return []
    qtokens = [tok for tok in qnorm.split() if len(tok) >= 1]
    if not qtokens:
        return []
    scored: list[tuple[int, int, str, str, str, int, str]] = []
    try:
        _init_music_cache()
        with sqlite3.connect(_cache_db_path()) as conn:
            rows = conn.execute(
                "SELECT cache_key, file_id, title, artist, duration_sec, artwork_url, created_at FROM music_cache ORDER BY created_at DESC LIMIT 1500"
            ).fetchall()
        for ckey, fid, title, artist, dur, art, created in rows:
            ck = str(ckey or "")
            if not fid or not ck:
                continue
            score = 0
            if qnorm == ck:
                score = 100
            elif qnorm in ck:
                score = 80
            else:
                matched = sum(1 for tok in qtokens if tok in ck)
                if matched == len(qtokens):
                    score = 60 + matched
                elif len(qtokens) >= 2 and matched >= max(2, len(qtokens) - 1):
                    score = 35 + matched
                else:
                    continue
            scored.append((score, int(created or 0), str(fid), str(title or ""), str(artist or ""), int(dur or 0), str(art or ""), ck))
        scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
        out: list[tuple[str, str, str, int, str]] = []
        seen_fids: set[str] = set()
        seen_titles: set[str] = set()
        for item in scored:
            ck, fid, title, artist, dur, art = item[7], item[2], item[3], item[4], item[5], item[6]
            tkey = _norm_cache_key(title)
            if fid in seen_fids or (tkey and tkey in seen_titles):
                continue
            seen_fids.add(fid)
            if tkey:
                seen_titles.add(tkey)
            out.append((ck, fid, title, artist, dur, art))
            if len(out) >= limit:
                break
        return out
    except Exception as err:
        logger.warning("music_cache search failed: %s", err)
        return []


def _cache_count() -> int:
    try:
        _init_music_cache()
        with sqlite3.connect(_cache_db_path()) as conn:
            row = conn.execute("SELECT COUNT(*) FROM music_cache").fetchone()
            return int(row[0] or 0) if row else 0
    except Exception:
        return 0


# --- Free full-length Audius API fallback (no cookies, no API key) ---
_AUDIUS_API = "https://api.audius.co/v1"
_AUDIUS_APP = "BanShieldAI"


async def _search_audius(query: str, limit: int = 5) -> list[TrackItem]:
    if not query:
        return []
    params = {"query": query[:100], "app_name": _AUDIUS_APP}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as session:
            async with session.get(f"{_AUDIUS_API}/tracks/search", params=params) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json(content_type=None)
    except Exception as err:
        logger.warning("audius search failed: %s", err)
        return []
    out: list[TrackItem] = []
    for item in (data.get("data") or [])[:limit]:
        tid = str(item.get("id") or "").strip()
        if not tid:
            continue
        dur = int(item.get("duration") or 0)
        if 0 < dur <= 35:
            continue
        user = item.get("user") or {}
        art = ""
        artwork = item.get("artwork") or {}
        if isinstance(artwork, dict):
            art = str(artwork.get("1000x1000") or artwork.get("480x480") or artwork.get("150x150") or "").strip()
        out.append(
            TrackItem(
                title=str(item.get("title") or "Unknown")[:90],
                artist=str(user.get("name") or "Music")[:70],
                duration_sec=dur,
                url=f"{_AUDIUS_API}/tracks/{tid}/stream?app_name={_AUDIUS_APP}",
                source="audius",
                artwork_url=art,
            )
        )
        if len(out) >= limit:
            break
    return out


async def _try_audius_fast(direct_url: str, fallback_query: str) -> tuple[bytes, int, str, str]:
    stream_url = direct_url
    dur_hint = 0
    if not stream_url:
        found = await _search_audius(fallback_query, limit=1)
        if not found:
            return b"", 0, "", "[audius] not found"
        stream_url = found[0].url
        dur_hint = found[0].duration_sec
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as session:
            async with session.get(stream_url, allow_redirects=True) as resp:
                if resp.status != 200:
                    return b"", 0, "", f"[audius] http {resp.status}"
                raw = await resp.read()
                if 8192 < len(raw) <= 35 * 1024 * 1024:
                    return raw, dur_hint, ".mp3", ""
                return b"", 0, "", "[audius] bad size"
    except Exception as err:
        return b"", 0, "", f"[audius] {str(err)[:100]}"


# --- Free full-length Bandcamp fallback (skips paid/preview tracks automatically) ---
_BC_RESULT_RE = re.compile(
    r'<div class="heading">\s*<a[^>]+href="(https://[^"]+\.bandcamp\.com/track/[^"?#]+)[^"]*"[^>]*>(.*?)</a>',
    re.S | re.I,
)
_BC_SUBHEAD_RE = re.compile(r'<div class="subhead">\s*(.*?)\s*</div>', re.S | re.I)


async def _search_bandcamp(query: str, limit: int = 5) -> list[TrackItem]:
    if not query:
        return []
    params = {"q": query[:100], "item_type": "t"}
    headers = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/124.0 Safari/537.36"}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as session:
            async with session.get("https://bandcamp.com/search", params=params, headers=headers) as resp:
                if resp.status != 200:
                    return []
                page = await resp.text(errors="ignore")
    except Exception as err:
        logger.warning("bandcamp search failed: %s", err)
        return []

    out: list[TrackItem] = []
    seen: set[str] = set()
    for m in _BC_RESULT_RE.finditer(page):
        t_url = m.group(1).strip()
        if t_url in seen:
            continue
        seen.add(t_url)
        raw_title = html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip()
        artist = "Music"
        tail = page[m.end() : m.end() + 450]
        sm = _BC_SUBHEAD_RE.search(tail)
        if sm:
            sub = html.unescape(re.sub(r"<[^>]+>", "", sm.group(1))).strip()
            sub = re.sub(r"\s+", " ", sub)
            if " by " in sub:
                artist = sub.split(" by ", 1)[1].strip()[:70] or "Music"
        out.append(
            TrackItem(
                title=re.sub(r"\s+", " ", raw_title)[:90] or "Track",
                artist=artist,
                duration_sec=0,
                url=t_url,
                source="bandcamp",
            )
        )
        if len(out) >= limit:
            break
    return out


async def _try_bandcamp_fast(direct_url: str, fallback_query: str) -> tuple[bytes, int, str, str]:
    urls: list[str] = []
    if direct_url:
        urls.append(direct_url)
    else:
        found = await _search_bandcamp(fallback_query, limit=3)
        urls = [f.url for f in found]
    if not urls:
        return b"", 0, "", "[bandcamp] not found"
    last_err = ""
    for u in urls:
        raw, dur, ext, err = await _run_ytdlp_download(
            u, label="bc_fast", use_cookies=False, timeout_s=12,
        )
        if raw and (dur == 0 or dur > 35):
            return raw, dur, ext, ""
        last_err = "[bandcamp] paid/preview" if (raw and 0 < dur <= 35) else (err or "[bandcamp] failed")
    return b"", 0, "", last_err
_HAS_YTDLP = shutil.which("yt-dlp") is not None
_HAS_FFMPEG = shutil.which("ffmpeg") is not None
_HAS_FFPROBE = shutil.which("ffprobe") is not None
_HAS_NODE = shutil.which("node") is not None
_RUNTIME_COOKIES_PATH: str | None = None
_CACHED_BOT_TAG: str | None = None


def _resolve_cookies_file() -> str | None:
    """Resolve YouTube cookies from server env vars first, then local server files."""
    global _RUNTIME_COOKIES_PATH
    env_path = os.getenv("YT_COOKIES_FILE", "").strip()
    if env_path and Path(env_path).exists() and Path(env_path).stat().st_size > 50:
        _RUNTIME_COOKIES_PATH = env_path
        return env_path

    env_gz = os.getenv("YT_COOKIES_GZ_B64", "").strip()
    if env_gz:
        try:
            decoded = gzip.decompress(base64.b64decode(env_gz))
            tmp = Path(tempfile.gettempdir()) / "yt_cookies_runtime.txt"
            tmp.write_bytes(decoded)
            tmp.chmod(0o600)
            _RUNTIME_COOKIES_PATH = str(tmp)
            return _RUNTIME_COOKIES_PATH
        except Exception as err:
            logger.warning("Failed to decode YT_COOKIES_GZ_B64: %s", err)

    env_b64 = os.getenv("YT_COOKIES_B64", "").strip()
    if env_b64:
        try:
            decoded = base64.b64decode(env_b64)
            tmp = Path(tempfile.gettempdir()) / "yt_cookies_runtime.txt"
            tmp.write_bytes(decoded)
            tmp.chmod(0o600)
            _RUNTIME_COOKIES_PATH = str(tmp)
            return _RUNTIME_COOKIES_PATH
        except Exception as err:
            logger.warning("Failed to decode YT_COOKIES_B64: %s", err)

    env_raw = os.getenv("YT_COOKIES_RAW", "").strip()
    if env_raw:
        tmp = Path(tempfile.gettempdir()) / "yt_cookies_runtime.txt"
        tmp.write_text(env_raw + "\n", encoding="utf-8")
        tmp.chmod(0o600)
        _RUNTIME_COOKIES_PATH = str(tmp)
        return _RUNTIME_COOKIES_PATH

    for candidate in (
        Path("/data/m.youtube.com_cookies.txt"),
        Path("m.youtube.com_cookies.txt"),
        Path("cookies.txt"),
    ):
        if candidate.exists() and candidate.stat().st_size > 50:
            _RUNTIME_COOKIES_PATH = str(candidate)
            return _RUNTIME_COOKIES_PATH

    if _RUNTIME_COOKIES_PATH and Path(_RUNTIME_COOKIES_PATH).exists():
        return _RUNTIME_COOKIES_PATH
    return None


def _fmt_dur(seconds: int) -> str:
    s = max(0, int(seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{sec:02d}"
    return f"{m}:{sec:02d}"


def _esc(val: str) -> str:
    return html.escape(val or "", quote=False)


def _short_btn_label(title: str, max_len: int = 54) -> str:
    t = " ".join((title or "").split())
    return (t[: max_len - 1] + "…") if len(t) > max_len else t


def _cleanup_sessions() -> None:
    now = time.monotonic()
    stale = [k for k, v in _sessions.items() if now - v.created_at > _SESSION_TTL]
    for k in stale:
        _sessions.pop(k, None)


async def _get_bot_tag(bot: Bot) -> str:
    global _CACHED_BOT_TAG
    if _CACHED_BOT_TAG:
        return _CACHED_BOT_TAG
    try:
        me = await bot.get_me()
        _CACHED_BOT_TAG = f"@{me.username}" if me.username else "@suraakibot"
    except TelegramAPIError:
        _CACHED_BOT_TAG = "@suraakibot"
    return _CACHED_BOT_TAG


async def _probe_duration(path: Path) -> int:
    if not _HAS_FFPROBE:
        return 0
    try:
        proc = await asyncio.create_subprocess_exec(
            "ffprobe",
            "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(path),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=4)
        raw = stdout.decode("utf-8", errors="ignore").strip()
        return int(round(float(raw))) if raw else 0
    except Exception:
        return 0


async def _convert_to_mp3_if_needed(path: Path, tmp_dir: Path) -> Path:
    """Keep native .mp3/.m4a untouched for speed; only convert .opus/.webm."""
    if path.suffix.lower() in {".mp3", ".m4a"} or not _HAS_FFMPEG:
        return path
    out_mp3 = tmp_dir / "track_out.mp3"
    try:
        proc = await asyncio.create_subprocess_exec(
            "ffmpeg", "-y", "-i", str(path),
            "-vn", "-acodec", "libmp3lame", "-b:a", "128k",
            str(out_mp3),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await asyncio.wait_for(proc.communicate(), timeout=12)
        if out_mp3.exists() and out_mp3.stat().st_size > 8192:
            return out_mp3
    except Exception:
        pass
    return path


async def _search_ytdlp(prefix: str, query: str, source: str, limit: int = 5, use_cookies: bool = False) -> list[TrackItem]:
    if not _HAS_YTDLP:
        return []
    args = [
        "yt-dlp",
        "--flat-playlist",
        "--dump-json",
        "--no-warnings",
        "--quiet",
        "--force-ipv4",
        "--socket-timeout", "6",
    ]
    proxy = _yt_proxy()
    if source == "youtube" and proxy:
        args += ["--proxy", proxy]
    if use_cookies:
        cookies = _resolve_cookies_file()
        if cookies:
            args += ["--cookies", cookies]
    # Request a few extra items on SoundCloud so filtering out 30s previews still leaves 5 results
    req_limit = limit + 3 if source == "soundcloud" else limit
    args.append(f"{prefix}{req_limit}:{query}")
    try:
        proc = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=9)
    except Exception as err:
        logger.warning("%s search failed: %s", source, err)
        return []

    out: list[TrackItem] = []
    for raw_line in stdout.decode("utf-8", errors="ignore").splitlines():
        if not raw_line.strip():
            continue
        try:
            obj = json.loads(raw_line)
        except json.JSONDecodeError:
            continue
        vid = str(obj.get("id") or "")
        url = str(obj.get("webpage_url") or obj.get("url") or (f"https://www.youtube.com/watch?v={vid}" if source == "youtube" and vid else ""))
        if not url:
            continue
        dur = int(obj.get("duration") or 0)
        if source == "soundcloud" and 0 < dur <= 35:
            continue
        thumb = str(obj.get("thumbnail") or "").strip()
        if not thumb:
            thumbs = obj.get("thumbnails") or []
            if thumbs and isinstance(thumbs, list):
                thumb = str(thumbs[-1].get("url") or "").strip()
        if not thumb and source == "youtube" and vid:
            thumb = f"https://i.ytimg.com/vi/{vid}/maxresdefault.jpg"
        if source == "soundcloud" and "-large." in thumb:
            thumb = thumb.replace("-large.", "-t500x500.")
        out.append(
            TrackItem(
                title=str(obj.get("title") or "Unknown")[:90],
                artist=str(obj.get("uploader") or obj.get("channel") or "Music")[:70],
                duration_sec=dur,
                url=url,
                source=source,
                artwork_url=thumb,
            )
        )
        if len(out) >= limit:
            break
    return out


async def _run_ytdlp_download(
    target: str,
    *,
    label: str,
    use_cookies: bool = False,
    ext_arg: str | None = None,
    use_proxy: bool = False,
    timeout_s: int = 10,
) -> tuple[bytes, int, str, str]:
    tmp_dir = Path(tempfile.mkdtemp(prefix="banshield_fast_"))
    try:
        out_tpl = str(tmp_dir / "track.%(ext)s")
        args = [
            "yt-dlp",
            "--no-playlist",
            "--no-warnings",
            "--geo-bypass",
            "--force-ipv4",
            "--no-check-certificates",
            "--concurrent-fragments", "8",
            "--socket-timeout", "6",
            "--retries", "1",
            "--max-filesize", "35M",
            "-f", "bestaudio[ext=mp3]/bestaudio[ext=m4a]/bestaudio/ba/b/best",
        ]
        if "yt" in label:
            args += ["--remote-components", "ejs:github"]
        if use_proxy:
            proxy = _yt_proxy()
            if proxy:
                args += ["--proxy", proxy]
        if ext_arg:
            args += ["--extractor-args", ext_arg]
        if use_cookies:
            cookies = _resolve_cookies_file()
            if cookies:
                ck_copy = tmp_dir / "cookies_copy.txt"
                try:
                    shutil.copy2(cookies, ck_copy)
                    args += ["--cookies", str(ck_copy)]
                except OSError:
                    args += ["--cookies", cookies]
        args += ["-o", out_tpl, target]

        proc = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            _, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
        except asyncio.TimeoutError:
            proc.kill()
            return b"", 0, "", f"[{label}] timeout"

        found: Path | None = None
        for pat in ("*.mp3", "*.m4a", "*.opus", "*.webm", "*.mp4", "*.mkv"):
            matches = list(tmp_dir.glob(pat))
            if matches:
                found = matches[0]
                break
        if found and found.stat().st_size > 8192:
            final_file = await _convert_to_mp3_if_needed(found, tmp_dir)
            real_dur = await _probe_duration(final_file)
            raw = final_file.read_bytes()
            logger.info("fast audio ok (%s) size=%d dur=%ds ext=%s", label, len(raw), real_dur, final_file.suffix)
            return raw, real_dur, final_file.suffix or ".mp3", ""

        err_tail = stderr_b.decode("utf-8", errors="ignore").strip().splitlines()
        short_msg = " | ".join(err_tail[-2:])[:160] if err_tail else f"rc={proc.returncode}"
        logger.warning("fast audio fail [%s] %s", label, short_msg)
        return b"", 0, "", f"[{label}] {short_msg}"
    except Exception as err:
        return b"", 0, "", f"[{label}] {str(err)[:120]}"
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


async def _fetch_cobalt_media(url: str, want_video: bool = False) -> tuple[bytes, str]:
    """Optional Cobalt API downloader (set COBALT_API_URL on server; optional COBALT_API_KEY)."""
    api_base = os.getenv("COBALT_API_URL", "").strip().rstrip("/")
    if not api_base or not url:
        return b"", ""
    api_key = os.getenv("COBALT_API_KEY", "").strip()
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0",
    }
    if api_key:
        headers["Authorization"] = f"Api-Key {api_key}"
    payload: dict[str, Any] = {
        "url": url,
        "downloadMode": "auto" if want_video else "audio",
        "audioFormat": "mp3",
        "videoQuality": "360",
    }
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=28)) as session:
            async with session.post(f"{api_base}/", json=payload, headers=headers) as resp:
                if resp.status != 200:
                    logger.warning("cobalt status=%s", resp.status)
                    return b"", ""
                data = await resp.json(content_type=None)
            dl_url = str(data.get("url") or "").strip()
            if not dl_url:
                return b"", ""
            async with session.get(dl_url, headers={"User-Agent": "Mozilla/5.0"}) as mresp:
                if mresp.status != 200:
                    return b"", ""
                raw = await mresp.read()
                if 8192 <= len(raw) <= 49 * 1024 * 1024:
                    logger.info("cobalt %s ok size=%d", "vid" if want_video else "aud", len(raw))
                    return raw, str(data.get("filename") or "")
    except Exception as err:
        logger.warning("cobalt fetch failed: %s", err)
    return b"", ""


async def _fetch_rapidapi_yt_audio(video_id: str) -> bytes:
    """Optional RapidAPI YouTube MP3 downloader (set RAPIDAPI_KEY; optional RAPIDAPI_YT_HOST)."""
    api_key = os.getenv("RAPIDAPI_KEY", "").strip()
    if not api_key or not video_id:
        return b""
    host = os.getenv("RAPIDAPI_YT_HOST", "youtube-mp36.p.rapidapi.com").strip()
    headers = {
        "x-rapidapi-key": api_key,
        "x-rapidapi-host": host,
        "User-Agent": "Mozilla/5.0",
    }
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=28)) as session:
            async with session.get(f"https://{host}/dl", params={"id": video_id}, headers=headers) as resp:
                if resp.status != 200:
                    logger.warning("rapidapi status=%s", resp.status)
                    return b""
                data = await resp.json(content_type=None)
            dl_url = str(data.get("link") or data.get("url") or data.get("download_url") or "").strip()
            if not dl_url:
                return b""
            async with session.get(dl_url, headers={"User-Agent": "Mozilla/5.0"}) as mresp:
                if mresp.status != 200:
                    return b""
                raw = await mresp.read()
                if 8192 <= len(raw) <= 49 * 1024 * 1024:
                    logger.info("rapidapi yt audio ok size=%d", len(raw))
                    return raw
    except Exception as err:
        logger.warning("rapidapi fetch failed: %s", err)
    return b""


_INVIDIOUS_INSTANCES = (
    "https://invidious.nerdvpn.de",
    "https://yt.chocolatemoo53.com",
    "https://invidious.tiekoetter.com",
)


async def _fetch_invidious_media(video_id: str, want_video: bool = False) -> tuple[bytes, str, int, str]:
    """Try free public Invidious REST API (no cookies, no key) for YouTube audio or MP4 video."""
    if not video_id:
        return b"", "", 0, ""
    headers = {"User-Agent": "Mozilla/5.0"}
    timeout = aiohttp.ClientTimeout(total=18)
    for base in _INVIDIOUS_INSTANCES:
        try:
            api = f"{base}/api/v1/videos/{video_id}"
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(api, headers=headers) as resp:
                    if resp.status != 200:
                        continue
                    data = await resp.json(content_type=None)
                title = str(data.get("title") or "").strip()[:90]
                dur = int(data.get("lengthSeconds") or 0)
                thumbs = data.get("videoThumbnails") or []
                thumb = str(thumbs[0].get("url") or "") if thumbs else ""
                if want_video:
                    streams = [
                        s for s in (data.get("formatStreams") or [])
                        if "mp4" in str(s.get("type") or "").lower() and s.get("url")
                    ]
                    if not streams:
                        continue
                    # Prefer fast lightweight 360p/480p progressive MP4 (no HD required)
                    picked = sorted(
                        streams,
                        key=lambda s: int(str(s.get("resolution") or "0").rstrip("p") or 0),
                    )
                    best = next(
                        (s for s in picked if 360 <= int(str(s.get("resolution") or "0").rstrip("p") or 0) <= 480),
                        picked[0],
                    )
                    media_url = str(best.get("url") or "")
                else:
                    afs = [
                        s for s in (data.get("adaptiveFormats") or [])
                        if str(s.get("type") or "").lower().startswith("audio/") and s.get("url")
                    ]
                    if not afs:
                        continue
                    afs.sort(key=lambda s: int(s.get("bitrate") or 0), reverse=True)
                    media_url = str(afs[0].get("url") or "")
                if not media_url:
                    continue
                async with session.get(media_url, headers=headers) as mresp:
                    if mresp.status != 200:
                        continue
                    raw = await mresp.read()
                    if 8192 <= len(raw) <= 49 * 1024 * 1024:
                        logger.info("invidious %s ok via %s size=%d", "vid" if want_video else "aud", base, len(raw))
                        return raw, title, dur, thumb
        except Exception as err:
            logger.warning("invidious %s fail: %s", base, err)
            continue
    return b"", "", 0, ""


async def _try_youtube_fast(target_or_query: str, is_url: bool) -> tuple[bytes, int, str, str]:
    """Cobalt/RapidAPI first (if configured), then server cookies, Invidious & cookie-free fallbacks."""
    if is_url:
        c_raw, _cfn = await _fetch_cobalt_media(target_or_query, want_video=False)
        if c_raw:
            return c_raw, 0, ".mp3", ""
        vid = _yt_id_from_url(target_or_query)
        if vid:
            r_raw = await _fetch_rapidapi_yt_audio(vid)
            if r_raw:
                return r_raw, 0, ".mp3", ""
    cookies = _resolve_cookies_file()
    proxy = bool(_yt_proxy())
    target = target_or_query if is_url else f"ytsearch1:{target_or_query}"
    first_err = ""

    if cookies:
        for label, ext_arg, t_s in (
            ("yt_def_ck", None, 22),
            ("yt_tv_ck", "youtube:player_client=tv_downgraded,web", 18),
            ("yt_mweb_ck", "youtube:player_client=mweb,web_safari", 16),
        ):
            raw, dur, ext, err = await _run_ytdlp_download(
                target,
                label=label,
                use_cookies=True,
                ext_arg=ext_arg,
                use_proxy=proxy,
                timeout_s=t_s,
            )
            if raw:
                return raw, dur, ext, ""
            if not first_err and err:
                first_err = err

    if is_url:
        vid = _yt_id_from_url(target_or_query)
        if vid:
            raw, _t, dur, _th = await _fetch_invidious_media(vid, want_video=False)
            if raw:
                return raw, dur, ".mp3", ""

    for label, ext_arg, t_s in (
        ("yt_vr_nock", "youtube:player_client=android_vr", 15),
        ("yt_def_nock", None, 15),
    ):
        raw, dur, ext, err = await _run_ytdlp_download(
            target,
            label=label,
            use_cookies=False,
            ext_arg=ext_arg,
            use_proxy=proxy,
            timeout_s=t_s,
        )
        if raw:
            return raw, dur, ext, ""
        if not first_err and err:
            first_err = err
    return b"", 0, "", first_err or "[yt] failed"


async def _try_soundcloud_fast(direct_url: str, fallback_query: str) -> tuple[bytes, int, str, str]:
    """Fast native SoundCloud download; skips DRM-protected uploads and tries alternatives."""
    last_err = ""
    seen: set[str] = set()
    if direct_url:
        seen.add(direct_url)
        raw, dur, ext, err = await _run_ytdlp_download(
            direct_url, label="sc_fast", use_cookies=False, timeout_s=9,
        )
        if raw and (dur == 0 or dur > 35):
            return raw, dur, ext, ""
        last_err = "[sc_fast] preview only" if (raw and 0 < dur <= 35) else (err or "[sc_fast] failed")

    # If direct upload was DRM-protected or preview-only, quickly try alternate uploads
    if fallback_query:
        alts = await _search_ytdlp("scsearch", fallback_query, "soundcloud", limit=3, use_cookies=False)
        for cand in alts:
            if cand.url in seen:
                continue
            seen.add(cand.url)
            raw, dur, ext, err = await _run_ytdlp_download(
                cand.url, label="sc_alt", use_cookies=False, timeout_s=9,
            )
            if raw and (dur == 0 or dur > 35):
                return raw, dur, ext, ""
            if err:
                last_err = err
    return b"", 0, "", last_err or "[sc_fast] failed"


def _build_stacked_picker_kb(sid: str, tracks: list[TrackItem]) -> InlineKeyboardMarkup:
    rows = [
        [_mbtn(_short_btn_label(t.title), callback_data=f"mus:pick:{sid}:{i}")]
        for i, t in enumerate(tracks[:5])
    ]
    rows.append([_mbtn("الغاء", callback_data=f"mus:cancel:{sid}", style="danger", icon_key="close")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@music_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP, ChatType.PRIVATE}),
    F.audio,
)
async def on_harvest_titled_audio(message: Message) -> None:
    """Silently cache any titled audio sent by users (groups or private) for <1s offline hits."""
    if not message.audio:
        return
    # Harvest audio from users AND other music bots (e.g. @VoiceShazamBot), skip only our own bot
    if message.from_user and message.from_user.is_bot:
        if message.bot and message.from_user.id == message.bot.id:
            return
    title = (message.audio.title or "").strip()
    if not _is_valid_song_title(title):
        fn_raw = re.sub(r"\.(?:mp3|m4a|ogg|wav|flac|opus)$", "", (message.audio.file_name or "").strip(), flags=re.IGNORECASE)
        if not _is_valid_song_title(fn_raw):
            return
        title = fn_raw
    artist = (message.audio.performer or "").strip()
    dur = int(message.audio.duration or 0)
    ckey = _norm_cache_key(title, artist)
    if not ckey:
        return
    _cache_put(ckey, message.audio.file_id, title, artist, dur, "harvested")
    # Also ensure title-only key matches cleanly when artist differs from search query
    tkey = _norm_cache_key(title)
    if tkey and tkey != ckey:
        _cache_put(tkey, message.audio.file_id, title, artist, dur, "harvested")
    logger.info("Auto-cached titled audio: %s (%ss)", ckey[:60], dur)


_YOUTUBE_URL_RE = re.compile(r"https?://(?:www\.|m\.|music\.)?(?:youtube\.com/(?:watch\?[^\s]*v=[A-Za-z0-9_-]{11}|shorts/[A-Za-z0-9_-]{11})|youtu\.be/[A-Za-z0-9_-]{11})\S*", re.IGNORECASE)
_video_meta_cache: dict[tuple[int, int], tuple[str, str, str, str]] = {}  # (chat_id, msg_id) -> (title, artist, cover_url, source_url)
_VIDEO_META_MAX = 300


def _yt_id_from_url(url: str) -> str:
    m = re.search(r"(?:v=|youtu\.be/|shorts/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else ""


async def _fetch_tiktok_video_tikwm(url: str) -> tuple[bytes, str, str, int, str, str]:
    """Download TikTok no-watermark MP4 video via free tikwm.com API. Returns (video_bytes, title, author, dur, cover, music_url)."""
    try:
        api = f"https://www.tikwm.com/api/?url={urllib.parse.quote(url, safe='')}&hd=1"
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30)) as session:
            async with session.get(api, headers={"User-Agent": "Mozilla/5.0"}) as resp:
                if resp.status != 200:
                    return b"", "", "", 0, "", ""
                payload = await resp.json(content_type=None)
            data = payload.get("data") or {}
            vid_url = str(data.get("hdplay") or data.get("play") or "").strip()
            music_url = str(data.get("music") or "").strip()
            minfo = data.get("music_info") or {}
            title = str(data.get("title") or minfo.get("title") or "TikTok Video").strip()[:90]
            author = str(minfo.get("author") or "TikTok").strip()[:60]
            dur = int(data.get("duration") or minfo.get("duration") or 0)
            cover = str(data.get("origin_cover") or data.get("cover") or "").strip()
            if not vid_url:
                return b"", title, author, dur, cover, music_url
            async with session.get(vid_url, headers={"User-Agent": "Mozilla/5.0"}) as vresp:
                if vresp.status != 200:
                    return b"", title, author, dur, cover, music_url
                raw = await vresp.read()
                if len(raw) < 2048 or len(raw) > 49 * 1024 * 1024:
                    return b"", title, author, dur, cover, music_url
                return raw, title, author, dur, cover, music_url
    except Exception as err:
        logger.warning("tikwm video fetch failed: %s", err)
        return b"", "", "", 0, "", ""


async def _resolve_youtube_oembed(url: str) -> tuple[str, str, str]:
    """Fetch YouTube (title, author, thumbnail_url) via free public oEmbed (no cookies/bot check)."""
    try:
        api = f"https://www.youtube.com/oembed?url={urllib.parse.quote(url, safe='')}&format=json"
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as session:
            async with session.get(api, headers={"User-Agent": "Mozilla/5.0"}) as resp:
                if resp.status != 200:
                    return "", "", ""
                data = await resp.json(content_type=None)
                return (
                    str(data.get("title") or "").strip()[:100],
                    str(data.get("author_name") or "").strip()[:60],
                    str(data.get("thumbnail_url") or "").strip(),
                )
    except Exception as err:
        logger.warning("youtube oembed failed: %s", err)
        return "", "", ""


def _download_yt_video_sync(url: str) -> tuple[bytes, str, int, str, str]:
    """Download YouTube MP4 (<=720p, <=48MB) trying multiple clients & cookie modes."""
    import subprocess
    ck_src = _resolve_cookies_file()
    proxy = _yt_proxy()
    attempts: list[tuple[str, bool, str | None]] = []
    if ck_src:
        attempts.extend([
            ("vid_def_ck", True, None),
            ("vid_tv_ck", True, "youtube:player_client=tv_downgraded,web"),
            ("vid_mweb_ck", True, "youtube:player_client=mweb,web_safari"),
        ])
    attempts.extend([
        ("vid_vr_nock", False, "youtube:player_client=android_vr"),
        ("vid_def_nock", False, None),
    ])

    last_err = ""
    for label, use_ck, ext_arg in attempts:
        tmp_dir = Path(tempfile.mkdtemp(prefix="banshield_vid_"))
        try:
            out_tmpl = str(tmp_dir / "video.%(ext)s")
            cmd = [
                "yt-dlp",
                "--no-playlist",
                "--no-warnings",
                "--geo-bypass",
                "--force-ipv4",
                "--no-check-certificates",
                "--socket-timeout", "8",
                "--retries", "1",
                "--remote-components", "ejs:github",
                "-f", "b[ext=mp4][height<=480]/b[ext=mp4][height<=360]/bv*[ext=mp4][height<=480]+ba[ext=m4a]/b[ext=mp4]/b",
                "--merge-output-format", "mp4",
                "--print", "after_move:%(title)s|||%(duration)s|||%(thumbnail)s",
                "-o", out_tmpl,
            ]
            if ext_arg:
                cmd.extend(["--extractor-args", ext_arg])
            if use_ck and ck_src:
                ck_tmp = tmp_dir / "cookies.txt"
                shutil.copy2(ck_src, ck_tmp)
                cmd.extend(["--cookies", str(ck_tmp)])
            if proxy:
                cmd.extend(["--proxy", proxy])
            cmd.append(url)
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
            mp4s = list(tmp_dir.glob("*.mp4")) or list(tmp_dir.glob("video.*"))
            if mp4s:
                raw = mp4s[0].read_bytes()
                if len(raw) > 49 * 1024 * 1024:
                    return b"", "", 0, "", "too_large"
                if len(raw) >= 2048:
                    title, dur, thumb = "YouTube Video", 0, ""
                    for line in reversed((res.stdout or "").splitlines()):
                        if "|||" in line:
                            pts = line.split("|||")
                            title = (pts[0] or "YouTube Video").strip()[:90]
                            dur = int(float(pts[1])) if len(pts) > 1 and pts[1].replace(".", "", 1).isdigit() else 0
                            thumb = (pts[2] if len(pts) > 2 else "").strip()
                            break
                    logger.info("yt video ok (%s) size=%d dur=%ds", label, len(raw), dur)
                    return raw, title, dur, thumb, ""
            err_lines = (res.stderr or "").strip().splitlines()
            short_err = " | ".join(err_lines[-2:])[:180] if err_lines else f"rc={res.returncode}"
            logger.warning("yt video fail [%s] %s", label, short_err)
            last_err = short_err
        except Exception as err:
            logger.warning("yt video exc [%s] %s", label, err)
            last_err = str(err)[:120]
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
    return b"", "", 0, "", last_err


async def _handle_youtube_audio_direct(message: Message, bot: Bot, url: str) -> None:
    wait = await _safe_reply(message, f"{_ce('dots')} جاري تجهيز الصوت من الرابط...")
    yt_title, yt_author, yt_thumb = await _resolve_youtube_oembed(url)
    res = await _try_youtube_fast(url, is_url=True)
    raw, dur, ext = res[0], res[1], res[2]
    # Smart fallback when YouTube blocks cloud IP: search exact oEmbed title on SoundCloud / Audius / Bandcamp
    if not raw and yt_title:
        clean_q = re.sub(r"#\S+", "", yt_title).strip()[:90]
        if clean_q:
            raw, dur, ext, _err = await _try_soundcloud_fast("", clean_q)
            if not raw:
                raw, dur, ext, _err = await _try_audius_fast("", clean_q)
            if not raw:
                raw, dur, ext, _err = await _try_bandcamp_fast("", clean_q)
    if not raw:
        if wait:
            try:
                await wait.edit_text(f"{_ce('close')} تعذّر تحميل الصوت من رابط يوتيوب حالياً.")
            except TelegramAPIError:
                pass
        return
    vid = _yt_id_from_url(url)
    cover = yt_thumb or (f"https://i.ytimg.com/vi/{vid}/maxresdefault.jpg" if vid else "")
    display_title = (yt_title or "YouTube Audio")[:90]
    display_author = (yt_author or "SURAAKI Music")[:60]
    bot_tag = await _get_bot_tag(bot)
    thumb = BufferedInputFile(_STATIC_COVER_BYTES, filename="cover.jpg") if _STATIC_COVER_BYTES else None
    caption = f"= {bot_tag} - {_fmt_dur(dur)} {_ce('sparkle')}"
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        _mbtn("شاركها", switch_inline_query=f"يوت {display_title[:40]}", style="success", icon_key="tg_outline"),
    ]])
    try:
        sent = await bot.send_audio(
            chat_id=message.chat.id,
            audio=BufferedInputFile(raw, filename=f"track{ext}"),
            title=display_title,
            performer=display_author,
            duration=dur,
            thumbnail=thumb,
            caption=caption,
            reply_markup=kb,
            reply_to_message_id=message.message_id,
            allow_sending_without_reply=True,
        )
        if sent and cover:
            if len(_cover_cache) >= _COVER_CACHE_MAX:
                _cover_cache.pop(next(iter(_cover_cache)), None)
            _cover_cache[(message.chat.id, sent.message_id)] = (display_title, cover)
        if wait:
            try:
                await wait.delete()
            except TelegramAPIError:
                pass
    except TelegramAPIError:
        if wait:
            try:
                await wait.edit_text(f"{_ce('close')} تعذّر إرسال الملف الصوتي.")
            except TelegramAPIError:
                pass


@music_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.text.regexp(r"^\s*فيديو(?:\s+(.+))?\s*$"),
)
async def on_video_trigger(message: Message, bot: Bot) -> None:
    if not message.text:
        return
    parts = message.text.strip().split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        await _safe_reply(
            message,
            f"{_ce('sparkle')} <b>اكتب فيديو + رابط تيك توك أو يوتيوب</b>\n"
            f"{_ce('bolt_blue')} مثال ↦ <code>فيديو https://vt.tiktok.com/...</code>",
        )
        return
    url = parts[1].strip()
    tt_m = _TIKTOK_URL_RE.search(url)
    yt_m = _YOUTUBE_URL_RE.search(url)
    if not tt_m and not yt_m:
        await _safe_reply(message, f"{_ce('warn')} ابعث رابط <b>تيك توك</b> أو <b>يوتيوب</b> صحيح بعد كلمة <code>فيديو</code>.")
        return

    wait = await _safe_reply(message, f"{_ce('dots')} جاري تجهيز الفيديو...")
    raw = b""
    title, author, dur, cover, src_url = "", "", 0, "", (tt_m.group(0) if tt_m else yt_m.group(0))
    if tt_m:
        raw, title, author, dur, cover, _music_u = await _fetch_tiktok_video_tikwm(src_url)
    else:
        vid = _yt_id_from_url(src_url)
        author = "YouTube"
        yt_err = ""
        raw, _cfn = await _fetch_cobalt_media(src_url, want_video=True)
        title, dur, cover = "YouTube Video", 0, ""
        if raw:
            yt_t, yt_a, yt_th = await _resolve_youtube_oembed(src_url)
            title = yt_t or title
            author = yt_a or author
            cover = yt_th or ""
        elif _resolve_cookies_file():
            raw, title, dur, cover, yt_err = await asyncio.to_thread(_download_yt_video_sync, src_url)
            if not raw:
                raw, title, dur, cover = await _fetch_invidious_media(vid, want_video=True)
        else:
            raw, title, dur, cover = await _fetch_invidious_media(vid, want_video=True)
            if not raw:
                raw, title, dur, cover, yt_err = await asyncio.to_thread(_download_yt_video_sync, src_url)
        if not cover and vid:
            cover = f"https://i.ytimg.com/vi/{vid}/maxresdefault.jpg"
        if not raw:
            if yt_err == "too_large":
                msg_err = f"{_ce('close')} الفيديو أكبر من الحد المسموح (50MB)."
            else:
                msg_err = f"{_ce('close')} تعذّر تحميل فيديو يوتيوب حالياً (تأكد من الكوكيز في السيرفر)."
            if wait:
                try:
                    await wait.edit_text(msg_err)
                except TelegramAPIError:
                    pass
            return

    if not raw:
        if wait:
            try:
                await wait.edit_text(f"{_ce('close')} تعذّر تحميل الفيديو حالياً (قد يكون طويلاً أو أكبر من 50MB).")
            except TelegramAPIError:
                pass
        return

    bot_tag = await _get_bot_tag(bot)
    caption = f"= {bot_tag} - {_fmt_dur(dur)} {_ce('sparkle')}"
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        _mbtn("شاركها", switch_inline_query=f"فيديو {src_url[:60]}", style="success", icon_key="tg_outline"),
    ]])
    try:
        sent = await bot.send_video(
            chat_id=message.chat.id,
            video=BufferedInputFile(raw, filename="video.mp4"),
            duration=dur or None,
            supports_streaming=True,
            caption=caption,
            reply_markup=kb,
            reply_to_message_id=message.message_id,
            allow_sending_without_reply=True,
        )
        if sent:
            if len(_cover_cache) >= _COVER_CACHE_MAX:
                _cover_cache.pop(next(iter(_cover_cache)), None)
            if cover:
                _cover_cache[(message.chat.id, sent.message_id)] = (title or "غلاف", cover)
            if len(_video_meta_cache) >= _VIDEO_META_MAX:
                _video_meta_cache.pop(next(iter(_video_meta_cache)), None)
            _video_meta_cache[(message.chat.id, sent.message_id)] = (title or "Audio", author or "Music", cover, src_url)
        if wait:
            try:
                await wait.delete()
            except TelegramAPIError:
                pass
    except TelegramAPIError:
        if wait:
            try:
                await wait.edit_text(f"{_ce('close')} تعذّر إرسال الفيديو.")
            except TelegramAPIError:
                pass


@music_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.reply_to_message.video,
    F.text.regexp(r"^\s*صوت\s*$"),
)
async def on_extract_audio_reply(message: Message, bot: Bot) -> None:
    reply = message.reply_to_message
    if not reply or not reply.video:
        return
    meta = _video_meta_cache.get((message.chat.id, reply.message_id))
    title = meta[0] if meta else (reply.video.file_name or "Audio")[:80]
    artist = meta[1] if meta else "SURAAKI Music"
    cover = meta[2] if meta else ""
    src_url = meta[3] if meta else ""
    wait = await _safe_reply(message, f"{_ce('dots')} جاري استخراج الصوت من الفيديو...")

    audio_bytes = b""
    dur = int(reply.video.duration or 0)
    if src_url and _TIKTOK_URL_RE.search(src_url):
        audio_bytes, t2, a2, d2, c2 = await _fetch_tiktok_audio_tikwm(src_url)
        if audio_bytes:
            title, artist, dur, cover = t2 or title, a2 or artist, d2 or dur, c2 or cover
    if not audio_bytes:
        import subprocess
        tmp_dir = Path(tempfile.mkdtemp(prefix="banshield_aex_"))
        try:
            fi = await bot.get_file(reply.video.file_id)
            if fi.file_path:
                vid_p = tmp_dir / "in.mp4"
                out_p = tmp_dir / "out.mp3"
                await bot.download_file(fi.file_path, destination=vid_p)
                subprocess.run(
                    ["ffmpeg", "-y", "-i", str(vid_p), "-vn", "-acodec", "libmp3lame", "-q:a", "2", str(out_p)],
                    capture_output=True, timeout=45,
                )
                if out_p.exists() and out_p.stat().st_size > 1024:
                    audio_bytes = out_p.read_bytes()
        except Exception as err:
            logger.warning("extract audio failed: %s", err)
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    if not audio_bytes:
        if wait:
            try:
                await wait.edit_text(f"{_ce('close')} تعذّر استخراج الصوت من الفيديو.")
            except TelegramAPIError:
                pass
        return

    bot_tag = await _get_bot_tag(bot)
    thumb = BufferedInputFile(_STATIC_COVER_BYTES, filename="cover.jpg") if _STATIC_COVER_BYTES else None
    caption = f"= {bot_tag} - {_fmt_dur(dur)} {_ce('sparkle')}"
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        _mbtn("شاركها", switch_inline_query=f"يوت {title[:40]}", style="success", icon_key="tg_outline"),
    ]])
    try:
        sent = await bot.send_audio(
            chat_id=message.chat.id,
            audio=BufferedInputFile(audio_bytes, filename="track.mp3"),
            title=title,
            performer=artist,
            duration=dur,
            thumbnail=thumb,
            caption=caption,
            reply_markup=kb,
            reply_to_message_id=message.message_id,
            allow_sending_without_reply=True,
        )
        if sent and cover:
            if len(_cover_cache) >= _COVER_CACHE_MAX:
                _cover_cache.pop(next(iter(_cover_cache)), None)
            _cover_cache[(message.chat.id, sent.message_id)] = (title, cover)
        if wait:
            try:
                await wait.delete()
            except TelegramAPIError:
                pass
    except TelegramAPIError:
        if wait:
            try:
                await wait.edit_text(f"{_ce('close')} تعذّر إرسال الملف الصوتي.")
            except TelegramAPIError:
                pass


_SPOTIFY_URL_RE = re.compile(r"https?://(?:open\.spotify\.com/(?:intl-[a-z]{2}/)?track/[A-Za-z0-9]+|spotify\.link/[A-Za-z0-9]+)\S*", re.IGNORECASE)
_TIKTOK_URL_RE = re.compile(r"https?://(?:www\.|vm\.|vt\.|m\.)?tiktok\.com/\S+", re.IGNORECASE)


async def _resolve_spotify_oembed(url: str) -> tuple[str, str]:
    """Resolve Spotify track/short URL -> (title, thumbnail_url) using public oEmbed (no auth)."""
    try:
        target_url = url.strip()
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
            if "spotify.link" in target_url.lower():
                async with session.get(target_url, allow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}) as rdir:
                    target_url = str(rdir.url)
            api = f"https://open.spotify.com/oembed?url={urllib.parse.quote(target_url, safe='')}"
            async with session.get(api, headers={"User-Agent": "Mozilla/5.0"}) as resp:
                if resp.status != 200:
                    return "", ""
                data = await resp.json(content_type=None)
                return str(data.get("title") or "").strip(), str(data.get("thumbnail_url") or "").strip()
    except Exception as err:
        logger.warning("spotify oembed failed: %s", err)
        return "", ""


async def _fetch_tiktok_audio_tikwm(url: str) -> tuple[bytes, str, str, int, str]:
    """Download TikTok audio via free tikwm.com public JSON API (no cookies/key)."""
    try:
        api = f"https://www.tikwm.com/api/?url={urllib.parse.quote(url, safe='')}"
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
            async with session.get(api, headers={"User-Agent": "Mozilla/5.0"}) as resp:
                if resp.status != 200:
                    return b"", "", "", 0, ""
                payload = await resp.json(content_type=None)
            data = payload.get("data") or {}
            music_url = str(data.get("music") or "").strip()
            minfo = data.get("music_info") or {}
            title = str(minfo.get("title") or data.get("title") or "TikTok Audio").strip()[:90]
            author = str(minfo.get("author") or "TikTok").strip()[:60]
            dur = int(minfo.get("duration") or data.get("duration") or 0)
            cover = str(data.get("origin_cover") or data.get("cover") or "").strip()
            if not music_url:
                return b"", title, author, dur, cover
            async with session.get(music_url, headers={"User-Agent": "Mozilla/5.0"}) as aresp:
                if aresp.status != 200:
                    return b"", title, author, dur, cover
                raw = await aresp.read()
                if len(raw) < 1024:
                    return b"", title, author, dur, cover
                return raw, title, author, dur, cover
    except Exception as err:
        logger.warning("tikwm fetch failed: %s", err)
        return b"", "", "", 0, ""


async def _handle_tiktok_direct(message: Message, bot: Bot, url: str) -> None:
    wait = await _safe_reply(message, f"{_ce('dots')} جاري تجهيز الصوت من الرابط...")
    raw, title, author, dur, cover = await _fetch_tiktok_audio_tikwm(url)
    if not raw:
        if wait:
            try:
                await wait.edit_text(f"{_ce('close')} تعذّر تحميل الصوت من الرابط حالياً.")
            except TelegramAPIError:
                pass
        return
    bot_tag = await _get_bot_tag(bot)
    thumb = BufferedInputFile(_STATIC_COVER_BYTES, filename="cover.jpg") if _STATIC_COVER_BYTES else None
    caption = f"= {bot_tag} - {_fmt_dur(dur)} {_ce('sparkle')}"
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        _mbtn("شاركها", switch_inline_query=f"يوت {title[:40]}", style="success", icon_key="tg_outline"),
    ]])
    try:
        sent = await bot.send_audio(
            chat_id=message.chat.id,
            audio=BufferedInputFile(raw, filename="track.mp3"),
            title=title,
            performer=author,
            duration=dur,
            thumbnail=thumb,
            caption=caption,
            reply_markup=kb,
            reply_to_message_id=message.message_id,
            allow_sending_without_reply=True,
        )
        if sent and sent.audio:
            ck = _norm_cache_key(title, author)
            if ck:
                _cache_put(ck, sent.audio.file_id, title, author, dur, cover)
            if len(_cover_cache) >= _COVER_CACHE_MAX:
                _cover_cache.pop(next(iter(_cover_cache)), None)
            if cover:
                _cover_cache[(message.chat.id, sent.message_id)] = (title, cover)
        if wait:
            try:
                await wait.delete()
            except TelegramAPIError:
                pass
    except TelegramAPIError:
        if wait:
            try:
                await wait.edit_text(f"{_ce('close')} تعذّر إرسال الملف الصوتي.")
            except TelegramAPIError:
                pass


@music_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.text.regexp(r"^\s*(?:يوت|سبوتيفاي|سبوتي)(?:\s+(.+))?\s*$"),
)
async def on_yout_trigger(message: Message) -> None:
    if not message.from_user or not message.text:
        return
    _cleanup_sessions()
    parts = message.text.strip().split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        await _safe_reply(
            message,
            f"{_ce('sparkle')} <b>اكتب يوت واسم الأغنية</b>\n"
            f"{_ce('bolt_blue')} مثال ↦ <code>يوت على باب سيما</code>",
        )
        return

    query = parts[1].strip()[:220]
    # Direct TikTok link support via free tikwm.com API
    tt_m = _TIKTOK_URL_RE.search(query)
    if tt_m and message.bot:
        await _handle_tiktok_direct(message, message.bot, tt_m.group(0))
        return
    # Direct YouTube link support
    yt_m = _YOUTUBE_URL_RE.search(query)
    if yt_m and message.bot:
        await _handle_youtube_audio_direct(message, message.bot, yt_m.group(0))
        return
    # Direct Spotify track link support via public oEmbed -> resolves exact title + HD cover
    sp_art = ""
    sp_m = _SPOTIFY_URL_RE.search(query)
    if sp_m:
        sp_title, sp_art = await _resolve_spotify_oembed(sp_m.group(0))
        if not sp_title:
            await _safe_reply(message, f"{_ce('close')} تعذّر قراءة رابط سبوتيفاي حالياً — تأكد إنه رابط أغنية عام.")
            return
        query = sp_title[:120]
    query = query[:120]

    # Strong deduplication by normalized title AND button label so no song appears twice
    def _track_dedup_key(title: str) -> str:
        norm = re.sub(r"\s+", " ", _norm_cache_key(title)).strip()
        return norm or _short_btn_label(title).casefold().strip()

    tracks: list[TrackItem] = []
    seen_titles: set[str] = set()
    seen_labels: set[str] = set()

    def _add_unique(item: TrackItem) -> None:
        tk = _track_dedup_key(item.title)
        lk = _short_btn_label(item.title).casefold().strip()
        if (tk and tk in seen_titles) or (lk and lk in seen_labels):
            return
        if tk:
            seen_titles.add(tk)
        if lk:
            seen_labels.add(lk)
        if sp_art and (not item.artwork_url or item.artwork_url == "harvested"):
            item.artwork_url = sp_art
        tracks.append(item)

    # 0. Instant local SQLite cache search (works even if YouTube cookies/DRM fail!)
    for c_key, _fid, c_title, c_artist, c_dur, c_art in _cache_search(query, limit=5):
        _add_unique(TrackItem(
            source="cache",
            title=c_title or query,
            artist=c_artist or "",
            duration_sec=c_dur,
            url=f"cache://{c_key}",
            artwork_url=c_art,
        ))
    # Fill remaining slots from online sources only if we have fewer than 5 unique matches
    if len(tracks) < 5:
        online = await _search_ytdlp("scsearch", query, "soundcloud", limit=8, use_cookies=False)
        if not online:
            online = await _search_ytdlp("ytsearch", query, "youtube", limit=8, use_cookies=False)
        if not online:
            online = await _search_audius(query, limit=8)
        if not online:
            online = await _search_bandcamp(query, limit=8)
        for ot in online:
            _add_unique(ot)
            if len(tracks) >= 5:
                break
    if not tracks:
        await _safe_reply(message, f"{_ce('close')} ما لقيتش نتائج لـ <code>{_esc(query)}</code>.")
        return

    tracks = tracks[:5]
    sid = f"{message.chat.id}_{message.message_id}"
    _sessions[sid] = SearchSession(
        chat_id=message.chat.id,
        requester_id=message.from_user.id,
        requester_name=message.from_user.full_name,
        query=query,
        tracks=tracks,
        created_at=time.monotonic(),
        request_msg_id=message.message_id,
    )

    header = f"{_ce('sparkle')} نتائج البحث ↦ <b>{_esc(query)}</b>"
    kb = _build_stacked_picker_kb(sid, tracks)
    await _safe_reply(message, header, reply_markup=kb)


@music_router.callback_query(F.data.startswith("mus:"))
async def on_music_callback(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.message or not callback.data:
        await callback.answer()
        return
    parts = callback.data.split(":")
    action = parts[1] if len(parts) > 1 else ""

    sid = parts[2] if len(parts) > 2 else ""
    sess = _sessions.get(sid)
    if not sess:
        await callback.answer("انتهت صلاحية البحث، ابحث من جديد.", show_alert=True)
        return

    if action == "cancel":
        if callback.from_user.id != sess.requester_id:
            await callback.answer("فقط صاحب الطلب يقدر يلغي.", show_alert=True)
            return
        _sessions.pop(sid, None)
        await callback.answer("تم الإلغاء")
        try:
            await callback.message.delete()
        except TelegramAPIError:
            pass
        return

    if action == "pick":
        idx = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0
        if idx < 0 or idx >= len(sess.tracks):
            await callback.answer("اختيار غير صالح.", show_alert=True)
            return
        track = sess.tracks[idx]
        await callback.answer("جاري التحميل...")
        _sessions.pop(sid, None)

        try:
            await callback.message.edit_text(
                f"{_ce('dots')} جاري تحميل <b>{_esc(_short_btn_label(track.title, 48))}</b>..."
            )
        except TelegramAPIError:
            pass

        bot_tag = await _get_bot_tag(bot)
        ckey = track.url.removeprefix("cache://") if track.source == "cache" and track.url.startswith("cache://") else _norm_cache_key(track.title, track.artist)
        thumb = BufferedInputFile(_STATIC_COVER_BYTES, filename="cover.jpg") if _STATIC_COVER_BYTES else None

        # 0. Instant Telegram file_id cache hit (~0.2s, zero downloading!)
        cached_hit = _cache_get(ckey)
        if cached_hit:
            c_fid, c_title, c_artist, c_dur, c_art = cached_hit
            c_caption = f"= {bot_tag} - {_fmt_dur(c_dur or track.duration_sec)} {_ce('sparkle')}"
            c_kb = InlineKeyboardMarkup(inline_keyboard=[[
                _mbtn(
                    "شاركها",
                    switch_inline_query=f"يوت {c_title}",
                    style="success",
                    icon_key="tg_outline",
                ),
            ]])
            try:
                audio_payload: Any = c_fid
                if c_art == "harvested" and thumb is not None:
                    # Re-upload harvested audio ONCE with our clean SURAAKI cover so Telegram shows the right thumbnail
                    try:
                        fi = await bot.get_file(c_fid)
                        if fi.file_path:
                            buf = await bot.download_file(fi.file_path)
                            raw_b = buf.read() if buf else b""
                            if raw_b:
                                audio_payload = BufferedInputFile(raw_b, filename="track.mp3")
                    except Exception:
                        audio_payload = c_fid
                sent_cached = await bot.send_audio(
                    chat_id=sess.chat_id,
                    audio=audio_payload,
                    title=c_title,
                    performer=c_artist,
                    duration=c_dur or track.duration_sec,
                    thumbnail=thumb,
                    caption=c_caption,
                    reply_markup=c_kb,
                    reply_to_message_id=sess.request_msg_id or None,
                    allow_sending_without_reply=True,
                )
                if sent_cached and sent_cached.audio and c_art == "harvested" and isinstance(audio_payload, BufferedInputFile):
                    _cache_put(ckey, sent_cached.audio.file_id, c_title, c_artist, c_dur or track.duration_sec, "")
                try:
                    await callback.message.delete()
                except TelegramAPIError:
                    pass
                if sent_cached and ((c_art and c_art != "harvested") or track.artwork_url):
                    if len(_cover_cache) >= _COVER_CACHE_MAX:
                        _cover_cache.pop(next(iter(_cover_cache)), None)
                    _cover_cache[(sess.chat_id, sent_cached.message_id)] = (c_title, ("" if c_art == "harvested" else c_art) or track.artwork_url)
                logger.info("music cache HIT key=%s", ckey[:40])
                return
            except TelegramAPIError:
                _cache_delete(ckey)

        yt_is_url = track.source == "youtube"
        yt_target = track.url if yt_is_url else track.title
        sc_url = track.url if track.source == "soundcloud" else ""
        au_url = track.url if track.source == "audius" else ""

        audio_bytes = b""
        real_dur = 0
        ext = ".mp3"
        yt_err = ""
        sc_err = ""
        au_err = ""
        bc_err = ""

        if track.source == "bandcamp":
            bc_res = await _try_bandcamp_fast(track.url, f"{track.title} {sess.query}"[:80])
            if bc_res[0]:
                audio_bytes, real_dur, ext, _ = bc_res
            else:
                bc_err = bc_res[3]
        elif track.source == "audius":
            au_res = await _try_audius_fast(au_url, f"{track.title} {sess.query}"[:80])
            if au_res[0]:
                audio_bytes, real_dur, ext, _ = au_res
            else:
                au_err = au_res[3]
        else:
            yt_task = asyncio.create_task(_try_youtube_fast(yt_target, is_url=yt_is_url))
            sc_task = asyncio.create_task(_try_soundcloud_fast(sc_url, f"{track.title} {sess.query}"[:80]))

            yt_res = await yt_task
            if yt_res[0]:
                audio_bytes, real_dur, ext, _ = yt_res
                if not sc_task.done():
                    sc_task.cancel()
            else:
                yt_err = yt_res[3]
                sc_res = await sc_task
                if sc_res[0]:
                    audio_bytes, real_dur, ext, _ = sc_res
                else:
                    sc_err = sc_res[3]

        if not audio_bytes and track.source != "audius":
            au_res = await _try_audius_fast("", f"{track.title} {sess.query}"[:80])
            if au_res[0]:
                audio_bytes, real_dur, ext, _ = au_res
            else:
                au_err = au_res[3]

        if not audio_bytes and track.source != "bandcamp":
            bc_res = await _try_bandcamp_fast("", f"{track.title} {sess.query}"[:80])
            if bc_res[0]:
                audio_bytes, real_dur, ext, _ = bc_res
            else:
                bc_err = bc_res[3]

        if not audio_bytes:
            combined_err = f"{yt_err} || {sc_err} || {au_err} || {bc_err}".strip(" |")
            dev_note = ""
            if callback.from_user.id == _dev_id() and combined_err:
                dev_note = f"\n{_ce('doc')} <code>{_esc(combined_err[:240])}</code>"
            err_text = f"{_ce('close')} تعذّر تحميل المقطع الكامل حالياً.{dev_note}"
            try:
                await callback.message.edit_text(err_text)
            except TelegramAPIError:
                await _safe_reply(callback.message, err_text)
            return

        duration_sec = real_dur if real_dur > 0 else track.duration_sec
        safe_fn = "".join(c for c in f"{track.artist} - {track.title}" if c not in '/\\:*?"<>|')[:55].strip() or "track"
        filename = f"{safe_fn}{ext}"

        caption = f"= {bot_tag} - {_fmt_dur(duration_sec)} {_ce('sparkle')}"
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            _mbtn(
                "شاركها",
                switch_inline_query=f"يوت {track.title}",
                style="success",
                icon_key="tg_outline",
            ),
        ]])
        thumb = BufferedInputFile(_STATIC_COVER_BYTES, filename="cover.jpg") if _STATIC_COVER_BYTES else None

        try:
            await callback.message.delete()
        except TelegramAPIError:
            pass

        sent_msg = None
        try:
            sent_msg = await bot.send_audio(
                chat_id=sess.chat_id,
                audio=BufferedInputFile(audio_bytes, filename=filename),
                title=track.title,
                performer=track.artist,
                duration=duration_sec,
                thumbnail=thumb,
                caption=caption,
                reply_markup=kb,
                reply_to_message_id=sess.request_msg_id or None,
                allow_sending_without_reply=True,
            )
        except TelegramAPIError:
            try:
                sent_msg = await bot.send_audio(
                    chat_id=sess.chat_id,
                    audio=BufferedInputFile(audio_bytes, filename=filename),
                    title=track.title,
                    performer=track.artist,
                    duration=duration_sec,
                    caption=caption,
                    reply_markup=_strip_kb(kb),
                    reply_to_message_id=sess.request_msg_id or None,
                    allow_sending_without_reply=True,
                )
            except TelegramAPIError:
                sent_msg = await bot.send_audio(
                    chat_id=sess.chat_id,
                    audio=BufferedInputFile(audio_bytes, filename=filename),
                    title=track.title,
                    performer=track.artist,
                    duration=duration_sec,
                    caption=_strip_ce(caption),
                    reply_markup=_strip_kb(kb),
                    reply_to_message_id=sess.request_msg_id or None,
                    allow_sending_without_reply=True,
                )
        if sent_msg and sent_msg.audio and sent_msg.audio.file_id:
            _cache_put(ckey, sent_msg.audio.file_id, track.title, track.artist, duration_sec, track.artwork_url)
        if sent_msg and track.artwork_url:
            if len(_cover_cache) >= _COVER_CACHE_MAX:
                _cover_cache.pop(next(iter(_cover_cache)), None)
            _cover_cache[(sess.chat_id, sent_msg.message_id)] = (track.title, track.artwork_url)


_SC_SIZE_RE = re.compile(r"-(?:mini|tiny|small|badge|large|crop|t\d+x\d+)\.(jpg|jpeg|png)$", re.I)


def _expand_hd_urls(url: str) -> list[str]:
    if not url:
        return []
    urls: list[str] = []
    if "sndcdn.com" in url:
        for sz in ("original", "t1080x1080", "t500x500"):
            u = _SC_SIZE_RE.sub(f"-{sz}.\\1", url)
            if u not in urls:
                urls.append(u)
    elif "i.ytimg.com" in url:
        for q in ("maxresdefault", "sddefault", "hqdefault"):
            u = re.sub(r"/(?:maxresdefault|sddefault|hqdefault|mqdefault|default)\.jpg", f"/{q}.jpg", url)
            if u not in urls:
                urls.append(u)
    if url not in urls:
        urls.append(url)
    return urls


def _clean_cover_query(title: str, artist: str = "") -> str:
    t = re.sub(r"^(?:song|track|music|audio)\s*[:\-]\s*", "", title.strip(), flags=re.IGNORECASE)
    t = re.sub(r"\((?:ultra|super|mega)?\s*(?:slowed|sped\s*up|reverb|bass\s*boosted|8d|lyrics?|official\s*audio|official\s*video|hd|4k)[^)]*\)", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\[(?:ultra|super|mega)?\s*(?:slowed|sped\s*up|reverb|bass\s*boosted|8d|lyrics?|official\s*audio|official\s*video|hd|4k)[^\]]*\]", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s+", " ", t).strip(" -_.|")
    a = artist.strip().lstrip(".")
    if a and a.casefold() not in t.casefold() and a.lower() not in ("youtube", "tiktok", "suraaki music", "unknown"):
        return f"{a} {t}".strip()[:90]
    return t[:90]


async def _fetch_deezer_hd_cover(query: str) -> bytes | None:
    if not query:
        return None
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as session:
            async with session.get("https://api.deezer.com/search", params={"q": query[:90], "limit": "1"}) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json(content_type=None)
            items = data.get("data") or []
            if not items:
                return None
            album = items[0].get("album") or {}
            for key in ("cover_xl", "cover_big", "cover_medium"):
                cu = str(album.get(key) or "").strip()
                if cu:
                    async with session.get(cu) as ir:
                        if ir.status == 200:
                            raw = await ir.read()
                            if 8192 < len(raw) <= 8 * 1024 * 1024:
                                return raw
    except Exception as err:
        logger.warning("Deezer HD cover fetch failed: %s", err)
    return None


async def _fetch_itunes_hd_cover(query: str) -> bytes | None:
    if not query:
        return None
    params = {"term": query[:90], "media": "music", "entity": "song", "limit": "1"}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as session:
            async with session.get("https://itunes.apple.com/search", params=params) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json(content_type=None)
            results = data.get("results") or []
            if not results:
                return None
            art = str(results[0].get("artworkUrl100") or "").strip()
            if not art:
                return None
            for sz in ("1200x1200bb", "1000x1000bb", "600x600bb"):
                hd_url = art.replace("100x100bb", sz)
                async with session.get(hd_url) as ir:
                    if ir.status == 200:
                        raw = await ir.read()
                        if 8192 < len(raw) <= 8 * 1024 * 1024:
                            return raw
    except Exception as err:
        logger.warning("iTunes HD cover fetch failed: %s", err)
    return None


async def _fetch_cover_bytes(url: str) -> bytes | None:
    candidates = _expand_hd_urls(url)
    if not candidates:
        return None
    best: bytes | None = None
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
            for u in candidates:
                try:
                    async with session.get(u) as resp:
                        if resp.status == 200:
                            raw = await resp.read()
                            if 1024 < len(raw) <= 8 * 1024 * 1024:
                                if best is None or len(raw) > len(best):
                                    best = raw
                                if len(raw) >= 45_000:
                                    return raw
                except Exception:
                    continue
    except Exception as err:
        logger.warning("cover fetch failed: %s", err)
    return best


@music_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.reply_to_message,
    F.text.regexp(r"^\s*(?:ال)?غلاف\s*$"),
)
async def on_cover_reply(message: Message) -> None:
    reply = message.reply_to_message
    if not reply or not (reply.audio or reply.video):
        return
    cached = _cover_cache.get((message.chat.id, reply.message_id))
    default_t = (reply.audio.title if reply.audio else (reply.video.file_name if reply.video else "")) or ""
    title = (cached[0] if cached else "") or default_t.strip()
    art_url = cached[1] if cached else ""

    artist_hint = (reply.audio.performer or "").strip() if reply.audio else ""
    title_l = title.casefold().strip()
    is_orig_sound = bool(
        re.match(
            r"^(?:original\s+sound|son\s+original|originalton|som\s+original|suara\s+asli|الصوت\s+الأصلي)",
            title_l,
        )
    )
    img_bytes: bytes | None = None
    q_full = _clean_cover_query(title, artist_hint) if title else ""
    q_title = _clean_cover_query(title, "") if title else ""
    # 1. Official HD 1200x1200 album cover (iTunes: artist+title, then title-only)
    if title and not is_orig_sound:
        if q_full:
            img_bytes = await _fetch_itunes_hd_cover(q_full)
        if not img_bytes and q_title and q_title != q_full:
            img_bytes = await _fetch_itunes_hd_cover(q_title)

    # 2. Official HD 1000x1000 album cover (Deezer — great for phonk & remixes!)
    if not img_bytes and title and not is_orig_sound:
        if q_full:
            img_bytes = await _fetch_deezer_hd_cover(q_full)
        if not img_bytes and q_title and q_title != q_full:
            img_bytes = await _fetch_deezer_hd_cover(q_title)

    # 3. SoundCloud / YouTube artwork search
    if not img_bytes and title and not is_orig_sound:
        q = q_full or q_title or title[:90]
        found = await _search_ytdlp("scsearch", q, "soundcloud", limit=1, use_cookies=False)
        if not found:
            found = await _search_ytdlp("ytsearch", q, "youtube", limit=1, use_cookies=False)
        if found and found[0].artwork_url:
            img_bytes = await _fetch_cover_bytes(found[0].artwork_url)

    # 4. Last-resort fallback to source artwork (video cover / Spotify / YT — never TikTok sound avatar)
    if not img_bytes and art_url and art_url != "harvested":
        img_bytes = await _fetch_cover_bytes(art_url)

    if not img_bytes:
        await _safe_reply(message, f"{_ce('close')} ما لقيتش الغلاف الأصلي متاع الأغنية هذي.")
        return

    caption = f"{_ce('sparkle')} غلاف <b>\u2068{_esc(title or 'الأغنية')}\u2069</b>"
    photo = BufferedInputFile(img_bytes, filename="original_cover.jpg")
    try:
        await message.reply_photo(photo=photo, caption=caption)
    except TelegramAPIError:
        await message.reply_photo(photo=photo, caption=_strip_ce(caption))




async def _fetch_track_info(query: str) -> dict[str, str]:
    """Fetch free, no-cookies track metadata from iTunes Search API, then Deezer API."""
    if not query:
        return {}
    # 1. iTunes Search API (free, no key, no cookies)
    try:
        params = {"term": query[:90], "media": "music", "entity": "song", "limit": "1"}
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as session:
            async with session.get("https://itunes.apple.com/search", params=params) as resp:
                if resp.status == 200:
                    data = await resp.json(content_type=None)
                    res = (data.get("results") or [])
                    if res:
                        r = res[0]
                        art = str(r.get("artworkUrl100") or "").replace("100x100bb", "1000x1000bb")
                        rel = str(r.get("releaseDate") or "")[:10]
                        ms = int(r.get("trackTimeMillis") or 0)
                        return {
                            "title": str(r.get("trackName") or ""),
                            "artist": str(r.get("artistName") or ""),
                            "album": str(r.get("collectionName") or ""),
                            "genre": str(r.get("primaryGenreName") or ""),
                            "release": rel,
                            "duration": _fmt_dur(ms // 1000) if ms else "",
                            "link": str(r.get("trackViewUrl") or ""),
                            "cover": art,
                            "source": "Apple Music",
                        }
    except Exception as err:
        logger.warning("iTunes info lookup failed: %s", err)
    # 2. Deezer Search API (free, no key, no cookies)
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as session:
            async with session.get("https://api.deezer.com/search", params={"q": query[:90], "limit": "1"}) as resp:
                if resp.status == 200:
                    data = await resp.json(content_type=None)
                    items = data.get("data") or []
                    if items:
                        it = items[0]
                        album = it.get("album") or {}
                        artist = it.get("artist") or {}
                        dur = int(it.get("duration") or 0)
                        return {
                            "title": str(it.get("title") or ""),
                            "artist": str(artist.get("name") or ""),
                            "album": str(album.get("title") or ""),
                            "genre": "",
                            "release": "",
                            "duration": _fmt_dur(dur) if dur else "",
                            "link": str(it.get("link") or ""),
                            "cover": str(album.get("cover_xl") or album.get("cover_big") or ""),
                            "source": "Deezer",
                        }
    except Exception as err:
        logger.warning("Deezer info lookup failed: %s", err)
    return {}


@music_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP, ChatType.PRIVATE}),
    F.reply_to_message,
    F.text.regexp(r"^\s*(?:ال)?تعريف\s*$"),
)
async def on_track_info_reply(message: Message) -> None:
    reply = message.reply_to_message
    if not reply or not (reply.audio or reply.video):
        return
    cached = _cover_cache.get((message.chat.id, reply.message_id))
    default_t = (reply.audio.title if reply.audio else (reply.video.file_name if reply.video else "")) or ""
    title = (cached[0] if cached else "") or default_t.strip()
    artist = (reply.audio.performer or "").strip() if reply.audio else ""
    q_full = _clean_cover_query(title, artist) if title else ""
    q_title = _clean_cover_query(title, "") if title else ""
    if not q_full and not q_title:
        await _safe_reply(message, f"{_ce('close')} ما لقيتش اسم أغنية في الملف هذا باش نبحث عليه.")
        return

    info = await _fetch_track_info(q_full or q_title)
    if not info and q_title and q_title != q_full:
        info = await _fetch_track_info(q_title)
    if not info:
        await _safe_reply(message, f"{_ce('close')} ما لقيتش معلومات متاع <code>{_esc(q_title or title)}</code> حالياً.")
        return

    lines = [
        f"{_ce('sparkle')} <b>معلومات الأغنية</b>",
        f"<blockquote>",
        f"{_ce('bolt_blue')} الأغنية ↦ <b>{_esc(info['title'])}</b>",
    ]
    if info.get("artist"):
        lines.append(f"{_ce('bolt_blue')} الفنان ↦ <b>{_esc(info['artist'])}</b>")
    if info.get("album"):
        lines.append(f"{_ce('bolt_blue')} الألبوم ↦ {_esc(info['album'])}")
    if info.get("genre"):
        lines.append(f"{_ce('bolt_blue')} النوع ↦ {_esc(info['genre'])}")
    if info.get("release"):
        lines.append(f"{_ce('bolt_blue')} الإصدار ↦ <code>{_esc(info['release'])}</code>")
    if info.get("duration"):
        lines.append(f"{_ce('bolt_blue')} المدة ↦ <code>{_esc(info['duration'])}</code>")
    lines.append("</blockquote>")
    kb = None
    if info.get("link"):
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            _mbtn(f"استمع على {info.get('source') or 'المصدر'}", url=info["link"], style="success", icon_key="tg_outline"),
        ]])
    caption = "\n".join(lines)
    cover_bytes = await _fetch_cover_bytes(info.get("cover") or "")
    if cover_bytes:
        photo = BufferedInputFile(cover_bytes, filename="track_info.jpg")
        try:
            await message.reply_photo(photo=photo, caption=caption, reply_markup=kb)
            return
        except TelegramAPIError:
            try:
                await message.reply_photo(photo=photo, caption=_strip_ce(caption), reply_markup=_strip_kb(kb))
                return
            except TelegramAPIError:
                pass
    await _safe_reply(message, caption, reply_markup=kb)


@music_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP, ChatType.PRIVATE}),
    F.text.regexp(r"^\s*[أا]وامر\s+(?:ال)?ميوزك\s*$"),
)
async def on_music_help(message: Message) -> None:
    text = (
        f"{_ce('sparkle')} <b>أوامر الميوزك للجميع</b>\n"
        f"<blockquote>"
        f"{_ce('bolt_blue')} <code>يوت اسم الأغنية</code>\n"
        f"بحث فوري مع قائمة اختيار بدون تكرار\n\n"
        f"{_ce('bolt_blue')} <code>يوت رابط تيك توك</code>\n"
        f"تحميل الصوت مباشرة من تيك توك\n\n"
        f"{_ce('bolt_blue')} <code>يوت رابط سبوتيفاي</code>\n"
        f"أو <code>سبوتيفاي رابط</code> — يجيب الأغنية وغلافها\n\n"
        f"{_ce('bolt_blue')} <code>يوت رابط يوتيوب</code>\n"
        f"تحميل الصوت من رابط يوتيوب (أو بديله تلقائياً)\n\n"
        f"{_ce('bolt_blue')} <code>فيديو رابط تيك توك / يوتيوب</code>\n"
        f"تحميل الفيديو HD بدون علامة مائية\n\n"
        f"{_ce('bolt_blue')} رد بـ <code>غلاف</code> على أي صوت أو فيديو\n"
        f"يرسل لك صورة الغلاف الأصلية بجودة عالية\n\n"
        f"{_ce('bolt_blue')} رد بـ <code>تعريف</code> على أي صوت أو فيديو\n"
        f"يعرض معلومات الأغنية كاملة (فنان، ألبوم، سنة، نوع)\n\n"
        f"{_ce('bolt_blue')} رد بـ <code>صوت</code> على أي فيديو\n"
        f"يستخرج الصوت MP3 من الفيديو مباشرة\n\n"
        f"{_ce('bolt_blue')} أرسل أي ملف صوتي بعنوانه\n"
        f"يُحفظ تلقائياً في الكاش للبحث السريع"
        f"</blockquote>"
    )
    await _safe_reply(message, text)


@music_router.message(F.chat.type == ChatType.PRIVATE, F.text.regexp(r"^/ytcheck\b"))
async def cmd_ytcheck(message: Message) -> None:
    if not message.from_user or message.from_user.id != _dev_id():
        return
    yt_ver = "missing"
    if _HAS_YTDLP:
        try:
            p = await asyncio.create_subprocess_exec(
                "yt-dlp", "--version",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            out, _ = await asyncio.wait_for(p.communicate(), timeout=5)
            yt_ver = out.decode("utf-8", errors="ignore").strip() or "unknown"
        except Exception:
            yt_ver = "error"
    cookies = _resolve_cookies_file()
    ck_info = f"{Path(cookies).stat().st_size} bytes" if cookies and Path(cookies).exists() else "none"
    cover_info = f"{len(_STATIC_COVER_BYTES)} bytes" if _STATIC_COVER_BYTES else "missing"
    proxy_set = bool(_yt_proxy())
    text = (
        f"{_ce('sparkle')} <b>فحص مشغّل الصوت (v52)</b>\n"
        f"{_ce('bolt_blue')} yt-dlp: <code>{_esc(yt_ver)}</code> | proxy: <code>{proxy_set}</code>\n"
        f"{_ce('check_blue' if _HAS_FFMPEG else 'close')} ffmpeg: <code>{_HAS_FFMPEG}</code> | deno/ejs: <code>auto</code>\n"
        f"{_ce('doc')} cookies: <code>{_esc(ck_info)}</code>\n"
        f"{_ce('shield')} cache: <code>{_cache_count()}</code> | Audius: <code>ON</code> | Bandcamp: <code>ON</code> | cover: <code>{_esc(cover_info)}</code>"
    )
    await _safe_reply(message, text)


@music_router.message(F.chat.type == ChatType.PRIVATE, F.text.regexp(r"^/setcookies\b"))
async def cmd_setcookies(message: Message, bot: Bot) -> None:
    if not message.from_user or message.from_user.id != _dev_id():
        return
    await _safe_reply(
        message,
        f"{_ce('bolt_blue')} <b>الكوكيز تُضاف من السيرفر فقط</b>\n"
        f"<blockquote>"
        f"استعمل متغير بيئة على <code>blitz.cloud</code>:\n"
        f"<code>YT_COOKIES_GZ_B64</code> أو <code>YT_COOKIES_B64</code>\n"
        f"أو ارفع ملف <code>cookies.txt</code> داخل السيرفر."
        f"</blockquote>\n"
        f"{_ce('sparkle')} للتحقق من الحالة اكتب <code>/ytcheck</code>.",
    )
