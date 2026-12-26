"""SURAAKI Audio Engine — Group Voice Chat Music Player for BanShield AI v45.

Requires environment variables on the host (NEVER committed to Git):
  - API_ID          (integer from my.telegram.org)
  - API_HASH        (string from my.telegram.org)
  - STRING_SESSION  (Pyrogram string session of the assistant account)

Design & Behavior:
  - Completely hidden from private /start (group-only experience for everyone)
  - Original bespoke 16:9 dark-luxury hero banner: assets/vc_banner.jpg
  - Signature typography & dividers (⟦ 𝐒𝐔𝐑𝐀𝐀𝐊𝐈 𝐀𝐔𝐃𝐈𝐎 ⟧)
  - Interactive group Commands Menu (اوامر / الأوامر / /commands / /music):
      6-button blue grid + red Close/Back + dev-only alert popup
  - Instant usage card when sending bare `تشغيل`
  - Supports replying to audio, voice, OR video with `تشغيل`, or `تشغيل <song name>`
  - Auto-unban, auto-unrestrict, auto-invite (1-use link, auto-revoked), and auto-promote assistant
  - Retries unban + join once if the assistant was freshly banned/restricted
  - Auto-leaves voice chat cleanly when the track ends and queue is empty
  - Detects inactive voice chat cleanly ("يرجى بدء المكالمة أولاً")
  - Working extra commands: تحديث | الأغاني | بنك | تقديم <ثواني> | رجوع <ثواني>
  - Text controls: وقف / توقف / توقف مؤقت / ايقاف مؤقت | كمل / كملي / استئناف | تخطي | ايقاف / انهاء / اسكت / كافي | كتم / الغاء الكتم
  - Luxury 4-row inline control card with SURAAKI Audio banner
  - Auto-cleans temporary loading messages to keep groups spotless
  - 100% verified custom emojis (ZERO plain emojis anywhere)
  - Gracefully disabled (zero crashes) if env vars or py-tgcalls are missing
"""

from __future__ import annotations

import asyncio
import urllib.parse
import aiohttp
import html
import io
import logging
import os
import random
import re
import secrets
import shutil
import sqlite3
import tempfile
import time
import traceback
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    ChatPermissions,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from i18n import get_group_lang as _vc_glang, t as _vct
logger = logging.getLogger("banshield_vc")

vc_router = Router(name="voice_chat_player")

_DEV_ID = int(os.getenv("DEV_ID", "8336708598").strip() or "8336708598")
_USE_CUSTOM_EMOJI = os.getenv("USE_CUSTOM_EMOJI", "1").strip().lower() not in {"0", "false", "no"}
_SUPPORTS_STYLE = "style" in getattr(InlineKeyboardButton, "model_fields", {})
_SUPPORTS_ICON = "icon_custom_emoji_id" in getattr(InlineKeyboardButton, "model_fields", {})

_BRAND = "⟦ 𝐒𝐔𝐑𝐀𝐀𝐊𝐈 𝐀𝐔𝐃𝐈𝐎 ⟧"
_DIV = "━━━━━━━━━━━━━━━━━━"

_CE: dict[str, tuple[str, str]] = {
    "sparkle": ("5895583431194054511", "✨"),
    "star_gold": ("5895511022340411227", "⭐"),
    "check_blue": ("5972185809300753162", "✅"),
    "close": ("6030565019127653313", "✖️"),
    "warn": ("5355007079109115286", "⚠️"),
    "bolt_blue": ("5852800639188341430", "⚡"),
    "dots": ("5971795547097402781", "⏳"),
    "refresh": ("5355264644002885848", "🔄"),
    "user": ("5355181579335381360", "👤"),
    "clock": ("6030590591362931723", "⏱️"),
    "gear": ("5852967837970206643", "⚙️"),
    "ban": ("5978911852640341293", "⛔"),
    "doc": ("6032735639764476339", "📄"),
    "shield": ("5976567925778158529", "✅"),
}

_ASSETS_DIR = Path(__file__).resolve().parent / "assets"
_BANNER_PATH = _ASSETS_DIR / "vc_banner.jpg"
_COVER_PATH = _ASSETS_DIR / "music_cover.jpg"
_VC_BANNER_BYTES: bytes | None = (
    _BANNER_PATH.read_bytes()
    if _BANNER_PATH.exists()
    else (_COVER_PATH.read_bytes() if _COVER_PATH.exists() else None)
)

_VC_IMPORT_ERROR: str = ""
try:
    # Python 3.12 fix for Pyrogram 2.0.106 sync_to_async import-time get_event_loop()
    try:
        asyncio.get_event_loop()
    except RuntimeError:
        asyncio.set_event_loop(asyncio.new_event_loop())
    from pyrogram import Client as PyroClient
    import pyrogram.errors as _pyro_err
    if not hasattr(_pyro_err, "GroupcallForbidden"):
        setattr(_pyro_err, "GroupcallForbidden", _pyro_err.RPCError)
    from pytgcalls import PyTgCalls
    from pytgcalls.types import MediaStream

    _HAS_PYTGCALLS = True
except Exception as _imp_err:
    PyroClient = None  # type: ignore[assignment]
    PyTgCalls = None  # type: ignore[assignment]
    MediaStream = None  # type: ignore[assignment]
    _HAS_PYTGCALLS = False
    _VC_IMPORT_ERROR = f"{type(_imp_err).__name__}: {_imp_err}"
    logger.warning("Voice chat module inactive (optional libs missing): %s", _VC_IMPORT_ERROR)


def _ce(key: str) -> str:
    eid, fb = _CE.get(key, ("", "•"))
    if _USE_CUSTOM_EMOJI and eid:
        return f'<tg-emoji emoji-id="{eid}">{fb}</tg-emoji>'
    return fb


def _ce_id(key: str) -> str | None:
    if not _USE_CUSTOM_EMOJI:
        return None
    item = _CE.get(key)
    return item[0] if item else None


def _esc(s: str) -> str:
    return html.escape(s or "", quote=False)


def _fmt_dur(seconds: int) -> str:
    s = max(0, int(seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def _vbtn(text: str, data: str, style: str | None = None, icon_key: str | None = None) -> InlineKeyboardButton:
    kw: dict[str, Any] = {"text": text, "callback_data": data}
    if _SUPPORTS_STYLE and style:
        kw["style"] = style
    if _SUPPORTS_ICON and icon_key:
        eid = _ce_id(icon_key)
        if eid:
            kw["icon_custom_emoji_id"] = eid
    return InlineKeyboardButton(**kw)


def _strip_kb(kb: InlineKeyboardMarkup | None) -> InlineKeyboardMarkup | None:
    if not kb:
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=b.text, callback_data=b.callback_data) for b in row]
            for row in kb.inline_keyboard
        ]
    )


def _close_only_kb(chat_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[_vbtn("‹ إغلاق ›", f"vc:close:{chat_id}", style="danger", icon_key="close")]]
    )


def _menu_main_kb(chat_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                _vbtn("‹ التشغيل ›", f"vcm:play:{chat_id}", style="primary"),
                _vbtn("‹ التحكّم ›", f"vcm:admin:{chat_id}", style="primary"),
            ],
            [
                _vbtn("‹ القنوات ›", f"vcm:channel:{chat_id}", style="primary"),
                _vbtn("‹ المساعد ›", f"vcm:assistant:{chat_id}", style="primary"),
            ],
            [
                _vbtn("‹ الأدوات ›", f"vcm:extra:{chat_id}", style="primary"),
                _vbtn("‹ المطوّر ›", f"vcm:dev:{chat_id}", style="primary"),
            ],
            [
                _vbtn("‹ إغلاق اللوحة ›", f"vc:close:{chat_id}", style="danger"),
            ],
        ]
    )


def _menu_back_kb(chat_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[[_vbtn("‹ رجوع ›", f"vcm:main:{chat_id}", style="danger")]]
    )


def _menu_text(section: str) -> str:
    if section == "play":
        return (
            f"{_ce('sparkle')} <b>{_BRAND}</b>\n"
            f"<code>{_DIV}</code>\n"
            f"{_ce('bolt_blue')} <b>دليل التشغيل والتحميل</b>\n\n"
            f"<blockquote>"
            f"• <b>تشغيل</b> + اسم الأغنية أو الرابط\n"
            f"  تشغيل مباشر داخل المكالمة الصوتية\n\n"
            f"• <b>تشغيل</b> (بالرد على صوت / بصمة / فيديو)\n"
            f"  بثّ المقطع مباشرة في المكالمة\n\n"
            f"• <b>يوت</b> + اسم الأغنية\n"
            f"  تحميل فوري بصيغة صوتية داخل المجموعة\n\n"
            f"• <b>غلاف</b> (بالرد على أغنية)\n"
            f"  سحب الغلاف الأصلي عالي الجودة"
            f"</blockquote>"
        )
    if section == "admin":
        return (
            f"{_ce('shield')} <b>{_BRAND}</b>\n"
            f"<code>{_DIV}</code>\n"
            f"{_ce('bolt_blue')} <b>أوامر التحكّم في البثّ</b>\n\n"
            f"<blockquote>"
            f"• <b>وقف / توقف / توقف مؤقت</b> — إيقاف مؤقت\n"
            f"• <b>كمل / كملي / استئناف</b> — متابعة التشغيل\n"
            f"• <b>تخطي</b> — الانتقال للمقطع التالي\n"
            f"• <b>كتم / الغاء الكتم</b> — تحكّم بصوت المساعد\n"
            f"• <b>إيقاف / إنهاء / اسكت / كافي</b> — خروج كامل\n"
            f"• <b>تقديم / رجوع</b> + ثواني — القفز في الوقت\n"
            f"• <b>الأغاني</b> — عرض قائمة الانتظار\n"
            f"• <b>تحديث</b> — تحديث قائمة المشرفين"
            f"</blockquote>"
        )
    if section == "channel":
        return (
            f"{_ce('star_gold')} <b>{_BRAND}</b>\n"
            f"<code>{_DIV}</code>\n"
            f"{_ce('bolt_blue')} <b>أوامر القنوات</b>\n\n"
            f"<blockquote>"
            f"ارفع البوت مشرفاً في القناة وافتح البث المباشر، ثم استخدم نفس أوامر المجموعة:\n"
            f"• <b>تشغيل</b> + الاسم أو الرابط\n"
            f"• <b>وقف / كمل / تخطي / إيقاف</b>\n"
            f"• <b>تقديم / رجوع</b> + عدد الثواني"
            f"</blockquote>"
        )
    if section == "assistant":
        return (
            f"{_ce('user')} <b>{_BRAND}</b>\n"
            f"<code>{_DIV}</code>\n"
            f"{_ce('check_blue')} <b>النظام الذكي للحساب المساعد</b>\n\n"
            f"<blockquote>"
            f"• <b>فكّ تلقائي :</b> يرفع الحظر والقيود فوراً عند طلب التشغيل\n"
            f"• <b>دخول آمن :</b> رابط دعوة لمرة واحدة يُلغى بعد الدخول مباشرة\n"
            f"• <b>ترقية تلقائية :</b> صلاحية المكالمات فقط بدون زيادة\n"
            f"• <b>خروج هادئ :</b> يغادر المكالمة تلقائياً فور انتهاء القائمة"
            f"</blockquote>"
        )
    if section == "extra":
        return (
            f"{_ce('gear')} <b>{_BRAND}</b>\n"
            f"<code>{_DIV}</code>\n"
            f"{_ce('bolt_blue')} <b>أدوات إضافية داخل المجموعة</b>\n\n"
            f"<blockquote>"
            f"• <b>بنك</b> — سرعة الاستجابة وحالة المساعد\n"
            f"• <b>الأغاني</b> — المقطع الحالي وقائمة الانتظار\n"
            f"• <b>تحديث</b> — تجديد ذاكرة المشرفين\n"
            f"• <b>غلاف</b> — الغلاف الأصلي عالي الجودة"
            f"</blockquote>"
        )
    if section == "dev":
        return (
            f"{_ce('shield')} <b>{_BRAND}</b>\n"
            f"<code>{_DIV}</code>\n"
            f"{_ce('bolt_blue')} <b>لوحة المطوّر الخاصة</b>\n\n"
            f"<blockquote>"
            f"• <code>/ytcheck</code> — فحص المحرك والكاش والكوكيز\n"
            f"• <code>/setcookies</code> — تحديث ملف الكوكيز بالرد عليه\n"
            f"• <code>/syncnow</code> — نسخ احتياطي فوري للقناة"
            f"</blockquote>"
        )
    return (
        f"{_ce('sparkle')} <b>{_BRAND}</b>\n"
        f"<code>{_DIV}</code>\n"
        f"{_ce('bolt_blue')} <b>لوحة أوامر المجموعة — متاحة للجميع</b>\n\n"
        f"<b>الصلاحيات المطلوبة للبوت :</b>\n"
        f"<blockquote>حذف الرسائل • إدارة البثوث المباشرة • دعوة المستخدمين • حظر/فك حظر</blockquote>\n"
        f"{_ce('star_gold')} <i>اختر قسماً بالأسفل لاستعراض الأوامر</i>"
    )


def _vc_elapsed(chat_id: int) -> int:
    t = _current.get(chat_id)
    if not t:
        return 0
    if _paused.get(chat_id):
        return max(0, min(t.duration_sec or 99999, int(t.offset_sec)))
    return max(0, min(t.duration_sec or 99999, int(t.offset_sec + (time.monotonic() - t.started_at))))


