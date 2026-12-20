"""Hidden group-only YouTube music search & audio player for BanShield AI v17.

UI matches the clean stacked title-button picker (max 5 songs, 1 per row):
  • نتائج البحث ↦ <query>
  [ Song Title 1 ]
  [ Song Title 2 ]
  ...

Supports YouTube cookies securely via environment variables (NEVER committed to Git):
  - YT_COOKIES_FILE (path to Netscape cookies.txt, e.g. /data/m.youtube.com_cookies.txt)
  - YT_COOKIES_B64  (base64-encoded cookies.txt content, decoded at runtime to /tmp)
Falls back gracefully to public iTunes preview API if yt-dlp/cookies are unavailable.
"""

from __future__ import annotations

import asyncio
import base64
import gzip
import html
import json
import logging
import os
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

_SUPPORTS_STYLE = "style" in getattr(InlineKeyboardButton, "model_fields", {})


def _mbtn(
    text: str,
    *,
    callback_data: str | None = None,
    switch_inline_query: str | None = None,
    style: str | None = None,
) -> InlineKeyboardButton:
    kwargs: dict[str, Any] = {"text": text}
    if callback_data is not None:
        kwargs["callback_data"] = callback_data
    if switch_inline_query is not None:
        kwargs["switch_inline_query"] = switch_inline_query
    if _SUPPORTS_STYLE and style is not None:
        kwargs["style"] = style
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


@dataclass
class TrackItem:
    title: str
    artist: str
    album: str
    duration_sec: int
    artwork_url: str
    preview_url: str = ""
    yt_url: str = ""
    source: str = "youtube"  # "youtube" or "itunes"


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
_RUNTIME_COOKIES_PATH: str | None = None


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
    m, sec = divmod(s, 60)
    return f"{m}:{sec:02d}"


def _esc(val: str) -> str:
    return html.escape(val or "", quote=False)


def _short_btn_label(title: str, max_len: int = 52) -> str:
    t = " ".join((title or "").split())
    return (t[: max_len - 1] + "…") if len(t) > max_len else t


def _cleanup_sessions() -> None:
    now = time.monotonic()
    stale = [k for k, v in _sessions.items() if now - v.created_at > _SESSION_TTL]
    for k in stale:
        _sessions.pop(k, None)


async def _search_youtube(query: str, limit: int = 5) -> list[TrackItem]:
    if not _HAS_YTDLP:
        return []
    args = [
        "yt-dlp",
        "--flat-playlist",
        "--dump-json",
        "--no-warnings",
        "--quiet",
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
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=18)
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
        out.append(
            TrackItem(
                title=str(obj.get("title") or "Unknown")[:90],
                artist=str(obj.get("uploader") or obj.get("channel") or "YouTube")[:70],
                album="YouTube",
                duration_sec=int(obj.get("duration") or 0),
                artwork_url=thumb,
                yt_url=url,
                source="youtube",
            )
        )
        if len(out) >= limit:
            break
    return out


async def _search_itunes(query: str, limit: int = 5) -> list[TrackItem]:
    params = {"term": query, "media": "music", "entity": "song", "limit": str(limit)}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=12)) as session:
            async with session.get("https://itunes.apple.com/search", params=params) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json(content_type=None)
    except Exception as err:
        logger.warning("iTunes search failed: %s", err)
        return []
    out: list[TrackItem] = []
    for item in (data.get("results") or [])[:limit]:
        preview = str(item.get("previewUrl") or "").strip()
        if not preview:
            continue
        art = str(item.get("artworkUrl100") or "").replace("100x100bb", "600x600bb")
        dur_ms = int(item.get("trackTimeMillis") or 0)
        out.append(
            TrackItem(
                title=str(item.get("trackName") or "Unknown")[:80],
                artist=str(item.get("artistName") or "Unknown")[:80],
                album=str(item.get("collectionName") or "Single")[:90],
                duration_sec=dur_ms // 1000 if dur_ms else 30,
                artwork_url=art,
                preview_url=preview,
                source="itunes",
            )
        )
        if len(out) >= limit:
            break
    return out


