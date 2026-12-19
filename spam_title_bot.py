"""
BanShield Bot v4 (درع التحقق + الذكاء الاصطناعي الأمني)
========================================================

الجديد في v4:
    1. مساعد حماية ذكي بالذكاء الاصطناعي (Gemini API مع بديل محلي ذكي):
       - محصور تماماً في مواضيع: حماية حساب تلجرام، التحقق بخطوتين (2FA)،
         فحص الجلسات النشطة، التصيّد والروابط المشبوهة، وفك قيود @SpamBot.
       - يرفض بلطف أي سؤال خارج نطاق الحماية والأمان الرقمي.
       - يعمل فوراً حتى بدون GEMINI_API_KEY عبر قاعدة معرفة أمنية مدمجة،
         ويصبح أذكى وأشمل فور إضافة متغير البيئة GEMINI_API_KEY.
    2. فحص أمان الحساب التفاعلي (Security Checklist) بأزرار صح/خطأ ونسبة مئوية.
    3. مولّد رسالة التماس رسمية جاهزة للنسخ لفك قيد @SpamBot بالإنجليزية.
    4. فاحص ذكي للروابط المشبوهة / التصيّد داخل المجموعات (Phishing Shield).
    5. كل ميزات v3: الأزرار الملوّنة، صورة الترحيب، ترحيب الأعضاء الجدد (إيه/لا)،
       التحقق والرفع التلقائي بلقب «محظور» بالدليل الرسمي، لوحة /panel، سجل العمليات،
       الإحصائيات، نظام الإنذارات للروابط، والحماية الفورية من الفلود.

التشغيل:
    pip install "aiogram>=3.25,<4.0"
    export BOT_TOKEN="YOUR_TELEGRAM_BOT_TOKEN"
    export GEMINI_API_KEY="OPTIONAL_GEMINI_API_KEY"
    python3 spam_title_bot.py
"""

from __future__ import annotations

import asyncio
import html
import inspect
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
COOLDOWN_SECONDS = 30
AI_COOLDOWN_SECONDS = 4.0

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()

AI_SYSTEM_PROMPT = (
    "أنت «درع التحقق AI»، مساعد أمني عربي متخصص حصرياً في:\n"
    "1. حماية حساب تلجرام من الاختراق والتصيد (Phishing) والهندسة الاجتماعية.\n"
    "2. التحقق بخطوتين (2FA)، كلمة مرور السحابة، فحص الجلسات النشطة، والخصوصية.\n"
    "3. فهم قيود @SpamBot الرسمية وطريقة كتابة التماس (Appeal) مهذب لفك القيد.\n"
    "4. أمان المجموعات: كشف الروابط المشبوهة، السبام، البوتات الضارة، وصلاحيات المشرفين.\n"
    "قواعد صارمة:\n"
    "- أجب باللغة العربية الواضحة وبأسلوب مختصر ومفيد (أقل من 180 كلمة).\n"
    "- إذا سأل المستخدم عن أي موضوع خارج حماية الحساب أو الأمان الرقمي أو تلجرام "
    "(مثل كرة القدم، الطبخ، الواجبات المدرسية، السياسة، البرمجة العامة، الدردشة)، "
    "ارفض بلطف في جملة واحدة فقط: «أنا مساعد أمني مخصص فقط لحماية حسابات تلجرام، فك قيود @SpamBot، والخصوصية الرقمية.»\n"
    "- لا تطلب أبداً من المستخدم إرسال كلمة السر أو كود الدخول أو رقم البطاقة أو التوكن.\n"
    "- لا تقدّم أي طرق للاختراق أو تجاوز الأمان."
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
    "good news",
    "no limits",
    "free as a bird",
    "no restrictions",
    "أخبار سارة",
    "لا توجد قيود",
    "لا يوجد أي قيود",
    "غير مقيد",
    "غير مقيّد",
    "حر كالطائر",
    "bonne nouvelle",
    "aucune limite",
    "libre comme un oiseau",
    "pas de limite",
)

LIMITED_MARKERS = (
    "account is limited",
    "account was limited",
    "temporarily limited",
    "can only send messages to mutual",
    "while the account is limited",
    "some users are restricted",
    "released on",
    "unfortunately",
    "حسابك مقيّد",
    "حسابك مقيد",
    "تم تقييد",
    "حسابك محظور",
    "مقيّد مؤقت",
    "مقيد مؤقت",
    "يمكنك فقط إرسال الرسائل",
    "جهات الاتصال المتبادلة",
    "للأسف",
    "votre compte est limité",
    "compte limité",
    "limité temporairement",
    "contacts mutuels",
    "malheureusement",
)

SECURITY_CHECKLIST_ITEMS: tuple[tuple[str, str], ...] = (
    ("2fa", "تفعيل التحقق بخطوتين (2FA)"),
    ("sessions", "مراجعة الأجهزة والجلسات النشطة"),
    ("phone", "إخفاء رقم الهاتف (الخصوصية)"),
    ("groups", "تقييد من يستطيع إضافتك للمجموعات"),
    ("bots", "إيقاف البوتات غير الموثوقة"),
    ("email", "إضافة إيميل استرداد موثوق"),
)

