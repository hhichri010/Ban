"""
BanShield AI v9 — عربي بالكامل + ذكاء اصطناعي + إيموجي مميّز بآلية حماية تلقائية.
- إصلاح جذري لعدم رد /start و/ai و/help: وسم <tg-emoji> ببديل إيموجي صحيح +
  إعادة إرسال تلقائية بدون إيموجي مميّز إذا رفض تلجرام أي معرّف (أبداً لا يفشل الرد).
- إعداد تلقائي للاسم، البايو، الوصف، وصورة البروفايل الجديدة عند التشغيل.
- المطور: 𓆩 𝑫𝑰𝑪𝑻𝑨𝑻𝑶𝑹 𓆪
"""

from __future__ import annotations

import ast
import asyncio
import io
import image_studio
import html
import inspect
import json
import logging
import os
import random
import re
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
    BufferedInputFile,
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
DEV_BIO = os.getenv("DEV_BIO", "الحمد لله دائماً مطمئناً")
BOT_START_TIME = time.monotonic()
BOT_NAME = os.getenv("BOT_NAME", "BanShield AI | درع التحقق")
BOT_SHORT_DESC = os.getenv(
    "BOT_SHORT_DESC",
    f"حارس مجموعتك للتحقق من @SpamBot وحماية الحسابات بالذكاء الاصطناعي | المطور: {DEV_NAME}",
)
BOT_DESC = os.getenv(
    "BOT_DESC",
    f"BanShield AI | درع التحقق\n"
    f"المطور: {DEV_NAME}\n\n"
    "• تحقق فوري من رسائل @SpamBot الرسمية (الحديثة فقط).\n"
    "• رفع تلقائي للقب «محظور» مع عدّاد ثقة وسحب فوري عند المغادرة.\n"
    "• حماية 24/7 من التصيّد والروابط المختصرة والتحويلات والكلمات الممنوعة.\n"
    "• مساعد ذكاء اصطناعي أمني لحماية حساب تلجرام.",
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
    # --- New TajalyanEmoji pack additions (v13) ---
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
    "أخبار سارة", "لا توجد قيود", "لا يوجد أي قيود", "غير مقيد", "غير مقيّد", "حر كالطائر",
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
            "mode", "anti_flood", "anti_link", "welcome_enabled", "lock_mode",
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
                        "INSERT OR REPLACE INTO groups (chat_id, title, mode, anti_flood, anti_link, welcome_enabled, lock_mode, expire_hours, log_chat_id, trust_target, captcha_mode, captcha_max_tries, block_forwards, block_short_links, welcome_text, last_report_day, max_msgs, window_sec) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (cid, str(g.get("title", "")), str(g.get("mode", "auto")), int(g.get("anti_flood", 1)), int(g.get("anti_link", 1)), int(g.get("welcome_enabled", 1)), int(g.get("lock_mode", 0)), int(g.get("expire_hours", 0)), int(g.get("log_chat_id", 0)), int(g.get("trust_target", 50)), str(g.get("captcha_mode", "math")), int(g.get("captcha_max_tries", 3)), int(g.get("block_forwards", 1)), int(g.get("block_short_links", 1)), str(g.get("welcome_text", "")), str(g.get("last_report_day", "")), int(g.get("max_msgs", 5)), float(g.get("window_sec", 4.0))),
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

def build_home_caption(user_name: str) -> str:
    ai_badge = "Gemini AI" if GEMINI_API_KEY else "الذكاء الأمني المدمج"
    return (
        f"{ce('crown_gold')} <b>مرحباً {safe_name(user_name)} في {safe_name(BOT_NAME)}</b>\n\n"
        f"حارس مجموعتك للتحقق التلقائي من <b>@SpamBot</b> وحماية الحسابات بالذكاء الاصطناعي.\n\n"
        f"{ce('sparkle')} <b>المميزات:</b>\n"
        f"{ce('bolt_blue')} تحقق ورفع تلقائي بلقب <b>«{CUSTOM_TITLE}»</b> وسحب فوري عند المغادرة.\n"
        f"{ce('ai')} مساعد ذكاء اصطناعي أمني ({ai_badge}).\n"
        f"{ce('check_blue')} فحص أمان الحساب، نموذج التماس رسمي، وحماية 24/7.\n\n"
        f"{ce('shield')} اكتب <b>مطور</b> أو <code>/dev</code> لمعلومات المطور، أو <code>/help</code> لجميع الأوامر.\n"
        f"{ce('owner')} <b>المطور:</b> {DEV_NAME}"
    )


def build_home_keyboard(bot_username: str) -> InlineKeyboardMarkup:
    add_url = f"https://t.me/{bot_username}?startgroup=true"
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            btn("ابدأ التحقق التلقائي", style="success", callback_data="home:pick_group", emoji_id=ce_id("bolt_blue")),
            btn("كيف يشتغل؟", style="primary", callback_data="home:guide", emoji_id=ce_id("info")),
        ],
        [btn("مساعد الذكاء الاصطناعي (AI)", style="primary", callback_data="home:ai", emoji_id=ce_id("ai"))],
        [
            btn("فحص أمان حسابي", style="primary", callback_data="home:checklist", emoji_id=ce_id("shield_silver")),
            btn("نموذج فك القيد", style="primary", callback_data="home:appeal", emoji_id=ce_id("doc")),
        ],
        [btn("أضفني لمجموعتك", style="success", url=add_url, emoji_id=ce_id("admin"))],
    ])