def _vc_controls_kb(chat_id: int) -> InlineKeyboardMarkup:
    paused = _paused.get(chat_id, False)
    muted = _muted.get(chat_id, False)
    raw_el = _vc_elapsed(chat_id)
    stepped_el = (raw_el // 5) * 5
    elapsed_str = _fmt_dur(stepped_el)

    # Sleek minimalist icon-only layout (no custom emojis), matching user reference
    mm, ss = divmod(stepped_el, 60)
    hh, mm = divmod(mm, 60)
    elapsed_clean = f"{hh:02d}:{mm:02d}:{ss:02d}" if hh else f"{mm:02d}:{ss:02d}"
    row1 = [
        _vbtn("▷" if paused else "❚❚", f"vc:toggle:{chat_id}", style="success" if paused else "primary"),
        _vbtn("◉" if muted else "⊘", f"vc:mute:{chat_id}", style="danger" if muted else "primary"),
        _vbtn("↻", f"vc:replay:{chat_id}", style="primary"),
        _vbtn("⇥", f"vc:skip:{chat_id}", style="primary"),
        _vbtn("■", f"vc:stop:{chat_id}", style="danger"),
    ]
    row2 = [
        _vbtn("⇤ 15", f"vc:seekb:{chat_id}", style="primary"),
        _vbtn(elapsed_clean, f"vc:time:{chat_id}", style="primary"),
        _vbtn("15 ⇥", f"vc:seekf:{chat_id}", style="primary"),
    ]
    row3 = [
        _vbtn("☰", f"vc:queue:{chat_id}", style="primary"),
    ]
    row4 = [
        _vbtn("✕", f"vc:close:{chat_id}", style="danger"),
    ]
    return InlineKeyboardMarkup(inline_keyboard=[row1, row2, row3, row4])


def _full_member_permissions() -> ChatPermissions:
    return ChatPermissions(
        can_send_messages=True,
        can_send_audios=True,
        can_send_documents=True,
        can_send_photos=True,
        can_send_videos=True,
        can_send_video_notes=True,
        can_send_voice_notes=True,
        can_send_polls=True,
        can_send_other_messages=True,
        can_add_web_page_previews=True,
        can_invite_users=True,
    )


@dataclass
class VCTrack:
    title: str
    artist: str
    duration_sec: int
    file_path: Path
    requester: str
    tmp_dir: Path | None
    request_msg_id: int = 0
    started_at: float = 0.0
    offset_sec: float = 0.0
    stream_url: str = ""
    is_live: bool = False
    is_video: bool = False


_pyro_app: Any = None
_tgcalls: Any = None
_bot_ref: Bot | None = None
_vc_ready: bool = False
_assistant_id: int = 0
_queues: dict[int, deque[VCTrack]] = {}
_current: dict[int, VCTrack] = {}
_paused: dict[int, bool] = {}
_muted: dict[int, bool] = {}
_last_card_msg: dict[int, int] = {}
_admin_cache: dict[int, tuple[float, set[int]]] = {}
_lock = asyncio.Lock()
_vc_init_error: str = ""
_DB_PATH = os.getenv("DB_PATH", "spam_title_bot.db")


def _vc_db_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(_DB_PATH)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS vc_config (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
    )
    return conn


def _save_vc_creds(api_id: str, api_hash: str, session_str: str) -> None:
    with _vc_db_conn() as conn:
        conn.executemany(
            "INSERT INTO vc_config (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            [("API_ID", api_id), ("API_HASH", api_hash), ("STRING_SESSION", session_str)],
        )
        conn.commit()


def _load_vc_creds() -> tuple[str, str, str]:
    db_vals: dict[str, str] = {}
    try:
        with _vc_db_conn() as conn:
            for k, v in conn.execute("SELECT key, value FROM vc_config").fetchall():
                db_vals[str(k)] = str(v)
    except Exception:
        pass
    api_id = (db_vals.get("API_ID") or os.getenv("API_ID", "")).strip()
    api_hash = (db_vals.get("API_HASH") or os.getenv("API_HASH", "")).strip()
    session_str = (db_vals.get("STRING_SESSION") or os.getenv("STRING_SESSION", "")).strip()
    return api_id, api_hash, session_str


def _looks_like_telethon(session_str: str) -> bool:
    return len(session_str) > 250 and session_str.startswith("1")


def vc_is_configured() -> bool:
    api_id, api_hash, session_str = _load_vc_creds()
    return bool(_HAS_PYTGCALLS and api_id.isdigit() and api_hash and session_str)


async def start_vc_client() -> bool:
    """Start Pyrogram assistant + PyTgCalls if configured; never crash main bot on error."""
    global _pyro_app, _tgcalls, _vc_ready, _assistant_id, _vc_init_error
    _vc_init_error = ""
    if not _HAS_PYTGCALLS:
        _vc_init_error = f"libs_missing: {_VC_IMPORT_ERROR}"
        logger.warning("Voice chat assistant skipped (%s)", _vc_init_error)
        return False
    api_id_s, api_hash, session_str = _load_vc_creds()
    if not (api_id_s.isdigit() and api_hash and session_str):
        _vc_init_error = "missing_credentials"
        logger.info("Voice chat assistant not configured (use /vcset in private dev chat or env vars)")
        return False
    if _looks_like_telethon(session_str):
        _vc_init_error = "telethon_session_detected: تحتاج جلسة Pyrogram v2 وليس Telethon"
        logger.warning("Voice chat assistant skipped (%s)", _vc_init_error)
        return False
    if _pyro_app:
        try:
            await _pyro_app.stop()
        except Exception:
            pass
    try:
        api_id = int(api_id_s)
        _pyro_app = PyroClient(
            name="banshield_vc_assistant",
            api_id=api_id,
            api_hash=api_hash,
            session_string=session_str,
            in_memory=True,
            workers=4,
            max_concurrent_transmissions=1,
        )
        _tgcalls = PyTgCalls(_pyro_app)

        @_tgcalls.on_update()
        async def _on_vc_update(_client: Any, update: Any) -> None:
            cls_name = update.__class__.__name__
            if "Ended" in cls_name or "StreamAudioEnded" in cls_name:
                cid = getattr(update, "chat_id", None)
                if cid is not None:
                    await _play_next(int(cid), notify_end=True)

        await _pyro_app.start()
        try:
            _ame = await _pyro_app.get_me()
            _assistant_id = int(getattr(_ame, "id", 0) or 0)
        except Exception:
            pass
        await _tgcalls.start()
        _vc_ready = True
        logger.info("Voice chat assistant started (id=%s)", _assistant_id)
        return True
    except Exception as err:
        _vc_init_error = _format_exc_short(err)
        logger.warning("Voice chat assistant failed to start: %s", _vc_init_error, exc_info=True)
        _vc_ready = False
        return False


async def stop_vc_client() -> None:
    global _vc_ready
    _vc_ready = False
    for q in _queues.values():
        while q:
            _cleanup_track(q.popleft())
    for t in list(_current.values()):
        _cleanup_track(t)
    _current.clear()
    _paused.clear()
    _muted.clear()
    _last_card_msg.clear()
    if _pyro_app:
        try:
            await _pyro_app.stop()
        except Exception:
            pass


def _cleanup_track(track: VCTrack | None) -> None:
    if track and track.tmp_dir is not None:
        shutil.rmtree(track.tmp_dir, ignore_errors=True)


_AUDIO_EXTS = {".mp3", ".ogg", ".oga", ".m4a", ".wav", ".opus", ".flac", ".aac", ".webm"}


def _format_exc_short(err: BaseException) -> str:
    """Return concise exception type, message, and last 2 traceback frames for DEV diagnostics."""
    base = f"{type(err).__name__}: {err}"
    tb = traceback.extract_tb(err.__traceback__) if err.__traceback__ else []
    if not tb:
        return base[:280]
    frames = [f"{Path(f.filename).name}:{f.lineno}({f.name})" for f in tb[-2:]]
    return f"{base} @ {' -> '.join(frames)}"[:360]


def _build_media_stream(target: str | Path, start_at: int = 0, is_live: bool = False, force_audio_only: bool = False) -> Any:
    kwargs: dict[str, Any] = {}
    if is_live:
        kwargs["ffmpeg_parameters"] = "-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5"
    elif start_at > 0:
        kwargs["ffmpeg_parameters"] = f"-ss {start_at}"
    flags = getattr(MediaStream, "Flags", None)
    ignore_flag = getattr(flags, "IGNORE", None) if flags is not None else None
    # Always stream audio-only (even for video files) to stay ultra-light on low-spec hosting
    if ignore_flag is not None:
        kwargs["video_flags"] = ignore_flag
    try:
        return MediaStream(str(target), **kwargs)
    except TypeError:
        kwargs.pop("video_flags", None)
        return MediaStream(str(target), **kwargs)


async def _play_stream(chat_id: int, track: VCTrack, start_at: int = 0, force_audio_only: bool = False) -> None:
    if track.is_live and track.stream_url:
        track.offset_sec = 0.0
        track.started_at = time.monotonic()
        stream = _build_media_stream(track.stream_url, start_at=0, is_live=True, force_audio_only=True)
        await _tgcalls.play(chat_id, stream)
        return
    if not track.file_path.exists() or track.file_path.stat().st_size <= 0:
        raise FileNotFoundError(f"VC media file missing or empty: {track.file_path}")
    track.offset_sec = float(max(0, start_at))
    track.started_at = time.monotonic()
    stream = _build_media_stream(track.file_path, start_at=start_at, is_live=False, force_audio_only=force_audio_only)
    await _tgcalls.play(chat_id, stream)


async def _leave_call_safe(chat_id: int) -> None:
    try:
        if _tgcalls and _vc_ready:
            await _tgcalls.leave_call(chat_id)
            logger.info("Assistant left voice chat chat=%s", chat_id)
    except Exception as err:
        logger.debug("leave_call ignored chat=%s: %s", chat_id, err)


async def _play_next(chat_id: int, notify_end: bool = False) -> None:
    nxt: VCTrack | None = None
    async with _lock:
        old = _current.pop(chat_id, None)
        _cleanup_track(old)
        _paused[chat_id] = False
        _muted[chat_id] = False
        q = _queues.get(chat_id)
        if not q:
            card_id = _last_card_msg.pop(chat_id, None)
            await _leave_call_safe(chat_id)
        else:
            card_id = None
            nxt = q.popleft()
            _current[chat_id] = nxt
            try:
                await _play_stream(chat_id, nxt, start_at=0)
            except Exception as err:
                logger.warning("vc play_next failed chat=%s: %s", chat_id, _format_exc_short(err), exc_info=True)
                _cleanup_track(_current.pop(chat_id, None))
                nxt = None
                await _leave_call_safe(chat_id)

    bot = _bot_ref
    if not bot:
        return
    if nxt is not None:
        await _send_vc_card(bot, chat_id, nxt, pos=0)
        return
    if card_id:
        try:
            await bot.edit_message_reply_markup(chat_id=chat_id, message_id=card_id, reply_markup=None)
        except TelegramAPIError:
            pass
    if notify_end:
        try:
            await _delete_vc_card(bot, chat_id)
            await bot.send_message(
                chat_id=chat_id,
                text=f"{_ce('check_blue')} <b>{_BRAND}</b>\n{_vct('vc_ended', _vc_glang(chat_id))}",
            )
        except TelegramAPIError:
            pass


_last_vc_play_error: str = ""


def _progress_bar(elapsed: int, total: int, width: int = 10) -> str:
    if total <= 0:
        return "▬" * width
    ratio = max(0.0, min(1.0, elapsed / total))
    filled = int(round(ratio * width))
    return "▰" * filled + "▱" * (width - filled)


def _pkg_version(name: str) -> str:
    try:
        from importlib.metadata import version
        return version(name)
    except Exception:
        return "n/a"


async def _enqueue_and_play(chat_id: int, track: VCTrack) -> int:
    """Returns 0 if playing immediately, or queue position (>=1). Retries once on transient connect errors."""
    global _last_vc_play_error
    async with _lock:
        if chat_id in _current:
            _queues.setdefault(chat_id, deque()).append(track)
            return len(_queues[chat_id])
        _current[chat_id] = track
        _paused[chat_id] = False
        _muted[chat_id] = False
        last_err: Exception | None = None
        for attempt in range(3):
            try:
                await _play_stream(chat_id, track, start_at=0, force_audio_only=(attempt == 2 and track.is_video))
                _last_vc_play_error = ""
                return 0
            except Exception as err:
                last_err = err
                err_name = type(err).__name__
                err_short = _format_exc_short(err)
                _last_vc_play_error = err_short
                is_transient = err_name in {"TelegramServerError", "TimeoutError", "OSError"} or "connect_call" in err_short.lower()
                if attempt < 2 and is_transient:
                    wait_s = 1.5 if attempt == 0 else 2.5
                    logger.warning("vc play transient error (attempt %d/3, retrying in %.1fs) chat=%s: %s", attempt + 1, wait_s, chat_id, err_short)
                    await _leave_call_safe(chat_id)
                    await asyncio.sleep(wait_s)
                    continue
                logger.warning("vc play failed chat=%s: %s", chat_id, err_short, exc_info=True)
                break
        _cleanup_track(_current.pop(chat_id, None))
        if last_err is not None:
            raise last_err
        raise RuntimeError("VC play failed unexpectedly")


async def _lift_assistant_restrictions(bot: Bot, chat_id: int) -> None:
    """Best-effort lift of ban AND any chat restrictions on the assistant account."""
    if not _assistant_id:
        return
    try:
        await bot.unban_chat_member(chat_id, _assistant_id, only_if_banned=True)
        logger.info("Assistant unbanned chat=%s", chat_id)
    except TelegramAPIError:
        pass
    try:
        await bot.restrict_chat_member(chat_id, _assistant_id, permissions=_full_member_permissions())
        logger.info("Assistant restrictions lifted chat=%s", chat_id)
    except TelegramAPIError:
        pass


async def _join_assistant_via_invite(bot: Bot, chat_id: int) -> tuple[bool, str]:
    """Create a 1-use invite link, join with assistant, then revoke the link immediately."""
    inv_link: str | None = None
    try:
        inv = await bot.create_chat_invite_link(chat_id, member_limit=1, name="SURAAKI Audio")
        inv_link = inv.invite_link
    except TelegramAPIError as err:
        logger.warning("create_chat_invite_link failed chat=%s: %s", chat_id, err)
        return False, "تأكد إن البوت مشرف وعندو صلاحية دعوة المستخدمين وحظر/فك حظر."

    try:
        await _pyro_app.join_chat(inv_link)
        logger.info("Assistant joined via invite link chat=%s", chat_id)
        return True, ""
    except Exception as first_err:
        low = str(first_err).lower()
        if "already" in low or "participant" in low:
            return True, ""
        if "banned" in low or "kicked" in low or "restricted" in low or "forbidden" in low:
            await _lift_assistant_restrictions(bot, chat_id)
            await asyncio.sleep(0.5)
            try:
                await _pyro_app.join_chat(inv_link)
                logger.info("Assistant joined on retry after unban chat=%s", chat_id)
                return True, ""
            except Exception as retry_err:
                logger.warning("Assistant retry join failed chat=%s: %s", chat_id, retry_err)
                return False, "الحساب المساعد محظور وما قدرتش نفكّ حظرو — تأكد إن البوت عندو صلاحية فك الحظر ودعوة المستخدمين."
        logger.warning("Assistant join failed chat=%s: %s", chat_id, first_err)
        return False, "تأكد إن البوت عندو صلاحية إضافة مستخدمين في المجموعة."
    finally:
        if inv_link:
            try:
                await bot.revoke_chat_invite_link(chat_id, inv_link)
            except TelegramAPIError:
                pass


async def _ensure_assistant_in_chat(bot: Bot, chat_id: int) -> tuple[bool, str]:
    """Auto-unban, auto-unrestrict, auto-join (1-use invite link), and auto-promote assistant."""
    if not _pyro_app or not _assistant_id:
        return True, ""
    in_chat = False
    is_admin = False
    is_banned = False
    is_restricted = False
    try:
        cm = await bot.get_chat_member(chat_id, _assistant_id)
        status = str(getattr(cm, "status", "")).lower()
        in_chat = status in {"member", "administrator", "creator", "restricted"}
        is_admin = status in {"administrator", "creator"}
        is_banned = status == "kicked"
        is_restricted = status == "restricted"
    except TelegramAPIError:
        in_chat = False

    if is_banned:
        try:
            await bot.unban_chat_member(chat_id, _assistant_id, only_if_banned=True)
            logger.info("Assistant auto-unbanned chat=%s", chat_id)
        except TelegramAPIError as err:
            return False, f"الحساب المساعد محظور وما قدرتش نفكّ حظرو ({err})"

    if is_restricted:
        try:
            await bot.restrict_chat_member(chat_id, _assistant_id, permissions=_full_member_permissions())
            logger.info("Assistant auto-unrestricted chat=%s", chat_id)
        except TelegramAPIError:
            pass

    if not in_chat:
        joined, reason = await _join_assistant_via_invite(bot, chat_id)
        if not joined:
            return False, reason
        in_chat = True

    if in_chat and not is_admin:
        try:
            await bot.promote_chat_member(
                chat_id=chat_id,
                user_id=_assistant_id,
                can_manage_video_chats=True,
                can_invite_users=False,
                can_delete_messages=False,
                can_restrict_members=False,
                can_pin_messages=False,
                can_change_info=False,
            )
            logger.info("Assistant auto-promoted for VC chat=%s", chat_id)
        except TelegramAPIError:
            pass
    return in_chat, ""


async def _download_replied_media(bot: Bot, message: Message) -> VCTrack | None:
    reply = message.reply_to_message
    if not reply or not (reply.audio or reply.voice or reply.video or reply.video_note or reply.animation):
        return None
    is_vid = bool(reply.video or reply.video_note or reply.animation)
    media = reply.audio or reply.voice or reply.video or reply.video_note or reply.animation
    default_title = "فيديو" if is_vid else "مقطع صوتي"
    title = (getattr(media, "title", None) or getattr(media, "file_name", None) or default_title)[:80]
    artist = (getattr(media, "performer", None) or ("SURAAKI Video" if is_vid else "SURAAKI Audio"))[:60]
    dur = int(getattr(media, "duration", 0) or 0)
    ext = ".mp3" if reply.audio else (".ogg" if reply.voice else ".mp4")

    tmp_dir = Path(tempfile.mkdtemp(prefix="banshield_vc_"))
    target = tmp_dir / f"track{ext}"
    downloaded = False
    try:
        fi = await bot.get_file(media.file_id)
        if fi.file_path:
            await bot.download_file(fi.file_path, destination=target)
            downloaded = target.exists() and target.stat().st_size > 0
    except Exception as err:
        logger.warning("vc bot.download_file failed (trying userbot fallback): %s", err)

    if not downloaded and _pyro_app is not None and _vc_ready:
        try:
            pm = await _pyro_app.get_messages(reply.chat.id, reply.message_id)
            if pm:
                res_p = await asyncio.wait_for(_pyro_app.download_media(pm, file_name=str(target)), timeout=45.0)
                downloaded = bool(res_p and target.exists() and target.stat().st_size > 0)
        except Exception as perr:
            logger.warning("vc userbot download fallback failed: %s", perr)

    if not downloaded:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return None
    requester = message.from_user.full_name if message.from_user else "عضو"
    return VCTrack(
        title=title, artist=artist, duration_sec=dur, file_path=target,
        requester=requester, tmp_dir=tmp_dir, request_msg_id=message.message_id,
        is_video=is_vid,
    )


async def _download_search_for_vc(query: str, requester: str, req_msg_id: int) -> VCTrack | None:
    """Fast VC audio resolver: local music_cache first, then SoundCloud -> Audius -> Bandcamp (zero YouTube/cookies)."""
    try:
        from music_bot import (
            _cache_search,
            _search_audius,
            _search_bandcamp,
            _search_ytdlp,
            _try_audius_fast,
            _try_bandcamp_fast,
            _try_soundcloud_fast,
        )
    except Exception as imp_err:
        logger.warning("vc music_bot import failed: %s", imp_err)
        return None

    # 1. Instant local music_cache hit via Telegram file_id (no scraping!)
    if _bot_ref is not None:
        try:
            hits = _cache_search(query, limit=1)
            if hits:
                _ckey, c_fid, c_title, c_artist, c_dur, _c_art = hits[0]
                fi = await asyncio.wait_for(_bot_ref.get_file(c_fid), timeout=10)
                if fi.file_path:
                    tmp_dir = Path(tempfile.mkdtemp(prefix="banshield_vc_"))
                    ext = Path(fi.file_path).suffix or ".mp3"
                    target = tmp_dir / f"track{ext}"
                    await asyncio.wait_for(_bot_ref.download_file(fi.file_path, destination=target), timeout=20)
                    if target.exists() and target.stat().st_size > 2048:
                        logger.info("vc cache HIT title=%s", c_title[:40])
                        return VCTrack(
                            title=c_title or query, artist=c_artist or "", duration_sec=c_dur or 0,
                            file_path=target, requester=requester, tmp_dir=tmp_dir, request_msg_id=req_msg_id,
                        )
                    shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception as cerr:
            logger.warning("vc cache download failed: %s", cerr)

    # 2. Live online search (SoundCloud -> Audius -> Bandcamp)
    tracks = await _search_ytdlp("scsearch", query, "soundcloud", limit=2, use_cookies=False)
    if not tracks:
        tracks = await _search_audius(query, limit=2)
    if not tracks:
        tracks = await _search_bandcamp(query, limit=2)
    if not tracks:
        return None
    t = tracks[0]

    raw = b""
    dur = t.duration_sec
    ext = ".mp3"
    if t.source == "soundcloud":
        raw, r_dur, r_ext, _ = await _try_soundcloud_fast(t.url, query)
        if raw:
            dur, ext = r_dur or dur, r_ext
    if not raw and t.source == "audius":
        raw, r_dur, r_ext, _ = await _try_audius_fast(t.url, query)
        if raw:
            dur, ext = r_dur or dur, r_ext
    if not raw:
        raw, r_dur, r_ext, _ = await _try_audius_fast("", query)
        if raw:
            dur, ext = r_dur or dur, r_ext
    if not raw:
        raw, r_dur, r_ext, _ = await _try_bandcamp_fast(t.url if t.source == "bandcamp" else "", query)
        if raw:
            dur, ext = r_dur or dur, r_ext
    if not raw:
        return None

    tmp_dir = Path(tempfile.mkdtemp(prefix="banshield_vc_"))
    target = tmp_dir / f"track{ext}"
    target.write_bytes(raw)
    return VCTrack(
        title=t.title, artist=t.artist, duration_sec=dur, file_path=target,
        requester=requester, tmp_dir=tmp_dir, request_msg_id=req_msg_id,
    )


def _now_playing_text(track: VCTrack, pos: int = 0, lang: str = "ar") -> str:
    dur_txt = "LIVE" if track.is_live else _fmt_dur(track.duration_sec)
    if pos > 0:
        return (
            f"{_ce('sparkle')} <b>{_BRAND}</b>\n"
            f"<code>{_DIV}</code>\n"
            f"<blockquote>"
            f"{_ce('star_gold')} <b>{_vct('vc_queued_pos', lang, pos=pos)}</b>\n"
            f"{_ce('bolt_blue')} <b>{_vct('vc_track', lang)} :</b> {_esc(track.title)}\n"
            f"{_ce('clock')} <b>{_vct('vc_duration', lang)} :</b> <code>{dur_txt}</code>\n"
            f"{_ce('user')} <b>{_vct('vc_requested', lang)} :</b> {_esc(track.requester)}"
            f"</blockquote>"
        )
    return (
        f"{_ce('sparkle')} <b>{_BRAND}</b>\n"
        f"<code>{_DIV}</code>\n"
        f"<blockquote>"
        f"{_ce('bolt_blue')} <b>{_vct('vc_track', lang)} :</b> {_esc(track.title)}\n"
        f"{_ce('clock')} <b>{_vct('vc_duration', lang)} :</b> <code>{dur_txt}</code>\n"
        f"{_ce('user')} <b>{_vct('vc_requested', lang)} :</b> {_esc(track.requester)}"
        f"</blockquote>"
    )


async def _reply_banner(message: Message, caption: str, kb: InlineKeyboardMarkup | None, filename: str = "suraaki_vc.jpg") -> Message:
    if _VC_BANNER_BYTES:
        try:
            return await message.reply_photo(
                photo=BufferedInputFile(_VC_BANNER_BYTES, filename=filename),
                caption=caption,
                reply_markup=kb,
            )
        except TelegramAPIError:
            try:
                return await message.reply_photo(
                    photo=BufferedInputFile(_VC_BANNER_BYTES, filename=filename),
                    caption=caption,
                    reply_markup=_strip_kb(kb),
                )
            except TelegramAPIError:
                pass
    try:
        return await message.reply(caption, reply_markup=kb)
    except TelegramAPIError:
        return await message.reply(caption, reply_markup=_strip_kb(kb))


async def _send_usage_card(message: Message) -> None:
    caption = (
        f"{_ce('sparkle')} <b>{_BRAND}</b>\n"
        f"<code>{_DIV}</code>\n"
        f"<blockquote>"
        f"{_ce('bolt_blue')} <b>الاستخدام :</b> <code>تشغيل</code> + اسم الأغنية أو الرابط\n"
        f"{_ce('check_blue')} أو ردّ على أي ملف <b>صوتي / بصمة / فيديو</b> بكلمة <code>تشغيل</code>"
        f"</blockquote>\n"
        f"{_ce('star_gold')} مثال : <code>تشغيل على باب سيما</code>"
    )
    await _reply_banner(message, caption, _close_only_kb(message.chat.id), filename="suraaki_usage.jpg")


_vc_tickers: dict[int, asyncio.Task[Any]] = {}


def _stop_vc_ticker(chat_id: int) -> None:
    t = _vc_tickers.pop(chat_id, None)
    if t and not t.done():
        t.cancel()


_VC_BANNERS_DIR = Path(__file__).resolve().parent / "assets" / "vc_banners"
_last_banner_choice: dict[int, str] = {}


def _pick_vc_banner_bytes(chat_id: int) -> tuple[bytes, str]:
    """Pick a rotating banner from assets/vc_banners/ (never repeating the same image twice in a row)."""
    files: list[Path] = []
    if _VC_BANNERS_DIR.is_dir():
        files = sorted(
            p for p in _VC_BANNERS_DIR.iterdir()
            if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png")
        )
    if files:
        prev = _last_banner_choice.get(chat_id, "")
        pool = [p for p in files if p.name != prev] or files
        chosen = random.choice(pool)
        _last_banner_choice[chat_id] = chosen.name
        try:
            return chosen.read_bytes(), chosen.name
        except OSError:
            pass
    return _VC_BANNER_BYTES, "suraaki_live.jpg"


async def _delete_vc_card(bot: Bot | None, chat_id: int) -> None:
    """Stop the 5s ticker and delete the active VC player card message."""
    _stop_vc_ticker(chat_id)
    mid = _last_card_msg.pop(chat_id, None)
    if bot is not None and mid:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=int(mid))
        except TelegramAPIError:
            pass