# قاعدة معرفة محلية احتياطية عندما لا يكون GEMINI_API_KEY مضافاً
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
    """ينشئ زر Inline ملوّن (primary/success/danger) مع توافق تلقائي."""
    kwargs: dict[str, object] = {"text": text}
    if callback_data is not None:
        kwargs["callback_data"] = callback_data
    if url is not None:
        kwargs["url"] = url
    if style is not None and _SUPPORTS_BUTTON_STYLE:
        kwargs["style"] = style
    return InlineKeyboardButton(**kwargs)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# مساعد الحماية الذكي (AI Security Assistant)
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
            "• إذا كان القيد بالخطأ، اضغط زر <b>«📝 نموذج فك القيد»</b> من القائمة الرئيسية "
            "وارسل الرسالة الإنجليزية بأدب."
        )
    if any(k in q for k in ("اختراق", "تهكير", "مسروق", "جلس", "جهاز", "hack", "session", "كود")):
        return (
            "🚨 <b>لو تشك أن حسابك مخترق أو فيه جهاز غريب:</b>\n"
            "1. افتح <b>الإعدادات ← الأجهزة (Devices)</b> وانهِ كل الجلسات غير المعروفة فوراً.\n"
            "2. فعّل <b>التحقق بخطوتين (2FA)</b> بكلمة مرور قوية.\n"
            "3. لا تعطي كود الدخول المكون من 5 أرقام لأي شخص أو بوت أبداً!"
        )
    if any(k in q for k in ("رابط", "تصيد", "نصب", "احتيال", "phish", "scam", "link")):
        return (
            "🔍 <b>كيف تكتشف الروابط المزيّفة؟</b>\n"
            "• تجاهل روابط «تلجرام بريميوم مجاني» أو «هدايا نجوم» أو «تأكيد حسابك».\n"
            "• الروابط المختصرة (<code>bit.ly</code> / <code>tinyurl</code>) قد تخفي صفحات سرقة.\n"
            "• تلجرام الرسمي لا يطلب أبداً كود الدخول عبر موقع خارجي."
        )
    if any(k in q for k in ("2fa", "باسورد", "كلمة سر", "خصوص", "رقم", "هاتف", "privacy")):
        return (
            "🔐 <b>أهم 3 خطوات لحماية حسابك:</b>\n"
            "1. <b>التحقق بخطوتين:</b> الإعدادات ← الخصوصية والأمان ← Two-Step Verification.\n"
            "2. <b>رقم الهاتف:</b> اجعل رؤيته <b>لا أحد (Nobody)</b>.\n"
            "3. <b>المجموعات:</b> اجعل الإضافة لـ <b>جهات الاتصال فقط</b>.\n"
            "استخدم زر <b>«🔐 فحص أمان حسابي»</b> لتتبع كل الخطوات!"
        )
    return (
        "🛡️ لحماية حسابك في تلجرام:\n"
        "• فعّل <b>التحقق بخطوتين (2FA)</b> مع إيميل استرداد.\n"
        "• راقب <b>الأجهزة النشطة</b> أسبوعياً.\n"
        "• لا تضغط روابط مجهولة ولا تشارك كود الدخول أبداً.\n"
        "يمكنك سؤالي عن: <i>فك قيد SpamBot، تأمين الحساب، كشف الروابط المزيّفة، أو جلسات الأجهزة.</i>"
    )


async def ask_security_ai(question: str) -> str:
    """يجيب عن أسئلة الحماية فقط عبر Gemini API، مع بديل محلي فوري عند الغياب."""
    cleaned = " ".join(question.strip().split())[:500]
    if not cleaned:
        return "اكتب سؤالك عن حماية حساب تلجرام أو فك قيد @SpamBot."

    # فلتر محلي سريع لمنع استهلاك الـ API في أسئلة خارج التخصص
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
        async with aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=15)
        ) as http:
            async with http.post(url, json=payload) as resp:
                if resp.status != 200:
                    logger.warning("Gemini API returned status %s", resp.status)
                    return offline_security_answer(cleaned)
                data = await resp.json()
                candidates = data.get("candidates") or []
                if not candidates:
                    return offline_security_answer(cleaned)
                parts = (candidates[0].get("content") or {}).get("parts") or []
                text = "".join(p.get("text", "") for p in parts).strip()
                if not text:
                    return offline_security_answer(cleaned)
                return html.escape(text[:1500])
    except (aiohttp.ClientError, asyncio.TimeoutError, KeyError, ValueError) as err:
        logger.warning("AI call failed, falling back offline: %s", err)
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
    max_msgs: int = FLOOD_MAX_MESSAGES
    window_sec: float = FLOOD_WINDOW_SECONDS


