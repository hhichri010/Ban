"""
BanShield AI v125 — فحص متوازي فائق السرعة لكل إطارات GIF/فيديو عبر OpenAI Moderation + عتبة أكثر صرامة (0.15).
- إصلاح جذري لعدم رد /start و/ai و/help: وسم <tg-emoji> ببديل إيموجي صحيح +
  إعادة إرسال تلقائية بدون إيموجي مميّز إذا رفض تلجرام أي معرّف (أبداً لا يفشل الرد).
- إعداد تلقائي للاسم، البايو، الوصف، وصورة البروفايل الجديدة عند التشغيل.
- المطور: 𓆩 𝑫𝑰𝑪𝑻𝑨𝑻𝑶𝑹 𓆪
"""

from __future__ import annotations
from i18n import (LANG_LABELS, get_group_lang, get_user_lang, inherit_group_lang_from_user, set_group_lang, set_user_lang, t as _t)
try:
    from vc_player import assistant_resolve_user, assistant_inspect_tme_chat, assistant_inspect_user_bio
except Exception:
    async def assistant_resolve_user(username: str) -> tuple[int | None, str]:
        return None, ""
    async def assistant_inspect_tme_chat(slug: str) -> str:
        return ""
    async def assistant_inspect_user_bio(user_id: int) -> str:
        return ""
import io

import asyncio
import base64
import html
import inspect
import json
import logging
import os
import random
import re
import shutil
import sqlite3
import tempfile
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Deque, Literal

import aiohttp
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ChatMemberStatus, ChatType, ParseMode
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
)
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    BotCommand,
    BotCommandScopeAllGroupChats,
    BotCommandScopeAllPrivateChats,
    CallbackQuery,
    ChatMemberUpdated,
    ChatPermissions,
    ErrorEvent,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    MessageOriginUser,
)

# ---------------------------------------------------------------------------
# الإعدادات العامة
# ---------------------------------------------------------------------------

DEV_NAME = os.getenv("DEV_NAME", "𓆩 𝑫𝑰𝑪𝑻𝑨𝑻𝑶𝑹 𓆪")
DEV_USERNAME = os.getenv("DEV_USERNAME", "").strip().lstrip("@")
DEV_ID = int(os.getenv("DEV_ID", "8336708598") or "8336708598")
ASSISTANT_ID = int(os.getenv("ASSISTANT_ID", "8636841903") or "8636841903")
DEV_BIO = os.getenv("DEV_BIO", "الحمد لله دائماً مطمئناً")
BOT_START_TIME = time.monotonic()
BOT_NAME = os.getenv("BOT_NAME", "BanShield AI | درع التحقق")
BOT_SHORT_DESC = os.getenv(
    "BOT_SHORT_DESC",
    f"حارس تحقق @SpamBot وحماية AI + موسيقى وشازام ومكالمات صوتية | المطور: {DEV_NAME}",
)
BOT_DESC = os.getenv(
    "BOT_DESC",
    f"BanShield AI | درع التحقق\n"
    f"المطور: {DEV_NAME}\n\n"
    "• تحقق فوري من رسائل @SpamBot الرسمية ورفع تلقائي بلقب «محظور».\n"
    "• حماية 24/7 من التصيّد والروابط والكلمات الممنوعة + مساعد AI أمني.\n"
    "• بحث وتحميل الأغاني (يوت / سبوتيفاي)، تعرّف شازام، وبث المكالمات الصوتية (VC).\n"
)
CUSTOM_TITLE = os.getenv("CUSTOM_TITLE", "محظور")
DB_PATH = Path(os.getenv("DB_PATH", "spam_title_bot.db"))
BANNER_PATH = Path(__file__).resolve().parent / "assets" / "bot_banner.jpg"
AUTO_SETUP_PROFILE = os.getenv("AUTO_SETUP_PROFILE", "1").strip().lower() not in {"0", "false", "no"}
USE_CUSTOM_EMOJI = os.getenv("USE_CUSTOM_EMOJI", "1").strip().lower() not in {"0", "false", "no"}

FORWARD_MAX_AGE_SECONDS = int(os.getenv("FORWARD_MAX_AGE_SECONDS", "180"))
SESSION_TTL_SECONDS = 600
FLOOD_MAX_MESSAGES = 5
FLOOD_WINDOW_SECONDS = 4.0
MAX_LINK_WARNINGS = 2
MUTE_ON_SPAM_HOURS = 24
COOLDOWN_SECONDS = 20
AI_COOLDOWN_SECONDS = 4.0

EXPIRE_OPTIONS_HOURS = (0, 24, 72, 168)
TRUST_TARGET_OPTIONS = (0, 20, 50, 100)
CAPTCHA_MODE_OPTIONS = ("math", "word", "button")
CAPTCHA_MAX_TRIES_OPTIONS = (3, 5, 0)
CAPTCHA_BAN_SECONDS = 3600

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
SIGHTENGINE_USER = os.getenv("SIGHTENGINE_USER", "").strip()
SIGHTENGINE_SECRET = os.getenv("SIGHTENGINE_SECRET", "").strip()
NSFW_API_URL = os.getenv("NSFW_API_URL", "").strip()
NSFW_API_KEY = os.getenv("NSFW_API_KEY", "").strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
NSFW_ENABLE_FFMPEG = os.getenv("NSFW_ENABLE_FFMPEG", "0").strip().lower() in {"1", "true", "yes"}
NSFW_SCORE_EXPLICIT = float(os.getenv("NSFW_SCORE_EXPLICIT", "0.15") or "0.15")
NSFW_SCORE_EROTICA = float(os.getenv("NSFW_SCORE_EROTICA", "0.45") or "0.45")
NSFW_SCORE_SUGGESTIVE = float(os.getenv("NSFW_SCORE_SUGGESTIVE", "0.25") or "0.25")
NSFW_SCORE_COMBINED = float(os.getenv("NSFW_SCORE_COMBINED", "0.48") or "0.48")
NSFW_SE_FALLBACK_MIN = float(os.getenv("NSFW_SE_FALLBACK_MIN", "0.02") or "0.02")
NSFW_PARALLEL_SE = os.getenv("NSFW_PARALLEL_SE", "1").strip().lower() in {"1", "true", "yes"}
MEDIA_LOCK_MIN_MSGS = int(os.getenv("MEDIA_LOCK_MIN_MSGS", "5") or "5")

AI_SYSTEM_PROMPT = (
    "أنت BanShield AI، مساعد أمني عربي متخصص حصرياً في:\n"
    "1. حماية حساب تلجرام من الاختراق والتصيّد.\n"
    "2. التحقق بخطوتين (2FA)، كلمة مرور السحابة، فحص الجلسات النشطة، والخصوصية.\n"
    "3. فهم قيود @SpamBot الرسمية وكتابة التماس (Appeal) مهذب.\n"
    "4. أمان المجموعات: كشف الروابط المشبوهة، السبام، البوتات الضارة، وصلاحيات المشرفين.\n"
    "قواعد صارمة:\n"
    "- أجب بالعربية الواضحة وباختصار (أقل من 180 كلمة).\n"
    "- إذا سُئلت خارج أمان تلجرام، ارفض بلطف في جملة واحدة.\n"
    "- لا تطلب أبداً كلمة السر أو كود الدخول أو التوكن."
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("banshield_ai")

_SUPPORTS_BUTTON_STYLE = "style" in inspect.signature(InlineKeyboardButton).parameters
_SUPPORTS_BUTTON_ICON = "icon_custom_emoji_id" in inspect.signature(InlineKeyboardButton).parameters

# معرّفات الإيموجي المميّز (من حزم المستخدم) مع بديل إيموجي قياسي متوافق مع Telegram API
CE: dict[str, tuple[str, str]] = {
    "shield": ("5976567925778158529", "✅"),
    "check": ("5355334037789491413", "✅"),
    "check_bold": ("5354826321115493851", "✅"),
    "check_white": ("5354874136986399235", "✅"),
    "red_badge": ("5978724583476301154", "🔴"),
    "fake": ("5355319714073555683", "🚫"),
    "ban": ("5978911852640341293", "⛔"),
    "blocked": ("5355218438744717412", "🚫"),
    "warn": ("5355007079109115286", "⚠️"),
    "bolt": ("5354989130440784327", "⚡"),
    "ai": ("5971796410385829300", "🤖"),
    "star": ("5978776771623914876", "⭐"),
    "gear": ("5355041185444410601", "⚙️"),
    "admin": ("5355087897508722749", "🛡️"),
    "owner": ("5354945042601490678", "👑"),
    "user": ("5355181579335381360", "👤"),
    "user_ok": ("5355194610266158984", "✅"),
    "bell": ("5355028025664614536", "🔔"),
    "link": ("5354970924074417429", "🔗"),
    "pin": ("5355193802812305868", "📌"),
    "refresh": ("5355264644002885848", "🔄"),
    "dots": ("5971795547097402781", "⏳"),
    "wave": ("5354902526720225494", "👋"),
    "globe": ("5352827894307503157", "🌐"),
    "stats": ("6030739184346472937", "📊"),
    "pulse": ("6030614754848940813", "📈"),
    "doc": ("6032735639764476339", "📄"),
    "info": ("6032854511574327420", "ℹ️"),
    "close": ("6030565019127653313", "✖️"),
    "dot_green": ("5978649649181888551", "🟢"),
    "down": ("5355194215129169036", "⬇️"),
    "telegram": ("5355319293166763440", "✈️"),
    "vip": ("5354995255064147148", "🎉"),
    "clock": ("6030590591362931723", "⏱️"),
    # --- New TajalyanEmoji pack additions (v20) ---
    "check_blue": ("5972185809300753162", "✅"),
    "laptop": ("5971818172985117571", "💻"),
    "dev_coder": ("5971831809506282660", "🧑‍💻"),
    "shield_silver": ("5895483165182529286", "🛡️"),
    "lock_shield": ("5897604269141398480", "🔐"),
    "brain": ("5895617412975299964", "🧠"),
    "gears_blue": ("5895592588064328942", "⚙️"),
    "dot_teal": ("5895501839700331939", "🟢"),
    "dot_lime": ("5895403643863043222", "🟢"),
    "heart": ("5895627939940142862", "❤️"),
    "tg_pink": ("5895407084131848348", "✈️"),
    "badge_crimson": ("5895553744380103925", "✅"),
    "fire": ("5895653091268628360", "🔥"),
    "crown_gold": ("5852931201899171394", "👑"),
    "toggle": ("5852461216512871790", "🔘"),
    "gear_alt": ("5852967837970206643", "⚙️"),
    "astronaut": ("5895720492190404869", "🚀"),
    "crest": ("5895709153476742796", "🛡️"),
    "sparkle": ("5895583431194054511", "✨"),
    "badge_gold": ("5895515811228945829", "🏅"),
    "folder": ("5897785405092138893", "📁"),
    "clock_24": ("5895288113537748673", "⏰"),
    "star_gold": ("5895511022340411227", "⭐"),
    "tg_blue": ("5895735846698487922", "✈️"),
    "github": ("5895452700979499096", "💻"),
    "bolt_blue": ("5852800639188341430", "⚡"),
    "tg_outline": ("5852684155380304970", "✈️"),
    "scam_badge": ("5852828955907723061", "🚨"),
    "free_badge": ("5852849902463225394", "🟢"),
    "busy_badge": ("5852624880536653327", "🟡"),
    "ban_badge": ("5852938988674879202", "⛔"),
    "free_solid": ("5852779121402188098", "✅"),
    "no_entry": ("5852477713482255786", "🚫"),
    "clock_alt": ("5852614259082530343", "⏱️"),
    # --- v65 verified custom emoji pack additions ---
    "owner_pill": ("6168150942085554463", "👑"),
    "owner_cyan": ("6167833707211138296", "👑"),
    "admin_pill": ("6168115242317389884", "🛡️"),
    "admin_dark": ("6168146934881066909", "🛡️"),
    "vip_pill": ("6167744191502753249", "⭐"),
    "vip_red": ("6068876312091565803", "⭐"),
    "vip_crown": ("6131925328190251618", "👑"),
    "vip_purple": ("6134239430799533791", "👑"),
    "online_pill": ("6168203959161855376", "🟢"),
    "open_pill": ("6168118450657959553", "🟢"),
    "close_pill": ("6167934235215665829", "🔴"),
    "off_red": ("6167959158910885425", "🔴"),
    "busy_pill": ("6165932299419393144", "🟡"),
    "update_pill": ("6167927539361651976", "🔄"),
    "scam_pill": ("6167850350209410076", "🚨"),
    "channel_pill": ("6167736357482405428", "📢"),
    "group_pill": ("6165882821396144639", "👥"),
    "id_pill": ("6165908720048940305", "🆔"),
    "verified_blue": ("6165792588428222871", "✅"),
    "verified_gold": ("6328037439050884026", "✅"),
    "check_green": ("6244507089717178256", "✅"),
    "check_circle_green": ("6321148968638095775", "✅"),
    "check_circle_red": ("6318658162484324120", "✅"),
    "close_circle_red": ("6321348899365727450", "✖️"),
    "ban_red": ("6125085841879474761", "🚫"),
    "stop_oct": ("6165971486701004421", "🛑"),
    "stop_hand": ("6325514936038465701", "🛑"),
    "warn_yellow": ("6244250542730649838", "⚠️"),
    "warn_red": ("6244587255281753842", "🚨"),
    "warn_blue": ("6125396690137525270", "⚠️"),
    "alert_green": ("6246606542745902706", "⚠️"),
    "fire_new": ("6125283968720839738", "🔥"),
    "fire_green": ("6247044333057351310", "🔥"),
    "fire_hot": ("6325480498990685241", "🔥"),
    "crown_new": ("6145470813228245968", "👑"),
    "crown_neon": ("6244699542906740786", "👑"),
    "diamond": ("6244556928517678768", "💎"),
    "crystal": ("6145348621408674530", "💎"),
    "medal": ("6123122981695661553", "🥇"),
    "fireworks": ("6325489939328802332", "🎆"),
    "trash_bin": ("6244594393517399739", "🗑️"),
    "gear_green": ("6246906206909112158", "⚙️"),
    "gear_silver": ("6244607119505500193", "⚙️"),
    "gears_new": ("6328071176018991795", "⚙️"),
    "globe_new": ("6244724019925362233", "🌐"),
    "pin_new": ("6244385482013155972", "📌"),
    "pin_neon": ("6325368567847984160", "📌"),
    "bell_new": ("6145697231019189471", "🔔"),
    "bolt_gold": ("6145243802731816573", "⚡"),
    "tg_plane": ("6167893527515637413", "✈️"),
    "share_green": ("6134069796771211426", "↗️"),
    "share_blue": ("6325493285108324901", "↗️"),
    "download_new": ("6325435393244142578", "⬇️"),
    "download_blue": ("6325595067243306897", "⬇️"),
    "loading_blue": ("6325539120999309751", "⏳"),
    "loading_dots": ("6125398373764702844", "⏳"),
    "music_note": ("6327710458895672399", "🎵"),
    "disco": ("6325391150786027177", "🪩"),
    "play_neon": ("6327879139441253825", "▶️"),
    "link_pill": ("6167719113188714701", "🔗"),
    "link_gold": ("6327793304519843123", "🔗"),
    "moon_new": ("6165568081897726986", "🌙"),
    "sun_new": ("6168233834954367221", "☀️"),
    "thumbs_up": ("6145654723727860453", "👍"),
    "handshake": ("6145667179133020042", "🤝"),
    "ring_green": ("6123101124607091603", "🟢"),
    "wave_green": ("6321136212585226869", "🟢"),
    "arrows_purple": ("6068601756307168994", "»"),
    "bot_gold": ("6168232774097445000", "🤖"),
}

_TG_EMOJI_RE = re.compile(r'<tg-emoji\s+emoji-id="[^"]+">(.*?)</tg-emoji>')


def ce(key: str) -> str:
    emoji_id, fallback = CE.get(key, ("", "•"))
    if USE_CUSTOM_EMOJI and emoji_id:
        return f'<tg-emoji emoji-id="{emoji_id}">{fallback}</tg-emoji>'
    return fallback


def ce_id(key: str) -> str | None:
    item = CE.get(key)
    return item[0] if item else None


def strip_custom_emoji(text: str) -> str:
    return _TG_EMOJI_RE.sub(r"\1", text)


def strip_kb_icons(kb: InlineKeyboardMarkup | None, drop_style: bool = False) -> InlineKeyboardMarkup | None:
    if kb is None:
        return None
    rows: list[list[InlineKeyboardButton]] = []
    for row in kb.inline_keyboard:
        new_row: list[InlineKeyboardButton] = []
        for b in row:
            kwargs: dict[str, object] = {"text": b.text}
            if b.callback_data is not None:
                kwargs["callback_data"] = b.callback_data
            if b.url is not None:
                kwargs["url"] = b.url
            if not drop_style and _SUPPORTS_BUTTON_STYLE and getattr(b, "style", None) is not None:
                kwargs["style"] = b.style
            new_row.append(InlineKeyboardButton(**kwargs))  # type: ignore[arg-type]
        rows.append(new_row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def safe_answer(message: Message, text: str, reply_markup: InlineKeyboardMarkup | None = None) -> Message:
    try:
        return await message.answer(text, reply_markup=reply_markup)
    except TelegramBadRequest as err:
        logger.warning("safe_answer fallback 1: %s", err)
        try:
            return await message.answer(strip_custom_emoji(text), reply_markup=strip_kb_icons(reply_markup))
        except TelegramBadRequest as err2:
            logger.warning("safe_answer fallback 2 (drop style): %s", err2)
            return await message.answer(strip_custom_emoji(text), reply_markup=strip_kb_icons(reply_markup, drop_style=True))


async def safe_answer_photo(
    message: Message, photo: FSInputFile | str, caption: str, reply_markup: InlineKeyboardMarkup | None = None
) -> Message:
    try:
        return await message.answer_photo(photo, caption=caption, reply_markup=reply_markup)
    except TelegramBadRequest as err:
        logger.warning("safe_answer_photo fallback 1: %s", err)
        try:
            return await message.answer_photo(photo, caption=strip_custom_emoji(caption), reply_markup=strip_kb_icons(reply_markup))
        except TelegramBadRequest as err2:
            logger.warning("safe_answer_photo fallback 2 (drop style): %s", err2)
            return await message.answer_photo(photo, caption=strip_custom_emoji(caption), reply_markup=strip_kb_icons(reply_markup, drop_style=True))


async def safe_edit_view(target: Message, text: str, reply_markup: InlineKeyboardMarkup | None = None) -> None:
    """يعدّل الرسالة (caption أو text) مع fallback تلقائي إذا رفض تلجرام أي إيموجي مميّز."""
    attempts = [
        (text, reply_markup),
        (strip_custom_emoji(text), strip_kb_icons(reply_markup)),
    ]
    for t, kb in attempts:
        try:
            if target.photo:
                await target.edit_caption(caption=t, reply_markup=kb)
            else:
                await target.edit_text(text=t, reply_markup=kb)
            return
        except TelegramBadRequest as err:
            if "message is not modified" in str(err).lower():
                return
            logger.warning("safe_edit_view retry: %s", err)
    await target.answer(strip_custom_emoji(text), reply_markup=strip_kb_icons(reply_markup))


async def safe_send(bot: Bot, chat_id: int, text: str, reply_markup: InlineKeyboardMarkup | None = None) -> Message | None:
    try:
        return await bot.send_message(chat_id, text, reply_markup=reply_markup)
    except TelegramBadRequest as err:
        logger.warning("safe_send fallback triggered: %s", err)
        return await bot.send_message(chat_id, strip_custom_emoji(text), reply_markup=strip_kb_icons(reply_markup))
    except TelegramAPIError as err:
        logger.warning("safe_send failed (%s): %s", chat_id, err)
        return None


SpamCheckResult = Literal["limited", "free", "unknown"]
GroupMode = Literal["auto", "approval"]
ButtonStyleName = Literal["primary", "success", "danger"] | None

LIMITED_MARKERS = (
    "account is limited", "account was limited", "temporarily limited",
    "can only send messages to mutual", "while the account is limited",
    "some users are restricted", "released on", "unfortunately",
    "حسابك مقيّد", "حسابك مقيد", "تم تقييد", "حسابك محظور",
    "مقيّد مؤقت", "مقيد مؤقت", "يمكنك فقط إرسال الرسائل",
    "جهات الاتصال المتبادلة", "للأسف",
    "votre compte est limité", "compte limité", "limité temporairement",
    "contacts mutuels", "malheureusement",
)
FREE_MARKERS = (
    "good news", "no limits", "free as a bird", "no restrictions",
    "أخبار سارة", "لا توجد قيود", "لاتوجد قيود", "لا يوجد أي قيود", "لا قيود", "غير مقيد", "غير مقيّد", "حر كالطائر", "حر طليق", "أنت حر",
    "bonne nouvelle", "aucune limite", "libre comme un oiseau", "pas de limite",
)

LINK_PATTERN = re.compile(r"(?i)(https?://|www\.|t\.me/|telegram\.me/|@[a-z0-9_]{4,})")
SHORT_LINK_PATTERN = re.compile(
    r"(?i)(?:https?://)?(?:www\.)?(?:bit\.ly|tinyurl\.com|t\.co|goo\.gl|rb\.gy|is\.gd|cutt\.ly|ow\.ly|shorturl\.at|tiny\.cc|lnkd\.in|buff\.ly|rebrand\.ly|clck\.ru|vk\.cc|t\.me/\+|t\.me/joinchat/)[\w\-./?=&%+]*"
)
PHISHING_PATTERN = re.compile(
    r"(?i)(?:free\s*(?:telegram\s*)?premium|nitro|gift\s*card|login\s*code|otp|verify\s*wallet|claim\s*reward|airdrop|seed\s*phrase|شحن\s*مجاني|كود\s*تليجرام)"
)

SECURITY_KEYWORDS = (
    "حماية", "أمان", "امان", "حساب", "اختراق", "تهكير", "كود", "رمز", "تحقق",
    "باسورد", "كلمة سر", "جلسة", "جلسات", "جهاز", "رابط", "روابط", "تصيد",
    "احتيال", "محظور", "مقيد", "مقيّد", "حظر", "قيد", "سبام", "خصوصية", "تلجرام",
    "تليجرام", "التماس", "بوت", "مشرف", "مجموعة", "قروب",
    "2fa", "password", "session", "link", "phishing", "scam", "hack", "spambot",
    "spam", "ban", "limit", "privacy", "security", "appeal", "telegram", "token", "bot",
)

CHECKLIST_ITEMS: tuple[tuple[str, str], ...] = (
    ("2fa", "تفعيل التحقق بخطوتين (كلمة مرور السحابة)"),
    ("sessions", "فحص الجلسات النشطة وحذف الأجهزة الغريبة"),
    ("phone", "إخفاء رقم الهاتف (لا أحد)"),
    ("calls", "تقييد المكالمات والإضافة للمجموعات لجهات الاتصال"),
    ("codes", "عدم مشاركة كود دخول تلجرام مع أي شخص"),
)

CAPTCHA_WORD_ITEMS: tuple[tuple[str, str], ...] = (
    ("التاج", "owner"),
    ("النجمة", "star"),
    ("البرق", "bolt"),
    ("الجرس", "bell"),
)


def btn(
    text: str,
    *,
    style: ButtonStyleName = None,
    callback_data: str | None = None,
    url: str | None = None,
    emoji_id: str | None = None,
) -> InlineKeyboardButton:
    kwargs: dict[str, object] = {"text": text}
    if callback_data is not None:
        kwargs["callback_data"] = callback_data
    if url is not None:
        kwargs["url"] = url
    if style is not None and _SUPPORTS_BUTTON_STYLE:
        kwargs["style"] = style
    if emoji_id and USE_CUSTOM_EMOJI and _SUPPORTS_BUTTON_ICON:
        kwargs["icon_custom_emoji_id"] = emoji_id
    return InlineKeyboardButton(**kwargs)  # type: ignore[arg-type]


def parse_verify_payload(payload: str) -> tuple[int, int | None] | None:
    if not payload.startswith("verify_"):
        return None
    parts = payload.removeprefix("verify_").split("_")
    try:
        if len(parts) == 1:
            return int(parts[0]), None
        if len(parts) == 2:
            return int(parts[0]), int(parts[1])
    except ValueError:
        return None
    return None


def safe_name(name: str) -> str:
    return html.escape(name or "عضو")


def short_excerpt(text: str, max_len: int = 180) -> str:
    cleaned = " ".join(text.split())
    return cleaned if len(cleaned) <= max_len else cleaned[: max_len - 1] + "..."


def fmt_time_ago(ts: int) -> str:
    diff = max(0, int(time.time()) - ts)
    if diff < 60:
        return f"قبل {diff}ث"
    if diff < 3600:
        return f"قبل {diff // 60}د"
    if diff < 86400:
        return f"قبل {diff // 3600}س"
    return f"قبل {diff // 86400}ي"


def fmt_expire_label(hours: int) -> str:
    return {0: "دائم", 24: "24 ساعة", 72: "3 أيام", 168: "7 أيام"}.get(hours, f"{hours}س")


def fmt_trust_label(target: int) -> str:
    return "معطّل" if target <= 0 else f"{target} رسالة"


def fmt_captcha_mode_label(mode: str) -> str:
    return {"math": "حسابية", "word": "اختيار رمز", "button": "ضغطة واحدة"}.get(mode, "حسابية")


def fmt_captcha_tries_label(tries: int) -> str:
    return "غير محدود" if tries <= 0 else f"{tries} محاولات"


def analyze_spambot_text(text: str) -> SpamCheckResult:
    normalized = " ".join(text.lower().split())
    if not normalized:
        return "unknown"
    if any(marker in normalized for marker in FREE_MARKERS):
        return "free"
    if any(marker in normalized for marker in LIMITED_MARKERS):
        return "limited"
    return "unknown"


def has_disallowed_link(message: Message) -> bool:
    text = message.text or message.caption or ""
    if LINK_PATTERN.search(text):
        return True
    entities = (message.entities or []) + (message.caption_entities or [])
    return any(ent.type in {"url", "text_link", "mention", "text_mention"} for ent in entities)


def has_short_link(text: str) -> bool:
    return bool(text and SHORT_LINK_PATTERN.search(text))


# ---------------------------------------------------------------------------
# فلتر منع المحتوى الإباحي الخفيف (~0 MB RAM — روابط + كلمات + حزم ملصقات)
# ---------------------------------------------------------------------------

NSFW_DOMAIN_PATTERN = re.compile(
    r"(?:https?://)?(?:www\.)?(?:"
    r"pornhub|xvideos|xnxx|xhamster|redtube|youporn|spankbang|eporner|tube8|"
    r"txxx|hqporner|beeg|motherless|brazzers|bangbros|onlyfans|fansly|"
    r"chaturbate|stripchat|cam4|bongacams|livejasmin|myfreecams|"
    r"rule34|nhentai|hentaihaven|hanime|e-hentai|gelbooru|danbooru|sex\.com|"
    r"adultfriendfinder|fapello|coomer\.party|kemono\.party|erome|redgifs"
    r")(?:\.[a-z]{2,})?(?:/|\b)",
    re.IGNORECASE,
)

NSFW_KEYWORD_PATTERN = re.compile(
    r"(?<!\w)(?:"
    # English
    r"porn|porno|pornography|xxx|nsfw|hentai|nudes?|nudity|blowjob|handjob|"
    r"cumshot|gangbang|milf|onlyfans|camgirl|sexvideo|sextape|hotsex|"
    # Arabic
    r"سكس|سكسي|اباحي|إباحي|اباحية|إباحية|اباحيه|إباحيه|بورن|بورنو|"
    r"نيك|نيج|جنسيه|جنسية|افلام\s+سكس|مقاطع\s+سكس|مقطع\s+اباحي|فيديو\s+اباحي|"
    r"شرموط|شرموطه|شرموطة|قحبه|قحبة|عاهرة|دعارة|صور\s+عارية|عاري|عارية|"
    r"سحاق|لواط|استمناء|كسها|زبر|زبك|قضيب|"
    # Portuguese
    r"putaria|buceta|piroca|xvideos|novinha\s+pelada|nuds?|boquete|suruba|"
    # Russian NSFW & sub-for-full adult bait
    r"порно|секс|интим|нюдс\w*|онлифанс|слив\w*|фулл\w*|скину\s+фулл|"
    r"подпишешься\s+на\s+(?:эти\s+)?канал\w*|я\s+подписался|"
    r"шлюх\w*|эскорт\w*|обнажен\w*|трах\w*|минет|хентай|сиськ\w*|"
    r"попка|голая|голые|без\s+одежды|18\+|"
    # English / Arabic bait phrases
    r"send\s+nudes|free\s+onlyfans|full\s+video\s+in\s+bio|leaks\s+18"
    r")(?!\w)|🔞",
    re.IGNORECASE,
)

NSFW_STICKER_PATTERN = re.compile(
    r"(?:nsfw|porn|hentai|xxx|18plus|18_plus|sex|nude|boobs|ass|dick|pussy|adult|erotic|ecchi)",
    re.IGNORECASE,
)


def is_nsfw_message(message: Message, raw_text: str) -> str:
    """Returns a short reason key if message matches lightweight NSFW checks, else ''."""
    # Check visible text / caption
    if raw_text:
        if NSFW_DOMAIN_PATTERN.search(raw_text):
            return "domain"
        if NSFW_KEYWORD_PATTERN.search(raw_text):
            return "keyword"
    # Check inline keyboard button labels (common in "Я ПОДПИСАЛСЯ" adult bait spam)
    rm = getattr(message, "reply_markup", None)
    if rm and getattr(rm, "inline_keyboard", None):
        for row in rm.inline_keyboard:
            for b in row:
                btxt = getattr(b, "text", "") or ""
                burl = getattr(b, "url", "") or ""
                if (burl and NSFW_DOMAIN_PATTERN.search(burl)) or (btxt and NSFW_KEYWORD_PATTERN.search(btxt)):
                    return "bait_button"
    # Check hidden text_link URLs in entities
    for ent in (message.entities or []) + (message.caption_entities or []):
        url = getattr(ent, "url", None) or ""
        if url and NSFW_DOMAIN_PATTERN.search(url):
            return "domain"
    # Check forwarded source chat title/username
    fwd_chat = getattr(message, "forward_from_chat", None)
    if fwd_chat:
        fwd_meta = f"{getattr(fwd_chat, 'title', '') or ''} {getattr(fwd_chat, 'username', '') or ''}"
        if fwd_meta.strip() and (NSFW_DOMAIN_PATTERN.search(fwd_meta) or NSFW_KEYWORD_PATTERN.search(fwd_meta) or "+18" in fwd_meta or "18+" in fwd_meta):
            return "forward"
    # Check attached file / video name
    for media_attr in ("document", "video", "animation"):
        media_obj = getattr(message, media_attr, None)
        fname = (getattr(media_obj, "file_name", None) or "") if media_obj else ""
        if fname and (NSFW_KEYWORD_PATTERN.search(fname) or NSFW_STICKER_PATTERN.search(fname)):
            return "filename"
    # Check sticker pack name
    st = getattr(message, "sticker", None)
    if st:
        set_name = (getattr(st, "set_name", None) or "")
        if set_name and NSFW_STICKER_PATTERN.search(set_name):
            return "sticker"
    return ""


# In-memory cache of scanned file_unique_id -> (reason, score) to save free API quota
_NSFW_MEDIA_CACHE: dict[str, tuple[str, float]] = {}
_NSFW_LAST_STATUS: str = "no_scan_yet"
_NSFW_LAST_SE_STATUS: str = "no_scan_yet"

_CHAT_OWNER_CACHE: dict[int, tuple[float, int | None, str]] = {}

_ADMIN_NSFW_STRIKES: dict[tuple[int, int], int] = {}
_RAID_JOIN_TIMES: dict[int, list[float]] = {}
_RAID_LOCK_ACTIVE: set[int] = set()
_NIGHT_MODE_CHATS: set[int] = set()
_CHAT_LOCKS: dict[int, set[str]] = {}

def _schedule_delete(msg: Message | None, delay: float = 20.0) -> None:
    """Deletes a temporary bot reply after `delay` seconds so the chat stays clean."""
    if not msg:
        return
    async def _do_del() -> None:
        await asyncio.sleep(delay)
        try:
            await msg.delete()
        except TelegramAPIError:
            pass
    asyncio.create_task(_do_del())

async def _auto_reopen_after_raid(bot: Bot, chat_id: int, delay: float = 120.0) -> None:
    await asyncio.sleep(delay)
    _RAID_LOCK_ACTIVE.discard(chat_id)
    try:
        await bot.set_chat_permissions(
            chat_id=chat_id,
            permissions=ChatPermissions(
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
            ),
        )
        await safe_send(bot, chat_id, f"{ce('check')} انتهى وضع الحماية من الغارات — تم إعادة فتح الدردشة تلقائياً.")
    except TelegramAPIError as err:
        logger.warning("Raid auto-reopen failed for %s: %s", chat_id, err)


async def _get_chat_owner_info(bot: Bot, chat_id: int) -> tuple[int | None, str]:
    """Returns (owner_user_id, owner_display_name) cached for 5 minutes."""
    now = time.monotonic()
    cached = _CHAT_OWNER_CACHE.get(chat_id)
    if cached and (now - cached[0]) < 300.0:
        return cached[1], cached[2]
    try:
        admins = await bot.get_chat_administrators(chat_id)
        for adm in admins:
            if adm.status == "creator" and adm.user:
                name = safe_name(adm.user.full_name or "المالك")
                _CHAT_OWNER_CACHE[chat_id] = (now, adm.user.id, name)
                return adm.user.id, name
    except TelegramAPIError as err:
        logger.warning("get_chat_administrators owner lookup failed for %s: %s", chat_id, err)
    _CHAT_OWNER_CACHE[chat_id] = (now, None, "المالك")
    return None, "المالك"

async def _get_sender_role(bot: Bot, chat_id: int, user_id: int) -> str:
    """Returns 'creator', 'administrator', or 'member'."""
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        st = getattr(member, "status", "member")
        if hasattr(st, "value"):
            st = st.value
        return str(st or "member")
    except TelegramAPIError:
        return "member"

_NSFW_CACHE_ORDER: deque[str] = deque(maxlen=500)


def _extract_scannable_media(message: Message) -> tuple[str, str] | None:
    """Returns (file_id, file_unique_id) for the fastest compact image/thumbnail to scan."""
    if message.photo:
        # Use compact photo (~15-40KB): fast download+upload, sharp enough for 224x224 NSFWJS
        ph = message.photo[1] if len(message.photo) >= 2 else message.photo[0]
        return ph.file_id, ph.file_unique_id
    st = getattr(message, "sticker", None)
    if st and not getattr(st, "is_animated", False) and not getattr(st, "is_video", False):
        thumb = getattr(st, "thumbnail", None) or getattr(st, "thumb", None)
        if thumb:
            return thumb.file_id, thumb.file_unique_id
        return st.file_id, st.file_unique_id
    if st:
        thumb = getattr(st, "thumbnail", None) or getattr(st, "thumb", None)
        if thumb:
            return thumb.file_id, thumb.file_unique_id
    for media_attr in ("video", "animation", "video_note"):
        media_obj = getattr(message, media_attr, None)
        if not media_obj:
            continue
        thumb = getattr(media_obj, "thumbnail", None) or getattr(media_obj, "thumb", None)
        if thumb:
            return thumb.file_id, thumb.file_unique_id
    return None


def _cache_nsfw_result(uniq_id: str, result: tuple[str, float]) -> None:
    if uniq_id not in _NSFW_MEDIA_CACHE:
        if len(_NSFW_CACHE_ORDER) >= 500:
            oldest = _NSFW_CACHE_ORDER.popleft()
            _NSFW_MEDIA_CACHE.pop(oldest, None)
        _NSFW_CACHE_ORDER.append(uniq_id)
    _NSFW_MEDIA_CACHE[uniq_id] = result


_NSFW_HTTP_SESSION: aiohttp.ClientSession | None = None


def _get_nsfw_http_session() -> aiohttp.ClientSession:
    global _NSFW_HTTP_SESSION
    if _NSFW_HTTP_SESSION is None or _NSFW_HTTP_SESSION.closed:
        _NSFW_HTTP_SESSION = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=18))
    return _NSFW_HTTP_SESSION