async def _vc_ticker_loop(bot: Bot, chat_id: int, message_id: int) -> None:
    """Update the live middle timer button every 5 seconds (0:05, 0:10, 0:15, ...)."""
    try:
        last_step = -1
        while True:
            await asyncio.sleep(5)
            cur = _current.get(chat_id)
            if not cur:
                break
            if _paused.get(chat_id, False):
                continue
            step = (_vc_elapsed(chat_id) // 5) * 5
            if step == last_step:
                continue
            last_step = step
            try:
                await bot.edit_message_reply_markup(
                    chat_id=chat_id,
                    message_id=message_id,
                    reply_markup=_vc_controls_kb(chat_id),
                )
            except TelegramAPIError as err:
                msg_l = str(err).lower()
                if "message to edit not found" in msg_l or "chat not found" in msg_l:
                    break
                if "not modified" not in msg_l:
                    try:
                        await bot.edit_message_reply_markup(
                            chat_id=chat_id,
                            message_id=message_id,
                            reply_markup=_strip_kb(_vc_controls_kb(chat_id)),
                        )
                    except TelegramAPIError:
                        await asyncio.sleep(2)
    except asyncio.CancelledError:
        pass
    finally:
        if _vc_tickers.get(chat_id) is asyncio.current_task():
            _vc_tickers.pop(chat_id, None)


async def _send_vc_card(bot: Bot, chat_id: int, track: VCTrack, pos: int = 0) -> None:
    if pos == 0:
        await _delete_vc_card(bot, chat_id)
    caption = _now_playing_text(track, pos, lang=_vc_glang(chat_id))
    kb = _vc_controls_kb(chat_id) if pos == 0 else None
    sent: Message | None = None
    banner_bytes, banner_fn = _pick_vc_banner_bytes(chat_id) if pos == 0 else (b"", "suraaki_live.jpg")
    if banner_bytes and pos == 0:
        try:
            sent = await bot.send_photo(
                chat_id=chat_id,
                photo=BufferedInputFile(banner_bytes, filename=banner_fn),
                caption=caption,
                reply_markup=kb,
                reply_to_message_id=track.request_msg_id or None,
                allow_sending_without_reply=True,
            )
        except TelegramAPIError:
            try:
                sent = await bot.send_photo(
                    chat_id=chat_id,
                    photo=BufferedInputFile(banner_bytes, filename=banner_fn),
                    caption=caption,
                    reply_markup=_strip_kb(kb),
                    reply_to_message_id=track.request_msg_id or None,
                    allow_sending_without_reply=True,
                )
            except TelegramAPIError:
                sent = None
    if sent is None:
        try:
            sent = await bot.send_message(
                chat_id=chat_id,
                text=caption,
                reply_markup=kb,
                reply_to_message_id=track.request_msg_id or None,
                allow_sending_without_reply=True,
            )
        except TelegramAPIError:
            sent = await bot.send_message(
                chat_id=chat_id,
                text=caption,
                reply_markup=_strip_kb(kb),
            )
    if sent is not None and pos == 0:
        _last_card_msg[chat_id] = sent.message_id
        _stop_vc_ticker(chat_id)
        _vc_tickers[chat_id] = asyncio.create_task(_vc_ticker_loop(bot, chat_id, sent.message_id))


# ──────────────────── Group-Only Interactive Commands Menu ────────────────────

@vc_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    Command("commands", "music"),
)
@vc_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.text.regexp(r"^\s*(?:ال[اأ]وامر|[اأ]وامر)\s*$"),
)
async def on_vc_commands_menu(message: Message) -> None:
    await _reply_banner(message, _menu_text("main"), _menu_main_kb(message.chat.id), filename="suraaki_menu.jpg")