async def _download_bytes(url: str, max_bytes: int = 20 * 1024 * 1024) -> bytes | None:
    if not url:
        return None
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25)) as session:
            async with session.get(url) as resp:
                if resp.status != 200:
                    return None
                raw = await resp.read()
                return raw if len(raw) <= max_bytes else None
    except Exception as err:
        logger.warning("download failed: %s", err)
        return None


async def _download_youtube_audio(yt_url: str) -> tuple[bytes, int, str, str] | None:
    if not _HAS_YTDLP or not yt_url:
        logger.warning("yt-dlp missing or empty url (has_ytdlp=%s)", _HAS_YTDLP)
        return None
    cookies = _resolve_cookies_file()
    logger.info("yt-dlp download start url=%s cookies=%s ffmpeg=%s", yt_url, bool(cookies), _HAS_FFMPEG)

    strategies: list[tuple[str, bool, str]] = []
    if cookies:
        strategies.append(("cookies+mweb", True, "youtube:player_client=mweb,web"))
        strategies.append(("cookies+tv", True, "youtube:player_client=tv,web_safari"))
        strategies.append(("cookies+ios", True, "youtube:player_client=ios,android"))
    strategies.append(("nocookies+android_vr", False, "youtube:player_client=android_vr,ios"))

    for label, use_cookies, ext_arg in strategies:
        tmp_dir = Path(tempfile.mkdtemp(prefix="banshield_yt_"))
        try:
            out_tpl = str(tmp_dir / "track.%(ext)s")
            args = [
                "yt-dlp",
                "--no-playlist",
                "--no-warnings",
                "--geo-bypass",
                "--no-check-certificates",
                "--max-filesize", "25M",
                "--extractor-args", ext_arg,
            ]
            if use_cookies and cookies:
                args += ["--cookies", cookies]
            if _HAS_FFMPEG:
                args += ["-f", "bestaudio/best", "-x", "--audio-format", "mp3", "--audio-quality", "128K"]
                ext_globs = ("*.mp3", "*.m4a", "*.opus", "*.webm")
                quality = "MP3 128 KBPS"
            else:
                args += ["-f", "bestaudio[ext=m4a]/bestaudio/best"]
                ext_globs = ("*.m4a", "*.webm", "*.opus", "*.mp3")
                quality = "M4A AUDIO"
            args += ["-o", out_tpl, yt_url]

            proc = await asyncio.create_subprocess_exec(
                *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                _, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=55)
            except asyncio.TimeoutError:
                proc.kill()
                logger.warning("yt-dlp timeout (%s)", label)
                continue

            found: Path | None = None
            for pat in ext_globs:
                matches = list(tmp_dir.glob(pat))
                if matches:
                    found = matches[0]
                    break
            if found and found.stat().st_size > 2048:
                raw = found.read_bytes()
                logger.info("yt-dlp success (%s) size=%d ext=%s", label, len(raw), found.suffix)
                return raw, 0, quality, found.suffix or ".mp3"

            err_tail = stderr_b.decode("utf-8", errors="ignore").strip().splitlines()
            err_msg = " | ".join(err_tail[-3:])[:280] if err_tail else f"rc={proc.returncode}"
            logger.warning("yt-dlp failed (%s): %s", label, err_msg)
        except Exception as err:
            logger.warning("yt-dlp exception (%s): %s", label, err)
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
    return None

def _build_stacked_picker_kb(sid: str, tracks: list[TrackItem]) -> InlineKeyboardMarkup:
    rows = [
        [_mbtn(_short_btn_label(t.title), callback_data=f"mus:pick:{sid}:{i}")]
        for i, t in enumerate(tracks[:5])
    ]
    rows.append([_mbtn("✖️ الغاء", callback_data=f"mus:cancel:{sid}", style="danger")])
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
        await message.reply(
            "<b>🎵 اكتب يوت واسم الاغنية</b>\n\n"
            "✦ مثال ↦ <code>يوت على باب سيما</code>"
        )
        return

    query = parts[1].strip()[:120]
    tracks = await _search_youtube(query, limit=5)
    if not tracks:
        tracks = await _search_itunes(query, limit=5)
    if not tracks:
        await message.reply(f"❌ ما لقيتش نتائج لـ <code>{_esc(query)}</code>.")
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

    header = f"• نتائج البحث ↦ <b>{_esc(query)}</b>"
    kb = _build_stacked_picker_kb(sid, tracks)
    try:
        await message.reply(header, reply_markup=kb)
    except TelegramAPIError:
        await message.reply(header, reply_markup=_strip_kb(kb))


