"""
BanShield Bot v6 (درع التحقق + السمعة + الكابتشا المتعددة + النسخ الاحتياطي)
================================================================

الجديد في v5:
    1. حل جذري لمشكلة إعادة المحاولة (/start):
       - يفرّق البوت بين /start العادي (القائمة الرئيسية) و/start بعد فشل الكابتشا
         أو انتهاء الجلسة (يعيد لك الكابتشا لنفس المجموعة فوراً!).
       - زر ملوّن [🔄 إعادة المحاولة الآن] يظهر مباشرة عند فشل الكابتشا أو الإلغاء.
    2. تنظيف تلقائي لرسائل التحقق داخل المجموعة:
       - يحفظ البوت معرّف رسالة الترحيب/التحقق الخاصة بالعضو (في SQLite) ويمسحها
         تلقائياً من المجموعة فور انتهاء التحقق (سواء نجح الرفع أو رُفض لأن الحساب غير مقيّد).
    3. مدة مؤقتة تلقائية للقب «محظور» (Auto-Expire):
       - مهمة خلفية تفحص المرفوعين وتنزّل المنتهية مدتهم تلقائياً مع تنبيه خاص.
       - قابلة للتغيير من /panel: دائم | 24 ساعة | 3 أيام | 7 أيام.
    4. وضع الطوارئ / قفل الدردشة (Lock Mode):
       - زر واحد في /panel يقفل أو يفتح رسائل أصحاب لقب «محظور» فوراً وقت السبام.
    5. فلتر الكلمات الممنوعة (/addword, /delword, /words).
    6. قناة/مجموعة سجل خارجية للأدمن (/setlog <chat_id> و /clearlog).
    7. عدّاد التفاعل النظيف (Trust Messages) للمرفوعين في قائمة /panel.
    8. جميع ميزات v4: الأزرار الملوّنة، صورة الترحيب، مساعد الحماية الذكي AI،
       فحص أمان الحساب، مولّد التماس @SpamBot، ودرع التصيّد والفلود.
"""

from __future__ import annotations

import asyncio
import html
import inspect
import json
import tempfile
import logging
import os
import random
import re
import sqlite3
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
    ChatPermissions,
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    MessageOriginUser,
)

# ---------------------------------------------------------------------------
# الإعدادات العامة
# ---------------------------------------------------------------------------

BOT_NAME = os.getenv("BOT_NAME", "درع التحقق | BanShield AI")
CUSTOM_TITLE = os.getenv("CUSTOM_TITLE", "محظور")
DB_PATH = Path(os.getenv("DB_PATH", "spam_title_bot.db"))
BANNER_PATH = Path(__file__).resolve().parent / "assets" / "bot_banner.jpg"
FORWARD_MAX_AGE_SECONDS = int(os.getenv("FORWARD_MAX_AGE_SECONDS", "180"))
SESSION_TTL_SECONDS = 600
FLOOD_MAX_MESSAGES = 5
FLOOD_WINDOW_SECONDS = 4.0
MAX_LINK_WARNINGS = 2
MUTE_ON_SPAM_HOURS = 24
COOLDOWN_SECONDS = 20
AI_COOLDOWN_SECONDS = 4.0
EXPIRE_OPTIONS_HOURS = (0, 24, 72, 168)  # 0 = دائم
TRUST_TARGET_OPTIONS = (0, 20, 50, 100)  # 0 = معطّل
CAPTCHA_MODE_OPTIONS = ("math", "emoji", "button")
CAPTCHA_MAX_TRIES_OPTIONS = (3, 5, 0)  # 0 = غير محدود
CAPTCHA_BAN_SECONDS = 3600  # ساعة حظر مؤقت عند استنفاذ المحاولات
SHORT_LINK_PATTERN = re.compile(
    r"(?i)(?:https?://)?(?:www\.)?(?:bit\.ly|tinyurl\.com|t\.co|goo\.gl|rb\.gy|is\.gd|cutt\.ly|ow\.ly|shorturl\.at|tiny\.cc|lnkd\.in|buff\.ly|rebrand\.ly|clck\.ru|vk\.cc|t\.me/\+|t\.me/joinchat/)[\w\-./?=&%+]*"
)
CAPTCHA_EMOJIS = (
    ("🛡️", "الدرع"),
    ("🔒", "القفل"),
    ("🔑", "المفتاح"),
    ("⚡", "البرق"),
    ("⭐", "النجمة"),
    ("🎯", "الهدف"),
    ("🚀", "الصاروخ"),
    ("💎", "الألماس"),
)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

AI_SYSTEM_PROMPT = (
    "أنت «درع التحقق AI»، مساعد أمني عربي متخصص حصرياً في:\n"
    "1. حماية حساب تلجرام من الاختراق والتصيد (Phishing).\n"
    "2. التحقق بخطوتين (2FA)، كلمة مرور السحابة، فحص الجلسات النشطة، والخصوصية.\n"
    "3. فهم قيود @SpamBot الرسمية وطريقة كتابة التماس (Appeal) مهذب لفك القيد.\n"
    "4. أمان المجموعات: كشف الروابط المشبوهة، السبام، البوتات الضارة، وصلاحيات المشرفين.\n"
    "قواعد صارمة:\n"
    "- أجب بالعربية الواضحة وباختصار (أقل من 180 كلمة).\n"
    "- إذا سأل المستخدم عن أي موضوع خارج حماية الحساب أو الأمان الرقمي أو تلجرام، "
    "ارفض بلطف في جملة واحدة: «أنا مساعد أمني مخصص فقط لحماية حسابات تلجرام، فك قيود @SpamBot، والخصوصية الرقمية.»\n"
    "- لا تطلب أبداً كلمة السر أو كود الدخول أو رقم البطاقة أو التوكن."
)

_SUPPORTS_BUTTON_STYLE = "style" in inspect.signature(InlineKeyboardButton).parameters

LINK_PATTERN = re.compile(
    r"(https?://\S+|www\.\S+|t\.me/\S+|tg://\S+|@[A-Za-z0-9_]{4,})",
    re.IGNORECASE,
)

PHISHING_PATTERNS = (
    r"bit\.ly/",
    r"tinyurl\.com/",
    r"cutt\.ly/",
    r"shorturl\.at/",
    r"free[-_]?premium",
    r"telegram[-_]?gift",
    r"tg[-_]?login",
    r"verify[-_]?account",
    r"claim[-_]?stars",
)
PHISHING_RE = re.compile("|".join(PHISHING_PATTERNS), re.IGNORECASE)

FREE_MARKERS = (
    "good news", "no limits", "free as a bird", "no restrictions",
    "أخبار سارة", "لا توجد قيود", "لا يوجد أي قيود", "غير مقيد", "غير مقيّد", "حر كالطائر",
    "bonne nouvelle", "aucune limite", "libre comme un oiseau", "pas de limite",
)

LIMITED_MARKERS = (
    "account is limited", "account was limited", "temporarily limited",
    "can only send messages to mutual", "while the account is limited",
    "some users are restricted", "released on", "unfortunately",
    "حسابك مقيّد", "حسابك مقيد", "تم تقييد", "حسابك محظور",
    "مقيّد مؤقت", "مقيد مؤقت", "يمكنك فقط إرسال الرسائل", "جهات الاتصال المتبادلة", "للأسف",
    "votre compte est limité", "compte limité", "limité temporairement", "contacts mutuels", "malheureusement",
)

SECURITY_CHECKLIST_ITEMS: tuple[tuple[str, str], ...] = (
    ("2fa", "تفعيل التحقق بخطوتين (2FA)"),
    ("sessions", "مراجعة الأجهزة والجلسات النشطة"),
    ("phone", "إخفاء رقم الهاتف (الخصوصية)"),
    ("groups", "تقييد من يستطيع إضافتك للمجموعات"),
    ("bots", "إيقاف البوتات غير الموثوقة"),
    ("email", "إضافة إيميل استرداد موثوق"),
)