@vc_router.callback_query(F.data.startswith("vcm:"))
async def on_vc_menu_callback(callback: CallbackQuery) -> None:
    if not callback.data or not callback.message:
        await callback.answer()
        return
    parts = callback.data.split(":")
    section = parts[1] if len(parts) > 1 else "main"
    cid = int(parts[2]) if len(parts) > 2 and parts[2].lstrip("-").isdigit() else callback.message.chat.id

    if section == "dev" and callback.from_user.id != _DEV_ID:
        await callback.answer("هذا القسم مخصّص للمطوّر فقط.", show_alert=True)
        return

    await callback.answer()
    text = _menu_text(section)
    kb = _menu_main_kb(cid) if section == "main" else _menu_back_kb(cid)
    try:
        if callback.message.photo:
            await callback.message.edit_caption(caption=text, reply_markup=kb)
        else:
            await callback.message.edit_text(text=text, reply_markup=kb)
    except TelegramAPIError:
        try:
            if callback.message.photo:
                await callback.message.edit_caption(caption=text, reply_markup=_strip_kb(kb))
            else:
                await callback.message.edit_text(text=text, reply_markup=_strip_kb(kb))
        except TelegramAPIError:
            pass


# ──────────────────── Group-Only Extra Working Commands ────────────────────

@vc_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.text.regexp(r"^\s*تحديث\s*$"),
)
async def on_vc_refresh_admins(message: Message, bot: Bot) -> None:
    global _bot_ref
    _bot_ref = bot
    try:
        admins = await bot.get_chat_administrators(message.chat.id)
        _admin_cache[message.chat.id] = (time.monotonic(), {a.user.id for a in admins})
        await message.reply(f"{_ce('check_blue')} <b>{_BRAND}</b>\nتم تحديث ذاكرة المشرفين بنجاح.")
    except TelegramAPIError:
        await message.reply(f"{_ce('warn')} تعذّر تحديث قائمة المشرفين.")


@vc_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.text.regexp(r"^\s*ال[اأ]غاني\s*$"),
)
async def on_vc_queue_list(message: Message) -> None:
    cid = message.chat.id
    cur = _current.get(cid)
    q = _queues.get(cid)
    if not cur and not q:
        await message.reply(f"{_ce('warn')} قائمة الانتظار فارغة حالياً.")
        return
    lines: list[str] = [f"{_ce('sparkle')} <b>{_BRAND}</b>", f"<code>{_DIV}</code>"]
    if cur:
        lines.append(f"{_ce('bolt_blue')} <b>يشتغل الآن :</b> {_esc(cur.title[:45])} (<code>{_fmt_dur(_vc_elapsed(cid))} / {_fmt_dur(cur.duration_sec)}</code>)")
    if q:
        lines.append("")
        lines.append(f"{_ce('doc')} <b>في الانتظار :</b>")
        for i, t in enumerate(list(q)[:10], 1):
            lines.append(f"  {i}. {_esc(t.title[:40])} (<code>{_fmt_dur(t.duration_sec)}</code>)")
    await message.reply("\n".join(lines))


@vc_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.text.regexp(r"^\s*بنك\s*$"),
)
async def on_vc_ping(message: Message) -> None:
    t0 = time.monotonic()
    sent = await message.reply(f"{_ce('dots')} جارٍ قياس السرعة...")
    ms = int((time.monotonic() - t0) * 1000)
    vc_state = f"{_ce('check_blue')} متصل" if _vc_ready else f"{_ce('warn')} غير مفعّل"
    active_calls = len(_current)
    await sent.edit_text(
        f"{_ce('sparkle')} <b>{_BRAND}</b>\n"
        f"<code>{_DIV}</code>\n"
        f"<blockquote>"
        f"{_ce('bolt_blue')} <b>السرعة :</b> <code>{ms}ms</code>\n"
        f"{_ce('shield')} <b>المساعد :</b> {vc_state}\n"
        f"{_ce('clock')} <b>المكالمات النشطة :</b> <code>{active_calls}</code>"
        f"</blockquote>"
    )


@vc_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.text.regexp(r"^\s*(تقديم|رجوع)\s+(\d+)\s*$"),
)
async def on_vc_seek_cmd(message: Message) -> None:
    if not message.text or not _vc_ready:
        return
    cid = message.chat.id
    cur = _current.get(cid)
    if not cur:
        await message.reply(f"{_ce('warn')} ما فمّاش تشغيل حالياً في المكالمة.")
        return
    parts = message.text.strip().split()
    direction, secs = parts[0], max(1, min(600, int(parts[1])))
    now_pos = _vc_elapsed(cid)
    new_pos = min(cur.duration_sec or (now_pos + secs), now_pos + secs) if direction == "تقديم" else max(0, now_pos - secs)
    try:
        await _play_stream(cid, cur, start_at=new_pos)
        _paused[cid] = False
        await message.reply(
            f"{_ce('check_blue')} تم {direction} المقطع إلى <code>{_fmt_dur(new_pos)}</code>.",
            reply_markup=_vc_controls_kb(cid),
        )
    except Exception:
        await message.reply(f"{_ce('warn')} تعذّر تعديل وقت المقطع.")


# ──────────────────── Main Group-Only Play Handler ────────────────────

@vc_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.text.regexp(r"^\s*تشغيل(?:\s+(.+))?\s*$"),
)
async def on_vc_play(message: Message, bot: Bot) -> None:
    global _bot_ref
    _bot_ref = bot
    if not message.text or not message.from_user:
        return

    parts = message.text.strip().split(maxsplit=1)
    query = parts[1].strip() if len(parts) > 1 else ""
    reply = message.reply_to_message
    has_reply_media = bool(reply and (reply.audio or reply.voice or reply.video or reply.video_note or reply.animation))

    if not query and not has_reply_media:
        await _send_usage_card(message)
        return

    if not _vc_ready:
        if message.from_user.id == _DEV_ID and _vc_init_error:
            await message.reply(
                f"{_ce('warn')} ميزة المكالمة مش مفعّلة حالياً.\n"
                f"{_ce('bolt_blue')} <code>{_esc(_vc_init_error[:280])}</code>"
            )
        else:
            await message.reply(
                f"{_ce('warn')} ميزة المكالمة غير مفعّلة حالياً."
            )
        return

    status = await message.reply(
        f"{_ce('loading')} <b>{_BRAND}</b> {_ce('music_note')}\n"
        f"{_ce('wave_green')} {_vct('vc_preparing', _vc_glang(message.chat.id))}"
    )

    joined, reason = await _ensure_assistant_in_chat(bot, message.chat.id)
    if not joined:
        await status.edit_text(f"{_ce('close')} ما قدرتش نضيف الحساب المساعد.\n{_ce('warn')} {_esc(reason)}")
        return

    track: VCTrack | None = None
    if has_reply_media:
        track = await _download_replied_media(bot, message)
    else:
        track = await _download_search_for_vc(query, message.from_user.full_name, message.message_id)

    if not track:
        await status.edit_text(f"{_ce('close')} تعذّر تجهيز المقطع الصوتي للمكالمة.")
        return

    try:
        pos = await _enqueue_and_play(message.chat.id, track)
    except Exception as err:
        low = str(err).lower()
        dev_note = f"\n{_ce('doc')} <code>{_esc(_format_exc_short(err))}</code>" if message.from_user.id == _DEV_ID else ""
        err_short_low = _format_exc_short(err).lower()
        if "no active" in low or "groupcall" in low or "not found" in low:
            await status.edit_text(
                f"{_ce('warn')} <b>{_BRAND}</b>\n"
                f"{_vct('vc_no_call', _vc_glang(message.chat.id))}{dev_note}"
            )
        elif "telegramservererror" in err_short_low and "connect_call" in err_short_low:
            dev_hint = (
                f"\n{_ce('bolt_blue')} <b>التشخيص :</b> اتصال MTProto نجح، لكن ربط الصوت WebRTC/UDP فشل (قد تكون الاستضافة تمنع UDP أو ضغط مؤقت من تلغرام)."
                if message.from_user.id == _DEV_ID else ""
            )
            # If py-tgcalls actually joined the group call despite the server error, still render the VC controls card
            still_in_call = False
            try:
                if _tgcalls and _vc_ready:
                    calls = getattr(_tgcalls, "calls", None)
                    if isinstance(calls, dict) and message.chat.id in calls:
                        still_in_call = True
            except Exception:
                pass
            if still_in_call:
                _current[message.chat.id] = track
                _paused[message.chat.id] = False
                _muted[message.chat.id] = False
                try:
                    await status.delete()
                except TelegramAPIError:
                    pass
                await _send_vc_card(bot, message.chat.id, track, 0)
                return
            await status.edit_text(
                f"{_ce('warn')} <b>{_BRAND}</b>\n"
                f"{_vct('vc_connect_fail', _vc_glang(message.chat.id))}{dev_hint}{dev_note}"
            )
        else:
            await status.edit_text(
                f"{_ce('close_red')} تعذّر الدخول للمكالمة.\n"
                f"{_ce('warn')} تأكد إن المكالمة مفتوحة وإن الحساب المساعد داخل المجموعة.{dev_note}"
            )
        return

    try:
        await status.delete()
    except TelegramAPIError:
        pass
    await _send_vc_card(bot, message.chat.id, track, pos)


# ──────────────────── Group-Only Text Playback Controls ────────────────────

@vc_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.text.regexp(r"^\s*(?:وقف|توقف|توقف\s+مؤقت|ايقاف\s+مؤقت|كمل|كملي|استئناف|تخطي|ايقاف|إيقاف|انهاء|إنهاء|اسكت|كافي|كتم|الغاء\s+الكتم)\s*$"),
)
async def on_vc_text_control(message: Message, bot: Bot) -> None:
    global _bot_ref
    _bot_ref = bot
    if not message.text or not _vc_ready:
        return
    t = message.text.strip()
    cid = message.chat.id
    try:
        if t in {"وقف", "توقف"} or "مؤقت" in t:
            cur = _current.get(cid)
            if cur and not _paused.get(cid):
                cur.offset_sec += time.monotonic() - cur.started_at
            await _tgcalls.pause(cid)
            _paused[cid] = True
            await message.reply(f"{_ce('dots')} تم إيقاف التشغيل مؤقتاً.", reply_markup=_vc_controls_kb(cid))
        elif t in {"كمل", "كملي", "استئناف"}:
            cur = _current.get(cid)
            if cur and _paused.get(cid):
                cur.started_at = time.monotonic()
            await _tgcalls.resume(cid)
            _paused[cid] = False
            await message.reply(f"{_ce('check_blue')} تم استئناف التشغيل.", reply_markup=_vc_controls_kb(cid))
        elif t == "كتم":
            await _tgcalls.mute(cid)
            _muted[cid] = True
            await message.reply(f"{_ce('warn')} تم كتم صوت المساعد.", reply_markup=_vc_controls_kb(cid))
        elif "الغاء" in t:
            await _tgcalls.unmute(cid)
            _muted[cid] = False
            await message.reply(f"{_ce('shield')} تم إلغاء الكتم.", reply_markup=_vc_controls_kb(cid))
        elif t == "تخطي":
            await _play_next(cid, notify_end=True)
            await message.reply(f"{_ce('refresh')} {_vct('vc_skipped', _vc_glang(message.chat.id))}")
        elif t in {"ايقاف", "إيقاف", "انهاء", "إنهاء", "اسكت", "كافي"}:
            async with _lock:
                q = _queues.pop(cid, None)
                if q:
                    while q:
                        _cleanup_track(q.popleft())
                _cleanup_track(_current.pop(cid, None))
                _paused[cid] = False
                _muted[cid] = False
                await _delete_vc_card(bot, cid)
            await _leave_call_safe(cid)
            await message.reply(f"{_ce('close')} {_vct('vc_stopped', _vc_glang(message.chat.id))}")
    except Exception as err:
        logger.warning("vc control failed: %s", err)
        await message.reply(f"{_ce('warn')} ما فمّاش تشغيل حالياً في المكالمة.")



@vc_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.text.regexp(r"^\s*(?:شغال\s+ال[اآ]ن|الحالي)\s*$"),
)
async def on_vc_now_playing(message: Message) -> None:
    cid = message.chat.id
    cur = _current.get(cid)
    if not cur:
        await message.reply(f"{_ce('warn')} ما فمّاش تشغيل حالياً في المكالمة.")
        return
    el = _vc_elapsed(cid)
    bar = _progress_bar(el, cur.duration_sec)
    state = "موقوف مؤقتاً" if _paused.get(cid) else ("مكتوم" if _muted.get(cid) else "يشتغل الآن")
    await message.reply(
        f"{_ce('sparkle')} <b>{_BRAND}</b>\n"
        f"<code>{_DIV}</code>\n"
        f"<blockquote>"
        f"{_ce('bolt_blue')} <b>المقطع :</b> {_esc(cur.title[:70])}\n"
        f"{_ce('clock')} <code>{_fmt_dur(el)}</code> {bar} <code>{_fmt_dur(cur.duration_sec)}</code>\n"
        f"{_ce('shield')} <b>الحالة :</b> {state}\n"
        f"{_ce('user')} <b>بطلب :</b> {_esc(cur.requester)}"
        f"</blockquote>",
        reply_markup=_vc_controls_kb(cid),
    )


@vc_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.text.regexp(r"^\s*(?:تفريغ\s+الانتظار|مسح\s+الانتظار)\s*$"),
)
async def on_vc_clear_queue(message: Message) -> None:
    cid = message.chat.id
    cleared = 0
    async with _lock:
        q = _queues.get(cid)
        if q:
            while q:
                _cleanup_track(q.popleft())
                cleared += 1
    if cleared:
        await message.reply(f"{_ce('check_blue')} تم تفريغ <code>{cleared}</code> مقطع من قائمة الانتظار.")
    else:
        await message.reply(f"{_ce('warn')} قائمة الانتظار فارغة أصلاً.")