@dataclass
class VerifySession:
    user_id: int
    chat_id: int
    step: Literal["captcha", "forward"]
    captcha_answer: int
    expires_at: float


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
# قاعدة البيانات (SQLite)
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
                    max_msgs        INTEGER NOT NULL DEFAULT 5,
                    window_sec      REAL NOT NULL DEFAULT 4.0
                );

                CREATE TABLE IF NOT EXISTS promoted_users (
                    chat_id     INTEGER NOT NULL,
                    user_id     INTEGER NOT NULL,
                    full_name   TEXT NOT NULL DEFAULT '',
                    promoted_at INTEGER NOT NULL,
                    approved_by INTEGER NOT NULL DEFAULT 0,
                    warnings    INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (chat_id, user_id)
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
                """
            )
            self._ensure_column("groups", "title", "TEXT NOT NULL DEFAULT ''")
            self._ensure_column("groups", "welcome_enabled", "INTEGER NOT NULL DEFAULT 1")
            self._ensure_column("promoted_users", "warnings", "INTEGER NOT NULL DEFAULT 0")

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
            max_msgs=int(row["max_msgs"]),
            window_sec=float(row["window_sec"]),
        )

    def list_groups(self, limit: int = 12) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT chat_id, title, mode FROM groups ORDER BY rowid DESC LIMIT ?",
            (limit,),
        ).fetchall()

    def update_group_flag(self, chat_id: int, field: str, value: str | int) -> None:
        allowed = {"mode", "anti_flood", "anti_link", "welcome_enabled"}
        if field not in allowed:
            raise ValueError(f"Unsupported field: {field}")
        self.get_group(chat_id)
        with self.conn:
            self.conn.execute(
                f"UPDATE groups SET {field} = ? WHERE chat_id = ?", (value, chat_id)
            )

    def add_promoted(
        self, chat_id: int, user_id: int, full_name: str, approved_by: int
    ) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO promoted_users (chat_id, user_id, full_name, promoted_at, approved_by, warnings)
                VALUES (?, ?, ?, ?, ?, 0)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET
                    full_name = excluded.full_name,
                    promoted_at = excluded.promoted_at,
                    approved_by = excluded.approved_by,
                    warnings = 0
                """,
                (chat_id, user_id, full_name[:120], int(time.time()), approved_by),
            )
            self._inc_stat(chat_id, "total_promoted")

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
            "SELECT user_id, full_name, promoted_at, warnings FROM promoted_users "
            "WHERE chat_id = ? ORDER BY promoted_at DESC LIMIT ?",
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
        return {
            "promoted_groups": int(promoted_cnt),
            "warnings": int(warnings_sum),
            "blacklisted_groups": int(banned_cnt),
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

    def _inc_stat(self, chat_id: int, field: str) -> None:
        self.conn.execute("INSERT OR IGNORE INTO stats (chat_id) VALUES (?)", (chat_id,))
        self.conn.execute(
            f"UPDATE stats SET {field} = {field} + 1 WHERE chat_id = ?", (chat_id,)
        )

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


def make_captcha() -> tuple[str, int, InlineKeyboardMarkup]:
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
# الحالة المؤقتة
# ---------------------------------------------------------------------------

sessions: dict[int, VerifySession] = {}
ai_chat_users: set[int] = set()
ai_cooldown: dict[int, float] = {}
verified_proofs: dict[tuple[int, int], VerifiedProof] = {}
flood_tracker: dict[tuple[int, int], Deque[float]] = defaultdict(deque)
request_cooldown: dict[tuple[int, int], float] = {}

db: Database | None = None
router = Router()


def get_db() -> Database:
    if db is None:
        raise RuntimeError("Database has not been initialized.")
    return db


# ---------------------------------------------------------------------------
# القوائم والأزرار الملوّنة
# ---------------------------------------------------------------------------

def build_home_caption(user_name: str) -> str:
    ai_badge = "مفعّل بـ Gemini" if GEMINI_API_KEY else "الوضع الذكي المدمج"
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
            [
                btn("🚀 ابدأ التحقق التلقائي الآن", style="success", callback_data="home:pick_group"),
            ],
            [
                btn("🤖 مساعد الحماية الذكي (AI)", style="primary", callback_data="home:ai"),
            ],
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
    rows: list[list[InlineKeyboardButton]] = []
    for key, label in SECURITY_CHECKLIST_ITEMS:
        is_on = key in checked
        rows.append(
            [
                btn(
                    f"{'✅' if is_on else '⬜'} {label}",
                    style="success" if is_on else "primary",
                    callback_data=f"chk:{key}",
                )
            ]
        )
    rows.append([btn("⬅️ رجوع للرئيسية", style="primary", callback_data="home:back")])
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


def build_panel_view(chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_db().get_group(chat_id)
    stats = get_db().get_stats(chat_id)
    mode_txt = "⚡ تلقائي بعد الدليل" if cfg.mode == "auto" else "🛡️ بموافقة أدمن"

    text = (
        f"⚙️ <b>لوحة تحكم {safe_name(BOT_NAME)}</b>\n"
        f"• المجموعة: <b>{safe_name(cfg.title or str(chat_id))}</b>\n\n"
        f"• وضع القبول: <b>{mode_txt}</b>\n"
        f"• ترحيب الأعضاء الجدد: <b>{'✅ مفعّل' if cfg.welcome_enabled else '⏸️ متوقف'}</b>\n"
        f"• منع الروابط والتصيد: <b>{'✅ مفعّل' if cfg.anti_link else '⏸️ متوقف'}</b>\n"
        f"• منع التكرار (Flood): <b>{'✅ مفعّل' if cfg.anti_flood else '⏸️ متوقف'}</b>\n"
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
                    f"الترحيب: {'✅' if cfg.welcome_enabled else '⏸️'}",
                    style="success" if cfg.welcome_enabled else "danger",
                    callback_data="pnl:welcome",
                ),
            ],
            [
                btn(
                    f"الروابط: {'✅' if cfg.anti_link else '⏸️'}",
                    style="success" if cfg.anti_link else "danger",
                    callback_data="pnl:antilink",
                ),
                btn(
                    f"التكرار: {'✅' if cfg.anti_flood else '⏸️'}",
                    style="success" if cfg.anti_flood else "danger",
                    callback_data="pnl:antiflood",
                ),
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


def build_verify_button_markup(bot_username: str, chat_id: int) -> InlineKeyboardMarkup:
    deep_link = f"https://t.me/{bot_username}?start=verify_{chat_id}"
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
            chat_id=chat_id,
            user_id=user_id,
            custom_title=CUSTOM_TITLE,
        )
    except TelegramBadRequest as err:
        logger.warning("Failed to promote %s in %s: %s", user_id, chat_id, err)
        return False, "تعذر الرفع. تأكد أن البوت مشرف وله صلاحية «إضافة مشرفين جدد»."
    except TelegramForbiddenError as err:
        logger.warning("Forbidden promoting %s in %s: %s", user_id, chat_id, err)
        return False, "تم طرد البوت أو سُحبت منه الصلاحيات."

    get_db().add_promoted(chat_id, user_id, full_name, approved_by)
    who = "تلقائي" if approved_by == 0 else f"بواسطة مشرف ({approved_by})"
    get_db().log_event(chat_id, user_id, "رفع لقب", f"{full_name} ({who})")
    return True, f"تم التحقق بنجاح ورفعك بلقب «{CUSTOM_TITLE}» (بدون صلاحيات خطيرة)!"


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
    except TelegramAPIError as err:
        logger.warning("Failed to demote %s in %s: %s", user_id, chat_id, err)
        return False
    get_db().remove_promoted(chat_id, user_id, count_demote=True)
    get_db().log_event(chat_id, user_id, "تنزيل لقب", reason)
    return True


async def punish_spammer(
    bot: Bot, message: Message, user_id: int, reason: str
) -> None:
    chat_id = message.chat.id
    try:
        await message.delete()
    except TelegramAPIError:
        pass

    await demote_from_title(bot, chat_id, user_id, reason=reason)
    get_db().add_blacklist(chat_id, user_id, reason)
    get_db().inc_stat(chat_id, "total_spam")
    get_db().log_event(chat_id, user_id, "حظر سبام", reason)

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
            f"🚫 تم تنزيل <b>{name}</b> من لقب «{CUSTOM_TITLE}» "
            f"وتقييده {MUTE_ON_SPAM_HOURS} ساعة.\nالسبب: {reason}",
        )
    except TelegramAPIError:
        pass