@music_router.callback_query(F.data.startswith("mus:"))
async def on_music_callback(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.message or not callback.data:
        await callback.answer()
        return
    parts = callback.data.split(":")
    action = parts[1] if len(parts) > 1 else ""

    if action == "again":
        await callback.answer("اكتب: يوت واسم الأغنية", show_alert=False)
        await callback.message.reply("<b>🎵 اكتب يوت واسم الاغنية</b>\n✦ مثال ↦ <code>يوت على باب سيما</code>")
        return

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

        audio_bytes: bytes | None = None
        duration_sec = track.duration_sec
        quality_label = "MP3 128 KBPS"
        ext = ".mp3"

        if track.source == "youtube" and track.yt_url:
            yt_res = await _download_youtube_audio(track.yt_url)
            if yt_res:
                audio_bytes, yt_dur, quality_label, ext = yt_res
                if yt_dur > 0:
                    duration_sec = yt_dur

        if not audio_bytes and track.preview_url:
            audio_bytes = await _download_bytes(track.preview_url)
            duration_sec = 30
            quality_label = "M4A PREVIEW (30s)"
            ext = ".m4a"

        if not audio_bytes:
            # Final fallback: try iTunes preview for the same title
            alt = await _search_itunes(sess.query, limit=1) or await _search_itunes(f"{track.artist} {track.title}", limit=1)
            if alt and alt[0].preview_url:
                audio_bytes = await _download_bytes(alt[0].preview_url)
                if audio_bytes:
                    duration_sec = 30
                    quality_label = "M4A PREVIEW (30s)"
                    ext = ".m4a"
                    track.artwork_url = track.artwork_url or alt[0].artwork_url

        if not audio_bytes:
            await callback.message.reply("❌ تعذّر تحميل المقطع، تأكد من تحديث الكوكيز أو جرّب نتيجة أخرى.")
            return

        safe_fn = "".join(c for c in f"{track.artist} - {track.title}" if c not in '/\\:*?"<>|')[:55].strip() or "track"
        filename = f"{safe_fn}{ext}"
        cover = await _download_bytes(track.artwork_url, max_bytes=3 * 1024 * 1024)
        size_mb = len(audio_bytes) / (1024 * 1024)
        me = await bot.get_me()
        bot_tag = f"@{me.username}" if me.username else "BanShield AI"

        caption = (
            f"<i>{_esc(track.title)}</i>\n\n"
            f"👤 <b>ARTIST</b> : {_esc(track.artist)}\n"
            f"🖼 <b>ALBUM</b> : {_esc(track.album)}\n"
            f"⏱ <b>DURATION</b> : {_fmt_dur(duration_sec)}\n"
            f"📄 <b>SIZE</b> : {size_mb:.1f} MB\n"
            f"🎵 <b>QUALITY</b> : {quality_label}\n\n"
            f"بطلب ↦ <b>{_esc(sess.requester_name)}</b> ✦ {bot_tag}"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            _mbtn("🔍 اغنية تانية", callback_data="mus:again", style="primary"),
            _mbtn("شاركها", switch_inline_query=f"يوت {track.title}", style="success"),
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
            await bot.send_audio(
                chat_id=sess.chat_id,
                audio=BufferedInputFile(audio_bytes, filename=filename),
                title=track.title,
                performer=track.artist,
                duration=duration_sec,
                caption=caption,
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
        await message.reply("ردّ على ملف <code>cookies.txt</code> في الخاص بالأمر <code>/setcookies</code>.")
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
        sync_note = "\n☁️ وتم حفظها في قناة النسخ الاحتياطي تلقائياً." if synced else ""
        await message.reply(f"✅ تم حفظ الكوكيز وتفعيلها فوراً (<code>{target.stat().st_size}</code> بايت).{sync_note}")
    except Exception as err:
        logger.warning("setcookies failed: %s", err)
        await message.reply("❌ فشل حفظ ملف الكوكيز.")