@vc_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.text.regexp(r"^\s*(?:مستوى|صوت\s+المكالمة)\s+(\d{1,3})\s*$"),
)
async def on_vc_volume(message: Message) -> None:
    if not message.text or not _vc_ready:
        return
    cid = message.chat.id
    if cid not in _current:
        await message.reply(f"{_ce('warn')} ما فمّاش تشغيل حالياً في المكالمة.")
        return
    vol = max(1, min(200, int(message.text.strip().split()[-1])))
    fn = getattr(_tgcalls, "change_volume_call", None) or getattr(_tgcalls, "change_volume", None)
    if fn is None:
        await message.reply(f"{_ce('warn')} التحكم في مستوى الصوت غير مدعوم في نسخة المكتبة الحالية.")
        return
    try:
        await fn(cid, vol)
        await message.reply(f"{_ce('check_blue')} تم ضبط صوت المكالمة على <code>{vol}%</code>.", reply_markup=_vc_controls_kb(cid))
    except Exception as err:
        logger.warning("vc volume failed: %s", err)
        await message.reply(f"{_ce('warn')} تعذّر تعديل مستوى الصوت حالياً.")


# ──────────────────── Inline Control Callbacks ────────────────────

@vc_router.callback_query(F.data.startswith("vc:"))
async def on_vc_callback(callback: CallbackQuery, bot: Bot) -> None:
    global _bot_ref
    _bot_ref = bot
    if not callback.data or not callback.message:
        await callback.answer()
        return
    parts = callback.data.split(":")
    action = parts[1] if len(parts) > 1 else ""
    cid = int(parts[2]) if len(parts) > 2 and parts[2].lstrip("-").isdigit() else callback.message.chat.id

    if action == "close":
        _stop_vc_ticker(cid)
        _last_card_msg.pop(cid, None)
        await callback.answer("تم الإغلاق")
        try:
            await callback.message.delete()
        except TelegramAPIError:
            pass
        return

    if not _vc_ready:
        await callback.answer("المكالمة غير مفعّلة.", show_alert=True)
        return

    try:
        if action in {"toggle", "pause", "resume"}:
            cur = _current.get(cid)
            if _paused.get(cid):
                if cur:
                    cur.started_at = time.monotonic()
                await _tgcalls.resume(cid)
                _paused[cid] = False
                await callback.answer("تم الاستئناف")
            else:
                if cur:
                    cur.offset_sec += time.monotonic() - cur.started_at
                await _tgcalls.pause(cid)
                _paused[cid] = True
                await callback.answer("تم الإيقاف المؤقت")
            await callback.message.edit_reply_markup(reply_markup=_vc_controls_kb(cid))
        elif action == "mute":
            if _muted.get(cid):
                await _tgcalls.unmute(cid)
                _muted[cid] = False
                await callback.answer("تم إلغاء الكتم")
            else:
                await _tgcalls.mute(cid)
                _muted[cid] = True
                await callback.answer("تم كتم الصوت")
            await callback.message.edit_reply_markup(reply_markup=_vc_controls_kb(cid))
        elif action == "replay":
            cur = _current.get(cid)
            if not cur:
                await callback.answer("ما فمّاش تشغيل حالياً.", show_alert=True)
                return
            await _play_stream(cid, cur, start_at=0)
            _paused[cid] = False
            await callback.answer("تمت إعادة المقطع من البداية")
            await callback.message.edit_reply_markup(reply_markup=_vc_controls_kb(cid))
        elif action in {"seekb", "seekf"}:
            cur = _current.get(cid)
            if not cur:
                await callback.answer("ما فمّاش تشغيل حالياً.", show_alert=True)
                return
            if cur.is_live:
                await callback.answer("هذا بث مباشر — ما يتقدّمش.", show_alert=True)
                return
            now_pos = _vc_elapsed(cid)
            new_pos = max(0, now_pos - 15) if action == "seekb" else min(cur.duration_sec or (now_pos + 15), now_pos + 15)
            await _play_stream(cid, cur, start_at=new_pos)
            _paused[cid] = False
            await callback.answer(f"الوقت: {_fmt_dur(new_pos)}")
            await callback.message.edit_reply_markup(reply_markup=_vc_controls_kb(cid))
        elif action == "time":
            cur = _current.get(cid)
            if not cur:
                await callback.answer("ما فمّاش تشغيل حالياً.", show_alert=True)
                return
            await callback.answer(f"{_fmt_dur(_vc_elapsed(cid))} / {_fmt_dur(cur.duration_sec)}")
            await callback.message.edit_reply_markup(reply_markup=_vc_controls_kb(cid))
        elif action == "queue":
            q = _queues.get(cid)
            if not q:
                await callback.answer("قائمة الانتظار فارغة حالياً.", show_alert=True)
            else:
                lines = [f"{i+1}. {t.title[:35]} ({_fmt_dur(t.duration_sec)})" for i, t in enumerate(list(q)[:6])]
                await callback.answer("قائمة الانتظار:\n" + "\n".join(lines), show_alert=True)
        elif action == "skip":
            await _play_next(cid, notify_end=True)
            await callback.answer("تم التخطي")
        elif action == "stop":
            async with _lock:
                q = _queues.pop(cid, None)
                if q:
                    while q:
                        _cleanup_track(q.popleft())
                _cleanup_track(_current.pop(cid, None))
                _paused[cid] = False
                _muted[cid] = False
                _last_card_msg.pop(cid, None)
            await _leave_call_safe(cid)
            await callback.answer("تم الإيقاف")
            try:
                await callback.message.delete()
            except TelegramAPIError:
                pass
    except Exception:
        await callback.answer("ما فمّاش تشغيل حالياً.", show_alert=True)



# ──────────────────── Dev-Only Live Radio Broadcast (بث) ────────────────────

_LIVE_RADIO_PRESETS: dict[str, tuple[str, str]] = {
    "قران": ("إذاعة القرآن الكريم", "https://backup.qurango.net/radio/tarateel"),
    "قرآن": ("إذاعة القرآن الكريم", "https://backup.qurango.net/radio/tarateel"),
    "القرآن": ("إذاعة القرآن الكريم", "https://backup.qurango.net/radio/tarateel"),
    "القران": ("إذاعة القرآن الكريم", "https://backup.qurango.net/radio/tarateel"),
    "السعودية": ("إذاعة القرآن الكريم (السعودية)", "https://stream.radiojar.com/0tpy1h0kxtzuv"),
    "مكة": ("إذاعة القرآن الكريم (مكة)", "https://stream.radiojar.com/0tpy1h0kxtzuv"),
    "مصر": ("إذاعة القرآن الكريم (مصر)", "https://stream.radiojar.com/8s5u5tpdtwzuv"),
    "تونس": ("Tunisia Radio", "search:country:Tunisia"),
    "المغرب": ("Morocco Radio", "search:country:Morocco"),
    "الجزائر": ("Algeria Radio", "search:country:Algeria"),
    "الامارات": ("UAE Radio", "search:country:United Arab Emirates"),
    "الإمارات": ("UAE Radio", "search:country:United Arab Emirates"),
    "دبي": ("Dubai Radio", "search:name:dubai"),
}


async def _resolve_live_radio(query: str) -> tuple[str, str, str]:
    """Return (station_name, country_or_source, stream_url) for a live radio query or direct URL."""
    q = (query or "").strip()
    if not q:
        return "", "", ""
    if q.startswith(("http://", "https://")):
        return q.split("/")[-1][:45] or "بث مباشر", "Direct Stream", q

    q_norm = q.lower()
    preset = _LIVE_RADIO_PRESETS.get(q) or _LIVE_RADIO_PRESETS.get(q_norm)
    search_mode = "name"
    search_val = q
    if preset:
        pname, target = preset
        if target.startswith(("http://", "https://")):
            return pname, "بث مباشر", target
        if target.startswith("search:country:"):
            search_mode = "country"
            search_val = target.split(":", 2)[2]
        elif target.startswith("search:name:"):
            search_mode = "name"
            search_val = target.split(":", 2)[2]

    headers = {"User-Agent": "BanShieldAI/v76 (https://t.me/suraakibot)"}
    params = {"limit": "8", "hidebroken": "true", "order": "votes", "reverse": "true"}
    if search_mode == "country":
        api_url = f"https://de1.api.radio-browser.info/json/stations/bycountry/{urllib.parse.quote(search_val, safe='')}"
    else:
        api_url = f"https://de1.api.radio-browser.info/json/stations/byname/{urllib.parse.quote(search_val, safe='')}"

    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
            async with session.get(api_url, params=params, headers=headers) as resp:
                if resp.status != 200:
                    return "", "", ""
                items = await resp.json(content_type=None)
        if not isinstance(items, list):
            return "", "", ""
        for st in items:
            s_url = str(st.get("url_resolved") or st.get("url") or "").strip()
            if s_url.startswith(("http://", "https://")):
                name = str(st.get("name") or q).strip()[:70]
                country = str(st.get("country") or "Live Radio").strip()[:40]
                return name, country, s_url
    except Exception as err:
        logger.warning("live radio resolve failed q=%s: %s", q, err)
    return "", "", ""


def _live_radio_menu_kb(chat_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                _vbtn("قرآن (تراتيل)", f"vcr:قران:{chat_id}", style="success"),
                _vbtn("قرآن (مكة)", f"vcr:مكة:{chat_id}", style="primary"),
            ],
            [
                _vbtn("قرآن (مصر)", f"vcr:مصر:{chat_id}", style="primary"),
                _vbtn("راديو تونس", f"vcr:تونس:{chat_id}", style="primary"),
            ],
            [
                _vbtn("راديو المغرب", f"vcr:المغرب:{chat_id}", style="primary"),
                _vbtn("راديو الجزائر", f"vcr:الجزائر:{chat_id}", style="primary"),
            ],
            [
                _vbtn("‹ إغلاق ›", f"vc:close:{chat_id}", style="danger"),
            ],
        ]
    )


async def _start_live_radio_in_vc(bot: Bot, chat_id: int, query: str, requester: str, req_msg_id: int, status_msg: Message | None = None) -> tuple[bool, str, VCTrack | None]:
    if not _vc_ready:
        return False, "ميزة المكالمة غير مفعّلة حالياً.", None
    joined, reason = await _ensure_assistant_in_chat(bot, chat_id)
    if not joined:
        return False, f"ما قدرتش نضيف الحساب المساعد: {reason}", None
    st_name, st_country, st_url = await _resolve_live_radio(query)
    if not st_url:
        return False, "ما لقيتش بث مباشر بهذا الاسم — جرّب: <code>بث قران</code> أو <code>بث تونس</code> أو رابط بث مباشر.", None

    track = VCTrack(
        title=st_name,
        artist=st_country,
        duration_sec=0,
        file_path=Path(""),
        requester=requester,
        tmp_dir=None,
        request_msg_id=req_msg_id,
        stream_url=st_url,
        is_live=True,
    )

    async with _lock:
        old = _current.pop(chat_id, None)
        _cleanup_track(old)
        _current[chat_id] = track
        _paused[chat_id] = False
        _muted[chat_id] = False
        last_err: Exception | None = None
        for attempt in range(2):
            try:
                await _play_stream(chat_id, track, start_at=0)
                last_err = None
                break
            except Exception as err:
                last_err = err
                if attempt == 0:
                    await _leave_call_safe(chat_id)
                    await asyncio.sleep(0.6)
                    continue
                break
        if last_err is not None:
            _current.pop(chat_id, None)
            return False, f"تعذّر تشغيل البث المباشر: <code>{_esc(_format_exc_short(last_err))}</code>", None

    return True, "", track


@vc_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.text.regexp(r"^\s*بث(?:\s+(.+))?\s*$"),
)
async def on_vc_live_radio(message: Message, bot: Bot) -> None:
    global _bot_ref
    _bot_ref = bot
    if not message.from_user or message.from_user.id != _DEV_ID or not message.text:
        return
    parts = message.text.strip().split(maxsplit=1)
    query = parts[1].strip() if len(parts) > 1 else ""
    if not query:
        caption = (
            f"{_ce('sparkle')} <b>{_BRAND}</b>\n"
            f"<code>{_DIV}</code>\n"
            f"<blockquote>"
            f"{_ce('bolt_blue')} <b>البث المباشر (خاص بالمطوّر)</b>\n"
            f"{_ce('check_blue')} اكتب <code>بث</code> + اسم الإذاعة أو رابط مباشر\n"
            f"{_ce('star_gold')} مثال : <code>بث قران</code> | <code>بث تونس</code> | <code>بث مكة</code>"
            f"</blockquote>"
        )
        await _reply_banner(message, caption, _live_radio_menu_kb(message.chat.id), filename="suraaki_live_radio.jpg")
        return

    status = await message.reply(f"{_ce('loading')} <b>{_BRAND}</b>\n{_ce('wave_green')} جارٍ ربط البث المباشر...")
    ok, err_msg, track = await _start_live_radio_in_vc(bot, message.chat.id, query, message.from_user.full_name, message.message_id, status)
    if not ok or track is None:
        await status.edit_text(f"{_ce('warn')} {err_msg}")
        return
    try:
        await status.delete()
    except TelegramAPIError:
        pass
    await _send_vc_card(bot, message.chat.id, track, pos=0)


@vc_router.callback_query(F.data.startswith("vcr:"))
async def on_vc_live_radio_cb(callback: CallbackQuery, bot: Bot) -> None:
    global _bot_ref
    _bot_ref = bot
    if not callback.from_user or callback.from_user.id != _DEV_ID:
        await callback.answer("هذا الأمر مخصّص للمطوّر فقط.", show_alert=True)
        return
    if not callback.data or not callback.message:
        await callback.answer()
        return
    parts = callback.data.split(":", 2)
    q = parts[1] if len(parts) > 1 else "قران"
    cid = int(parts[2]) if len(parts) > 2 and parts[2].lstrip("-").isdigit() else callback.message.chat.id
    await callback.answer("جارٍ تشغيل البث المباشر...")
    ok, err_msg, track = await _start_live_radio_in_vc(bot, cid, q, callback.from_user.full_name, callback.message.message_id)
    if not ok or track is None:
        await bot.send_message(cid, f"{_ce('warn')} {err_msg}")
        return
    try:
        await callback.message.delete()
    except TelegramAPIError:
        pass
    await _send_vc_card(bot, cid, track, pos=0)


# ──────────────────── Dev-Only Private VC Setup ────────────────────

