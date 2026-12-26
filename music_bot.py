"""Hidden group-only ultra-fast SoundCloud + YouTube full-audio player for BanShield AI v68.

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

from i18n import get_group_lang as _i18n_glang, get_user_lang as _i18n_ulang, t as _it
logger = logging.getLogger("banshield_music")

def _mlang(message_or_chat_id) -> str:
    if isinstance(message_or_chat_id, int):
        return _i18n_glang(message_or_chat_id) if message_or_chat_id < 0 else _i18n_ulang(message_or_chat_id)
    try:
        if message_or_chat_id.chat.type == ChatType.PRIVATE:
            return _i18n_ulang(message_or_chat_id.from_user.id if message_or_chat_id.from_user else message_or_chat_id.chat.id)
        return _i18n_glang(message_or_chat_id.chat.id)
    except Exception:
        return 'ar'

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
    # --- v65 verified custom emoji pack additions ---
    "music_note": ("6327710458895672399", "🎵"),
    "disco": ("6325391150786027177", "🪩"),
    "loading": ("6325539120999309751", "⏳"),
    "loading_dots": ("6125398373764702844", "⏳"),
    "download": ("6325435393244142578", "⬇️"),
    "download_blue": ("6325595067243306897", "⬇️"),
    "play": ("6327879139441253825", "▶️"),
    "link_badge": ("6167719113188714701", "🔗"),
    "link_gold": ("6327793304519843123", "🔗"),
    "close_red": ("6321348899365727450", "✖️"),
    "close_x": ("6244329205056675423", "✖️"),
    "check_green": ("6321148968638095775", "✅"),
    "check_gold": ("6328037439050884026", "✅"),
    "verified_blue": ("6165792588428222871", "✅"),
    "tg_send": ("6167893527515637413", "✈️"),
    "share_green": ("6134069796771211426", "↗️"),
    "share_blue": ("6325493285108324901", "↗️"),
    "fire": ("6125283968720839738", "🔥"),
    "fire_hot": ("6325480498990685241", "🔥"),
    "crown": ("6145470813228245968", "👑"),
    "vip_gold": ("6167744191502753249", "⭐"),
    "fireworks": ("6325489939328802332", "🎆"),
    "diamond": ("6244556928517678768", "💎"),
    "globe": ("6244724019925362233", "🌐"),
    "gear": ("6328071176018991795", "⚙️"),
    "trash": ("6244594393517399739", "🗑️"),
    "pin": ("6325368567847984160", "📌"),
    "bell": ("6145697231019189471", "🔔"),
    "stop": ("6325514936038465701", "🛑"),
    "wave_green": ("6321136212585226869", "🟢"),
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
import importlib.util as _ilu, sys as _sys
_YTDLP_CMD: list[str] = ["yt-dlp"] if shutil.which("yt-dlp") else ([_sys.executable, "-m", "yt_dlp"] if _ilu.find_spec("yt_dlp") else [])
_HAS_YTDLP = bool(_YTDLP_CMD)
_HAS_FFMPEG = shutil.which("ffmpeg") is not None
_HAS_FFPROBE = shutil.which("ffprobe") is not None
_HAS_NODE = shutil.which("node") is not None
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


_CACHED_BOT_TAG = ""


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
        *_YTDLP_CMD,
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
        alts = await _search_ytdlp("scsearch", fallback_query, "soundcloud", limit=2, use_cookies=False)
        tried = 0
        for cand in alts:
            if cand.url in seen or tried >= 1:
                continue
            seen.add(cand.url)
            tried += 1
            raw, dur, ext, err = await _run_ytdlp_download(
                cand.url, label="sc_alt", use_cookies=False, timeout_s=10,
            )
            if raw and (dur == 0 or dur > 35):
                return raw, dur, ext, ""
            if err:
                last_err = err
    return b"", 0, "", last_err or "[sc_fast] failed"


def _build_stacked_picker_kb(sid: str, tracks: list[TrackItem]) -> InlineKeyboardMarkup:
    styles = ("primary", "success", "primary", "success", "primary")
    rows = [
        [
            _mbtn(
                _short_btn_label(t.title),
                callback_data=f"mus:pick:{sid}:{i}",
                style=styles[i % len(styles)],
                icon_key="music_note",
            )
        ]
        for i, t in enumerate(tracks[:5])
    ]
    rows.append([_mbtn(_it("cancel_btn", _mlang(int(sid.split("_", 1)[0]) if "_" in sid and sid.split("_", 1)[0].lstrip("-").isdigit() else 0)), callback_data=f"mus:cancel:{sid}", style="danger", icon_key="close_red")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@music_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP, ChatType.PRIVATE}),
    F.audio,
)
async def on_harvest_titled_audio(message: Message) -> None:
    """Silently cache any titled audio sent by users (groups or private) for <1s offline hits."""
    if not message.audio:
        return
    # Harvest audio from users AND other music bots (e.g. @VKmusicTopbot), skip only our own bot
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


_YOUTUBE_URL_RE = re.compile(r"https?://(?:www\.|m\.|music\.)?(?:youtube\.com|youtu\.be)/\S+", re.IGNORECASE)
_MULTI_VIDEO_URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)
_video_meta_cache: dict[tuple[int, int], tuple[str, str, str, str]] = {}  # (chat_id, msg_id) -> (title, artist, cover_url, source_url)
_VIDEO_META_MAX = 300


def _yt_id_from_url(url: str) -> str:
    m = re.search(r"(?:v=|youtu\.be/|shorts/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else ""


def _clean_tiktok_url(url: str) -> str:
    """Strip bloated mobile tracking query params from TikTok video URLs."""
    clean = (url or "").strip()
    if re.search(r"tiktok\.com/@[^/]+/(?:video|photo)/\d+", clean, re.I):
        return clean.split("?", 1)[0].split("#", 1)[0]
    return clean


async def _fetch_tiktok_video_tikwm(url: str) -> tuple[bytes, str, str, int, str, str]:
    """Download TikTok no-watermark MP4 video via free tikwm.com API (POST+GET, hdplay->play fallback)."""
    clean_url = _clean_tiktok_url(url)
    headers = {"User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120.0"}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=22)) as session:
            payload: dict[str, Any] = {}
            try:
                async with session.post(
                    "https://www.tikwm.com/api/",
                    data={"url": clean_url, "hd": "1"},
                    headers=headers,
                ) as resp:
                    if resp.status == 200:
                        payload = await resp.json(content_type=None)
            except Exception as perr:
                logger.warning("tikwm POST failed: %s", perr)
            if not (payload.get("data") or {}):
                api = f"https://www.tikwm.com/api/?url={urllib.parse.quote(clean_url, safe='')}&hd=1"
                async with session.get(api, headers=headers) as resp:
                    if resp.status == 200:
                        payload = await resp.json(content_type=None)
            data = payload.get("data") or {}
            candidates = [
                str(data.get("hdplay") or "").strip(),
                str(data.get("play") or "").strip(),
            ]
            music_url = str(data.get("music") or "").strip()
            minfo = data.get("music_info") or {}
            title = str(data.get("title") or minfo.get("title") or "TikTok Video").strip()[:90]
            author = str(minfo.get("author") or "TikTok").strip()[:60]
            dur = int(data.get("duration") or minfo.get("duration") or 0)
            cover = str(data.get("origin_cover") or data.get("cover") or "").strip()
            for vid_url in candidates:
                if not vid_url:
                    continue
                if vid_url.startswith("/"):
                    vid_url = f"https://www.tikwm.com{vid_url}"
                try:
                    async with session.get(vid_url, headers=headers) as vresp:
                        if vresp.status != 200:
                            continue
                        raw = await vresp.read()
                        if 2048 <= len(raw) <= 49 * 1024 * 1024:
                            return raw, title, author, dur, cover, music_url
                except Exception:
                    continue
            return b"", title, author, dur, cover, music_url
    except Exception as err:
        logger.warning("tikwm video fetch failed: %s", err)
        return b"", "", "", 0, "", ""


def _download_other_video_sync(url: str) -> tuple[bytes, str, int, str]:
    """Download public video from Instagram/Facebook/X/Pinterest/Vimeo/Dailymotion/Reddit/Twitch via yt-dlp (<=480p)."""
    import subprocess
    tmp_dir = Path(tempfile.mkdtemp(prefix="banshield_mvid_"))
    try:
        out_tmpl = str(tmp_dir / "video.%(ext)s")
        cmd = [
            *_YTDLP_CMD,
            "--no-playlist",
            "--no-warnings",
            "--geo-bypass",
            "--force-ipv4",
            "--no-check-certificates",
            "--socket-timeout", "8",
            "--retries", "1",
            "-f", "b[ext=mp4][height<=480]/b[ext=mp4][height<=720]/b[ext=mp4]/b",
            "--merge-output-format", "mp4",
            "--print", "after_move:%(title)s|||%(duration)s|||%(thumbnail)s",
            "-o", out_tmpl,
            url,
        ]
        proxy = _yt_proxy()
        if proxy:
            cmd.extend(["--proxy", proxy])
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        mp4s = list(tmp_dir.glob("*.mp4")) or list(tmp_dir.glob("video.*"))
        if not mp4s:
            err_lines = (res.stderr or "").strip().splitlines()
            logger.warning("multi video fail: %s", " | ".join(err_lines[-2:])[:160] if err_lines else f"rc={res.returncode}")
            return b"", "", 0, ""
        raw = mp4s[0].read_bytes()
        if len(raw) < 2048 or len(raw) > 49 * 1024 * 1024:
            return b"", "", 0, ""
        title, dur, thumb = "Video", 0, ""
        for line in reversed((res.stdout or "").splitlines()):
            if "|||" in line:
                pts = line.split("|||")
                title = (pts[0] or "Video").strip()[:90]
                dur = int(float(pts[1])) if len(pts) > 1 and pts[1].replace(".", "", 1).isdigit() else 0
                thumb = (pts[2] if len(pts) > 2 else "").strip()
                break
        return raw, title, dur, thumb
    except Exception as err:
        logger.warning("multi video exc: %s", err)
        return b"", "", 0, ""
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


async def _download_other_video_async(url: str, timeout_s: int = 25) -> tuple[bytes, str, int, str, str]:
    """Cancellable async yt-dlp video download (<=480p MP4). Kills subprocess immediately on timeout."""
    if not _HAS_YTDLP:
        return b"", "", 0, "", "yt-dlp missing"
    tmp_dir = Path(tempfile.mkdtemp(prefix="banshield_mvid_"))
    proc: asyncio.subprocess.Process | None = None
    try:
        out_tmpl = str(tmp_dir / "video.%(ext)s")
        cmd = [
            *_YTDLP_CMD,
            "--no-playlist",
            "--no-warnings",
            "--geo-bypass",
            "--force-ipv4",
            "--no-check-certificates",
            "--socket-timeout", "8",
            "--retries", "1",
            "-f", "b[ext=mp4][height<=480]/b[ext=mp4][height<=720]/b[ext=mp4]/b",
            "--merge-output-format", "mp4",
            "--print", "after_move:%(title)s|||%(duration)s|||%(thumbnail)s",
            "-o", out_tmpl,
            url,
        ]
        proxy = _yt_proxy()
        if proxy:
            cmd.extend(["--proxy", proxy])
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
        except asyncio.TimeoutError:
            try:
                proc.kill()
                await proc.wait()
            except Exception:
                pass
            return b"", "", 0, "", f"yt-dlp timeout ({timeout_s}s)"
        mp4s = list(tmp_dir.glob("*.mp4")) or list(tmp_dir.glob("video.*"))
        if not mp4s:
            err_lines = err_b.decode("utf-8", errors="ignore").strip().splitlines()
            short_err = " | ".join(err_lines[-2:])[:150] if err_lines else f"rc={proc.returncode}"
            return b"", "", 0, "", short_err
        raw = mp4s[0].read_bytes()
        if len(raw) < 2048:
            return b"", "", 0, "", "file too small"
        if len(raw) > 49 * 1024 * 1024:
            return b"", "", 0, "", "file > 49MB"
        title, dur, thumb = "Video", 0, ""
        for line in reversed(out_b.decode("utf-8", errors="ignore").splitlines()):
            if "|||" in line:
                pts = line.split("|||")
                title = (pts[0] or "Video").strip()[:90]
                dur = int(float(pts[1])) if len(pts) > 1 and pts[1].replace(".", "", 1).isdigit() else 0
                thumb = (pts[2] if len(pts) > 2 else "").strip()
                break
        return raw, title, dur, thumb, ""
    except Exception as err:
        if proc and proc.returncode is None:
            try:
                proc.kill()
            except Exception:
                pass
        return b"", "", 0, "", str(err)[:140]
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


@music_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP, ChatType.PRIVATE}),
    F.text.regexp(r"^\s*فيديو(?:\s+(.+))?\s*$"),
)
async def on_video_trigger(message: Message, bot: Bot) -> None:
    if not message.text:
        return
    parts = message.text.strip().split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        await _safe_reply(
            message,
            f"{_ce('play')} <b>اكتب فيديو + رابط تيك توك أو إنستغرام أو فيسبوك أو X</b>\n"
            f"{_ce('bolt_blue')} مثال ↦ <code>فيديو https://vt.tiktok.com/...</code>",
        )
        return
    url = parts[1].strip()
    if _YOUTUBE_URL_RE.search(url):
        st_yt = await _safe_reply(message, f"{_ce('loading')} جارٍ جلب فيديو يوتيوب بجودة <b>480p</b> (بدون كوكيز)...")
        try:
            me = await bot.get_me()
            bot_u = me.username or "suraakibot"
            from vc_player import bridge_fetch_yt_media
            fid, dur, title, perf, err = await bridge_fetch_yt_media(url, bot_u, want="video", quality="480p", timeout=35.0)
            if fid:
                try:
                    await st_yt.delete()
                except TelegramAPIError:
                    pass
                cap = f"= @{bot_u} - {_fmt_dur(dur)} {_ce('sparkle')}"
                kb = InlineKeyboardMarkup(inline_keyboard=[[
                    _mbtn("شاركها", switch_inline_query=f"فيديو {url}", style="success", icon_key="share_green"),
                ]])
                await bot.send_video(
                    chat_id=message.chat.id,
                    video=fid,
                    duration=dur or None,
                    caption=cap,
                    reply_markup=kb,
                    reply_to_message_id=message.message_id,
                    allow_sending_without_reply=True,
                )
                return
            dev_d = f"\n<code>{_esc(err[:120])}</code>" if (message.from_user and message.from_user.id == _dev_id() and err) else ""
            await st_yt.edit_text(
                f"{_ce('warn')} {_it('yt_video_fail', _mlang(message))}{dev_d}\n"
                f"{_ce('bolt_blue')} جرّب رابط أقصر أو منصة أخرى (TikTok / IG / X)."
            )
        except Exception:
            try:
                await st_yt.edit_text(f"{_ce('warn')} تعذّر سحب الصوت من رابط يوتيوب حالياً.")
            except TelegramAPIError:
                pass
        return
    tt_m = _TIKTOK_URL_RE.search(url)
    mv_m = _MULTI_VIDEO_URL_RE.search(url)
    if not tt_m and not mv_m:
        await _safe_reply(
            message,
            f"{_ce('warn')} ابعث رابط صالح من <b>أي منصة</b> (ما عدا يوتيوب) بعد كلمة <code>فيديو</code>.",
        )
        return

    wait = await _safe_reply(message, f"{_ce('loading')} جاري تجهيز الفيديو...")
    raw = b""
    title, author, dur, cover = "", "", 0, ""
    dbg_err = ""
    src_url = _clean_tiktok_url(tt_m.group(0)) if tt_m else mv_m.group(0)
    try:
        if tt_m:
            try:
                raw, title, author, dur, cover, _music_u = await asyncio.wait_for(
                    _fetch_tiktok_video_tikwm(src_url), timeout=16,
                )
            except asyncio.TimeoutError:
                dbg_err = "tikwm timeout"
            except Exception as terr:
                dbg_err = f"tikwm: {str(terr)[:80]}"
            if not raw:
                yt_raw, yt_t, yt_d, yt_c, yt_e = await _download_other_video_async(src_url, timeout_s=22)
                if yt_raw:
                    raw, title, dur, cover, author = yt_raw, yt_t or title, yt_d or dur, yt_c or cover, author or "TikTok"
                elif yt_e:
                    dbg_err = f"{dbg_err} | {yt_e}".strip(" |")
        else:
            try:
                raw, _cfn = await asyncio.wait_for(_fetch_cobalt_media(src_url, want_video=True), timeout=15)
            except Exception:
                raw = b""
            if raw:
                title, author, dur, cover = "Video", "Media", 0, ""
            else:
                raw, title, dur, cover, yt_e = await _download_other_video_async(src_url, timeout_s=25)
                author = "Media"
                if yt_e:
                    dbg_err = yt_e
    except Exception as verr:
        dbg_err = str(verr)[:120]
        logger.warning("video trigger error: %s", verr)

    if not raw:
        dev_note = ""
        if message.from_user and message.from_user.id == _dev_id() and dbg_err:
            dev_note = f"\n{_ce('doc')} <code>{_esc(dbg_err[:220])}</code>"
        err_msg = f"{_ce('close_red')} تعذّر تحميل الفيديو حالياً.{dev_note}"
        if wait:
            try:
                await wait.edit_text(err_msg)
            except Exception:
                await _safe_reply(message, err_msg)
        return

    bot_tag = await _get_bot_tag(bot)
    caption = f"= {bot_tag} - {_fmt_dur(dur)} {_ce('sparkle')}"
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        _mbtn("شاركها", switch_inline_query=f"فيديو {src_url[:60]}", style="success", icon_key="share_green"),
    ]])
    try:
        sent = await asyncio.wait_for(
            bot.send_video(
                chat_id=message.chat.id,
                video=BufferedInputFile(raw, filename="video.mp4"),
                duration=dur or None,
                supports_streaming=True,
                caption=caption,
                reply_markup=kb,
                reply_to_message_id=message.message_id,
                allow_sending_without_reply=True,
            ),
            timeout=35,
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
    except Exception as serr:
        logger.warning('send_video failed: %s', serr)
        if wait:
            try:
                dev_n = f"\n{_ce('doc')} <code>{_esc(str(serr)[:180])}</code>" if (message.from_user and message.from_user.id == _dev_id()) else ""
                await wait.edit_text(f"{_ce('close_red')} تعذّر إرسال الفيديو.{dev_n}")
            except TelegramAPIError:
                pass


@music_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP, ChatType.PRIVATE}),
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
    wait = await _safe_reply(message, f"{_ce('loading')} جاري استخراج الصوت من الفيديو...")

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
                await wait.edit_text(f"{_ce('close_red')} تعذّر استخراج الصوت من الفيديو.")
            except TelegramAPIError:
                pass
        return

    bot_tag = await _get_bot_tag(bot)
    thumb = BufferedInputFile(_STATIC_COVER_BYTES, filename="cover.jpg") if _STATIC_COVER_BYTES else None
    caption = f"= {bot_tag} - {_fmt_dur(dur)} {_ce('sparkle')}"
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        _mbtn("شاركها", switch_inline_query=f"يوت {title[:40]}", style="success", icon_key="share_green"),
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
                await wait.edit_text(f"{_ce('close_red')} تعذّر إرسال الملف الصوتي.")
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
    clean_url = _clean_tiktok_url(url)
    headers = {"User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120.0"}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
            payload: dict[str, Any] = {}
            try:
                async with session.post("https://www.tikwm.com/api/", data={"url": clean_url}, headers=headers) as resp:
                    if resp.status == 200:
                        payload = await resp.json(content_type=None)
            except Exception:
                pass
            if not (payload.get("data") or {}):
                api = f"https://www.tikwm.com/api/?url={urllib.parse.quote(clean_url, safe='')}"
                async with session.get(api, headers=headers) as resp:
                    if resp.status == 200:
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
    clean_url = _clean_tiktok_url(url)
    wait = await _safe_reply(message, f"{_ce('loading')} جاري تجهيز الصوت من الرابط...")
    raw, title, author, dur, cover = b"", "", "", 0, ""
    dbg_err = ""
    try:
        raw, title, author, dur, cover = await asyncio.wait_for(_fetch_tiktok_audio_tikwm(clean_url), timeout=16)
    except asyncio.TimeoutError:
        dbg_err = "tikwm audio timeout"
    except Exception as terr:
        dbg_err = f"tikwm: {str(terr)[:80]}"
    if not raw:
        try:
            yt_raw, yt_dur, _yt_ext, yt_err = await asyncio.wait_for(
                _run_ytdlp_download(clean_url, label="tt_aud", use_cookies=False, timeout_s=18),
                timeout=22,
            )
            if yt_raw:
                raw, dur = yt_raw, yt_dur or dur
                title = title or "TikTok Audio"
                author = author or "TikTok"
            elif yt_err:
                dbg_err = f"{dbg_err} | {yt_err}".strip(" |")
        except Exception as yerr:
            dbg_err = f"{dbg_err} | {str(yerr)[:80]}".strip(" |")
    if not raw:
        dev_note = ""
        if message.from_user and message.from_user.id == _dev_id() and dbg_err:
            dev_note = f"\n{_ce('doc')} <code>{_esc(dbg_err[:220])}</code>"
        err_msg = f"{_ce('close_red')} تعذّر تحميل الصوت من الرابط حالياً.{dev_note}"
        if wait:
            try:
                await wait.edit_text(err_msg)
            except Exception:
                await _safe_reply(message, err_msg)
        return
    bot_tag = await _get_bot_tag(bot)
    thumb = BufferedInputFile(_STATIC_COVER_BYTES, filename="cover.jpg") if _STATIC_COVER_BYTES else None
    caption = f"= {bot_tag} - {_fmt_dur(dur)} {_ce('sparkle')}"
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        _mbtn("شاركها", switch_inline_query=f"يوت {title[:40]}", style="success", icon_key="share_green"),
    ]])
    try:
        sent = await asyncio.wait_for(
            bot.send_audio(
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
            ),
            timeout=30,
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
                await wait.edit_text(f"{_ce('close_red')} تعذّر إرسال الملف الصوتي.")
            except TelegramAPIError:
                pass


async def _search_shazam_fast(query: str, limit: int = 5) -> list[TrackItem]:
    """Ultra-light Shazam/Apple Music text search (no yt-dlp subprocess, max 8s)."""
    q = (query or "").strip()
    if not q:
        return []
    try:
        from shazamio import Shazam
    except Exception:
        return []
    results: list[TrackItem] = []
    try:
        if hasattr(Shazam, "__aenter__"):
            async with Shazam() as shazam:
                fn = getattr(shazam, "search_tracks_via_itunes", None)
                if fn is None:
                    return []
                items = await asyncio.wait_for(fn(q, limit=limit), timeout=8)
        else:
            shazam = Shazam()
            fn = getattr(shazam, "search_tracks_via_itunes", None)
            if fn is None:
                return []
            items = await asyncio.wait_for(fn(q, limit=limit), timeout=8)
        for tr in items or []:
            if isinstance(tr, dict):
                title = str(tr.get("title") or "").strip()
                artist = str(tr.get("subtitle") or tr.get("artist") or "").strip()
                imgs = tr.get("images") or {}
                art = str(imgs.get("coverarthq") or imgs.get("coverart") or "").strip()
            else:
                title = str(getattr(tr, "title", "") or "").strip()
                artist = str(getattr(tr, "subtitle", "") or getattr(tr, "artist", "") or "").strip()
                art = str(getattr(tr, "cover_url", "") or "").strip()
            if not title:
                continue
            display_title = f"{artist} - {title}" if artist else title
            results.append(TrackItem(
                source="shazam",
                title=display_title[:90],
                artist=artist[:60],
                duration_sec=0,
                url="",
                artwork_url=art,
            ))
            if len(results) >= limit:
                break
    except Exception as err:
        logger.debug("shazam text search failed q=%s: %s", q[:40], err)
    return results



@music_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP, ChatType.PRIVATE}),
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
            f"{_ce('music_note')} <b>اكتب يوت واسم الأغنية</b>\n"
            f"{_ce('bolt_blue')} مثال ↦ <code>يوت على باب سيما</code>",
        )
        return

    query = parts[1].strip()[:220]
    # Direct TikTok link support via free tikwm.com API
    tt_m = _TIKTOK_URL_RE.search(query)
    if tt_m and message.bot:
        await _handle_tiktok_direct(message, message.bot, tt_m.group(0))
        return
    # Direct YouTube link -> fetch MP3 via @VKmusicTopbot server-side bridge (zero cookies / zero disk!)
    if _YOUTUBE_URL_RE.search(query):
        yt_u = _YOUTUBE_URL_RE.search(query).group(0)
        st_aud = await _safe_reply(message, f"{_ce('loading')} {_it('yt_audio_loading', _mlang(message))}")
        try:
            _bot = message.bot
            me = await _bot.get_me()
            bot_u = me.username or "suraakibot"
            from vc_player import bridge_fetch_yt_media
            fid, dur, title, perf, _err = await bridge_fetch_yt_media(yt_u, bot_u, want="audio", timeout=35.0)
            if fid:
                try:
                    await st_aud.delete()
                except TelegramAPIError:
                    pass
                cap = f"= @{bot_u} - {_fmt_dur(dur)} {_ce('sparkle')}"
                kb = InlineKeyboardMarkup(inline_keyboard=[[
                    _mbtn("شاركها", switch_inline_query=f"يوت {title or 'music'}", style="success", icon_key="share_green"),
                ]])
                await _bot.send_audio(
                    chat_id=message.chat.id,
                    audio=fid,
                    title=title or None,
                    performer=perf or None,
                    duration=dur or None,
                    caption=cap,
                    reply_markup=kb,
                    reply_to_message_id=message.message_id,
                    allow_sending_without_reply=True,
                )
                return
            dev_d = f"\n<code>{_esc(_err[:120])}</code>" if (message.from_user and message.from_user.id == _dev_id() and _err) else ""
            await st_aud.edit_text(
                f"{_ce('warn')} {_it('yt_audio_fail', _mlang(message))}{dev_d}\n"
                f"{_ce('bolt_blue')} جرّب تكتب <code>يوت اسم الأغنية</code>."
            )
        except Exception as _exc:
            dev_d = f"\n<code>{_esc(f'{type(_exc).__name__}: {_exc}'[:120])}</code>" if (message.from_user and message.from_user.id == _dev_id()) else ""
            try:
                await st_aud.edit_text(f"{_ce('warn')} تعذّر جلب الصوت من رابط يوتيوب حالياً.{dev_d}")
            except TelegramAPIError:
                pass
        return
    # Direct Spotify track link support via public oEmbed -> resolves exact title + HD cover
    sp_art = ""
    sp_m = _SPOTIFY_URL_RE.search(query)
    if sp_m:
        sp_title, sp_art = await _resolve_spotify_oembed(sp_m.group(0))
        if not sp_title:
            await _safe_reply(message, f"{_ce('close_red')} تعذّر قراءة رابط سبوتيفاي حالياً — تأكد إنه رابط أغنية عام.")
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

    # 0. PRIORITY #1: Fetch the EXACT top 5 track buttons directly from @VKmusicTopbot!
    _br_err = ""
    try:
        from vc_player import bridge_list_tracks
        br_titles, _br_err = await asyncio.wait_for(bridge_list_tracks(query, limit=5, timeout=22.0), timeout=25.0)
        if _br_err:
            logger.warning("يوت bridge_list_tracks error for %s: %s", query, _br_err)
        for bt in br_titles:
            t_clean = bt.strip()[:90]
            if not t_clean:
                continue
            t_name, t_art = t_clean, ""
            for sep in ("—", "–"):
                if sep in t_clean:
                    parts_t = [x.strip() for x in t_clean.split(sep, 1)]
                    if parts_t[0]:
                        t_name = parts_t[0]
                        t_art = parts_t[1] if len(parts_t) > 1 else ""
                        break
            _add_unique(TrackItem(
                source="shazam",
                title=t_name,
                artist=t_art,
                duration_sec=0,
                url="",
                artwork_url=sp_art,
            ))
            if len(tracks) >= 5:
                break
    except Exception as _br_exc:
        _br_err = f"{type(_br_exc).__name__}: {str(_br_exc)[:80]}"
        logger.warning("يوت bridge_list_tracks exception for %s: %s", query, _br_err)
    # 0b. Only use local SQLite cache as fallback when @VKmusicTopbot didn't fill 5 results
    if len(tracks) < 5:
        for c_key, _fid, c_title, c_artist, c_dur, c_art in _cache_search(query, limit=5):
            _add_unique(TrackItem(
                source="cache",
                title=c_title or query,
                artist=c_artist or "",
                duration_sec=c_dur,
                url=f"cache://{c_key}",
                artwork_url=c_art,
            ))
            if len(tracks) >= 5:
                break
    # 1. Ultra-light Shazam/Apple Music search (exact names & covers, zero yt-dlp!)
    if len(tracks) < 5:
        shz_tracks = await _search_shazam_fast(query, limit=5)
        for st in shz_tracks:
            _add_unique(st)
            if len(tracks) >= 5:
                break
    # 2. Fill any remaining slots to always reach 5 results (pure HTTP first, yt-dlp last)
    if len(tracks) < 5:
        for au in await _search_audius(query, limit=6):
            _add_unique(au)
            if len(tracks) >= 5:
                break
    if len(tracks) < 5:
        for bc in await _search_bandcamp(query, limit=6):
            _add_unique(bc)
            if len(tracks) >= 5:
                break
    if len(tracks) < 5:
        for sc in await _search_ytdlp("scsearch", query, "soundcloud", limit=6, use_cookies=False):
            _add_unique(sc)
            if len(tracks) >= 5:
                break
    if not tracks:
        dev_d = f"\n<code>{_esc(_br_err[:120])}</code>" if (message.from_user and message.from_user.id == _dev_id() and _br_err) else ""
        await _safe_reply(message, f"{_ce('close_red')} {_it('no_results', _mlang(message), q=_esc(query))}{dev_d}")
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

    header = f"{_ce('music_note')} {_it('search_results', _mlang(message), q=_esc(query))}"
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
                f"{_ce('loading')} جاري تحميل <b>{_esc(_short_btn_label(track.title, 48))}</b>..."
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
                    icon_key="share_green",
                ),
            ]])
            try:
                audio_payload: Any = c_fid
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

        async def _download_chain() -> tuple[bytes, int, str, str, str, str]:
            _sc_e = _au_e = _bc_e = ""
            q_hint = (track.title if track.source == "shazam" else f"{track.title} {sess.query}")[:80]
            if track.source == "bandcamp":
                r = await _try_bandcamp_fast(track.url, q_hint)
                if r[0]:
                    return r[0], r[1], r[2], "", "", ""
                _bc_e = r[3]
            elif track.source in {"audius", "shazam"}:
                r = await _try_audius_fast(au_url, q_hint)
                if r[0]:
                    return r[0], r[1], r[2], "", "", ""
                _au_e = r[3]
                if track.source == "shazam":
                    r_sc = await _try_soundcloud_fast("", q_hint)
                    if r_sc[0]:
                        return r_sc[0], r_sc[1], r_sc[2], "", "", ""
                    _sc_e = r_sc[3]
            else:
                r = await _try_soundcloud_fast(sc_url, q_hint)
                if r[0]:
                    return r[0], r[1], r[2], "", "", ""
                _sc_e = r[3]
            if track.source != "audius":
                r = await _try_audius_fast("", q_hint)
                if r[0]:
                    return r[0], r[1], r[2], _sc_e, "", _bc_e
                _au_e = r[3]
            if track.source != "bandcamp":
                r = await _try_bandcamp_fast("", q_hint)
                if r[0]:
                    return r[0], r[1], r[2], _sc_e, _au_e, ""
                _bc_e = r[3]
            return b"", 0, ".mp3", _sc_e, _au_e, _bc_e

        bridge_fid = ""
        # PRIORITY #1: Zero-download server-side copy_message relay (0 MB RAM, no OOM!)
        try:
            from vc_player import bridge_fetch_file_id
            bfid, bdur, _bt, _bp, berr = await asyncio.wait_for(
                bridge_fetch_file_id(
                    (track.title if track.source == "shazam" else f"{track.title} {sess.query}")[:80],
                    bot_tag.lstrip("@"),
                    timeout=24.0,
                ),
                timeout=28.0,
            )
            if bfid:
                bridge_fid = bfid
                real_dur = bdur
            elif berr:
                bc_err = f"bridge:{berr}"
        except Exception as _be:
            bc_err = f"bridge:{type(_be).__name__}"

        # PRIORITY #2: Local download chain ONLY if zero-RAM bridge relay returned nothing
        if not bridge_fid:
            try:
                audio_bytes, real_dur, ext, sc_err, au_err, bc_err_d = await asyncio.wait_for(
                    _download_chain(), timeout=24,
                )
                if bc_err_d:
                    bc_err = f"{bc_err} | {bc_err_d}" if bc_err else bc_err_d
            except asyncio.TimeoutError:
                sc_err = "download timeout (24s)"
                audio_bytes = b""

        if not audio_bytes and not bridge_fid:
            combined_err = f"{yt_err} || {sc_err} || {au_err} || {bc_err}".strip(" |")
            dev_note = ""
            if callback.from_user.id == _dev_id() and combined_err:
                dev_note = f"\n{_ce('doc')} <code>{_esc(combined_err[:240])}</code>"
            err_text = f"{_ce('close_red')} تعذّر تحميل المقطع الكامل حالياً.{dev_note}"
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
                icon_key="share_green",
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
                audio=(bridge_fid if bridge_fid else BufferedInputFile(audio_bytes, filename=filename)),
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
                    audio=(bridge_fid if bridge_fid else BufferedInputFile(audio_bytes, filename=filename)),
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
                    audio=(bridge_fid if bridge_fid else BufferedInputFile(audio_bytes, filename=filename)),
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
            arch_raw = os.getenv("MUSIC_ARCHIVE_CHAT_ID", "").strip()
            if arch_raw.lstrip("-").isdigit():
                try:
                    await bot.send_audio(
                        chat_id=int(arch_raw),
                        audio=sent_msg.audio.file_id,
                        title=track.title,
                        performer=track.artist,
                        duration=duration_sec,
                        caption=f"{_ce('music_note')} {track.artist} — {track.title}"[:200],
                    )
                except TelegramAPIError:
                    pass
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
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP, ChatType.PRIVATE}),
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
        if found and found[0].artwork_url:
            img_bytes = await _fetch_cover_bytes(found[0].artwork_url)

    # 4. Last-resort fallback to source artwork (video cover / Spotify / YT — never TikTok sound avatar)
    if not img_bytes and art_url and art_url != "harvested":
        img_bytes = await _fetch_cover_bytes(art_url)

    if not img_bytes:
        await _safe_reply(message, f"{_ce('close_red')} ما لقيتش الغلاف الأصلي متاع الأغنية هذي.")
        return

    caption = f"{_ce('disco')} غلاف <b>\u2068{_esc(title or 'الأغنية')}\u2069</b>"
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


async def _reply_track_info_card(message: Message, q_full: str, q_title: str) -> None:
    info = await _fetch_track_info(q_full or q_title)
    if not info and q_title and q_title != q_full:
        info = await _fetch_track_info(q_title)
    if not info:
        await _safe_reply(message, f"{_ce('close_red')} ما لقيتش معلومات متاع <code>{_esc(q_title or q_full)}</code> حالياً.")
        return

    lines = [
        f"{_ce('disco')} <b>معلومات الأغنية</b>",
        "<blockquote>",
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

    kb_rows: list[list[InlineKeyboardButton]] = []
    if info.get("link"):
        kb_rows.append([_mbtn(f"استمع على {info.get('source') or 'المصدر'}", url=info["link"], style="success", icon_key="play")])
    lid = f"{message.chat.id}_{message.message_id}"
    if len(_lyrics_btn_cache) >= _LYRICS_CACHE_MAX:
        _lyrics_btn_cache.pop(next(iter(_lyrics_btn_cache)), None)
    _lyrics_btn_cache[lid] = f"{info.get('artist', '')} {info.get('title', '')}".strip() or q_title or q_full
    kb_rows.append([_mbtn("كلمات الأغنية", callback_data=f"mlyr:{lid}", icon_key="music_note")])
    kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)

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


_GENERIC_AUDIO_TITLES = (
    "original sound",
    "son original",
    "som original",
    "audio",
    "voice",
    "track",
    "video",
    "صوت أصلي",
    "صوت اصلي",
    "مقطع صوتي",
    "تسجيل صوتي",
)


def _is_generic_audio_title(title: str) -> bool:
    t = (title or "").strip().lower()
    if not t or len(t) < 3:
        return True
    return any(g in t for g in _GENERIC_AUDIO_TITLES)


def _extract_shazam_info(out: Any) -> dict[str, str]:
    """Normalize ShazamIO response (dict in 0.8.x or dataclass in 0.9.x) into card info dict."""
    if not out:
        return {}
    track = out.get("track") if isinstance(out, dict) else getattr(out, "track", None)
    if not track:
        return {}
    if isinstance(track, dict):
        title = str(track.get("title") or "").strip()
        artist = str(track.get("subtitle") or "").strip()
        images = track.get("images") or {}
        cover = str(images.get("coverarthq") or images.get("coverart") or "").strip()
        link = str(track.get("url") or "").strip()
        genres = track.get("genres") or {}
        genre = str(genres.get("primary") or "").strip() if isinstance(genres, dict) else ""
        album = ""
        release = ""
        for sec in track.get("sections") or []:
            if not isinstance(sec, dict):
                continue
            for meta in sec.get("metadata") or []:
                if not isinstance(meta, dict):
                    continue
                mt = str(meta.get("title") or "").lower()
                mv = str(meta.get("text") or "").strip()
                if mt == "album" and not album:
                    album = mv
                elif mt == "released" and not release:
                    release = mv
    else:
        title = str(getattr(track, "title", "") or "").strip()
        artist = str(getattr(track, "subtitle", "") or getattr(track, "artist", "") or "").strip()
        cover = str(getattr(track, "cover_url", "") or "").strip()
        link = str(getattr(track, "url", "") or "").strip()
        genre = ""
        album = ""
        release = ""
    if not title:
        return {}
    return {
        "title": title,
        "artist": artist,
        "album": album,
        "genre": genre,
        "release": release,
        "duration": "",
        "cover": cover,
        "link": link,
        "source": "Shazam",
    }


_shazam_mem_cache: dict[str, dict[str, str]] = {}


def _shazam_cache_get(fuid: str) -> dict[str, str] | None:
    if not fuid:
        return None
    if fuid in _shazam_mem_cache:
        return _shazam_mem_cache[fuid]
    try:
        db_path = Path(os.getenv("DB_PATH", "spam_title_bot.db"))
        if not db_path.exists():
            return None
        with sqlite3.connect(str(db_path), timeout=5) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS shazam_cache (file_unique_id TEXT PRIMARY KEY, info_json TEXT, updated_at INTEGER)"
            )
            row = conn.execute(
                "SELECT info_json FROM shazam_cache WHERE file_unique_id = ?", (fuid,)
            ).fetchone()
        if row and row[0]:
            data = json.loads(row[0])
            if isinstance(data, dict) and data.get("title"):
                _shazam_mem_cache[fuid] = data
                return data
    except Exception as err:
        logger.debug("shazam cache get failed: %s", err)
    return None


def _shazam_cache_set(fuid: str, info: dict[str, str]) -> None:
    if not fuid or not info or not info.get("title"):
        return
    if len(_shazam_mem_cache) >= 500:
        _shazam_mem_cache.pop(next(iter(_shazam_mem_cache)), None)
    _shazam_mem_cache[fuid] = info
    try:
        db_path = Path(os.getenv("DB_PATH", "spam_title_bot.db"))
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(str(db_path), timeout=5) as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS shazam_cache (file_unique_id TEXT PRIMARY KEY, info_json TEXT, updated_at INTEGER)"
            )
            conn.execute(
                "INSERT OR REPLACE INTO shazam_cache (file_unique_id, info_json, updated_at) VALUES (?, ?, ?)",
                (fuid, json.dumps(info, ensure_ascii=False), int(time.time())),
            )
    except Exception as err:
        logger.debug("shazam cache set failed: %s", err)


async def _shazam_identify_media(bot: Bot, reply: Message) -> tuple[dict[str, str], str]:
    """Run real Shazam audio fingerprinting on replied audio/voice/video/video_note."""
    media = reply.audio or reply.voice or reply.video or reply.video_note
    if not media:
        return {}, "no_media"
    fuid = str(getattr(media, "file_unique_id", "") or "")
    if fuid:
        cached_hit = _shazam_cache_get(fuid)
        if cached_hit:
            return cached_hit, "cache"
    size = int(getattr(media, "file_size", 0) or 0)
    if size > 19 * 1024 * 1024:
        return {}, "too_large"
    try:
        from shazamio import Shazam
    except Exception as imp_err:
        logger.warning("shazamio not available: %s", imp_err)
        return {}, "missing_lib"

    tmp_dir = Path(tempfile.mkdtemp(prefix="banshield_shz_"))
    try:
        ext = ".mp3" if reply.audio else (".ogg" if reply.voice else ".mp4")
        raw_path = tmp_dir / f"in{ext}"
        fi = await asyncio.wait_for(bot.get_file(media.file_id), timeout=12)
        if not fi.file_path:
            return {}, "download_failed"
        await asyncio.wait_for(bot.download_file(fi.file_path, destination=raw_path), timeout=25)
        if not raw_path.exists() or raw_path.stat().st_size < 1024:
            return {}, "download_failed"

        # Cut a clean 12-second window (skipping intro on longer tracks) for faster, more accurate Shazam match
        clip_path = tmp_dir / "clip.mp3"
        dur = int(getattr(media, "duration", 0) or 0)
        start_sec = 0
        if dur >= 28:
            start_sec = min(10, dur // 4)
        target_for_shazam = raw_path
        if shutil.which("ffmpeg"):
            proc = await asyncio.create_subprocess_exec(
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-ss", str(start_sec), "-i", str(raw_path),
                "-t", "12", "-ac", "1", "-ar", "44100", "-b:a", "128k",
                str(clip_path),
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            try:
                await asyncio.wait_for(proc.communicate(), timeout=15)
                if clip_path.exists() and clip_path.stat().st_size > 2048:
                    target_for_shazam = clip_path
            except asyncio.TimeoutError:
                proc.kill()

        if hasattr(Shazam, "__aenter__"):
            async with Shazam() as shazam:
                out = await asyncio.wait_for(shazam.recognize(str(target_for_shazam)), timeout=18)
        else:
            shazam = Shazam()
            out = await asyncio.wait_for(shazam.recognize(str(target_for_shazam)), timeout=18)
        info = _extract_shazam_info(out)
        if info:
            if fuid:
                _shazam_cache_set(fuid, info)
            return info, "ok"
        return {}, "no_match"
    except Exception as err:
        logger.warning("shazam recognize failed: %s", err)
        return {}, "error"
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


async def _send_track_info_payload(message: Message, info: dict[str, str], fallback_query: str = "") -> None:
    lines = [
        f"{_ce('disco')} <b>معلومات الأغنية</b>",
        "<blockquote>",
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

    kb_rows: list[list[InlineKeyboardButton]] = []
    if info.get("link"):
        kb_rows.append([_mbtn(f"استمع على {info.get('source') or 'المصدر'}", url=info["link"], style="success", icon_key="play")])
    lid = f"{message.chat.id}_{message.message_id}"
    if len(_lyrics_btn_cache) >= _LYRICS_CACHE_MAX:
        _lyrics_btn_cache.pop(next(iter(_lyrics_btn_cache)), None)
    _lyrics_btn_cache[lid] = f"{info.get('artist', '')} {info.get('title', '')}".strip() or fallback_query
    kb_rows.append([_mbtn("كلمات الأغنية", callback_data=f"mlyr:{lid}", icon_key="music_note")])
    kb = InlineKeyboardMarkup(inline_keyboard=kb_rows)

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
    F.reply_to_message,
    F.text.regexp(r"^\s*(?:(?:ال)?تعريف|تعرف|تعرفها|شازام|shazam)\s*$"),
)
async def on_track_info_reply(message: Message, bot: Bot) -> None:
    reply = message.reply_to_message
    if not reply or not (reply.audio or reply.voice or reply.video or reply.video_note):
        return

    status = await _safe_reply(message, f"{_ce('loading')} {_it('shazam_working', _mlang(message))}")
    shz_info, shz_state = {}, "timeout"
    try:
        shz_info, shz_state = await asyncio.wait_for(_shazam_identify_media(bot, reply), timeout=16.0)
    except asyncio.TimeoutError:
        shz_info, shz_state = {}, "timeout"
    except Exception:
        shz_info, shz_state = {}, "error"
    if shz_info:
        try:
            await status.delete()
        except TelegramAPIError:
            pass
        await _send_track_info_payload(message, shz_info)
        return

    # Fallback #1: Ask @VKmusicTopbot via assistant userbot directly from the replied audio (0 download, no failure!)
    try:
        from vc_player import bridge_recognize_chat_media
        bt, bp, _berr = await asyncio.wait_for(bridge_recognize_chat_media(reply.chat.id, reply.message_id, timeout=18.0), timeout=20.0)
        if bt:
            q_full = _clean_cover_query(bt, bp)
            q_title = _clean_cover_query(bt, "")
            if q_full or q_title:
                try:
                    await status.delete()
                except TelegramAPIError:
                    pass
                await _reply_track_info_card(message, q_full, q_title)
                return
    except Exception as _bre:
        logger.debug("bridge_recognize_chat_media fallback failed: %s", _bre)

    # Fallback #2 to title search ONLY when the file has a real non-generic title (never "original sound"!)
    cached = _cover_cache.get((message.chat.id, reply.message_id))
    default_t = (reply.audio.title if reply.audio else (reply.video.file_name if reply.video else "")) or ""
    title = (cached[0] if cached else "") or default_t.strip()
    artist = (reply.audio.performer or "").strip() if reply.audio else ""
    if not _is_generic_audio_title(title):
        q_full = _clean_cover_query(title, artist)
        q_title = _clean_cover_query(title, "")
        if q_full or q_title:
            try:
                await status.delete()
            except TelegramAPIError:
                pass
            await _reply_track_info_card(message, q_full, q_title)
            return

    if shz_state == "too_large":
        msg = f"{_ce('warn')} حجم الملف أكبر من حدّ تلغرام (20MB) للتعرّف الصوتي."
    elif shz_state == "missing_lib":
        msg = f"{_ce('warn')} مكتبة التعرّف الصوتي (<code>shazamio</code>) مش مثبّتة على السيرفر — اعمل Restart بعد التحديث."
    else:
        msg = f"{_ce('close_red')} ما تعرّفتش على الأغنية من الصوت — جرّب مقطع أوضح أو ابعث <code>تعريف + اسم الأغنية</code>."
    try:
        await status.edit_text(msg)
    except TelegramAPIError:
        await _safe_reply(message, msg)

_LRC_TIME_RE = re.compile(r"\[\d{1,2}:\d{2}(?:\.\d{1,3})?\]\s*")
_RADIO_ALIASES: dict[str, str] = {
    "تونس": "Tunisia",
    "تونسية": "Tunisia",
    "مصر": "Egypt",
    "مصرية": "Egypt",
    "المغرب": "Morocco",
    "الجزائر": "Algeria",
    "السعودية": "Saudi Arabia",
    "الإمارات": "United Arab Emirates",
    "فرنسا": "France",
    "قرآن": "quran",
    "القرآن": "quran",
}
_lyrics_btn_cache: dict[str, str] = {}
_LYRICS_CACHE_MAX = 200


async def _fetch_lrclib_lyrics(query: str) -> tuple[str, str, str]:
    """Fetch free song lyrics from LRCLIB (no key, no cookies). Returns (title, artist, lyrics_text)."""
    q = (query or "").strip()[:100]
    if not q:
        return "", "", ""
    headers = {"User-Agent": "BanShieldAI/v66 (https://t.me/suraakibot)"}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
            async with session.get("https://lrclib.net/api/search", params={"q": q}, headers=headers) as resp:
                if resp.status != 200:
                    return "", "", ""
                items = await resp.json(content_type=None)
            if not isinstance(items, list) or not items:
                return "", "", ""
            for it in items:
                plain = str(it.get("plainLyrics") or "").strip()
                synced = str(it.get("syncedLyrics") or "").strip()
                text = plain or _LRC_TIME_RE.sub("", synced).strip()
                if text:
                    return str(it.get("trackName") or q), str(it.get("artistName") or ""), text
    except Exception as err:
        logger.warning("lrclib fetch failed: %s", err)
    return "", "", ""


async def _send_lyrics_card(message: Message, query: str) -> None:
    wait = await _safe_reply(message, f"{_ce('loading')} جاري جلب كلمات <b>{_esc(query[:60])}</b>...")
    t_name, a_name, lyrics = await _fetch_lrclib_lyrics(query)
    if not lyrics:
        msg = f"{_ce('close_red')} ما لقيتش كلمات لـ <code>{_esc(query[:60])}</code> حالياً."
        if wait:
            try:
                await wait.edit_text(msg)
                return
            except TelegramAPIError:
                pass
        await _safe_reply(message, msg)
        return
    header = f"{_ce('music_note')} <b>{_esc(t_name)}</b>"
    if a_name:
        header += f" — {_esc(a_name)}"
    body = _esc(lyrics[:3500])
    if len(lyrics) > 3500:
        body += "\n..."
    text = f"{header}\n<blockquote>{body}</blockquote>"
    if wait:
        try:
            await wait.edit_text(text)
            return
        except TelegramAPIError:
            pass
    await _safe_reply(message, text)


@music_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP, ChatType.PRIVATE}),
    F.text.regexp(r"^\s*(?:ال)?كلمات(?:\s+(.+))?\s*$"),
)
async def on_lyrics_cmd(message: Message) -> None:
    text = (message.text or "").strip()
    parts = text.split(maxsplit=1)
    query = parts[1].strip() if len(parts) > 1 else ""
    if not query and message.reply_to_message:
        rep = message.reply_to_message
        cached = _cover_cache.get((message.chat.id, rep.message_id))
        if cached and cached[0]:
            query = cached[0]
        elif rep.audio:
            query = _clean_cover_query(rep.audio.title or "", rep.audio.performer or "")
        elif rep.video and rep.video.file_name:
            query = _clean_cover_query(rep.video.file_name, "")
    if not query:
        await _safe_reply(
            message,
            f"{_ce('music_note')} <b>اكتب كلمات + اسم الأغنية</b> أو رد بـ <code>كلمات</code> على أي أغنية\n"
            f"{_ce('bolt_blue')} مثال ↦ <code>كلمات على باب سيما</code>",
        )
        return
    await _send_lyrics_card(message, query)


@music_router.callback_query(F.data.startswith("mlyr:"))
async def on_lyrics_button(callback: CallbackQuery) -> None:
    if not callback.message or not callback.data:
        await callback.answer()
        return
    lid = callback.data.split(":", 1)[1]
    query = _lyrics_btn_cache.get(lid, "")
    if not query:
        await callback.answer("انتهت صلاحية الزر.", show_alert=True)
        return
    await callback.answer("جاري جلب الكلمات...")
    await _send_lyrics_card(callback.message, query)


@music_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP, ChatType.PRIVATE}),
    F.text.regexp(r"^\s*(?:(?:ال)?تعريف|تعرف)\s+(.+)\s*$"),
)
async def on_track_info_text(message: Message) -> None:
    parts = (message.text or "").strip().split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        return
    q = _clean_cover_query(parts[1].strip(), "") or parts[1].strip()
    await _reply_track_info_card(message, q, q)


@music_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP, ChatType.PRIVATE}),
    F.text.regexp(r"^\s*(?:ال)?راديو(?:\s+(.+))?\s*$"),
)
async def on_radio_cmd(message: Message) -> None:
    parts = (message.text or "").strip().split(maxsplit=1)
    raw_q = parts[1].strip() if len(parts) > 1 else "تونس"
    mapped = _RADIO_ALIASES.get(raw_q, raw_q)
    headers = {"User-Agent": "BanShieldAI/v66"}
    stations: list[dict[str, Any]] = []
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
            if mapped.lower() == "quran":
                url = "https://de1.api.radio-browser.info/json/stations/byname/quran"
                params = {"limit": "5", "order": "clickcount", "reverse": "true", "hidebroken": "true"}
            else:
                url = f"https://de1.api.radio-browser.info/json/stations/bycountry/{urllib.parse.quote(mapped, safe='')}"
                params = {"limit": "5", "order": "clickcount", "reverse": "true", "hidebroken": "true"}
            async with session.get(url, params=params, headers=headers) as resp:
                if resp.status == 200:
                    data = await resp.json(content_type=None)
                    if isinstance(data, list):
                        stations = data
            if not stations:
                async with session.get(
                    "https://de1.api.radio-browser.info/json/stations/byname/" + urllib.parse.quote(mapped, safe=""),
                    params={"limit": "5", "order": "clickcount", "reverse": "true", "hidebroken": "true"},
                    headers=headers,
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json(content_type=None)
                        if isinstance(data, list):
                            stations = data
    except Exception as err:
        logger.warning("radio browser failed: %s", err)

    rows = []
    for st in stations[:5]:
        sname = str(st.get("name") or "Radio").strip()[:36]
        surl = str(st.get("url_resolved") or st.get("url") or "").strip()
        if surl.startswith(("http://", "https://")):
            rows.append([_mbtn(sname, url=surl, style="success", icon_key="play")])
    if not rows:
        await _safe_reply(message, f"{_ce('close_red')} ما لقيتش محطات راديو لـ <code>{_esc(raw_q)}</code> حالياً.")
        return
    await _safe_reply(
        message,
        f"{_ce('disco')} <b>محطات راديو مباشرة</b> — <b>{_esc(raw_q)}</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )



@music_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP, ChatType.PRIVATE}),
    F.text.regexp(r"^\s*[أا]وامر\s+(?:ال)?ميوزك\s*$"),
)
async def on_music_help(message: Message) -> None:
    text = (
        f"{_ce('music_note')} <b>أوامر الميوزك للجميع</b> {_ce('fire')}\n"
        f"<blockquote>"
        f"{_ce('music_note')} <code>يوت اسم الأغنية</code>\n"
        f"بحث فوري مع قائمة اختيار بدون تكرار\n\n"
        f"{_ce('link_gold')} <code>يوت رابط تيك توك</code>\n"
        f"تحميل الصوت مباشرة من تيك توك\n\n"
        f"{_ce('link_gold')} <code>يوت رابط سبوتيفاي</code>\n"
        f"أو <code>سبوتيفاي رابط</code> — يجيب الأغنية وغلافها\n\n"
        f"{_ce('play')} <code>فيديو رابط</code>\n"
        f"جميع المنصات (تيك توك، إنستغرام، فيسبوك، X، Reddit، Pinterest، Vimeo...) ما عدا يوتيوب\n\n"
        f"{_ce('disco')} رد بـ <code>غلاف</code> على أي صوت أو فيديو\n"
        f"يرسل لك صورة الغلاف الأصلية بجودة عالية\n\n"
        f"{_ce('verified_blue')} <code>تعريف اسم الأغنية</code> أو رد بـ <code>تعريف</code>\n"
        f"بطاقة معلومات كاملة مثل Shazam + غلاف HD + زر كلمات\n\n"
        f"{_ce('music_note')} <code>كلمات اسم الأغنية</code> أو رد بـ <code>كلمات</code>\n"
        f"كلمات الأغنية مجاناً من LRCLIB\n\n"
        f"{_ce('disco')} <code>راديو</code> أو <code>راديو تونس / قرآن / مصر</code>\n"
        f"محطات راديو مباشرة بدون تحميل\n\n"
        f"{_ce('download')} رد بـ <code>صوت</code> على أي فيديو\n"
        f"يستخرج الصوت MP3 من الفيديو مباشرة\n\n"
        f"{_ce('check_green')} أرسل أي ملف صوتي بعنوانه\n"
        f"يُحفظ تلقائياً في الكاش للبحث السريع"
        f"</blockquote>"
    )
    await _safe_reply(message, text)


@music_router.message(F.chat.type == ChatType.PRIVATE, F.text.regexp(r"^/ytcheck\b"))
async def cmd_ytcheck(message: Message) -> None:
    if not message.from_user or message.from_user.id != _dev_id():
        return
    cb_ok = "set" if os.getenv("COBALT_API_URL", "").strip() else "none"
    txt = (
        f"{_ce('crown')} <b>حالة محرّك الصوت والميديا</b> {_ce('fire')}\n"
        f"{_ce('globe')} cobalt: <code>{cb_ok}</code>\n"
        f"{_ce('gear')} yt-dlp: <code>{_HAS_YTDLP}</code>\n"
        f"{_ce('gear')} ffmpeg: <code>{_HAS_FFMPEG}</code>\n"
        f"{_ce('check_green')} cache: <code>{_cache_count()} tracks</code>"
    )
    await _safe_reply(message, txt)