SECURITY_TOPIC_KEYWORDS = (
    "حساب", "حماية", "أمان", "امان", "تهكير", "اختراق", "مسروق", "كود",
    "تحقق", "باسورد", "كلمة سر", "جلسة", "جلسات", "جهاز", "أجهزة", "رابط",
    "روابط", "تصيد", "فشنج", "احتيال", "نصب", "محظور", "مقيد", "مقيّد",
    "قيد", "حظر", "سبام", "خصوصية", "رقم", "هاتف", "تليجرام", "تلجرام",
    "فك", "التماس", "بوت", "مشرف", "مجموعة", "مجموعات", "2fa", "spambot",
    "spam", "ban", "limit", "limited", "phishing", "hack", "hacked", "scam",
    "session", "password", "code", "privacy", "security", "appeal", "link",
    "token", "bot", "admin", "verify", "telegram",
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("banshield_bot")

SpamCheckResult = Literal["limited", "free", "unknown"]
GroupMode = Literal["auto", "approval"]
ButtonStyleName = Literal["primary", "success", "danger"] | None


def btn(
    text: str,
    *,
    style: ButtonStyleName = None,
    callback_data: str | None = None,
    url: str | None = None,
) -> InlineKeyboardButton:
    kwargs: dict[str, object] = {"text": text}
    if callback_data is not None:
        kwargs["callback_data"] = callback_data
    if url is not None:
        kwargs["url"] = url
    if style is not None and _SUPPORTS_BUTTON_STYLE:
        kwargs["style"] = style
    return InlineKeyboardButton(**kwargs)  # type: ignore[arg-type]


def parse_verify_payload(payload: str) -> tuple[int, int | None] | None:
    """يحلل payload مثل verify_-100123456 أو verify_-100123456_78."""
    if not payload.startswith("verify_"):
        return None
    raw = payload.removeprefix("verify_")
    parts = raw.split("_")
    try:
        if len(parts) == 1:
            return int(parts[0]), None
        if len(parts) == 2:
            return int(parts[0]), int(parts[1])
    except ValueError:
        return None
    return None


# ---------------------------------------------------------------------------
# مساعد الحماية الذكي (AI)
# ---------------------------------------------------------------------------

def is_security_related(question: str) -> bool:
    q = question.lower()
    return any(kw in q for kw in SECURITY_TOPIC_KEYWORDS)


def offline_security_answer(question: str) -> str:
    q = question.lower()
    if not is_security_related(q):
        return (
            "🛡️ أنا مساعد أمني مخصص فقط لحماية حسابات تلجرام، فك قيود @SpamBot، "
            "والخصوصية الرقمية."
        )
    if any(k in q for k in ("spambot", "فك", "التماس", "appeal", "مقيد", "مقيّد", "سبام")):
        return (
            "🔓 <b>نصائح فك قيد @SpamBot:</b>\n"
            "• لا تبعث رسائل لأشخاص غير محفوظين أثناء فترة القيد.\n"
            "• افتح <b>@SpamBot</b> واضغط <code>/start</code> لمعرفة موعد انتهاء القيد.\n"
            "• استخدم زر <b>«📝 نموذج فك القيد»</b> من القائمة الرئيسية لإرسال التماس إنجليزي مهذب."
        )
    if any(k in q for k in ("اختراق", "تهكير", "مسروق", "جلس", "جهاز", "hack", "session", "كود")):
        return (
            "🚨 <b>لو تشك أن حسابك مخترق أو فيه جهاز غريب:</b>\n"
            "1. افتح <b>الإعدادات ← الأجهزة (Devices)</b> وانهِ كل الجلسات الغريبة فوراً.\n"
            "2. فعّل <b>التحقق بخطوتين (2FA)</b> بكلمة مرور قوية.\n"
            "3. لا تعطي كود الدخول لأي شخص أو بوت أبداً!"
        )
    if any(k in q for k in ("رابط", "تصيد", "نصب", "احتيال", "phish", "scam", "link")):
        return (
            "🔍 <b>كيف تكتشف الروابط المزيّفة؟</b>\n"
            "• تجاهل روابط «بريميوم مجاني» أو «هدايا نجوم» أو «تأكيد حسابك».\n"
            "• الروابط المختصرة (<code>bit.ly</code> / <code>tinyurl</code>) قد تخفي صفحات سرقة.\n"
            "• تلجرام الرسمي لا يطلب كود الدخول عبر موقع خارجي أبداً."
        )
    return (
        "🛡️ لحماية حسابك في تلجرام: فعّل <b>2FA</b> مع إيميل استرداد، "
        "أخفِ رقم هاتفك، وراقب <b>الأجهزة النشطة</b> أسبوعياً."
    )


async def ask_security_ai(question: str) -> str:
    cleaned = " ".join(question.strip().split())[:500]
    if not cleaned:
        return "اكتب سؤالك عن حماية حساب تلجرام أو فك قيد @SpamBot."
    if not is_security_related(cleaned):
        return (
            "🛡️ أنا مساعد أمني مخصص فقط لحماية حسابات تلجرام، فك قيود @SpamBot، "
            "والخصوصية الرقمية."
        )
    if not GEMINI_API_KEY:
        return offline_security_answer(cleaned)

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )
    payload = {
        "systemInstruction": {"parts": [{"text": AI_SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": cleaned}]}],
        "generationConfig": {"temperature": 0.35, "maxOutputTokens": 350},
    }
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as http:
            async with http.post(url, json=payload) as resp:
                if resp.status != 200:
                    return offline_security_answer(cleaned)
                data = await resp.json()
                candidates = data.get("candidates") or []
                if not candidates:
                    return offline_security_answer(cleaned)
                parts = (candidates[0].get("content") or {}).get("parts") or []
                text = "".join(p.get("text", "") for p in parts).strip()
                return html.escape(text[:1500]) if text else offline_security_answer(cleaned)
    except (aiohttp.ClientError, asyncio.TimeoutError, KeyError, ValueError):
        return offline_security_answer(cleaned)


def analyze_suspicious_link(text: str) -> str | None:
    if PHISHING_RE.search(text):
        return "رابط مختصر أو نمط تصيّد/احتيال محتمل"
    return None


# ---------------------------------------------------------------------------
# نماذج البيانات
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
    expire_hours: int = 0  # 0 = دائم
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


# ---------------------------------------------------------------------------
# قاعدة البيانات (SQLite) مع ترحيل تلقائي
# ---------------------------------------------------------------------------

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
                    chat_id         INTEGER PRIMARY KEY,
                    title           TEXT NOT NULL DEFAULT '',
                    mode            TEXT NOT NULL DEFAULT 'auto',
                    anti_flood      INTEGER NOT NULL DEFAULT 1,
                    anti_link       INTEGER NOT NULL DEFAULT 1,
                    welcome_enabled INTEGER NOT NULL DEFAULT 1,
                    lock_mode       INTEGER NOT NULL DEFAULT 0,
                    expire_hours    INTEGER NOT NULL DEFAULT 0,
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

                CREATE TABLE IF NOT EXISTS blacklist (
                    chat_id   INTEGER NOT NULL,
                    user_id   INTEGER NOT NULL,
                    reason    TEXT NOT NULL DEFAULT '',
                    banned_at INTEGER NOT NULL,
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

                CREATE TABLE IF NOT EXISTS whitelist (
                    chat_id   INTEGER NOT NULL,
                    user_id   INTEGER NOT NULL,
                    full_name TEXT NOT NULL DEFAULT '',
                    added_at  INTEGER NOT NULL,
                    PRIMARY KEY (chat_id, user_id)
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
                """
            )
            self._ensure_column("groups", "title", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column("groups", "welcome_enabled", "INTEGER NOT NULL DEFAULT 1")
            self._ensure_column("groups", "lock_mode", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column("groups", "expire_hours", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column("groups", "log_chat_id", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column("groups", "trust_target", "INTEGER NOT NULL DEFAULT 50")
            self._ensure_column("groups", "captcha_mode", "TEXT NOT NULL DEFAULT 'math'")
            self._ensure_column("groups", "captcha_max_tries", "INTEGER NOT NULL DEFAULT 3")
            self._ensure_column("groups", "block_forwards", "INTEGER NOT NULL DEFAULT 1")
            self._ensure_column("groups", "block_short_links", "INTEGER NOT NULL DEFAULT 1")
            self._ensure_column("groups", "welcome_text", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column("groups", "last_report_day", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column("promoted_users", "warnings", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column("promoted_users", "expires_at", "INTEGER NOT NULL DEFAULT 0")
            self._ensure_column("promoted_users", "msg_count", "INTEGER NOT NULL DEFAULT 0")

    def _ensure_column(self, table: str, column: str, definition: str) -> None:
        cols = {
            row["name"]
            for row in self.conn.execute(f"PRAGMA table_info({table})").fetchall()
        }
        if column not in cols:
            self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def upsert_group_title(self, chat_id: int, title: str) -> None:
        if not title:
            return
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO groups (chat_id, title, mode)
                VALUES (?, ?, 'auto')
                ON CONFLICT(chat_id) DO UPDATE SET title = excluded.title
                """,
                (chat_id, title[:120]),
            )

    def get_group(self, chat_id: int) -> GroupConfig:
        row = self.conn.execute(
            "SELECT * FROM groups WHERE chat_id = ?", (chat_id,)
        ).fetchone()
        if not row:
            with self.conn:
                self.conn.execute(
                    "INSERT OR IGNORE INTO groups (chat_id, mode) VALUES (?, 'auto')",
                    (chat_id,),
                )
            return GroupConfig(chat_id=chat_id, mode="auto")
        mode: GroupMode = "approval" if row["mode"] == "approval" else "auto"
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
            captcha_mode=str(row["captcha_mode"] if row["captcha_mode"] in CAPTCHA_MODE_OPTIONS else "math"),
            captcha_max_tries=int(row["captcha_max_tries"]),
            block_forwards=bool(row["block_forwards"]),
            block_short_links=bool(row["block_short_links"]),
            welcome_text=str(row["welcome_text"] or ""),
            last_report_day=str(row["last_report_day"] or ""),
            max_msgs=int(row["max_msgs"]),
            window_sec=float(row["window_sec"]),
        )

    def list_groups(self, limit: int = 12) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT chat_id, title, mode FROM groups ORDER BY rowid DESC LIMIT ?",
            (limit,),
        ).fetchall()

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
            self.conn.execute(
                f"UPDATE groups SET {field} = ? WHERE chat_id = ?", (value, chat_id)
            )

    def set_pending_prompt(self, chat_id: int, user_id: int, message_id: int) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO pending_prompts (chat_id, user_id, message_id, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET
                    message_id = excluded.message_id,
                    created_at = excluded.created_at
                """,
                (chat_id, user_id, message_id, int(time.time())),
            )

    def pop_pending_prompt(self, chat_id: int, user_id: int) -> int | None:
        row = self.conn.execute(
            "SELECT message_id FROM pending_prompts WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()
        if not row:
            return None
        with self.conn:
            self.conn.execute(
                "DELETE FROM pending_prompts WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            )
        return int(row["message_id"])

    def add_banned_word(self, chat_id: int, word: str) -> None:
        clean = word.strip().lower()[:60]
        if not clean:
            return
        with self.conn:
            self.conn.execute(
                "INSERT OR IGNORE INTO banned_words (chat_id, word) VALUES (?, ?)",
                (chat_id, clean),
            )

    def remove_banned_word(self, chat_id: int, word: str) -> bool:
        with self.conn:
            cur = self.conn.execute(
                "DELETE FROM banned_words WHERE chat_id = ? AND word = ?",
                (chat_id, word.strip().lower()),
            )
        return cur.rowcount > 0

    def list_banned_words(self, chat_id: int) -> list[str]:
        rows = self.conn.execute(
            "SELECT word FROM banned_words WHERE chat_id = ? ORDER BY word",
            (chat_id,),
        ).fetchall()
        return [str(r["word"]) for r in rows]

    def add_promoted(
        self, chat_id: int, user_id: int, full_name: str, approved_by: int, expire_hours: int
    ) -> None:
        now_ts = int(time.time())
        expires_at = (now_ts + expire_hours * 3600) if expire_hours > 0 else 0
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO promoted_users (chat_id, user_id, full_name, promoted_at, expires_at, approved_by, warnings, msg_count)
                VALUES (?, ?, ?, ?, ?, ?, 0, 0)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET
                    full_name = excluded.full_name,
                    promoted_at = excluded.promoted_at,
                    expires_at = excluded.expires_at,
                    approved_by = excluded.approved_by,
                    warnings = 0,
                    msg_count = 0
                """,
                (chat_id, user_id, full_name[:120], now_ts, expires_at, approved_by),
            )
            self._inc_stat(chat_id, "total_promoted")

    def get_expired_promotions(self, now_ts: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT chat_id, user_id, full_name FROM promoted_users "
            "WHERE expires_at > 0 AND expires_at <= ?",
            (now_ts,),
        ).fetchall()

    def increment_msg_count(self, chat_id: int, user_id: int) -> tuple[int, int]:
        with self.conn:
            self.conn.execute(
                "UPDATE promoted_users SET msg_count = msg_count + 1 "
                "WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            )
            row = self.conn.execute(
                "SELECT msg_count, warnings FROM promoted_users "
                "WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            ).fetchone()
        if not row:
            return 0, 0
        return int(row["msg_count"]), int(row["warnings"])

    def remove_promoted(self, chat_id: int, user_id: int, count_demote: bool = True) -> None:
        with self.conn:
            cur = self.conn.execute(
                "DELETE FROM promoted_users WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            )
            if count_demote and cur.rowcount > 0:
                self._inc_stat(chat_id, "total_demoted")

    def add_warning(self, chat_id: int, user_id: int) -> int:
        with self.conn:
            self.conn.execute(
                "UPDATE promoted_users SET warnings = warnings + 1 "
                "WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            )
            row = self.conn.execute(
                "SELECT warnings FROM promoted_users WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            ).fetchone()
        return int(row["warnings"]) if row else 1

    def is_promoted(self, chat_id: int, user_id: int) -> bool:
        return (
            self.conn.execute(
                "SELECT 1 FROM promoted_users WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            ).fetchone()
            is not None
        )

    def list_promoted(self, chat_id: int, limit: int = 30) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT user_id, full_name, promoted_at, expires_at, warnings, msg_count "
            "FROM promoted_users WHERE chat_id = ? ORDER BY promoted_at DESC LIMIT ?",
            (chat_id, limit),
        ).fetchall()

    def get_user_summary(self, user_id: int) -> dict[str, int]:
        promoted_cnt = self.conn.execute(
            "SELECT COUNT(*) AS c FROM promoted_users WHERE user_id = ?", (user_id,)
        ).fetchone()["c"]
        warnings_sum = self.conn.execute(
            "SELECT COALESCE(SUM(warnings), 0) AS s FROM promoted_users WHERE user_id = ?",
            (user_id,),
        ).fetchone()["s"]
        banned_cnt = self.conn.execute(
            "SELECT COUNT(*) AS c FROM blacklist WHERE user_id = ?", (user_id,)
        ).fetchone()["c"]
        msg_sum = self.conn.execute(
            "SELECT COALESCE(SUM(msg_count), 0) AS m FROM promoted_users WHERE user_id = ?",
            (user_id,),
        ).fetchone()["m"]
        return {
            "promoted_groups": int(promoted_cnt),
            "warnings": int(warnings_sum),
            "blacklisted_groups": int(banned_cnt),
            "clean_messages": int(msg_sum),
        }

    def toggle_checklist_item(self, user_id: int, item_key: str) -> bool:
        row = self.conn.execute(
            "SELECT checked FROM user_checklists WHERE user_id = ? AND item_key = ?",
            (user_id, item_key),
        ).fetchone()
        new_val = 0 if (row and row["checked"]) else 1
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO user_checklists (user_id, item_key, checked)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id, item_key) DO UPDATE SET checked = excluded.checked
                """,
                (user_id, item_key, new_val),
            )
        return bool(new_val)

    def get_checklist(self, user_id: int) -> set[str]:
        rows = self.conn.execute(
            "SELECT item_key FROM user_checklists WHERE user_id = ? AND checked = 1",
            (user_id,),
        ).fetchall()
        return {str(r["item_key"]) for r in rows}

    def add_blacklist(self, chat_id: int, user_id: int, reason: str) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO blacklist (chat_id, user_id, reason, banned_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET
                    reason = excluded.reason,
                    banned_at = excluded.banned_at
                """,
                (chat_id, user_id, reason[:200], int(time.time())),
            )

    def remove_blacklist(self, chat_id: int, user_id: int) -> bool:
        with self.conn:
            cur = self.conn.execute(
                "DELETE FROM blacklist WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            )
        return cur.rowcount > 0

    def is_blacklisted(self, chat_id: int, user_id: int) -> bool:
        return (
            self.conn.execute(
                "SELECT 1 FROM blacklist WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            ).fetchone()
            is not None
        )

    def is_proof_used(self, chat_id: int, user_id: int, origin_ts: int) -> bool:
        return (
            self.conn.execute(
                "SELECT 1 FROM used_proofs WHERE chat_id = ? AND user_id = ? AND origin_ts = ?",
                (chat_id, user_id, origin_ts),
            ).fetchone()
            is not None
        )

    def mark_proof_used(self, chat_id: int, user_id: int, origin_ts: int) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT OR IGNORE INTO used_proofs (chat_id, user_id, origin_ts) "
                "VALUES (?, ?, ?)",
                (chat_id, user_id, origin_ts),
            )

    def log_event(self, chat_id: int, user_id: int, action: str, detail: str = "") -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO audit_logs (chat_id, user_id, action, detail, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (chat_id, user_id, action[:40], detail[:120], int(time.time())),
            )

    def get_recent_logs(self, chat_id: int, limit: int = 10) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT user_id, action, detail, created_at FROM audit_logs "
            "WHERE chat_id = ? ORDER BY id DESC LIMIT ?",
            (chat_id, limit),
        ).fetchall()

    def _today_str(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def _inc_daily(self, chat_id: int, field: str, day: str | None = None, word: str | None = None) -> None:
        d = day or self._today_str()
        self.conn.execute(
            "INSERT OR IGNORE INTO daily_stats (chat_id, day) VALUES (?, ?)", (chat_id, d)
        )
        if field in {"verified", "rejected", "deleted", "warnings", "demoted"}:
            self.conn.execute(
                f"UPDATE daily_stats SET {field} = {field} + 1 WHERE chat_id = ? AND day = ?",
                (chat_id, d),
            )
        if word:
            row = self.conn.execute(
                "SELECT word_hits_json FROM daily_stats WHERE chat_id = ? AND day = ?",
                (chat_id, d),
            ).fetchone()
            try:
                hits = json.loads(row["word_hits_json"]) if row else {}
            except (ValueError, TypeError):
                hits = {}
            key = word.strip().lower()[:40]
            if key:
                hits[key] = int(hits.get(key, 0)) + 1
                self.conn.execute(
                    "UPDATE daily_stats SET word_hits_json = ? WHERE chat_id = ? AND day = ?",
                    (json.dumps(hits, ensure_ascii=False), chat_id, d),
                )

    def record_daily_event(self, chat_id: int, field: str, word: str | None = None) -> None:
        with self.conn:
            self._inc_daily(chat_id, field, word=word)

    def get_daily_stats(self, chat_id: int, day: str | None = None) -> dict:
        d = day or self._today_str()
        row = self.conn.execute(
            "SELECT * FROM daily_stats WHERE chat_id = ? AND day = ?", (chat_id, d)
        ).fetchone()
        if not row:
            return {"day": d, "verified": 0, "rejected": 0, "deleted": 0, "warnings": 0, "demoted": 0, "word_hits": {}}
        try:
            hits = json.loads(row["word_hits_json"]) or {}
        except (ValueError, TypeError):
            hits = {}
        return {
            "day": d,
            "verified": int(row["verified"]),
            "rejected": int(row["rejected"]),
            "deleted": int(row["deleted"]),
            "warnings": int(row["warnings"]),
            "demoted": int(row["demoted"]),
            "word_hits": hits,
        }

    def get_groups_for_daily_report(self, target_day: str) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT chat_id, title, log_chat_id FROM groups "
            "WHERE log_chat_id != 0 AND last_report_day < ?",
            (target_day,),
        ).fetchall()

    def add_whitelist(self, chat_id: int, user_id: int, full_name: str = "") -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO whitelist (chat_id, user_id, full_name, added_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET
                    full_name = excluded.full_name,
                    added_at = excluded.added_at
                """,
                (chat_id, user_id, full_name[:120], int(time.time())),
            )

    def remove_whitelist(self, chat_id: int, user_id: int) -> bool:
        with self.conn:
            cur = self.conn.execute(
                "DELETE FROM whitelist WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            )
        return cur.rowcount > 0

    def is_whitelisted(self, chat_id: int, user_id: int) -> bool:
        return (
            self.conn.execute(
                "SELECT 1 FROM whitelist WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            ).fetchone()
            is not None
        )

    def list_whitelist(self, chat_id: int, limit: int = 50) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT user_id, full_name, added_at FROM whitelist "
            "WHERE chat_id = ? ORDER BY added_at DESC LIMIT ?",
            (chat_id, limit),
        ).fetchall()

    def export_backup(self, chat_ids: list[int]) -> dict:
        if not chat_ids:
            return {"version": 6, "exported_at": int(time.time()), "groups": []}
        placeholders = ",".join("?" for _ in chat_ids)
        def fetch(table: str) -> list[dict]:
            rows = self.conn.execute(
                f"SELECT * FROM {table} WHERE chat_id IN ({placeholders})",
                chat_ids,
            ).fetchall()
            return [dict(r) for r in rows]
        return {
            "version": 6,
            "exported_at": int(time.time()),
            "groups": fetch("groups"),
            "promoted_users": fetch("promoted_users"),
            "banned_words": fetch("banned_words"),
            "whitelist": fetch("whitelist"),
            "blacklist": fetch("blacklist"),
            "stats": fetch("stats"),
            "daily_stats": fetch("daily_stats"),
        }

    def import_backup(self, data: dict, allowed_chat_ids: set[int]) -> dict[str, int]:
        counts = {"groups": 0, "promoted_users": 0, "banned_words": 0, "whitelist": 0, "blacklist": 0}
        with self.conn:
            for g in data.get("groups", []):
                cid = int(g.get("chat_id", 0))
                if cid not in allowed_chat_ids:
                    continue
                self.conn.execute(
                    """
                    INSERT INTO groups (chat_id, title, mode, anti_flood, anti_link, welcome_enabled,
                        lock_mode, expire_hours, log_chat_id, trust_target, captcha_mode,
                        captcha_max_tries, block_forwards, block_short_links, welcome_text,
                        last_report_day, max_msgs, window_sec)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(chat_id) DO UPDATE SET
                        title=excluded.title, mode=excluded.mode, anti_flood=excluded.anti_flood,
                        anti_link=excluded.anti_link, welcome_enabled=excluded.welcome_enabled,
                        lock_mode=excluded.lock_mode, expire_hours=excluded.expire_hours,
                        log_chat_id=excluded.log_chat_id, trust_target=excluded.trust_target,
                        captcha_mode=excluded.captcha_mode, captcha_max_tries=excluded.captcha_max_tries,
                        block_forwards=excluded.block_forwards, block_short_links=excluded.block_short_links,
                        welcome_text=excluded.welcome_text, last_report_day=excluded.last_report_day,
                        max_msgs=excluded.max_msgs, window_sec=excluded.window_sec
                    """,
                    (
                        cid, str(g.get("title", "")), str(g.get("mode", "auto")),
                        int(g.get("anti_flood", 1)), int(g.get("anti_link", 1)),
                        int(g.get("welcome_enabled", 1)), int(g.get("lock_mode", 0)),
                        int(g.get("expire_hours", 0)), int(g.get("log_chat_id", 0)),
                        int(g.get("trust_target", 50)), str(g.get("captcha_mode", "math")),
                        int(g.get("captcha_max_tries", 3)), int(g.get("block_forwards", 1)),
                        int(g.get("block_short_links", 1)), str(g.get("welcome_text", "")),
                        str(g.get("last_report_day", "")), int(g.get("max_msgs", 5)),
                        float(g.get("window_sec", 4.0)),
                    ),
                )
                counts["groups"] += 1
            for p in data.get("promoted_users", []):
                cid = int(p.get("chat_id", 0))
                if cid not in allowed_chat_ids:
                    continue
                self.conn.execute(
                    "INSERT OR REPLACE INTO promoted_users (chat_id, user_id, full_name, promoted_at, expires_at, approved_by, warnings, msg_count) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (cid, int(p["user_id"]), str(p.get("full_name", "")), int(p.get("promoted_at", 0)), int(p.get("expires_at", 0)), int(p.get("approved_by", 0)), int(p.get("warnings", 0)), int(p.get("msg_count", 0))),
                )
                counts["promoted_users"] += 1
            for w in data.get("banned_words", []):
                cid = int(w.get("chat_id", 0))
                if cid not in allowed_chat_ids:
                    continue
                self.conn.execute("INSERT OR IGNORE INTO banned_words (chat_id, word) VALUES (?, ?)", (cid, str(w["word"]).lower()[:60]))
                counts["banned_words"] += 1
            for wl in data.get("whitelist", []):
                cid = int(wl.get("chat_id", 0))
                if cid not in allowed_chat_ids:
                    continue
                self.conn.execute("INSERT OR REPLACE INTO whitelist (chat_id, user_id, full_name, added_at) VALUES (?, ?, ?, ?)", (cid, int(wl["user_id"]), str(wl.get("full_name", "")), int(wl.get("added_at", 0))))
                counts["whitelist"] += 1
            for b in data.get("blacklist", []):
                cid = int(b.get("chat_id", 0))
                if cid not in allowed_chat_ids:
                    continue
                self.conn.execute("INSERT OR REPLACE INTO blacklist (chat_id, user_id, reason, banned_at) VALUES (?, ?, ?, ?)", (cid, int(b["user_id"]), str(b.get("reason", "")), int(b.get("banned_at", 0))))
                counts["blacklist"] += 1
        return counts

    def _inc_stat(self, chat_id: int, field: str) -> None:
        self.conn.execute("INSERT OR IGNORE INTO stats (chat_id) VALUES (?)", (chat_id,))
        self.conn.execute(
            f"UPDATE stats SET {field} = {field} + 1 WHERE chat_id = ?", (chat_id,)
        )
        daily_map = {
            "total_promoted": "verified",
            "total_rejected": "rejected",
            "total_demoted": "demoted",
            "total_spam": "deleted",
        }
        if field in daily_map:
            self._inc_daily(chat_id, daily_map[field])

    def inc_stat(self, chat_id: int, field: str) -> None:
        if field in {"total_promoted", "total_rejected", "total_demoted", "total_spam"}:
            with self.conn:
                self._inc_stat(chat_id, field)

    def get_stats(self, chat_id: int) -> dict[str, int]:
        row = self.conn.execute(
            "SELECT * FROM stats WHERE chat_id = ?", (chat_id,)
        ).fetchone()
        active = self.conn.execute(
            "SELECT COUNT(*) AS c FROM promoted_users WHERE chat_id = ?", (chat_id,)
        ).fetchone()["c"]
        banned = self.conn.execute(
            "SELECT COUNT(*) AS c FROM blacklist WHERE chat_id = ?", (chat_id,)
        ).fetchone()["c"]
        if not row:
            return {
                "active": int(active),
                "blacklisted": int(banned),
                "total_promoted": 0,
                "total_rejected": 0,
                "total_demoted": 0,
                "total_spam": 0,
            }
        return {
            "active": int(active),
            "blacklisted": int(banned),
            "total_promoted": int(row["total_promoted"]),
            "total_rejected": int(row["total_rejected"]),
            "total_demoted": int(row["total_demoted"]),
            "total_spam": int(row["total_spam"]),
        }

    def close(self) -> None:
        self.conn.close()


# ---------------------------------------------------------------------------
# دوال مساعدة
# ---------------------------------------------------------------------------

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
    return any(
        ent.type in {"url", "text_link", "mention", "text_mention"}
        for ent in entities
    )


def find_banned_word(text: str, words: list[str]) -> str | None:
    if not text or not words:
        return None
    low = text.lower()
    for w in words:
        if w in low:
            return w
    return None


def safe_name(name: str) -> str:
    return html.escape(name or "عضو")


def short_excerpt(text: str, max_len: int = 180) -> str:
    cleaned = " ".join(text.split())
    return cleaned if len(cleaned) <= max_len else cleaned[: max_len - 1] + "…"


def fmt_time_ago(ts: int) -> str:
    diff = max(0, int(time.time()) - ts)
    if diff < 60:
        return f"منذ {diff}ث"
    if diff < 3600:
        return f"منذ {diff // 60}د"
    if diff < 86400:
        return f"منذ {diff // 3600}س"
    return f"منذ {diff // 86400}ي"


def fmt_expire_label(hours: int) -> str:
    if hours <= 0:
        return "دائم ♾️"
    if hours == 24:
        return "24 ساعة"
    if hours == 72:
        return "3 أيام"
    if hours == 168:
        return "7 أيام"
    return f"{hours}س"


def has_short_link(text: str) -> bool:
    return bool(text and SHORT_LINK_PATTERN.search(text))


def is_forwarded_message(message: Message) -> bool:
    return getattr(message, "forward_origin", None) is not None


def fmt_trust_label(target: int) -> str:
    return "معطّل" if target <= 0 else f"{target} رسالة"


def fmt_captcha_mode_label(mode: str) -> str:
    return {"math": "حسابية ➕", "emoji": "إيموجي 🎯", "button": "زر واحد ✅"}.get(mode, "حسابية ➕")


def fmt_captcha_tries_label(tries: int) -> str:
    return "غير محدود" if tries <= 0 else f"{tries} محاولات"


def format_daily_report(chat_id: int, day: str) -> str:
    cfg = get_db().get_group(chat_id)
    d = get_db().get_daily_stats(chat_id, day)
    hits = d["word_hits"]
    if hits:
        top = sorted(hits.items(), key=lambda kv: kv[1], reverse=True)[:5]
        words_txt = "، ".join(f"{safe_name(k)} ({v})" for k, v in top)
    else:
        words_txt = "لا يوجد"
    return (
        f"📅 <b>التقرير اليومي — {safe_name(cfg.title or str(chat_id))}</b>\n"
        f"🗓️ التاريخ: <code>{day}</code>\n\n"
        f"• تحقق ناجح (مقيّد حقيقي): <b>{d['verified']}</b>\n"
        f"• مرفوض (غير مقيّد / كذب): <b>{d['rejected']}</b>\n"
        f"• رسائل محذوفة / سبام: <b>{d['deleted']}</b>\n"
        f"• إنذارات مسجّلة: <b>{d['warnings']}</b>\n"
        f"• تنزيل / رفع ثقة: <b>{d['demoted']}</b>\n"
        f"• أكثر الكلمات الممنوعة تكراراً: <b>{words_txt}</b>"
    )


def make_captcha(mode: str = "math") -> tuple[str, int, InlineKeyboardMarkup]:
    if mode == "button":
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[[btn("✅ أنا إنسان حقيقي", style="success", callback_data="cap:1")]]
        )
        return "اضغط الزر الأخضر بالأسفل لتأكيد أنك إنسان حقيقي:", 1, keyboard
    if mode == "emoji":
        chosen = random.sample(CAPTCHA_EMOJIS, 4)
        target_idx = random.randint(0, 3)
        target_emoji, target_label = chosen[target_idx]
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [btn(chosen[i][0], style="primary", callback_data=f"cap:{i + 1}") for i in range(4)]
            ]
        )
        return f"اختر رمز <b>{target_label}</b> ({target_emoji}) لتأكيد أنك إنسان:", target_idx + 1, keyboard
    a = random.randint(2, 9)
    b = random.randint(2, 9)
    answer = a + b
    options = {answer}
    while len(options) < 4:
        candidate = answer + random.choice([-3, -2, -1, 1, 2, 3, 4])
        if candidate > 0:
            options.add(candidate)
    shuffled = list(options)
    random.shuffle(shuffled)
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [btn(str(opt), style="primary", callback_data=f"cap:{opt}") for opt in shuffled]
        ]
    )
    return f"كم ناتج: <b>{a} + {b}</b> ؟", answer, keyboard


# ---------------------------------------------------------------------------
# الحالة المؤقتة في الذاكرة
# ---------------------------------------------------------------------------

sessions: dict[int, VerifySession] = {}
pending_retry: dict[int, tuple[int, int | None]] = {}  # user_id -> (chat_id, msg_id)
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


async def cleanup_group_prompt(
    bot: Bot, chat_id: int, user_id: int, fallback_msg_id: int | None = None
) -> None:
    """يحذف رسالة الترحيب/التحقق الخاصة بالعضو من المجموعة تلقائياً."""
    msg_id = get_db().pop_pending_prompt(chat_id, user_id) or fallback_msg_id
    if not msg_id:
        return
    try:
        await bot.delete_message(chat_id=chat_id, message_id=msg_id)
    except TelegramAPIError:
        pass


async def send_log_to_channel(bot: Bot, chat_id: int, text: str) -> None:
    cfg = get_db().get_group(chat_id)
    if not cfg.log_chat_id:
        return
    try:
        await bot.send_message(
            cfg.log_chat_id,
            f"🛡️ <b>[{safe_name(cfg.title or str(chat_id))}]</b>\n{text}",
        )
    except TelegramAPIError as err:
        logger.warning("Failed sending to log chat %s: %s", cfg.log_chat_id, err)


# ---------------------------------------------------------------------------
# القوائم والأزرار الملوّنة
# ---------------------------------------------------------------------------

def build_home_caption(user_name: str) -> str:
    ai_badge = "Gemini AI" if GEMINI_API_KEY else "الوضع الذكي المدمج"
    return (
        f"🛡️ <b>مرحباً {safe_name(user_name)} في {safe_name(BOT_NAME)}!</b>\n\n"
        "حارس مجموعتك ومستشارك الشخصي لـ <b>حماية حساب تلجرام</b> و<b>التحقق التلقائي من @SpamBot</b>.\n\n"
        "✨ <b>أبرز الخدمات:</b>\n"
        f"• تحقق ورفع تلقائي بلقب <b>«{CUSTOM_TITLE}»</b> بدون انتظار مشرفين.\n"
        f"• مساعد ذكاء اصطناعي أمني ({ai_badge}) لحماية الحساب فقط.\n"
        "• فحص أمان حسابك + نموذج فك قيد رسمي + حماية المجموعات 24/7.\n\n"
        "👇 <b>اختر الخدمة من الأزرار الملوّنة:</b>"
    )


def build_home_keyboard(bot_username: str) -> InlineKeyboardMarkup:
    add_url = f"https://t.me/{bot_username}?startgroup=true"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [btn("🚀 ابدأ التحقق التلقائي الآن", style="success", callback_data="home:pick_group")],
            [btn("🤖 مساعد الحماية الذكي (AI)", style="primary", callback_data="home:ai")],
            [
                btn("🔐 فحص أمان حسابي", style="primary", callback_data="home:checklist"),
                btn("📝 نموذج فك القيد", style="primary", callback_data="home:appeal"),
            ],
            [
                btn("📊 حالتي", style="primary", callback_data="home:profile"),
                btn("❓ كيف يشتغل؟", style="primary", callback_data="home:guide"),
            ],
            [
                btn("➕ أضفني لمجموعتك", style="success", url=add_url),
                btn("🤖 @SpamBot", style="danger", url="https://t.me/SpamBot"),
            ],
        ]
    )


def build_checklist_view(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    checked = get_db().get_checklist(user_id)
    total = len(SECURITY_CHECKLIST_ITEMS)
    done = sum(1 for key, _ in SECURITY_CHECKLIST_ITEMS if key in checked)
    pct = int((done / total) * 100) if total else 0
    level = "ممتاز 🔥" if pct >= 85 else ("جيد 👍" if pct >= 50 else "يحتاج تحسين ⚠️")
    text = (
        "🔐 <b>فحص أمان حسابك في تلجرام</b>\n\n"
        f"• التقييم الحالي: <b>{done}/{total} ({pct}%) — {level}</b>\n\n"
        "اضغط على كل خطوة بعد تنفيذها لتحديث نقاط أمان حسابك:"
    )
    rows: list[list[InlineKeyboardButton]] = [
        [
            btn(
                f"{'✅' if key in checked else '⬜'} {label}",
                style="success" if key in checked else "primary",
                callback_data=f"chk:{key}",
            )
        ]
        for key, label in SECURITY_CHECKLIST_ITEMS
    ]
    rows.append([btn("⬅️ رجوع للرئيسية", style="primary", callback_data="home:back")])
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


def build_panel_view(chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_db().get_group(chat_id)
    stats = get_db().get_stats(chat_id)
    words_cnt = len(get_db().list_banned_words(chat_id))
    mode_txt = "⚡ تلقائي بعد الدليل" if cfg.mode == "auto" else "🛡️ بموافقة أدمن"
    log_txt = f"مضبوط ({cfg.log_chat_id})" if cfg.log_chat_id else "غير مضبوط"

    text = (
        f"⚙️ <b>لوحة تحكم {safe_name(BOT_NAME)}</b>\n"
        f"• المجموعة: <b>{safe_name(cfg.title or str(chat_id))}</b>\n\n"
        f"• وضع القبول: <b>{mode_txt}</b> | الثقة التلقائية: <b>{fmt_trust_label(cfg.trust_target)}</b>\n"
        f"• الكابتشا: <b>{fmt_captcha_mode_label(cfg.captcha_mode)}</b> | الحد: <b>{fmt_captcha_tries_label(cfg.captcha_max_tries)}</b>\n"
        f"• مدة اللقب: <b>{fmt_expire_label(cfg.expire_hours)}</b> | الطوارئ: <b>{'🔒 مقفول' if cfg.lock_mode else '🔓 مفتوح'}</b>\n"
        f"• الروابط المختصرة: <b>{'✅' if cfg.block_short_links else '⏸️'}</b> | التحويلات: <b>{'✅' if cfg.block_forwards else '⏸️'}</b>\n"
        f"• الترحيب: <b>{'✅' if cfg.welcome_enabled else '⏸️'}</b> | "
        f"الروابط: <b>{'✅' if cfg.anti_link else '⏸️'}</b> | "
        f"التكرار: <b>{'✅' if cfg.anti_flood else '⏸️'}</b>\n"
        f"• كلمات ممنوعة: <b>{words_cnt}</b> | القائمة البيضاء: <b>{len(get_db().list_whitelist(chat_id))}</b> | السجل: <b>{log_txt}</b>\n"
        f"• المرفوعون حالياً: <b>{stats['active']}</b> | القائمة السوداء: <b>{stats['blacklisted']}</b>"
    )

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                btn(
                    f"الوضع: {'تلقائي ⚡' if cfg.mode == 'auto' else 'أدمن 🛡️'}",
                    style="success" if cfg.mode == "auto" else "primary",
                    callback_data="pnl:mode",
                ),
                btn(
                    f"المدة: {fmt_expire_label(cfg.expire_hours)}",
                    style="primary",
                    callback_data="pnl:expire",
                ),
            ],
            [
                btn(
                    f"الثقة: {fmt_trust_label(cfg.trust_target)}",
                    style="success" if cfg.trust_target > 0 else "primary",
                    callback_data="pnl:trust",
                ),
                btn(
                    f"الكابتشا: {fmt_captcha_mode_label(cfg.captcha_mode)}",
                    style="primary",
                    callback_data="pnl:capmode",
                ),
            ],
            [
                btn(
                    f"محاولات: {fmt_captcha_tries_label(cfg.captcha_max_tries)}",
                    style="primary",
                    callback_data="pnl:captries",
                ),
                btn(
                    f"الطوارئ: {'🔒 مقفول' if cfg.lock_mode else '🔓 مفتوح'}",
                    style="danger" if cfg.lock_mode else "success",
                    callback_data="pnl:lock",
                ),
            ],
            [
                btn(
                    f"المختصرة: {'✅' if cfg.block_short_links else '⏸️'}",
                    style="success" if cfg.block_short_links else "danger",
                    callback_data="pnl:shortlinks",
                ),
                btn(
                    f"التحويلات: {'✅' if cfg.block_forwards else '⏸️'}",
                    style="success" if cfg.block_forwards else "danger",
                    callback_data="pnl:forwards",
                ),
            ],
            [
                btn(
                    f"الترحيب: {'✅' if cfg.welcome_enabled else '⏸️'}",
                    style="success" if cfg.welcome_enabled else "danger",
                    callback_data="pnl:welcome",
                ),
                btn(
                    f"الروابط: {'✅' if cfg.anti_link else '⏸️'}",
                    style="success" if cfg.anti_link else "danger",
                    callback_data="pnl:antilink",
                ),
            ],
            [
                btn(
                    f"التكرار: {'✅' if cfg.anti_flood else '⏸️'}",
                    style="success" if cfg.anti_flood else "danger",
                    callback_data="pnl:antiflood",
                ),
                btn("📅 تقرير اليوم", style="primary", callback_data="pnl:daily"),
            ],
            [
                btn("📋 المرفوعون", style="primary", callback_data="pnl:list"),
                btn("📊 الإحصائيات", style="primary", callback_data="pnl:stats"),
            ],
            [
                btn("📜 سجل العمليات", style="primary", callback_data="pnl:logs"),
                btn("📌 نشر زر التحقق", style="success", callback_data="pnl:publish"),
            ],
            [btn("✖️ إغلاق اللوحة", style="danger", callback_data="pnl:close")],
        ]
    )
    return text, keyboard


def build_verify_button_markup(
    bot_username: str, chat_id: int, group_msg_id: int | None = None
) -> InlineKeyboardMarkup:
    suffix = f"{chat_id}_{group_msg_id}" if group_msg_id else str(chat_id)
    deep_link = f"https://t.me/{bot_username}?start=verify_{suffix}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                btn(
                    f"🔐 ابدأ التحقق التلقائي واحصل على لقب «{CUSTOM_TITLE}»",
                    style="success",
                    url=deep_link,
                )
            ]
        ]
    )


# ---------------------------------------------------------------------------
# دوال مساعدة لصلاحيات تلجرام
# ---------------------------------------------------------------------------

async def is_group_admin(bot: Bot, chat_id: int, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id, user_id)
    except TelegramAPIError:
        return False
    return member.status in {ChatMemberStatus.CREATOR, ChatMemberStatus.ADMINISTRATOR}


async def check_bot_permissions(bot: Bot, chat_id: int) -> list[str]:
    missing: list[str] = []
    try:
        me = await bot.get_me()
        member = await bot.get_chat_member(chat_id, me.id)
    except TelegramAPIError:
        return ["تعذر قراءة صلاحيات البوت في المجموعة"]
    if member.status != ChatMemberStatus.ADMINISTRATOR:
        return ["يجب رفع البوت كمشرف (Admin) أولاً"]
    if not getattr(member, "can_promote_members", False):
        missing.append("إضافة مشرفين جدد")
    if not getattr(member, "can_delete_messages", False):
        missing.append("حذف الرسائل")
    if not getattr(member, "can_restrict_members", False):
        missing.append("حظر / تقييد الأعضاء")
    return missing


async def promote_with_banned_title(
    bot: Bot,
    chat_id: int,
    user_id: int,
    full_name: str,
    approved_by: int,
) -> tuple[bool, str]:
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        if member.status in {ChatMemberStatus.CREATOR, ChatMemberStatus.ADMINISTRATOR}:
            return False, "أنت مشرف بالفعل في هذه المجموعة."

        await bot.promote_chat_member(
            chat_id=chat_id,
            user_id=user_id,
            is_anonymous=False,
            can_manage_chat=True,
            can_delete_messages=False,
            can_manage_video_chats=False,
            can_restrict_members=False,
            can_promote_members=False,
            can_change_info=False,
            can_invite_users=False,
            can_post_stories=False,
            can_edit_stories=False,
            can_delete_stories=False,
            can_pin_messages=False,
            can_manage_topics=False,
        )
        await bot.set_chat_administrator_custom_title(
            chat_id=chat_id, user_id=user_id, custom_title=CUSTOM_TITLE
        )
    except TelegramBadRequest as err:
        logger.warning("Failed to promote %s in %s: %s", user_id, chat_id, err)
        return False, "تعذر الرفع. تأكد أن البوت مشرف وله صلاحية «إضافة مشرفين جدد»."
    except TelegramForbiddenError:
        return False, "تم طرد البوت أو سُحبت منه الصلاحيات."

    cfg = get_db().get_group(chat_id)
    get_db().add_promoted(chat_id, user_id, full_name, approved_by, cfg.expire_hours)
    who = "تلقائي" if approved_by == 0 else f"بواسطة مشرف ({approved_by})"
    detail = f"{full_name} ({who} | {fmt_expire_label(cfg.expire_hours)})"
    get_db().log_event(chat_id, user_id, "رفع لقب", detail)
    await send_log_to_channel(bot, chat_id, f"✅ رفع <b>{safe_name(full_name)}</b> — {who}")
    return True, f"تم التحقق بنجاح ورفعك بلقب «{CUSTOM_TITLE}» ({fmt_expire_label(cfg.expire_hours)})!"


async def demote_from_title(
    bot: Bot, chat_id: int, user_id: int, reason: str = "تنزيل يدوي"
) -> bool:
    try:
        await bot.promote_chat_member(
            chat_id=chat_id,
            user_id=user_id,
            is_anonymous=False,
            can_manage_chat=False,
            can_delete_messages=False,
            can_manage_video_chats=False,
            can_restrict_members=False,
            can_promote_members=False,
            can_change_info=False,
            can_invite_users=False,
            can_post_stories=False,
            can_edit_stories=False,
            can_delete_stories=False,
            can_pin_messages=False,
            can_manage_topics=False,
        )
    except TelegramAPIError:
        return False
    get_db().remove_promoted(chat_id, user_id, count_demote=True)
    get_db().log_event(chat_id, user_id, "تنزيل لقب", reason)
    await send_log_to_channel(bot, chat_id, f"⬇️ تنزيل <code>{user_id}</code> — {safe_name(reason)}")
    return True


async def punish_spammer(bot: Bot, message: Message, user_id: int, reason: str) -> None:
    chat_id = message.chat.id
    try:
        await message.delete()
    except TelegramAPIError:
        pass
    await demote_from_title(bot, chat_id, user_id, reason=reason)
    get_db().add_blacklist(chat_id, user_id, reason)
    get_db().inc_stat(chat_id, "total_spam")
    get_db().log_event(chat_id, user_id, "حظر سبام", reason)
    await send_log_to_channel(bot, chat_id, f"🚫 حظر سبام <code>{user_id}</code> — {safe_name(reason)}")

    until = datetime.now(timezone.utc) + timedelta(hours=MUTE_ON_SPAM_HOURS)
    try:
        await bot.restrict_chat_member(
            chat_id=chat_id,
            user_id=user_id,
            permissions=ChatPermissions(can_send_messages=False),
            until_date=until,
        )
    except TelegramAPIError:
        pass

    name = safe_name(message.from_user.full_name if message.from_user else str(user_id))
    try:
        await bot.send_message(
            chat_id,
            f"🚫 تم تنزيل <b>{name}</b> من لقب «{CUSTOM_TITLE}» وتقييده {MUTE_ON_SPAM_HOURS} ساعة.\nالسبب: {safe_name(reason)}",
        )
    except TelegramAPIError:
        pass


async def start_verification_session(
    message_or_cb: Message | CallbackQuery,
    bot: Bot,
    user_id: int,
    chat_id: int,
    group_prompt_msg_id: int | None = None,
    bypass_cooldown: bool = False,
) -> None:
    ai_chat_users.discard(user_id)
    now = time.time()
    target_msg = (
        message_or_cb.message
        if isinstance(message_or_cb, CallbackQuery)
        else message_or_cb
    )
    if not target_msg:
        return

    async def reply(text: str, reply_markup: InlineKeyboardMarkup | None = None) -> None:
        if isinstance(message_or_cb, CallbackQuery):
            try:
                await target_msg.edit_caption(caption=text, reply_markup=reply_markup)
                return
            except TelegramBadRequest:
                pass
            try:
                await target_msg.edit_text(text=text, reply_markup=reply_markup)
                return
            except TelegramBadRequest:
                pass
        await target_msg.answer(text=text, reply_markup=reply_markup)

    if not bypass_cooldown:
        last_req = request_cooldown.get((chat_id, user_id), 0.0)
        if now - last_req < COOLDOWN_SECONDS:
            wait = int(COOLDOWN_SECONDS - (now - last_req))
            await reply(f"⏳ يرجى الانتظار <b>{wait} ثانية</b> قبل إعادة المحاولة.")
            return
    request_cooldown[(chat_id, user_id)] = now

    ban_until = captcha_ban_until.get((chat_id, user_id), 0.0)
    if now < ban_until:
        rem_min = max(1, int((ban_until - now) // 60) + 1)
        pending_retry.pop(user_id, None)
        await reply(f"⏳ تم إيقاف التحقق مؤقتاً بعد تكرار الإجابات الخاطئة. حاول بعد <b>{rem_min} دقيقة</b>.")
        return

    if get_db().is_blacklisted(chat_id, user_id):
        await cleanup_group_prompt(bot, chat_id, user_id, group_prompt_msg_id)
        pending_retry.pop(user_id, None)
        await reply("🚫 لا يمكنك طلب اللقب في هذه المجموعة لأنك في القائمة السوداء.")
        return

    if get_db().is_promoted(chat_id, user_id):
        await cleanup_group_prompt(bot, chat_id, user_id, group_prompt_msg_id)
        pending_retry.pop(user_id, None)
        await reply(f"✅ لديك بالفعل لقب «{CUSTOM_TITLE}» في هذه المجموعة!")
        return

    try:
        member = await bot.get_chat_member(chat_id, user_id)
    except TelegramAPIError:
        await reply("⚠️ تعذر التحقق من وجودك داخل هذه المجموعة.")
        return

    if member.status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}:
        await reply("⚠️ يجب أن تكون عضواً داخل المجموعة أولاً ثم أعد المحاولة.")
        return
    if member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}:
        await cleanup_group_prompt(bot, chat_id, user_id, group_prompt_msg_id)
        await reply("🛡️ أنت مشرف بالفعل في هذه المجموعة.")
        return

    cfg = get_db().get_group(chat_id)
    prompt, answer, keyboard = make_captcha(cfg.captcha_mode)
    sessions[user_id] = VerifySession(
        user_id=user_id,
        chat_id=chat_id,
        step="captcha",
        captcha_answer=answer,
        expires_at=now + SESSION_TTL_SECONDS,
        group_prompt_msg_id=group_prompt_msg_id,
    )
    pending_retry.pop(user_id, None)
    cfg = get_db().get_group(chat_id)
    grp_label = safe_name(cfg.title or str(chat_id))
    await reply(
        f"🔐 <b>التحقق التلقائي لمجموعة: {grp_label}</b>\n\n"
        f"<b>الخطوة 1 من 2 — كابتشا ضد البوتات:</b>\n{prompt}",
        reply_markup=keyboard,
    )


# ---------------------------------------------------------------------------
# الترحيب بالأعضاء الجدد
# ---------------------------------------------------------------------------

@router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.new_chat_members,
)
async def on_new_members(message: Message) -> None:
    if message.chat.title:
        get_db().upsert_group_title(message.chat.id, message.chat.title)
    cfg = get_db().get_group(message.chat.id)
    if not cfg.welcome_enabled:
        return

    for member in message.new_chat_members or []:
        if (
            member.is_bot
            or get_db().is_blacklisted(message.chat.id, member.id)
            or get_db().is_whitelisted(message.chat.id, member.id)
        ):
            continue
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    btn("🔴 إيه، محظور", style="danger", callback_data=f"wyes:{member.id}"),
                    btn("🟢 لا، مش محظور", style="success", callback_data=f"wno:{member.id}"),
                ]
            ]
        )
        mention = f'<a href="tg://user?id={member.id}">{safe_name(member.full_name)}</a>'
        if cfg.welcome_text:
            welcome_body = safe_name(cfg.welcome_text).replace("{name}", mention).replace("{title}", safe_name(CUSTOM_TITLE))
        else:
            welcome_body = (
                f"أهلاً {mention} 👋\n\n"
                "هل حسابك <b>محظور / مقيّد من تلجرام (SpamBot)</b>؟\n"
                "• اضغط <b>الأحمر</b> للتحقق التلقائي في الخاص.\n"
                "• اضغط <b>الأخضر</b> إذا لا، وسنحذف الرسالة فوراً."
            )
        sent = await message.answer(welcome_body, reply_markup=keyboard)
        get_db().set_pending_prompt(message.chat.id, member.id, sent.message_id)


@router.callback_query(F.data.startswith(("wyes:", "wno:")))
async def on_welcome_choice(callback: CallbackQuery, bot: Bot) -> None:
    parts = (callback.data or "").split(":", 1)
    if len(parts) != 2:
        await callback.answer()
        return
    action, target_id_str = parts
    try:
        target_id = int(target_id_str)
    except ValueError:
        await callback.answer()
        return

    if callback.from_user.id != target_id:
        await callback.answer("هذا السؤال موجه للعضو الجديد فقط!", show_alert=True)
        return
    if not callback.message:
        await callback.answer()
        return

    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id
    if action == "wno":
        await callback.answer("مرحباً بك معنا!")
        await cleanup_group_prompt(bot, chat_id, target_id, msg_id)
        return

    await callback.answer("افتح الخاص وسيتم التحقق ورفعك تلقائياً!")
    if get_db().is_blacklisted(chat_id, target_id):
        await cleanup_group_prompt(bot, chat_id, target_id, msg_id)
        return

    get_db().set_pending_prompt(chat_id, target_id, msg_id)
    me = await bot.get_me()
    markup = build_verify_button_markup(me.username or "", chat_id, msg_id)
    mention = f'<a href="tg://user?id={target_id}">{safe_name(callback.from_user.full_name)}</a>'
    await callback.message.edit_text(
        f"⚡ {mention}، اضغط الزر بالأسفل لفتح خاص <b>{safe_name(BOT_NAME)}</b>.\n"
        f"بعد التحقق من <b>@SpamBot</b> ستحذف هذه الرسالة تلقائياً وتُرفع بلقب «{CUSTOM_TITLE}»!",
        reply_markup=markup,
    )


# ---------------------------------------------------------------------------
# لوحة التحكم وأوامر المجموعة
# ---------------------------------------------------------------------------

@router.message(
    Command(commands=["setup", "panel"]),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_panel(message: Message, bot: Bot) -> None:
    if message.chat.title:
        get_db().upsert_group_title(message.chat.id, message.chat.title)
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        await message.reply("هذا الأمر مخصص لمشرفي المجموعة فقط.")
        return
    missing = await check_bot_permissions(bot, message.chat.id)
    if missing:
        await message.reply("⚠️ يرجى منح البوت الصلاحيات التالية أولاً:\n" + "\n".join(f"• {m}" for m in missing))
        return
    text, keyboard = build_panel_view(message.chat.id)
    await message.answer(text, reply_markup=keyboard)


@router.callback_query(F.data.startswith("pnl:"))
async def on_panel_action(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.message:
        await callback.answer()
        return
    chat_id = callback.message.chat.id
    if callback.message.chat.title:
        get_db().upsert_group_title(chat_id, callback.message.chat.title)
    if not await is_group_admin(bot, chat_id, callback.from_user.id):
        await callback.answer("لوحة التحكم للمشرفين فقط.", show_alert=True)
        return

    action = (callback.data or "").split(":", 1)[1]
    cfg = get_db().get_group(chat_id)
    back_kb = InlineKeyboardMarkup(
        inline_keyboard=[[btn("⬅️ رجوع للوحة", style="primary", callback_data="pnl:back")]]
    )

    if action == "close":
        await callback.answer("تم إغلاق اللوحة.")
        try:
            await callback.message.delete()
        except TelegramAPIError:
            pass
        return

    if action == "mode":
        get_db().update_group_flag(chat_id, "mode", "approval" if cfg.mode == "auto" else "auto")
        await callback.answer("تم تحديث وضع القبول.")
    elif action == "expire":
        idx = EXPIRE_OPTIONS_HOURS.index(cfg.expire_hours) if cfg.expire_hours in EXPIRE_OPTIONS_HOURS else 0
        nxt = EXPIRE_OPTIONS_HOURS[(idx + 1) % len(EXPIRE_OPTIONS_HOURS)]
        get_db().update_group_flag(chat_id, "expire_hours", nxt)
        await callback.answer(f"المدة الجديدة: {fmt_expire_label(nxt)}")
    elif action == "trust":
        idx = TRUST_TARGET_OPTIONS.index(cfg.trust_target) if cfg.trust_target in TRUST_TARGET_OPTIONS else 0
        nxt = TRUST_TARGET_OPTIONS[(idx + 1) % len(TRUST_TARGET_OPTIONS)]
        get_db().update_group_flag(chat_id, "trust_target", nxt)
        await callback.answer(f"هدف الثقة التلقائية: {fmt_trust_label(nxt)}")
    elif action == "capmode":
        idx = CAPTCHA_MODE_OPTIONS.index(cfg.captcha_mode) if cfg.captcha_mode in CAPTCHA_MODE_OPTIONS else 0
        nxt = CAPTCHA_MODE_OPTIONS[(idx + 1) % len(CAPTCHA_MODE_OPTIONS)]
        get_db().update_group_flag(chat_id, "captcha_mode", nxt)
        await callback.answer(f"نوع الكابتشا: {fmt_captcha_mode_label(nxt)}")
    elif action == "captries":
        idx = CAPTCHA_MAX_TRIES_OPTIONS.index(cfg.captcha_max_tries) if cfg.captcha_max_tries in CAPTCHA_MAX_TRIES_OPTIONS else 0
        nxt = CAPTCHA_MAX_TRIES_OPTIONS[(idx + 1) % len(CAPTCHA_MAX_TRIES_OPTIONS)]
        get_db().update_group_flag(chat_id, "captcha_max_tries", nxt)
        await callback.answer(f"حد المحاولات: {fmt_captcha_tries_label(nxt)}")
    elif action == "shortlinks":
        get_db().update_group_flag(chat_id, "block_short_links", 0 if cfg.block_short_links else 1)
        await callback.answer("تم تحديث حظر الروابط المختصرة.")
    elif action == "forwards":
        get_db().update_group_flag(chat_id, "block_forwards", 0 if cfg.block_forwards else 1)
        await callback.answer("تم تحديث منع إعادة التوجيه.")
    elif action == "daily":
        await callback.answer()
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        await callback.message.edit_text(format_daily_report(chat_id, today), reply_markup=back_kb)
        return
    elif action == "lock":
        get_db().update_group_flag(chat_id, "lock_mode", 0 if cfg.lock_mode else 1)
        await callback.answer("تم تحديث وضع الطوارئ.")
    elif action == "welcome":
        get_db().update_group_flag(chat_id, "welcome_enabled", 0 if cfg.welcome_enabled else 1)
        await callback.answer("تم تحديث الترحيب.")
    elif action == "antilink":
        get_db().update_group_flag(chat_id, "anti_link", 0 if cfg.anti_link else 1)
        await callback.answer("تم تحديث منع الروابط.")
    elif action == "antiflood":
        get_db().update_group_flag(chat_id, "anti_flood", 0 if cfg.anti_flood else 1)
        await callback.answer("تم تحديث منع التكرار.")
    elif action == "publish":
        me = await bot.get_me()
        await bot.send_message(
            chat_id,
            f"🛡️ <b>نظام التحقق والرفع التلقائي — {safe_name(BOT_NAME)}</b>\n\n"
            f"إذا كان حسابك مقيّداً من <b>@SpamBot</b>، اضغط الزر الأخضر بالأسفل.\n"
            f"البوت يتحقق من الدليل ويرفعك <b>تلقائياً</b> بلقب «{CUSTOM_TITLE}»!",
            reply_markup=build_verify_button_markup(me.username or "", chat_id),
        )
        await callback.answer("تم نشر زر التحقق في المجموعة.")
        return
    elif action == "stats":
        st = get_db().get_stats(chat_id)
        await callback.answer()
        await callback.message.edit_text(
            f"📊 <b>إحصائيات {safe_name(BOT_NAME)}</b>\n\n"
            f"• المرفوعون حالياً: <b>{st['active']}</b>\n"
            f"• إجمالي الرفع: <b>{st['total_promoted']}</b>\n"
            f"• الطلبات المرفوضة: <b>{st['total_rejected']}</b>\n"
            f"• حالات التنزيل: <b>{st['total_demoted']}</b>\n"
            f"• سبام/تصيّد تم إيقافه: <b>{st['total_spam']}</b>\n"
            f"• القائمة السوداء: <b>{st['blacklisted']}</b>",
            reply_markup=back_kb,
        )
        return
    elif action == "logs":
        logs = get_db().get_recent_logs(chat_id, limit=10)
        await callback.answer()
        if not logs:
            txt = "📜 <b>سجل العمليات:</b> لا توجد عمليات مسجلة بعد."
        else:
            txt = "📜 <b>آخر 10 عمليات:</b>\n\n" + "\n".join(
                f"• <b>{safe_name(r['action'])}</b> — {safe_name(r['detail'])} ({fmt_time_ago(int(r['created_at']))})"
                for r in logs
            )
        await callback.message.edit_text(txt, reply_markup=back_kb)
        return
    elif action == "list":
        rows = get_db().list_promoted(chat_id, limit=15)
        await callback.answer()
        buttons: list[list[InlineKeyboardButton]] = []
        if not rows:
            txt = f"لا يوجد حالياً أي أعضاء مرفوعين بلقب «{CUSTOM_TITLE}»."
        else:
            lines = []
            for r in rows:
                uid = int(r["user_id"])
                nm = safe_name(r["full_name"] or str(uid))
                warns = int(r["warnings"])
                msgs = int(r["msg_count"])
                lines.append(f"• <a href=\"tg://user?id={uid}\">{nm}</a> — رسائل: {msgs} | إنذارات: {warns}/{MAX_LINK_WARNINGS}")
                buttons.append([btn(f"⬇️ تنزيل {(r['full_name'] or str(uid))[:18]}", style="danger", callback_data=f"dem:{chat_id}:{uid}")])
            txt = f"📋 <b>المرفوعون بلقب «{CUSTOM_TITLE}» ({len(rows)}):</b>\n" + "\n".join(lines)
        buttons.append([btn("⬅️ رجوع للوحة", style="primary", callback_data="pnl:back")])
        await callback.message.edit_text(txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
        return
    elif action == "back":
        await callback.answer()

    text, keyboard = build_panel_view(chat_id)
    try:
        await callback.message.edit_text(text, reply_markup=keyboard)
    except TelegramBadRequest:
        pass


@router.callback_query(F.data.startswith("dem:"))
async def on_quick_demote(callback: CallbackQuery, bot: Bot) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 3:
        await callback.answer()
        return
    _, chat_id_str, user_id_str = parts
    chat_id, target_id = int(chat_id_str), int(user_id_str)
    if not await is_group_admin(bot, chat_id, callback.from_user.id):
        await callback.answer("هذا الزر للمشرفين فقط.", show_alert=True)
        return
    ok = await demote_from_title(bot, chat_id, target_id, reason=f"تنزيل بواسطة {callback.from_user.full_name}")
    await callback.answer("✅ تم تنزيل العضو." if ok else "⚠️ تعذر التنزيل.", show_alert=True)
    if callback.message:
        text, keyboard = build_panel_view(chat_id)
        try:
            await callback.message.edit_text(text, reply_markup=keyboard)
        except TelegramBadRequest:
            pass


@router.message(Command("addword"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_addword(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    word = (command.args or "").strip()
    if not word:
        await message.reply("اكتب الكلمة بعد الأمر: <code>/addword كلمة</code>")
        return
    get_db().add_banned_word(message.chat.id, word)
    await message.reply(f"✅ تمت إضافة الكلمة <code>{safe_name(word)}</code> لقائمة المنع.")


@router.message(Command("delword"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_delword(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    word = (command.args or "").strip()
    if not word:
        await message.reply("اكتب الكلمة بعد الأمر: <code>/delword كلمة</code>")
        return
    ok = get_db().remove_banned_word(message.chat.id, word)
    await message.reply("✅ تم حذف الكلمة." if ok else "الكلمة غير موجودة.")


@router.message(Command("words"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_words(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    words = get_db().list_banned_words(message.chat.id)
    if not words:
        await message.reply("قائمة الكلمات الممنوعة فارغة.")
        return
    await message.reply("🚫 <b>الكلمات الممنوعة:</b>\n" + "\n".join(f"• <code>{safe_name(w)}</code>" for w in words))


@router.message(Command("setlog"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_setlog(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    raw = (command.args or "").strip()
    try:
        log_id = int(raw)
    except ValueError:
        await message.reply("استعمل: <code>/setlog -100XXXXXXXXXX</code> (تأكد أن البوت مشرف في قناة السجل).")
        return
    get_db().update_group_flag(message.chat.id, "log_chat_id", log_id)
    await message.reply(f"✅ تم ضبط قناة/مجموعة السجل إلى <code>{log_id}</code>.")



@router.message(Command("wl"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_wl(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    target_id: int | None = None
    target_name = ""
    if message.reply_to_message and message.reply_to_message.from_user:
        target_id = message.reply_to_message.from_user.id
        target_name = message.reply_to_message.from_user.full_name
    elif command.args and command.args.strip().isdigit():
        target_id = int(command.args.strip())
        target_name = str(target_id)
    if not target_id:
        await message.answer("رد على رسالة العضو أو اكتب: <code>/wl 123456789</code>")
        return
    get_db().add_whitelist(message.chat.id, target_id, target_name)
    get_db().log_event(message.chat.id, target_id, "قائمة بيضاء", safe_name(target_name))
    await message.answer(f"✅ تمت إضافة <b>{safe_name(target_name)}</b> إلى القائمة البيضاء (مستثنى من الفلاتر).")


@router.message(Command("unwl"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_unwl(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    target_id: int | None = None
    if message.reply_to_message and message.reply_to_message.from_user:
        target_id = message.reply_to_message.from_user.id
    elif command.args and command.args.strip().isdigit():
        target_id = int(command.args.strip())
    if not target_id:
        await message.answer("رد على رسالة العضو أو اكتب: <code>/unwl 123456789</code>")
        return
    ok = get_db().remove_whitelist(message.chat.id, target_id)
    await message.answer("🗑️ تمت إزالته من القائمة البيضاء." if ok else "العضو غير موجود في القائمة البيضاء.")


@router.message(Command("wllist"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_wllist(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    rows = get_db().list_whitelist(message.chat.id)
    if not rows:
        await message.answer("القائمة البيضاء فارغة حالياً.")
        return
    lines = [f"• <a href=\"tg://user?id={int(r['user_id'])}\">{safe_name(r['full_name'] or str(r['user_id']))}</a> (<code>{int(r['user_id'])}</code>)" for r in rows]
    await message.answer(f"🤍 <b>القائمة البيضاء ({len(rows)}):</b>\n" + "\n".join(lines))


@router.message(Command("setwelcome"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_setwelcome(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    txt = (command.args or "").strip()
    if not txt:
        await message.answer(
            "الاستخدام: <code>/setwelcome أهلاً {name}، هل حسابك مقيد؟</code>\n"
            "• <code>{name}</code> = منشن العضو\n"
            "• <code>{title}</code> = اسم اللقب"
        )
        return
    get_db().update_group_flag(message.chat.id, "welcome_text", txt[:600])
    await message.answer("✅ تم حفظ نص الترحيب والتحقق المخصص للمجموعة.")


@router.message(Command("resetwelcome"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_resetwelcome(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    get_db().update_group_flag(message.chat.id, "welcome_text", "")
    await message.answer("↩️ تم إرجاع نص الترحيب الافتراضي.")


@router.message(Command("report"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_report(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    await message.answer(format_daily_report(message.chat.id, today))


async def _get_admin_group_ids(bot: Bot, user_id: int) -> list[int]:
    groups = get_db().list_groups(limit=50)
    allowed: list[int] = []
    for row in groups:
        cid = int(row["chat_id"])
        try:
            if await is_group_admin(bot, cid, user_id):
                allowed.append(cid)
        except TelegramAPIError:
            pass
    return allowed


@router.message(Command("backup"))
async def cmd_backup(message: Message, bot: Bot) -> None:
    user = message.from_user
    if not user:
        return
    allowed = await _get_admin_group_ids(bot, user.id)
    if not allowed:
        await message.answer("⚠️ هذا الأمر متاح فقط لمشرفي المجموعات المربوطة بالبوت.")
        return
    payload = get_db().export_backup(allowed)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M")
    tmp_path = Path(tempfile.gettempdir()) / f"banshield_backup_{stamp}.json"
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        doc = FSInputFile(str(tmp_path), filename=tmp_path.name)
        await bot.send_document(
            user.id,
            document=doc,
            caption=(
                f"💾 <b>نسخة احتياطية — {safe_name(BOT_NAME)}</b>\n"
                f"• مجموعات: <b>{len(payload.get('groups', []))}</b> | "
                f"مرفوعون: <b>{len(payload.get('promoted_users', []))}</b> | "
                f"كلمات: <b>{len(payload.get('banned_words', []))}</b> | "
                f"قائمة بيضاء: <b>{len(payload.get('whitelist', []))}</b>\n"
                "للاستعادة لاحقاً، رد على هذا الملف بالأمر <code>/restore</code>."
            ),
        )
        if message.chat.type != ChatType.PRIVATE:
            await message.answer("📩 أرسلت لك النسخة الاحتياطية في الخاص.")
    except TelegramForbiddenError:
        await message.answer("⚠️ افتح خاص البوت واضغط /start أولاً حتى أتمكن من إرسال ملف النسخة الاحتياطية لك.")
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass


@router.message(Command("restore"), F.chat.type == ChatType.PRIVATE)
async def cmd_restore(message: Message, bot: Bot) -> None:
    user = message.from_user
    if not user:
        return
    reply = message.reply_to_message
    if not reply or not reply.document or not (reply.document.file_name or "").endswith(".json"):
        await message.answer("رد على ملف النسخة الاحتياطية (<code>.json</code>) بالأمر <code>/restore</code>.")
        return
    allowed = set(await _get_admin_group_ids(bot, user.id))
    if not allowed:
        await message.answer("⚠️ لا توجد مجموعات تديرها حالياً للاستعادة.")
        return
    tmp_path = Path(tempfile.gettempdir()) / f"banshield_restore_{user.id}.json"
    try:
        file_info = await bot.get_file(reply.document.file_id)
        if not file_info.file_path:
            await message.answer("⚠️ تعذّر تحميل الملف.")
            return
        await bot.download_file(file_info.file_path, destination=tmp_path)
        data = json.loads(tmp_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or "groups" not in data:
            await message.answer("⚠️ ملف النسخة الاحتياطية غير صالح.")
            return
        counts = get_db().import_backup(data, allowed)
        await message.answer(
            "✅ <b>تمت الاستعادة بنجاح:</b>\n"
            f"• مجموعات: <b>{counts['groups']}</b>\n"
            f"• مرفوعون: <b>{counts['promoted_users']}</b>\n"
            f"• كلمات ممنوعة: <b>{counts['banned_words']}</b>\n"
            f"• قائمة بيضاء: <b>{counts['whitelist']}</b>\n"
            f"• قائمة سوداء: <b>{counts['blacklist']}</b>"
        )
    except Exception as err:
        logger.warning("Restore error: %s", err)
        await message.answer("⚠️ فشل استيراد النسخة الاحتياطية. تأكد من صحة ملف JSON.")
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass

@router.message(Command("clearlog"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_clearlog(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    get_db().update_group_flag(message.chat.id, "log_chat_id", 0)
    await message.reply("✅ تم إيقاف إرسال السجل لقناة خارجية.")


@router.message(Command("untitle"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_untitle(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        await message.reply("هذا الأمر مخصص لمشرفي المجموعة فقط.")
        return
    target = message.reply_to_message.from_user if message.reply_to_message else None
    if not target:
        await message.reply("يرجى الرد على رسالة العضو بأمر /untitle.")
        return
    ok = await demote_from_title(bot, message.chat.id, target.id, reason=f"تنزيل بواسطة {message.from_user.full_name}")
    await message.reply(f"✅ تم تنزيل <b>{safe_name(target.full_name)}</b>." if ok else "⚠️ تعذر التنزيل.")


@router.message(Command("banreq"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_banreq(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    target = message.reply_to_message.from_user if message.reply_to_message else None
    if not target:
        await message.reply("يرجى الرد على رسالة العضو بأمر /banreq.")
        return
    await demote_from_title(bot, message.chat.id, target.id, reason="حظر من طلب اللقب")
    get_db().add_blacklist(message.chat.id, target.id, "حظر يدوي من الأدمن")
    await message.reply(f"🚫 تم منع <b>{safe_name(target.full_name)}</b> من طلب لقب «{CUSTOM_TITLE}».")


@router.message(Command("unbanreq"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_unbanreq(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    target = message.reply_to_message.from_user if message.reply_to_message else None
    if not target:
        await message.reply("يرجى الرد على رسالة العضو بأمر /unbanreq.")
        return
    removed = get_db().remove_blacklist(message.chat.id, target.id)
    await message.reply(f"✅ تمت إزالة <b>{safe_name(target.full_name)}</b> من القائمة السوداء." if removed else "ليس في القائمة السوداء.")


@router.message(Command("ai"))
async def cmd_ai(message: Message, command: CommandObject) -> None:
    user = message.from_user
    if not user:
        return
    now = time.monotonic()
    if now - ai_cooldown.get(user.id, 0.0) < AI_COOLDOWN_SECONDS:
        await message.reply("⏳ انتظر ثوانٍ قليلة قبل السؤال التالي.")
        return
    ai_cooldown[user.id] = now
    question = (command.args or "").strip()
    if not question:
        await message.reply("🤖 اكتب سؤالك بعد الأمر:\n<code>/ai كيف أفك قيد حسابي من SpamBot؟</code>")
        return
    await message.reply(await ask_security_ai(question))


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.reply(
        f"<b>أوامر {safe_name(BOT_NAME)}:</b>\n"
        "/start — القائمة الرئيسية\n"
        "/ai — سؤال مساعد الحماية الذكي\n"
        "/panel أو /setup — لوحة التحكم\n"
        "/addword | /delword | /words — فلتر الكلمات الممنوعة\n"
        "/setlog | /clearlog — قناة سجل العمليات\n"
        "/untitle | /banreq | /unbanreq — إدارة المرفوعين\n"
        "/cancel — إلغاء العملية الحالية"
    )


# ---------------------------------------------------------------------------
# /start (يفرّق بين بداية عادية وإعادة محاولة تحقق!)
# ---------------------------------------------------------------------------

@router.message(Command("cancel"), F.chat.type == ChatType.PRIVATE)
async def cmd_cancel(message: Message) -> None:
    if not message.from_user:
        return
    s = sessions.pop(message.from_user.id, None)
    was_ai = message.from_user.id in ai_chat_users
    ai_chat_users.discard(message.from_user.id)
    pending_retry.pop(message.from_user.id, None)
    await message.reply("تم إلغاء العملية الحالية." if (s or was_ai) else "لا توجد عملية نشطة حالياً.")


@router.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def cmd_start_dm(message: Message, command: CommandObject, bot: Bot) -> None:
    user = message.from_user
    if not user:
        return
    ai_chat_users.discard(user.id)

    payload = command.args or ""
    parsed = parse_verify_payload(payload)
    if parsed is not None:
        chat_id, msg_id = parsed
        await start_verification_session(message, bot, user.id, chat_id, msg_id)
        return

    # ✅ التمييز الذكي: إذا جاء /start بعد فشل كابتشا أو انتهاء جلسة -> أعد المحاولة فوراً!
    retry_ctx = pending_retry.pop(user.id, None)
    if retry_ctx is not None:
        chat_id, msg_id = retry_ctx
        await start_verification_session(
            message, bot, user.id, chat_id, msg_id, bypass_cooldown=True
        )
        return

    # بداية عادية -> الترحيب وصورة البوت والقائمة الرئيسية
    me = await bot.get_me()
    caption = build_home_caption(user.full_name)
    keyboard = build_home_keyboard(me.username or "")
    if BANNER_PATH.exists():
        await message.answer_photo(photo=FSInputFile(BANNER_PATH), caption=caption, reply_markup=keyboard)
    else:
        await message.answer(caption, reply_markup=keyboard)


@router.callback_query(F.data.startswith(("home:", "chk:", "retry:")))
async def on_home_action(callback: CallbackQuery, bot: Bot) -> None:
    await callback.answer()
    if not callback.message:
        return
    data = callback.data or ""
    me = await bot.get_me()

    async def edit_body(text: str, kb: InlineKeyboardMarkup) -> None:
        try:
            await callback.message.edit_caption(caption=text, reply_markup=kb)
            return
        except TelegramBadRequest:
            pass
        try:
            await callback.message.edit_text(text=text, reply_markup=kb)
        except TelegramBadRequest:
            pass

    if data.startswith("retry:"):
        try:
            chat_id = int(data.split(":", 1)[1])
        except ValueError:
            return
        retry_ctx = pending_retry.pop(callback.from_user.id, None)
        msg_id = retry_ctx[1] if (retry_ctx and retry_ctx[0] == chat_id) else None
        await start_verification_session(
            callback, bot, callback.from_user.id, chat_id, msg_id, bypass_cooldown=True
        )
        return

    if data.startswith("chk:"):
        item_key = data.split(":", 1)[1]
        if any(k == item_key for k, _ in SECURITY_CHECKLIST_ITEMS):
            get_db().toggle_checklist_item(callback.from_user.id, item_key)
        text, kb = build_checklist_view(callback.from_user.id)
        await edit_body(text, kb)
        return

    action = data.split(":", 1)[1]
    back_kb = InlineKeyboardMarkup(
        inline_keyboard=[[btn("⬅️ رجوع للرئيسية", style="primary", callback_data="home:back")]]
    )

    if action == "back":
        ai_chat_users.discard(callback.from_user.id)
        pending_retry.pop(callback.from_user.id, None)
        await edit_body(build_home_caption(callback.from_user.full_name), build_home_keyboard(me.username or ""))
        return

    if action == "checklist":
        ai_chat_users.discard(callback.from_user.id)
        text, kb = build_checklist_view(callback.from_user.id)
        await edit_body(text, kb)
        return

    if action == "appeal":
        ai_chat_users.discard(callback.from_user.id)
        appeal_kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [btn("🤖 فتح @SpamBot وإرسالها", style="success", url="https://t.me/SpamBot")],
                [btn("⬅️ رجوع للرئيسية", style="primary", callback_data="home:back")],
            ]
        )
        await edit_body(
            "📝 <b>نموذج التماس رسمي لفك قيد @SpamBot:</b>\n\n"
            "<code>Hello Telegram team, I believe my account was limited by mistake. "
            "I do not send spam or unwanted messages. Please review my account and remove the restriction. Thank you!</code>",
            appeal_kb,
        )
        return

    if action == "ai":
        sessions.pop(callback.from_user.id, None)
        ai_chat_users.add(callback.from_user.id)
        await edit_body(
            "🤖 <b>مساعد الحماية الذكي</b>\n\n"
            "أرسل سؤالك الآن حول: حماية الحساب، 2FA، كشف الروابط المزيّفة، أو فك قيد @SpamBot.",
            back_kb,
        )
        return

    if action == "guide":
        ai_chat_users.discard(callback.from_user.id)
        await edit_body(
            f"❓ <b>كيف يشتغل {safe_name(BOT_NAME)}؟</b>\n\n"
            "1️⃣ اضغط <b>«ابدأ التحقق التلقائي»</b> واختر المجموعة.\n"
            "2️⃣ حلّ الكابتشا البسيطة.\n"
            "3️⃣ حوّل (Forward) رد <b>@SpamBot</b> الرسمي الجديد هنا.\n"
            f"⚡ يتحقق البوت وحده ويرفعك بلقب «{CUSTOM_TITLE}» ويحذف رسالة الترحيب من المجموعة تلقائياً!",
            back_kb,
        )
        return

    if action == "profile":
        ai_chat_users.discard(callback.from_user.id)
        s = get_db().get_user_summary(callback.from_user.id)
        checked = len(get_db().get_checklist(callback.from_user.id))
        await edit_body(
            f"📊 <b>ملفك الشخصي — {safe_name(callback.from_user.full_name)}</b>\n\n"
            f"• المعرّف: <code>{callback.from_user.id}</code>\n"
            f"• المجموعات المرفوع فيها: <b>{s['promoted_groups']}</b>\n"
            f"• رسائل التفاعل النظيف: <b>{s['clean_messages']}</b>\n"
            f"• الإنذارات: <b>{s['warnings']}</b> | نقاط الأمان: <b>{checked}/{len(SECURITY_CHECKLIST_ITEMS)}</b>",
            back_kb,
        )
        return

    if action == "pick_group":
        ai_chat_users.discard(callback.from_user.id)
        groups = get_db().list_groups(limit=10)
        buttons: list[list[InlineKeyboardButton]] = []
        for g in groups:
            cid = int(g["chat_id"])
            try:
                member = await bot.get_chat_member(cid, callback.from_user.id)
                if member.status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}:
                    continue
            except TelegramAPIError:
                continue
            title = str(g["title"] or f"مجموعة {cid}")[:28]
            buttons.append([btn(f"💬 {title}", style="success", callback_data=f"pick:{cid}")])

        if not buttons:
            await edit_body(
                "⚠️ لم أجد مجموعات مشتركة جاهزة حالياً. تأكد أن المشرف شغّل <code>/panel</code> داخل المجموعة.",
                back_kb,
            )
            return

        buttons.append([btn("⬅️ رجوع للرئيسية", style="primary", callback_data="home:back")])
        await edit_body("👇 <b>اختر المجموعة التي تريد التحقق فيها:</b>", InlineKeyboardMarkup(inline_keyboard=buttons))


@router.callback_query(F.data.startswith("pick:"))
async def on_pick_group(callback: CallbackQuery, bot: Bot) -> None:
    await callback.answer()
    try:
        chat_id = int((callback.data or "").split(":", 1)[1])
    except ValueError:
        return
    await start_verification_session(callback, bot, callback.from_user.id, chat_id)


@router.callback_query(F.data.startswith("cap:"))
async def on_captcha_answer(callback: CallbackQuery) -> None:
    await callback.answer()
    user = callback.from_user
    session = sessions.get(user.id)

    async def set_msg(text: str, kb: InlineKeyboardMarkup | None = None) -> None:
        if not callback.message:
            return
        try:
            await callback.message.edit_caption(caption=text, reply_markup=kb)
        except TelegramBadRequest:
            await callback.message.edit_text(text=text, reply_markup=kb)

    if not session or time.time() > session.expires_at:
        if session:
            pending_retry[user.id] = (session.chat_id, session.group_prompt_msg_id)
            retry_kb = InlineKeyboardMarkup(
                inline_keyboard=[[btn("🔄 إعادة المحاولة الآن", style="success", callback_data=f"retry:{session.chat_id}")]]
            )
        else:
            retry_kb = None
        sessions.pop(user.id, None)
        await set_msg("⌛ انتهت صلاحية الجلسة. اضغط الزر بالأسفل أو أرسل /start لإعادة المحاولة.", retry_kb)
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
            get_db().log_event(session.chat_id, user.id, "حظر كابتشا مؤقت", f"{fails} غلطات")
            await set_msg(
                f"🚫 <b>تم تجاوز الحد الأقصى ({cfg.captcha_max_tries} محاولات).</b>\n"
                "تم إيقاف التحقق لحسابك مؤقتاً لمدة <b>ساعة واحدة</b> حمايةً من السبام.",
                None,
            )
            return
        pending_retry[user.id] = (session.chat_id, session.group_prompt_msg_id)
        rem_txt = f" (المتبقي: {cfg.captcha_max_tries - fails})" if cfg.captcha_max_tries > 0 else ""
        retry_kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [btn("🔄 إعادة المحاولة الآن", style="success", callback_data=f"retry:{session.chat_id}")],
                [btn("🏠 القائمة الرئيسية", style="primary", callback_data="home:back")],
            ]
        )
        await set_msg(
            f"❌ <b>إجابة خاطئة!</b>{rem_txt}\nاضغط <b>«إعادة المحاولة الآن»</b> أو أرسل <code>/start</code> وسيُعيد لك السؤال مباشرة.",
            retry_kb,
        )
        return

    captcha_failures.pop((session.chat_id, user.id), None)
    session.step = "forward"
    session.expires_at = time.time() + SESSION_TTL_SECONDS
    mins = max(1, FORWARD_MAX_AGE_SECONDS // 60)
    spambot_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [btn("🤖 فتح @SpamBot الآن", style="primary", url="https://t.me/SpamBot")],
            [btn("✖️ إلغاء", style="danger", callback_data="vfy:cancel")],
        ]
    )
    await set_msg(
        "✅ <b>نجحت في الكابتشا!</b>\n\n"
        "<b>الخطوة 2 من 2 — أرسل الدليل ليتم رفعك تلقائياً:</b>\n"
        "1. افتح <b>@SpamBot</b> واضغط <code>/start</code>.\n"
        "2. اعمل <b>تحويل (Forward)</b> لرد @SpamBot مباشرة إلى هنا.\n"
        f"⏱️ خلال آخر <b>{mins} دقائق</b>.",
        spambot_kb,
    )


@router.callback_query(F.data == "vfy:cancel")
async def on_cancel_button(callback: CallbackQuery) -> None:
    await callback.answer("تم الإلغاء.")
    sessions.pop(callback.from_user.id, None)
    pending_retry.pop(callback.from_user.id, None)
    if callback.message:
        try:
            await callback.message.edit_caption(caption="تم إلغاء عملية التحقق.")
        except TelegramBadRequest:
            await callback.message.edit_text("تم إلغاء عملية التحقق.")


@router.message(F.chat.type == ChatType.PRIVATE)
async def on_private_message(message: Message, bot: Bot) -> None:
    user = message.from_user
    if not user:
        return

    session = sessions.get(user.id)
    if session:
        if time.time() > session.expires_at:
            pending_retry[user.id] = (session.chat_id, session.group_prompt_msg_id)
            sessions.pop(user.id, None)
            await message.reply("⌛ انتهت صلاحية الجلسة. أرسل /start لإعادة المحاولة فوراً.")
            return
        if session.step != "forward":
            return

        origin = message.forward_origin
        if not isinstance(origin, MessageOriginUser):
            await message.reply("⚠️ هذا ليس تحويلاً رسمياً! اعمل <b>Forward</b> لرسالة @SpamBot وليس نسخها.")
            return

        sender = origin.sender_user
        if not sender.is_bot or (sender.username or "").lower() != "spambot":
            await message.reply("⚠️ هذه الرسالة ليست محوّلة من البوت الرسمي @SpamBot.")
            return

        origin_dt = origin.date
        if origin_dt.tzinfo is None:
            origin_dt = origin_dt.replace(tzinfo=timezone.utc)
        age_sec = int((datetime.now(timezone.utc) - origin_dt).total_seconds())
        if age_sec > FORWARD_MAX_AGE_SECONDS:
            mins = max(1, FORWARD_MAX_AGE_SECONDS // 60)
            await message.reply(f"⚠️ هذه الرسالة قديمة. افتح @SpamBot واضغط /start وحوّل الرد الجديد (آخر {mins} دقائق).")
            return

        origin_ts = int(origin_dt.timestamp())
        chat_id = session.chat_id
        msg_id = session.group_prompt_msg_id
        if get_db().is_proof_used(chat_id, user.id, origin_ts):
            await message.reply("⚠️ تم استخدام هذه الرسالة من قبل. اطلب رداً جديداً من @SpamBot.")
            return

        raw_text = message.text or ""
        verdict = analyze_spambot_text(raw_text)
        if verdict == "free":
            # ❌ كذب / غير مقيد -> احذف رسالة التحقق من المجموعة أيضاً!
            sessions.pop(user.id, None)
            pending_retry.pop(user.id, None)
            get_db().inc_stat(chat_id, "total_rejected")
            get_db().log_event(chat_id, user.id, "رفض تلقائي", "الحساب غير مقيد")
            await cleanup_group_prompt(bot, chat_id, user.id, msg_id)
            await message.reply("ℹ️ بحسب رد @SpamBot، حسابك <b>غير مقيّد</b>. تم رفض الطلب وحذف رسالة التحقق من المجموعة.")
            return
        if verdict == "unknown":
            await message.reply("⚠️ لم أتمكن من قراءة حالة الحساب. حوّل أول رد يصلك من @SpamBot بعد /start.")
            return

        # ✅ حقيقي ومقيّد -> احذف رسالة التحقق من المجموعة ونفّذ الرفع/الطلب!
        get_db().mark_proof_used(chat_id, user.id, origin_ts)
        sessions.pop(user.id, None)
        pending_retry.pop(user.id, None)
        await cleanup_group_prompt(bot, chat_id, user.id, msg_id)
        cfg = get_db().get_group(chat_id)

        if cfg.mode == "auto":
            ok, info = await promote_with_banned_title(bot, chat_id, user.id, user.full_name, approved_by=0)
            await message.reply(f"{'🎉' if ok else '⚠️'} {info}")
            if ok:
                try:
                    await bot.send_message(
                        chat_id,
                        f"⚡ تم التحقق التلقائي من <a href=\"tg://user?id={user.id}\">{safe_name(user.full_name)}</a> "
                        f"عبر <b>@SpamBot</b> (منذ {max(0, age_sec)}ث) ورفعه بلقب «{CUSTOM_TITLE}»!",
                    )
                except TelegramAPIError:
                    pass
            return

        proof = VerifiedProof(
            chat_id=chat_id,
            user_id=user.id,
            full_name=user.full_name,
            username=f"@{user.username}" if user.username else "بدون معرّف",
            age_seconds=max(0, age_sec),
            excerpt=short_excerpt(raw_text),
            origin_ts=origin_ts,
            created_at=time.time(),
        )
        verified_proofs[(chat_id, user.id)] = proof
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [btn("✅ قبول ورفع «محظور»", style="success", callback_data=f"appr:{chat_id}:{user.id}")],
                [
                    btn("❌ رفض", style="danger", callback_data=f"rejc:{chat_id}:{user.id}"),
                    btn("🚫 حظر من الطلب", style="danger", callback_data=f"blck:{chat_id}:{user.id}"),
                ],
            ]
        )
        try:
            await bot.send_message(
                chat_id,
                f"📩 <b>طلب جديد للقب «{CUSTOM_TITLE}» (بدليل رسمي ✅)</b>\n"
                f"• العضو: <a href=\"tg://user?id={user.id}\">{safe_name(user.full_name)}</a>\n"
                f"• منذ: <b>{proof.age_seconds}ث</b>\n<blockquote>{safe_name(proof.excerpt)}</blockquote>",
                reply_markup=keyboard,
            )
            await message.reply("✅ تم التحقق وإرسال الطلب لمشرفي المجموعة.")
        except TelegramAPIError:
            await message.reply("⚠️ تعذر إرسال الطلب إلى المجموعة.")
        return

    if user.id in ai_chat_users and message.text:
        now = time.monotonic()
        if now - ai_cooldown.get(user.id, 0.0) < AI_COOLDOWN_SECONDS:
            await message.reply("⏳ انتظر ثوانٍ قليلة قبل السؤال التالي.")
            return
        ai_cooldown[user.id] = now
        phishing_note = analyze_suspicious_link(message.text)
        if phishing_note:
            await message.reply(f"🚨 <b>تحذير أمني:</b> {phishing_note}!")
            return
        await message.reply(
            await ask_security_ai(message.text),
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[btn("⬅️ رجوع للقائمة الرئيسية", style="primary", callback_data="home:back")]]
            ),
        )


# ---------------------------------------------------------------------------
# قرار الأدمن
# ---------------------------------------------------------------------------

@router.callback_query(F.data.startswith(("appr:", "rejc:", "blck:")))
async def on_admin_decision(callback: CallbackQuery, bot: Bot) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 3:
        await callback.answer("بيانات غير صالحة.", show_alert=True)
        return
    action, chat_id_str, user_id_str = parts
    chat_id, target_user_id = int(chat_id_str), int(user_id_str)
    if not await is_group_admin(bot, chat_id, callback.from_user.id):
        await callback.answer("هذه الأزرار للمشرفين فقط.", show_alert=True)
        return
    await callback.answer()
    admin_name = safe_name(callback.from_user.full_name)

    if action == "rejc":
        verified_proofs.pop((chat_id, target_user_id), None)
        get_db().inc_stat(chat_id, "total_rejected")
        if callback.message:
            await callback.message.edit_text(f"❌ تم رفض الطلب بواسطة <b>{admin_name}</b>.")
        return

    if action == "blck":
        verified_proofs.pop((chat_id, target_user_id), None)
        get_db().inc_stat(chat_id, "total_rejected")
        get_db().add_blacklist(chat_id, target_user_id, f"رفض وحظر بواسطة {callback.from_user.full_name}")
        if callback.message:
            await callback.message.edit_text(f"🚫 تم رفض الطلب وحظر العضو بواسطة <b>{admin_name}</b>.")
        return

    proof = verified_proofs.pop((chat_id, target_user_id), None)
    if proof is None:
        if callback.message:
            await callback.message.edit_text("⚠️ تمت معالجة هذا الطلب مسبقاً.")
        return

    try:
        target_member = await bot.get_chat_member(chat_id, target_user_id)
        target_name = target_member.user.full_name
    except TelegramAPIError:
        if callback.message:
            await callback.message.edit_text("⚠️ تعذر الوصول لبيانات العضو.")
        return

    ok, info = await promote_with_banned_title(bot, chat_id, target_user_id, target_name, approved_by=callback.from_user.id)
    if callback.message:
        await callback.message.edit_text(
            f"✅ تمت الموافقة على <a href=\"tg://user?id={target_user_id}\">{safe_name(target_name)}</a> بواسطة <b>{admin_name}</b>."
            if ok else f"⚠️ {info}"
        )


# ---------------------------------------------------------------------------
# المراقبة التلقائية + وضع الطوارئ + فلتر الكلمات + عداد الثقة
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
    is_wl = get_db().is_whitelisted(chat_id, user.id)
    is_prom = get_db().is_promoted(chat_id, user.id)

    # حماية متقدمة لغير المشرفين وغير المدرجين في القائمة البيضاء (روابط مختصرة مشبوهة)
    if not is_wl and not is_prom:
        if cfg.block_short_links and has_short_link(raw_text):
            if not await is_group_admin(bot, chat_id, user.id):
                try:
                    await message.delete()
                except TelegramAPIError:
                    pass
                get_db().record_daily_event(chat_id, "deleted")
                get_db().log_event(chat_id, user.id, "حذف رابط مختصر", short_excerpt(raw_text, 60))
                await message.answer(f"🚫 <b>{safe_name(user.full_name)}</b>: الروابط المختصرة ممنوعة في هذه المجموعة.")
        return

    if not is_prom:
        return

    # المستثنون في القائمة البيضاء يتجاوزون الفلاتر
    if is_wl:
        msg_count, warns = get_db().increment_msg_count(chat_id, user.id)
        return

    # 1. وضع الطوارئ (قفل مؤقت لرسائل أصحاب لقب محظور)
    if cfg.lock_mode:
        try:
            await message.delete()
        except TelegramAPIError:
            pass
        get_db().record_daily_event(chat_id, "deleted")
        return

    # 2. منع إعادة التوجيه لأصحاب لقب محظور
    if cfg.block_forwards and is_forwarded_message(message):
        try:
            await message.delete()
        except TelegramAPIError:
            pass
        get_db().record_daily_event(chat_id, "deleted")
        get_db().record_daily_event(chat_id, "warnings")
        warns = get_db().add_warning(chat_id, user.id)
        get_db().log_event(chat_id, user.id, "إنذار تحويل", f"{warns}/{MAX_LINK_WARNINGS}")
        if warns >= MAX_LINK_WARNINGS:
            await punish_spammer(bot, message, user.id, "تكرار إعادة توجيه الرسائل")
        else:
            await message.answer(f"⚠️ تحذير <b>{warns}/{MAX_LINK_WARNINGS}</b> لـ <b>{safe_name(user.full_name)}</b>: إعادة التوجيه ممنوعة لأصحاب لقب «{CUSTOM_TITLE}».")
        return

    # 3. روابط التصيّد/الاحتيال والروابط المختصرة
    if (cfg.anti_link and analyze_suspicious_link(raw_text)) or (cfg.block_short_links and has_short_link(raw_text)):
        await punish_spammer(bot, message, user.id, "إرسال رابط تصيّد أو اختصار مشبوه")
        return

    # 4. الكلمات الممنوعة
    bad_word = find_banned_word(raw_text, get_db().list_banned_words(chat_id))
    if bad_word:
        try:
            await message.delete()
        except TelegramAPIError:
            pass
        get_db().record_daily_event(chat_id, "deleted", word=bad_word)
        get_db().record_daily_event(chat_id, "warnings")
        warns = get_db().add_warning(chat_id, user.id)
        get_db().log_event(chat_id, user.id, "إنذار كلمة", f"{bad_word} ({warns}/{MAX_LINK_WARNINGS})")
        if warns >= MAX_LINK_WARNINGS:
            await punish_spammer(bot, message, user.id, f"استخدام كلمة ممنوعة: {bad_word}")
        else:
            await message.answer(f"⚠️ تحذير <b>{warns}/{MAX_LINK_WARNINGS}</b> لـ <b>{safe_name(user.full_name)}</b>: الكلمة غير مسموحة.")
        return

    # 5. الروابط العادية
    if cfg.anti_link and has_disallowed_link(message):
        try:
            await message.delete()
        except TelegramAPIError:
            pass
        get_db().record_daily_event(chat_id, "deleted")
        get_db().record_daily_event(chat_id, "warnings")
        warns = get_db().add_warning(chat_id, user.id)
        get_db().log_event(chat_id, user.id, "إنذار رابط", f"{warns}/{MAX_LINK_WARNINGS}")
        if warns >= MAX_LINK_WARNINGS:
            await punish_spammer(bot, message, user.id, "تكرار إرسال روابط أو معرّفات ممنوعة")
        else:
            await message.answer(f"⚠️ تحذير <b>{warns}/{MAX_LINK_WARNINGS}</b> لـ <b>{safe_name(user.full_name)}</b>: ممنوع إرسال الروابط لأصحاب لقب «{CUSTOM_TITLE}».")
        return

    # 6. التكرار السريع (Flood)
    if cfg.anti_flood:
        now = time.monotonic()
        dq = flood_tracker[(chat_id, user.id)]
        dq.append(now)
        while dq and now - dq[0] > cfg.window_sec:
            dq.popleft()
        if len(dq) >= cfg.max_msgs:
            dq.clear()
            await punish_spammer(bot, message, user.id, "تكرار رسائل (سبام / Flood)")
            return

    # 7. رسالة نظيفة -> زيادة عدّاد الثقة + رفع/فك اللقب التلقائي
    msg_count, warns = get_db().increment_msg_count(chat_id, user.id)
    if cfg.trust_target > 0 and warns == 0 and msg_count >= cfg.trust_target:
        ok = await demote_from_title(bot, chat_id, user.id, reason=f"ثقة تلقائية ({msg_count} رسالة نظيفة)")
        if ok:
            await message.answer(
                f"🎉 مبروك <b>{safe_name(user.full_name)}</b>! "
                f"أتممت <b>{msg_count}</b> رسالة نظيفة بدون إنذارات، وتمت إزالة لقب «{CUSTOM_TITLE}» تلقائياً."
            )
            await send_log_to_channel(
                bot,
                chat_id,
                f"🌟 <b>إزالة لقب تلقائية (نظام الثقة):</b> {safe_name(user.full_name)} (<code>{user.id}</code>) بعد {msg_count} رسالة نظيفة.",
            )


# ---------------------------------------------------------------------------
# مهمة خلفية: تنزيل اللقب تلقائياً عند انتهاء المدة
# ---------------------------------------------------------------------------

async def expire_watcher_loop(bot: Bot) -> None:
    while True:
        try:
            await asyncio.sleep(60)
            expired = get_db().get_expired_promotions(int(time.time()))
            for row in expired:
                cid = int(row["chat_id"])
                uid = int(row["user_id"])
                ok = await demote_from_title(bot, cid, uid, reason="انتهاء المدة المؤقتة")
                if ok:
                    try:
                        await bot.send_message(
                            uid,
                            f"⌛ انتهت مدة لقب «{CUSTOM_TITLE}» المؤقت. "
                            "تحقق من حسابك في @SpamBot، وإذا ما زال مقيّداً يمكنك طلب التجديد من المجموعة.",
                        )
                    except TelegramAPIError:
                        pass
        except asyncio.CancelledError:
            break
        except Exception as err:
            logger.warning("Expire watcher error: %s", err)


async def daily_report_loop(bot: Bot) -> None:
    while True:
        try:
            await asyncio.sleep(60)
            now_utc = datetime.now(timezone.utc)
            yesterday = (now_utc - timedelta(days=1)).strftime("%Y-%m-%d")
            if now_utc.hour == 0 and now_utc.minute < 5:
                continue
            for row in get_db().get_groups_for_daily_report(yesterday):
                cid = int(row["chat_id"])
                log_cid = int(row["log_chat_id"])
                try:
                    await bot.send_message(log_cid, format_daily_report(cid, yesterday))
                    get_db().update_group_flag(cid, "last_report_day", yesterday)
                except TelegramAPIError as err:
                    logger.warning("Daily report send failed for %s -> %s: %s", cid, log_cid, err)
        except asyncio.CancelledError:
            break
        except Exception as err:
            logger.warning("Daily report loop error: %s", err)


async def setup_bot_commands(bot: Bot) -> None:
    try:
        await bot.set_my_commands(
            [
                BotCommand(command="start", description="القائمة الرئيسية والخدمات"),
                BotCommand(command="ai", description="سؤال مساعد الحماية الذكي"),
                BotCommand(command="help", description="شرح طريقة الاستخدام"),
                BotCommand(command="backup", description="نسخة احتياطية لإعدادات مجموعاتك"),
                BotCommand(command="restore", description="استعادة نسخة احتياطية (بالرد على الملف)"),
                BotCommand(command="cancel", description="إلغاء العملية الحالية"),
            ],
            scope=BotCommandScopeAllPrivateChats(),
        )
        await bot.set_my_commands(
            [
                BotCommand(command="panel", description="لوحة تحكم المشرفين بالأزرار"),
                BotCommand(command="setup", description="إعداد وتفعيل البوت في المجموعة"),
                BotCommand(command="addword", description="إضافة كلمة ممنوعة"),
                BotCommand(command="delword", description="حذف كلمة ممنوعة"),
                BotCommand(command="words", description="عرض الكلمات الممنوعة"),
                BotCommand(command="setlog", description="تحديد قناة سجل العمليات"),
                BotCommand(command="report", description="عرض تقرير اليوم"),
                BotCommand(command="wl", description="إضافة عضو للقائمة البيضاء"),
                BotCommand(command="unwl", description="إزالة عضو من القائمة البيضاء"),
                BotCommand(command="wllist", description="عرض القائمة البيضاء"),
                BotCommand(command="setwelcome", description="تعديل رسالة الترحيب والتحقق"),
                BotCommand(command="backup", description="إرسال نسخة احتياطية للخاص"),
                BotCommand(command="untitle", description="تنزيل عضو من لقب محظور (بالرد)"),
                BotCommand(command="banreq", description="منع عضو من طلب اللقب (بالرد)"),
            ],
            scope=BotCommandScopeAllGroupChats(),
        )
    except TelegramAPIError as err:
        logger.warning("Could not register bot commands: %s", err)


async def main() -> None:
    global db
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN غير موجود. عيّنه قبل التشغيل.")

    db = Database(DB_PATH)
    bot = Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(router)
    await setup_bot_commands(bot)
    watcher = asyncio.create_task(expire_watcher_loop(bot))
    reporter = asyncio.create_task(daily_report_loop(bot))

    logger.info("Starting %s v6 (button_style=%s, ai_gemini=%s)...", BOT_NAME, _SUPPORTS_BUTTON_STYLE, bool(GEMINI_API_KEY))
    try:
        await dp.start_polling(bot)
    finally:
        watcher.cancel()
        reporter.cancel()
        db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