@vc_router.message(F.chat.type == ChatType.PRIVATE, Command("vcstatus"))
async def on_vc_status_dev(message: Message) -> None:
    if not message.from_user or message.from_user.id != _DEV_ID:
        return
    api_id_s, api_hash, session_str = _load_vc_creds()
    fmt_note = "Telethon (خاطئة)" if _looks_like_telethon(session_str) else ("Pyrogram v2" if session_str else "غير مضافة")
    ffmpeg_ok = shutil.which("ffmpeg") is not None
    ptg_ver = _pkg_version("py-tgcalls")
    ntg_ver = _pkg_version("ntgcalls")
    pf_ver = _pkg_version("pyrofork")
    if pf_ver == "n/a":
        pf_ver = f"pyrogram {_pkg_version('pyrogram')}"
    else:
        pf_ver = f"pyrofork {pf_ver}"
    err_parts = []
    if _vc_init_error:
        err_parts.append(f"<b>خطأ التشغيل :</b> <code>{_esc(_vc_init_error[:240])}</code>")
    if _last_vc_play_error:
        err_parts.append(f"<b>آخر خطأ بثّ :</b> <code>{_esc(_last_vc_play_error[:260])}</code>")
    err_line = ("\n" + "\n".join(f"{_ce('warn')} {p}" for p in err_parts)) if err_parts else ""
    await message.reply(
        f"{_ce('sparkle')} <b>{_BRAND}</b>\n"
        f"<code>{_DIV}</code>\n"
        f"<blockquote>"
        f"{_ce('bolt_blue')} <b>المكتبات :</b> <code>{'ON' if _HAS_PYTGCALLS else 'OFF'}</code> ({_esc(pf_ver)} | py-tgcalls {_esc(ptg_ver)} | ntgcalls {_esc(ntg_ver)})\n"
        f"{_ce('bolt_blue')} <b>FFmpeg :</b> <code>{'OK' if ffmpeg_ok else 'MISSING'}</code>\n"
        f"{_ce('bolt_blue')} <b>API_ID / HASH :</b> <code>{'OK' if api_id_s.isdigit() else 'MISSING'} / {'OK' if api_hash else 'MISSING'}</code>\n"
        f"{_ce('bolt_blue')} <b>STRING_SESSION :</b> <code>{fmt_note}</code>\n"
        f"{_ce('shield')} <b>الحالة :</b> <code>{'READY (id=' + str(_assistant_id) + ')' if _vc_ready else 'NOT READY'}</code>\n"
        f"{_ce('clock')} <b>مكالمات نشطة :</b> <code>{len(_current)}</code>"
        f"</blockquote>{err_line}"
    )


@vc_router.message(F.chat.type == ChatType.PRIVATE, Command("vcset"))
async def on_vc_set_dev(message: Message, bot: Bot) -> None:
    if not message.from_user or message.from_user.id != _DEV_ID:
        return
    raw = (message.text or "").strip()
    parts = raw.split(maxsplit=3)
    # Delete the message containing credentials right away
    try:
        await message.delete()
    except TelegramAPIError:
        pass
    if len(parts) < 4:
        await bot.send_message(
            message.chat.id,
            f"{_ce('warn')} <b>الاستخدام :</b>\n"
            f"<code>/vcset API_ID API_HASH STRING_SESSION</code>\n\n"
            f"{_ce('bolt_blue')} البوت يحذف رسالتك فوراً، يحفظ البيانات، ويشغّل المساعد بدون Restart.",
        )
        return
    api_id_s, api_hash, session_str = parts[1].strip(), parts[2].strip(), parts[3].strip()
    if not api_id_s.isdigit() or not api_hash or not session_str:
        await bot.send_message(message.chat.id, f"{_ce('close')} القيم غير صالحة — تأكد من <code>API_ID</code> رقم وباقي القيم غير فارغة.")
        return
    _save_vc_creds(api_id_s, api_hash, session_str)
    # Trigger immediate cloud backup if available
    try:
        from cloud_sync import push_to_cloud
        await push_to_cloud(bot, _DB_PATH, force=True)
    except Exception:
        pass
    ok = await start_vc_client()
    if ok:
        await bot.send_message(
            message.chat.id,
            f"{_ce('check_blue')} <b>{_BRAND}</b>\n"
            f"تم حفظ البيانات وتفعيل الحساب المساعد بنجاح (<code>id={_assistant_id}</code>).",
        )
    else:
        await bot.send_message(
            message.chat.id,
            f"{_ce('warn')} تم حفظ البيانات، لكن التشغيل فشل:\n"
            f"<code>{_esc(_vc_init_error[:280])}</code>",
        )


@vc_router.message(F.chat.type == ChatType.PRIVATE, Command("vcrestart"))
async def on_vc_restart_dev(message: Message) -> None:
    if not message.from_user or message.from_user.id != _DEV_ID:
        return
    ok = await start_vc_client()
    if ok:
        await message.reply(f"{_ce('check_blue')} تم إعادة تشغيل الحساب المساعد (<code>id={_assistant_id}</code>).")
    else:
        await message.reply(f"{_ce('warn')} تعذّر تشغيل المساعد:\n<code>{_esc(_vc_init_error[:280])}</code>")


# ──────────────────── Userbot Bridge (@VKmusicTopbot Fallback) ────────────────────

_BRIDGE_BOT = os.getenv("SHAZAM_BRIDGE_BOT", "@VKmusicTopbot").strip() or "@VKmusicTopbot"
_BRIDGE_BOT_BACKUP = os.getenv("BACKUP_BRIDGE_BOT", "").strip()
_bridge_lock = asyncio.Lock()
_bridge_joined: set[str] = set()
_bridge_waiters: dict[str, asyncio.Future[tuple[str, int, str, str]]] = {}
_bridge_last_seen: str = "none"
bridge_relay_router = Router(name="bridge_relay_router")

_FORCE_SUB_WORDS = (
    "اشترك", "اشتراك", "انضم", "قناة", "قنوات", "عضوية", "تحقق",
    "subscribe", "subscription", "join", "channel", "required", "verify",
)
_VERIFY_BTN_WORDS = ("تحقق", "تم", "اشتركت", "انضممت", "check", "verify", "done", "confirm", "تأكيد")
_SKIP_TRACK_WORDS = ("المزيد", "more track", "more result", "التالي", "السابق", "next", "prev", "تطبيق", "بوتك", "شارك", "خاطئة", "wrong", "خطأ", "الفنان", "artist")


def _extract_tg_join_targets(text: str, urls: list[str], ignore_user: str) -> list[str]:
    """Extract joinable t.me invite links or public @usernames from force-sub messages."""
    targets: list[str] = []
    seen: set[str] = set()
    ign = ignore_user.lower().lstrip("@")

    def _add(t: str) -> None:
        t = t.strip().rstrip(".,;:!?)]}>\"'")
        if not t:
            return
        key = t.lower()
        if key in seen:
            return
        if not key.startswith("https://t.me/+") and not key.startswith("https://t.me/joinchat/"):
            uname = key.lstrip("@")
            if uname == ign or uname.endswith("bot") or len(uname) < 4:
                return
            t = uname
        seen.add(key)
        targets.append(t)

    for u in urls:
        u_str = (u or "").strip()
        m_inv = re.match(r"https?://(?:t\.me|telegram\.me)/(?:\+|joinchat/)([A-Za-z0-9_\-]+)", u_str, re.I)
        if m_inv:
            if "joinchat/" in u_str.lower():
                _add(f"https://t.me/joinchat/{m_inv.group(1)}")
            else:
                _add(f"https://t.me/+{m_inv.group(1)}")
            continue
        m_pub = re.match(r"https?://(?:t\.me|telegram\.me)/([A-Za-z0-9_]{4,32})(?:$|\?|/)", u_str, re.I)
        if m_pub and "start=" not in u_str.lower() and "startapp=" not in u_str.lower():
            cand = m_pub.group(1)
            if cand.lower() not in ("share", "iv", "addstickers", "proxy", "socks", "login", "c"):
                _add(cand)

    if text:
        for m_inv in re.finditer(r"https?://(?:t\.me|telegram\.me)/(?:\+|joinchat/)([A-Za-z0-9_\-]+)", text, re.I):
            raw_hit = m_inv.group(0)
            if "joinchat/" in raw_hit.lower():
                _add(f"https://t.me/joinchat/{m_inv.group(1)}")
            else:
                _add(f"https://t.me/+{m_inv.group(1)}")
        for m_at in re.finditer(r"@([A-Za-z][A-Za-z0-9_]{4,31})", text):
            _add(m_at.group(1))

    return targets


async def _bridge_auto_join_channels(targets: list[str]) -> int:
    """Best-effort join Telegram channels required by force-sub prompts."""
    if _pyro_app is None or not targets:
        return 0
    joined = 0
    for tgt in targets[:5]:
        k = tgt.lower()
        if k in _bridge_joined:
            continue
        try:
            await _pyro_app.join_chat(tgt)
            _bridge_joined.add(k)
            joined += 1
            logger.info("bridge auto-joined force-sub target=%s", tgt)
            await asyncio.sleep(0.8)
        except Exception as err:
            s = str(err)
            if "USER_ALREADY_PARTICIPANT" in s.upper():
                _bridge_joined.add(k)
            else:
                logger.warning("bridge join_chat failed target=%s: %s", tgt, s[:120])
    return joined


def _pick_track_button(kb: Any) -> tuple[int, int, str, Any] | None:
    """Pick the best track callback button from @VKmusicTopbot inline keyboard."""
    if not kb:
        return None
    fallback: tuple[int, int, str, Any] | None = None
    for r_idx, row in enumerate(kb):
        if not row:
            continue
        for c_idx, btn in enumerate(row):
            cb = getattr(btn, "callback_data", None)
            if not cb:
                continue
            btxt = (getattr(btn, "text", None) or "").strip()
            low = btxt.lower()
            if any(w in low for w in _SKIP_TRACK_WORDS):
                continue
            if any(w in low for w in _VERIFY_BTN_WORDS) and len(btxt) <= 24:
                continue
            if "•" in btxt or "—" in btxt or re.search(r"\d{1,2}:\d{2}", btxt):
                return (r_idx, c_idx, btxt, cb)
            if fallback is None:
                fallback = (r_idx, c_idx, btxt, cb)
    return fallback


async def _bridge_click_cb(target: str, msg_obj: Any, row_idx: int, col_idx: int, cb_data: Any) -> bool:
    """Click an inline callback button safely in pyrofork."""
    try:
        mid = int(getattr(msg_obj, "id", 0) or 0)
        await _pyro_app.request_callback_answer(chat_id=target, message_id=mid, callback_data=cb_data)
        return True
    except Exception:
        try:
            await msg_obj.click(x=col_idx, y=row_idx)
            return True
        except Exception as err:
            logger.warning("bridge button click failed bot=%s r=%s c=%s: %s", target, row_idx, col_idx, err)
            return False


@bridge_relay_router.message(F.chat.type == ChatType.PRIVATE, F.audio | F.video | F.document)
async def on_bridge_relay_audio(message: Message) -> None:
    """Receive server-copied audio from the assistant account, grab its file_id, and delete instantly."""
    global _bridge_last_seen
    cap = (message.caption or "").strip()
    m_tok = re.search(r"#BRG_([0-9a-fA-F]+)", cap)
    if not m_tok:
        return
    uid = int(message.from_user.id) if message.from_user else 0
    _bridge_last_seen = f"from={uid} asst={_assistant_id} tok={m_tok.group(1)} audio={bool(message.audio)} video={bool(message.video)} doc={bool(message.document)}"
    logger.info("bridge relay received: %s", _bridge_last_seen)
    if _assistant_id and uid != _assistant_id:
        return
    tok = m_tok.group(1)
    media = message.audio or message.video or message.document
    try:
        await message.delete()
    except Exception:
        pass
    fut = _bridge_waiters.get(tok)
    if fut and not fut.done() and media and media.file_id:
        fut.set_result((
            str(media.file_id),
            int(getattr(media, "duration", 0) or 0),
            str(getattr(media, "title", "") or ""),
            str(getattr(media, "performer", "") or ""),
        ))


async def bridge_fetch_file_id(query: str, bot_username: str, timeout: float = 25.0) -> tuple[str, int, str, str, str]:
    targets = [_BRIDGE_BOT]
    if _BRIDGE_BOT_BACKUP and _BRIDGE_BOT_BACKUP.lstrip("@").lower() != _BRIDGE_BOT.lstrip("@").lower():
        targets.append(_BRIDGE_BOT_BACKUP)
    last_err = ""
    for idx, tgt in enumerate(targets):
        t_out = min(timeout, 12.0) if idx == 0 and len(targets) > 1 else timeout
        fid, dur, title, perf, err = await _bridge_fetch_file_id_single(query, bot_username, tgt, timeout=t_out)
        if fid:
            if idx > 0:
                logger.info("bridge_fetch_file_id succeeded via backup bot %s", tgt)
            return fid, dur, title, perf, ""
        last_err = f"{tgt}:{err}" if not last_err else f"{last_err} | {tgt}:{err}"
    return "", 0, "", "", last_err