async def start_verification_session(
    message_or_cb: Message | CallbackQuery,
    bot: Bot,
    user_id: int,
    chat_id: int,
) -> None:
    ai_chat_users.discard(user_id)
    now = time.time()
    last_req = request_cooldown.get((chat_id, user_id), 0.0)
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

    if now - last_req < COOLDOWN_SECONDS:
        wait = int(COOLDOWN_SECONDS - (now - last_req))
        await reply(f"⏳ يرجى الانتظار <b>{wait} ثانية</b> قبل إعادة المحاولة.")
        return
    request_cooldown[(chat_id, user_id)] = now

    if get_db().is_blacklisted(chat_id, user_id):
        await reply("🚫 لا يمكنك طلب اللقب في هذه المجموعة لأنك في القائمة السوداء.")
        return

    if get_db().is_promoted(chat_id, user_id):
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
        await reply("🛡️ أنت مشرف بالفعل في هذه المجموعة.")
        return

    prompt, answer, keyboard = make_captcha()
    sessions[user_id] = VerifySession(
        user_id=user_id,
        chat_id=chat_id,
        step="captcha",
        captcha_answer=answer,
        expires_at=now + SESSION_TTL_SECONDS,
    )
    cfg = get_db().get_group(chat_id)
    grp_label = safe_name(cfg.title or str(chat_id))
    await reply(
        f"🔐 <b>التحقق التلقائي لمجموعة: {grp_label}</b>\n\n"
        f"<b>الخطوة 1 من 2 — كابتشا ضد البوتات:</b>\n{prompt}",
        reply_markup=keyboard,
    )


# ---------------------------------------------------------------------------
# الترحيب بكل عضو جديد في المجموعة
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
        if member.is_bot or get_db().is_blacklisted(message.chat.id, member.id):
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
        await message.answer(
            f"أهلاً {mention} 👋\n\n"
            "هل حسابك <b>محظور / مقيّد من تلجرام (SpamBot)</b>؟\n"
            "• اضغط <b>الأحمر</b> إذا محظور للتحقق التلقائي في الخاص.\n"
            "• اضغط <b>الأخضر</b> إذا لا، وسنحذف الرسالة فوراً.",
            reply_markup=keyboard,
        )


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
    if action == "wno":
        await callback.answer("مرحباً بك معنا!")
        try:
            await callback.message.delete()
        except TelegramAPIError:
            pass
        return

    await callback.answer("افتح الخاص وسيتم التحقق ورفعك تلقائياً!")
    if get_db().is_blacklisted(chat_id, target_id):
        await callback.message.edit_text(
            "🚫 لا يمكنك طلب اللقب في هذه المجموعة لأنك في القائمة السوداء."
        )
        return

    me = await bot.get_me()
    markup = build_verify_button_markup(me.username or "", chat_id)
    mention = f'<a href="tg://user?id={target_id}">{safe_name(callback.from_user.full_name)}</a>'
    await callback.message.edit_text(
        f"⚡ {mention}، اضغط الزر بالأسفل لفتح خاص <b>{safe_name(BOT_NAME)}</b>.\n"
        f"سيتحقق البوت من دليلك الرسمي (<b>@SpamBot</b>) ويرفعك <b>تلقائياً</b> بلقب «{CUSTOM_TITLE}»!",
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
    if not message.from_user or not await is_group_admin(
        bot, message.chat.id, message.from_user.id
    ):
        await message.reply("هذا الأمر مخصص لمشرفي المجموعة فقط.")
        return

    missing = await check_bot_permissions(bot, message.chat.id)
    if missing:
        items = "\n".join(f"• {m}" for m in missing)
        await message.reply(f"⚠️ يرجى منح البوت الصلاحيات التالية أولاً:\n{items}")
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
    elif action == "welcome":
        get_db().update_group_flag(chat_id, "welcome_enabled", 0 if cfg.welcome_enabled else 1)
        await callback.answer("تم تحديث الترحيب التلقائي.")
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
            f"البوت يتحقق من الدليل ويرفعك <b>تلقائياً</b> بلقب «{CUSTOM_TITLE}» بدون انتظار مشرفين!",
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
            lines = [
                f"• <b>{safe_name(r['action'])}</b> — {safe_name(r['detail'])} ({fmt_time_ago(int(r['created_at']))})"
                for r in logs
            ]
            txt = "📜 <b>آخر 10 عمليات:</b>\n\n" + "\n".join(lines)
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
                lines.append(
                    f"• <a href=\"tg://user?id={uid}\">{nm}</a> (إنذارات: {warns}/{MAX_LINK_WARNINGS})"
                )
                buttons.append(
                    [
                        btn(
                            f"⬇️ تنزيل {(r['full_name'] or str(uid))[:18]}",
                            style="danger",
                            callback_data=f"dem:{chat_id}:{uid}",
                        )
                    ]
                )
            txt = f"📋 <b>المرفوعون بلقب «{CUSTOM_TITLE}» ({len(rows)}):</b>\n" + "\n".join(lines)
        buttons.append([btn("⬅️ رجوع للوحة", style="primary", callback_data="pnl:back")])
        await callback.message.edit_text(
            txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons)
        )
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
    ok = await demote_from_title(
        bot, chat_id, target_id, reason=f"تنزيل بواسطة {callback.from_user.full_name}"
    )
    await callback.answer("✅ تم تنزيل العضو." if ok else "⚠️ تعذر التنزيل.", show_alert=True)
    if callback.message:
        text, keyboard = build_panel_view(chat_id)
        try:
            await callback.message.edit_text(text, reply_markup=keyboard)
        except TelegramBadRequest:
            pass