async def _scan_via_openai_moderation(img_bytes: bytes, caption: str = "") -> tuple[str, float, bool]:
    """Scans image (+ optional caption) via OpenAI free omni-moderation-latest endpoint."""
    b64 = base64.b64encode(img_bytes).decode("ascii")
    inputs: list[dict] = [
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}
    ]
    if caption and caption.strip():
        inputs.append({"type": "text", "text": caption.strip()[:1000]})
    payload = {"model": "omni-moderation-latest", "input": inputs}
    headers = {"Authorization": f"Bearer {OPENAI_API_KEY}", "Content-Type": "application/json"}
    session = _get_nsfw_http_session()
    global _NSFW_LAST_STATUS
    try:
        async with session.post("https://api.openai.com/v1/moderations", json=payload, headers=headers) as resp:
            if resp.status != 200:
                body = (await resp.text())[:140]
                _NSFW_LAST_STATUS = f"openai_http_{resp.status}: {body}"
                logger.warning("OpenAI moderation HTTP %s: %s", resp.status, body)
                return "", 0.0, False
            data = await resp.json()
    except Exception as err:
        _NSFW_LAST_STATUS = f"openai_err: {err}"
        logger.warning("OpenAI moderation exception: %s", err)
        return "", 0.0, False
    results = data.get("results") or []
    if not results:
        _NSFW_LAST_STATUS = "openai_empty_results"
        return "", 0.0, False
    r0 = results[0]
    cats = r0.get("categories") or {}
    scores = r0.get("category_scores") or {}
    s_sex = float(scores.get("sexual") or 0.0)
    s_minors = float(scores.get("sexual/minors") or 0.0)
    s_vgraph = float(scores.get("violence/graphic") or 0.0)
    _NSFW_LAST_STATUS = f"openai_ok sex={s_sex:.2f} minors={s_minors:.2f} flagged={r0.get('flagged')}"
    logger.info("OpenAI mod scores: sexual=%.2f minors=%.2f v_graph=%.2f flagged=%s", s_sex, s_minors, s_vgraph, r0.get("flagged"))
    if cats.get("sexual/minors") or s_minors >= 0.30:
        return ("image_explicit", max(s_minors, s_sex, 0.99), True)
    if cats.get("sexual") or s_sex >= NSFW_SCORE_EXPLICIT:
        return ("image_explicit", max(s_sex, 0.65 if cats.get("sexual") else s_sex), True)
    if cats.get("violence/graphic") or s_vgraph >= 0.70:
        return ("image_erotica", s_vgraph, True)
    return ("", max(s_sex, s_minors, s_vgraph), True)



async def _extract_frames_remote(clip_bytes: bytes, duration: float = 0.0) -> list[bytes]:
    """Uploads short GIF/video to Render ffmpeg microservice (/extract-frames) and returns JPEG frame bytes."""
    if not NSFW_API_URL:
        return []
    base = NSFW_API_URL.rstrip("/")
    for suffix in ("/check", "/extract-frames"):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
    url = base.rstrip("/") + "/extract-frames"
    headers = {"x-api-key": NSFW_API_KEY} if NSFW_API_KEY else {}
    form = aiohttp.FormData()
    form.add_field("media", clip_bytes, filename="clip.mp4", content_type="video/mp4")
    if duration > 0:
        form.add_field("duration", f"{duration:.2f}")
    session = _get_nsfw_http_session()
    try:
        async with session.post(url, data=form, headers=headers) as resp:
            if resp.status != 200:
                logger.warning("Remote /extract-frames HTTP %s", resp.status)
                return []
            data = await resp.json()
        if data.get("status") != "success":
            return []
        out: list[bytes] = []
        for b64_f in (data.get("frames") or [])[:4]:
            try:
                out.append(base64.b64decode(b64_f))
            except Exception:
                pass
        logger.info("Remote /extract-frames returned %d frames (dur=%s)", len(out), data.get("duration"))
        return out
    except Exception as err:
        logger.warning("Remote /extract-frames failed: %s", err)
        return []


async def _scan_via_custom_nsfwjs(img_bytes: bytes) -> tuple[str, float]:
    url = NSFW_API_URL
    if not url.endswith("/check"):
        url = url.rstrip("/") + "/check"
    headers = {"x-api-key": NSFW_API_KEY} if NSFW_API_KEY else {}
    session = _get_nsfw_http_session()
    data = None
    for attempt in range(2):
        form = aiohttp.FormData()
        form.add_field("media", img_bytes, filename="scan.jpg", content_type="image/jpeg")
        async with session.post(url, data=form, headers=headers) as resp:
            if resp.status == 429 and attempt == 0:
                await asyncio.sleep(0.8)
                continue
            if resp.status != 200:
                logger.warning("NSFWJS API HTTP %s", resp.status)
                return "", 0.0
            data = await resp.json()
            break
    if not data or data.get("status") != "success":
        return "", 0.0
    scores = data.get("scores") or {}
    s_porn = float(scores.get("Porn") or 0.0)
    s_hentai = float(scores.get("Hentai") or 0.0)
    s_sexy = float(scores.get("Sexy") or 0.0)
    combined = s_porn + s_hentai + s_sexy
    logger.info("NSFWJS scores: Porn=%.2f Hentai=%.2f Sexy=%.2f Combined=%.2f", s_porn, s_hentai, s_sexy, combined)
    if s_porn >= NSFW_SCORE_EXPLICIT or s_hentai >= NSFW_SCORE_EXPLICIT:
        return ("image_explicit", max(s_porn, s_hentai))
    if s_sexy >= NSFW_SCORE_SUGGESTIVE:
        return ("image_suggestive", s_sexy)
    if combined >= NSFW_SCORE_COMBINED:
        return ("image_explicit", min(combined, 1.0))
    return ("", max(s_porn, s_hentai, s_sexy))


async def _scan_via_sightengine(img_bytes: bytes) -> tuple[str, float, bool]:
    """Scans image bytes via Sightengine nudity-2.1 (catches erotica & suggestive outfits)."""
    global _NSFW_LAST_SE_STATUS
    form = aiohttp.FormData()
    form.add_field("models", "nudity-2.1")
    form.add_field("api_user", SIGHTENGINE_USER)
    form.add_field("api_secret", SIGHTENGINE_SECRET)
    form.add_field("media", img_bytes, filename="scan.jpg", content_type="image/jpeg")
    session = _get_nsfw_http_session()
    try:
        async with session.post("https://api.sightengine.com/1.0/check.json", data=form) as resp:
            if resp.status != 200:
                _NSFW_LAST_SE_STATUS = f"se_http_{resp.status}"
                logger.warning("Sightengine HTTP %s", resp.status)
                return "", 0.0, False
            data = await resp.json()
    except Exception as serr:
        _NSFW_LAST_SE_STATUS = f"se_err: {serr}"
        logger.warning("Sightengine exception: %s", serr)
        return "", 0.0, False
    if data.get("status") != "success":
        _NSFW_LAST_SE_STATUS = f"se_api_err: {data.get('error')}"
        logger.warning("Sightengine error: %s", data.get("error"))
        return "", 0.0, False
    nudity = data.get("nudity") or {}
    s_act = float(nudity.get("sexual_activity") or 0.0)
    s_disp = float(nudity.get("sexual_display") or 0.0)
    s_ero = float(nudity.get("erotica") or 0.0)
    s_sug = float(nudity.get("very_suggestive") or 0.0)
    _NSFW_LAST_SE_STATUS = f"se_ok act={s_act:.2f} disp={s_disp:.2f} ero={s_ero:.2f} sug={s_sug:.2f}"
    if s_act >= NSFW_SCORE_EXPLICIT or s_disp >= NSFW_SCORE_EXPLICIT:
        return ("image_explicit", max(s_act, s_disp), True)
    if s_ero >= NSFW_SCORE_EROTICA:
        return ("image_erotica", s_ero, True)
    if s_sug >= NSFW_SCORE_SUGGESTIVE:
        return ("image_suggestive", s_sug, True)
    return ("", max(s_act, s_disp, s_ero, s_sug), True)


async def scan_image_nsfw_api(bot: Bot, message: Message) -> tuple[str, float]:
    """Ultra-fast parallel scanner: Thumbnail(OpenAI + Sightengine) + Render ffmpeg frames simultaneously."""
    has_openai = bool(OPENAI_API_KEY)
    has_custom = bool(NSFW_API_URL)
    has_se = bool(SIGHTENGINE_USER and SIGHTENGINE_SECRET)
    if not (has_openai or has_custom or has_se):
        return "", 0.0
    target = _extract_scannable_media(message)
    if not target:
        return "", 0.0
    file_id, uniq_id = target
    if uniq_id in _NSFW_MEDIA_CACHE:
        return _NSFW_MEDIA_CACHE[uniq_id]
    try:
        tg_file = await bot.get_file(file_id)
        if not tg_file.file_path:
            return "", 0.0
        buf = io.BytesIO()
        await bot.download_file(tg_file.file_path, destination=buf)
        img_bytes = buf.getvalue()
        if not img_bytes or len(img_bytes) > 8 * 1024 * 1024:
            return "", 0.0
        cap = (message.caption or message.text or "")

        # 1. Start scanning the instant thumbnail immediately in parallel!
        tasks: list[asyncio.Task] = []
        if has_openai:
            tasks.append(asyncio.create_task(_scan_via_openai_moderation(img_bytes, cap)))
        if has_se and (NSFW_PARALLEL_SE or not has_openai):
            tasks.append(asyncio.create_task(_scan_via_sightengine(img_bytes)))

        # 2. For GIF/video/video_note, start Render /extract-frames in parallel with thumbnail scan
        render_task: asyncio.Task | None = None
        media_for_frames = getattr(message, "animation", None) or getattr(message, "video", None) or getattr(message, "video_note", None)
        if media_for_frames and has_custom and has_openai:
            fsize = int(getattr(media_for_frames, "file_size", 0) or 0)
            dur = float(getattr(media_for_frames, "duration", 0) or 0)
            if 0 < fsize <= 8 * 1024 * 1024:
                async def _fetch_remote_frames() -> list[bytes]:
                    try:
                        mfile = await bot.get_file(media_for_frames.file_id)
                        if not mfile.file_path:
                            return []
                        cbuf = io.BytesIO()
                        await bot.download_file(mfile.file_path, destination=cbuf)
                        return await _extract_frames_remote(cbuf.getvalue(), dur)
                    except Exception as rerr:
                        logger.warning("Remote frame extraction failed: %s", rerr)
                        return []
                render_task = asyncio.create_task(_fetch_remote_frames())

        best_res: tuple[str, float] = ("", 0.0)
        any_ok = False
        pending: set[asyncio.Task] = set(tasks)
        if render_task:
            pending.add(render_task)

        while pending:
            done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
            for t in done:
                if render_task and t is render_task:
                    try:
                        rframes = t.result() or []
                    except Exception:
                        rframes = []
                    for fb in rframes:
                        if has_openai:
                            nt = asyncio.create_task(_scan_via_openai_moderation(fb, cap))
                            pending.add(nt)
                    continue
                try:
                    r_key, r_score, ok = t.result()
                except Exception:
                    continue
                if ok:
                    any_ok = True
                    if r_key:
                        for pt in pending:
                            pt.cancel()
                        _cache_nsfw_result(uniq_id, (r_key, r_score))
                        return (r_key, r_score)
                    if r_score > best_res[1]:
                        best_res = ("", r_score)

        # If parallel SE was disabled, run smart fallback SE when OpenAI was borderline
        if has_se and not NSFW_PARALLEL_SE and has_openai and best_res[1] >= NSFW_SE_FALLBACK_MIN:
            r_key, r_score, ok = await _scan_via_sightengine(img_bytes)
            if ok and r_key:
                _cache_nsfw_result(uniq_id, (r_key, r_score))
                return (r_key, r_score)
            if ok and r_score > best_res[1]:
                best_res = ("", r_score)

        if any_ok:
            _cache_nsfw_result(uniq_id, best_res)
            return best_res

        # Final fallback to custom NSFWJS if OpenAI/SE were unreachable
        if has_custom and not has_openai:
            res = await _scan_via_custom_nsfwjs(img_bytes)
            _cache_nsfw_result(uniq_id, res)
            return res
        _cache_nsfw_result(uniq_id, best_res)
        return best_res
    except Exception as err:
        logger.warning("NSFW image scan failed: %s", err)
        return "", 0.0

def analyze_suspicious_link(text: str) -> str | None:
    if not text:
        return None
    if has_short_link(text):
        return "short_link"
    if PHISHING_PATTERN.search(text) and LINK_PATTERN.search(text):
        return "phishing"
    return None


def is_forwarded_message(message: Message) -> bool:
    return getattr(message, "forward_origin", None) is not None


def find_banned_word(text: str, words: list[str]) -> str | None:
    if not text or not words:
        return None
    low = text.lower()
    for w in words:
        if w in low:
            return w
    return None


# ---------------------------------------------------------------------------
# مساعد الذكاء الاصطناعي الأمني
# ---------------------------------------------------------------------------

def is_security_related(question: str) -> bool:
    low = question.lower()
    return any(k in low for k in SECURITY_KEYWORDS)


def offline_security_answer(question: str) -> str:
    low = question.lower()
    if any(k in low for k in ("spambot", "مقيد", "مقيّد", "قيد", "حظر", "التماس", "فك", "appeal")):
        return (
            "لفك قيد @SpamBot:\n"
            "1. افتح البوت الرسمي @SpamBot واضغط /start.\n"
            "2. إذا كان القيد بالخطأ، اختر خيار الاعتراض وأرسل التماساً إنجليزياً مهذباً.\n"
            "3. تجنّب مراسلة غير جهات اتصالك حتى يزول القيد."
        )
    if any(k in low for k in ("2fa", "باسورد", "كلمة سر", "اختراق", "تهكير", "جلس")):
        return (
            "لتأمين حسابك فوراً:\n"
            "1. الإعدادات ← الخصوصية والأمان ← التحقق بخطوتين.\n"
            "2. الإعدادات ← الأجهزة ← إنهاء كل الجلسات غير المعروفة.\n"
            "3. لا تعطِ كود الدخول لأي موقع أو شخص أبداً."
        )
    if any(k in low for k in ("تصيد", "احتيال", "رابط", "phish", "scam")):
        return (
            "احذر من روابط الشحن المجاني أو البريميوم الوهمي التي تطلب رقمك وكود تلجرام. "
            "استعمل فقط التطبيق الرسمي لتلجرام."
        )
    return (
        "أنا مساعد الحماية الذكي. فعّل التحقق بخطوتين، راجع الجلسات النشطة، أخفِ رقمك، "
        "واسألني عن قيود @SpamBot أو أمان الحساب والمجموعات."
    )