async def _bridge_fetch_file_id_single(query: str, bot_username: str, bridge_bot: str, timeout: float = 25.0) -> tuple[str, int, str, str, str]:
    """Fetch audio via SHAZAM_BRIDGE_BOT using server-side copy_message to our bot (0 download, 0 disk).
    Automatically joins force-sub channels and deletes temporary messages in both chats.
    Returns (file_id, duration_sec, title, performer, err_msg).
    """
    q = (query or "").strip()[:100]
    bot_user = (bot_username or "").strip().lstrip("@")
    if not q:
        return "", 0, "", "", "empty_query"
    if not bot_user:
        return "", 0, "", "", "missing_bot_username"
    if not _vc_ready or _pyro_app is None:
        return "", 0, "", "", "assistant_not_ready"

    target = bridge_bot.lstrip("@")
    async with _bridge_lock:
        to_delete: list[int] = []
        relay_msg_id = 0
        tok = secrets.token_hex(4)
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[tuple[str, int, str, str]] = loop.create_future()
        _bridge_waiters[tok] = fut
        try:
            sent = await _pyro_app.send_message(target, q)
            base_id = int(getattr(sent, "id", 0) or 0)
            logger.info("bridge_fetch_file_id sent to %s (id=%s): %s", target, base_id, q)
            if base_id:
                to_delete.append(base_id)
            clicked = False
            force_sub_retried = False
            deadline = time.monotonic() + max(10.0, float(timeout))
            audio_msg: Any = None
            last_text = ""

            while time.monotonic() < deadline:
                await asyncio.sleep(1.0)
                msgs: list[Any] = []
                async for m in _pyro_app.get_chat_history(target, limit=8):
                    mid = int(getattr(m, "id", 0) or 0)
                    if mid <= base_id:
                        continue
                    frm = getattr(m, "from_user", None)
                    if frm and int(getattr(frm, "id", 0) or 0) == _assistant_id:
                        continue
                    msgs.append(m)
                msgs.reverse()

                for m in msgs:
                    mid = int(getattr(m, "id", 0) or 0)
                    if mid and mid not in to_delete:
                        to_delete.append(mid)

                    aud = getattr(m, "audio", None)
                    doc = getattr(m, "document", None)
                    if aud or (doc and str(getattr(doc, "mime_type", "") or "").startswith("audio/")):
                        audio_msg = m
                        break

                    txt = (getattr(m, "text", None) or getattr(m, "caption", None) or "").strip()
                    if txt:
                        last_text = txt[:160]
                    rm = getattr(m, "reply_markup", None)
                    kb = getattr(rm, "inline_keyboard", None) if rm else None

                    btn_urls: list[str] = []
                    verify_btn: tuple[int, int, Any] | None = None
                    if kb:
                        for r_idx, row in enumerate(kb):
                            for c_idx, btn in enumerate(row or []):
                                u = getattr(btn, "url", None)
                                if u:
                                    btn_urls.append(str(u))
                                cb = getattr(btn, "callback_data", None)
                                btxt = (getattr(btn, "text", None) or "").strip().lower()
                                if cb and verify_btn is None and any(w in btxt for w in _VERIFY_BTN_WORDS):
                                    verify_btn = (r_idx, c_idx, cb)

                    is_force_sub = bool(btn_urls) or any(w in txt.lower() for w in _FORCE_SUB_WORDS)
                    if is_force_sub and not force_sub_retried:
                        join_tgts = _extract_tg_join_targets(txt, btn_urls, target)
                        if join_tgts:
                            joined = await _bridge_auto_join_channels(join_tgts)
                            force_sub_retried = True
                            if verify_btn is not None:
                                r_v, c_v, cb_v = verify_btn
                                await _bridge_click_cb(target, m, r_v, c_v, cb_v)
                            elif joined > 0:
                                resent = await _pyro_app.send_message(target, q)
                                rid = int(getattr(resent, "id", 0) or 0)
                                if rid:
                                    base_id = rid
                                    to_delete.append(rid)
                            deadline = max(deadline, time.monotonic() + 18.0)
                            break

                    if kb and not clicked:
                        picked = _pick_track_button(kb)
                        if picked is not None:
                            r_i, c_i, _btxt, cb_d = picked
                            ok = await _bridge_click_cb(target, m, r_i, c_i, cb_d)
                            if ok:
                                clicked = True
                                deadline = max(deadline, time.monotonic() + 18.0)
                                break

                if audio_msg is not None:
                    break

            if audio_msg is None:
                return "", 0, "", "", f"no_audio ({last_text[:60]})" if last_text else "timeout"

            # Server-side copy directly to our bot (zero download / zero disk / instant!)
            try:
                copied = await _pyro_app.copy_message(
                    chat_id=bot_user,
                    from_chat_id=target,
                    message_id=int(audio_msg.id),
                    caption=f"#BRG_{tok}",
                )
                relay_msg_id = int(getattr(copied, "id", 0) or 0)
                logger.info("bridge copy_message ok bot=%s tok=%s mid=%s", bot_user, tok, relay_msg_id)
            except Exception as copy_err:
                return "", 0, "", "", f"relay_copy_failed: {type(copy_err).__name__}: {str(copy_err)[:80]}"

            try:
                fid, dur, title, perf = await asyncio.wait_for(fut, timeout=20.0)
                return fid, dur, title, perf, ""
            except asyncio.TimeoutError:
                return "", 0, "", "", f"relay_wait_timeout(15s) mid={relay_msg_id} bot={bot_user} last={_bridge_last_seen[:60]}"
        except Exception as err:
            logger.warning("bridge_fetch_file_id failed bot=%s q=%s: %s", target, q[:40], err)
            return "", 0, "", "", f"{type(err).__name__}: {str(err)[:80]}"
        finally:
            _bridge_waiters.pop(tok, None)
            if to_delete:
                try:
                    await _pyro_app.delete_messages(target, list(dict.fromkeys(to_delete)))
                except Exception:
                    pass
            if relay_msg_id:
                try:
                    await _pyro_app.delete_messages(bot_user, relay_msg_id)
                except Exception:
                    pass


@vc_router.message(F.chat.type == ChatType.PRIVATE, Command("btest"))
async def on_bridge_test_dev(message: Message) -> None:
    if not message.from_user or message.from_user.id != _DEV_ID:
        return
    parts = (message.text or "").split(maxsplit=1)
    q = parts[1].strip() if len(parts) > 1 else "علي باب سيما"
    me = await message.bot.get_me()
    bot_user = me.username or ""
    st = await message.reply(f"{_ce('loading')} جارٍ اختبار الجسر السريع <code>{_esc(_BRIDGE_BOT)}</code> لـ <code>{_esc(q)}</code>...")
    t0 = time.monotonic()
    fid, dur, title, perf, err = await bridge_fetch_file_id(q, bot_user, timeout=25.0)
    el = time.monotonic() - t0
    if fid:
        txt = (
            f"{_ce('check_blue')} نجح الجسر السريع (نسخ من السيرفر مباشرة)!"
            + "\n"
            + f"الأغنية: <code>{_esc((perf + ' - ' if perf else '') + (title or q))}</code>"
            + "\n"
            + f"المدة: <code>{_fmt_dur(dur)}</code> | الزمن: <code>{el:.1f}s</code> | التحميل: <code>0 KB</code>"
        )
        await st.edit_text(txt)
        try:
            await message.bot.send_audio(chat_id=message.chat.id, audio=fid, caption=f"= @{bot_user} - {_fmt_dur(dur)} {_ce('sparkle')}")
        except Exception:
            pass
    else:
        txt = f"{_ce('warn')} فشل الجسر مع <code>{_esc(_BRIDGE_BOT)}</code>:" + "\n" + f"<code>{_esc(err)}</code>"
        await st.edit_text(txt)


async def bridge_recognize_chat_media(chat_id: int, message_id: int, timeout: float = 20.0) -> tuple[str, str, str]:
    """Copy an audio/voice/video message from chat to SHAZAM_BRIDGE_BOT (0 download) and extract (title, artist, err).
    Automatically joins force-sub channels if asked and deletes temp messages in bridge chat.
    """
    if not _vc_ready or _pyro_app is None:
        return "", "", "assistant_not_ready"
    target = _BRIDGE_BOT.lstrip("@")
    async with _bridge_lock:
        to_delete: list[int] = []
        try:
            sent = await _pyro_app.copy_message(
                chat_id=target,
                from_chat_id=int(chat_id),
                message_id=int(message_id),
            )
            base_id = int(getattr(sent, "id", 0) or 0)
            if base_id:
                to_delete.append(base_id)
            force_sub_retried = False
            deadline = time.monotonic() + max(8.0, float(timeout))
            while time.monotonic() < deadline:
                await asyncio.sleep(1.2)
                msgs: list[Any] = []
                async for m in _pyro_app.get_chat_history(target, limit=8):
                    mid = int(getattr(m, "id", 0) or 0)
                    if mid <= base_id:
                        continue
                    frm = getattr(m, "from_user", None)
                    if frm and int(getattr(frm, "id", 0) or 0) == _assistant_id:
                        continue
                    msgs.append(m)
                msgs.reverse()

                for m in msgs:
                    mid = int(getattr(m, "id", 0) or 0)
                    if mid and mid not in to_delete:
                        to_delete.append(mid)

                    aud = getattr(m, "audio", None)
                    if aud:
                        t = str(getattr(aud, "title", "") or "").strip()
                        p = str(getattr(aud, "performer", "") or "").strip()
                        if t:
                            return t, p, ""

                    txt = (getattr(m, "text", None) or getattr(m, "caption", None) or "").strip()
                    rm = getattr(m, "reply_markup", None)
                    kb = getattr(rm, "inline_keyboard", None) if rm else None

                    # Force-sub auto-join if prompted
                    btn_urls: list[str] = []
                    verify_btn: tuple[int, int, Any] | None = None
                    if kb:
                        for r_idx, row in enumerate(kb):
                            for c_idx, btn in enumerate(row or []):
                                u = getattr(btn, "url", None)
                                if u:
                                    btn_urls.append(str(u))
                                cb = getattr(btn, "callback_data", None)
                                btxt = (getattr(btn, "text", None) or "").strip().lower()
                                if cb and verify_btn is None and any(w in btxt for w in _VERIFY_BTN_WORDS):
                                    verify_btn = (r_idx, c_idx, cb)

                    is_fs = any(w in txt.lower() for w in _FORCE_SUB_WORDS) or any(("t.me/+" in bu.lower() or "joinchat/" in bu.lower()) for bu in btn_urls)
                    if is_fs and not force_sub_retried:
                        join_tgts = _extract_tg_join_targets(txt, btn_urls, target)
                        if join_tgts:
                            await _bridge_auto_join_channels(join_tgts)
                            force_sub_retried = True
                            if verify_btn is not None:
                                await _bridge_click_cb(target, m, verify_btn[0], verify_btn[1], verify_btn[2])
                            deadline = max(deadline, time.monotonic() + 14.0)
                            break

                    # Ignore promo footers
                    low_t = txt.lower()
                    if any(sk in low_t for sk in ("نفس البوت", "أنشئ بوتك", "create your own")):
                        continue

                    # 1) Check caption/text FIRST (e.g. "BATE NO CHÃO – holdmxne" from photo recognition result!)
                    if txt:
                        first_line = txt.splitlines()[0].strip()
                        first_line = re.sub(r"\s*[🎤🔎]+\s*", " ", first_line).strip()
                        for sep in ("—", "–", " - "):
                            if sep in first_line and len(first_line) <= 160 and "http" not in first_line.lower() and "shazam - music finder" not in first_line.lower():
                                parts = [x.strip() for x in first_line.split(sep, 1)]
                                if parts[0] and parts[1]:
                                    return parts[0], parts[1], ""

                    # 2) Otherwise if bot returned inline track buttons ("• 2:29 • Ala bab EL Cima — Amir Eid"), parse the first valid track button!
                    if kb:
                        picked = _pick_track_button(kb)
                        if picked is not None:
                            raw_lbl = picked[2]
                            cleaned = re.sub(r"^[•\s\d:]+", "", raw_lbl).strip()
                            for sep in ("—", "–"):
                                if sep in cleaned:
                                    parts = [x.strip() for x in cleaned.split(sep, 1)]
                                    return parts[0], parts[1], ""
                            if " - " in cleaned:
                                parts = [x.strip() for x in cleaned.split(" - ", 1)]
                                return parts[1], parts[0], ""
                            if cleaned and not any(sw in cleaned.lower() for sw in _SKIP_TRACK_WORDS):
                                return cleaned, "", ""

            return "", "", "timeout"
        except Exception as err:
            return "", "", f"{type(err).__name__}: {str(err)[:80]}"
        finally:
            if to_delete:
                try:
                    await _pyro_app.delete_messages(target, list(dict.fromkeys(to_delete)))
                except Exception:
                    pass


_YT_BRIDGE_BOT = os.getenv("YT_BRIDGE_BOT", "@VKmusicTopbot").strip() or "@VKmusicTopbot"


async def bridge_fetch_yt_media(
    url: str,
    bot_username: str,
    want: str = "video",
    quality: str = "480p",
    timeout: float = 35.0,
) -> tuple[str, int, str, str, str]:
    """Send a YouTube link to YT_BRIDGE_BOT via assistant userbot, pick 480p (video) or mp3 (audio),
    copy_message server-side to our bot (0 download / 0 disk), and delete temporary messages.
    Returns (file_id, duration_sec, title, performer, err_msg).
    """
    u = (url or "").strip()
    bot_user = (bot_username or "").strip().lstrip("@")
    if not u:
        return "", 0, "", "", "empty_url"
    if not bot_user:
        return "", 0, "", "", "missing_bot_username"
    if not _vc_ready or _pyro_app is None:
        return "", 0, "", "", "assistant_not_ready"

    target = _YT_BRIDGE_BOT.lstrip("@")
    want_audio = (want == "audio")
    async with _bridge_lock:
        to_delete: list[int] = []
        relay_msg_id = 0
        tok = secrets.token_hex(4)
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[tuple[str, int, str, str]] = loop.create_future()
        _bridge_waiters[tok] = fut
        try:
            sent = await _pyro_app.send_message(target, u)
            base_id = int(getattr(sent, "id", 0) or 0)
            if base_id:
                to_delete.append(base_id)
            clicked = False
            force_sub_retried = False
            deadline = time.monotonic() + max(25.0, float(timeout))
            media_msg: Any = None
            last_text = ""

            while time.monotonic() < deadline:
                await asyncio.sleep(1.2)
                msgs: list[Any] = []
                async for m in _pyro_app.get_chat_history(target, limit=8):
                    mid = int(getattr(m, "id", 0) or 0)
                    if mid <= base_id:
                        continue
                    frm = getattr(m, "from_user", None)
                    if frm and int(getattr(frm, "id", 0) or 0) == _assistant_id:
                        continue
                    msgs.append(m)
                msgs.reverse()

                for m in msgs:
                    mid = int(getattr(m, "id", 0) or 0)
                    if mid and mid not in to_delete:
                        to_delete.append(mid)

                    if want_audio:
                        aud = getattr(m, "audio", None)
                        doc = getattr(m, "document", None)
                        if aud or (doc and str(getattr(doc, "mime_type", "") or "").startswith("audio/")):
                            media_msg = m
                            break
                    else:
                        vid = getattr(m, "video", None)
                        doc = getattr(m, "document", None)
                        if vid or (doc and str(getattr(doc, "mime_type", "") or "").startswith("video/")):
                            media_msg = m
                            break

                    txt = (getattr(m, "text", None) or getattr(m, "caption", None) or "").strip()
                    if txt:
                        last_text = txt[:140]
                    rm = getattr(m, "reply_markup", None)
                    kb = getattr(rm, "inline_keyboard", None) if rm else None

                    btn_urls: list[str] = []
                    verify_btn: tuple[int, int, Any] | None = None
                    if kb:
                        for r_idx, row in enumerate(kb):
                            for c_idx, btn in enumerate(row or []):
                                bu = getattr(btn, "url", None)
                                if bu:
                                    btn_urls.append(str(bu))
                                cb = getattr(btn, "callback_data", None)
                                btxt = (getattr(btn, "text", None) or "").strip().lower()
                                if cb and verify_btn is None and any(w in btxt for w in _VERIFY_BTN_WORDS):
                                    verify_btn = (r_idx, c_idx, cb)

                    is_fs = any(w in txt.lower() for w in _FORCE_SUB_WORDS) or any(("t.me/+" in bu.lower() or "joinchat/" in bu.lower()) for bu in btn_urls)
                    if is_fs and not force_sub_retried:
                        join_tgts = _extract_tg_join_targets(txt, btn_urls, target)
                        if join_tgts:
                            joined = await _bridge_auto_join_channels(join_tgts)
                            force_sub_retried = True
                            if verify_btn is not None:
                                await _bridge_click_cb(target, m, verify_btn[0], verify_btn[1], verify_btn[2])
                            elif joined > 0:
                                resent = await _pyro_app.send_message(target, u)
                                rid = int(getattr(resent, "id", 0) or 0)
                                if rid:
                                    base_id = rid
                                    to_delete.append(rid)
                            deadline = max(deadline, time.monotonic() + 20.0)
                            break

                    if kb and not clicked:
                        prefs = ("mp3", "audio", "صوت", "m4a") if want_audio else (quality.lower(), "480", "360", "720", "240")
                        chosen: tuple[int, int, Any] | None = None
                        for p in prefs:
                            for r_i, row in enumerate(kb):
                                for c_i, b in enumerate(row or []):
                                    cb_d = getattr(b, "callback_data", None)
                                    bt = (getattr(b, "text", None) or "").strip().lower()
                                    if cb_d and p in bt:
                                        chosen = (r_i, c_i, cb_d)
                                        break
                                if chosen:
                                    break
                            if chosen:
                                break
                        if chosen is not None:
                            ok = await _bridge_click_cb(target, m, chosen[0], chosen[1], chosen[2])
                            if ok:
                                clicked = True
                                deadline = max(deadline, time.monotonic() + 90.0)
                                break

                if media_msg is not None:
                    break

            if media_msg is None:
                return "", 0, "", "", f"no_media ({last_text[:60]})" if last_text else "timeout"

            copied = await _pyro_app.copy_message(
                chat_id=bot_user,
                from_chat_id=target,
                message_id=int(media_msg.id),
                caption=f"#BRG_{tok}",
            )
            relay_msg_id = int(getattr(copied, "id", 0) or 0)
            fid, dur, title, perf = await asyncio.wait_for(fut, timeout=15.0)
            return fid, dur, title, perf, ""
        except Exception as err:
            return "", 0, "", "", f"{type(err).__name__}: {str(err)[:80]}"
        finally:
            _bridge_waiters.pop(tok, None)
            if to_delete:
                try:
                    await _pyro_app.delete_messages(target, list(dict.fromkeys(to_delete)))
                except Exception:
                    pass
            if relay_msg_id:
                try:
                    await _pyro_app.delete_messages(bot_user, relay_msg_id)
                except Exception:
                    pass