def build_checklist_view(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    done = get_db().get_checklist(user_id)
    lines, rows = [], []
    for key, label in CHECKLIST_ITEMS:
        is_done = key in done
        lines.append(f"{ce('check_bold') if is_done else ce('ban')} {safe_name(label)}")
        rows.append([btn(label, style="success" if is_done else "primary", callback_data=f"chk:{key}", emoji_id=ce_id("check" if is_done else "shield"))])
    rows.append([btn("رجوع للقائمة", style="primary", callback_data="home:back", emoji_id=ce_id("refresh"))])
    return f"{ce('shield')} <b>فحص أمان الحساب ({len(done)}/{len(CHECKLIST_ITEMS)})</b>\n\n" + "\n".join(lines), InlineKeyboardMarkup(inline_keyboard=rows)


def build_panel_view(chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_db().get_group(chat_id)
    st = get_db().get_stats(chat_id)
    mode_txt = "تلقائي بعد الدليل" if cfg.mode == "auto" else "موافقة مشرف"
    log_txt = f"مضبوط ({cfg.log_chat_id})" if cfg.log_chat_id else "غير مضبوط"
    text = (
        f"{ce('gear')} <b>لوحة تحكم {safe_name(BOT_NAME)}</b>\n"
        f"{ce('globe')} المجموعة: <b>{safe_name(cfg.title or str(chat_id))}</b>\n\n"
        f"{ce('bolt')} الوضع: <b>{mode_txt}</b> | الثقة: <b>{fmt_trust_label(cfg.trust_target)}</b>\n"
        f"{ce('shield')} الكابتشا: <b>{fmt_captcha_mode_label(cfg.captcha_mode)}</b> | الحد: <b>{fmt_captcha_tries_label(cfg.captcha_max_tries)}</b>\n"
        f"{ce('clock')} المدة: <b>{fmt_expire_label(cfg.expire_hours)}</b> | الطوارئ: <b>{'مقفول' if cfg.lock_mode else 'مفتوح'}</b>\n"
        f"{ce('link')} المختصرة: <b>{'مفعّل' if cfg.block_short_links else 'معطّل'}</b> | التحويلات: <b>{'ممنوع' if cfg.block_forwards else 'مسموح'}</b>\n"
        f"{ce('wave')} الترحيب: <b>{'مفعّل' if cfg.welcome_enabled else 'معطّل'}</b> | الروابط: <b>{'مفعّل' if cfg.anti_link else 'معطّل'}</b> | التكرار: <b>{'مفعّل' if cfg.anti_flood else 'معطّل'}</b>\n"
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
        [btn("إغلاق اللوحة", style="danger", callback_data="pnl:close", emoji_id=ce_id("close"))],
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
    await send_log_to_channel(bot, chat_id, f"{ce('ban')} <b>إجراء ضد السبام:</b> كتم <code>{user_id}</code> لمدة {MUTE_ON_SPAM_HOURS}س — {safe_name(reason)}.")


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

@router.message(F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}), F.new_chat_members)
async def on_new_members(message: Message, bot: Bot) -> None:
    if message.chat.title:
        get_db().upsert_group_title(message.chat.id, message.chat.title)
    cfg = get_db().get_group(message.chat.id)
    if not cfg.welcome_enabled:
        return
    for member in message.new_chat_members or []:
        if member.is_bot:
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

DEV_TRIGGER_WORDS = {"مطور", "المطور", "المبرمج", "صاحب البوت", "صانع البوت", "dev", "developer"}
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
    bio = DEV_BIO
    dev_display = DEV_NAME
    photo: FSInputFile | str | None = FSInputFile(str(BANNER_PATH)) if BANNER_PATH.exists() else None
    dev_username = DEV_USERNAME
    dev_id = DEV_ID

    lookup_ref: int | str | None = dev_id if dev_id else (f"@{dev_username}" if dev_username else None)
    if lookup_ref:
        try:
            chat_info = await bot.get_chat(lookup_ref)
            if chat_info.bio:
                bio = chat_info.bio
            live_name = " ".join(p for p in (chat_info.first_name, chat_info.last_name) if p).strip()
            if live_name:
                dev_display = live_name
            if chat_info.username:
                dev_username = chat_info.username
            if chat_info.id:
                dev_id = chat_info.id
        except TelegramAPIError as err:
            logger.warning("build_dev_card get_chat failed: %s", err)
    if dev_id:
        try:
            photos = await bot.get_user_profile_photos(dev_id, limit=1)
            if photos.total_count > 0 and photos.photos:
                photo = photos.photos[0][-1].file_id
        except TelegramAPIError as err:
            logger.warning("build_dev_card get_user_profile_photos failed: %s", err)

    handle_line = f"\n{ce('tg_blue')} @{dev_username}" if dev_username else ""
    caption = (
        f"{ce('dev_coder')} • <b>Dev Bot</b> ↦ <code>BanShield AI</code>\n"
        f"────────────────\n"
        f"{ce('crown_gold')} • <b>Dev</b> ↦ <b>{safe_name(dev_display)}</b> {ce('badge_gold')}\n"
        f"{ce('heart')} • <b>Bio</b> ↦ {safe_name(bio)}"
        f"{handle_line}"
    )
    if dev_username:
        dev_btn = btn(dev_display, style="primary", url=f"https://t.me/{dev_username}", emoji_id=ce_id("crown_gold"))
    elif dev_id:
        dev_btn = btn(dev_display, style="primary", url=f"tg://user?id={dev_id}", emoji_id=ce_id("crown_gold"))
    else:
        dev_btn = btn(dev_display, style="primary", callback_data="home:back", emoji_id=ce_id("crown_gold"))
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


@router.message(Command("dev"))
async def cmd_dev(message: Message, bot: Bot) -> None:
    await send_dev_card(message, bot)


@router.message(Command("ping"))
async def cmd_ping(message: Message) -> None:
    t0 = time.monotonic()
    sent = await safe_answer(message, f"{ce('dots')} جاري فحص السرعة...")
    ms = int((time.monotonic() - t0) * 1000)
    counts = get_db().get_global_counts()
    text = (
        f"{ce('bolt_blue')} <b>حالة البوت (BanShield AI v13)</b>\n\n"
        f"{ce('pulse')} <b>الاستجابة:</b> <code>{ms} ms</code>\n"
        f"{ce('clock_24')} <b>مدة التشغيل:</b> <code>{_format_uptime(time.monotonic() - BOT_START_TIME)}</code>\n"
        f"{ce('stats')} <b>المجموعات:</b> <b>{counts['groups']}</b>\n"
        f"{ce('user_ok')} <b>المرفوعون:</b> <b>{counts['promoted']}</b>\n"
        f"{ce('warn')} <b>التحذيرات:</b> <b>{counts['warns']}</b>\n"
        f"{ce('owner')} <b>المطور:</b> {DEV_NAME}"
    )
    await safe_edit_view(sent, text)


@router.message(Command("id"))
async def cmd_id(message: Message, bot: Bot) -> None:
    target = message.reply_to_message.from_user if message.reply_to_message and message.reply_to_message.from_user else message.from_user
    if not target:
        return
    lines = [
        f"{ce('user')} <b>بطاقة الهوية</b>",
        f"{ce('star')} <b>الاسم:</b> {safe_name(target.full_name)}",
        f"{ce('info')} <b>المعرف الرقمي:</b> <code>{target.id}</code>",
    ]
    if target.username:
        lines.append(f"{ce('telegram')} <b>اليوزر:</b> @{target.username}")
    if message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
        chat_id = message.chat.id
        is_prom = get_db().is_promoted(chat_id, target.id)
        is_wl = get_db().is_whitelisted(chat_id, target.id)
        is_bl = get_db().is_blacklisted(chat_id, target.id)
        msgs = get_db().get_activity_count(chat_id, target.id)
        warns, _ = get_db().get_warns(chat_id, target.id)
        role_txt = "مرفوع بلقب «" + CUSTOM_TITLE + "»" if is_prom else "عضو"
        try:
            cm = await bot.get_chat_member(chat_id, target.id)
            if cm.status == ChatMemberStatus.CREATOR:
                role_txt = "مالك المجموعة"
            elif cm.status == ChatMemberStatus.ADMINISTRATOR:
                role_txt = getattr(cm, "custom_title", None) or "مشرف"
        except TelegramAPIError:
            pass
        lines.append(f"{ce('admin')} <b>الرتبة:</b> {safe_name(role_txt)}")
        lines.append(f"{ce('stats')} <b>الرسائل:</b> <b>{msgs}</b>")
        lines.append(f"{ce('warn')} <b>التحذيرات:</b> <b>{warns}/{MAX_USER_WARNS}</b>")
        flags = []
        if is_wl:
            flags.append(f"{ce('free_solid')} قائمة بيضاء")
        if is_bl:
            flags.append(f"{ce('ban_badge')} محظور")
        if flags:
            lines.append(" | ".join(flags))
    await safe_answer(message, "\n".join(lines))


@router.message(Command("rules"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_rules(message: Message) -> None:
    rules = get_db().get_rules(message.chat.id)
    if not rules:
        await safe_answer(message, f"{ce('doc')} لم يتم تعيين قوانين لهذه المجموعة بعد.\nالمشرف يمكنه استخدام <code>/setrules النص</code>.")
        return
    await safe_answer(message, f"{ce('pin')} <b>قوانين {safe_name(message.chat.title or 'المجموعة')}</b>\n\n{safe_name(rules)}")


@router.message(Command("setrules"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_setrules(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    txt = (command.args or "").strip()
    if not txt:
        await safe_answer(message, f"{ce('warn')} الاستخدام: <code>/setrules نص القوانين</code>")
        return
    get_db().set_rules(message.chat.id, txt)
    await safe_answer(message, f"{ce('check_bold')} تم حفظ قوانين المجموعة بنجاح.")


@router.message(Command("delrules"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_delrules(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    get_db().clear_rules(message.chat.id)
    await safe_answer(message, f"{ce('check')} تم حذف قوانين المجموعة.")


@router.message(Command("info", "groupinfo"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_groupinfo(message: Message) -> None:
    chat_id = message.chat.id
    cfg = get_db().get_group(chat_id)
    st = get_db().get_stats(chat_id)
    daily = get_db().get_daily_stats(chat_id)
    words_cnt = len(get_db().get_banned_words(chat_id))
    wl_cnt = len(get_db().get_whitelist(chat_id))
    bl_cnt = len(get_db().get_blacklist(chat_id))
    lock_txt = f"{ce('lock_shield')} مقفولة" if cfg.lock_mode else f"{ce('dot_lime')} مفتوحة"
    log_txt = f"<code>{cfg.log_chat_id}</code>" if cfg.log_chat_id else "غير مفعّلة"
    text = (
        f"{ce('crest')} <b>ملخص حماية {safe_name(message.chat.title or 'المجموعة')}</b>\n\n"
        f"{ce('gears_blue')} <b>الوضع:</b> {'تلقائي' if cfg.mode == 'auto' else 'موافقة مشرف'}\n"
        f"{ce('bell')} <b>الحالة:</b> {lock_txt}\n"
        f"{ce('user_ok')} <b>المرفوعون:</b> <b>{st['promoted']}</b> | <b>قائمة بيضاء:</b> <b>{wl_cnt}</b> | <b>سوداء:</b> <b>{bl_cnt}</b>\n"
        f"{ce('ban')} <b>الكلمات الممنوعة:</b> <b>{words_cnt}</b>\n"
        f"{ce('clock')} <b>انتهاء الصلاحية:</b> {f'{cfg.expire_hours} ساعة' if cfg.expire_hours else 'دائم'}\n"
        f"{ce('star')} <b>هدف الثقة:</b> {cfg.trust_target} رسالة\n"
        f"{ce('pin')} <b>قناة السجل:</b> {log_txt}\n"
        f"{ce('stats')} <b>اليوم:</b> حذف {daily.get('deleted', 0)} | تحقق {daily.get('verified', 0)}"
    )
    await safe_answer(message, text)


@router.message(Command("top"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_top(message: Message) -> None:
    rows = get_db().get_top_members(message.chat.id, limit=10)
    if not rows:
        await safe_answer(message, f"{ce('stats')} لا توجد إحصائيات تفاعل بعد.")
        return
    medals = [ce("crown_gold"), ce("star_gold"), ce("fire")]
    lines = [f"{ce('pulse')} <b>أكثر الأعضاء تفاعلاً</b>\n"]
    for idx, r in enumerate(rows, 1):
        prefix = medals[idx - 1] if idx <= 3 else f"<b>{idx}.</b>"
        lines.append(f"{prefix} {safe_name(r['full_name'] or str(r['user_id']))} — <b>{r['msg_count']}</b> رسالة")
    await safe_answer(message, "\n".join(lines))


@router.message(Command("warn"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_warn(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    if not message.reply_to_message or not message.reply_to_message.from_user:
        await safe_answer(message, f"{ce('warn')} ردّ على رسالة العضو بالأمر <code>/warn السبب</code>.")
        return
    target = message.reply_to_message.from_user
    if target.is_bot or await is_group_admin(bot, message.chat.id, target.id):
        await safe_answer(message, f"{ce('ban')} لا يمكن تحذير المشرفين أو البوتات.")
        return
    reason = (command.args or "مخالفة قوانين المجموعة").strip()
    warns = get_db().add_warn(message.chat.id, target.id, reason)
    if warns >= MAX_USER_WARNS:
        until = int(time.time()) + 86400
        try:
            await bot.restrict_chat_member(
                message.chat.id, target.id,
                permissions=ChatPermissions(can_send_messages=False),
                until_date=until,
            )
            get_db().reset_warns(message.chat.id, target.id)
            await safe_answer(message, f"{ce('ban_badge')} تم كتم <b>{safe_name(target.full_name)}</b> لمدة 24 ساعة بعد وصوله إلى {MAX_USER_WARNS}/{MAX_USER_WARNS} تحذيرات.\nالسبب الأخير: {safe_name(reason)}")
            return
        except TelegramAPIError:
            pass
    await safe_answer(message, f"{ce('warn')} <b>تحذير جديد ({warns}/{MAX_USER_WARNS})</b>\nالعضو: <b>{safe_name(target.full_name)}</b>\nالسبب: {safe_name(reason)}")


@router.message(Command("unwarn"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_unwarn(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    if not message.reply_to_message or not message.reply_to_message.from_user:
        await safe_answer(message, f"{ce('warn')} ردّ على رسالة العضو بالأمر <code>/unwarn</code>.")
        return
    target = message.reply_to_message.from_user
    left = get_db().remove_warn(message.chat.id, target.id)
    await safe_answer(message, f"{ce('check_bold')} تم تقليل تحذيرات <b>{safe_name(target.full_name)}</b> — المتبقي: <b>{left}/{MAX_USER_WARNS}</b>.")


@router.message(Command("warns"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_warns(message: Message) -> None:
    target = message.reply_to_message.from_user if message.reply_to_message and message.reply_to_message.from_user else message.from_user
    if not target:
        return
    warns, reason = get_db().get_warns(message.chat.id, target.id)
    extra = f"\nآخر سبب: {safe_name(reason)}" if reason else ""
    await safe_answer(message, f"{ce('warn')} تحذيرات <b>{safe_name(target.full_name)}</b>: <b>{warns}/{MAX_USER_WARNS}</b>{extra}")


@router.message(Command("mute"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_mute(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    if not message.reply_to_message or not message.reply_to_message.from_user:
        await safe_answer(message, f"{ce('warn')} ردّ على رسالة العضو بالأمر <code>/mute 10m</code> أو <code>/mute 2h</code>.")
        return
    target = message.reply_to_message.from_user
    secs = _parse_duration(command.args, default_seconds=3600)
    try:
        await bot.restrict_chat_member(
            message.chat.id, target.id,
            permissions=ChatPermissions(can_send_messages=False),
            until_date=int(time.time()) + secs,
        )
        await safe_answer(message, f"{ce('busy_badge')} تم كتم <b>{safe_name(target.full_name)}</b> لمدة <code>{_format_uptime(secs)}</code>.")
    except TelegramAPIError as err:
        await safe_answer(message, f"{ce('warn')} تعذّر الكتم: {safe_name(str(err)[:120])}")


@router.message(Command("unmute"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_unmute(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    if not message.reply_to_message or not message.reply_to_message.from_user:
        await safe_answer(message, f"{ce('warn')} ردّ على رسالة العضو بالأمر <code>/unmute</code>.")
        return
    target = message.reply_to_message.from_user
    try:
        await bot.restrict_chat_member(
            message.chat.id, target.id,
            permissions=ChatPermissions(
                can_send_messages=True, can_send_audios=True, can_send_documents=True,
                can_send_photos=True, can_send_videos=True, can_send_video_notes=True,
                can_send_voice_notes=True, can_send_polls=True, can_send_other_messages=True,
                can_add_web_page_previews=True,
            ),
        )
        await safe_answer(message, f"{ce('check_bold')} تم فك الكتم عن <b>{safe_name(target.full_name)}</b>.")
    except TelegramAPIError as err:
        await safe_answer(message, f"{ce('warn')} تعذّر فك الكتم: {safe_name(str(err)[:120])}")


@router.message(Command("kick"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_kick(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    if not message.reply_to_message or not message.reply_to_message.from_user:
        await safe_answer(message, f"{ce('warn')} ردّ على رسالة العضو بالأمر <code>/kick</code>.")
        return
    target = message.reply_to_message.from_user
    try:
        await reset_member_on_leave(bot, message.chat.id, target.id, "kick")
        await bot.ban_chat_member(message.chat.id, target.id)
        await bot.unban_chat_member(message.chat.id, target.id)
        await safe_answer(message, f"{ce('no_entry')} تم طرد <b>{safe_name(target.full_name)}</b> وتصفير حالته.")
    except TelegramAPIError as err:
        await safe_answer(message, f"{ce('warn')} تعذّر الطرد: {safe_name(str(err)[:120])}")


@router.message(Command("ban"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_ban(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    if not message.reply_to_message or not message.reply_to_message.from_user:
        await safe_answer(message, f"{ce('warn')} ردّ على رسالة العضو بالأمر <code>/ban</code>.")
        return
    target = message.reply_to_message.from_user
    try:
        await reset_member_on_leave(bot, message.chat.id, target.id, "ban")
        await bot.ban_chat_member(message.chat.id, target.id)
        await safe_answer(message, f"{ce('ban_badge')} تم حظر <b>{safe_name(target.full_name)}</b> وتصفير حالته.")
    except TelegramAPIError as err:
        await safe_answer(message, f"{ce('warn')} تعذّر الحظر: {safe_name(str(err)[:120])}")


@router.message(Command("unban"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_unban(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    uid: int | None = None
    if message.reply_to_message and message.reply_to_message.from_user:
        uid = message.reply_to_message.from_user.id
    elif command.args and command.args.strip().isdigit():
        uid = int(command.args.strip())
    if not uid:
        await safe_answer(message, f"{ce('warn')} ردّ على رسالة العضو أو اكتب <code>/unban USER_ID</code>.")
        return
    try:
        await bot.unban_chat_member(message.chat.id, uid, only_if_banned=True)
        await safe_answer(message, f"{ce('check_bold')} تم فك الحظر عن <code>{uid}</code>.")
    except TelegramAPIError as err:
        await safe_answer(message, f"{ce('warn')} تعذّر فك الحظر: {safe_name(str(err)[:120])}")


@router.message(Command("lock"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_lock(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    get_db().set_group_flag(message.chat.id, "lock_mode", 1)
    await safe_answer(message, f"{ce('lock_shield')} تم <b>تفعيل القفل الطارئ</b> — تم منع إرسال الرسائل للمرفوعين مؤقتاً.")


@router.message(Command("unlock"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_unlock(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    get_db().set_group_flag(message.chat.id, "lock_mode", 0)
    await safe_answer(message, f"{ce('dot_lime')} تم <b>فتح المجموعة</b> وإلغاء القفل الطارئ.")


@router.message(Command("purge"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_purge(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    if message.reply_to_message:
        start_id = message.reply_to_message.message_id
        end_id = message.message_id
    elif command.args and command.args.strip().isdigit():
        n = max(1, min(int(command.args.strip()), 50))
        start_id = max(1, message.message_id - n)
        end_id = message.message_id
    else:
        await safe_answer(message, f"{ce('warn')} ردّ على أول رسالة بالأمر <code>/purge</code> أو اكتب <code>/purge 10</code>.")
        return
    deleted = 0
    for mid in range(end_id, start_id - 1, -1):
        try:
            await bot.delete_message(message.chat.id, mid)
            deleted += 1
        except TelegramAPIError:
            pass
    note = await safe_answer(message, f"{ce('check_bold')} تم مسح <b>{deleted}</b> رسالة.")
    await asyncio.sleep(4)
    try:
        await note.delete()
    except TelegramAPIError:
        pass


# ميزات v13 الإضافية (/stats, /emojis, /calc, /poll, /pin, /unpin, /nick, /broadcast)
# ---------------------------------------------------------------------------

_SAFE_OPS = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.Pow: lambda a, b: a ** b if abs(b) <= 12 else (_ for _ in ()).throw(ValueError("pow")),
    ast.Mod: lambda a, b: a % b,
    ast.USub: lambda a: -a,
    ast.UAdd: lambda a: +a,
}


def _safe_calc_eval(expr: str) -> float:
    node = ast.parse(expr, mode="eval").body

    def _ev(n: ast.AST) -> float:
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return float(n.value)
        if isinstance(n, ast.BinOp) and type(n.op) in _SAFE_OPS:
            return float(_SAFE_OPS[type(n.op)](_ev(n.left), _ev(n.right)))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _SAFE_OPS:
            return float(_SAFE_OPS[type(n.op)](_ev(n.operand)))
        raise ValueError("unsupported")

    return _ev(node)


@router.message(Command("stats"))
async def cmd_global_stats(message: Message) -> None:
    counts = get_db().get_global_counts()
    text = (
        f"{ce('crest')} <b>إحصائيات {safe_name(BOT_NAME)} v13</b>\n\n"
        f"{ce('folder')} <b>المجموعات المسجلة:</b> <b>{counts['groups']}</b>\n"
        f"{ce('badge_gold')} <b>الأعضاء المرفوعون:</b> <b>{counts['promoted']}</b>\n"
        f"{ce('fire')} <b>الأعضاء المتفاعلون:</b> <b>{counts['active_users']}</b>\n"
        f"{ce('scam_badge')} <b>إجمالي التحذيرات:</b> <b>{counts['warns']}</b>\n"
        f"{ce('clock_24')} <b>مدة التشغيل:</b> <code>{_format_uptime(time.monotonic() - BOT_START_TIME)}</code>\n"
        f"{ce('crown_gold')} <b>المطور:</b> {DEV_NAME}"
    )
    await safe_answer(message, text)


@router.message(Command("calc"))
async def cmd_calc(message: Message, command: CommandObject) -> None:
    expr = (command.args or "").strip()
    if not expr or len(expr) > 64:
        await safe_answer(message, f"{ce('laptop')} الاستخدام: <code>/calc (25 + 15) * 3</code>")
        return
    try:
        val = _safe_calc_eval(expr)
        pretty = str(int(val)) if val.is_integer() else f"{val:.6g}"
        await safe_answer(message, f"{ce('bolt_blue')} <code>{safe_name(expr)}</code> = <b>{pretty}</b>")
    except Exception:
        await safe_answer(message, f"{ce('scam_badge')} تعبير حسابي غير صالح.")


@router.message(Command("poll"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_poll(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    parts = [p.strip() for p in (command.args or "").split("|") if p.strip()]
    if len(parts) < 3 or len(parts) > 11:
        await safe_answer(message, f"{ce('toggle')} الاستخدام:\n<code>/poll السؤال | خيار 1 | خيار 2</code>")
        return
    try:
        await bot.send_poll(message.chat.id, question=parts[0][:300], options=parts[1:11], is_anonymous=False)
    except TelegramAPIError as err:
        await safe_answer(message, f"{ce('scam_badge')} تعذّر إنشاء الاستفتاء: {safe_name(str(err)[:100])}")


@router.message(Command("pin"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_pin(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    if not message.reply_to_message:
        await safe_answer(message, f"{ce('pin')} ردّ على الرسالة بالأمر <code>/pin</code>.")
        return
    try:
        await bot.pin_chat_message(message.chat.id, message.reply_to_message.message_id, disable_notification=True)
        await safe_answer(message, f"{ce('check_blue')} تم تثبيت الرسالة بنجاح.")
    except TelegramAPIError as err:
        await safe_answer(message, f"{ce('scam_badge')} تعذّر التثبيت: {safe_name(str(err)[:100])}")


@router.message(Command("unpin"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_unpin(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    try:
        if message.reply_to_message:
            await bot.unpin_chat_message(message.chat.id, message.reply_to_message.message_id)
        else:
            await bot.unpin_chat_message(message.chat.id)
        await safe_answer(message, f"{ce('dot_lime')} تم إلغاء التثبيت.")
    except TelegramAPIError as err:
        await safe_answer(message, f"{ce('scam_badge')} تعذّر إلغاء التثبيت: {safe_name(str(err)[:100])}")


@router.message(Command("nick"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_nick(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    if not message.reply_to_message or not message.reply_to_message.from_user:
        await safe_answer(message, f"{ce('badge_gold')} ردّ على رسالة العضو بالأمر <code>/nick اللقب</code>.")
        return
    title = (command.args or "").strip()[:16]
    if not title:
        await safe_answer(message, f"{ce('badge_gold')} اكتب اللقب بعد الأمر (بحد أقصى 16 حرف).")
        return
    target = message.reply_to_message.from_user
    try:
        await bot.set_chat_administrator_custom_title(message.chat.id, target.id, title)
        await safe_answer(message, f"{ce('badge_gold')} تم تغيير لقب <b>{safe_name(target.full_name)}</b> إلى <b>«{safe_name(title)}»</b>.")
    except TelegramAPIError as err:
        await safe_answer(message, f"{ce('scam_badge')} تأكد أن العضو مشرف مرفوع من البوت أولاً: {safe_name(str(err)[:100])}")


@router.message(Command("broadcast"), F.chat.type == ChatType.PRIVATE)
async def cmd_broadcast(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not DEV_ID or message.from_user.id != DEV_ID:
        await safe_answer(message, f"{ce('ban_badge')} هذا الأمر مخصّص للمطور فقط.")
        return
    text = (command.args or "").strip()
    if not text:
        await safe_answer(message, f"{ce('tg_pink')} الاستخدام: <code>/broadcast الرسالة</code>")
        return
    rows = get_db().conn.execute("SELECT chat_id FROM groups").fetchall()
    ok = 0
    for r in rows:
        res = await safe_send(bot, int(r["chat_id"]), f"{ce('fire')} <b>إعلان من المطور</b>\n\n{safe_name(text)}")
        if res is not None:
            ok += 1
    await safe_answer(message, f"{ce('free_solid')} تم إرسال الإعلان إلى <b>{ok}/{len(rows)}</b> مجموعة.")


# استوديو الصور (Pillow v13: /studio /quote /sticker /toimg /blur /bw /circle /wm /cert)
# ---------------------------------------------------------------------------


async def _download_replied_image_bytes(message: Message, bot: Bot, allow_sticker: bool = False) -> bytes | None:
    target = message.reply_to_message or message
    file_id: str | None = None
    if target.photo:
        file_id = target.photo[-1].file_id
    elif target.document and (target.document.mime_type or "").startswith("image/"):
        file_id = target.document.file_id
    elif allow_sticker and target.sticker and not target.sticker.is_animated and not target.sticker.is_video:
        file_id = target.sticker.file_id
    if not file_id:
        return None
    try:
        fi = await bot.get_file(file_id)
        if not fi.file_path:
            return None
        buf = io.BytesIO()
        await bot.download_file(fi.file_path, destination=buf)
        return buf.getvalue()
    except TelegramAPIError as err:
        logger.warning("download image failed: %s", err)
        return None


async def _download_user_avatar_bytes(bot: Bot, user_id: int) -> bytes | None:
    try:
        photos = await bot.get_user_profile_photos(user_id, limit=1)
        if photos.total_count > 0 and photos.photos:
            fid = photos.photos[0][-1].file_id
            fi = await bot.get_file(fid)
            if fi.file_path:
                buf = io.BytesIO()
                await bot.download_file(fi.file_path, destination=buf)
                return buf.getvalue()
    except TelegramAPIError:
        pass
    return None


@router.message(Command("studio"))
async def cmd_studio(message: Message) -> None:
    status = f"{ce('free_solid')} جاهز" if image_studio.HAS_PILLOW else f"{ce('scam_badge')} غير مفعّل (ثبّت Pillow)"
    text = (
        f"{ce('sparkle')} <b>استوديو الصور — BanShield AI v13</b>\n"
        f"الحالة: {status}\n\n"
        f"{ce('doc')} <code>/quote</code> (أو <b>اقتباس</b>) — ردّ على رسالة لتحويلها لصورة اقتباس\n"
        f"{ce('star_gold')} <code>/sticker</code> (أو <b>ملصق</b>) — تحويل صورة إلى ملصق WebP\n"
        f"{ce('laptop')} <code>/toimg</code> (أو <b>صورة</b>) — تحويل ملصق ثابت إلى صورة PNG\n"
        f"{ce('lock_shield')} <code>/blur 14</code> (أو <b>تمويه</b>) — تمويه صورة لحماية الخصوصية\n"
        f"{ce('shield_silver')} <code>/bw</code> (أو <b>رمادي</b>) — فلتر أبيض وأسود سينمائي\n"
        f"{ce('dot_teal')} <code>/circle</code> (أو <b>دائرة</b>) — قص دائري شفاف\n"
        f"{ce('badge_gold')} <code>/wm النص</code> (أو <b>حقوق</b>) — إضافة علامة مائية على الصورة\n"
        f"{ce('check_blue')} <code>/cert</code> (أو <b>شهادة</b>) — بطاقة تحقق مصوّرة"
    )
    await safe_answer(message, text)


@router.message(Command("quote"))
async def cmd_quote(message: Message, bot: Bot) -> None:
    if not image_studio.HAS_PILLOW:
        await safe_answer(message, f"{ce('scam_badge')} مكتبة Pillow غير مثبتة.")
        return
    src_msg = message.reply_to_message
    if not src_msg or not (src_msg.text or src_msg.caption):
        await safe_answer(message, f"{ce('doc')} ردّ على رسالة نصية بالأمر <code>/quote</code> أو اكتب <b>اقتباس</b>.")
        return
    author = src_msg.from_user.full_name if src_msg.from_user else (src_msg.sender_chat.title if src_msg.sender_chat else "Member")
    uid = src_msg.from_user.id if src_msg.from_user else 0
    av = await _download_user_avatar_bytes(bot, uid) if uid else None
    png = await asyncio.to_thread(image_studio.make_quote_card, author, (src_msg.text or src_msg.caption or ""), av, f"BanShield AI • {DEV_NAME}")
    await message.answer_photo(BufferedInputFile(png, filename="quote.png"))


@router.message(Command("sticker"))
async def cmd_sticker(message: Message, bot: Bot) -> None:
    if not image_studio.HAS_PILLOW:
        await safe_answer(message, f"{ce('scam_badge')} مكتبة Pillow غير مثبتة.")
        return
    data = await _download_replied_image_bytes(message, bot, allow_sticker=False)
    if not data:
        await safe_answer(message, f"{ce('star_gold')} ردّ على صورة بالأمر <code>/sticker</code> لتحويلها إلى ملصق.")
        return
    webp = await asyncio.to_thread(image_studio.make_sticker_webp, data)
    await message.answer_sticker(BufferedInputFile(webp, filename="sticker.webp"))


@router.message(Command("toimg"))
async def cmd_toimg(message: Message, bot: Bot) -> None:
    if not image_studio.HAS_PILLOW:
        await safe_answer(message, f"{ce('scam_badge')} مكتبة Pillow غير مثبتة.")
        return
    data = await _download_replied_image_bytes(message, bot, allow_sticker=True)
    if not data or not (message.reply_to_message and message.reply_to_message.sticker):
        await safe_answer(message, f"{ce('laptop')} ردّ على ملصق ثابت بالأمر <code>/toimg</code>.")
        return
    png = await asyncio.to_thread(image_studio.sticker_to_png, data)
    await message.answer_photo(BufferedInputFile(png, filename="sticker.png"))


@router.message(Command("blur"))
async def cmd_blur(message: Message, command: CommandObject, bot: Bot) -> None:
    if not image_studio.HAS_PILLOW:
        await safe_answer(message, f"{ce('scam_badge')} مكتبة Pillow غير مثبتة.")
        return
    data = await _download_replied_image_bytes(message, bot, allow_sticker=False)
    if not data:
        await safe_answer(message, f"{ce('lock_shield')} ردّ على صورة بالأمر <code>/blur 14</code>.")
        return
    raw_r = (command.args or "").strip()
    radius = int(raw_r) if raw_r.isdigit() else 14
    out = await asyncio.to_thread(image_studio.apply_blur, data, radius)
    await message.answer_photo(BufferedInputFile(out, filename="blur.jpg"), caption=f"{ce('lock_shield')} تم التمويه (<code>{max(2, min(radius, 45))}</code>)")


@router.message(Command("bw"))
async def cmd_bw(message: Message, bot: Bot) -> None:
    if not image_studio.HAS_PILLOW:
        await safe_answer(message, f"{ce('scam_badge')} مكتبة Pillow غير مثبتة.")
        return
    data = await _download_replied_image_bytes(message, bot, allow_sticker=False)
    if not data:
        await safe_answer(message, f"{ce('shield_silver')} ردّ على صورة بالأمر <code>/bw</code>.")
        return
    out = await asyncio.to_thread(image_studio.apply_bw, data)
    await message.answer_photo(BufferedInputFile(out, filename="bw.jpg"))


@router.message(Command("circle"))
async def cmd_circle(message: Message, bot: Bot) -> None:
    if not image_studio.HAS_PILLOW:
        await safe_answer(message, f"{ce('scam_badge')} مكتبة Pillow غير مثبتة.")
        return
    data = await _download_replied_image_bytes(message, bot, allow_sticker=False)
    if not data:
        await safe_answer(message, f"{ce('dot_teal')} ردّ على صورة بالأمر <code>/circle</code>.")
        return
    out = await asyncio.to_thread(image_studio.apply_circle_crop, data)
    await message.answer_document(BufferedInputFile(out, filename="circle.png"))


@router.message(Command("wm"))
async def cmd_wm(message: Message, command: CommandObject, bot: Bot) -> None:
    if not image_studio.HAS_PILLOW:
        await safe_answer(message, f"{ce('scam_badge')} مكتبة Pillow غير مثبتة.")
        return
    data = await _download_replied_image_bytes(message, bot, allow_sticker=False)
    if not data:
        await safe_answer(message, f"{ce('badge_gold')} ردّ على صورة بالأمر <code>/wm النص</code>.")
        return
    wm_text = (command.args or "").strip() or (message.chat.title if message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP} else "DICTATOR")
    out = await asyncio.to_thread(image_studio.apply_watermark, data, wm_text or "DICTATOR")
    await message.answer_photo(BufferedInputFile(out, filename="watermarked.jpg"))


@router.message(Command("cert"))
async def cmd_cert(message: Message, bot: Bot) -> None:
    if not image_studio.HAS_PILLOW:
        await safe_answer(message, f"{ce('scam_badge')} مكتبة Pillow غير مثبتة.")
        return
    target = message.reply_to_message.from_user if message.reply_to_message and message.reply_to_message.from_user else message.from_user
    if not target:
        return
    status = "free"
    group_title = "BanShield AI"
    if message.chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}:
        group_title = message.chat.title or group_title
        status = "ban" if get_db().is_promoted(message.chat.id, target.id) else "free"
    av = await _download_user_avatar_bytes(bot, target.id)
    png = await asyncio.to_thread(image_studio.make_verify_badge, target.full_name, status, group_title, av)
    await message.answer_photo(BufferedInputFile(png, filename="verify_badge.png"))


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


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    text = (
        f"{ce('crest')} <b>أوامر {safe_name(BOT_NAME)} v13</b>\n\n"
        f"{ce('owner')} <b>عامة:</b>\n"
        f"{ce('dot_green')} <code>/start</code> — القائمة الرئيسية\n"
        f"{ce('dot_green')} <code>/dev</code> أو اكتب <b>مطور</b> — المطور\n"
        f"{ce('dot_green')} <code>/ai</code> — مساعد الذكاء الاصطناعي الأمني\n"
        f"{ce('dot_green')} <code>/id</code> أو <b>ايدي</b> — بطاقة الهوية والرسائل\n"
        f"{ce('dot_green')} <code>/ping</code> أو <b>بنج</b> — السرعة ومدة التشغيل\n"
        f"{ce('folder')} <code>/backup</code> و <code>/restore</code> — النسخ الاحتياطي\n"
        f"{ce('fire')} <code>/stats</code> | <code>/calc</code> | <code>/studio</code>\n\n"
        f"{ce('admin')} <b>إشراف المجموعات:</b>\n"
        f"{ce('gear')} <code>/panel</code> — لوحة التحكم\n"
        f"{ce('info')} <code>/info</code> | <code>/top</code> | <code>/report</code>\n"
        f"{ce('pin')} <code>/rules</code> | <code>/setrules</code> | <code>/delrules</code>\n"
        f"{ce('warn')} <code>/warn</code> | <code>/unwarn</code> | <code>/warns</code>\n"
        f"{ce('blocked')} <code>/mute</code> | <code>/unmute</code> | <code>/kick</code> | <code>/ban</code> | <code>/unban</code>\n"
        f"{ce('red_badge')} <code>/lock</code> | <code>/unlock</code> | <code>/purge</code>\n"
        f"{ce('free_solid')} <code>/wl</code> | <code>/unwl</code> | <code>/addword</code> | <code>/delword</code>\n"
        f"{ce('toggle')} <code>/poll</code> | <code>/pin</code> | <code>/unpin</code> | <code>/nick</code>\n"
        f"{ce('sparkle')} <b>استوديو الصور:</b> <code>/quote</code> | <code>/sticker</code> | <code>/toimg</code> | <code>/blur</code> | <code>/bw</code> | <code>/circle</code> | <code>/wm</code> | <code>/cert</code>\n\n"
        f"{ce('owner')} <b>المطور:</b> {DEV_NAME}"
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
    caption = build_home_caption(user.full_name)
    kb = build_home_keyboard(me.username or "")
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
    if action == "dev":
        await send_dev_card(callback.message, bot)
        return
    if action == "ping":
        counts = get_db().get_global_counts()
        await safe_edit_view(
            callback.message,
            f"{ce('bolt')} <b>حالة البوت (v10)</b>\n\n"
            f"{ce('clock_24')} <b>مدة التشغيل:</b> <code>{_format_uptime(time.monotonic() - BOT_START_TIME)}</code>\n"
            f"{ce('stats')} <b>المجموعات:</b> <b>{counts['groups']}</b> | <b>المرفوعون:</b> <b>{counts['promoted']}</b>\n"
            f"{ce('owner')} <b>المطور:</b> {DEV_NAME}",
            back_kb,
        )
        return
    if action == "back":
        ai_chat_users.discard(user.id)
        me = await bot.get_me()
        await safe_edit_view(callback.message, build_home_caption(user.full_name), build_home_keyboard(me.username or ""))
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
    if message.text and message.text.strip().lower() in {"بنج", "سرعة"}:
        await cmd_ping(message)
        return
    if message.text and message.text.strip().lower() in {"ايدي", "معرفي"}:
        await cmd_id(message, bot)
        return
    if message.text and message.text.strip().lower() in {"احصائيات", "الاحصائيات"}:
        await cmd_global_stats(message)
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
    if low_trigger in {"ايدي", "معرفي", "كشف"}:
        await cmd_id(message, bot)
        return
    if low_trigger in {"بنج", "سرعة"}:
        await cmd_ping(message)
        return
    if low_trigger in {"القوانين", "قوانين"}:
        await cmd_rules(message)
        return
    if low_trigger in {"التوب", "المتفاعلين"}:
        await cmd_top(message)
        return
    if low_trigger in {"معلومات", "حالة القروب"}:
        await cmd_groupinfo(message)
        return
    if low_trigger in {"ستوديو", "استوديو"}:
        await cmd_studio(message)
        return
    if low_trigger == "اقتباس" and message.reply_to_message:
        await cmd_quote(message, bot)
        return
    if low_trigger == "ملصق" and message.reply_to_message:
        await cmd_sticker(message, bot)
        return
    if low_trigger == "صورة" and message.reply_to_message and message.reply_to_message.sticker:
        await cmd_toimg(message, bot)
        return
    if low_trigger == "تمويه" and message.reply_to_message:
        await cmd_blur(message, CommandObject(prefix="/", command="blur", args="14"), bot)
        return
    if low_trigger == "رمادي" and message.reply_to_message:
        await cmd_bw(message, bot)
        return
    if low_trigger == "دائرة" and message.reply_to_message:
        await cmd_circle(message, bot)
        return
    if low_trigger == "شهادة":
        await cmd_cert(message, bot)
        return
    is_wl = get_db().is_whitelisted(chat_id, user.id)
    is_prom = get_db().is_promoted(chat_id, user.id)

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
            BotCommand(command="ai", description="مساعد الذكاء الاصطناعي الأمني"),
            BotCommand(command="backup", description="نسخة احتياطية لإعدادات مجموعاتك"),
            BotCommand(command="restore", description="استعادة نسخة احتياطية"),
            BotCommand(command="dev", description="المطور"),
            BotCommand(command="id", description="بطاقة الهوية"),
            BotCommand(command="ping", description="حالة وسرعة البوت"),
            BotCommand(command="stats", description="إحصائيات البوت"),
            BotCommand(command="studio", description="استوديو الصور (Pillow)"),
            BotCommand(command="quote", description="تحويل رسالة لصورة اقتباس"),
            BotCommand(command="sticker", description="تحويل صورة لملصق"),
            BotCommand(command="calc", description="آلة حاسبة سريعة"),
            BotCommand(command="help", description="عرض الأوامر"),
            BotCommand(command="cancel", description="إلغاء العملية الحالية"),
        ], scope=BotCommandScopeAllPrivateChats())
        await bot.set_my_commands([
            BotCommand(command="panel", description="لوحة تحكم المشرفين"),
            BotCommand(command="addword", description="إضافة كلمة ممنوعة"),
            BotCommand(command="delword", description="حذف كلمة ممنوعة"),
            BotCommand(command="words", description="عرض الكلمات الممنوعة"),
            BotCommand(command="wl", description="إضافة للقائمة البيضاء"),
            BotCommand(command="unwl", description="إزالة من القائمة البيضاء"),
            BotCommand(command="wllist", description="عرض القائمة البيضاء"),
            BotCommand(command="setlog", description="تحديد قناة السجل"),
            BotCommand(command="report", description="تقرير اليوم"),
            BotCommand(command="setwelcome", description="تعديل الترحيب"),
            BotCommand(command="dev", description="المطور"),
            BotCommand(command="id", description="بطاقة الهوية"),
            BotCommand(command="info", description="ملخص حماية المجموعة"),
            BotCommand(command="top", description="أكثر الأعضاء تفاعلاً"),
            BotCommand(command="rules", description="عرض القوانين"),
            BotCommand(command="warn", description="تحذير عضو"),
            BotCommand(command="mute", description="كتم عضو"),
            BotCommand(command="kick", description="طرد عضو"),
            BotCommand(command="ban", description="حظر عضو"),
            BotCommand(command="purge", description="مسح رسائل"),
            BotCommand(command="poll", description="إنشاء استفتاء"),
            BotCommand(command="pin", description="تثبيت رسالة"),
            BotCommand(command="nick", description="تغيير لقب عضو"),
            BotCommand(command="studio", description="استوديو الصور"),
            BotCommand(command="quote", description="صورة اقتباس من رسالة"),
            BotCommand(command="sticker", description="تحويل صورة لملصق"),
            BotCommand(command="blur", description="تمويه صورة"),
            BotCommand(command="cert", description="شهادة تحقق مصوّرة"),
            BotCommand(command="backup", description="إرسال نسخة احتياطية للخاص"),
        ], scope=BotCommandScopeAllGroupChats())
    except TelegramAPIError as err:
        logger.warning("Could not register commands: %s", err)


async def on_global_error(event: ErrorEvent) -> None:
    logger.exception("Unhandled error while handling update: %s", event.exception)


async def main() -> None:
    global db
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN environment variable is missing.")
    db = Database(DB_PATH)
    bot = Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(router)
    dp.errors.register(on_global_error)
    await setup_bot_profile(bot, token)
    await setup_bot_commands(bot)
    watcher = asyncio.create_task(expire_watcher_loop(bot))
    reporter = asyncio.create_task(daily_report_loop(bot))
    logger.info("Starting %s v13 (style=%s, icon=%s, custom_emoji=%s)", BOT_NAME, _SUPPORTS_BUTTON_STYLE, _SUPPORTS_BUTTON_ICON, USE_CUSTOM_EMOJI)
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        watcher.cancel()
        reporter.cancel()
        db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