async def ask_security_ai(question: str) -> str:
    if not is_security_related(question):
        return "أنا مساعد أمني مخصص فقط لحماية حسابات تلجرام، فك قيود @SpamBot، وأمان المجموعات."
    if not GEMINI_API_KEY:
        return offline_security_answer(question)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    payload = {
        "system_instruction": {"parts": [{"text": AI_SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": question[:800]}]}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 320},
    }
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
            async with session.post(url, json=payload) as resp:
                if resp.status != 200:
                    return offline_security_answer(question)
                data = await resp.json()
                text = (
                    data.get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "")
                    .strip()
                )
                return text or offline_security_answer(question)
    except Exception as err:
        logger.warning("Gemini request failed: %s", err)
        return offline_security_answer(question)


# ---------------------------------------------------------------------------
# نماذج البيانات وقاعدة البيانات
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GroupConfig:
    chat_id: int
    title: str = ""
    mode: GroupMode = "auto"
    anti_flood: bool = True
    anti_link: bool = True
    anti_nsfw: bool = False
    nsfw_strict: bool = True
    new_member_media_lock: bool = False
    welcome_enabled: bool = True
    lock_mode: bool = False
    expire_hours: int = 0
    log_chat_id: int = 0
    trust_target: int = 50
    captcha_mode: str = "math"
    captcha_max_tries: int = 3
    block_forwards: bool = True
    block_short_links: bool = True
    welcome_text: str = ""
    last_report_day: str = ""
    max_msgs: int = FLOOD_MAX_MESSAGES
    window_sec: float = FLOOD_WINDOW_SECONDS


@dataclass
class VerifySession:
    user_id: int
    chat_id: int
    step: Literal["captcha", "forward"]
    captcha_answer: int
    expires_at: float
    group_prompt_msg_id: int | None = None


@dataclass
class VerifiedProof:
    chat_id: int
    user_id: int
    full_name: str
    username: str
    age_seconds: int
    excerpt: str
    origin_ts: int
    created_at: float


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self.conn:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS groups (
                    chat_id           INTEGER PRIMARY KEY,
                    title             TEXT NOT NULL DEFAULT '',
                    mode              TEXT NOT NULL DEFAULT 'auto',
                    anti_flood        INTEGER NOT NULL DEFAULT 1,
                    anti_link         INTEGER NOT NULL DEFAULT 1,
                    anti_nsfw         INTEGER NOT NULL DEFAULT 0,
                    nsfw_strict       INTEGER NOT NULL DEFAULT 1,
                    new_member_media_lock INTEGER NOT NULL DEFAULT 0,
                    welcome_enabled   INTEGER NOT NULL DEFAULT 1,
                    lock_mode         INTEGER NOT NULL DEFAULT 0,
                    expire_hours      INTEGER NOT NULL DEFAULT 0,
                    log_chat_id       INTEGER NOT NULL DEFAULT 0,
                    trust_target      INTEGER NOT NULL DEFAULT 50,
                    captcha_mode      TEXT NOT NULL DEFAULT 'math',
                    captcha_max_tries INTEGER NOT NULL DEFAULT 3,
                    block_forwards    INTEGER NOT NULL DEFAULT 1,
                    block_short_links INTEGER NOT NULL DEFAULT 1,
                    welcome_text      TEXT NOT NULL DEFAULT '',
                    last_report_day   TEXT NOT NULL DEFAULT '',
                    max_msgs          INTEGER NOT NULL DEFAULT 5,
                    window_sec        REAL NOT NULL DEFAULT 4.0
                );
                CREATE TABLE IF NOT EXISTS promoted_users (
                    chat_id     INTEGER NOT NULL,
                    user_id     INTEGER NOT NULL,
                    full_name   TEXT NOT NULL DEFAULT '',
                    promoted_at INTEGER NOT NULL,
                    expires_at  INTEGER NOT NULL DEFAULT 0,
                    approved_by INTEGER NOT NULL DEFAULT 0,
                    warnings    INTEGER NOT NULL DEFAULT 0,
                    msg_count   INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (chat_id, user_id)
                );
                CREATE TABLE IF NOT EXISTS pending_prompts (
                    chat_id    INTEGER NOT NULL,
                    user_id    INTEGER NOT NULL,
                    message_id INTEGER NOT NULL,
                    created_at INTEGER NOT NULL,
                    PRIMARY KEY (chat_id, user_id)
                );
                CREATE TABLE IF NOT EXISTS banned_words (
                    chat_id INTEGER NOT NULL,
                    word    TEXT NOT NULL,
                    PRIMARY KEY (chat_id, word)
                );
                CREATE TABLE IF NOT EXISTS whitelist (
                    chat_id   INTEGER NOT NULL,
                    user_id   INTEGER NOT NULL,
                    full_name TEXT NOT NULL DEFAULT '',
                    added_at  INTEGER NOT NULL,
                    PRIMARY KEY (chat_id, user_id)
                );
                CREATE TABLE IF NOT EXISTS blacklist (
                    chat_id   INTEGER NOT NULL,
                    user_id   INTEGER NOT NULL,
                    reason    TEXT NOT NULL DEFAULT '',
                    banned_at INTEGER NOT NULL,
                    PRIMARY KEY (chat_id, user_id)
                );
                CREATE TABLE IF NOT EXISTS group_rules (
                    chat_id    INTEGER PRIMARY KEY,
                    rules_text TEXT NOT NULL DEFAULT '',
                    updated_at INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS user_warns (
                    chat_id     INTEGER NOT NULL,
                    user_id     INTEGER NOT NULL,
                    warns       INTEGER NOT NULL DEFAULT 0,
                    last_reason TEXT NOT NULL DEFAULT '',
                    updated_at  INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (chat_id, user_id)
                );
                CREATE TABLE IF NOT EXISTS member_activity (
                    chat_id   INTEGER NOT NULL,
                    user_id   INTEGER NOT NULL,
                    full_name TEXT NOT NULL DEFAULT '',
                    msg_count INTEGER NOT NULL DEFAULT 0,
                    last_seen INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (chat_id, user_id)
                );
                CREATE TABLE IF NOT EXISTS used_proofs (
                    chat_id   INTEGER NOT NULL,
                    user_id   INTEGER NOT NULL,
                    origin_ts INTEGER NOT NULL,
                    PRIMARY KEY (chat_id, user_id, origin_ts)
                );
                CREATE TABLE IF NOT EXISTS stats (
                    chat_id        INTEGER PRIMARY KEY,
                    total_promoted INTEGER NOT NULL DEFAULT 0,
                    total_rejected INTEGER NOT NULL DEFAULT 0,
                    total_demoted  INTEGER NOT NULL DEFAULT 0,
                    total_spam     INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS daily_stats (
                    chat_id        INTEGER NOT NULL,
                    day            TEXT NOT NULL,
                    verified       INTEGER NOT NULL DEFAULT 0,
                    rejected       INTEGER NOT NULL DEFAULT 0,
                    deleted        INTEGER NOT NULL DEFAULT 0,
                    warnings       INTEGER NOT NULL DEFAULT 0,
                    demoted        INTEGER NOT NULL DEFAULT 0,
                    word_hits_json TEXT NOT NULL DEFAULT '{}',
                    PRIMARY KEY (chat_id, day)
                );
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id    INTEGER NOT NULL,
                    user_id    INTEGER NOT NULL,
                    action     TEXT NOT NULL,
                    detail     TEXT NOT NULL DEFAULT '',
                    created_at INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS user_checklists (
                    user_id  INTEGER NOT NULL,
                    item_key TEXT NOT NULL,
                    checked  INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (user_id, item_key)
                );
                """
            )
            for tbl, col, defn in [
                ("groups", "title", "TEXT NOT NULL DEFAULT ''"),
                ("groups", "welcome_enabled", "INTEGER NOT NULL DEFAULT 1"),
                ("groups", "lock_mode", "INTEGER NOT NULL DEFAULT 0"),
                ("groups", "expire_hours", "INTEGER NOT NULL DEFAULT 0"),
                ("groups", "log_chat_id", "INTEGER NOT NULL DEFAULT 0"),
                ("groups", "trust_target", "INTEGER NOT NULL DEFAULT 50"),
                ("groups", "captcha_mode", "TEXT NOT NULL DEFAULT 'math'"),
                ("groups", "captcha_max_tries", "INTEGER NOT NULL DEFAULT 3"),
                ("groups", "block_forwards", "INTEGER NOT NULL DEFAULT 1"),
                ("groups", "block_short_links", "INTEGER NOT NULL DEFAULT 1"),
                ("groups", "welcome_text", "TEXT NOT NULL DEFAULT ''"),
                ("groups", "last_report_day", "TEXT NOT NULL DEFAULT ''"),
                ("groups", "anti_nsfw", "INTEGER NOT NULL DEFAULT 0"),
                ("groups", "nsfw_strict", "INTEGER NOT NULL DEFAULT 1"),
                ("groups", "new_member_media_lock", "INTEGER NOT NULL DEFAULT 0"),
                ("promoted_users", "warnings", "INTEGER NOT NULL DEFAULT 0"),
                ("promoted_users", "expires_at", "INTEGER NOT NULL DEFAULT 0"),
                ("promoted_users", "msg_count", "INTEGER NOT NULL DEFAULT 0"),
            ]:
                cols = {r["name"] for r in self.conn.execute(f"PRAGMA table_info({tbl})").fetchall()}
                if col not in cols:
                    self.conn.execute(f"ALTER TABLE {tbl} ADD COLUMN {col} {defn}")

    def upsert_group_title(self, chat_id: int, title: str) -> None:
        if title:
            with self.conn:
                self.conn.execute(
                    "INSERT INTO groups (chat_id, title, mode) VALUES (?, ?, 'auto') "
                    "ON CONFLICT(chat_id) DO UPDATE SET title = excluded.title",
                    (chat_id, title[:120]),
                )

    def get_group(self, chat_id: int) -> GroupConfig:
        row = self.conn.execute("SELECT * FROM groups WHERE chat_id = ?", (chat_id,)).fetchone()
        if not row:
            with self.conn:
                self.conn.execute("INSERT OR IGNORE INTO groups (chat_id, mode) VALUES (?, 'auto')", (chat_id,))
            return GroupConfig(chat_id=chat_id, mode="auto")
        mode: GroupMode = "approval" if row["mode"] == "approval" else "auto"
        cap_mode = str(row["captcha_mode"])
        return GroupConfig(
            chat_id=row["chat_id"],
            title=str(row["title"] or ""),
            mode=mode,
            anti_flood=bool(row["anti_flood"]),
            anti_link=bool(row["anti_link"]),
            anti_nsfw=bool(row["anti_nsfw"]) if "anti_nsfw" in row.keys() else False,
            nsfw_strict=bool(row["nsfw_strict"]) if "nsfw_strict" in row.keys() else True,
            new_member_media_lock=bool(row["new_member_media_lock"]) if "new_member_media_lock" in row.keys() else False,
            welcome_enabled=bool(row["welcome_enabled"]),
            lock_mode=bool(row["lock_mode"]),
            expire_hours=int(row["expire_hours"]),
            log_chat_id=int(row["log_chat_id"]),
            trust_target=int(row["trust_target"]),
            captcha_mode=cap_mode if cap_mode in CAPTCHA_MODE_OPTIONS else "math",
            captcha_max_tries=int(row["captcha_max_tries"]),
            block_forwards=bool(row["block_forwards"]),
            block_short_links=bool(row["block_short_links"]),
            welcome_text=str(row["welcome_text"] or ""),
            last_report_day=str(row["last_report_day"] or ""),
            max_msgs=int(row["max_msgs"]),
            window_sec=float(row["window_sec"]),
        )

    def list_groups(self, limit: int = 20) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT chat_id, title, mode FROM groups ORDER BY rowid DESC LIMIT ?", (limit,)).fetchall()

    def update_group_flag(self, chat_id: int, field: str, value: str | int) -> None:
        allowed = {
            "mode", "anti_flood", "anti_link", "anti_nsfw", "nsfw_strict", "new_member_media_lock", "welcome_enabled", "lock_mode",
            "expire_hours", "log_chat_id", "trust_target", "captcha_mode",
            "captcha_max_tries", "block_forwards", "block_short_links",
            "welcome_text", "last_report_day",
        }
        if field not in allowed:
            raise ValueError(f"Unsupported field: {field}")
        self.get_group(chat_id)
        with self.conn:
            self.conn.execute(f"UPDATE groups SET {field} = ? WHERE chat_id = ?", (value, chat_id))

    def set_pending_prompt(self, chat_id: int, user_id: int, message_id: int) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO pending_prompts (chat_id, user_id, message_id, created_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(chat_id, user_id) DO UPDATE SET message_id=excluded.message_id, created_at=excluded.created_at",
                (chat_id, user_id, message_id, int(time.time())),
            )

    def pop_pending_prompt(self, chat_id: int, user_id: int) -> int | None:
        row = self.conn.execute("SELECT message_id FROM pending_prompts WHERE chat_id=? AND user_id=?", (chat_id, user_id)).fetchone()
        if not row:
            return None
        with self.conn:
            self.conn.execute("DELETE FROM pending_prompts WHERE chat_id=? AND user_id=?", (chat_id, user_id))
        return int(row["message_id"])

    def add_banned_word(self, chat_id: int, word: str) -> None:
        clean = word.strip().lower()[:60]
        if clean:
            with self.conn:
                self.conn.execute("INSERT OR IGNORE INTO banned_words (chat_id, word) VALUES (?, ?)", (chat_id, clean))

    def remove_banned_word(self, chat_id: int, word: str) -> bool:
        with self.conn:
            return self.conn.execute("DELETE FROM banned_words WHERE chat_id=? AND word=?", (chat_id, word.strip().lower())).rowcount > 0

    def list_banned_words(self, chat_id: int) -> list[str]:
        return [str(r["word"]) for r in self.conn.execute("SELECT word FROM banned_words WHERE chat_id=? ORDER BY word", (chat_id,)).fetchall()]

    def add_whitelist(self, chat_id: int, user_id: int, full_name: str = "") -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO whitelist (chat_id, user_id, full_name, added_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(chat_id, user_id) DO UPDATE SET full_name=excluded.full_name, added_at=excluded.added_at",
                (chat_id, user_id, full_name[:120], int(time.time())),
            )

    def remove_whitelist(self, chat_id: int, user_id: int) -> bool:
        with self.conn:
            return self.conn.execute("DELETE FROM whitelist WHERE chat_id=? AND user_id=?", (chat_id, user_id)).rowcount > 0

    def is_whitelisted(self, chat_id: int, user_id: int) -> bool:
        return self.conn.execute("SELECT 1 FROM whitelist WHERE chat_id=? AND user_id=?", (chat_id, user_id)).fetchone() is not None

    def list_whitelist(self, chat_id: int, limit: int = 50) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT user_id, full_name, added_at FROM whitelist WHERE chat_id=? ORDER BY added_at DESC LIMIT ?", (chat_id, limit)).fetchall()

    def add_promoted(self, chat_id: int, user_id: int, full_name: str, approved_by: int, expire_hours: int) -> None:
        now_ts = int(time.time())
        expires_at = (now_ts + expire_hours * 3600) if expire_hours > 0 else 0
        with self.conn:
            self.conn.execute(
                "INSERT INTO promoted_users (chat_id, user_id, full_name, promoted_at, expires_at, approved_by, warnings, msg_count) "
                "VALUES (?, ?, ?, ?, ?, ?, 0, 0) ON CONFLICT(chat_id, user_id) DO UPDATE SET "
                "full_name=excluded.full_name, promoted_at=excluded.promoted_at, expires_at=excluded.expires_at, "
                "approved_by=excluded.approved_by, warnings=0, msg_count=0",
                (chat_id, user_id, full_name[:120], now_ts, expires_at, approved_by),
            )
            self._inc_stat(chat_id, "total_promoted")

    def get_expired_promotions(self, now_ts: int) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT chat_id, user_id, full_name FROM promoted_users WHERE expires_at > 0 AND expires_at <= ?", (now_ts,)).fetchall()

    def increment_msg_count(self, chat_id: int, user_id: int) -> tuple[int, int]:
        with self.conn:
            self.conn.execute("UPDATE promoted_users SET msg_count=msg_count+1 WHERE chat_id=? AND user_id=?", (chat_id, user_id))
            row = self.conn.execute("SELECT msg_count, warnings FROM promoted_users WHERE chat_id=? AND user_id=?", (chat_id, user_id)).fetchone()
        return (int(row["msg_count"]), int(row["warnings"])) if row else (0, 0)

    def remove_promoted(self, chat_id: int, user_id: int, count_demote: bool = True) -> None:
        with self.conn:
            cur = self.conn.execute("DELETE FROM promoted_users WHERE chat_id=? AND user_id=?", (chat_id, user_id))
            if count_demote and cur.rowcount > 0:
                self._inc_stat(chat_id, "total_demoted")

    def add_warning(self, chat_id: int, user_id: int) -> int:
        with self.conn:
            self.conn.execute("UPDATE promoted_users SET warnings=warnings+1 WHERE chat_id=? AND user_id=?", (chat_id, user_id))
            row = self.conn.execute("SELECT warnings FROM promoted_users WHERE chat_id=? AND user_id=?", (chat_id, user_id)).fetchone()
        return int(row["warnings"]) if row else 1

    def is_promoted(self, chat_id: int, user_id: int) -> bool:
        return self.conn.execute("SELECT 1 FROM promoted_users WHERE chat_id=? AND user_id=?", (chat_id, user_id)).fetchone() is not None

    def list_promoted(self, chat_id: int, limit: int = 30) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT user_id, full_name, promoted_at, expires_at, warnings, msg_count FROM promoted_users WHERE chat_id=? ORDER BY promoted_at DESC LIMIT ?", (chat_id, limit)).fetchall()

    def get_user_summary(self, user_id: int) -> dict[str, int]:
        return {
            "promoted_groups": int(self.conn.execute("SELECT COUNT(*) AS c FROM promoted_users WHERE user_id=?", (user_id,)).fetchone()["c"]),
            "warnings": int(self.conn.execute("SELECT COALESCE(SUM(warnings),0) AS s FROM promoted_users WHERE user_id=?", (user_id,)).fetchone()["s"]),
            "blacklisted_groups": int(self.conn.execute("SELECT COUNT(*) AS c FROM blacklist WHERE user_id=?", (user_id,)).fetchone()["c"]),
            "clean_messages": int(self.conn.execute("SELECT COALESCE(SUM(msg_count),0) AS m FROM promoted_users WHERE user_id=?", (user_id,)).fetchone()["m"]),
        }

    def toggle_checklist_item(self, user_id: int, item_key: str) -> bool:
        row = self.conn.execute("SELECT checked FROM user_checklists WHERE user_id=? AND item_key=?", (user_id, item_key)).fetchone()
        val = 0 if (row and row["checked"]) else 1
        with self.conn:
            self.conn.execute(
                "INSERT INTO user_checklists (user_id, item_key, checked) VALUES (?, ?, ?) "
                "ON CONFLICT(user_id, item_key) DO UPDATE SET checked=excluded.checked",
                (user_id, item_key, val),
            )
        return bool(val)

    def get_checklist(self, user_id: int) -> set[str]:
        return {str(r["item_key"]) for r in self.conn.execute("SELECT item_key FROM user_checklists WHERE user_id=? AND checked=1", (user_id,)).fetchall()}

    def add_blacklist(self, chat_id: int, user_id: int, reason: str) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO blacklist (chat_id, user_id, reason, banned_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(chat_id, user_id) DO UPDATE SET reason=excluded.reason, banned_at=excluded.banned_at",
                (chat_id, user_id, reason[:200], int(time.time())),
            )

    def remove_blacklist(self, chat_id: int, user_id: int) -> bool:
        with self.conn:
            return self.conn.execute("DELETE FROM blacklist WHERE chat_id=? AND user_id=?", (chat_id, user_id)).rowcount > 0

    def is_blacklisted(self, chat_id: int, user_id: int) -> bool:
        return self.conn.execute("SELECT 1 FROM blacklist WHERE chat_id=? AND user_id=?", (chat_id, user_id)).fetchone() is not None

    def is_proof_used(self, chat_id: int, user_id: int, origin_ts: int) -> bool:
        return self.conn.execute("SELECT 1 FROM used_proofs WHERE chat_id=? AND user_id=? AND origin_ts=?", (chat_id, user_id, origin_ts)).fetchone() is not None

    def mark_proof_used(self, chat_id: int, user_id: int, origin_ts: int) -> None:
        with self.conn:
            self.conn.execute("INSERT OR IGNORE INTO used_proofs (chat_id, user_id, origin_ts) VALUES (?, ?, ?)", (chat_id, user_id, origin_ts))

    def log_event(self, chat_id: int, user_id: int, action: str, detail: str = "") -> None:
        with self.conn:
            self.conn.execute("INSERT INTO audit_logs (chat_id, user_id, action, detail, created_at) VALUES (?, ?, ?, ?, ?)", (chat_id, user_id, action[:40], detail[:120], int(time.time())))

    def get_recent_logs(self, chat_id: int, limit: int = 10) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT user_id, action, detail, created_at FROM audit_logs WHERE chat_id=? ORDER BY id DESC LIMIT ?", (chat_id, limit)).fetchall()

    def _today_str(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def _inc_daily(self, chat_id: int, field: str, day: str | None = None, word: str | None = None) -> None:
        d = day or self._today_str()
        self.conn.execute("INSERT OR IGNORE INTO daily_stats (chat_id, day) VALUES (?, ?)", (chat_id, d))
        if field in {"verified", "rejected", "deleted", "warnings", "demoted"}:
            self.conn.execute(f"UPDATE daily_stats SET {field}={field}+1 WHERE chat_id=? AND day=?", (chat_id, d))
        if word:
            row = self.conn.execute("SELECT word_hits_json FROM daily_stats WHERE chat_id=? AND day=?", (chat_id, d)).fetchone()
            try:
                hits = json.loads(row["word_hits_json"]) if row else {}
            except (ValueError, TypeError):
                hits = {}
            k = word.strip().lower()[:40]
            if k:
                hits[k] = int(hits.get(k, 0)) + 1
                self.conn.execute("UPDATE daily_stats SET word_hits_json=? WHERE chat_id=? AND day=?", (json.dumps(hits, ensure_ascii=False), chat_id, d))

    def record_daily_event(self, chat_id: int, field: str, word: str | None = None) -> None:
        with self.conn:
            self._inc_daily(chat_id, field, word=word)

    def get_daily_stats(self, chat_id: int, day: str | None = None) -> dict:
        d = day or self._today_str()
        row = self.conn.execute("SELECT * FROM daily_stats WHERE chat_id=? AND day=?", (chat_id, d)).fetchone()
        if not row:
            return {"day": d, "verified": 0, "rejected": 0, "deleted": 0, "warnings": 0, "demoted": 0, "word_hits": {}}
        try:
            hits = json.loads(row["word_hits_json"]) or {}
        except (ValueError, TypeError):
            hits = {}
        return {k: int(row[k]) for k in ("verified", "rejected", "deleted", "warnings", "demoted")} | {"day": d, "word_hits": hits}

    def get_groups_for_daily_report(self, target_day: str) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT chat_id, title, log_chat_id FROM groups WHERE log_chat_id != 0 AND last_report_day < ?", (target_day,)).fetchall()

    def _inc_stat(self, chat_id: int, field: str) -> None:
        self.conn.execute("INSERT OR IGNORE INTO stats (chat_id) VALUES (?)", (chat_id,))
        self.conn.execute(f"UPDATE stats SET {field}={field}+1 WHERE chat_id=?", (chat_id,))
        m = {"total_promoted": "verified", "total_rejected": "rejected", "total_demoted": "demoted", "total_spam": "deleted"}
        if field in m:
            self._inc_daily(chat_id, m[field])

    def inc_stat(self, chat_id: int, field: str) -> None:
        if field in {"total_promoted", "total_rejected", "total_demoted", "total_spam"}:
            with self.conn:
                self._inc_stat(chat_id, field)

    def get_stats(self, chat_id: int) -> dict[str, int]:
        row = self.conn.execute("SELECT * FROM stats WHERE chat_id=?", (chat_id,)).fetchone()
        active = int(self.conn.execute("SELECT COUNT(*) AS c FROM promoted_users WHERE chat_id=?", (chat_id,)).fetchone()["c"])
        banned = int(self.conn.execute("SELECT COUNT(*) AS c FROM blacklist WHERE chat_id=?", (chat_id,)).fetchone()["c"])
        if not row:
            return {"active": active, "blacklisted": banned, "total_promoted": 0, "total_rejected": 0, "total_demoted": 0, "total_spam": 0}
        return {"active": active, "blacklisted": banned, **{k: int(row[k]) for k in ("total_promoted", "total_rejected", "total_demoted", "total_spam")}}

    def set_rules(self, chat_id: int, rules_text: str) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO group_rules (chat_id, rules_text, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(chat_id) DO UPDATE SET rules_text = excluded.rules_text, updated_at = excluded.updated_at",
                (chat_id, rules_text.strip()[:3500], int(time.time())),
            )

    def get_rules(self, chat_id: int) -> str:
        row = self.conn.execute("SELECT rules_text FROM group_rules WHERE chat_id = ?", (chat_id,)).fetchone()
        return str(row["rules_text"]) if row and row["rules_text"] else ""

    def clear_rules(self, chat_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM group_rules WHERE chat_id = ?", (chat_id,))

    def add_warn(self, chat_id: int, user_id: int, reason: str = "") -> int:
        now = int(time.time())
        with self.conn:
            self.conn.execute(
                "INSERT INTO user_warns (chat_id, user_id, warns, last_reason, updated_at) VALUES (?, ?, 1, ?, ?) "
                "ON CONFLICT(chat_id, user_id) DO UPDATE SET warns = warns + 1, last_reason = excluded.last_reason, updated_at = excluded.updated_at",
                (chat_id, user_id, reason.strip()[:200], now),
            )
        row = self.conn.execute("SELECT warns FROM user_warns WHERE chat_id = ? AND user_id = ?", (chat_id, user_id)).fetchone()
        return int(row["warns"]) if row else 1

    def remove_warn(self, chat_id: int, user_id: int) -> int:
        row = self.conn.execute("SELECT warns FROM user_warns WHERE chat_id = ? AND user_id = ?", (chat_id, user_id)).fetchone()
        if not row or int(row["warns"]) <= 0:
            return 0
        new_val = max(0, int(row["warns"]) - 1)
        with self.conn:
            if new_val == 0:
                self.conn.execute("DELETE FROM user_warns WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))
            else:
                self.conn.execute("UPDATE user_warns SET warns = ?, updated_at = ? WHERE chat_id = ? AND user_id = ?", (new_val, int(time.time()), chat_id, user_id))
        return new_val

    def reset_warns(self, chat_id: int, user_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM user_warns WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))

    def get_warns(self, chat_id: int, user_id: int) -> tuple[int, str]:
        row = self.conn.execute("SELECT warns, last_reason FROM user_warns WHERE chat_id = ? AND user_id = ?", (chat_id, user_id)).fetchone()
        if not row:
            return 0, ""
        return int(row["warns"]), str(row["last_reason"] or "")

    def bump_activity(self, chat_id: int, user_id: int, full_name: str) -> None:
        now = int(time.time())
        with self.conn:
            self.conn.execute(
                "INSERT INTO member_activity (chat_id, user_id, full_name, msg_count, last_seen) VALUES (?, ?, ?, 1, ?) "
                "ON CONFLICT(chat_id, user_id) DO UPDATE SET full_name = excluded.full_name, msg_count = msg_count + 1, last_seen = excluded.last_seen",
                (chat_id, user_id, full_name[:120], now),
            )

    def get_member_msg_count(self, chat_id: int, user_id: int) -> int:
        row = self.conn.execute("SELECT msg_count FROM member_activity WHERE chat_id=? AND user_id=?", (chat_id, user_id)).fetchone()
        return int(row[0]) if row else 0

    def get_activity_count(self, chat_id: int, user_id: int) -> int:
        row = self.conn.execute("SELECT msg_count FROM member_activity WHERE chat_id = ? AND user_id = ?", (chat_id, user_id)).fetchone()
        return int(row["msg_count"]) if row else 0

    def get_top_members(self, chat_id: int, limit: int = 10) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT user_id, full_name, msg_count FROM member_activity WHERE chat_id = ? ORDER BY msg_count DESC LIMIT ?",
            (chat_id, limit),
        ).fetchall()

    def get_global_counts(self) -> dict[str, int]:
        def _c(sql: str) -> int:
            row = self.conn.execute(sql).fetchone()
            return int(row[0]) if row else 0
        return {
            "groups": _c("SELECT COUNT(*) FROM groups"),
            "promoted": _c("SELECT COUNT(*) FROM promoted_users"),
            "warns": _c("SELECT COALESCE(SUM(warns), 0) FROM user_warns"),
            "active_users": _c("SELECT COUNT(DISTINCT user_id) FROM member_activity"),
        }

    def export_backup(self, chat_ids: list[int]) -> dict:
        if not chat_ids:
            return {"version": 9, "exported_at": int(time.time()), "groups": []}
        ph = ",".join("?" for _ in chat_ids)
        def fetch(tbl: str) -> list[dict]:
            return [dict(r) for r in self.conn.execute(f"SELECT * FROM {tbl} WHERE chat_id IN ({ph})", chat_ids).fetchall()]
        return {"version": 9, "exported_at": int(time.time()), **{t: fetch(t) for t in ("groups", "promoted_users", "banned_words", "whitelist", "blacklist", "stats", "daily_stats")}}

    def import_backup(self, data: dict, allowed_chat_ids: set[int]) -> dict[str, int]:
        counts = {"groups": 0, "promoted_users": 0, "banned_words": 0, "whitelist": 0, "blacklist": 0}
        with self.conn:
            for g in data.get("groups", []):
                cid = int(g.get("chat_id", 0))
                if cid in allowed_chat_ids:
                    self.conn.execute(
                        "INSERT OR REPLACE INTO groups (chat_id, title, mode, anti_flood, anti_link, anti_nsfw, nsfw_strict, new_member_media_lock, welcome_enabled, lock_mode, expire_hours, log_chat_id, trust_target, captcha_mode, captcha_max_tries, block_forwards, block_short_links, welcome_text, last_report_day, max_msgs, window_sec) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (cid, str(g.get("title", "")), str(g.get("mode", "auto")), int(g.get("anti_flood", 1)), int(g.get("anti_link", 1)), int(g.get("anti_nsfw", 0)), int(g.get("nsfw_strict", 1)), int(g.get("new_member_media_lock", 0)), int(g.get("welcome_enabled", 1)), int(g.get("lock_mode", 0)), int(g.get("expire_hours", 0)), int(g.get("log_chat_id", 0)), int(g.get("trust_target", 50)), str(g.get("captcha_mode", "math")), int(g.get("captcha_max_tries", 3)), int(g.get("block_forwards", 1)), int(g.get("block_short_links", 1)), str(g.get("welcome_text", "")), str(g.get("last_report_day", "")), int(g.get("max_msgs", 5)), float(g.get("window_sec", 4.0))),
                    )
                    counts["groups"] += 1
            for p in data.get("promoted_users", []):
                cid = int(p.get("chat_id", 0))
                if cid in allowed_chat_ids:
                    self.conn.execute("INSERT OR REPLACE INTO promoted_users VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (cid, int(p["user_id"]), str(p.get("full_name", "")), int(p.get("promoted_at", 0)), int(p.get("expires_at", 0)), int(p.get("approved_by", 0)), int(p.get("warnings", 0)), int(p.get("msg_count", 0))))
                    counts["promoted_users"] += 1
            for w in data.get("banned_words", []):
                cid = int(w.get("chat_id", 0))
                if cid in allowed_chat_ids:
                    self.conn.execute("INSERT OR IGNORE INTO banned_words VALUES (?, ?)", (cid, str(w["word"]).lower()[:60]))
                    counts["banned_words"] += 1
            for wl in data.get("whitelist", []):
                cid = int(wl.get("chat_id", 0))
                if cid in allowed_chat_ids:
                    self.conn.execute("INSERT OR REPLACE INTO whitelist VALUES (?, ?, ?, ?)", (cid, int(wl["user_id"]), str(wl.get("full_name", "")), int(wl.get("added_at", 0))))
                    counts["whitelist"] += 1
            for b in data.get("blacklist", []):
                cid = int(b.get("chat_id", 0))
                if cid in allowed_chat_ids:
                    self.conn.execute("INSERT OR REPLACE INTO blacklist VALUES (?, ?, ?, ?)", (cid, int(b["user_id"]), str(b.get("reason", "")), int(b.get("banned_at", 0))))
                    counts["blacklist"] += 1
        return counts

    def close(self) -> None:
        self.conn.close()


# ---------------------------------------------------------------------------
# الحالة المؤقتة في الذاكرة
# ---------------------------------------------------------------------------

sessions: dict[int, VerifySession] = {}
pending_retry: dict[int, tuple[int, int | None]] = {}
ai_chat_users: set[int] = set()
ai_cooldown: dict[int, float] = {}
verified_proofs: dict[tuple[int, int], VerifiedProof] = {}
flood_tracker: dict[tuple[int, int], Deque[float]] = defaultdict(deque)
request_cooldown: dict[tuple[int, int], float] = {}
captcha_failures: dict[tuple[int, int], int] = defaultdict(int)
captcha_ban_until: dict[tuple[int, int], float] = {}

db: Database | None = None
router = Router()


def get_db() -> Database:
    if db is None:
        raise RuntimeError("Database has not been initialized.")
    return db


async def cleanup_group_prompt(bot: Bot, chat_id: int, user_id: int, fallback_msg_id: int | None = None) -> None:
    msg_id = get_db().pop_pending_prompt(chat_id, user_id) or fallback_msg_id
    if msg_id:
        try:
            await bot.delete_message(chat_id=chat_id, message_id=msg_id)
        except TelegramAPIError:
            pass


async def send_log_to_channel(bot: Bot, chat_id: int, text: str) -> None:
    cfg = get_db().get_group(chat_id)
    if cfg.log_chat_id:
        await safe_send(bot, cfg.log_chat_id, f"{ce('shield')} <b>[{safe_name(cfg.title or str(chat_id))}]</b>\n{text}")


def format_daily_report(chat_id: int, day: str) -> str:
    cfg = get_db().get_group(chat_id)
    d = get_db().get_daily_stats(chat_id, day)
    hits = d["word_hits"]
    words_txt = "، ".join(f"{safe_name(k)} ({v})" for k, v in sorted(hits.items(), key=lambda kv: kv[1], reverse=True)[:5]) if hits else "لا يوجد"
    return (
        f"{ce('stats')} <b>التقرير اليومي — {safe_name(cfg.title or str(chat_id))}</b>\n"
        f"{ce('clock')} التاريخ: <code>{day}</code>\n\n"
        f"{ce('check_white')} تحقق ناجح (مقيّد حقيقي): <b>{d['verified']}</b>\n"
        f"{ce('fake')} مرفوض (غير مقيّد): <b>{d['rejected']}</b>\n"
        f"{ce('ban')} رسائل محذوفة / سبام: <b>{d['deleted']}</b>\n"
        f"{ce('warn')} إنذارات مسجّلة: <b>{d['warnings']}</b>\n"
        f"{ce('down')} سحب لقب / ثقة: <b>{d['demoted']}</b>\n"
        f"{ce('doc')} أكثر الكلمات تكراراً: <b>{words_txt}</b>"
    )


def make_captcha(mode: str = "math") -> tuple[str, int, InlineKeyboardMarkup]:
    if mode == "button":
        kb = InlineKeyboardMarkup(inline_keyboard=[[btn("أنا إنسان حقيقي", style="success", callback_data="cap:1", emoji_id=ce_id("check"))]])
        return f"{ce('shield')} اضغط الزر الأخضر بالأسفل لتأكيد أنك إنسان:", 1, kb
    if mode == "word":
        chosen = random.sample(CAPTCHA_WORD_ITEMS, 4)
        idx = random.randint(0, 3)
        label, icon = chosen[idx]
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [btn(chosen[i][0], style="primary", callback_data=f"cap:{i+1}", emoji_id=ce_id(chosen[i][1])) for i in range(2)],
            [btn(chosen[i][0], style="primary", callback_data=f"cap:{i+1}", emoji_id=ce_id(chosen[i][1])) for i in range(2, 4)],
        ])
        return f"{ce(icon)} اختر رمز <b>{label}</b> لتأكيد أنك إنسان:", idx + 1, kb
    a, b = random.randint(2, 9), random.randint(2, 9)
    ans = a + b
    opts = {ans}
    while len(opts) < 4:
        c = ans + random.choice([-3, -2, -1, 1, 2, 3, 4])
        if c > 0:
            opts.add(c)
    sh = list(opts)
    random.shuffle(sh)
    return f"{ce('gear')} كم ناتج: <b>{a} + {b}</b> ؟", ans, InlineKeyboardMarkup(inline_keyboard=[[btn(str(o), style="primary", callback_data=f"cap:{o}") for o in sh]])


# ---------------------------------------------------------------------------
# القوائم الرئيسية ولوحة التحكم (عربي + إيموجي مميّز)
# ---------------------------------------------------------------------------


def build_lang_picker_kb(prefix: str = "setlang", current: str = "ar", back_cb: str = "home:back") -> InlineKeyboardMarkup:
    rows = []
    for code, label in (("ar", "العربية"), ("en", "English"), ("pt", "Português (BR)")):
        mark = "• " if code == current else ""
        st = "success" if code == current else "primary"
        rows.append([btn(f"{mark}{label}", style=st, callback_data=f"{prefix}:{code}", emoji_id=ce_id("globe"))])
    if back_cb:
        rows.append([btn(_t("back_menu", current), style="primary", callback_data=back_cb, emoji_id=ce_id("refresh"))])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def build_home_caption(user_name: str, lang: str = "ar") -> str:
    if lang == "en":
        ai_badge = "Gemini AI" if GEMINI_API_KEY else "Built-in Security AI"
        return (
            f"{ce('crown_gold')} <b>Welcome {safe_name(user_name)} to {safe_name(BOT_NAME)}</b>\n\n"
            f"Your group guardian for automatic <b>@SpamBot</b> verification and AI security.\n\n"
            f"{ce('sparkle')} <b>Features:</b>\n"
            f"{ce('bolt_blue')} Auto verification, title <b>«{CUSTOM_TITLE}»</b>, and instant revoke on leave.\n"
            f"{ce('ai')} Security AI assistant ({ai_badge}).\n"
            f"{ce('check_blue')} Account security check, official appeal template, and 24/7 protection.\n"
            f"{ce('sparkle')} Music downloads, Shazam recognition, and Voice Chat — type <code>/music</code>.\n\n"
            f"{ce('globe')} Use <code>/lang</code> to switch language anytime (applies when added to groups).\n"
            f"{ce('owner')} <b>Developer:</b> {DEV_NAME}"
        )
    if lang == "pt":
        ai_badge = "Gemini AI" if GEMINI_API_KEY else "IA de Segurança Integrada"
        return (
            f"{ce('crown_gold')} <b>Bem-vindo {safe_name(user_name)} ao {safe_name(BOT_NAME)}</b>\n\n"
            f"Seu guardião de grupos para verificação automática do <b>@SpamBot</b> e proteção com IA.\n\n"
            f"{ce('sparkle')} <b>Recursos:</b>\n"
            f"{ce('bolt_blue')} Verificação automática, título <b>«{CUSTOM_TITLE}»</b> e remoção ao sair.\n"
            f"{ce('ai')} Assistente de segurança com IA ({ai_badge}).\n"
            f"{ce('check_blue')} Verificação da conta, modelo de apelação e proteção 24/7.\n"
            f"{ce('sparkle')} Download de músicas, Shazam e Chamada de Voz — digite <code>/music</code>.\n\n"
            f"{ce('globe')} Use <code>/lang</code> para mudar o idioma (também aplicado ao adicionar a grupos).\n"
            f"{ce('owner')} <b>Desenvolvedor:</b> {DEV_NAME}"
        )
    ai_badge = "Gemini AI" if GEMINI_API_KEY else "الذكاء الأمني المدمج"
    return (
        f"{ce('crown_gold')} <b>مرحباً {safe_name(user_name)} في {safe_name(BOT_NAME)}</b>\n\n"
        f"حارس مجموعتك للتحقق التلقائي من <b>@SpamBot</b> وحماية الحسابات بالذكاء الاصطناعي.\n\n"
        f"{ce('sparkle')} <b>المميزات:</b>\n"
        f"{ce('bolt_blue')} تحقق ورفع تلقائي بلقب <b>«{CUSTOM_TITLE}»</b> وسحب فوري عند المغادرة.\n"
        f"{ce('ai')} مساعد ذكاء اصطناعي أمني ({ai_badge}).\n"
        f"{ce('check_blue')} فحص أمان الحساب، نموذج التماس رسمي، وحماية 24/7.\n"
        f"{ce('sparkle')} تحميل الأغاني، تعرّف شازام، والمكالمات الصوتية — اكتب <code>/music</code> أو <b>اوامر الميوزك</b>.\n\n"
        f"{ce('globe')} استخدم <code>/lang</code> لتغيير اللغة (وتُطبَّق تلقائياً عند إضافته للمجموعات).\n"
        f"{ce('owner')} <b>المطور:</b> {DEV_NAME}"
    )


def build_home_keyboard(bot_username: str, lang: str = "ar") -> InlineKeyboardMarkup:
    add_url = f"https://t.me/{bot_username}?startgroup=true"
    if lang == "en":
        lbls = ("Start Auto Verify", "How It Works", "AI Security Assistant", "Security Check", "Appeal Template", "Add Me to Your Group", "Language / اللغة")
    elif lang == "pt":
        lbls = ("Iniciar Verificação", "Como Funciona", "Assistente IA", "Checar Segurança", "Modelo de Apelação", "Adicionar ao Grupo", "Idioma / Language")
    else:
        lbls = ("ابدأ التحقق التلقائي", "كيف يشتغل؟", "مساعد الذكاء الاصطناعي (AI)", "فحص أمان حسابي", "نموذج فك القيد", "أضفني لمجموعتك", "اللغة / Language")
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            btn(lbls[0], style="success", callback_data="home:pick_group", emoji_id=ce_id("bolt_blue")),
            btn(lbls[1], style="primary", callback_data="home:guide", emoji_id=ce_id("info")),
        ],
        [btn(lbls[2], style="primary", callback_data="home:ai", emoji_id=ce_id("ai"))],
        [
            btn(lbls[3], style="primary", callback_data="home:checklist", emoji_id=ce_id("shield_silver")),
            btn(lbls[4], style="primary", callback_data="home:appeal", emoji_id=ce_id("doc")),
        ],
        [btn(lbls[6], style="primary", callback_data="home:lang", emoji_id=ce_id("globe"))],
        [btn(lbls[5], style="success", url=add_url, emoji_id=ce_id("admin"))],
    ])


def build_music_commands_text(lang: str = "ar") -> str:
    if lang == "en":
        return (
            f"{ce('sparkle')} <b>Music, Shazam & Voice Chat Commands</b>\n\n"
            f"{ce('dot_lime')} <code>yt &lt;song&gt;</code> / <code>يوت &lt;song&gt;</code> — Search & download MP3\n"
            f"{ce('dot_lime')} <code>shazam</code> / <code>تعريف</code> — Identify song (reply to audio/video)\n"
            f"{ce('dot_lime')} TikTok / IG / X links — Direct download\n\n"
            f"{ce('bolt_blue')} <b>Voice Chat (VC):</b>\n"
            f"{ce('dot_lime')} <code>تشغيل &lt;song or link&gt;</code> — Play in voice chat\n"
            f"{ce('dot_lime')} <code>وقف</code> | <code>كمل</code> | <code>تخطي</code> — Pause / Resume / Skip\n"
            f"{ce('dot_lime')} <code>قائمة</code> | <code>شغال الآن</code> — Queue / Now Playing\n"
            f"{ce('dot_lime')} <code>مستوى &lt;1-200&gt;</code> — Volume\n"
            f"{ce('dot_lime')} <code>/lang</code> — Change bot language"
        )
    if lang == "pt":
        return (
            f"{ce('sparkle')} <b>Comandos de Música, Shazam e Chamada de Voz</b>\n\n"
            f"{ce('dot_lime')} <code>yt &lt;música&gt;</code> / <code>يوت &lt;música&gt;</code> — Buscar e baixar MP3\n"
            f"{ce('dot_lime')} <code>shazam</code> / <code>تعريف</code> — Identificar música (responda a um áudio/vídeo)\n"
            f"{ce('dot_lime')} Links TikTok / IG / X — Download direto\n\n"
            f"{ce('bolt_blue')} <b>Chamada de Voz (VC):</b>\n"
            f"{ce('dot_lime')} <code>تشغيل &lt;música ou link&gt;</code> — Tocar na chamada\n"
            f"{ce('dot_lime')} <code>وقف</code> | <code>كمل</code> | <code>تخطي</code> — Pausar / Retomar / Pular\n"
            f"{ce('dot_lime')} <code>قائمة</code> | <code>شغال الآن</code> — Fila / Tocando agora\n"
            f"{ce('dot_lime')} <code>مستوى &lt;1-200&gt;</code> — Volume\n"
            f"{ce('dot_lime')} <code>/lang</code> — Mudar idioma do bot"
        )
    return (
        f"{ce('sparkle')} <b>أوامر الميوزك والشازام والمكالمة الصوتية</b>\n\n"
        f"{ce('dot_lime')} <code>يوت &lt;اسم&gt;</code> / <code>سبوتيفاي &lt;اسم&gt;</code> — بحث وتحميل MP3\n"
        f"{ce('dot_lime')} <code>تعريف</code> / <code>تعرف</code> / <code>شازام</code> / <code>shazam</code> — معرفة الأغنية (ردّ على صوت/فيديو)\n"
        f"{ce('dot_lime')} روابط TikTok / IG / X — تحميل مباشر\n\n"
        f"{ce('bolt_blue')} <b>المكالمة الصوتية (VC):</b>\n"
        f"{ce('dot_lime')} <code>تشغيل &lt;اسم أو رابط&gt;</code> — تشغيل في المكالمة\n"
        f"{ce('dot_lime')} <code>وقف</code> | <code>كمل</code> | <code>تخطي</code> — إيقاف مؤقت / إكمال / تخطي\n"
        f"{ce('dot_lime')} <code>قائمة</code> | <code>شغال الآن</code> — قائمة الانتظار / الحالي\n"
        f"{ce('dot_lime')} <code>مستوى &lt;1-200&gt;</code> | <code>تفريغ الانتظار</code> — مستوى الصوت / مسح القائمة\n"
        f"{ce('dot_lime')} <code>بث</code> — بث راديو وقرآن مباشر (للمطور)"
    )


def build_checklist_view(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    done = get_db().get_checklist(user_id)
    lines, rows = [], []
    for key, label in CHECKLIST_ITEMS:
        lbl = label
        is_done = key in done
        lines.append(f"{ce('check_bold') if is_done else ce('ban')} {safe_name(lbl)}")
        rows.append([btn(lbl, style="success" if is_done else "primary", callback_data=f"chk:{key}", emoji_id=ce_id("check" if is_done else "shield"))])
    rows.append([btn("رجوع للقائمة", style="primary", callback_data="home:back", emoji_id=ce_id("refresh"))])
    return f"{ce('shield')} <b>فحص أمان الحساب ({len(done)}/{len(CHECKLIST_ITEMS)})</b>\n\n" + "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


def build_panel_view(chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_db().get_group(chat_id)
    st = get_db().get_stats(chat_id)
    mode_txt = "تلقائي بعد الدليل" if cfg.mode == "auto" else "موافقة مشرف"
    log_txt = f"مضبوط ({cfg.log_chat_id})" if cfg.log_chat_id else "غير مضبوط"
    text = (
        f"{ce('gear')} <b>{('لوحة تحكم' if get_group_lang(chat_id) == 'ar' else ('Control Panel' if get_group_lang(chat_id) == 'en' else 'Painel de Controle'))} {safe_name(BOT_NAME)}</b>\n"
        f"{ce('globe')} المجموعة: <b>{safe_name(cfg.title or str(chat_id))}</b>\n\n"
        f"{ce('bolt')} الوضع: <b>{mode_txt}</b> | الثقة: <b>{fmt_trust_label(cfg.trust_target)}</b>\n"
        f"{ce('shield')} الكابتشا: <b>{fmt_captcha_mode_label(cfg.captcha_mode)}</b> | الحد: <b>{fmt_captcha_tries_label(cfg.captcha_max_tries)}</b>\n"
        f"{ce('clock')} المدة: <b>{fmt_expire_label(cfg.expire_hours)}</b> | الطوارئ: <b>{'مقفول' if cfg.lock_mode else 'مفتوح'}</b>\n"
        f"{ce('link')} المختصرة: <b>{'مفعّل' if cfg.block_short_links else 'معطّل'}</b> | التحويلات: <b>{'ممنوع' if cfg.block_forwards else 'مسموح'}</b>\n"
        f"{ce('wave')} الترحيب: <b>{'مفعّل' if cfg.welcome_enabled else 'معطّل'}</b> | الروابط: <b>{'مفعّل' if cfg.anti_link else 'معطّل'}</b> | التكرار: <b>{'مفعّل' if cfg.anti_flood else 'معطّل'}</b>\n"
        f"{ce('blocked')} {('منع الإباحي' if get_group_lang(chat_id) == 'ar' else 'Anti-NSFW')}: <b>{(('مفعّل' if cfg.anti_nsfw else 'معطّل') if get_group_lang(chat_id) == 'ar' else ('ON' if cfg.anti_nsfw else 'OFF'))}</b> | {('تقييد فوري' if get_group_lang(chat_id) == 'ar' else 'Strict')}: <b>{(('مفعّل' if cfg.nsfw_strict else 'معطّل') if get_group_lang(chat_id) == 'ar' else ('ON' if cfg.nsfw_strict else 'OFF'))}</b>\n"
        f"{ce('shield')} {('قفل ميديا الجُدد' if get_group_lang(chat_id) == 'ar' else 'New-Member Media Lock')}: <b>{(('مفعّل' if cfg.new_member_media_lock else 'معطّل') if get_group_lang(chat_id) == 'ar' else ('ON' if cfg.new_member_media_lock else 'OFF'))}</b> ({MEDIA_LOCK_MIN_MSGS})\n"
        f"{ce('doc')} كلمات: <b>{len(get_db().list_banned_words(chat_id))}</b> | بيضاء: <b>{len(get_db().list_whitelist(chat_id))}</b> | السجل: <b>{log_txt}</b>\n"
        f"{ce('user_ok')} المرفوعون: <b>{st['active']}</b> | السوداء: <b>{st['blacklisted']}</b>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            btn(f"الوضع: {'تلقائي' if cfg.mode == 'auto' else 'مشرف'}", style="success" if cfg.mode == "auto" else "primary", callback_data="pnl:mode", emoji_id=ce_id("bolt")),
            btn(f"المدة: {fmt_expire_label(cfg.expire_hours)}", style="primary", callback_data="pnl:expire", emoji_id=ce_id("clock")),
        ],
        [
            btn(f"الثقة: {fmt_trust_label(cfg.trust_target)}", style="success" if cfg.trust_target > 0 else "primary", callback_data="pnl:trust", emoji_id=ce_id("star")),
            btn(f"الكابتشا: {fmt_captcha_mode_label(cfg.captcha_mode)}", style="primary", callback_data="pnl:capmode", emoji_id=ce_id("shield")),
        ],
        [
            btn(f"المحاولات: {fmt_captcha_tries_label(cfg.captcha_max_tries)}", style="primary", callback_data="pnl:captries", emoji_id=ce_id("warn")),
            btn(f"الطوارئ: {'مقفول' if cfg.lock_mode else 'مفتوح'}", style="danger" if cfg.lock_mode else "success", callback_data="pnl:lock", emoji_id=ce_id("blocked" if cfg.lock_mode else "check")),
        ],
        [
            btn(f"المختصرة: {'مفعّل' if cfg.block_short_links else 'معطّل'}", style="success" if cfg.block_short_links else "danger", callback_data="pnl:shortlinks", emoji_id=ce_id("link")),
            btn(f"التحويلات: {'ممنوع' if cfg.block_forwards else 'مسموح'}", style="success" if cfg.block_forwards else "danger", callback_data="pnl:forwards", emoji_id=ce_id("refresh")),
        ],
        [
            btn(f"الترحيب: {'مفعّل' if cfg.welcome_enabled else 'معطّل'}", style="success" if cfg.welcome_enabled else "danger", callback_data="pnl:welcome", emoji_id=ce_id("wave")),
            btn(f"الروابط: {'مفعّل' if cfg.anti_link else 'معطّل'}", style="success" if cfg.anti_link else "danger", callback_data="pnl:antilink", emoji_id=ce_id("link")),
        ],
        [
            btn(f"التكرار: {'مفعّل' if cfg.anti_flood else 'معطّل'}", style="success" if cfg.anti_flood else "danger", callback_data="pnl:antiflood", emoji_id=ce_id("bolt")),
            btn("تقرير اليوم", style="primary", callback_data="pnl:daily", emoji_id=ce_id("stats")),
        ],
        [
            btn("المرفوعون", style="primary", callback_data="pnl:list", emoji_id=ce_id("user_ok")),
            btn("الإحصائيات", style="primary", callback_data="pnl:stats", emoji_id=ce_id("pulse")),
        ],
        [
            btn("سجل العمليات", style="primary", callback_data="pnl:logs", emoji_id=ce_id("doc")),
            btn("نشر زر التحقق", style="success", callback_data="pnl:publish", emoji_id=ce_id("pin")),
        ],
        [
            btn(('منع الإباحي: ' + ('مفعّل' if cfg.anti_nsfw else 'معطّل')) if get_group_lang(chat_id) == 'ar' else ('Anti-NSFW: ' + ('ON' if cfg.anti_nsfw else 'OFF')), style="success" if cfg.anti_nsfw else "danger", callback_data="pnl:antinsfw", emoji_id=ce_id("blocked")),
            btn(('تقييد فوري: ' + ('مفعّل' if cfg.nsfw_strict else 'معطّل')) if get_group_lang(chat_id) == 'ar' else ('Strict: ' + ('ON' if cfg.nsfw_strict else 'OFF')), style="success" if cfg.nsfw_strict else "danger", callback_data="pnl:nsfwstrict", emoji_id=ce_id("ban")),
        ],
        [btn(('قفل ميديا الجُدد: ' + ('مفعّل' if cfg.new_member_media_lock else 'معطّل')) if get_group_lang(chat_id) == 'ar' else ('Media Lock: ' + ('ON' if cfg.new_member_media_lock else 'OFF')), style="success" if cfg.new_member_media_lock else "danger", callback_data="pnl:medialock", emoji_id=ce_id("shield"))],
        [btn(_t("lang_btn", get_group_lang(chat_id)), style="primary", callback_data="pnl:lang", emoji_id=ce_id("globe"))],
        [btn("إغلاق اللوحة" if get_group_lang(chat_id) == "ar" else ("Close Panel" if get_group_lang(chat_id) == "en" else "Fechar Painel"), style="danger", callback_data="pnl:close", emoji_id=ce_id("close"))],
    ])
    return text, kb


def build_verify_button_markup(bot_username: str, chat_id: int, group_msg_id: int | None = None) -> InlineKeyboardMarkup:
    suffix = f"{chat_id}_{group_msg_id}" if group_msg_id else str(chat_id)
    return InlineKeyboardMarkup(inline_keyboard=[[btn("اضغط للتحقق في الخاص", style="success", url=f"https://t.me/{bot_username}?start=verify_{suffix}", emoji_id=ce_id("bolt"))]])


# ---------------------------------------------------------------------------
# عمليات الإدارة
# ---------------------------------------------------------------------------

async def is_group_admin(bot: Bot, chat_id: int, user_id: int) -> bool:
    try:
        m = await bot.get_chat_member(chat_id, user_id)
        return m.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}
    except TelegramAPIError:
        return False


async def check_bot_permissions(bot: Bot, chat_id: int) -> list[str]:
    me = await bot.get_me()
    try:
        m = await bot.get_chat_member(chat_id, me.id)
    except TelegramAPIError:
        return ["تعذّر فحص صلاحيات البوت"]
    if m.status != ChatMemberStatus.ADMINISTRATOR:
        return ["ارفع البوت مشرفاً أولاً"]
    missing = []
    if not getattr(m, "can_promote_members", False):
        missing.append("إضافة مشرفين جدد")
    if not getattr(m, "can_delete_messages", False):
        missing.append("حذف الرسائل")
    if not getattr(m, "can_restrict_members", False):
        missing.append("حظر المستخدمين")
    return missing


async def promote_with_banned_title(bot: Bot, chat_id: int, user_id: int, full_name: str, approved_by: int) -> tuple[bool, str]:
    try:
        m = await bot.get_chat_member(chat_id, user_id)
        if m.status == ChatMemberStatus.CREATOR:
            return False, "لا يمكن منح اللقب لمالك المجموعة."
        await bot.promote_chat_member(
            chat_id=chat_id, user_id=user_id, is_anonymous=False,
            can_manage_chat=True, can_delete_messages=False, can_manage_video_chats=False,
            can_restrict_members=False, can_promote_members=False, can_change_info=False,
            can_invite_users=False, can_post_stories=False, can_edit_stories=False,
            can_delete_stories=False, can_pin_messages=False, can_manage_topics=False,
        )
        await bot.set_chat_administrator_custom_title(chat_id=chat_id, user_id=user_id, custom_title=CUSTOM_TITLE)
    except TelegramAPIError as err:
        return False, f"تعذّرت الترقية: {err}"
    cfg = get_db().get_group(chat_id)
    get_db().add_promoted(chat_id, user_id, full_name, approved_by, cfg.expire_hours)
    get_db().log_event(chat_id, user_id, "ترقية", f"{safe_name(full_name)} ({fmt_expire_label(cfg.expire_hours)})")
    await send_log_to_channel(bot, chat_id, f"{ce('check_white')} تم رفع <b>{safe_name(full_name)}</b> (<code>{user_id}</code>) بلقب <b>«{CUSTOM_TITLE}»</b> ({fmt_expire_label(cfg.expire_hours)}).")
    return True, f"تم التحقق بنجاح ورفعك بلقب <b>«{CUSTOM_TITLE}»</b> ({fmt_expire_label(cfg.expire_hours)})."


async def demote_from_title(bot: Bot, chat_id: int, user_id: int, reason: str = "تنزيل يدوي") -> bool:
    try:
        await bot.promote_chat_member(
            chat_id=chat_id, user_id=user_id, is_anonymous=False,
            can_manage_chat=False, can_delete_messages=False, can_manage_video_chats=False,
            can_restrict_members=False, can_promote_members=False, can_change_info=False,
            can_invite_users=False, can_post_stories=False, can_edit_stories=False,
            can_delete_stories=False, can_pin_messages=False, can_manage_topics=False,
        )
    except TelegramAPIError:
        return False
    get_db().remove_promoted(chat_id, user_id, count_demote=True)
    get_db().log_event(chat_id, user_id, "سحب لقب", reason)
    await send_log_to_channel(bot, chat_id, f"{ce('down')} سحب لقب <code>{user_id}</code> — {safe_name(reason)}")
    return True


async def reset_member_on_leave(bot: Bot, chat_id: int, user_id: int, full_name: str = "", reason: str = "غادر المجموعة") -> bool:
    was_promoted = get_db().is_promoted(chat_id, user_id)
    if was_promoted:
        try:
            await bot.promote_chat_member(
                chat_id=chat_id, user_id=user_id, is_anonymous=False,
                can_manage_chat=False, can_delete_messages=False, can_manage_video_chats=False,
                can_restrict_members=False, can_promote_members=False, can_change_info=False,
                can_invite_users=False, can_post_stories=False, can_edit_stories=False,
                can_delete_stories=False, can_pin_messages=False, can_manage_topics=False,
            )
        except TelegramAPIError:
            pass
        get_db().remove_promoted(chat_id, user_id, count_demote=True)

    sess = sessions.get(user_id)
    if sess and sess.chat_id == chat_id:
        sessions.pop(user_id, None)
    pr = pending_retry.get(user_id)
    if pr and pr[0] == chat_id:
        pending_retry.pop(user_id, None)
    verified_proofs.pop((chat_id, user_id), None)
    flood_tracker.pop((chat_id, user_id), None)
    request_cooldown.pop((chat_id, user_id), None)
    captcha_failures.pop((chat_id, user_id), None)
    captcha_ban_until.pop((chat_id, user_id), None)
    await cleanup_group_prompt(bot, chat_id, user_id)

    if was_promoted:
        get_db().log_event(chat_id, user_id, "سحب عند الخروج", reason)
        await send_log_to_channel(bot, chat_id, f"{ce('down')} سحب لقب <b>«{CUSTOM_TITLE}»</b> من {safe_name(full_name or str(user_id))} (<code>{user_id}</code>) — {safe_name(reason)}. سيعيد من الصفر إذا رجع.")
    return was_promoted


async def punish_spammer(bot: Bot, message: Message, user_id: int, reason: str) -> None:
    chat_id = message.chat.id
    try:
        await message.delete()
    except TelegramAPIError:
        pass
    get_db().inc_stat(chat_id, "total_spam")
    await demote_from_title(bot, chat_id, user_id, reason=reason)
    try:
        await bot.restrict_chat_member(
            chat_id=chat_id, user_id=user_id,
            permissions=ChatPermissions(can_send_messages=False),
            until_date=datetime.now(timezone.utc) + timedelta(hours=MUTE_ON_SPAM_HOURS),
        )
    except TelegramAPIError:
        pass
    target_name = safe_name(message.from_user.full_name) if (message.from_user and message.from_user.id == user_id) else f"<code>{user_id}</code>"
    _lg = get_group_lang(chat_id)
    if _lg == "en":
        _mute_txt = (
            f"{ce('ban')} <b>User has been restricted:</b> {target_name}\n"
            f"{ce('warn')} <b>Reason:</b> {safe_name(reason)}\n"
            f"{ce('clock')} <b>Duration:</b> {MUTE_ON_SPAM_HOURS}h"
        )
    elif _lg == "pt":
        _mute_txt = (
            f"{ce('ban')} <b>Usuário restringido:</b> {target_name}\n"
            f"{ce('warn')} <b>Motivo:</b> {safe_name(reason)}\n"
            f"{ce('clock')} <b>Duração:</b> {MUTE_ON_SPAM_HOURS}h"
        )
    else:
        _mute_txt = (
            f"{ce('ban')} <b>لقد تم تقييد هذا الشخص:</b> {target_name}\n"
            f"{ce('warn')} <b>السبب:</b> {safe_name(reason)}\n"
            f"{ce('clock')} <b>المدة:</b> {MUTE_ON_SPAM_HOURS} ساعة"
        )
    _unres_kb = InlineKeyboardMarkup(inline_keyboard=[[
        btn("رفع القيود" if _lg == "ar" else ("Unrestrict" if _lg == "en" else "Remover restrição"),
            style="success", callback_data=f"unres:{chat_id}:{user_id}", emoji_id=ce_id("check"))
    ]])
    try:
        await bot.send_message(chat_id, _mute_txt, parse_mode="HTML", reply_markup=_unres_kb)
    except TelegramAPIError:
        await safe_send(bot, chat_id, _mute_txt)
    await send_log_to_channel(bot, chat_id, f"{ce('ban')} <b>إجراء ضد السبام:</b> كتم {target_name} (<code>{user_id}</code>) لمدة {MUTE_ON_SPAM_HOURS}س — {safe_name(reason)}.")


UNRESTRICT_PREFIXES = ("رفع قيود", "رفع القيود", "فك التقييد", "فك القيد", "unrestrict", "unmute")


async def handle_unrestrict_trigger(message: Message, bot: Bot, raw_text: str) -> bool:
    """Handles 'رفع قيود' (by reply, numeric user ID, or @username). Returns True if matched."""
    stripped = raw_text.strip()
    low = stripped.lower()
    matched_prefix = ""
    for pref in UNRESTRICT_PREFIXES:
        if low == pref or low.startswith(pref + " "):
            matched_prefix = pref
            break
    if not matched_prefix:
        return False

    chat_id = message.chat.id
    user = message.from_user
    if not user:
        return True
    _lg = get_group_lang(chat_id)
    if user.id != DEV_ID and not await is_group_admin(bot, chat_id, user.id):
        await safe_answer(message, f"{ce('blocked')} هذا الأمر للمشرفين فقط.")
        return True

    arg = stripped[len(matched_prefix):].strip()
    target_id: int | None = None
    target_name = ""

    if message.reply_to_message and message.reply_to_message.from_user and not arg:
        u = message.reply_to_message.from_user
        target_id = u.id
        target_name = safe_name(u.full_name)
    elif arg.isdigit():
        target_id = int(arg)
        try:
            m = await bot.get_chat_member(chat_id, target_id)
            target_name = safe_name(m.user.full_name)
        except TelegramAPIError:
            target_name = f"<code>{target_id}</code>"
    elif arg.startswith("@") and len(arg) > 1:
        uname = arg.lstrip("@").split()[0]
        try:
            ch = await bot.get_chat(f"@{uname}")
            target_id = ch.id
            target_name = safe_name(ch.full_name or ch.title or f"@{uname}")
        except TelegramAPIError:
            a_id, a_name = await assistant_resolve_user(uname)
            if a_id:
                target_id = a_id
                target_name = safe_name(a_name)
            else:
                await safe_answer(
                    message,
                    f"{ce('warn')} ما نجمتش نلقى <b>@{safe_name(uname)}</b> — جرّب <b>بالردّ على رسالته</b> أو <b>بالآيدي</b>."
                )
                return True
    else:
        await safe_answer(
            message,
            f"{ce('info')} استعمل الأمر <b>بالردّ</b> على رسالة الشخص المقيّد، أو اكتب: <code>رفع قيود 123456789</code> أو <code>رفع قيود @username</code>."
        )
        return True

    if not target_id:
        return True

    try:
        await bot.restrict_chat_member(
            chat_id=chat_id,
            user_id=target_id,
            permissions=ChatPermissions(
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
            ),
        )
    except TelegramAPIError as err:
        await safe_answer(message, f"{ce('warn')} تعذّر رفع القيود: <code>{safe_name(str(err)[:120])}</code>")
        return True

    get_db().reset_warns(chat_id, target_id)
    if _lg == "en":
        txt = f"{ce('user_ok')} <b>Restrictions lifted for:</b> {target_name} (<code>{target_id}</code>)"
    elif _lg == "pt":
        txt = f"{ce('user_ok')} <b>Restrições removidas de:</b> {target_name} (<code>{target_id}</code>)"
    else:
        txt = f"{ce('user_ok')} <b>تم رفع القيود عن:</b> {target_name} (<code>{target_id}</code>)"
    await safe_answer(message, txt)
    await send_log_to_channel(bot, chat_id, f"{ce('user_ok')} <b>رفع قيود:</b> {target_name} (<code>{target_id}</code>) بواسطة {safe_name(user.full_name)}.")
    return True


async def start_verification_session(
    message_or_cb: Message | CallbackQuery, bot: Bot, user_id: int, chat_id: int,
    group_prompt_msg_id: int | None = None, bypass_cooldown: bool = False,
) -> None:
    ai_chat_users.discard(user_id)
    now = time.time()
    target = message_or_cb.message if isinstance(message_or_cb, CallbackQuery) else message_or_cb
    if not target:
        return

    async def reply(text: str, kb: InlineKeyboardMarkup | None = None) -> None:
        if isinstance(message_or_cb, CallbackQuery):
            await safe_edit_view(target, text, kb)
        else:
            await safe_answer(target, text, kb)

    ban_until = captcha_ban_until.get((chat_id, user_id), 0.0)
    if now < ban_until:
        pending_retry.pop(user_id, None)
        await reply(f"{ce('blocked')} تم إيقاف التحقق مؤقتاً بعد تكرار الخطأ. حاول بعد <b>{max(1, int((ban_until - now) // 60) + 1)} دقيقة</b>.")
        return

    if not bypass_cooldown:
        last_req = request_cooldown.get((chat_id, user_id), 0.0)
        if now - last_req < COOLDOWN_SECONDS:
            await reply(f"{ce('clock')} انتظر <b>{int(COOLDOWN_SECONDS - (now - last_req))} ثانية</b> قبل إعادة المحاولة.")
            return
    request_cooldown[(chat_id, user_id)] = now

    if get_db().is_blacklisted(chat_id, user_id):
        await cleanup_group_prompt(bot, chat_id, user_id, group_prompt_msg_id)
        pending_retry.pop(user_id, None)
        await reply(f"{ce('ban')} حسابك محظور من طلب اللقب في هذه المجموعة.")
        return

    if get_db().is_promoted(chat_id, user_id):
        await cleanup_group_prompt(bot, chat_id, user_id, group_prompt_msg_id)
        pending_retry.pop(user_id, None)
        await reply(f"{ce('check_white')} أنت تملك بالفعل لقب <b>«{CUSTOM_TITLE}»</b> في هذه المجموعة.")
        return

    missing = await check_bot_permissions(bot, chat_id)
    if missing:
        await reply(f"{ce('warn')} صلاحيات البوت الناقصة في المجموعة: <b>{'، '.join(missing)}</b>.")
        return

    try:
        m = await bot.get_chat_member(chat_id, user_id)
        if m.status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}:
            await reply(f"{ce('ban')} انضم للمجموعة أولاً قبل التحقق.")
            return
    except TelegramAPIError:
        pass

    cfg = get_db().get_group(chat_id)
    prompt, answer, kb = make_captcha(cfg.captcha_mode)
    sessions[user_id] = VerifySession(user_id=user_id, chat_id=chat_id, step="captcha", captcha_answer=answer, expires_at=now + SESSION_TTL_SECONDS, group_prompt_msg_id=group_prompt_msg_id)
    pending_retry.pop(user_id, None)
    await reply(f"{ce('shield')} <b>الخطوة 1 من 2 — اختبار التحقق</b>\n\n{prompt}", kb)


# ---------------------------------------------------------------------------
# معالجات الدخول والخروج من المجموعة
# ---------------------------------------------------------------------------

_DEV_WELCOME_TS: dict[int, float] = {}


async def _send_dev_welcome(bot: Bot, chat_id: int) -> None:
    """Luxury entrance card when the bot developer (DEV_ID) joins a group."""
    now = time.monotonic()
    if now - _DEV_WELCOME_TS.get(chat_id, 0.0) < 60.0:
        return
    _DEV_WELCOME_TS[chat_id] = now

    name = DEV_NAME
    username = ""
    bio = ""
    photo_bytes: bytes | None = None
    try:
        info = await bot.get_chat(DEV_ID)
        name = (getattr(info, "first_name", None) or DEV_NAME).strip()
        username = (getattr(info, "username", None) or "").strip()
        bio = (getattr(info, "bio", None) or "").strip()
        photo_obj = getattr(info, "photo", None)
        big_id = getattr(photo_obj, "big_file_id", None) if photo_obj else None
        if big_id:
            fi = await bot.get_file(big_id)
            if fi.file_path:
                buf = io.BytesIO()
                await bot.download_file(fi.file_path, destination=buf)
                photo_bytes = buf.getvalue() or None
    except Exception as err:
        logger.warning("dev welcome fetch failed: %s", err)

    if not photo_bytes:
        banner = Path("assets/bot_banner.jpg")
        if banner.exists():
            photo_bytes = banner.read_bytes()

    bio_block = f"\n{ce('diamond')} {safe_name(bio[:220])}" if bio else ""
    caption = (
        f"{ce('crown_new')} <b>دخول المطوّر</b> {ce('fireworks')}\n"
        f"<blockquote>"
        f"{ce('owner_pill')} {ce('verified_gold')} عمّك <b>{safe_name(name)}</b> دخل القروب\n"
        f"{ce('vip_crown')} {safe_name(DEV_NAME)}"
        f"{bio_block}"
        f"</blockquote>"
    )
    url = f"https://t.me/{username}" if username else f"tg://user?id={DEV_ID}"
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        btn(name[:40], url=url, style="success", emoji_id=ce_id("vip_crown")),
    ]])

    try:
        if photo_bytes:
            await bot.send_photo(
                chat_id=chat_id,
                photo=BufferedInputFile(photo_bytes, filename="developer.jpg"),
                caption=caption,
                reply_markup=kb,
            )
            return
    except TelegramAPIError:
        pass
    try:
        await bot.send_message(chat_id=chat_id, text=caption, reply_markup=kb)
    except TelegramAPIError:
        pass


@router.message(F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}), F.new_chat_members)
async def on_new_members(message: Message, bot: Bot) -> None:
    chat_id = message.chat.id
    if message.chat.title:
        get_db().upsert_group_title(chat_id, message.chat.title)
    cfg = get_db().get_group(chat_id)
    # Anti-Raid: if >= 6 real users join within 10 seconds, temporarily lock chat for 2 minutes
    _real_joins = [m for m in (message.new_chat_members or []) if not m.is_bot]
    if _real_joins and chat_id not in _RAID_LOCK_ACTIVE:
        _now_t = time.monotonic()
        _hist = [t for t in _RAID_JOIN_TIMES.get(chat_id, []) if (_now_t - t) <= 10.0]
        _hist.extend([_now_t] * len(_real_joins))
        _RAID_JOIN_TIMES[chat_id] = _hist
        if len(_hist) >= 6:
            _RAID_LOCK_ACTIVE.add(chat_id)
            _RAID_JOIN_TIMES[chat_id] = []
            try:
                await bot.set_chat_permissions(chat_id=chat_id, permissions=ChatPermissions(can_send_messages=False))
                await safe_send(
                    bot, chat_id,
                    f"{ce('shield')} <b>تم تفعيل حماية الغارات (Anti-Raid)!</b>\n"
                    f"دخول مفاجئ ({len(_hist)} حسابات خلال 10 ثواني) — تم قفل الدردشة مؤقتاً لمدة دقيقتين."
                )
                _own_id, _ = await _get_chat_owner_info(bot, chat_id)
                if _own_id:
                    try:
                        await bot.send_message(
                            _own_id,
                            f"{ce('warn')} <b>تنبيه Anti-Raid:</b> تم رصد دخول مفاجئ في <b>{safe_name(message.chat.title or 'المجموعة')}</b> وقفل الدردشة تلقائياً لمدة دقيقتين.",
                            parse_mode="HTML",
                        )
                    except TelegramAPIError:
                        pass
                asyncio.create_task(_auto_reopen_after_raid(bot, chat_id, 120.0))
            except TelegramAPIError:
                _RAID_LOCK_ACTIVE.discard(chat_id)
    if not cfg.welcome_enabled:
        return
    for member in message.new_chat_members or []:
        if cfg.anti_nsfw and not member.is_bot and member.id not in (DEV_ID, ASSISTANT_ID) and not get_db().is_whitelisted(chat_id, member.id):
            _nuid, _nname = member.id, member.full_name
            async def _bg_bio_scan(_uid: int = _nuid, _nm: str = _nname) -> None:
                _bio = await assistant_inspect_user_bio(_uid)
                if _bio and (NSFW_DOMAIN_PATTERN.search(_bio) or NSFW_KEYWORD_PATTERN.search(_bio) or "+18" in _bio or "18+" in _bio):
                    await send_log_to_channel(
                        bot, chat_id,
                        f"{ce('blocked')} <b>تنبيه عضو جديد (بايو/قناة +18):</b> {safe_name(_nm)} (<code>{_uid}</code>)"
                    )
                    if cfg.nsfw_strict:
                        try:
                            await bot.restrict_chat_member(
                                chat_id=chat_id, user_id=_uid,
                                permissions=ChatPermissions(can_send_messages=False),
                                until_date=datetime.now(timezone.utc) + timedelta(hours=MUTE_ON_SPAM_HOURS),
                            )
                            await safe_send(
                                bot, chat_id,
                                f"{ce('ban')} <b>لقد تم تقييد هذا الشخص:</b> {safe_name(_nm)}\n"
                                f"{ce('warn')} <b>السبب:</b> بايو أو قناة +18\n"
                                f"{ce('clock')} <b>المدة:</b> {MUTE_ON_SPAM_HOURS} ساعة"
                            )
                        except TelegramAPIError:
                            pass
            asyncio.create_task(_bg_bio_scan())
        if member.is_bot:
            continue
        if member.id == ASSISTANT_ID:
            continue
        if member.id == DEV_ID:
            await _send_dev_welcome(bot, message.chat.id)
            continue
        if get_db().is_promoted(message.chat.id, member.id):
            await reset_member_on_leave(bot, message.chat.id, member.id, member.full_name, reason="عودة جديدة — تصفير كامل")
        if get_db().is_blacklisted(message.chat.id, member.id) or get_db().is_whitelisted(message.chat.id, member.id):
            continue
        kb = InlineKeyboardMarkup(inline_keyboard=[[
            btn("إيه، محظور", style="danger", callback_data=f"wyes:{member.id}", emoji_id=ce_id("red_badge")),
            btn("لا، مش محظور", style="success", callback_data=f"wno:{member.id}", emoji_id=ce_id("dot_green")),
        ]])
        mention = f'<a href="tg://user?id={member.id}">{safe_name(member.full_name)}</a>'
        body = safe_name(cfg.welcome_text).replace("{name}", mention).replace("{title}", safe_name(CUSTOM_TITLE)) if cfg.welcome_text else (
            f"{ce('wave')} أهلاً {mention}\n\n"
            f"هل حسابك <b>مقيّد من @SpamBot</b>؟\n"
            f"{ce('red_badge')} اضغط <b>الأحمر</b> للتحقق التلقائي في الخاص.\n"
            f"{ce('dot_green')} اضغط <b>الأخضر</b> لإغلاق الرسالة."
        )
        sent = await safe_answer(message, body, kb)
        get_db().set_pending_prompt(message.chat.id, member.id, sent.message_id)


@router.callback_query(F.data.startswith(("wyes:", "wno:")))
async def on_welcome_choice(callback: CallbackQuery, bot: Bot) -> None:
    parts = (callback.data or "").split(":", 1)
    if len(parts) != 2 or not parts[1].isdigit() or not callback.message:
        await callback.answer()
        return
    action, target_id = parts[0], int(parts[1])
    if callback.from_user.id != target_id:
        await callback.answer("هذا السؤال موجه للعضو الجديد فقط!", show_alert=True)
        return
    chat_id, msg_id = callback.message.chat.id, callback.message.message_id
    if action == "wno":
        await callback.answer("مرحباً بك!")
        await cleanup_group_prompt(bot, chat_id, target_id, msg_id)
        return
    await callback.answer("افتح الخاص للتحقق التلقائي!")
    if get_db().is_blacklisted(chat_id, target_id):
        await cleanup_group_prompt(bot, chat_id, target_id, msg_id)
        return
    get_db().set_pending_prompt(chat_id, target_id, msg_id)
    me = await bot.get_me()
    mention = f'<a href="tg://user?id={target_id}">{safe_name(callback.from_user.full_name)}</a>'
    await safe_edit_view(
        callback.message,
        f"{ce('bolt')} {mention}، اضغط الزر بالأسفل لفتح الخاص.\nستحذف هذه الرسالة تلقائياً فور انتهاء التحقق.",
        build_verify_button_markup(me.username or "", chat_id, msg_id),
    )


@router.message(F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}), F.left_chat_member)
async def on_left_member(message: Message, bot: Bot) -> None:
    if message.left_chat_member and not message.left_chat_member.is_bot:
        await reset_member_on_leave(bot, message.chat.id, message.left_chat_member.id, message.left_chat_member.full_name, reason="غادر المجموعة")


@router.chat_member()
async def on_chat_member_update(event: ChatMemberUpdated, bot: Bot) -> None:
    if event.chat.type not in {ChatType.GROUP, ChatType.SUPERGROUP}:
        return
    u = event.new_chat_member.user
    if not u or u.is_bot:
        return
    if u.id == DEV_ID and event.old_chat_member.status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED} and event.new_chat_member.status in {ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}:
        await _send_dev_welcome(bot, event.chat.id)
        return
    if event.old_chat_member.status in {ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.RESTRICTED, ChatMemberStatus.CREATOR} and event.new_chat_member.status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}:
        await reset_member_on_leave(bot, event.chat.id, u.id, u.full_name, reason="طرد/حظر" if event.new_chat_member.status == ChatMemberStatus.KICKED else "غادر المجموعة")


# ---------------------------------------------------------------------------
# لوحة التحكم وأوامر المجموعة
# ---------------------------------------------------------------------------

@router.message(Command("panel", "setup"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_panel(message: Message, bot: Bot) -> None:
    if message.chat.title:
        get_db().upsert_group_title(message.chat.id, message.chat.title)
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        await safe_answer(message, f"{ce('ban')} لوحة التحكم للمشرفين فقط.")
        return
    text, kb = build_panel_view(message.chat.id)
    await safe_answer(message, text, kb)


@router.callback_query(F.data.startswith("pnl:"))
async def on_panel_action(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.message:
        await callback.answer()
        return
    chat_id = callback.message.chat.id
    if not await is_group_admin(bot, chat_id, callback.from_user.id):
        await callback.answer("للمشرفين فقط.", show_alert=True)
        return
    action = (callback.data or "").split(":", 1)[1]
    cfg = get_db().get_group(chat_id)
    back_kb = InlineKeyboardMarkup(inline_keyboard=[[btn("رجوع للوحة", style="primary", callback_data="pnl:back", emoji_id=ce_id("refresh"))]])

    if action == "lang":
        cur_l = get_group_lang(chat_id)
        await callback.answer()
        await safe_edit_view(callback.message, f"{ce('globe')} <b>{_t('lang_title_group', cur_l)}</b>", build_lang_picker_kb("glang", cur_l, "pnl:back"))
        return
    if action == "close":
        await callback.answer("تم الإغلاق.")
        try:
            await callback.message.delete()
        except TelegramAPIError:
            pass
        return
    if action == "mode":
        get_db().update_group_flag(chat_id, "mode", "approval" if cfg.mode == "auto" else "auto")
        await callback.answer("تم التحديث.")
    elif action == "expire":
        nxt = EXPIRE_OPTIONS_HOURS[(EXPIRE_OPTIONS_HOURS.index(cfg.expire_hours) + 1) % len(EXPIRE_OPTIONS_HOURS)] if cfg.expire_hours in EXPIRE_OPTIONS_HOURS else 24
        get_db().update_group_flag(chat_id, "expire_hours", nxt)
        await callback.answer(f"المدة: {fmt_expire_label(nxt)}")
    elif action == "trust":
        nxt = TRUST_TARGET_OPTIONS[(TRUST_TARGET_OPTIONS.index(cfg.trust_target) + 1) % len(TRUST_TARGET_OPTIONS)] if cfg.trust_target in TRUST_TARGET_OPTIONS else 50
        get_db().update_group_flag(chat_id, "trust_target", nxt)
        await callback.answer(f"الثقة: {fmt_trust_label(nxt)}")
    elif action == "capmode":
        nxt = CAPTCHA_MODE_OPTIONS[(CAPTCHA_MODE_OPTIONS.index(cfg.captcha_mode) + 1) % len(CAPTCHA_MODE_OPTIONS)] if cfg.captcha_mode in CAPTCHA_MODE_OPTIONS else "math"
        get_db().update_group_flag(chat_id, "captcha_mode", nxt)
        await callback.answer(f"الكابتشا: {fmt_captcha_mode_label(nxt)}")
    elif action == "captries":
        nxt = CAPTCHA_MAX_TRIES_OPTIONS[(CAPTCHA_MAX_TRIES_OPTIONS.index(cfg.captcha_max_tries) + 1) % len(CAPTCHA_MAX_TRIES_OPTIONS)] if cfg.captcha_max_tries in CAPTCHA_MAX_TRIES_OPTIONS else 3
        get_db().update_group_flag(chat_id, "captcha_max_tries", nxt)
        await callback.answer(f"المحاولات: {fmt_captcha_tries_label(nxt)}")
    elif action == "lock":
        get_db().update_group_flag(chat_id, "lock_mode", 0 if cfg.lock_mode else 1)
        await callback.answer("تم تحديث وضع الطوارئ.")
    elif action == "shortlinks":
        get_db().update_group_flag(chat_id, "block_short_links", 0 if cfg.block_short_links else 1)
        await callback.answer("تم تحديث الروابط المختصرة.")
    elif action == "forwards":
        get_db().update_group_flag(chat_id, "block_forwards", 0 if cfg.block_forwards else 1)
        await callback.answer("تم تحديث التحويلات.")
    elif action == "welcome":
        get_db().update_group_flag(chat_id, "welcome_enabled", 0 if cfg.welcome_enabled else 1)
        await callback.answer("تم تحديث الترحيب.")
    elif action == "antilink":
        get_db().update_group_flag(chat_id, "anti_link", 0 if cfg.anti_link else 1)
        await callback.answer("تم تحديث الروابط.")
    elif action == "antiflood":
        get_db().update_group_flag(chat_id, "anti_flood", 0 if cfg.anti_flood else 1)
        await callback.answer("تم تحديث التكرار.")
    elif action == "antinsfw":
        nxt_nsfw = 0 if cfg.anti_nsfw else 1
        get_db().update_group_flag(chat_id, "anti_nsfw", nxt_nsfw)
        _lg = get_group_lang(chat_id)
        _ans = ("تم تفعيل منع الإباحي." if nxt_nsfw else "تم تعطيل منع الإباحي.") if _lg == "ar" else (("Anti-NSFW enabled." if nxt_nsfw else "Anti-NSFW disabled.") if _lg == "en" else ("Anti-NSFW ativado." if nxt_nsfw else "Anti-NSFW desativado."))
        await callback.answer(_ans)
    elif action == "nsfwstrict":
        nxt_st = 0 if cfg.nsfw_strict else 1
        get_db().update_group_flag(chat_id, "nsfw_strict", nxt_st)
        await callback.answer("تم تفعيل التقييد الفوري من أول مخالفة إباحية." if nxt_st else "تم تعطيل التقييد الفوري (نظام التحذيرات).")
    elif action == "medialock":
        nxt_ml = 0 if cfg.new_member_media_lock else 1
        get_db().update_group_flag(chat_id, "new_member_media_lock", nxt_ml)
        await callback.answer(f"تم تفعيل قفل الميديا للجدد (أول {MEDIA_LOCK_MIN_MSGS} رسائل)." if nxt_ml else "تم تعطيل قفل الميديا للجدد.")
    elif action == "publish":
        me = await bot.get_me()
        await safe_send(bot, chat_id, f"{ce('shield')} <b>نظام التحقق التلقائي — {safe_name(BOT_NAME)}</b>\n\nإذا كان حسابك مقيّداً من <b>@SpamBot</b>، اضغط بالأسفل للتحقق ورفعك بلقب «{CUSTOM_TITLE}».", build_verify_button_markup(me.username or "", chat_id))
        await callback.answer("تم النشر.")
        return
    elif action == "daily":
        await callback.answer()
        await safe_edit_view(callback.message, format_daily_report(chat_id, datetime.now(timezone.utc).strftime("%Y-%m-%d")), back_kb)
        return
    elif action == "stats":
        st = get_db().get_stats(chat_id)
        await callback.answer()
        await safe_edit_view(callback.message, f"{ce('pulse')} <b>إحصائيات {safe_name(BOT_NAME)}</b>\n\nالمرفوعون حالياً: <b>{st['active']}</b>\nإجمالي الرفع: <b>{st['total_promoted']}</b>\nالمرفوضون: <b>{st['total_rejected']}</b>\nالتنزيل: <b>{st['total_demoted']}</b>\nالسبام المحظور: <b>{st['total_spam']}</b>\nالقائمة السوداء: <b>{st['blacklisted']}</b>", back_kb)
        return
    elif action == "logs":
        logs = get_db().get_recent_logs(chat_id, limit=10)
        await callback.answer()
        txt = f"{ce('doc')} لا توجد عمليات مسجّلة." if not logs else f"{ce('doc')} <b>آخر العمليات:</b>\n\n" + "\n".join(f"{ce('dot_green')} <b>{safe_name(r['action'])}</b> — {safe_name(r['detail'])} ({fmt_time_ago(int(r['created_at']))})" for r in logs)
        await safe_edit_view(callback.message, txt, back_kb)
        return
    elif action == "list":
        rows = get_db().list_promoted(chat_id, limit=15)
        await callback.answer()
        buttons = []
        if not rows:
            txt = f"{ce('info')} لا يوجد أعضاء مرفوعون حالياً."
        else:
            lines = [f"{ce('user')} <a href=\"tg://user?id={int(r['user_id'])}\">{safe_name(r['full_name'] or str(r['user_id']))}</a> — {int(r['msg_count'])} رسالة | {int(r['warnings'])}/{MAX_LINK_WARNINGS}" for r in rows]
            buttons = [[btn(f"سحب {(r['full_name'] or str(r['user_id']))[:18]}", style="danger", callback_data=f"dem:{chat_id}:{int(r['user_id'])}", emoji_id=ce_id("down"))] for r in rows]
            txt = f"{ce('user_ok')} <b>المرفوعون ({len(rows)}):</b>\n" + "\n".join(lines)
        buttons.append([btn("رجوع للوحة", style="primary", callback_data="pnl:back", emoji_id=ce_id("refresh"))])
        await safe_edit_view(callback.message, txt, InlineKeyboardMarkup(inline_keyboard=buttons))
        return
    elif action == "back":
        await callback.answer()

    text, kb = build_panel_view(chat_id)
    await safe_edit_view(callback.message, text, kb)


@router.callback_query(F.data.startswith("dem:"))
async def on_quick_demote(callback: CallbackQuery, bot: Bot) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 3:
        await callback.answer()
        return
    cid, uid = int(parts[1]), int(parts[2])
    if not await is_group_admin(bot, cid, callback.from_user.id):
        await callback.answer("للمشرفين فقط.", show_alert=True)
        return
    ok = await demote_from_title(bot, cid, uid, reason=f"تنزيل بواسطة {callback.from_user.id}")
    await callback.answer("تم التنزيل." if ok else "تعذّر التنزيل.")
    if callback.message:
        t, kb = build_panel_view(cid)
        await safe_edit_view(callback.message, t, kb)


@router.message(Command("addword"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_addword(message: Message, command: CommandObject, bot: Bot) -> None:
    if message.from_user and await is_group_admin(bot, message.chat.id, message.from_user.id):
        w = (command.args or "").strip()
        if not w:
            await safe_answer(message, "الاستخدام: <code>/addword كلمة</code>")
            return
        get_db().add_banned_word(message.chat.id, w)
        await safe_answer(message, f"{ce('check')} تمت إضافة الكلمة: <code>{safe_name(w)}</code>")


@router.message(Command("delword"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_delword(message: Message, command: CommandObject, bot: Bot) -> None:
    if message.from_user and await is_group_admin(bot, message.chat.id, message.from_user.id):
        w = (command.args or "").strip()
        if not w:
            await safe_answer(message, "الاستخدام: <code>/delword كلمة</code>")
            return
        ok = get_db().remove_banned_word(message.chat.id, w)
        await safe_answer(message, f"{ce('check')} تم الحذف." if ok else f"{ce('info')} الكلمة غير موجودة.")


@router.message(Command("words"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_words(message: Message, bot: Bot) -> None:
    if message.from_user and await is_group_admin(bot, message.chat.id, message.from_user.id):
        words = get_db().list_banned_words(message.chat.id)
        await safe_answer(message, f"{ce('info')} القائمة فارغة." if not words else f"{ce('doc')} <b>الكلمات الممنوعة ({len(words)}):</b>\n" + "، ".join(f"<code>{safe_name(w)}</code>" for w in words))


@router.message(Command("setlog"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_setlog(message: Message, command: CommandObject, bot: Bot) -> None:
    if message.from_user and await is_group_admin(bot, message.chat.id, message.from_user.id):
        try:
            lid = int((command.args or "").strip())
        except ValueError:
            await safe_answer(message, "الاستخدام: <code>/setlog -1001234567890</code>")
            return
        get_db().update_group_flag(message.chat.id, "log_chat_id", lid)
        await safe_answer(message, f"{ce('check')} تم ضبط قناة السجل: <code>{lid}</code>")


@router.message(Command("clearlog"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_clearlog(message: Message, bot: Bot) -> None:
    if message.from_user and await is_group_admin(bot, message.chat.id, message.from_user.id):
        get_db().update_group_flag(message.chat.id, "log_chat_id", 0)
        await safe_answer(message, f"{ce('check')} تم إلغاء قناة السجل.")


@router.message(Command("wl"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_wl(message: Message, command: CommandObject, bot: Bot) -> None:
    if message.from_user and await is_group_admin(bot, message.chat.id, message.from_user.id):
        tid, tname = (message.reply_to_message.from_user.id, message.reply_to_message.from_user.full_name) if (message.reply_to_message and message.reply_to_message.from_user) else ((int(command.args.strip()), command.args.strip()) if (command.args and command.args.strip().isdigit()) else (None, ""))
        if not tid:
            await safe_answer(message, "رد على العضو أو اكتب: <code>/wl 123456789</code>")
            return
        get_db().add_whitelist(message.chat.id, tid, tname)
        await safe_answer(message, f"{ce('check')} تمت إضافة <b>{safe_name(tname)}</b> للقائمة البيضاء.")


@router.message(Command("unwl"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_unwl(message: Message, command: CommandObject, bot: Bot) -> None:
    if message.from_user and await is_group_admin(bot, message.chat.id, message.from_user.id):
        tid = message.reply_to_message.from_user.id if (message.reply_to_message and message.reply_to_message.from_user) else (int(command.args.strip()) if (command.args and command.args.strip().isdigit()) else None)
        if not tid:
            await safe_answer(message, "رد على العضو أو اكتب: <code>/unwl 123456789</code>")
            return
        ok = get_db().remove_whitelist(message.chat.id, tid)
        await safe_answer(message, f"{ce('check')} تمت الإزالة." if ok else f"{ce('info')} غير موجود.")


@router.message(Command("wllist"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_wllist(message: Message, bot: Bot) -> None:
    if message.from_user and await is_group_admin(bot, message.chat.id, message.from_user.id):
        rows = get_db().list_whitelist(message.chat.id)
        await safe_answer(message, f"{ce('info')} القائمة البيضاء فارغة." if not rows else f"{ce('shield')} <b>القائمة البيضاء ({len(rows)}):</b>\n" + "\n".join(f"{ce('user_ok')} <a href=\"tg://user?id={int(r['user_id'])}\">{safe_name(r['full_name'] or str(r['user_id']))}</a>" for r in rows))


@router.message(Command("setwelcome"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_setwelcome(message: Message, command: CommandObject, bot: Bot) -> None:
    if message.from_user and await is_group_admin(bot, message.chat.id, message.from_user.id):
        txt = (command.args or "").strip()
        if not txt:
            await safe_answer(message, "الاستخدام: <code>/setwelcome أهلاً {name}</code>")
            return
        get_db().update_group_flag(message.chat.id, "welcome_text", txt[:600])
        await safe_answer(message, f"{ce('check')} تم حفظ الترحيب المخصص.")


@router.message(Command("resetwelcome"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_resetwelcome(message: Message, bot: Bot) -> None:
    if message.from_user and await is_group_admin(bot, message.chat.id, message.from_user.id):
        get_db().update_group_flag(message.chat.id, "welcome_text", "")
        await safe_answer(message, f"{ce('check')} تم إرجاع الترحيب الافتراضي.")


@router.message(Command("report"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_report(message: Message, bot: Bot) -> None:
    if message.from_user and await is_group_admin(bot, message.chat.id, message.from_user.id):
        await safe_answer(message, format_daily_report(message.chat.id, datetime.now(timezone.utc).strftime("%Y-%m-%d")))


@router.message(Command("untitle"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_untitle(message: Message, bot: Bot) -> None:
    if message.from_user and await is_group_admin(bot, message.chat.id, message.from_user.id):
        if message.reply_to_message and message.reply_to_message.from_user:
            ok = await demote_from_title(bot, message.chat.id, message.reply_to_message.from_user.id, reason="تنزيل يدوي")
            await safe_answer(message, f"{ce('check')} تم سحب اللقب." if ok else f"{ce('warn')} تعذّر السحب.")


@router.message(Command("banreq"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_banreq(message: Message, bot: Bot) -> None:
    if message.from_user and await is_group_admin(bot, message.chat.id, message.from_user.id):
        if message.reply_to_message and message.reply_to_message.from_user:
            t = message.reply_to_message.from_user
            get_db().add_blacklist(message.chat.id, t.id, f"حظر بواسطة {message.from_user.id}")
            await safe_answer(message, f"{ce('ban')} تمت إضافة <b>{safe_name(t.full_name)}</b> للقائمة السوداء.")


@router.message(Command("unbanreq"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_unbanreq(message: Message, command: CommandObject, bot: Bot) -> None:
    if message.from_user and await is_group_admin(bot, message.chat.id, message.from_user.id):
        tid = message.reply_to_message.from_user.id if (message.reply_to_message and message.reply_to_message.from_user) else (int(command.args.strip()) if (command.args and command.args.strip().isdigit()) else None)
        if tid:
            ok = get_db().remove_blacklist(message.chat.id, tid)
            await safe_answer(message, f"{ce('check')} تمت الإزالة من القائمة السوداء." if ok else f"{ce('info')} غير موجود.")


async def _get_admin_group_ids(bot: Bot, user_id: int) -> list[int]:
    return [int(r["chat_id"]) for r in get_db().list_groups(limit=50) if await is_group_admin(bot, int(r["chat_id"]), user_id)]


@router.message(Command("nsfwstatus"))
async def cmd_nsfw_status(message: Message) -> None:
    if not message.from_user or message.from_user.id != DEV_ID:
        return
    txt = (
        f"{ce('shield')} <b>حالة فحص المحتوى الإباحي (v132)</b>\n\n"
        f"{ce('dot_green' if OPENAI_API_KEY else 'red_badge')} OpenAI Moderation: <b>{'مفعّل' if OPENAI_API_KEY else 'غير مضبوط'}</b>\n"
        f"{ce('dot_green' if NSFW_API_URL else 'red_badge')} Render Frame Extractor (ffmpeg): <b>{'مفعّل' if NSFW_API_URL else 'غير مضبوط'}</b>\n"
        f"{ce('dot_green' if (SIGHTENGINE_USER and SIGHTENGINE_SECRET) else 'red_badge')} Sightengine: <b>{'مفعّل' if (SIGHTENGINE_USER and SIGHTENGINE_SECRET) else 'غير مضبوط'}</b>\n"
        f"{ce('dot_green' if (NSFW_ENABLE_FFMPEG and shutil.which('ffmpeg')) else 'red_badge')} ffmpeg (إطارات إضافية): <b>{'مفعّل' if (NSFW_ENABLE_FFMPEG and shutil.which('ffmpeg')) else 'معطّل لحماية RAM'}</b>\n"
        f"{ce('gear')} الحدود: explicit=<code>{NSFW_SCORE_EXPLICIT}</code> | sexy=<code>{NSFW_SCORE_SUGGESTIVE}</code> | se_min=<code>{NSFW_SE_FALLBACK_MIN}</code> | parallel_se=<code>{'ON' if NSFW_PARALLEL_SE else 'OFF'}</code>\n"
        f"{ce('doc')} OpenAI: <code>{safe_name(_NSFW_LAST_STATUS[:140])}</code>\n"
        f"{ce('doc')} Sightengine: <code>{safe_name(_NSFW_LAST_SE_STATUS[:140])}</code>"
    )
    await safe_answer(message, txt)

@router.message(Command("backup"))
async def cmd_backup(message: Message, bot: Bot) -> None:
    if not message.from_user:
        return
    allowed = await _get_admin_group_ids(bot, message.from_user.id)
    if not allowed:
        await safe_answer(message, f"{ce('ban')} هذا الأمر لمشرفي المجموعات المربوطة فقط.")
        return
    payload = get_db().export_backup(allowed)
    tmp_path = Path(tempfile.gettempdir()) / f"banshield_backup_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M')}.json"
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        await bot.send_document(message.from_user.id, FSInputFile(str(tmp_path), filename=tmp_path.name), caption=f"نسخة احتياطية — {BOT_NAME}\nللاستعادة ردّ على الملف بـ /restore")
        if message.chat.type != ChatType.PRIVATE:
            await safe_answer(message, f"{ce('check')} أرسلتلك النسخة الاحتياطية في الخاص.")
    except TelegramForbiddenError:
        await safe_answer(message, f"{ce('warn')} افتح خاص البوت واضغط /start أولاً.")
    finally:
        tmp_path.unlink(missing_ok=True)


@router.message(Command("restore"), F.chat.type == ChatType.PRIVATE)
async def cmd_restore(message: Message, bot: Bot) -> None:
    if not message.from_user:
        return
    reply = message.reply_to_message
    if not reply or not reply.document or not (reply.document.file_name or "").endswith(".json"):
        await safe_answer(message, "ردّ على ملف النسخة الاحتياطية (<code>.json</code>) بالأمر <code>/restore</code>.")
        return
    allowed = set(await _get_admin_group_ids(bot, message.from_user.id))
    if not allowed:
        await safe_answer(message, f"{ce('ban')} لا توجد مجموعات تديرها حالياً.")
        return
    tmp_path = Path(tempfile.gettempdir()) / f"banshield_restore_{message.from_user.id}.json"
    try:
        fi = await bot.get_file(reply.document.file_id)
        if not fi.file_path:
            return
        await bot.download_file(fi.file_path, destination=tmp_path)
        counts = get_db().import_backup(json.loads(tmp_path.read_text(encoding="utf-8")), allowed)
        await safe_answer(message, f"{ce('check_bold')} <b>تمت الاستعادة بنجاح</b>\nمجموعات: <b>{counts['groups']}</b> | مرفوعون: <b>{counts['promoted_users']}</b> | كلمات: <b>{counts['banned_words']}</b> | بيضاء: <b>{counts['whitelist']}</b> | سوداء: <b>{counts['blacklist']}</b>")
    except Exception as err:
        logger.warning("Restore error: %s", err)
        await safe_answer(message, f"{ce('warn')} فشل استيراد الملف.")
    finally:
        tmp_path.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# أدوات وميزات v10 (المطور، الأيدي، البنج، القوانين، التحذيرات، الإشراف)
# ---------------------------------------------------------------------------

DEV_TRIGGER_WORDS = {"مطور", "المطور", "المبرمج", "صاحب البوت", "صانع البوت"}
MAX_USER_WARNS = 3


def _format_uptime(seconds: float) -> str:
    total = max(0, int(seconds))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    mins, secs = divmod(rem, 60)
    parts: list[str] = []
    if days:
        parts.append(f"{days}ي")
    if hours:
        parts.append(f"{hours}س")
    if mins:
        parts.append(f"{mins}د")
    parts.append(f"{secs}ث")
    return " ".join(parts)


def _parse_duration(raw: str | None, default_seconds: int = 3600) -> int:
    if not raw:
        return default_seconds
    m = re.fullmatch(r"(\d+)\s*([smhdدسي]?)", raw.strip().lower())
    if not m:
        return default_seconds
    num = int(m.group(1))
    unit = m.group(2)
    mult = {"s": 1, "m": 60, "د": 60, "h": 3600, "س": 3600, "d": 86400, "ي": 86400}.get(unit, 60)
    return max(60, min(num * mult, 30 * 86400))


async def build_dev_card(bot: Bot) -> tuple[FSInputFile | str | None, str, InlineKeyboardMarkup]:
    dev_id = DEV_ID
    dev_display = ""
    dev_username = ""
    bio = ""
    photo: FSInputFile | str | None = None

    if dev_id:
        try:
            chat_info = await bot.get_chat(dev_id)
            live_name = " ".join(p for p in (chat_info.first_name, chat_info.last_name) if p).strip()
            if live_name:
                dev_display = live_name
            if chat_info.username:
                dev_username = chat_info.username
            if chat_info.bio:
                bio = chat_info.bio
        except TelegramAPIError as err:
            logger.warning("build_dev_card get_chat(%s) failed: %s", dev_id, err)
        try:
            photos = await bot.get_user_profile_photos(dev_id, limit=1)
            if photos.total_count > 0 and photos.photos:
                photo = photos.photos[0][-1].file_id
        except TelegramAPIError as err:
            logger.warning("build_dev_card get_user_profile_photos(%s) failed: %s", dev_id, err)

    if not dev_display:
        dev_display = DEV_NAME
    if photo is None and BANNER_PATH.exists():
        photo = FSInputFile(str(BANNER_PATH))

    lines = [
        f"{ce('dev_coder')} • <b>Dev Bot</b> ↦ <code>BanShield AI</code>",
        "────────────────",
        f"{ce('crown_gold')} • <b>Dev</b> ↦ <b>{safe_name(dev_display)}</b> {ce('badge_gold')}",
    ]
    if bio:
        lines.append(f"{ce('heart')} • <b>Bio</b> ↦ {safe_name(bio)}")
    if dev_username:
        lines.append(f"{ce('tg_blue')} @{dev_username}")
    else:
        lines.append(f"{ce('info')} ID: <code>{dev_id}</code>")

    caption = "\n".join(lines)
    if dev_username:
        dev_btn = btn(dev_display, style="primary", url=f"https://t.me/{dev_username}", emoji_id=ce_id("crown_gold"))
    else:
        dev_btn = btn(dev_display, style="primary", url=f"tg://user?id={dev_id}", emoji_id=ce_id("crown_gold"))
    kb = InlineKeyboardMarkup(inline_keyboard=[[dev_btn]])
    return photo, caption, kb

async def send_dev_card(message: Message, bot: Bot) -> None:
    photo, caption, kb = await build_dev_card(bot)
    if photo is not None:
        try:
            await safe_answer_photo(message, photo, caption=caption, reply_markup=kb)
            return
        except TelegramAPIError:
            pass
    await safe_answer(message, caption, reply_markup=kb)


# المحادثة الخاصة
# ---------------------------------------------------------------------------

@router.message(Command("ai"))
async def cmd_ai(message: Message, command: CommandObject) -> None:
    if not message.from_user:
        return
    q = (command.args or "").strip()
    if not q:
        ai_chat_users.add(message.from_user.id)
        await safe_answer(message, f"{ce('ai')} <b>مساعد الذكاء الاصطناعي مفعّل</b>\nاسألني أي سؤال عن حماية حساب تلجرام، 2FA، التصيّد، أو قيود @SpamBot.")
        return
    now = time.monotonic()
    if now - ai_cooldown.get(message.from_user.id, 0.0) < AI_COOLDOWN_SECONDS:
        return
    ai_cooldown[message.from_user.id] = now
    await safe_answer(message, f"{ce('ai')} {safe_name(await ask_security_ai(q))}")


@router.message(Command("music"))
async def cmd_music_help(message: Message) -> None:
    await safe_answer(message, build_music_commands_text(get_user_lang(message.from_user.id) if (message.chat.type == ChatType.PRIVATE and message.from_user) else get_group_lang(message.chat.id)))



@router.message(Command("lang", "language", "idioma"))
async def cmd_lang(message: Message, bot: Bot) -> None:
    if message.chat.type == ChatType.PRIVATE:
        uid = message.from_user.id if message.from_user else 0
        ul = get_user_lang(uid)
        await safe_answer(message, f"{ce('globe')} <b>{_t('lang_title_dm', ul)}</b>", build_lang_picker_kb("setlang", ul, "home:back"))
        return
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        gl = get_group_lang(message.chat.id)
        await safe_answer(message, f"{ce('ban')} {_t('admin_only', gl)}")
        return
    gl = get_group_lang(message.chat.id)
    await safe_answer(message, f"{ce('globe')} <b>{_t('lang_title_group', gl)}</b>", build_lang_picker_kb("glang", gl, ""))


@router.callback_query(F.data.startswith("setlang:"))
async def on_set_user_lang(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.message or not callback.data:
        await callback.answer()
        return
    code = callback.data.split(":", 1)[1]
    new_l = set_user_lang(callback.from_user.id, code)
    await callback.answer(LANG_LABELS.get(new_l, new_l))
    me = await bot.get_me()
    caption = f"{ce('check')} {_t('lang_saved_dm', new_l)}\n\n" + build_home_caption(callback.from_user.full_name, lang=new_l)
    await safe_edit_view(callback.message, caption, build_home_keyboard(me.username or "", lang=new_l))


@router.callback_query(F.data.startswith("glang:"))
async def on_set_group_lang(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.message or not callback.data:
        await callback.answer()
        return
    chat_id = callback.message.chat.id
    if not await is_group_admin(bot, chat_id, callback.from_user.id):
        gl = get_group_lang(chat_id)
        await callback.answer(_t("admin_only", gl), show_alert=True)
        return
    code = callback.data.split(":", 1)[1]
    new_l = set_group_lang(chat_id, code)
    await callback.answer(LANG_LABELS.get(new_l, new_l))
    text = f"{ce('check')} {_t('lang_saved_group', new_l)}"
    await safe_edit_view(callback.message, text, build_lang_picker_kb("glang", new_l, "pnl:back"))


@router.my_chat_member()
async def on_bot_added_inherit_lang(event: ChatMemberUpdated, bot: Bot) -> None:
    if event.chat.type not in {ChatType.GROUP, ChatType.SUPERGROUP}:
        return
    old_st = event.old_chat_member.status
    new_st = event.new_chat_member.status
    if old_st in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED} and new_st in {ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR}:
        adder_id = event.from_user.id if event.from_user else None
        lang = inherit_group_lang_from_user(event.chat.id, adder_id)
        try:
            await bot.send_message(event.chat.id, f"{ce('crown_gold')} {_t('group_welcome_added', lang, bot=safe_name(BOT_NAME))}")
        except TelegramAPIError:
            pass


@router.message(Command("id"))
@router.message(F.text.regexp(r"^(ايدي|آيدي|id)$"))
async def cmd_id_card(message: Message) -> None:
    u = message.from_user
    if not u:
        return
    rep = message.reply_to_message.from_user if (message.reply_to_message and message.reply_to_message.from_user) else None
    lines = [
        f"{ce('owner')} <b>بطاقة المعرّف (ID)</b>",
        f"{ce('dot_lime')} User ID: <code>{u.id}</code>",
    ]
    if message.chat.type in (ChatType.GROUP, ChatType.SUPERGROUP):
        lines.append(f"{ce('admin')} Chat ID: <code>{message.chat.id}</code>")
    if rep:
        lines.append(f"{ce('user_ok')} Reply ID: <code>{rep.id}</code> ({safe_name(rep.full_name)})")
    await safe_answer(message, "\n".join(lines))


@router.message(F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}), F.text.regexp(r"^(اوامر الميوزك|أوامر الميوزك|اوامر ميوزك|أوامر ميوزك|ميوزك)$"))
async def cmd_music_help_ar(message: Message) -> None:
    lang = get_user_lang(message.from_user.id) if message.chat.type == ChatType.PRIVATE and message.from_user else get_group_lang(message.chat.id)
    await safe_answer(message, build_music_commands_text(lang))


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    text = (
        f"{ce('crest')} <b>أوامر {safe_name(BOT_NAME)}</b>\n\n"
        f"{ce('owner')} <b>الخاص:</b>\n"
        f"{ce('dot_lime')} <code>/start</code> — القائمة الرئيسية\n"
        f"{ce('dot_lime')} <code>/music</code> — أوامر الميوزك والشازام والمكالمة\n"
        f"{ce('dot_lime')} <code>/ai</code> — مساعد الذكاء الاصطناعي الأمني\n"
        f"{ce('crown_gold')} اكتب <b>مطور</b> — معلومات المطور من تلجرام\n"
        f"{ce('folder')} <code>/backup</code> و <code>/restore</code> — النسخ الاحتياطي\n"
        f"{ce('dot_lime')} <code>/cancel</code> — إلغاء العملية الحالية\n\n"
        f"{ce('admin')} <b>المجموعات (للمشرفين):</b>\n"
        f"{ce('gears_blue')} <code>/panel</code> — لوحة التحكم الكاملة\n"
        f"{ce('ban_badge')} <code>/addword</code> | <code>/delword</code> | <code>/words</code>\n"
        f"{ce('free_solid')} <code>/wl</code> | <code>/unwl</code> | <code>/wllist</code>\n"
        f"{ce('pin')} <code>/setlog</code> | <code>/clearlog</code> | <code>/report</code>\n"
        f"{ce('sparkle')} <code>/setwelcome</code> | <code>/resetwelcome</code>\n"
        f"{ce('no_entry')} <code>/untitle</code> | <code>/banreq</code> | <code>/unbanreq</code>\n\n"
        f"{ce('crown_gold')} <b>المطور:</b> {DEV_NAME}"
    )
    await safe_answer(message, text)


@router.message(Command("cancel"), F.chat.type == ChatType.PRIVATE)
async def cmd_cancel(message: Message) -> None:
    if message.from_user:
        sessions.pop(message.from_user.id, None)
        pending_retry.pop(message.from_user.id, None)
        ai_chat_users.discard(message.from_user.id)
    await safe_answer(message, f"{ce('check')} تم إلغاء العملية الحالية.")


@router.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def cmd_start_dm(message: Message, command: CommandObject, bot: Bot) -> None:
    user = message.from_user
    if not user:
        return
    parsed = parse_verify_payload((command.args or "").strip())
    if parsed:
        await start_verification_session(message, bot, user.id, parsed[0], group_prompt_msg_id=parsed[1])
        return
    retry_info = pending_retry.pop(user.id, None)
    if retry_info:
        await start_verification_session(message, bot, user.id, retry_info[0], group_prompt_msg_id=retry_info[1], bypass_cooldown=True)
        return
    me = await bot.get_me()
    ul = get_user_lang(user.id)
    caption = build_home_caption(user.full_name, lang=ul)
    kb = build_home_keyboard(me.username or "", lang=ul)
    if BANNER_PATH.exists():
        await safe_answer_photo(message, FSInputFile(str(BANNER_PATH)), caption=caption, reply_markup=kb)
    else:
        await safe_answer(message, caption, reply_markup=kb)


@router.callback_query(F.data.startswith(("home:", "chk:", "retry:")))
async def on_home_action(callback: CallbackQuery, bot: Bot) -> None:
    await callback.answer()
    if not callback.message:
        return
    user = callback.from_user
    data = callback.data or ""
    if data.startswith("retry:"):
        try:
            cid = int(data.split(":", 1)[1])
        except ValueError:
            return
        pr = pending_retry.pop(user.id, None)
        await start_verification_session(callback, bot, user.id, cid, group_prompt_msg_id=pr[1] if (pr and pr[0] == cid) else None, bypass_cooldown=True)
        return
    if data.startswith("chk:"):
        get_db().toggle_checklist_item(user.id, data.split(":", 1)[1])
        t, kb = build_checklist_view(user.id)
        await safe_edit_view(callback.message, t, kb)
        return

    action = data.split(":", 1)[1]
    back_kb = InlineKeyboardMarkup(inline_keyboard=[[btn("رجوع للقائمة", style="primary", callback_data="home:back", emoji_id=ce_id("refresh"))]])
    if action == "lang":
        ul = get_user_lang(user.id)
        await safe_edit_view(callback.message, f"{ce('globe')} <b>{_t('lang_title_dm', ul)}</b>", build_lang_picker_kb("setlang", ul, "home:back"))
        return
    if action == "back":
        ai_chat_users.discard(user.id)
        me = await bot.get_me()
        ul = get_user_lang(user.id)
        await safe_edit_view(callback.message, build_home_caption(user.full_name, lang=ul), build_home_keyboard(me.username or "", lang=ul))
    elif action == "ai":
        ai_chat_users.add(user.id)
        await safe_edit_view(callback.message, f"{ce('ai')} <b>وضع الذكاء الاصطناعي مفعّل</b>\nاكتب سؤالك الآن عن حماية حساب تلجرام، 2FA، التصيّد، أو @SpamBot.", back_kb)
    elif action == "checklist":
        t, kb = build_checklist_view(user.id)
        await safe_edit_view(callback.message, t, kb)
    elif action == "appeal":
        appeal = "Hello Telegram Support, my account seems to be limited by mistake. I follow all Telegram Terms of Service and do not send spam. Could you please review and lift the restriction? Thank you."
        await safe_edit_view(callback.message, f"{ce('doc')} <b>نموذج التماس @SpamBot (جاهز للنسخ)</b>\n\n<code>{safe_name(appeal)}</code>", back_kb)
    elif action == "profile":
        s = get_db().get_user_summary(user.id)
        await safe_edit_view(callback.message, f"{ce('stats')} <b>حالتك</b>\n\n{ce('user_ok')} مجموعات بلقب: <b>{s['promoted_groups']}</b>\n{ce('check')} رسائل نظيفة: <b>{s['clean_messages']}</b>\n{ce('warn')} إنذارات: <b>{s['warnings']}</b>\n{ce('ban')} القائمة السوداء: <b>{s['blacklisted_groups']}</b>", back_kb)
    elif action == "guide":
        await safe_edit_view(callback.message, f"{ce('info')} <b>طريقة العمل</b>\n\n1. اضغط زر التحقق في المجموعة أو اختر المجموعة من القائمة.\n2. حلّ الكابتشا السريعة.\n3. افتح <b>@SpamBot</b> واضغط <code>/start</code> ثم اعمل <b>Forward</b> لرده إلى هنا.\n4. يتحقق البوت، يحذف رسالة القروب، ويرفعك تلقائياً بلقب <b>«{CUSTOM_TITLE}»</b>.", back_kb)
    elif action == "pick_group":
        rows = []
        for g in get_db().list_groups(limit=12):
            cid = int(g["chat_id"])
            try:
                m = await bot.get_chat_member(cid, user.id)
                if m.status not in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}:
                    rows.append([btn(str(g["title"] or cid), style="success", callback_data=f"pick:{cid}", emoji_id=ce_id("globe"))])
            except TelegramAPIError:
                pass
        if not rows:
            await safe_edit_view(callback.message, f"{ce('info')} لم أجد مجموعات مشتركة مع حسابك بعد.", back_kb)
        else:
            rows.append([btn("رجوع للقائمة", style="primary", callback_data="home:back", emoji_id=ce_id("refresh"))])
            await safe_edit_view(callback.message, f"{ce('globe')} <b>اختر المجموعة:</b>", InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("pick:"))
async def on_pick_group(callback: CallbackQuery, bot: Bot) -> None:
    await callback.answer()
    try:
        await start_verification_session(callback, bot, callback.from_user.id, int((callback.data or "").split(":", 1)[1]))
    except ValueError:
        pass


@router.callback_query(F.data.startswith("cap:"))
async def on_captcha_answer(callback: CallbackQuery) -> None:
    await callback.answer()
    if not callback.message:
        return
    user = callback.from_user
    session = sessions.get(user.id)
    if not session or time.time() > session.expires_at:
        retry_kb = InlineKeyboardMarkup(inline_keyboard=[[btn("إعادة المحاولة الآن", style="success", callback_data=f"retry:{session.chat_id}", emoji_id=ce_id("refresh"))]]) if session else None
        if session:
            pending_retry[user.id] = (session.chat_id, session.group_prompt_msg_id)
        sessions.pop(user.id, None)
        await safe_edit_view(callback.message, f"{ce('clock')} انتهت الجلسة. اضغط بالأسفل أو أرسل /start.", retry_kb)
        return
    if session.step != "captcha":
        return
    try:
        chosen = int((callback.data or "").split(":", 1)[1])
    except ValueError:
        return
    if chosen != session.captcha_answer:
        cfg = get_db().get_group(session.chat_id)
        key = (session.chat_id, user.id)
        captcha_failures[key] += 1
        fails = captcha_failures[key]
        sessions.pop(user.id, None)
        if cfg.captcha_max_tries > 0 and fails >= cfg.captcha_max_tries:
            captcha_failures.pop(key, None)
            captcha_ban_until[key] = time.time() + CAPTCHA_BAN_SECONDS
            pending_retry.pop(user.id, None)
            await safe_edit_view(callback.message, f"{ce('blocked')} تجاوزت الحد الأقصى ({cfg.captcha_max_tries} محاولات). تم الإيقاف لمدة <b>ساعة واحدة</b>.")
            return
        pending_retry[user.id] = (session.chat_id, session.group_prompt_msg_id)
        rem = f" (المتبقي: {cfg.captcha_max_tries - fails})" if cfg.captcha_max_tries > 0 else ""
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [btn("إعادة المحاولة الآن", style="success", callback_data=f"retry:{session.chat_id}", emoji_id=ce_id("refresh"))],
            [btn("القائمة الرئيسية", style="primary", callback_data="home:back", emoji_id=ce_id("shield"))],
        ])
        await safe_edit_view(callback.message, f"{ce('ban')} <b>إجابة خاطئة{rem}!</b> اضغط بالأسفل أو أرسل <code>/start</code> لإعادة المحاولة.", kb)
        return

    captcha_failures.pop((session.chat_id, user.id), None)
    session.step = "forward"
    session.expires_at = time.time() + SESSION_TTL_SECONDS
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [btn("فتح @SpamBot الآن", style="primary", url="https://t.me/SpamBot", emoji_id=ce_id("telegram"))],
        [btn("إلغاء", style="danger", callback_data="vfy:cancel", emoji_id=ce_id("close"))],
    ])
    await safe_edit_view(callback.message, f"{ce('check_bold')} <b>الخطوة 2 من 2 — تحويل الدليل</b>\n\n1. افتح <b>@SpamBot</b> واضغط <code>/start</code>.\n2. اعمل <b>Forward</b> لرده الجديد إلى هنا خلال <b>{max(1, FORWARD_MAX_AGE_SECONDS // 60)} دقائق</b>.", kb)


@router.callback_query(F.data == "vfy:cancel")
async def on_cancel_button(callback: CallbackQuery) -> None:
    await callback.answer("تم الإلغاء.")
    sessions.pop(callback.from_user.id, None)
    pending_retry.pop(callback.from_user.id, None)
    if callback.message:
        await safe_edit_view(callback.message, f"{ce('close')} تم إلغاء عملية التحقق.")


@router.message(F.chat.type == ChatType.PRIVATE)
async def on_private_message(message: Message, bot: Bot) -> None:
    if message.text and message.text.strip().lower() in DEV_TRIGGER_WORDS:
        await send_dev_card(message, bot)
        return
    user = message.from_user
    if not user:
        return
    session = sessions.get(user.id)
    if not session or session.step != "forward":
        if message.text and (user.id in ai_chat_users or is_security_related(message.text)):
            now = time.monotonic()
            if now - ai_cooldown.get(user.id, 0.0) < AI_COOLDOWN_SECONDS:
                return
            ai_cooldown[user.id] = now
            await safe_answer(message, f"{ce('ai')} {safe_name(await ask_security_ai(message.text))}")
        return
    if time.time() > session.expires_at:
        pending_retry[user.id] = (session.chat_id, session.group_prompt_msg_id)
        sessions.pop(user.id, None)
        await safe_answer(message, f"{ce('clock')} انتهت الجلسة. أرسل /start لإعادة المحاولة.")
        return

    origin = message.forward_origin
    if not isinstance(origin, MessageOriginUser):
        await safe_answer(message, f"{ce('warn')} اعمل <b>تحويل (Forward)</b> لرسالة <b>@SpamBot</b> الرسمية مباشرة، بدون نسخ.")
        return
    sender = origin.sender_user
    if not sender.is_bot or (sender.username or "").lower() != "spambot":
        await safe_answer(message, f"{ce('ban')} هذه الرسالة ليست من البوت الرسمي <b>@SpamBot</b>.")
        return
    origin_ts = int((origin.date if origin.date.tzinfo else origin.date.replace(tzinfo=timezone.utc)).timestamp())
    age = int(datetime.now(timezone.utc).timestamp()) - origin_ts
    if age > FORWARD_MAX_AGE_SECONDS or age < -30:
        await safe_answer(message, f"{ce('clock')} رسالة @SpamBot قديمة. اضغط <code>/start</code> هناك وحوّل الرد الجديد الآن.")
        return
    if get_db().is_proof_used(session.chat_id, user.id, origin_ts):
        await safe_answer(message, f"{ce('fake')} هذا الدليل استُعمل سابقاً. اطلب رداً جديداً من @SpamBot.")
        return

    verdict = analyze_spambot_text(message.text or message.caption or "")
    if verdict == "free":
        get_db().inc_stat(session.chat_id, "total_rejected")
        get_db().log_event(session.chat_id, user.id, "رفض (غير مقيّد)", "حساب سليم")
        await cleanup_group_prompt(bot, session.chat_id, user.id, session.group_prompt_msg_id)
        sessions.pop(user.id, None)
        pending_retry.pop(user.id, None)
        await safe_answer(message, f"{ce('fake')} تم الرفض: @SpamBot يقول إن حسابك <b>غير مقيّد</b>.")
        await send_log_to_channel(bot, session.chat_id, f"{ce('fake')} رفض {safe_name(user.full_name)} (<code>{user.id}</code>) — غير مقيّد.")
        return
    if verdict != "limited":
        await safe_answer(message, f"{ce('warn')} تعذّر قراءة حالة الحساب من هذه الرسالة. حوّل رد @SpamBot كاملاً.")
        return

    get_db().mark_proof_used(session.chat_id, user.id, origin_ts)
    cfg = get_db().get_group(session.chat_id)
    chat_id, g_msg_id = session.chat_id, session.group_prompt_msg_id
    sessions.pop(user.id, None)
    pending_retry.pop(user.id, None)
    await cleanup_group_prompt(bot, chat_id, user.id, g_msg_id)

    if cfg.mode == "auto":
        ok, info = await promote_with_banned_title(bot, chat_id, user.id, user.full_name, approved_by=0)
        await safe_answer(message, f"{ce('check_bold' if ok else 'warn')} {info}")
        return

    verified_proofs[(chat_id, user.id)] = VerifiedProof(chat_id=chat_id, user_id=user.id, full_name=user.full_name, username=user.username or "", age_seconds=age, excerpt=short_excerpt(message.text or ""), origin_ts=origin_ts, created_at=time.time())
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        btn("موافقة", style="success", callback_data=f"appr:{chat_id}:{user.id}", emoji_id=ce_id("check")),
        btn("رفض", style="danger", callback_data=f"rejc:{chat_id}:{user.id}", emoji_id=ce_id("close")),
        btn("حظر", style="danger", callback_data=f"blck:{chat_id}:{user.id}", emoji_id=ce_id("blocked")),
    ]])
    await safe_send(bot, chat_id, f"{ce('shield')} <b>طلب تحقق جديد</b>\n<a href=\"tg://user?id={user.id}\">{safe_name(user.full_name)}</a> (<code>{user.id}</code>)\nعمر الدليل: <b>{age}ث</b>\n<i>{safe_name(short_excerpt(message.text or ''))}</i>", kb)
    await safe_answer(message, f"{ce('dots')} تم إرسال الدليل لمشرفي المجموعة للمراجعة.")


@router.callback_query(F.data.startswith(("appr:", "rejc:", "blck:")))
async def on_admin_decision(callback: CallbackQuery, bot: Bot) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 3 or not callback.message:
        await callback.answer()
        return
    action, chat_id, target_id = parts[0], int(parts[1]), int(parts[2])
    if not await is_group_admin(bot, chat_id, callback.from_user.id):
        await callback.answer("للمشرفين فقط.", show_alert=True)
        return
    proof = verified_proofs.pop((chat_id, target_id), None)
    nm = proof.full_name if proof else str(target_id)
    if action == "rejc":
        get_db().inc_stat(chat_id, "total_rejected")
        await safe_edit_view(callback.message, f"{ce('close')} تم رفض طلب <b>{safe_name(nm)}</b>.")
        await callback.answer("تم الرفض.")
        return
    if action == "blck":
        get_db().inc_stat(chat_id, "total_rejected")
        get_db().add_blacklist(chat_id, target_id, f"حظر بواسطة {callback.from_user.id}")
        await safe_edit_view(callback.message, f"{ce('blocked')} تم حظر <b>{safe_name(nm)}</b>.")
        await callback.answer("تم الحظر.")
        return
    ok, info = await promote_with_banned_title(bot, chat_id, target_id, nm, approved_by=callback.from_user.id)
    await safe_edit_view(callback.message, f"{ce('check_bold' if ok else 'warn')} {info}")
    await callback.answer("تم.")


# ---------------------------------------------------------------------------
# مراقب الرسائل داخل المجموعة
# ---------------------------------------------------------------------------


@router.message(F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def monitor_promoted_messages(message: Message, bot: Bot) -> None:
    if message.chat.title:
        get_db().upsert_group_title(message.chat.id, message.chat.title)
    user = message.from_user
    if not user or user.is_bot:
        return
    chat_id = message.chat.id
    cfg = get_db().get_group(chat_id)
    raw_text = message.text or message.caption or ""
    get_db().bump_activity(chat_id, user.id, user.full_name)
    low_trigger = raw_text.strip().lower()
    if low_trigger in DEV_TRIGGER_WORDS:
        await send_dev_card(message, bot)
        return
    if raw_text and await handle_unrestrict_trigger(message, bot, raw_text):
        return
    if raw_text and await handle_arabic_hub_command(message, bot, raw_text):
        return
    _active_locks = _CHAT_LOCKS.get(chat_id)
    if _active_locks and not get_db().is_whitelisted(chat_id, user.id) and user.id not in (DEV_ID, ASSISTANT_ID):
        _violated_lock = ""
        if "photos" in _active_locks and message.photo:
            _violated_lock = "الصور"
        elif "videos" in _active_locks and (message.video or message.video_note):
            _violated_lock = "الفيديو"
        elif "gifs" in _active_locks and message.animation:
            _violated_lock = "المتحركة"
        elif "stickers" in _active_locks and message.sticker:
            _violated_lock = "الملصقات"
        elif "docs" in _active_locks and message.document:
            _violated_lock = "الملفات"
        elif "voice" in _active_locks and message.voice:
            _violated_lock = "الصوت"
        elif "videonote" in _active_locks and message.video_note:
            _violated_lock = "بصمة فيديو"
        elif "contacts" in _active_locks and message.contact:
            _violated_lock = "الجهات"
        elif "forward" in _active_locks and (message.forward_origin or getattr(message, "forward_from_chat", None)):
            _violated_lock = "التوجيه"
        elif "usernames" in _active_locks and raw_text and "@" in raw_text:
            _violated_lock = "المعرفات"
        elif "links" in _active_locks and raw_text and ("http://" in raw_text.lower() or "https://" in raw_text.lower() or "t.me/" in raw_text.lower() or has_short_link(raw_text)):
            _violated_lock = "الروابط"
        if _violated_lock and not await is_group_admin(bot, chat_id, user.id):
            try:
                await message.delete()
            except TelegramAPIError:
                pass
            get_db().record_daily_event(chat_id, "deleted")
            return
    is_wl = get_db().is_whitelisted(chat_id, user.id)
    if chat_id in _NIGHT_MODE_CHATS and not is_wl and user.id not in (DEV_ID, ASSISTANT_ID):
        if _extract_scannable_media(message) or (raw_text and ("http://" in raw_text.lower() or "https://" in raw_text.lower() or "t.me/" in raw_text.lower())):
            if not await is_group_admin(bot, chat_id, user.id):
                try:
                    await message.delete()
                except TelegramAPIError:
                    pass
                _nm = await safe_answer(message, f"{ce('clock')} <b>الوضع الليلي مفعّل:</b> يُسمح بالرسائل النصّية فقط حالياً.")
                _schedule_delete(_nm, 12.0)
                return
    is_prom = get_db().is_promoted(chat_id, user.id)

    if cfg.new_member_media_lock and not is_wl and user.id not in (DEV_ID, ASSISTANT_ID):
        if _extract_scannable_media(message) and get_db().get_member_msg_count(chat_id, user.id) <= MEDIA_LOCK_MIN_MSGS:
            if not await is_group_admin(bot, chat_id, user.id):
                try:
                    await message.delete()
                except TelegramAPIError:
                    pass
                get_db().record_daily_event(chat_id, "deleted")
                rem = max(0, MEDIA_LOCK_MIN_MSGS - get_db().get_member_msg_count(chat_id, user.id) + 1)
                _lg = get_group_lang(chat_id)
                if _lg == "en":
                    await safe_answer(message, f"{ce('shield')} <b>{safe_name(user.full_name)}</b>: Send <b>{rem}</b> clean text messages before sending media.")
                elif _lg == "pt":
                    await safe_answer(message, f"{ce('shield')} <b>{safe_name(user.full_name)}</b>: Envie <b>{rem}</b> mensagens de texto limpas antes de enviar mídia.")
                else:
                    await safe_answer(message, f"{ce('shield')} <b>{safe_name(user.full_name)}</b>: لإرسال الصور/الفيديو، اكتب <b>{rem}</b> رسائل نصيّة نظيفة أولاً.")
                return

    async def _enforce_nsfw(reason_key: str, score: float, sender_role: str = "member") -> None:
        if sender_role == "creator":
            return
        try:
            await message.delete()
        except TelegramAPIError:
            pass
        get_db().record_daily_event(chat_id, "deleted")
        _lg = get_group_lang(chat_id)
        _reason_lbl = {
            "domain": "رابط إباحي",
            "keyword": "كلمة إباحية",
            "sticker": "ملصق إباحي",
            "forward": "تحويل من قناة مخالفة",
            "filename": "اسم ملف إباحي",
            "bait_button": "إعلان إباحي / قنوات +18",
            "image_explicit": f"صورة إباحية ({int(score * 100)}%)",
            "image_erotica": f"صورة مخالفة ({int(score * 100)}%)",
            "image_suggestive": f"صورة غير لائقة ({int(score * 100)}%)",
        }.get(reason_key, "محتوى إباحي")
        if sender_role == "administrator":
            owner_id, owner_name = await _get_chat_owner_info(bot, chat_id)
            chat_title = safe_name(message.chat.title or "المجموعة")
            uname = f" (@{user.username})" if user.username else ""
            adm_link = f'<a href="tg://user?id={user.id}">{safe_name(user.full_name)}</a>'
            _sk = (chat_id, user.id)
            _ADMIN_NSFW_STRIKES[_sk] = _ADMIN_NSFW_STRIKES.get(_sk, 0) + 1
            _strikes = _ADMIN_NSFW_STRIKES[_sk]
            _strike_note = f"\n{ce('warn')} <b>تحذير:</b> مخالفة متكررة — يُنصح بسحب الإشراف." if _strikes >= 2 else ""
            report_txt = (
                f"{ce('warn')} <b>بلاغ مخالفة مشرف (anti_nsfw)</b>\n\n"
                f"{ce('shield')} المجموعة: <b>{chat_title}</b> (<code>{chat_id}</code>)\n"
                f"{ce('user')} المشرف: {adm_link}{uname} (<code>{user.id}</code>)\n"
                f"{ce('blocked')} السبب: <b>{_reason_lbl}</b>\n"
                f"{ce('clock')} عدد المخالفات: <b>{_strikes}</b>\n"
                f"{ce('check')} الإجراء: تم حذف الرسالة تلقائياً.{_strike_note}"
            )
            _rpt_kb = InlineKeyboardMarkup(inline_keyboard=[[
                btn("سحب الإشراف", style="danger", callback_data=f"demote_adm:{chat_id}:{user.id}", emoji_id=ce_id("ban")),
                btn("تجاهل", style="primary", callback_data="dismiss_rpt", emoji_id=ce_id("check")),
            ]])
            dm_sent = False
            if owner_id and owner_id != user.id:
                try:
                    await bot.send_message(owner_id, report_txt, parse_mode="HTML", reply_markup=_rpt_kb)
                    dm_sent = True
                except TelegramAPIError as dm_err:
                    logger.warning("Owner DM report failed for %s: %s", owner_id, dm_err)
            if not dm_sent and owner_id:
                owner_tag = f'<a href="tg://user?id={owner_id}">{owner_name}</a>'
                try:
                    await safe_answer(
                        message,
                        f"{ce('warn')} تم حذف محتوى مخالف من المشرف {adm_link} ({_reason_lbl}). تنبيه للمالك: {owner_tag}",
                    )
                except TelegramAPIError:
                    pass
            await send_log_to_channel(bot, chat_id, f"{ce('warn')} بلاغ مشرف — حذف {_reason_lbl}: {safe_name(user.full_name)} (<code>{user.id}</code>)")
            return
        get_db().record_daily_event(chat_id, "warnings")
        warns = get_db().add_warning(chat_id, user.id)
        if cfg.nsfw_strict or (is_prom and warns >= MAX_LINK_WARNINGS):
            await punish_spammer(bot, message, user.id, f"محتوى إباحي ({_reason_lbl})")
        else:
            if _lg == "en":
                await safe_answer(message, f"{ce('blocked')} Warning <b>{warns}/{MAX_LINK_WARNINGS}</b> for <b>{safe_name(user.full_name)}</b>: NSFW content is blocked.")
            elif _lg == "pt":
                await safe_answer(message, f"{ce('blocked')} Aviso <b>{warns}/{MAX_LINK_WARNINGS}</b> para <b>{safe_name(user.full_name)}</b>: conteúdo NSFW proibido.")
            else:
                await safe_answer(message, f"{ce('blocked')} تحذير <b>{warns}/{MAX_LINK_WARNINGS}</b> لـ <b>{safe_name(user.full_name)}</b>: ممنوع المحتوى الإباحي ({_reason_lbl}).")
        await send_log_to_channel(bot, chat_id, f"{ce('blocked')} حذف محتوى إباحي ({_reason_lbl}): {safe_name(user.full_name)} (<code>{user.id}</code>)")

    if cfg.anti_nsfw and not is_wl and user.id not in (DEV_ID, ASSISTANT_ID):
        nsfw_reason = is_nsfw_message(message, raw_text)
        if nsfw_reason:
            s_role = await _get_sender_role(bot, chat_id, user.id)
            if s_role != "creator":
                await _enforce_nsfw(nsfw_reason, 0.0, s_role)
                return
        if not nsfw_reason and raw_text and "t.me/" in raw_text.lower():
            _tme_slugs = re.findall(r"(?:https?://)?t\.me/([A-Za-z0-9_]{5,32})(?![A-Za-z0-9_/])", raw_text, re.IGNORECASE)
            if _tme_slugs:
                async def _bg_tme_scan() -> None:
                    s_role = await _get_sender_role(bot, chat_id, user.id)
                    if s_role == "creator":
                        return
                    for _sl in _tme_slugs[:2]:
                        if _sl.lower() in {"suraakibot", "spambot", "vkmusictopbot"}:
                            continue
                        _meta = await assistant_inspect_tme_chat(_sl)
                        if _meta and (NSFW_DOMAIN_PATTERN.search(_meta) or NSFW_KEYWORD_PATTERN.search(_meta) or "+18" in _meta or "18+" in _meta):
                            await _enforce_nsfw("forward", 0.0, s_role)
                            return
                asyncio.create_task(_bg_tme_scan())
        if not nsfw_reason and (OPENAI_API_KEY or NSFW_API_URL or (SIGHTENGINE_USER and SIGHTENGINE_SECRET)) and _extract_scannable_media(message):
            async def _bg_scan() -> None:
                s_role, (r_key, r_score) = await asyncio.gather(
                    _get_sender_role(bot, chat_id, user.id),
                    scan_image_nsfw_api(bot, message),
                )
                if s_role == "creator":
                    return
                if r_key:
                    await _enforce_nsfw(r_key, r_score, s_role)
            asyncio.create_task(_bg_scan())

    if not is_wl and not is_prom:
        if cfg.block_short_links and has_short_link(raw_text) and not await is_group_admin(bot, chat_id, user.id):
            try:
                await message.delete()
            except TelegramAPIError:
                pass
            get_db().record_daily_event(chat_id, "deleted")
            await safe_answer(message, f"{ce('link')} <b>{safe_name(user.full_name)}</b>: الروابط المختصرة ممنوعة.")
        return
    if not is_prom:
        return
    if is_wl:
        get_db().increment_msg_count(chat_id, user.id)
        return
    if cfg.lock_mode:
        try:
            await message.delete()
        except TelegramAPIError:
            pass
        get_db().record_daily_event(chat_id, "deleted")
        return
    if cfg.block_forwards and is_forwarded_message(message):
        try:
            await message.delete()
        except TelegramAPIError:
            pass
        get_db().record_daily_event(chat_id, "deleted")
        get_db().record_daily_event(chat_id, "warnings")
        warns = get_db().add_warning(chat_id, user.id)
        if warns >= MAX_LINK_WARNINGS:
            await punish_spammer(bot, message, user.id, "تكرار إعادة التوجيه")
        else:
            await safe_answer(message, f"{ce('warn')} تحذير <b>{warns}/{MAX_LINK_WARNINGS}</b> لـ <b>{safe_name(user.full_name)}</b>: التحويل ممنوع.")
        return
    if (cfg.anti_link and analyze_suspicious_link(raw_text)) or (cfg.block_short_links and has_short_link(raw_text)):
        await punish_spammer(bot, message, user.id, "رابط تصيّد أو اختصار مشبوه")
        return
    bad_word = find_banned_word(raw_text, get_db().list_banned_words(chat_id))
    if bad_word:
        try:
            await message.delete()
        except TelegramAPIError:
            pass
        get_db().record_daily_event(chat_id, "deleted", word=bad_word)
        get_db().record_daily_event(chat_id, "warnings")
        warns = get_db().add_warning(chat_id, user.id)
        if warns >= MAX_LINK_WARNINGS:
            await punish_spammer(bot, message, user.id, f"كلمة ممنوعة: {bad_word}")
        else:
            await safe_answer(message, f"{ce('warn')} تحذير <b>{warns}/{MAX_LINK_WARNINGS}</b> لـ <b>{safe_name(user.full_name)}</b>: كلمة ممنوعة.")
        return
    if cfg.anti_link and has_disallowed_link(message):
        try:
            await message.delete()
        except TelegramAPIError:
            pass
        get_db().record_daily_event(chat_id, "deleted")
        get_db().record_daily_event(chat_id, "warnings")
        warns = get_db().add_warning(chat_id, user.id)
        if warns >= MAX_LINK_WARNINGS:
            await punish_spammer(bot, message, user.id, "تكرار روابط ممنوعة")
        else:
            await safe_answer(message, f"{ce('warn')} تحذير <b>{warns}/{MAX_LINK_WARNINGS}</b> لـ <b>{safe_name(user.full_name)}</b>: الروابط ممنوعة.")
        return
    if cfg.anti_flood:
        now = time.monotonic()
        dq = flood_tracker[(chat_id, user.id)]
        dq.append(now)
        while dq and now - dq[0] > cfg.window_sec:
            dq.popleft()
        if len(dq) >= cfg.max_msgs:
            dq.clear()
            await punish_spammer(bot, message, user.id, "تكرار رسائل (سبام)")
            return

    msg_count, warns = get_db().increment_msg_count(chat_id, user.id)
    if cfg.trust_target > 0 and warns == 0 and msg_count >= cfg.trust_target:
        if await demote_from_title(bot, chat_id, user.id, reason=f"ثقة تلقائية ({msg_count} رسالة نظيفة)"):
            await safe_answer(message, f"{ce('vip')} مبروك <b>{safe_name(user.full_name)}</b>! وصلت إلى <b>{msg_count}</b> رسالة نظيفة وتمت إزالة لقب <b>«{CUSTOM_TITLE}»</b>.")
            await send_log_to_channel(bot, chat_id, f"{ce('star')} إزالة لقب تلقائية (ثقة): {safe_name(user.full_name)} (<code>{user.id}</code>) بعد {msg_count} رسالة.")


# ---------------------------------------------------------------------------
# المهام الخلفية وإعداد البروفايل التلقائي
# ---------------------------------------------------------------------------

async def expire_watcher_loop(bot: Bot) -> None:
    while True:
        try:
            await asyncio.sleep(60)
            for row in get_db().get_expired_promotions(int(time.time())):
                cid, uid = int(row["chat_id"]), int(row["user_id"])
                if await demote_from_title(bot, cid, uid, reason="انتهاء المدة المؤقتة"):
                    await safe_send(bot, uid, f"{ce('clock')} انتهت مدة لقب «{CUSTOM_TITLE}» المؤقت.")
        except asyncio.CancelledError:
            break
        except Exception as err:
            logger.warning("Expire watcher error: %s", err)


async def daily_report_loop(bot: Bot) -> None:
    while True:
        try:
            await asyncio.sleep(60)
            now_utc = datetime.now(timezone.utc)
            if now_utc.hour == 0 and now_utc.minute < 5:
                continue
            yesterday = (now_utc - timedelta(days=1)).strftime("%Y-%m-%d")
            for row in get_db().get_groups_for_daily_report(yesterday):
                cid, log_cid = int(row["chat_id"]), int(row["log_chat_id"])
                if await safe_send(bot, log_cid, format_daily_report(cid, yesterday)):
                    get_db().update_group_flag(cid, "last_report_day", yesterday)
        except asyncio.CancelledError:
            break
        except Exception as err:
            logger.warning("Daily report error: %s", err)


async def setup_bot_profile(bot: Bot, token: str) -> None:
    if not AUTO_SETUP_PROFILE:
        return
    try:
        await bot.set_my_name(name=BOT_NAME[:64])
    except TelegramAPIError as err:
        logger.warning("set_my_name failed: %s", err)
    try:
        await bot.set_my_short_description(short_description=BOT_SHORT_DESC[:120])
    except TelegramAPIError as err:
        logger.warning("set_my_short_description failed: %s", err)
    try:
        await bot.set_my_description(description=BOT_DESC[:512])
    except TelegramAPIError as err:
        logger.warning("set_my_description failed: %s", err)
    if BANNER_PATH.exists() and token:
        try:
            form = aiohttp.FormData()
            form.add_field("photo", json.dumps({"type": "static", "photo": "attach://profile_photo"}))
            form.add_field("profile_photo", BANNER_PATH.read_bytes(), filename=BANNER_PATH.name, content_type="image/jpeg")
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
                async with session.post(f"https://api.telegram.org/bot{token}/setMyProfilePhoto", data=form) as resp:
                    body = await resp.json(content_type=None)
                    logger.info("setMyProfilePhoto ok=%s %s", body.get("ok"), body.get("description", ""))
        except Exception as err:
            logger.warning("setMyProfilePhoto error: %s", err)


async def setup_bot_commands(bot: Bot) -> None:
    try:
        await bot.set_my_commands([
            BotCommand(command="start", description="القائمة الرئيسية"),
            BotCommand(command="music", description="أوامر الميوزك والشازام والمكالمة"),
            BotCommand(command="ai", description="مساعد الذكاء الاصطناعي الأمني"),
            BotCommand(command="backup", description="نسخة احتياطية لإعدادات مجموعاتك"),
            BotCommand(command="restore", description="استعادة نسخة احتياطية"),
            BotCommand(command="help", description="عرض الأوامر"),
            BotCommand(command="cancel", description="إلغاء العملية الحالية"),
        ], scope=BotCommandScopeAllPrivateChats())
        await bot.set_my_commands([
            BotCommand(command="panel", description="لوحة تحكم المشرفين"),
            BotCommand(command="music", description="أوامر الميوزك والشازام والمكالمة"),
            BotCommand(command="addword", description="إضافة كلمة ممنوعة"),
            BotCommand(command="delword", description="حذف كلمة ممنوعة"),
            BotCommand(command="words", description="عرض الكلمات الممنوعة"),
            BotCommand(command="wl", description="إضافة للقائمة البيضاء"),
            BotCommand(command="unwl", description="إزالة من القائمة البيضاء"),
            BotCommand(command="wllist", description="عرض القائمة البيضاء"),
            BotCommand(command="setlog", description="تحديد قناة السجل"),
            BotCommand(command="report", description="تقرير اليوم"),
            BotCommand(command="setwelcome", description="تعديل الترحيب"),
            BotCommand(command="backup", description="إرسال نسخة احتياطية للخاص"),
        ], scope=BotCommandScopeAllGroupChats())
    except TelegramAPIError as err:
        logger.warning("Could not register commands: %s", err)

async def on_global_error(event: ErrorEvent) -> None:
    logger.exception("Unhandled error while handling update: %s", event.exception)


async def cmd_syncnow(message: Message, bot: Bot) -> None:
    if not message.from_user or message.from_user.id != DEV_ID:
        return
    from cloud_sync import get_backup_chat_id, push_to_cloud
    if not get_backup_chat_id():
        await safe_answer(message, f"{ce('warn')} أضف <code>BACKUP_CHAT_ID</code> في متغيرات البيئة أولاً.")
        return
    ok = await push_to_cloud(bot, DB_PATH, force=True)
    if ok:
        await safe_answer(message, f"{ce('free_solid')} تم رفع وحفظ نسخة كاملة (البيانات + الكوكيز) وتثبيتها في القناة.")
    else:
        await safe_answer(message, f"{ce('scam_badge')} تعذّر الرفع — تأكد أن البوت مشرف في القناة الخاصة.")


async def main() -> None:
    global db
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN environment variable is missing.")
    from cloud_sync import cloud_sync_loop, push_to_cloud, restore_from_cloud
    bot = Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await restore_from_cloud(bot, DB_PATH)
    db = Database(DB_PATH)
    dp = Dispatcher()
    from music_bot import music_router
    from vc_player import bridge_relay_router, start_vc_client, stop_vc_client, vc_router
    dp.include_router(bridge_relay_router)
    dp.include_router(music_router)
    dp.include_router(vc_router)
    dp.include_router(router)

    await setup_bot_commands(bot)
    watcher = asyncio.create_task(expire_watcher_loop(bot))
    reporter = asyncio.create_task(daily_report_loop(bot))
    sync_task = asyncio.create_task(cloud_sync_loop(bot, DB_PATH))

    logger.info("Starting %s v111 (style=%s, icon=%s, custom_emoji=%s)", BOT_NAME, _SUPPORTS_BUTTON_STYLE, _SUPPORTS_BUTTON_ICON, USE_CUSTOM_EMOJI)
    try:
        await start_vc_client()
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        watcher.cancel()
        reporter.cancel()
        sync_task.cancel()
        try:
            await push_to_cloud(bot, DB_PATH, force=False)
        except Exception:
            pass
        db.close()
        await stop_vc_client()
        await bot.session.close()




# ===== v129: One-tap buttons, Night Mode, Smart User Card, Edited Message Guard =====

@router.callback_query(F.data.startswith("unres:"))
async def cb_quick_unrestrict(cb: CallbackQuery, bot: Bot) -> None:
    if not cb.from_user or not cb.data:
        return
    parts = cb.data.split(":")
    if len(parts) != 3:
        await cb.answer()
        return
    try:
        cid, uid = int(parts[1]), int(parts[2])
    except ValueError:
        await cb.answer()
        return
    if cb.from_user.id != DEV_ID and not await is_group_admin(bot, cid, cb.from_user.id):
        await cb.answer("للمشرفين فقط.", show_alert=True)
        return
    try:
        await bot.restrict_chat_member(
            chat_id=cid,
            user_id=uid,
            permissions=ChatPermissions(
                can_send_messages=True, can_send_audios=True, can_send_documents=True,
                can_send_photos=True, can_send_videos=True, can_send_video_notes=True,
                can_send_voice_notes=True, can_send_polls=True, can_send_other_messages=True,
                can_add_web_page_previews=True, can_invite_users=True,
            ),
        )
        get_db().reset_warnings(cid, uid)
        await cb.answer("تم رفع القيود بنجاح.", show_alert=False)
        if cb.message:
            try:
                await cb.message.edit_text(
                    f"{ce('check')} <b>تم رفع القيود عن:</b> <code>{uid}</code> (بواسطة {safe_name(cb.from_user.full_name)})",
                    parse_mode="HTML",
                )
                _schedule_delete(cb.message, 20.0)
            except TelegramAPIError:
                pass
    except TelegramAPIError as err:
        await cb.answer(f"تعذّر رفع القيود: {err.message[:60]}", show_alert=True)


@router.callback_query(F.data.startswith("demote_adm:"))
async def cb_demote_admin_from_report(cb: CallbackQuery, bot: Bot) -> None:
    if not cb.from_user or not cb.data:
        return
    parts = cb.data.split(":")
    if len(parts) != 3:
        await cb.answer()
        return
    try:
        cid, uid = int(parts[1]), int(parts[2])
    except ValueError:
        await cb.answer()
        return
    own_id, _ = await _get_chat_owner_info(bot, cid)
    if cb.from_user.id not in (DEV_ID, own_id):
        await cb.answer("هذا الزر لمالك المجموعة فقط.", show_alert=True)
        return
    try:
        await bot.promote_chat_member(
            chat_id=cid, user_id=uid,
            is_anonymous=False, can_manage_chat=False, can_delete_messages=False,
            can_manage_video_chats=False, can_restrict_members=False, can_promote_members=False,
            can_change_info=False, can_invite_users=False, can_pin_messages=False,
            can_post_stories=False, can_edit_stories=False, can_delete_stories=False,
            can_manage_topics=False,
        )
        _ADMIN_NSFW_STRIKES.pop((cid, uid), None)
        await cb.answer("تم سحب الإشراف بنجاح.", show_alert=True)
        if cb.message:
            try:
                await cb.message.edit_text(
                    (cb.message.html_text or "") + f"\n{ce('ban')} <b>تم سحب الإشراف من <code>{uid}</code>.</b>",
                    parse_mode="HTML",
                )
            except TelegramAPIError:
                pass
    except TelegramAPIError as err:
        await cb.answer(f"تعذّر سحب الإشراف (تأكد إن البوت رفعه): {err.message[:70]}", show_alert=True)


@router.callback_query(F.data == "dismiss_rpt")
async def cb_dismiss_report(cb: CallbackQuery) -> None:
    await cb.answer("تم التجاهل.")
    if cb.message:
        try:
            await cb.message.edit_reply_markup(reply_markup=None)
        except TelegramAPIError:
            pass


@router.message(Command("night"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_night_mode(message: Message, bot: Bot) -> None:
    if not message.from_user or (message.from_user.id != DEV_ID and not await is_group_admin(bot, message.chat.id, message.from_user.id)):
        return
    cid = message.chat.id
    if cid in _NIGHT_MODE_CHATS:
        _NIGHT_MODE_CHATS.discard(cid)
        m = await safe_answer(message, f"{ce('check')} <b>تم إيقاف الوضع الليلي</b> — الصور والروابط مسموحة الآن.")
    else:
        _NIGHT_MODE_CHATS.add(cid)
        m = await safe_answer(message, f"{ce('clock')} <b>تم تفعيل الوضع الليلي</b> — الرسائل النصّية فقط مسموحة الآن.")
    _schedule_delete(m, 25.0)


@router.message(Command("info"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_user_info_card(message: Message, bot: Bot) -> None:
    if not message.from_user:
        return
    cid = message.chat.id
    target_user = message.reply_to_message.from_user if (message.reply_to_message and message.reply_to_message.from_user) else message.from_user
    uid = target_user.id
    role = await _get_sender_role(bot, cid, uid)
    role_lbl = {"creator": "مالك المجموعة", "administrator": "مشرف"}.get(role, "عضو")
    msgs = get_db().get_member_msg_count(cid, uid)
    wl = get_db().is_whitelisted(cid, uid)
    trust = "موثوق (مستثنى)" if (wl or role in ("creator", "administrator")) else ("عضو نشيط" if msgs >= 10 else "جديد / تحت المراقبة")
    uname = f"@{target_user.username}" if target_user.username else "لا يوجد"
    card = (
        f"{ce('shield')} <b>بطاقة العضو</b>\n"
        f"━━━━━━━━━━━━\n"
        f"{ce('user')} <b>الاسم:</b> {safe_name(target_user.full_name)}\n"
        f"{ce('doc')} <b>المعرّف:</b> <code>{uid}</code> | {uname}\n"
        f"{ce('gear')} <b>الرتبة:</b> {role_lbl}\n"
        f"{ce('check')} <b>الرسائل المسجّلة:</b> <code>{msgs}</code>\n"
        f"{ce('shield')} <b>الحالة:</b> <b>{trust}</b>"
    )
    m = await safe_answer(message, card)
    _schedule_delete(m, 35.0)


@router.edited_message(F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def on_edited_group_message(message: Message, bot: Bot) -> None:
    if not message.from_user or message.from_user.is_bot:
        return
    cid = message.chat.id
    uid = message.from_user.id
    if uid in (DEV_ID, ASSISTANT_ID) or get_db().is_whitelisted(cid, uid):
        return
    cfg = get_db().get_group(cid)
    if not cfg.anti_nsfw:
        return
    raw_text = message.text or message.caption or ""
    if not raw_text:
        return
    reason = is_nsfw_message(message, raw_text)
    if not reason:
        return
    role = await _get_sender_role(bot, cid, uid)
    if role == "creator":
        return
    try:
        await message.delete()
    except TelegramAPIError:
        pass
    get_db().record_daily_event(cid, "deleted")
    if role == "administrator":
        own_id, _ = await _get_chat_owner_info(bot, cid)
        if own_id and own_id != uid:
            try:
                await bot.send_message(
                    own_id,
                    f"{ce('warn')} <b>بلاغ تعديل رسالة مخالفة (مشرف)</b>\n"
                    f"المجموعة: <b>{safe_name(message.chat.title or 'المجموعة')}</b>\n"
                    f"المشرف: {safe_name(message.from_user.full_name)} (<code>{uid}</code>)\n"
                    f"تم حذف الرسالة المعدّلة تلقائياً.",
                    parse_mode="HTML",
                )
            except TelegramAPIError:
                pass
    elif cfg.nsfw_strict:
        await punish_spammer(bot, message, uid, "تعديل رسالة إلى محتوى إباحي")



# ===== v130: Rain / مسلم Style Arabic Command Hub, Live Locks & Interactive Grids =====

_NUM_CIRCLES = ("❶", "❷", "❸", "❹", "❺", "❻")

def _cmds_home_text(user_name: str) -> str:
    return (
        f"<blockquote>{safe_name(user_name)} — الأوامر</blockquote>\n"
        f"- أهلاً بك عزيزي في قائمة الأوامر :\n"
        f"━━━━━━━━━━━━━━\n"
        f"◄ ❶ : أوامر الأدمنية\n"
        f"◄ ❷ : أوامر الإعدادات\n"
        f"◄ ❸ : أوامر القفل - الفتح\n"
        f"◄ ❹ : أوامر المطوّر\n"
        f"◄ ❺ : أوامر الموسيقى والصوت\n"
        f"◄ ❻ : الأوامر الخدمية\n"
        f"━━━━━━━━━━━━━━"
    )

def _cmds_page_text(page: int, user_name: str, is_dev: bool) -> str:
    hdr = f"<blockquote>{safe_name(user_name)} — الأوامر</blockquote>\n"
    if page == 1:
        return (
            hdr
            + "• أهلاً بك في قائمة <b>أوامر الأدمنية</b>\n━━━━━━━━━━━━━━\n"
            + "- أوامر الطرد والحظر والتقييد :\n"
            + "• حظر (بالرد أو بالآيدي)\n• الغاء الحظر\n• طرد\n• كتم\n• الغاء الكتم\n• تقييد\n• فك التقييد / رفع القيود\n"
            + "━━━━━━━━━━━━━━\n"
            + "- أوامر المسح :\n"
            + "• مسح (بالرد على الرسالة)\n• مسح + عدد (مثال: مسح 10)"
        )
    if page == 2:
        return (
            hdr
            + "• أهلاً بك في قائمة <b>أوامر الإعدادات</b>\n━━━━━━━━━━━━━━\n"
            + "• الرابط\n• الادمنية\n• المجموعة\n• الحماية\n• الاعدادات\n• التقرير\n"
            + "━━━━━━━━━━━━━━\n"
            + "• /panel — لوحة التحكم الكاملة\n• /lang — تغيير اللغة (AR/EN/PT)"
        )
    if page == 3:
        return (
            hdr
            + "• قائمة <b>القفل والفتح / التفعيل والتعطيل</b>\n━━━━━━━━━━━━━━\n"
            + "• قفل - فتح <b>الصور</b>\n• قفل - فتح <b>الفيديو</b>\n• قفل - فتح <b>المتحركة</b>\n"
            + "• قفل - فتح <b>الملصقات</b>\n• قفل - فتح <b>الروابط</b>\n• قفل - فتح <b>الاباحي</b>\n"
            + "• قفل - فتح <b>الليلي</b>\n• قفل - فتح <b>الدردشة</b>\n• قفل - فتح <b>الكل</b>\n"
            + "━━━━━━━━━━━━━━\n"
            + "• تفعيل - تعطيل <b>الاباحي</b>\n• تفعيل - تعطيل <b>الترحيب</b>\n"
            + "• تفعيل - تعطيل <b>التشديد</b>\n• تفعيل - تعطيل <b>قفل الجدد</b>\n"
            + "• تفعيل - تعطيل <b>الروابط المختصرة</b>"
        )
    if page == 4:
        if not is_dev:
            return (
                hdr
                + "⇜ أوامر ما تستفيد منها تخص المطوّر فقط\n"
                + "⇜ لا تصير فضولي وقفّلها"
            )
        return (
            hdr
            + "• قائمة <b>أوامر المطوّر</b>\n━━━━━━━━━━━━━━\n"
            + "• /nsfwstatus — حالة OpenAI + Sightengine + Render\n"
            + "• /stats — إحصائيات عامة للمجموعات\n"
            + "• /clearcache — تفريغ كاش فحص الصور فوراً\n"
            + "• /backup — نسخة احتياطية فورية\n"
            + "• /dev — بطاقة المطوّر"
        )
    if page == 5:
        return (
            hdr
            + "• قائمة <b>الموسيقى والصوت</b>\n━━━━━━━━━━━━━━\n"
            + "• اوامر ميوزك — فتح لوحة SURAAKI AUDIO\n• تشغيل / بحث + اسم الأغنية\n"
            + "• ايقاف / تخطي / استئناف\n"
            + "• تحميل رابط (يوتيوب / تيك توك / انستغرام)\n"
            + "• تعرف / Shazam بالرد على صوت أو فيديو"
        )
    return (
        hdr
        + "• قائمة <b>الأوامر الخدمية</b>\n━━━━━━━━━━━━━━\n"
        + "• معلوماتي / الايدي / كشف\n• زخرف + اسمك\n• اذكار / اقتباسات / شعر\n• العمر + سنة الميلاد\n• نسبه الحب / تحبه (بالرد)\n• /info — بطاقة العضو المزخرفة\n"
        + "• حماية من الغارات (Anti-Raid) — تلقائية\n• مراقبة الرسائل المعدّلة — تلقائية"
    )

def _build_cmds_kb(active: int = 0) -> InlineKeyboardMarkup:
    def _lbl(n: int) -> str:
        return f"({_NUM_CIRCLES[n-1]})" if active == n else _NUM_CIRCLES[n-1]
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            btn(_lbl(1), style="primary" if active != 1 else "danger", callback_data="rcmd:1"),
            btn(_lbl(2), style="primary" if active != 2 else "danger", callback_data="rcmd:2"),
            btn(_lbl(3), style="primary" if active != 3 else "danger", callback_data="rcmd:3"),
        ],
        [
            btn(_lbl(4), style="primary" if active != 4 else "danger", callback_data="rcmd:4"),
            btn(_lbl(5), style="primary" if active != 5 else "danger", callback_data="rcmd:5"),
            btn(_lbl(6), style="primary" if active != 6 else "danger", callback_data="rcmd:6"),
        ],
        [
            btn("القفل والفتح", style="success", callback_data="rcmd:locks"),
            btn("التفعيل والتعطيل", style="success", callback_data="rcmd:toggles"),
        ],
        [
            btn("إخفاء الأوامر", style="danger", callback_data="rcmd:hide"),
        ],
    ])

_LOCK_PAGES: list[list[tuple[str, str]]] = [
    [
        ("الروابط", "links"),
        ("المتحركة", "gifs"),
        ("الملفات", "docs"),
        ("الفيديو", "videos"),
        ("الصور", "photos"),
        ("المعرفات", "usernames"),
        ("البوتات", "bots"),
        ("الإباحي", "nsfw"),
    ],
    [
        ("التوجيه", "forward"),
        ("الصوت", "voice"),
        ("الملصقات", "stickers"),
        ("الجهات", "contacts"),
        ("بصمة فيديو", "videonote"),
        ("التعديل", "edits"),
        ("الليلي", "night"),
        ("التكرار", "flood"),
    ],
]

def _is_lock_active(chat_id: int, key: str) -> bool:
    if key == "nsfw":
        return bool(get_db().get_group(chat_id).anti_nsfw)
    if key == "night":
        return chat_id in _NIGHT_MODE_CHATS
    return key in _CHAT_LOCKS.get(chat_id, set())

def _build_locks_kb(chat_id: int, page: int = 0) -> InlineKeyboardMarkup:
    page = max(0, min(page, len(_LOCK_PAGES) - 1))
    rows: list[list[InlineKeyboardButton]] = []
    for label, key in _LOCK_PAGES[page]:
        locked = _is_lock_active(chat_id, key)
        # Rain/مسلم exact style: left = نعم(blue)/لا(red), right = name(green)
        rows.append([
            btn("نعم" if locked else "لا", style="primary" if locked else "danger", callback_data=f"rlk:{key}:{page}"),
            btn(f"{label} ⇜", style="success", callback_data=f"rlk:{key}:{page}"),
        ])
    if page == 0:
        rows.append([btn("التالي", style="primary", callback_data="rcmd:locks:1")])
    else:
        rows.append([btn("السابق", style="primary", callback_data="rcmd:locks:0")])
    rows.append([btn("القائمة الرئيسية", style="primary", callback_data="rcmd:home")])
    rows.append([btn("إخفاء الأمر", style="danger", callback_data="rcmd:hide")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def _build_toggles_kb(chat_id: int) -> InlineKeyboardMarkup:
    items = [
        ("الإباحي", "anti_nsfw"),
        ("التشديد", "nsfw_strict"),
        ("الترحيب", "welcome_enabled"),
        ("قفل الجدد", "new_member_media_lock"),
        ("الروابط المختصرة", "block_short_links"),
    ]
    rows: list[list[InlineKeyboardButton]] = []
    for label, key in items:
        # Rain/مسلم exact style: left = تعطيل (red), right = تفعيل (blue)
        rows.append([
            btn(f"تعطيل {label}", style="danger", callback_data=f"rtg:{key}:0"),
            btn(f"تفعيل {label}", style="primary", callback_data=f"rtg:{key}:1"),
        ])
    rows.append([btn("القائمة الرئيسية", style="primary", callback_data="rcmd:home")])
    rows.append([btn("إخفاء الأمر", style="danger", callback_data="rcmd:hide")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

@router.callback_query(F.data.startswith("rcmd:"))
async def cb_rain_cmds(cb: CallbackQuery) -> None:
    if not cb.message or not cb.from_user or not cb.data:
        return
    act = cb.data.split(":", 1)[1]
    cid = cb.message.chat.id
    if act == "hide":
        await cb.answer("تم الإخفاء.")
        try:
            await cb.message.delete()
        except TelegramAPIError:
            pass
        return
    if act == "home":
        txt = _cmds_home_text(cb.from_user.full_name)
        kb = _build_cmds_kb(0)
    elif act == "locks" or act.startswith("locks:"):
        pg = int(act.split(":", 1)[1]) if ":" in act else 0
        txt = (
            f"<blockquote>{safe_name(cb.from_user.full_name)} — الأوامر</blockquote>\n"
            f"⇜ إعدادات المجموعة\n"
            f"⇜ علامة الـ(<b>نعم</b>) تعني مقفول\n"
            f"⇜ علامة الـ(<b>لا</b>) تعني مفتوح"
        )
        kb = _build_locks_kb(cid, pg)
    elif act == "toggles":
        txt = f"<blockquote>{safe_name(cb.from_user.full_name)} — التفعيل والتعطيل</blockquote>\nاضغط لتفعيل أو تعطيل أي نظام حماية:"
        kb = _build_toggles_kb(cid)
    else:
        try:
            pg = int(act)
        except ValueError:
            pg = 1
        txt = _cmds_page_text(pg, cb.from_user.full_name, cb.from_user.id == DEV_ID)
        kb = _build_cmds_kb(pg)
    try:
        await cb.message.edit_text(txt, parse_mode="HTML", reply_markup=kb)
    except TelegramAPIError:
        pass
    await cb.answer()

@router.callback_query(F.data.startswith("rlk:"))
async def cb_rain_lock_toggle(cb: CallbackQuery, bot: Bot) -> None:
    if not cb.message or not cb.from_user or not cb.data:
        return
    cid = cb.message.chat.id
    if cb.from_user.id != DEV_ID and not await is_group_admin(bot, cid, cb.from_user.id):
        await cb.answer("للمشرفين فقط.", show_alert=True)
        return
    parts = cb.data.split(":")
    key = parts[1] if len(parts) >= 2 else ""
    pg = int(parts[2]) if len(parts) >= 3 and parts[2].isdigit() else 0
    if key == "nsfw":
        cfg = get_db().get_group(cid)
        get_db().update_group_flag(cid, "anti_nsfw", 0 if cfg.anti_nsfw else 1)
    elif key == "night":
        if cid in _NIGHT_MODE_CHATS:
            _NIGHT_MODE_CHATS.discard(cid)
        else:
            _NIGHT_MODE_CHATS.add(cid)
    else:
        lk = _CHAT_LOCKS.setdefault(cid, set())
        if key in lk:
            lk.discard(key)
        else:
            lk.add(key)
    try:
        await cb.message.edit_reply_markup(reply_markup=_build_locks_kb(cid, pg))
    except TelegramAPIError:
        pass
    await cb.answer("تم التحديث.")

@router.callback_query(F.data.startswith("rtg:"))
async def cb_rain_flag_toggle(cb: CallbackQuery, bot: Bot) -> None:
    if not cb.message or not cb.from_user or not cb.data:
        return
    cid = cb.message.chat.id
    if cb.from_user.id != DEV_ID and not await is_group_admin(bot, cid, cb.from_user.id):
        await cb.answer("للمشرفين فقط.", show_alert=True)
        return
    parts = cb.data.split(":")
    key = parts[1] if len(parts) >= 2 else ""
    if key not in {"anti_nsfw", "nsfw_strict", "welcome_enabled", "new_member_media_lock", "block_short_links"}:
        await cb.answer()
        return
    if len(parts) >= 3 and parts[2] in ("0", "1"):
        new_val = int(parts[2])
    else:
        cfg = get_db().get_group(cid)
        new_val = 0 if getattr(cfg, key, 0) else 1
    get_db().update_group_flag(cid, key, new_val)
    await cb.answer("تم التفعيل." if new_val else "تم التعطيل.")

@router.message(Command("cmds"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_rain_cmds(message: Message) -> None:
    if not message.from_user:
        return
    await message.answer(_cmds_home_text(message.from_user.full_name), parse_mode="HTML", reply_markup=_build_cmds_kb(0))

async def handle_arabic_hub_command(message: Message, bot: Bot, raw_text: str) -> bool:
    """Handles Rain/مسلم-style slashless Arabic group commands. Returns True if handled."""
    user = message.from_user
    if not user:
        return False
    cid = message.chat.id
    t = " ".join(raw_text.strip().split())
    norm = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")

    # 1. Command Hub (anyone can view, buttons protect admin actions)
    if norm in ("الاوامر", "اوامر"):
        await message.answer(_cmds_home_text(user.full_name), parse_mode="HTML", reply_markup=_build_cmds_kb(0))
        return True

    # 2. User self/reply info cards
    if norm in ("معلوماتي", "الايدي", "ايدي", "كشف"):
        target = message.reply_to_message.from_user if (message.reply_to_message and message.reply_to_message.from_user) else user
        uid = target.id
        role = await _get_sender_role(bot, cid, uid)
        role_lbl = {"creator": "مالك المجموعة", "administrator": "مشرف"}.get(role, "عضو")
        msgs = get_db().get_member_msg_count(cid, uid)
        uname = f"@{target.username}" if target.username else "لا يوجد"
        txt = (
            f"<blockquote>{safe_name(target.full_name)}</blockquote>\n"
            f"⇜ الآيدي ⇜ <code>{uid}</code>\n"
            f"⇜ اليوزر ⇜ {uname}\n"
            f"⇜ الرتبة ⇜ <b>{role_lbl}</b>\n"
            f"⇜ الرسائل ⇜ <code>{msgs}</code>"
        )
        m = await safe_answer(message, txt)
        _schedule_delete(m, 35.0)
        return True

    if norm == "التقرير":
        if user.id != DEV_ID and not await is_group_admin(bot, cid, user.id):
            return True
        await safe_answer(message, format_daily_report(cid, datetime.now(timezone.utc).strftime("%Y-%m-%d")))
        return True

    if norm == "المجموعه":
        try:
            cnt = await bot.get_chat_member_count(cid)
        except TelegramAPIError:
            cnt = 0
        lk = _CHAT_LOCKS.get(cid, set())
        cfg = get_db().get_group(cid)
        txt = (
            f"<blockquote>معلومات المجموعة</blockquote>\n"
            f"⇜ الاسم ⇜ <b>{safe_name(message.chat.title or 'المجموعة')}</b>\n"
            f"⇜ الآيدي ⇜ <code>{cid}</code>\n"
            f"⇜ الأعضاء ⇜ <code>{cnt}</code>\n"
            f"⇜ مضاد الإباحي ⇜ <b>{'مفعّل' if cfg.anti_nsfw else 'معطّل'}</b>\n"
            f"⇜ الأقفال النشطة ⇜ <code>{len(lk)}</code>"
        )
        m = await safe_answer(message, txt)
        _schedule_delete(m, 35.0)
        return True

    if norm in ("الادمنيه", "المشرفين"):
        try:
            adms = await bot.get_chat_administrators(cid)
            lines = []
            for a in adms:
                if a.user and not a.user.is_bot:
                    tag = "مالك" if a.status == "creator" else "مشرف"
                    lines.append(f"⇜ {safe_name(a.user.full_name)} — <b>{tag}</b>")
            txt = "<blockquote>قائمة الأدمنية</blockquote>\n" + ("\n".join(lines[:25]) or "لا يوجد")
        except TelegramAPIError:
            txt = f"{ce('warn')} تعذّر جلب قائمة الأدمنية."
        m = await safe_answer(message, txt)
        _schedule_delete(m, 35.0)
        return True

    if norm in ("الحمايه", "الاعدادات"):
        cfg = get_db().get_group(cid)
        lk = _CHAT_LOCKS.get(cid, set())
        txt = (
            f"<blockquote>حالة الحماية</blockquote>\n"
            f"⇜ مضاد الإباحي ⇜ <b>{'مفعّل' if cfg.anti_nsfw else 'معطّل'}</b>\n"
            f"⇜ التشديد الفوري ⇜ <b>{'مفعّل' if cfg.nsfw_strict else 'معطّل'}</b>\n"
            f"⇜ الترحيب ⇜ <b>{'مفعّل' if cfg.welcome_enabled else 'معطّل'}</b>\n"
            f"⇜ قفل ميديا الجدد ⇜ <b>{'مفعّل' if cfg.new_member_media_lock else 'معطّل'}</b>\n"
            f"⇜ الوضع الليلي ⇜ <b>{'مفعّل' if cid in _NIGHT_MODE_CHATS else 'معطّل'}</b>\n"
            f"⇜ الأقفال ⇜ <code>{', '.join(sorted(lk)) if lk else 'لا يوجد'}</code>"
        )
        m = await safe_answer(message, txt)
        _schedule_delete(m, 35.0)
        return True

    # Helper to check admin only for mutating commands
    async def _is_adm() -> bool:
        return user.id == DEV_ID or await is_group_admin(bot, cid, user.id)

    if norm == "الرابط":
        if not await _is_adm():
            return True
        try:
            lnk = await bot.export_chat_invite_link(cid)
            m = await safe_answer(message, f"⇜ رابط المجموعة :\n{lnk}")
            _schedule_delete(m, 45.0)
        except TelegramAPIError:
            await safe_answer(message, f"{ce('warn')} تأكد أن البوت يملك صلاحية دعوة المستخدمين.")
        return True

    # 3. Lock / Unlock commands
    lock_map = {
        "الصور": "photos", "صوره": "photos",
        "الفيديو": "videos", "فيديو": "videos",
        "المتحركه": "gifs", "متحركه": "gifs",
        "الملصقات": "stickers", "ملصقات": "stickers",
        "الروابط": "links", "روابط": "links",
    }
    if norm.startswith("قفل ") or norm.startswith("فتح "):
        if not await _is_adm():
            return True
        is_lock = norm.startswith("قفل ")
        target_word = norm.split(" ", 1)[1].strip()
        if target_word in ("الاباحي", "اباحي"):
            get_db().update_group_flag(cid, "anti_nsfw", 1 if is_lock else 0)
            m = await safe_answer(message, f"⇜ تم {'تفعيل منع' if is_lock else 'إيقاف منع'} المحتوى الإباحي.")
            _schedule_delete(m, 20.0)
            return True
        if target_word in ("الليلي", "ليلي"):
            if is_lock:
                _NIGHT_MODE_CHATS.add(cid)
            else:
                _NIGHT_MODE_CHATS.discard(cid)
            m = await safe_answer(message, f"⇜ تم {'تفعيل' if is_lock else 'إيقاف'} الوضع الليلي (النص فقط).")
            _schedule_delete(m, 20.0)
            return True
        if target_word in ("الدردشه", "الكتابه"):
            try:
                await bot.set_chat_permissions(
                    chat_id=cid,
                    permissions=ChatPermissions(can_send_messages=not is_lock, can_send_photos=not is_lock, can_send_videos=not is_lock, can_send_other_messages=not is_lock),
                )
                m = await safe_answer(message, f"⇜ تم {'قفل' if is_lock else 'فتح'} الدردشة.")
                _schedule_delete(m, 20.0)
            except TelegramAPIError:
                await safe_answer(message, f"{ce('warn')} تعذّر تعديل صلاحيات الدردشة.")
            return True
        if target_word == "الكل":
            if is_lock:
                _CHAT_LOCKS[cid] = {"photos", "videos", "gifs", "stickers", "links"}
                get_db().update_group_flag(cid, "anti_nsfw", 1)
            else:
                _CHAT_LOCKS[cid] = set()
                _NIGHT_MODE_CHATS.discard(cid)
            m = await safe_answer(message, f"⇜ تم {'قفل جميع الوسائط والروابط' if is_lock else 'فتح جميع الوسائط والروابط'}.")
            _schedule_delete(m, 20.0)
            return True
        if target_word in lock_map:
            lk = _CHAT_LOCKS.setdefault(cid, set())
            k = lock_map[target_word]
            if is_lock:
                lk.add(k)
            else:
                lk.discard(k)
            m = await safe_answer(message, f"⇜ تم {'قفل' if is_lock else 'فتح'} <b>{target_word}</b>.")
            _schedule_delete(m, 20.0)
            return True

    # 4. Enable / Disable commands
    flag_map = {
        "الاباحي": "anti_nsfw", "اباحي": "anti_nsfw",
        "الترحيب": "welcome_enabled", "ترحيب": "welcome_enabled",
        "التشديد": "nsfw_strict", "تشديد": "nsfw_strict",
        "قفل الجدد": "new_member_media_lock",
        "الروابط المختصره": "block_short_links",
    }
    if norm.startswith("تفعيل ") or norm.startswith("تعطيل "):
        if not await _is_adm():
            return True
        is_on = norm.startswith("تفعيل ")
        tw = norm.split(" ", 1)[1].strip()
        if tw in flag_map:
            get_db().update_group_flag(cid, flag_map[tw], 1 if is_on else 0)
            m = await safe_answer(message, f"⇜ تم {'تفعيل' if is_on else 'تعطيل'} <b>{tw}</b>.")
            _schedule_delete(m, 20.0)
            return True

    # 5. Quick moderation: مسح / حظر / الغاء الحظر / طرد / كتم / الغاء الكتم
    if norm == "مسح" and message.reply_to_message:
        if not await _is_adm():
            return True
        for msg_to_del in (message.reply_to_message, message):
            try:
                await msg_to_del.delete()
            except TelegramAPIError:
                pass
        return True

    if norm.startswith("مسح "):
        arg = norm.split(" ", 1)[1].strip()
        if arg.isdigit():
            if not await _is_adm():
                return True
            n = min(max(1, int(arg)), 50)
            deleted = 0
            cur_id = message.message_id
            for mid in range(cur_id, max(0, cur_id - n - 1), -1):
                try:
                    await bot.delete_message(cid, mid)
                    deleted += 1
                except TelegramAPIError:
                    pass
            m = await safe_send(bot, cid, f"⇜ تم مسح <code>{deleted}</code> رسالة.")
            _schedule_delete(m, 8.0)
            return True

    if norm in ("حظر", "الغاء الحظر", "طرد", "كتم", "الغاء الكتم") and message.reply_to_message and message.reply_to_message.from_user:
        if not await _is_adm():
            return True
        tu = message.reply_to_message.from_user
        if tu.id == DEV_ID:
            return True
        try:
            if norm == "حظر":
                await bot.ban_chat_member(cid, tu.id)
                m = await safe_answer(message, f"⇜ تم حظر <b>{safe_name(tu.full_name)}</b>.")
            elif norm == "الغاء الحظر":
                await bot.unban_chat_member(cid, tu.id, only_if_banned=True)
                m = await safe_answer(message, f"⇜ تم إلغاء حظر <b>{safe_name(tu.full_name)}</b>.")
            elif norm == "طرد":
                await bot.ban_chat_member(cid, tu.id)
                await bot.unban_chat_member(cid, tu.id)
                m = await safe_answer(message, f"⇜ تم طرد <b>{safe_name(tu.full_name)}</b>.")
            elif norm == "كتم":
                await bot.restrict_chat_member(cid, tu.id, permissions=ChatPermissions(can_send_messages=False))
                m = await safe_answer(message, f"⇜ تم كتم <b>{safe_name(tu.full_name)}</b>.")
            else:
                await bot.restrict_chat_member(
                    cid, tu.id,
                    permissions=ChatPermissions(
                        can_send_messages=True, can_send_audios=True, can_send_documents=True,
                        can_send_photos=True, can_send_videos=True, can_send_video_notes=True,
                        can_send_voice_notes=True, can_send_polls=True, can_send_other_messages=True,
                        can_add_web_page_previews=True, can_invite_users=True,
                    ),
                )
                m = await safe_answer(message, f"⇜ تم إلغاء كتم <b>{safe_name(tu.full_name)}</b>.")
            _schedule_delete(m, 20.0)
        except TelegramAPIError as err:
            await safe_answer(message, f"{ce('warn')} تعذّر تنفيذ الأمر: {safe_name(err.message[:80])}")
        return True

    # 6. Service & Fun commands (زخرف / اذكار / اقتباسات / العمر / نسبة الحب / تحبه)
    if norm == "اذكار":
        _azkar = [
            "سبحان الله وبحمده، سبحان الله العظيم.",
            "لا إله إلا الله وحده لا شريك له، له الملك وله الحمد وهو على كل شيء قدير.",
            "أستغفر الله العظيم وأتوب إليه.",
            "اللهم صلّ وسلّم على نبينا محمد.",
            "الحمد لله حمداً كثيراً طيباً مباركاً فيه.",
            "حسبي الله لا إله إلا هو عليه توكلت وهو رب العرش العظيم.",
        ]
        await safe_answer(message, f"<blockquote>أذكار</blockquote>\n⇜ {random.choice(_azkar)}")
        return True

    if norm in ("اقتباسات", "اقتباس", "شعر"):
        _quotes = [
            "من لم يحترم نفسه، لم يجبر أحداً على احترامه.",
            "الصمت أحياناً أبلغ من ألف جواب.",
            "لا تراهن على الوقت، بل راهن على عملك.",
            "العقول الراقية تناقش الأفكار لا الأشخاص.",
            "ما ذهب لم يكن لك، وما لك سيصل إليك.",
        ]
        await safe_answer(message, f"<blockquote>اقتباس</blockquote>\n⇜ {random.choice(_quotes)}")
        return True

    if norm.startswith("زخرف "):
        _name = t.split(" ", 1)[1].strip()[:40]
        if _name:
            _styles = [
                f"𓆩 {_name} 𓆪",
                f"꧁༺ {_name} ༻꧂",
                f"『 {_name} 』",
                f"╰─▸ {_name} ◂─╯",
                f"✦ {_name} ✦",
            ]
            await safe_answer(message, "<blockquote>زخرفة الاسم</blockquote>\n" + "\n".join(f"• <code>{safe_name(s)}</code>" for s in _styles))
            return True

    if norm.startswith("العمر "):
        _yr_s = norm.split(" ", 1)[1].strip()
        if _yr_s.isdigit():
            _yr = int(_yr_s)
            _cur_yr = datetime.now(timezone.utc).year
            if 1920 <= _yr <= _cur_yr:
                await safe_answer(message, f"⇜ عمرك تقريباً: <b>{_cur_yr - _yr} سنة</b>")
                return True

    if norm in ("نسبه الحب", "تحبه") and message.reply_to_message and message.reply_to_message.from_user:
        _tu = message.reply_to_message.from_user
        _pct = random.randint(10, 100)
        await safe_answer(message, f"⇜ نسبة التوافق مع <b>{safe_name(_tu.full_name)}</b>: <b>{_pct}%</b>")
        return True

    return False


@router.message(Command("clearcache"))
async def cmd_clear_nsfw_cache(message: Message) -> None:
    if not message.from_user or message.from_user.id != DEV_ID:
        return
    n_media = len(_NSFW_MEDIA_CACHE)
    _NSFW_MEDIA_CACHE.clear()
    _CHAT_OWNER_CACHE.clear()
    await safe_answer(message, f"{ce('check')} تم تفريغ كاش الفحص (<code>{n_media}</code> صورة) وكاش الملاك.")


@router.message(Command("stats"))
async def cmd_dev_global_stats(message: Message) -> None:
    if not message.from_user or message.from_user.id != DEV_ID:
        return
    try:
        groups = get_db().list_groups() if hasattr(get_db(), "list_groups") else []
        g_cnt = len(groups)
    except Exception:
        g_cnt = -1
    txt = (
        f"<blockquote>إحصائيات المطوّر (v132)</blockquote>\n"
        f"⇜ المجموعات المسجّلة ⇜ <code>{g_cnt if g_cnt >= 0 else 'N/A'}</code>\n"
        f"⇜ كاش الصور المفحوصة ⇜ <code>{len(_NSFW_MEDIA_CACHE)}</code>\n"
        f"⇜ مجموعات الوضع الليلي ⇜ <code>{len(_NIGHT_MODE_CHATS)}</code>\n"
        f"⇜ OpenAI ⇜ <b>{'مفعّل' if OPENAI_API_KEY else 'معطّل'}</b>\n"
        f"⇜ Sightengine ⇜ <b>{'مفعّل' if (SIGHTENGINE_USER and SIGHTENGINE_SECRET) else 'معطّل'}</b>\n"
        f"⇜ Render ffmpeg ⇜ <b>{'مفعّل' if NSFW_API_URL else 'معطّل'}</b>"
    )
    await safe_answer(message, txt)

if __name__ == "__main__":
    asyncio.run(main())
