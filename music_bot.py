"""Hidden group-only ultra-fast SoundCloud + YouTube full-audio player for BanShield AI v26.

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
import tempfile
import time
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
    style: str | None = None,
    icon_key: str | None = None,
) -> InlineKeyboardButton:
    kwargs: dict[str, Any] = {"text": text}
    if callback_data is not None:
        kwargs["callback_data"] = callback_data
    if switch_inline_query is not None:
        kwargs["switch_inline_query"] = switch_inline_query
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


_sessions: dict[str, SearchSession] = {}
_SESSION_TTL = 600.0
_cover_cache: dict[tuple[int, int], tuple[str, str]] = {}  # (chat_id, msg_id) -> (title, artwork_url)
_COVER_CACHE_MAX = 500
_HAS_YTDLP = shutil.which("yt-dlp") is not None
_HAS_FFMPEG = shutil.which("ffmpeg") is not None
_HAS_FFPROBE = shutil.which("ffprobe") is not None
_HAS_NODE = shutil.which("node") is not None
_RUNTIME_COOKIES_PATH: str | None = None
_CACHED_BOT_TAG: str | None = None


def _resolve_cookies_file() -> str | None:
    """Resolve YouTube cookies file from persistent /data file or env vars."""
    global _RUNTIME_COOKIES_PATH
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

    env_path = os.getenv("YT_COOKIES_FILE", "").strip()
    if env_path and Path(env_path).exists():
        _RUNTIME_COOKIES_PATH = env_path
        return env_path

    env_raw = os.getenv("YT_COOKIES_RAW", "").strip()
    if env_raw:
        tmp = Path(tempfile.gettempdir()) / "yt_cookies_runtime.txt"
        tmp.write_text(env_raw + "\n", encoding="utf-8")
        tmp.chmod(0o600)
        _RUNTIME_COOKIES_PATH = str(tmp)
        return _RUNTIME_COOKIES_PATH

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
            "-f", "bestaudio[ext=mp3]/bestaudio[ext=m4a]/bestaudio/best",
        ]
        if _HAS_NODE and "sc" not in label:
            args += ["--js-runtimes", "node"]
        if use_proxy:
            proxy = _yt_proxy()
            if proxy:
                args += ["--proxy", proxy]
        if ext_arg:
            args += ["--extractor-args", ext_arg]
        if use_cookies:
            cookies = _resolve_cookies_file()
            if cookies:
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
        for pat in ("*.mp3", "*.m4a", "*.opus", "*.webm"):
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


async def _try_youtube_fast(target_or_query: str, is_url: bool) -> tuple[bytes, int, str, str]:
    """Single ultra-fast YouTube cookies attempt (strictly capped so total stays <= ~10s)."""
    cookies = _resolve_cookies_file()
    if not cookies and not _yt_proxy():
        return b"", 0, "", "[yt] no cookies"
    target = target_or_query if is_url else f"ytsearch1:{target_or_query}"
    return await _run_ytdlp_download(
        target,
        label="yt_cookies",
        use_cookies=bool(cookies),
        ext_arg="youtube:player_client=tv_embedded,mweb,android_vr",
        use_proxy=bool(_yt_proxy()),
        timeout_s=8,
    )


async def _try_soundcloud_fast(direct_url: str, fallback_query: str) -> tuple[bytes, int, str, str]:
    """Fast native full-length SoundCloud download (zero cookies, zero re-encode)."""
    target = direct_url if direct_url else f"scsearch1:{fallback_query}"
    raw, dur, ext, err = await _run_ytdlp_download(
        target,
        label="sc_fast",
        use_cookies=False,
        timeout_s=10,
    )
    if raw and (dur == 0 or dur > 35):
        return raw, dur, ext, ""
    if raw and 0 < dur <= 35:
        return b"", 0, "", "[sc_fast] preview only"
    return b"", 0, "", err or "[sc_fast] failed"


def _build_stacked_picker_kb(sid: str, tracks: list[TrackItem]) -> InlineKeyboardMarkup:
    rows = [
        [_mbtn(_short_btn_label(t.title), callback_data=f"mus:pick:{sid}:{i}")]
        for i, t in enumerate(tracks[:5])
    ]
    rows.append([_mbtn("الغاء", callback_data=f"mus:cancel:{sid}", style="danger", icon_key="close")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@music_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.text.regexp(r"^\s*يوت(?:\s+(.+))?\s*$"),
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

    query = parts[1].strip()[:120]
    # Search SoundCloud first (ultra-fast, no cookies), fallback to YouTube if empty
    tracks = await _search_ytdlp("scsearch", query, "soundcloud", limit=5, use_cookies=False)
    if not tracks:
        tracks = await _search_ytdlp("ytsearch", query, "youtube", limit=5, use_cookies=bool(_resolve_cookies_file()))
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
        yt_is_url = track.source == "youtube"
        yt_target = track.url if yt_is_url else track.title
        sc_url = track.url if track.source == "soundcloud" else ""

        # Race YouTube (cookies, fast 8s cap) + SoundCloud (no cookies, fast native audio) in parallel!
        yt_task = asyncio.create_task(_try_youtube_fast(yt_target, is_url=yt_is_url))
        sc_task = asyncio.create_task(_try_soundcloud_fast(sc_url, f"{track.title} {sess.query}"[:80]))

        audio_bytes = b""
        real_dur = 0
        ext = ".mp3"
        yt_err = ""
        sc_err = ""

        # Prefer YouTube if it completes cleanly first; otherwise use SoundCloud immediately when ready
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

        if not audio_bytes:
            combined_err = f"{yt_err} || {sc_err}".strip(" |")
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
                )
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
    if not reply or not reply.audio:
        return
    cached = _cover_cache.get((message.chat.id, reply.message_id))
    title = (cached[0] if cached else "") or (reply.audio.title or "").strip()
    art_url = cached[1] if cached else ""

    # 1. Try studio HD 1200x1200 album art first (iTunes)
    img_bytes = await _fetch_itunes_hd_cover(title) if title else None

    # 2. Fallback to upgraded HD SoundCloud/YouTube artwork (-original / -t1080x1080 / maxresdefault)
    if not img_bytes:
        if not art_url and title:
            q = f"{reply.audio.performer or ''} {title}".strip()[:90]
            found = await _search_ytdlp("scsearch", q, "soundcloud", limit=1, use_cookies=False)
            if not found:
                found = await _search_ytdlp("ytsearch", q, "youtube", limit=1, use_cookies=bool(_resolve_cookies_file()))
            if found and found[0].artwork_url:
                art_url = found[0].artwork_url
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
        f"{_ce('sparkle')} <b>فحص مشغّل الصوت (v26)</b>\n"
        f"{_ce('bolt_blue')} yt-dlp: <code>{_esc(yt_ver)}</code> | proxy: <code>{proxy_set}</code>\n"
        f"{_ce('check_blue' if _HAS_FFMPEG else 'close')} ffmpeg: <code>{_HAS_FFMPEG}</code> | node: <code>{_HAS_NODE}</code>\n"
        f"{_ce('doc')} cookies: <code>{_esc(ck_info)}</code>\n"
        f"{_ce('shield')} cover: <code>{_esc(cover_info)}</code> | race: <code>YT+SC &lt;=10s</code>"
    )
    await _safe_reply(message, text)


@music_router.message(F.chat.type == ChatType.PRIVATE, F.text.regexp(r"^/setcookies\b"))
async def cmd_setcookies(message: Message, bot: Bot) -> None:
    global _RUNTIME_COOKIES_PATH
    if not message.from_user or message.from_user.id != _dev_id():
        return
    reply = message.reply_to_message
    if not reply or not reply.document or not (reply.document.file_name or "").endswith(".txt"):
        await _safe_reply(
            message,
            f"{_ce('doc')} ردّ على ملف <code>cookies.txt</code> في الخاص بالأمر <code>/setcookies</code>.",
        )
        return
    target = Path("/data/m.youtube.com_cookies.txt") if Path("/data").exists() else Path("m.youtube.com_cookies.txt")
    try:
        fi = await bot.get_file(reply.document.file_id)
        if not fi.file_path:
            return
        await bot.download_file(fi.file_path, destination=target)
        try:
            target.chmod(0o600)
        except OSError:
            pass
        _RUNTIME_COOKIES_PATH = str(target)
        try:
            from cloud_sync import push_to_cloud
            db_p = Path(os.getenv("DB_PATH", "spam_title_bot.db"))
            synced = await push_to_cloud(bot, db_p, force=True)
        except Exception:
            synced = False
        sync_note = f"\n{_ce('shield')} وتم حفظها في قناة النسخ الاحتياطي تلقائياً." if synced else ""
        await _safe_reply(
            message,
            f"{_ce('check_blue')} تم حفظ الكوكيز وتفعيلها فوراً (<code>{target.stat().st_size}</code> بايت).{sync_note}",
        )
    except Exception as err:
        logger.warning("setcookies failed: %s", err)
        await _safe_reply(message, f"{_ce('close')} فشل حفظ ملف الكوكيز.")