@router.message(Command("untitle"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_untitle(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(
        bot, message.chat.id, message.from_user.id
    ):
        await message.reply("هذا الأمر مخصص لمشرفي المجموعة فقط.")
        return
    target = message.reply_to_message.from_user if message.reply_to_message else None
    if not target:
        await message.reply("يرجى الرد على رسالة العضو بأمر /untitle.")
        return
    ok = await demote_from_title(
        bot, message.chat.id, target.id, reason=f"تنزيل بواسطة {message.from_user.full_name}"
    )
    if ok:
        await message.reply(f"✅ تم تنزيل <b>{safe_name(target.full_name)}</b> من لقب «{CUSTOM_TITLE}».")
    else:
        await message.reply("⚠️ تعذر التنزيل (قد لا يكون البوت هو من رفعه).")


@router.message(Command("banreq"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_banreq(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(
        bot, message.chat.id, message.from_user.id
    ):
        await message.reply("هذا الأمر مخصص لمشرفي المجموعة فقط.")
        return
    target = message.reply_to_message.from_user if message.reply_to_message else None
    if not target:
        await message.reply("يرجى الرد على رسالة العضو بأمر /banreq.")
        return
    await demote_from_title(bot, message.chat.id, target.id, reason="حظر من طلب اللقب")
    get_db().add_blacklist(message.chat.id, target.id, "حظر يدوي من الأدمن")
    get_db().log_event(message.chat.id, target.id, "قائمة سوداء", f"بواسطة {message.from_user.full_name}")
    await message.reply(
        f"🚫 تم منع <b>{safe_name(target.full_name)}</b> من طلب لقب «{CUSTOM_TITLE}» مجدداً."
    )


@router.message(Command("unbanreq"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_unbanreq(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(
        bot, message.chat.id, message.from_user.id
    ):
        await message.reply("هذا الأمر مخصص لمشرفي المجموعة فقط.")
        return
    target = message.reply_to_message.from_user if message.reply_to_message else None
    if not target:
        await message.reply("يرجى الرد على رسالة العضو بأمر /unbanreq.")
        return
    removed = get_db().remove_blacklist(message.chat.id, target.id)
    if removed:
        await message.reply(f"✅ تمت إزالة <b>{safe_name(target.full_name)}</b> من القائمة السوداء.")
    else:
        await message.reply("هذا العضو ليس في القائمة السوداء.")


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
        await message.reply(
            "🤖 <b>مساعد الحماية الذكي</b>\n"
            "اكتب سؤالك بعد الأمر، مثال:\n"
            "<code>/ai كيف أفك قيد حسابي من SpamBot؟</code>\n"
            "<code>/ai كيف أحمي حسابي من الاختراق؟</code>"
        )
        return
    answer = await ask_security_ai(question)
    await message.reply(answer)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.reply(
        f"<b>أوامر {safe_name(BOT_NAME)}:</b>\n"
        "/start — القائمة الرئيسية وجميع الخدمات\n"
        "/ai — سؤال مساعد الحماية الذكي (أمان حساب / SpamBot فقط)\n"
        "/panel أو /setup — لوحة تحكم المشرفين داخل المجموعة\n"
        "/untitle — (بالرد) تنزيل عضو من لقب «محظور»\n"
        "/banreq — (بالرد) منع عضو من طلب اللقب\n"
        "/unbanreq — (بالرد) إزالة المنع\n"
        "/cancel — إلغاء التحقق أو وضع المحادثة مع المساعد"
    )


# ---------------------------------------------------------------------------
# مسار /start والقائمة التفاعلية والمساعد الذكي
# ---------------------------------------------------------------------------

@router.message(Command("cancel"), F.chat.type == ChatType.PRIVATE)
async def cmd_cancel(message: Message) -> None:
    if not message.from_user:
        return
    s = sessions.pop(message.from_user.id, None)
    was_ai = message.from_user.id in ai_chat_users
    ai_chat_users.discard(message.from_user.id)
    if s or was_ai:
        await message.reply("تم إلغاء العملية الحالية.")
    else:
        await message.reply("لا توجد عملية نشطة حالياً.")


@router.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def cmd_start_dm(message: Message, command: CommandObject, bot: Bot) -> None:
    user = message.from_user
    if not user:
        return
    ai_chat_users.discard(user.id)

    payload = command.args or ""
    if payload.startswith("verify_"):
        try:
            chat_id = int(payload.removeprefix("verify_"))
        except ValueError:
            await message.reply("الرابط غير صالح.")
            return
        await start_verification_session(message, bot, user.id, chat_id)
        return

    me = await bot.get_me()
    caption = build_home_caption(user.full_name)
    keyboard = build_home_keyboard(me.username or "")
    if BANNER_PATH.exists():
        await message.answer_photo(
            photo=FSInputFile(BANNER_PATH),
            caption=caption,
            reply_markup=keyboard,
        )
    else:
        await message.answer(caption, reply_markup=keyboard)


@router.callback_query(F.data.startswith(("home:", "chk:")))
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
        await edit_body(
            build_home_caption(callback.from_user.full_name),
            build_home_keyboard(me.username or ""),
        )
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
            "انسخ النص الإنجليزي التالي وأرسله لـ <b>@SpamBot</b> (بعد اختيار خيار الاعتراض/Mistake):\n\n"
            "<code>Hello Telegram team, I believe my account was limited by mistake. "
            "I do not send spam or unwanted messages. Please review my account and remove the restriction. Thank you!</code>",
            appeal_kb,
        )
        return

    if action == "ai":
        sessions.pop(callback.from_user.id, None)
        ai_chat_users.add(callback.from_user.id)
        mode_note = "مدعوم بـ Gemini AI" if GEMINI_API_KEY else "الوضع الذكي المدمج"
        await edit_body(
            f"🤖 <b>مساعد الحماية الذكي ({mode_note})</b>\n\n"
            "أجب على كل أسئلتك حول:\n"
            "• حماية حساب تلجرام والـ 2FA\n"
            "• كشف الروابط المشبوهة والتصيّد\n"
            "• فحص الأجهزة والجلسات النشطة\n"
            "• فك قيود <b>@SpamBot</b>\n\n"
            "👇 <b>أرسل سؤالك الآن مباشرة في رسالة نصية!</b>\n"
            "<i>(أرسل /cancel أو اضغط رجوع للخروج من وضع المساعد.)</i>",
            back_kb,
        )
        return

    if action == "guide":
        ai_chat_users.discard(callback.from_user.id)
        await edit_body(
            f"❓ <b>كيف يشتغل {safe_name(BOT_NAME)}؟</b>\n\n"
            "1️⃣ اضغط <b>«ابدأ التحقق التلقائي»</b> واختر المجموعة.\n"
            "2️⃣ حلّ الكابتشا البسيطة ضد البوتات الوهمية.\n"
            "3️⃣ افتح <b>@SpamBot</b> الرسمي واضغط <code>/start</code>.\n"
            "4️⃣ اعمل <b>تحويل (Forward)</b> لرد @SpamBot مباشرة هنا.\n\n"
            f"⚡ <b>يتحقق البوت وحده ويرفعك تلقائياً بلقب «{CUSTOM_TITLE}» خلال ثوانٍ!</b>",
            back_kb,
        )
        return

    if action == "profile":
        ai_chat_users.discard(callback.from_user.id)
        s = get_db().get_user_summary(callback.from_user.id)
        checked = len(get_db().get_checklist(callback.from_user.id))
        await edit_body(
            f"📊 <b>ملفك الشخصي — {safe_name(callback.from_user.full_name)}</b>\n\n"
            f"• المعرّف الرقمي: <code>{callback.from_user.id}</code>\n"
            f"• المجموعات المرفوع فيها بلقب «{CUSTOM_TITLE}»: <b>{s['promoted_groups']}</b>\n"
            f"• إجمالي الإنذارات: <b>{s['warnings']}</b>\n"
            f"• نقاط أمان الحساب: <b>{checked}/{len(SECURITY_CHECKLIST_ITEMS)}</b>\n"
            f"• محظور في قائمة سوداء: <b>{s['blacklisted_groups']}</b> مجموعة",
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
                "⚠️ لم أجد مجموعات مشتركة جاهزة حالياً.\n\n"
                "تأكد أن البوت مضاف في المجموعة وأن المشرف شغّل <code>/panel</code> مرة واحدة على الأقل، "
                "أو اضغط زر <b>«إيه، محظور»</b> داخل المجموعة مباشرة.",
                back_kb,
            )
            return

        buttons.append([btn("⬅️ رجوع للرئيسية", style="primary", callback_data="home:back")])
        await edit_body(
            "👇 <b>اختر المجموعة التي تريد التحقق فيها:</b>",
            InlineKeyboardMarkup(inline_keyboard=buttons),
        )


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
    if not session or time.time() > session.expires_at:
        sessions.pop(user.id, None)
        if callback.message:
            try:
                await callback.message.edit_caption(caption="⌛ انتهت صلاحية الجلسة. اضغط /start مجدداً.")
            except TelegramBadRequest:
                await callback.message.edit_text("⌛ انتهت صلاحية الجلسة. اضغط /start مجدداً.")
        return

    if session.step != "captcha":
        return
    try:
        chosen = int((callback.data or "").split(":", 1)[1])
    except ValueError:
        return

    async def set_msg(text: str, kb: InlineKeyboardMarkup | None = None) -> None:
        if not callback.message:
            return
        try:
            await callback.message.edit_caption(caption=text, reply_markup=kb)
        except TelegramBadRequest:
            await callback.message.edit_text(text=text, reply_markup=kb)

    if chosen != session.captcha_answer:
        sessions.pop(user.id, None)
        await set_msg("❌ إجابة خاطئة. اضغط /start لإعادة المحاولة.")
        return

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
        "1. اضغط زر <b>فتح @SpamBot</b> بالأسفل واضغط <code>/start</code>.\n"
        "2. اعمل <b>تحويل (Forward)</b> لرد @SpamBot مباشرة إلى هنا.\n\n"
        f"⏱️ يجب أن تكون الرسالة جديدة (خلال آخر <b>{mins} دقائق</b>).",
        kb=spambot_kb,
    )


@router.callback_query(F.data == "vfy:cancel")
async def on_cancel_button(callback: CallbackQuery) -> None:
    await callback.answer("تم الإلغاء.")
    sessions.pop(callback.from_user.id, None)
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

    # 1. أولاً: إذا المستخدم في جلسة تحقق @SpamBot
    session = sessions.get(user.id)
    if session:
        if time.time() > session.expires_at:
            sessions.pop(user.id, None)
            await message.reply("⌛ انتهت صلاحية الجلسة. اضغط /start للبدء مجدداً.")
            return
        if session.step != "forward":
            return

        origin = message.forward_origin
        if not isinstance(origin, MessageOriginUser):
            await message.reply(
                "⚠️ هذا ليس تحويلاً رسمياً! يرجى عمل <b>تحويل (Forward)</b> لرسالة @SpamBot وليس نسخها."
            )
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
            await message.reply(
                f"⚠️ هذه الرسالة قديمة ({age_sec // 60} دقيقة). افتح @SpamBot واضغط /start وحوّل الرد الجديد (آخر {mins} دقائق)."
            )
            return

        origin_ts = int(origin_dt.timestamp())
        chat_id = session.chat_id
        if get_db().is_proof_used(chat_id, user.id, origin_ts):
            await message.reply("⚠️ تم استخدام هذه الرسالة من قبل. يرجى طلب رد جديد من @SpamBot.")
            return

        raw_text = message.text or ""
        verdict = analyze_spambot_text(raw_text)
        if verdict == "free":
            sessions.pop(user.id, None)
            get_db().inc_stat(chat_id, "total_rejected")
            get_db().log_event(chat_id, user.id, "رفض تلقائي", "الحساب غير مقيد")
            await message.reply(
                "ℹ️ بحسب رد @SpamBot، حسابك <b>غير مقيّد</b>، لذلك لا تحتاج إلى لقب «محظور»."
            )
            return
        if verdict == "unknown":
            await message.reply(
                "⚠️ لم أتمكن من قراءة حالة الحساب. يرجى تحويل أول رد يصلك من @SpamBot بعد أمر /start."
            )
            return

        get_db().mark_proof_used(chat_id, user.id, origin_ts)
        sessions.pop(user.id, None)
        cfg = get_db().get_group(chat_id)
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

        if cfg.mode == "auto":
            ok, info = await promote_with_banned_title(
                bot, chat_id, user.id, user.full_name, approved_by=0
            )
            await message.reply(f"{'🎉' if ok else '⚠️'} {info}")
            if ok:
                try:
                    await bot.send_message(
                        chat_id,
                        f"⚡ تم التحقق التلقائي من <a href=\"tg://user?id={user.id}\">{safe_name(user.full_name)}</a> "
                        f"عبر <b>@SpamBot</b> (منذ {proof.age_seconds}ث) ورفعه بلقب «{CUSTOM_TITLE}» بدون صلاحيات خطيرة!",
                    )
                except TelegramAPIError:
                    pass
            return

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
                f"📩 <b>طلب جديد للقب «{CUSTOM_TITLE}» (بدليل رسمي ✅)</b>\n\n"
                f"• العضو: <a href=\"tg://user?id={user.id}\">{safe_name(user.full_name)}</a> ({safe_name(proof.username)})\n"
                f"• المصدر: <b>@SpamBot الرسمي</b> (منذ <b>{proof.age_seconds}ث</b>)\n"
                f"• مقتطف الرد:\n<blockquote>{safe_name(proof.excerpt)}</blockquote>",
                reply_markup=keyboard,
            )
            await message.reply("✅ تم التحقق من دليلك الرسمي وإرسال الطلب لمشرفي المجموعة.")
        except TelegramAPIError:
            await message.reply("⚠️ تعذر إرسال الطلب إلى المجموعة.")
        return

    # 2. ثانياً: إذا المستخدم في وضع المحادثة مع مساعد الحماية الذكي
    if user.id in ai_chat_users and message.text:
        now = time.monotonic()
        if now - ai_cooldown.get(user.id, 0.0) < AI_COOLDOWN_SECONDS:
            await message.reply("⏳ انتظر ثوانٍ قليلة قبل السؤال التالي.")
            return
        ai_cooldown[user.id] = now

        # فحص سريع لو أرسل المستخدم رابطاً مشبوهاً مباشرة
        phishing_note = analyze_suspicious_link(message.text)
        if phishing_note:
            await message.reply(
                f"🚨 <b>تحذير أمني:</b> {phishing_note}!\n"
                "لا تضغط على هذا الرابط ولا تدخل أي بيانات أو كود دخول."
            )
            return

        answer = await ask_security_ai(message.text)
        await message.reply(
            answer,
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[[btn("⬅️ رجوع للقائمة الرئيسية", style="primary", callback_data="home:back")]]
            ),
        )


# ---------------------------------------------------------------------------
# قرار الأدمن (عند تفعيل وضع الموافقة اليدوية)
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
        await callback.answer("هذه الأزرار لمشرفي المجموعة فقط.", show_alert=True)
        return
    await callback.answer()
    admin_name = safe_name(callback.from_user.full_name)

    if action == "rejc":
        verified_proofs.pop((chat_id, target_user_id), None)
        get_db().inc_stat(chat_id, "total_rejected")
        get_db().log_event(chat_id, target_user_id, "رفض أدمن", f"بواسطة {callback.from_user.full_name}")
        if callback.message:
            await callback.message.edit_text(f"❌ تم رفض الطلب بواسطة <b>{admin_name}</b>.")
        return

    if action == "blck":
        verified_proofs.pop((chat_id, target_user_id), None)
        get_db().inc_stat(chat_id, "total_rejected")
        get_db().add_blacklist(chat_id, target_user_id, f"رفض وحظر بواسطة {callback.from_user.full_name}")
        get_db().log_event(chat_id, target_user_id, "قائمة سوداء", f"بواسطة {callback.from_user.full_name}")
        if callback.message:
            await callback.message.edit_text(f"🚫 تم رفض الطلب وحظر العضو بواسطة <b>{admin_name}</b>.")
        return

    proof = verified_proofs.pop((chat_id, target_user_id), None)
    if proof is None:
        if callback.message:
            await callback.message.edit_text("⚠️ تمت معالجة هذا الطلب مسبقاً أو انتهت صلاحيته.")
        return

    try:
        target_member = await bot.get_chat_member(chat_id, target_user_id)
        target_name = target_member.user.full_name
    except TelegramAPIError:
        if callback.message:
            await callback.message.edit_text("⚠️ تعذر الوصول لبيانات العضو.")
        return

    ok, info = await promote_with_banned_title(
        bot, chat_id, target_user_id, target_name, approved_by=callback.from_user.id
    )
    if callback.message:
        if ok:
            await callback.message.edit_text(
                f"✅ تمت الموافقة على <a href=\"tg://user?id={target_user_id}\">{safe_name(target_name)}</a> "
                f"ورفعه بلقب «{CUSTOM_TITLE}» بواسطة <b>{admin_name}</b>."
            )
        else:
            await callback.message.edit_text(f"⚠️ {info}")


# ---------------------------------------------------------------------------
# المراقبة التلقائية ضد السبام والتصيّد بعد الرفع
# ---------------------------------------------------------------------------

@router.message(F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def monitor_promoted_messages(message: Message, bot: Bot) -> None:
    if message.chat.title:
        get_db().upsert_group_title(message.chat.id, message.chat.title)

    user = message.from_user
    if not user or user.is_bot:
        return
    chat_id = message.chat.id

    if not get_db().is_promoted(chat_id, user.id):
        return

    cfg = get_db().get_group(chat_id)
    raw_text = message.text or message.caption or ""

    # 1. كشف روابط التصيّد/الاحتيال -> تنزيل فوري
    if cfg.anti_link and analyze_suspicious_link(raw_text):
        await punish_spammer(bot, message, user.id, "إرسال رابط تصيّد أو اختصار مشبوه")
        return

    # 2. الروابط العادية -> إنذار 1/2 ثم تنزيل
    if cfg.anti_link and has_disallowed_link(message):
        try:
            await message.delete()
        except TelegramAPIError:
            pass
        warns = get_db().add_warning(chat_id, user.id)
        get_db().log_event(chat_id, user.id, "إنذار رابط", f"{warns}/{MAX_LINK_WARNINGS}")
        if warns >= MAX_LINK_WARNINGS:
            await punish_spammer(bot, message, user.id, "تكرار إرسال روابط أو معرّفات ممنوعة")
        else:
            await message.answer(
                f"⚠️ تحذير <b>{warns}/{MAX_LINK_WARNINGS}</b> لـ <b>{safe_name(user.full_name)}</b>: "
                f"ممنوع إرسال الروابط أو المعرّفات لأصحاب لقب «{CUSTOM_TITLE}»."
            )
        return

    # 3. التكرار السريع (Flood)
    if cfg.anti_flood:
        now = time.monotonic()
        dq = flood_tracker[(chat_id, user.id)]
        dq.append(now)
        while dq and now - dq[0] > cfg.window_sec:
            dq.popleft()
        if len(dq) >= cfg.max_msgs:
            dq.clear()
            await punish_spammer(bot, message, user.id, "تكرار رسائل (سبام / Flood)")


# ---------------------------------------------------------------------------
# ضبط أوامر تلجرام ونقطة الدخول
# ---------------------------------------------------------------------------

async def setup_bot_commands(bot: Bot) -> None:
    try:
        await bot.set_my_commands(
            [
                BotCommand(command="start", description="القائمة الرئيسية والخدمات"),
                BotCommand(command="ai", description="سؤال مساعد الحماية الذكي"),
                BotCommand(command="help", description="شرح طريقة الاستخدام"),
                BotCommand(command="cancel", description="إلغاء العملية الحالية"),
            ],
            scope=BotCommandScopeAllPrivateChats(),
        )
        await bot.set_my_commands(
            [
                BotCommand(command="panel", description="لوحة تحكم المشرفين بالأزرار"),
                BotCommand(command="setup", description="إعداد وتفعيل البوت في المجموعة"),
                BotCommand(command="ai", description="مساعد الحماية والأمان الرقمي"),
                BotCommand(command="untitle", description="تنزيل عضو من لقب محظور (بالرد)"),
                BotCommand(command="banreq", description="منع عضو من طلب اللقب (بالرد)"),
                BotCommand(command="unbanreq", description="إزالة عضو من القائمة السوداء"),
            ],
            scope=BotCommandScopeAllGroupChats(),
        )
    except TelegramAPIError as err:
        logger.warning("Could not register bot commands: %s", err)


async def main() -> None:
    global db
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "BOT_TOKEN غير موجود. عيّنه قبل التشغيل:\n"
            "  export BOT_TOKEN='YOUR_TOKEN_HERE'"
        )

    db = Database(DB_PATH)
    bot = Bot(
        token=token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher()
    dp.include_router(router)
    await setup_bot_commands(bot)

    logger.info(
        "Starting %s v4 (button_style=%s, ai_gemini=%s, banner=%s)...",
        BOT_NAME,
        _SUPPORTS_BUTTON_STYLE,
        bool(GEMINI_API_KEY),
        BANNER_PATH.exists(),
    )
    try:
        await dp.start_polling(bot)
    finally:
        db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