async def bridge_list_tracks(query: str, limit: int = 5, timeout: float = 18.0) -> tuple[list[str], str]:
    targets = [_BRIDGE_BOT]
    if _BRIDGE_BOT_BACKUP and _BRIDGE_BOT_BACKUP.lstrip("@").lower() != _BRIDGE_BOT.lstrip("@").lower():
        targets.append(_BRIDGE_BOT_BACKUP)
    last_err = ""
    for idx, tgt in enumerate(targets):
        t_out = min(timeout, 10.0) if idx == 0 and len(targets) > 1 else timeout
        titles, err = await _bridge_list_tracks_single(query, tgt, limit=limit, timeout=t_out)
        if titles:
            if idx > 0:
                logger.info("bridge_list_tracks succeeded via backup bot %s", tgt)
            return titles, ""
        last_err = f"{tgt}:{err}" if not last_err else f"{last_err} | {tgt}:{err}"
    return [], last_err


async def _bridge_list_tracks_single(query: str, bridge_bot: str, limit: int = 5, timeout: float = 18.0) -> tuple[list[str], str]:
    """Query SHAZAM_BRIDGE_BOT via assistant userbot and return the first `limit` track button labels.
    Deletes temporary messages in the bridge chat. Returns (titles_list, err_msg).
    """
    q = (query or "").strip()[:100]
    if not q:
        return [], "empty_query"
    if not _vc_ready or _pyro_app is None:
        err_nr = f"assistant_not_ready ({_vc_init_error[:60]})" if _vc_init_error else "assistant_not_ready"
        logger.warning("bridge_list_tracks skipped: %s", err_nr)
        return [], err_nr

    target = bridge_bot.lstrip("@")
    async with _bridge_lock:
        to_delete: list[int] = []
        try:
            sent = await _pyro_app.send_message(target, q)
            base_id = int(getattr(sent, "id", 0) or 0)
            logger.info("bridge_list_tracks sent to %s (id=%s): %s", target, base_id, q)
            if base_id:
                to_delete.append(base_id)
            force_sub_retried = False
            deadline = time.monotonic() + max(8.0, float(timeout))
            while time.monotonic() < deadline:
                await asyncio.sleep(1.0)
                msgs: list[Any] = []
                async for m in _pyro_app.get_chat_history(target, limit=8):
                    mid = int(getattr(m, "id", 0) or 0)
                    if mid <= base_id:
                        continue
                    frm = getattr(m, "from_user", None)
                    if frm and int(getattr(frm, "id", 0) or 0) == _assistant_id:
                        continue
                    msgs.append(m)
                msgs.reverse()

                for m in msgs:
                    mid = int(getattr(m, "id", 0) or 0)
                    if mid and mid not in to_delete:
                        to_delete.append(mid)

                    txt = (getattr(m, "text", None) or getattr(m, "caption", None) or "").strip()
                    rm = getattr(m, "reply_markup", None)
                    kb = getattr(rm, "inline_keyboard", None) if rm else None

                    btn_urls: list[str] = []
                    verify_btn: tuple[int, int, Any] | None = None
                    if kb:
                        for r_idx, row in enumerate(kb):
                            for c_idx, b in enumerate(row or []):
                                bu = getattr(b, "url", None)
                                if bu:
                                    btn_urls.append(str(bu))
                                cb = getattr(b, "callback_data", None)
                                bt = (getattr(b, "text", None) or "").strip().lower()
                                if cb and verify_btn is None and any(w in bt for w in _VERIFY_BTN_WORDS):
                                    verify_btn = (r_idx, c_idx, cb)

                    is_fs = any(w in txt.lower() for w in _FORCE_SUB_WORDS) or any(("t.me/+" in bu.lower() or "joinchat/" in bu.lower()) for bu in btn_urls)
                    if is_fs and not force_sub_retried:
                        join_tgts = _extract_tg_join_targets(txt, btn_urls, target)
                        if join_tgts:
                            joined = await _bridge_auto_join_channels(join_tgts)
                            force_sub_retried = True
                            if verify_btn is not None:
                                await _bridge_click_cb(target, m, verify_btn[0], verify_btn[1], verify_btn[2])
                            elif joined > 0:
                                resent = await _pyro_app.send_message(target, q)
                                rid = int(getattr(resent, "id", 0) or 0)
                                if rid:
                                    base_id = rid
                                    to_delete.append(rid)
                            deadline = max(deadline, time.monotonic() + 14.0)
                            break

                    if "3 أحرف على الأقل" in txt or "at least 3" in txt.lower():
                        return [], "min_3_chars"

                    if txt and kb:
                        # Support @vkmusic_bot numbered text list ("1. Artist - Song (3:35)")
                        num_lines = [
                            re.sub(r"^\s*\d+[\.\)]\s*", "", ln).strip()
                            for ln in txt.splitlines()
                            if re.match(r"^\s*\d+[\.\)]\s+\S+", ln)
                        ]
                        num_lines = [re.sub(r"\s*\(\d{1,2}:\d{2}\)\s*$", "", ln).strip() for ln in num_lines]
                        if num_lines:
                            return num_lines[:limit], ""

                    if kb:
                        found: list[str] = []
                        for row in kb:
                            for b in (row or []):
                                cb = getattr(b, "callback_data", None)
                                if not cb:
                                    continue
                                raw_lbl = (getattr(b, "text", None) or "").strip()
                                low = raw_lbl.lower()
                                if not raw_lbl:
                                    continue
                                if any(w in low for w in _SKIP_TRACK_WORDS):
                                    continue
                                if any(w in low for w in _VERIFY_BTN_WORDS) and len(raw_lbl) <= 24:
                                    continue
                                cleaned = re.sub(r"^[•\s\d:]+", "", raw_lbl).strip() or raw_lbl
                                if cleaned not in found:
                                    found.append(cleaned)
                                if len(found) >= limit:
                                    break
                            if len(found) >= limit:
                                break
                        if found:
                            return found[:limit], ""
            logger.warning("bridge_list_tracks timeout for %s (target=%s)", q, target)
            return [], "timeout"
        except Exception as err:
            msg_e = f"{type(err).__name__}: {str(err)[:80]}"
            logger.warning("bridge_list_tracks failed for %s: %s", q, msg_e)
            return [], msg_e
        finally:
            if to_delete:
                try:
                    await _pyro_app.delete_messages(target, list(dict.fromkeys(to_delete)))
                except Exception:
                    pass


# --- v123 assistant read-only moderation helpers ---
_ASST_MOD_LAST_TS: float = 0.0
_ASST_MOD_CACHE: dict[str, tuple[float, str]] = {}
_ASST_MOD_COOLDOWN: float = 1.5
_ASST_MOD_CACHE_TTL: float = 300.0


def _asst_cache_get(key: str) -> str | None:
    item = _ASST_MOD_CACHE.get(key)
    if not item:
        return None
    ts, val = item
    if time.monotonic() - ts > _ASST_MOD_CACHE_TTL:
        _ASST_MOD_CACHE.pop(key, None)
        return None
    return val


def _asst_cache_set(key: str, val: str) -> None:
    if len(_ASST_MOD_CACHE) >= 300:
        oldest = min(_ASST_MOD_CACHE, key=lambda k: _ASST_MOD_CACHE[k][0])
        _ASST_MOD_CACHE.pop(oldest, None)
    _ASST_MOD_CACHE[key] = (time.monotonic(), val)


async def assistant_resolve_user(username: str) -> tuple[int | None, str]:
    """Resolves @username via the existing Pyrogram assistant session (read-only)."""
    if not _pyro_app or not _vc_ready:
        return None, ""
    uname = (username or "").strip().lstrip("@").split()[0]
    if not uname:
        return None, ""
    try:
        u = await asyncio.wait_for(_pyro_app.get_users(uname), timeout=8.0)
        uid = int(getattr(u, "id", 0) or 0)
        name = " ".join(p for p in [getattr(u, "first_name", "") or "", getattr(u, "last_name", "") or ""] if p).strip()
        return (uid if uid else None), (name or f"@{uname}")
    except Exception:
        return None, ""


async def assistant_inspect_tme_chat(slug: str) -> str:
    """Returns 'title description' for a public t.me/<slug> chat via Pyrogram (rate-limited & cached)."""
    global _ASST_MOD_LAST_TS
    if not _pyro_app or not _vc_ready:
        return ""
    clean = (slug or "").strip().lstrip("@").split("?")[0].strip("/")
    if not clean or "/" in clean or clean.startswith("+") or clean.lower().startswith("joinchat"):
        return ""
    ckey = f"chat:{clean.lower()}"
    cached = _asst_cache_get(ckey)
    if cached is not None:
        return cached
    now = time.monotonic()
    if now - _ASST_MOD_LAST_TS < _ASST_MOD_COOLDOWN:
        return ""
    _ASST_MOD_LAST_TS = now
    try:
        ch = await asyncio.wait_for(_pyro_app.get_chat(clean), timeout=8.0)
        title = str(getattr(ch, "title", "") or getattr(ch, "first_name", "") or "")
        desc = str(getattr(ch, "description", "") or getattr(ch, "bio", "") or "")
        meta = f"{title} {desc}".strip()[:800]
        _asst_cache_set(ckey, meta)
        return meta
    except Exception:
        _asst_cache_set(ckey, "")
        return ""


async def assistant_inspect_user_bio(user_id: int) -> str:
    """Returns user's bio + linked personal channel title/username via Pyrogram (rate-limited & cached)."""
    global _ASST_MOD_LAST_TS
    if not _pyro_app or not _vc_ready or not user_id:
        return ""
    ckey = f"user:{int(user_id)}"
    cached = _asst_cache_get(ckey)
    if cached is not None:
        return cached
    now = time.monotonic()
    if now - _ASST_MOD_LAST_TS < _ASST_MOD_COOLDOWN:
        return ""
    _ASST_MOD_LAST_TS = now
    try:
        ch = await asyncio.wait_for(_pyro_app.get_chat(int(user_id)), timeout=8.0)
        parts = [str(getattr(ch, "bio", "") or "")]
        pch = getattr(ch, "personal_chat", None)
        if pch:
            parts.append(str(getattr(pch, "title", "") or ""))
            parts.append(str(getattr(pch, "username", "") or ""))
        meta = " ".join(p for p in parts if p).strip()[:800]
        _asst_cache_set(ckey, meta)
        return meta
    except Exception:
        _asst_cache_set(ckey, "")
        return ""


async def bridge_text_bot(
    bot_username: str,
    query: str,
    *,
    timeout: float = 16.0,
) -> tuple[str, str]:
    """Send a text command to a Telegram bot (e.g. @FfDataInfo_bot) via the assistant userbot.
    Returns (reply_text, err_msg). Cleans up temporary messages in the assistant DM.
    """
    q = (query or "").strip()[:120]
    target = (bot_username or "").strip().lstrip("@")
    if not q or not target:
        return "", "bad_args"
    if not _vc_ready or _pyro_app is None:
        return "", "assistant_not_ready"

    async with _bridge_lock:
        to_delete: list[int] = []
        try:
            sent = await _pyro_app.send_message(target, q)
            base_id = int(getattr(sent, "id", 0) or 0)
            if base_id:
                to_delete.append(base_id)
            deadline = time.monotonic() + max(6.0, float(timeout))
            best_text = ""
            stable_ticks = 0
            loading_words = ("loading", "searching", "fetching", "please wait", "جاري", "انتظر")
            while time.monotonic() < deadline:
                await asyncio.sleep(1.0)
                msgs: list[Any] = []
                async for m in _pyro_app.get_chat_history(target, limit=6):
                    mid = int(getattr(m, "id", 0) or 0)
                    if mid <= base_id:
                        continue
                    frm = getattr(m, "from_user", None)
                    if frm and int(getattr(frm, "id", 0) or 0) == _assistant_id:
                        continue
                    msgs.append(m)
                msgs.reverse()
                for m in msgs:
                    mid = int(getattr(m, "id", 0) or 0)
                    if mid and mid not in to_delete:
                        to_delete.append(mid)
                    txt = (getattr(m, "text", None) or getattr(m, "caption", None) or "").strip()
                    if not txt:
                        continue
                    low = txt.lower()
                    is_loading = len(txt) < 60 and any(w in low for w in loading_words)
                    if not is_loading:
                        if txt == best_text:
                            stable_ticks += 1
                        else:
                            best_text = txt
                            stable_ticks = 0
                if best_text and stable_ticks >= 1:
                    return best_text, ""
            if best_text:
                return best_text, ""
            return "", "timeout"
        except Exception as e:
            return "", f"{type(e).__name__}: {e}"
        finally:
            if to_delete:
                try:
                    await _pyro_app.delete_messages(target, list(dict.fromkeys(to_delete)))
                except Exception:
                    pass
