"""Hidden group-only YouTube music search & full-audio player for BanShield AI v21.

UI design:
  - Clean stacked title-button picker (max 5 songs, 1 per row)
  - Full-length audio only (NO 30-second iTunes previews, NO wrong songs)
  - Ultra-clean minimal caption: = @suraakibot - 2:22 <custom emoji>
  - Single full-width green Share button ("شاركها") with custom emoji icon
  - ZERO plain emojis anywhere in messages or buttons (verified custom emoji IDs)

Uses YouTube cookies securely via persistent /data file or env vars (never committed to Git).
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
    artwork_url: str
    yt_url: str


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
_HAS_YTDLP = shutil.which("yt-dlp") is not None
_HAS_FFMPEG = shutil.which("ffmpeg") is not None
_HAS_FFPROBE = shutil.which("ffprobe") is not None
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
        _CACHED_BOT_TAG = f"@{me.username}" if me.username else "BanShield AI"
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
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=6)
        raw = stdout.decode("utf-8", errors="ignore").strip()
        return int(round(float(raw))) if raw else 0
    except Exception:
        return 0


async def _search_youtube(query: str, limit: int = 5) -> list[TrackItem]:
    if not _HAS_YTDLP:
        return []
    args = [
        "yt-dlp",
        "--flat-playlist",
        "--dump-json",
        "--no-warnings",
        "--quiet",
        "--socket-timeout", "10",
    ]
    cookies = _resolve_cookies_file()
    if cookies:
        args += ["--cookies", cookies]
    args.append(f"ytsearch{limit}:{query}")
    try:
        proc = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=15)
    except Exception as err:
        logger.warning("yt-dlp search failed: %s", err)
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
        url = str(obj.get("webpage_url") or obj.get("url") or (f"https://www.youtube.com/watch?v={vid}" if vid else ""))
        if not url:
            continue
        thumb = ""
        thumbs = obj.get("thumbnails") or []
        if thumbs and isinstance(thumbs, list):
            thumb = str(thumbs[-1].get("url") or "")
        elif vid:
            thumb = f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
        out.append(
            TrackItem(
                title=str(obj.get("title") or "Unknown")[:90],
                artist=str(obj.get("uploader") or obj.get("channel") or "YouTube")[:70],
                duration_sec=int(obj.get("duration") or 0),
                artwork_url=thumb,
                yt_url=url,
            )
        )
        if len(out) >= limit:
            break
    return out


async def _download_bytes(url: str, max_bytes: int = 3 * 1024 * 1024) -> bytes | None:
    if not url:
        return None
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as session:
            async with session.get(url) as resp:
                if resp.status != 200:
                    return None
                raw = await resp.read()
                return raw if len(raw) <= max_bytes else None
    except Exception as err:
        logger.warning("thumb download failed: %s", err)
        return None


async def _download_youtube_audio(yt_url: str) -> tuple[bytes, int, str, str] | None:
    """Download FULL-length YouTube audio using fast multi-client retries (no 30s previews)."""
    if not _HAS_YTDLP or not yt_url:
        logger.warning("yt-dlp missing or empty url (has_ytdlp=%s)", _HAS_YTDLP)
        return None
    cookies = _resolve_cookies_file()
    logger.info("yt-dlp download start url=%s cookies=%s ffmpeg=%s", yt_url, bool(cookies), _HAS_FFMPEG)

    strategies: list[tuple[str, bool, str | None, int]] = []
    if cookies:
        strategies.append(("cookies+tv_embedded", True, "youtube:player_client=tv_embedded,web", 28))
        strategies.append(("cookies+mweb", True, "youtube:player_client=mweb,web_safari", 28))
    strategies.append(("nocookies+android_vr", False, "youtube:player_client=android_vr", 25))
    strategies.append(("nocookies+ios", False, "youtube:player_client=ios,android", 25))
    strategies.append(("default+js", bool(cookies), None, 32))

    last_err = ""
    for label, use_cookies, ext_arg, timeout_s in strategies:
        tmp_dir = Path(tempfile.mkdtemp(prefix="banshield_yt_"))
        try:
            out_tpl = str(tmp_dir / "track.%(ext)s")
            args = [
                "yt-dlp",
                "--no-playlist",
                "--no-warnings",
                "--geo-bypass",
                "--no-check-certificates",
                "--concurrent-fragments", "4",
                "--socket-timeout", "10",
                "--retries", "2",
                "--max-filesize", "35M",
            ]
            if ext_arg:
                args += ["--extractor-args", ext_arg]
            if use_cookies and cookies:
                args += ["--cookies", cookies]
            if _HAS_FFMPEG:
                args += [
                    "-f", "bestaudio[ext=m4a]/bestaudio[acodec!=none]/bestaudio/best",
                    "-x", "--audio-format", "mp3", "--audio-quality", "128K",
                ]
                ext_globs = ("*.mp3", "*.m4a", "*.opus", "*.webm")
            else:
                args += ["-f", "bestaudio[ext=m4a]/bestaudio/best"]
                ext_globs = ("*.m4a", "*.webm", "*.opus", "*.mp3")
            args += ["-o", out_tpl, yt_url]

            proc = await asyncio.create_subprocess_exec(
                *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                _, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
            except asyncio.TimeoutError:
                proc.kill()
                last_err = f"timeout({label})"
                logger.warning("yt-dlp timeout (%s)", label)
                continue

            found: Path | None = None
            for pat in ext_globs:
                matches = list(tmp_dir.glob(pat))
                if matches:
                    found = matches[0]
                    break
            if found and found.stat().st_size > 8192:
                real_dur = await _probe_duration(found)
                raw = found.read_bytes()
                logger.info("yt-dlp success (%s) size=%d dur=%ds ext=%s", label, len(raw), real_dur, found.suffix)
                return raw, real_dur, found.suffix or ".mp3", ""

            err_tail = stderr_b.decode("utf-8", errors="ignore").strip().splitlines()
            last_err = " | ".join(err_tail[-2:])[:180] if err_tail else f"rc={proc.returncode}"
            logger.warning("yt-dlp failed (%s): %s", label, last_err)
        except Exception as err:
            last_err = str(err)[:160]
            logger.warning("yt-dlp exception (%s): %s", label, err)
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    return None if not last_err else (b"", 0, "", last_err)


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
    tracks = await _search_youtube(query, limit=5)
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

        # Update picker message to a crisp custom-emoji loading state
        try:
            await callback.message.edit_text(
                f"{_ce('dots')} جاري تحميل <b>{_esc(_short_btn_label(track.title, 48))}</b>..."
            )
        except TelegramAPIError:
            pass

        # Download full audio + thumbnail in parallel for speed
        dl_task = asyncio.create_task(_download_youtube_audio(track.yt_url))
        thumb_task = asyncio.create_task(_download_bytes(track.artwork_url))
        bot_tag_task = asyncio.create_task(_get_bot_tag(bot))
        yt_res, cover, bot_tag = await asyncio.gather(dl_task, thumb_task, bot_tag_task)

        if not yt_res or not yt_res[0]:
            err_hint = ""
            if yt_res and yt_res[3]:
                low = yt_res[3].lower()
                if "sign in" in low or "bot" in low or "cookie" in low:
                    err_hint = f"\n{_ce('warn')} الكوكيز منتهية أو محجوبة، جدّدها بـ <code>/setcookies</code>."
            err_text = f"{_ce('close')} تعذّر تحميل المقطع الكامل من يوتيوب.{err_hint}"
            try:
                await callback.message.edit_text(err_text)
            except TelegramAPIError:
                await _safe_reply(callback.message, err_text)
            return

        audio_bytes, real_dur, ext, _ = yt_res
        duration_sec = real_dur if real_dur > 0 else track.duration_sec

        safe_fn = "".join(c for c in f"{track.artist} - {track.title}" if c not in '/\\:*?"<>|')[:55].strip() or "track"
        filename = f"{safe_fn}{ext}"

        # Ultra-clean single-line caption matching user's exact reference style
        caption = f"= {bot_tag} - {_fmt_dur(duration_sec)} {_ce('sparkle')}"
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            _mbtn(
                "شاركها",
                switch_inline_query=f"يوت {track.title}",
                style="success",
                icon_key="tg_outline",
            ),
        ]])
        thumb = BufferedInputFile(cover, filename="thumb.jpg") if cover else None

        try:
            await callback.message.delete()
        except TelegramAPIError:
            pass

        try:
            await bot.send_audio(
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
                await bot.send_audio(
                    chat_id=sess.chat_id,
                    audio=BufferedInputFile(audio_bytes, filename=filename),
                    title=track.title,
                    performer=track.artist,
                    duration=duration_sec,
                    caption=caption,
                    reply_markup=_strip_kb(kb),
                )
            except TelegramAPIError:
                await bot.send_audio(
                    chat_id=sess.chat_id,
                    audio=BufferedInputFile(audio_bytes, filename=filename),
                    title=track.title,
                    performer=track.artist,
                    duration=duration_sec,
                    caption=_strip_ce(caption),
                    reply_markup=_strip_kb(kb),
                )


@music_router.message(F.chat.type == ChatType.PRIVATE, F.text.regexp(r"^/setcookies\b"))
async def cmd_setcookies(message: Message, bot: Bot) -> None:
    global _RUNTIME_COOKIES_PATH
    dev_id = int(os.getenv("DEV_ID", "8336708598") or "8336708598")
    if not message.from_user or message.from_user.id != dev_id:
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
