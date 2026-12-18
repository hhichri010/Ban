"""
SpamTitleBot v2 — بوت رفع المقيّدين (SpamBot) بلقب «محظور» مع تحقق صارم ولوحة تحكم
==================================================================================

الميزات الأساسية:
    1. ترحيب تلقائي بكل عضو جديد مع زرّين:
       - [🔴 إيه، محظور]  -> يوجّهه فوراً إلى الخاص لإثبات التقييد بالدليل.
       - [🟢 لا، مش محظور] -> يحذف رسالة الترحيب فوراً.
       (الأزرار مرتبطة بصاحب الدخول فقط — لا يمكن لأحد آخر الضغط مكان غيره.)
    2. لا يتم رفع أي عضو أبداً بدون المرور بالتحقق الكامل في الخاص:
       - الخطوة 1: كابتشا حسابية عشوائية ضد البوتات الوهمية.
       - الخطوة 2: تحويل (Forward) رسالة رد @SpamBot الرسمية الحديثة (آخر 3 دقائق)
         وفحص المصدر الأصلي (is_bot=True و username=spambot) والنص (AR/EN/FR)
         مع منع إعادة استخدام نفس الرسالة المحوّلة.
    3. وضع القبول الافتراضي: موافقة الأدمن (Approval Mode) مع بطاقة دليل كاملة
       تتضمن اسم العضو، وقت التحويل، ومقتطفاً من رد @SpamBot + أزرار:
       [✅ قبول ورفع «محظور»] [❌ رفض] [🚫 حظر من الطلب].
       يمكن للأدمن التبديل إلى الوضع التلقائي (يبقى مشروطاً بالدليل الكامل أيضاً).
    4. لوحة تحكم تفاعلية بالأزرار (/panel أو /setup) بدون الحاجة لحفظ الأوامر:
       - وضع القبول، منع الروابط، منع التكرار، رسالة الترحيب، الإحصائيات،
         قائمة المرفوعين مع تنزيل مباشر، ونشر زر طلب اللقب.
    5. حماية ذكية بعد الرفع:
       - نظام إنذارات للروابط (إنذار 1/2 ثم تنزيل وتقييد 24 ساعة وقائمة سوداء).
       - تنزيل وتقييد فوري عند التكرار السريع (Flood).

التشغيل:
    pip install "aiogram>=3.13,<4.0"
    export BOT_TOKEN="YOUR_TELEGRAM_BOT_TOKEN"
    python3 spam_title_bot.py
"""

from __future__ import annotations

import asyncio
import html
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
    CallbackQuery,
    ChatPermissions,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    MessageOriginUser,
)

# ---------------------------------------------------------------------------
# الإعدادات العامة
# ---------------------------------------------------------------------------

CUSTOM_TITLE = "محظور"
DB_PATH = Path(os.getenv("DB_PATH", "spam_title_bot.db"))
FORWARD_MAX_AGE_SECONDS = int(os.getenv("FORWARD_MAX_AGE_SECONDS", "180"))  # 3 دقائق
SESSION_TTL_SECONDS = 600  # 10 دقائق
FLOOD_MAX_MESSAGES = 5
FLOOD_WINDOW_SECONDS = 4.0
MAX_LINK_WARNINGS = 2
MUTE_ON_SPAM_HOURS = 24
COOLDOWN_SECONDS = 45

LINK_PATTERN = re.compile(
    r"(https?://\S+|www\.\S+|t\.me/\S+|tg://\S+|@[A-Za-z0-9_]{4,})",
    re.IGNORECASE,
)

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

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("spam_title_bot")

SpamCheckResult = Literal["limited", "free", "unknown"]
GroupMode = Literal["auto", "approval"]


# ---------------------------------------------------------------------------
# نماذج البيانات
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GroupConfig:
    chat_id: int
    mode: GroupMode = "approval"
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
    welcome_message_id: int | None = None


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
# قاعدة البيانات (SQLite) مع ترحيل تلقائي آمن
# ---------------------------------------------------------------------------

class Database:
    """طبقة تخزين SQLite للمجموعات والمرفوعين والقائمة السوداء والإحصائيات."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self.conn:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS groups (
                    chat_id         INTEGER PRIMARY KEY,
                    mode            TEXT NOT NULL DEFAULT 'approval',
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
                """
            )
            self._ensure_column("groups", "welcome_enabled", "INTEGER NOT NULL DEFAULT 1")
            self._ensure_column("promoted_users", "warnings", "INTEGER NOT NULL DEFAULT 0")

    def _ensure_column(self, table: str, column: str, definition: str) -> None:
        cols = {
            row["name"]
            for row in self.conn.execute(f"PRAGMA table_info({table})").fetchall()
        }
        if column not in cols:
            self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def get_group(self, chat_id: int) -> GroupConfig:
        row = self.conn.execute(
            "SELECT * FROM groups WHERE chat_id = ?", (chat_id,)
        ).fetchone()
        if not row:
            with self.conn:
                self.conn.execute(
                    "INSERT OR IGNORE INTO groups (chat_id) VALUES (?)",
                    (chat_id,),
                )
            return GroupConfig(chat_id=chat_id)
        mode: GroupMode = "auto" if row["mode"] == "auto" else "approval"
        return GroupConfig(
            chat_id=row["chat_id"],
            mode=mode,
            anti_flood=bool(row["anti_flood"]),
            anti_link=bool(row["anti_link"]),
            welcome_enabled=bool(row["welcome_enabled"]),
            max_msgs=int(row["max_msgs"]),
            window_sec=float(row["window_sec"]),
        )

    def update_group_flag(self, chat_id: int, field: str, value: str | int) -> None:
        allowed = {"mode", "anti_flood", "anti_link", "welcome_enabled"}
        if field not in allowed:
            raise ValueError(f"Unsupported group config field: {field}")
        self.get_group(chat_id)
        with self.conn:
            self.conn.execute(
                f"UPDATE groups SET {field} = ? WHERE chat_id = ?",
                (value, chat_id),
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
        row = self.conn.execute(
            "SELECT 1 FROM promoted_users WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()
        return row is not None

    def list_promoted(self, chat_id: int, limit: int = 30) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT user_id, full_name, promoted_at, warnings FROM promoted_users "
            "WHERE chat_id = ? ORDER BY promoted_at DESC LIMIT ?",
            (chat_id, limit),
        ).fetchall()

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
        row = self.conn.execute(
            "SELECT 1 FROM blacklist WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()
        return row is not None

    def is_proof_used(self, chat_id: int, user_id: int, origin_ts: int) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM used_proofs WHERE chat_id = ? AND user_id = ? AND origin_ts = ?",
            (chat_id, user_id, origin_ts),
        ).fetchone()
        return row is not None

    def mark_proof_used(self, chat_id: int, user_id: int, origin_ts: int) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT OR IGNORE INTO used_proofs (chat_id, user_id, origin_ts) "
                "VALUES (?, ?, ?)",
                (chat_id, user_id, origin_ts),
            )

    def _inc_stat(self, chat_id: int, field: str) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO stats (chat_id) VALUES (?)", (chat_id,)
        )
        self.conn.execute(
            f"UPDATE stats SET {field} = {field} + 1 WHERE chat_id = ?",
            (chat_id,),
        )

    def inc_stat(self, chat_id: int, field: str) -> None:
        allowed = {"total_promoted", "total_rejected", "total_demoted", "total_spam"}
        if field not in allowed:
            return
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
# منطق التحقق النقي
# ---------------------------------------------------------------------------

def analyze_spambot_text(text: str) -> SpamCheckResult:
    """يحلّل نص رسالة @SpamBot ويرجّع limited أو free أو unknown."""
    normalized = " ".join(text.lower().split())
    if not normalized:
        return "unknown"
    if any(marker in normalized for marker in FREE_MARKERS):
        return "free"
    if any(marker in normalized for marker in LIMITED_MARKERS):
        return "limited"
    return "unknown"


def has_disallowed_link(message: Message) -> bool:
    """يتحقق من وجود روابط أو معرّفات إعلانية في الرسالة."""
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
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1] + "…"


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
            [
                InlineKeyboardButton(text=str(opt), callback_data=f"cap:{opt}")
                for opt in shuffled
            ]
        ]
    )
    return f"كم ناتج: <b>{a} + {b}</b> ؟", answer, keyboard


# ---------------------------------------------------------------------------
# الحالة المؤقتة في الذاكرة
# ---------------------------------------------------------------------------

sessions: dict[int, VerifySession] = {}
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
# بناء لوحات الأزرار
# ---------------------------------------------------------------------------

def build_panel_view(chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_db().get_group(chat_id)
    stats = get_db().get_stats(chat_id)

    mode_txt = "🛡️ موافقة أدمن (الأكثر أماناً)" if cfg.mode == "approval" else "⚡ تلقائي بعد إثبات الدليل"
    link_txt = "✅ مفعّل" if cfg.anti_link else "⏸️ متوقف"
    flood_txt = "✅ مفعّل" if cfg.anti_flood else "⏸️ متوقف"
    welcome_txt = "✅ مفعّل" if cfg.welcome_enabled else "⏸️ متوقف"

    text = (
        f"⚙️ <b>لوحة تحكم بوت لقب «{CUSTOM_TITLE}»</b>\n\n"
        f"• وضع القبول: <b>{mode_txt}</b>\n"
        f"• رسالة الترحيب (إيه/لا): <b>{welcome_txt}</b>\n"
        f"• منع الروابط للمرفوعين: <b>{link_txt}</b> (تنزيل بعد {MAX_LINK_WARNINGS} إنذارات)\n"
        f"• منع التكرار (Flood): <b>{flood_txt}</b> ({cfg.max_msgs} رسائل / {int(cfg.window_sec)}ث)\n"
        f"• المرفوعون حالياً: <b>{stats['active']}</b> | القائمة السوداء: <b>{stats['blacklisted']}</b>\n\n"
        "اختر من الأزرار بالأسفل:"
    )

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"وضع القبول: {'أدمن' if cfg.mode == 'approval' else 'تلقائي'}",
                    callback_data="pnl:mode",
                ),
                InlineKeyboardButton(
                    text=f"الترحيب: {'✅' if cfg.welcome_enabled else '⏸️'}",
                    callback_data="pnl:welcome",
                ),
            ],
            [
                InlineKeyboardButton(
                    text=f"منع الروابط: {'✅' if cfg.anti_link else '⏸️'}",
                    callback_data="pnl:antilink",
                ),
                InlineKeyboardButton(
                    text=f"منع التكرار: {'✅' if cfg.anti_flood else '⏸️'}",
                    callback_data="pnl:antiflood",
                ),
            ],
            [
                InlineKeyboardButton(text="📋 المرفوعون", callback_data="pnl:list"),
                InlineKeyboardButton(text="📊 الإحصائيات", callback_data="pnl:stats"),
            ],
            [
                InlineKeyboardButton(
                    text="📌 نشر زر طلب اللقب",
                    callback_data="pnl:publish",
                ),
            ],
            [
                InlineKeyboardButton(text="✖️ إغلاق اللوحة", callback_data="pnl:close"),
            ],
        ]
    )
    return text, keyboard


def build_verify_button_markup(bot_username: str, chat_id: int) -> InlineKeyboardMarkup:
    deep_link = f"https://t.me/{bot_username}?start=verify_{chat_id}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"🔒 أنا محظور — التحقق بالدليل وطلب لقب «{CUSTOM_TITLE}»",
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
    """
    يرفع المستخدم بأقل صلاحية شكلية فقط (can_manage_chat=True)
    وباقي الصلاحيات الخطيرة كلها False، ثم يعيّن له اللقب "محظور".
    """
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        if member.status in {ChatMemberStatus.CREATOR, ChatMemberStatus.ADMINISTRATOR}:
            return False, "العضو مشرف بالفعل في هذه المجموعة."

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
        return False, "تعذر رفع العضو. تأكد أن البوت مشرف وله صلاحية إضافة مشرفين جدد."
    except TelegramForbiddenError as err:
        logger.warning("Forbidden promoting %s in %s: %s", user_id, chat_id, err)
        return False, "تم طرد البوت أو سُحبت منه الصلاحيات."

    get_db().add_promoted(chat_id, user_id, full_name, approved_by)
    return True, f"تمت الترقية بنجاح بلقب «{CUSTOM_TITLE}» (بدون صلاحيات خطيرة)."


async def demote_from_title(
    bot: Bot, chat_id: int, user_id: int, count_demote: bool = True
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
    get_db().remove_promoted(chat_id, user_id, count_demote=count_demote)
    return True


async def punish_spammer(
    bot: Bot, message: Message, user_id: int, reason: str
) -> None:
    chat_id = message.chat.id
    try:
        await message.delete()
    except TelegramAPIError:
        pass

    await demote_from_title(bot, chat_id, user_id, count_demote=True)
    get_db().add_blacklist(chat_id, user_id, reason)
    get_db().inc_stat(chat_id, "total_spam")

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


# ---------------------------------------------------------------------------
# الترحيب بكل عضو جديد (زرّين: إيه محظور / لا مش محظور)
# ---------------------------------------------------------------------------

@router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.new_chat_members,
)
async def on_new_members(message: Message) -> None:
    cfg = get_db().get_group(message.chat.id)
    if not cfg.welcome_enabled:
        return

    for member in message.new_chat_members or []:
        if member.is_bot:
            continue
        if get_db().is_blacklisted(message.chat.id, member.id):
            continue

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🔴 إيه، محظور",
                        callback_data=f"wyes:{member.id}",
                    ),
                    InlineKeyboardButton(
                        text="🟢 لا، مش محظور",
                        callback_data=f"wno:{member.id}",
                    ),
                ]
            ]
        )
        mention = f'<a href="tg://user?id={member.id}">{safe_name(member.full_name)}</a>'
        await message.answer(
            f"أهلاً {mention} 👋\n\n"
            "هل حسابك <b>محظور / مقيّد من تلجرام (SpamBot)</b>؟\n"
            "• إذا <b>لا</b>: اضغط الزر الأخضر وسنحذف الرسالة فوراً.\n"
            "• إذا <b>إيه</b>: اضغط الزر الأحمر لإثبات التقييد في الخاص.",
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
        await callback.answer("حسناً، مرحباً بك معنا!")
        try:
            await callback.message.delete()
        except TelegramAPIError:
            pass
        return

    # ضغط "إيه، محظور" -> لا يُرفع أبداً هنا! يوجَّه للتحقق بالدليل في الخاص فقط
    await callback.answer("افتح الخاص وأرسل الدليل من @SpamBot.")
    if get_db().is_blacklisted(chat_id, target_id):
        await callback.message.edit_text(
            "🚫 لا يمكنك طلب اللقب في هذه المجموعة لأنك في القائمة السوداء."
        )
        return

    me = await bot.get_me()
    markup = build_verify_button_markup(me.username or "", chat_id)
    mention = f'<a href="tg://user?id={target_id}">{safe_name(callback.from_user.full_name)}</a>'
    await callback.message.edit_text(
        f"🔐 {mention}، لا يتم رفع أي عضو إلا بعد <b>التحقق الكامل بالدليل</b>.\n\n"
        "اضغط الزر بالأسفل لفتح خاص البوت، أكمل الكابتشا، وحوّل رد <b>@SpamBot</b> الرسمي.",
        reply_markup=markup,
    )


# ---------------------------------------------------------------------------
# لوحة التحكم وأوامر المجموعة (للأدمن)
# ---------------------------------------------------------------------------

@router.message(
    Command(commands=["setup", "panel"]),
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
)
async def cmd_panel(message: Message, bot: Bot) -> None:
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
    if not await is_group_admin(bot, chat_id, callback.from_user.id):
        await callback.answer("لوحة التحكم للمشرفين فقط.", show_alert=True)
        return

    action = (callback.data or "").split(":", 1)[1]
    cfg = get_db().get_group(chat_id)

    if action == "close":
        await callback.answer("تم إغلاق اللوحة.")
        try:
            await callback.message.delete()
        except TelegramAPIError:
            pass
        return

    if action == "mode":
        new_mode = "auto" if cfg.mode == "approval" else "approval"
        get_db().update_group_flag(chat_id, "mode", new_mode)
        await callback.answer("تم تغيير وضع القبول.")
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
            f"👋 <b>نظام التحقق ورفع المقيّدين بلقب «{CUSTOM_TITLE}»</b>\n\n"
            "إذا كان حسابك مقيّداً من تلجرام (SpamBot)، اضغط الزر بالأسفل وأرسل الدليل في الخاص.\n"
            "<i>لا يتم رفع أي شخص بدون إثبات رسمي من @SpamBot.</i>",
            reply_markup=build_verify_button_markup(me.username or "", chat_id),
        )
        await callback.answer("تم نشر الزر في المجموعة.")
        return
    elif action == "stats":
        st = get_db().get_stats(chat_id)
        await callback.answer()
        back_kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ رجوع للوحة", callback_data="pnl:back")]
            ]
        )
        await callback.message.edit_text(
            f"📊 <b>إحصائيات لقب «{CUSTOM_TITLE}»</b>\n\n"
            f"• المرفوعون حالياً: <b>{st['active']}</b>\n"
            f"• إجمالي من تم رفعهم: <b>{st['total_promoted']}</b>\n"
            f"• الطلبات المرفوضة: <b>{st['total_rejected']}</b>\n"
            f"• حالات تنزيل من اللقب: <b>{st['total_demoted']}</b>\n"
            f"• مخالفات سبام تم إيقافها: <b>{st['total_spam']}</b>\n"
            f"• في القائمة السوداء: <b>{st['blacklisted']}</b>",
            reply_markup=back_kb,
        )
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
                lines.append(f"• <a href=\"tg://user?id={uid}\">{nm}</a> (إنذارات: {warns}/{MAX_LINK_WARNINGS})")
                buttons.append(
                    [
                        InlineKeyboardButton(
                            text=f"⬇️ تنزيل { (r['full_name'] or str(uid))[:18] }",
                            callback_data=f"dem:{chat_id}:{uid}",
                        )
                    ]
                )
            txt = f"📋 <b>المرفوعون بلقب «{CUSTOM_TITLE}» ({len(rows)}):</b>\n" + "\n".join(lines)
        buttons.append([InlineKeyboardButton(text="⬅️ رجوع للوحة", callback_data="pnl:back")])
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
    ok = await demote_from_title(bot, chat_id, target_id)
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
    ok = await demote_from_title(bot, message.chat.id, target.id)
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
    await demote_from_title(bot, message.chat.id, target.id)
    get_db().add_blacklist(message.chat.id, target.id, "حظر يدوي من الأدمن")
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


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.reply(
        "<b>أوامر البوت (للمشرفين داخل المجموعة):</b>\n"
        "/panel أو /setup — فتح لوحة التحكم الكاملة بالأزرار\n"
        "/untitle — (بالرد) تنزيل عضو من لقب «محظور»\n"
        "/banreq — (بالرد) منعه من طلب اللقب مجدداً\n"
        "/unbanreq — (بالرد) إزالة المنع\n\n"
        "<b>في الخاص:</b>\n"
        "/cancel — إلغاء عملية التحقق الحالية"
    )


# ---------------------------------------------------------------------------
# مسار التحقق الصارم في الخاص (كابتشا + دليل @SpamBot)
# ---------------------------------------------------------------------------

@router.message(Command("cancel"), F.chat.type == ChatType.PRIVATE)
async def cmd_cancel(message: Message) -> None:
    if message.from_user and sessions.pop(message.from_user.id, None):
        await message.reply("تم إلغاء عملية التحقق.")
    else:
        await message.reply("لا توجد عملية تحقق نشطة حالياً.")


@router.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def cmd_start_dm(message: Message, command: CommandObject, bot: Bot) -> None:
    user = message.from_user
    if not user:
        return

    payload = command.args or ""
    if not payload.startswith("verify_"):
        await message.reply(
            "أهلاً بك! لطلب لقب «محظور»، ادخل إلى المجموعة واضغط زر "
            "<b>«إيه، محظور»</b> أو زر <b>«طلب لقب محظور»</b>."
        )
        return

    try:
        chat_id = int(payload.removeprefix("verify_"))
    except ValueError:
        await message.reply("الرابط غير صالح.")
        return

    now = time.time()
    last_req = request_cooldown.get((chat_id, user.id), 0.0)
    if now - last_req < COOLDOWN_SECONDS:
        wait = int(COOLDOWN_SECONDS - (now - last_req))
        await message.reply(f"⏳ يرجى الانتظار {wait} ثانية قبل إعادة المحاولة.")
        return
    request_cooldown[(chat_id, user.id)] = now

    if get_db().is_blacklisted(chat_id, user.id):
        await message.reply("🚫 لا يمكنك طلب اللقب في هذه المجموعة لأنك في القائمة السوداء.")
        return

    if get_db().is_promoted(chat_id, user.id):
        await message.reply(f"✅ لديك بالفعل لقب «{CUSTOM_TITLE}» في هذه المجموعة.")
        return

    try:
        member = await bot.get_chat_member(chat_id, user.id)
    except TelegramAPIError:
        await message.reply("⚠️ تعذر التحقق من وجودك داخل المجموعة.")
        return

    if member.status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}:
        await message.reply("⚠️ يجب أن تكون عضواً داخل المجموعة أولاً.")
        return

    if member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}:
        await message.reply("أنت مشرف بالفعل في هذه المجموعة.")
        return

    prompt, answer, keyboard = make_captcha()
    sessions[user.id] = VerifySession(
        user_id=user.id,
        chat_id=chat_id,
        step="captcha",
        captcha_answer=answer,
        expires_at=now + SESSION_TTL_SECONDS,
    )
    await message.reply(
        f"🔐 <b>الخطوة 1 من 2 — تحقق ضد البوتات:</b>\n{prompt}\n\n"
        "يمكنك الإلغاء في أي وقت بكتابة /cancel",
        reply_markup=keyboard,
    )


@router.callback_query(F.data.startswith("cap:"))
async def on_captcha_answer(callback: CallbackQuery) -> None:
    await callback.answer()
    user = callback.from_user
    session = sessions.get(user.id)
    if not session or time.time() > session.expires_at:
        sessions.pop(user.id, None)
        if callback.message:
            await callback.message.edit_text("⌛ انتهت صلاحية الجلسة. اضغط الزر من المجموعة مجدداً.")
        return

    if session.step != "captcha":
        return

    try:
        chosen = int((callback.data or "").split(":", 1)[1])
    except ValueError:
        return

    if chosen != session.captcha_answer:
        sessions.pop(user.id, None)
        if callback.message:
            await callback.message.edit_text("❌ إجابة خاطئة. اضغط الزر من المجموعة لإعادة المحاولة.")
        return

    session.step = "forward"
    session.expires_at = time.time() + SESSION_TTL_SECONDS
    mins = max(1, FORWARD_MAX_AGE_SECONDS // 60)
    spambot_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🤖 فتح @SpamBot الآن", url="https://t.me/SpamBot")],
            [InlineKeyboardButton(text="✖️ إلغاء", callback_data="vfy:cancel")],
        ]
    )
    if callback.message:
        await callback.message.edit_text(
            "✅ <b>نجحت في الكابتشا!</b>\n\n"
            "<b>الخطوة 2 من 2 — إرسال الدليل الرسمي:</b>\n"
            "1. اضغط زر فتح <b>@SpamBot</b> بالأسفل واضغط <code>/start</code>.\n"
            "2. اعمل <b>تحويل (Forward)</b> لرد @SpamBot مباشرة إلى هنا.\n\n"
            f"⏱️ يجب أن تكون الرسالة جديدة (خلال آخر <b>{mins} دقائق</b>).",
            reply_markup=spambot_kb,
        )


@router.callback_query(F.data == "vfy:cancel")
async def on_cancel_button(callback: CallbackQuery) -> None:
    await callback.answer("تم الإلغاء.")
    sessions.pop(callback.from_user.id, None)
    if callback.message:
        await callback.message.edit_text("تم إلغاء عملية التحقق.")


@router.message(F.chat.type == ChatType.PRIVATE)
async def on_private_forward(message: Message, bot: Bot) -> None:
    user = message.from_user
    if not user:
        return
    session = sessions.get(user.id)
    if not session:
        return
    if time.time() > session.expires_at:
        sessions.pop(user.id, None)
        await message.reply("⌛ انتهت صلاحية الجلسة. يرجى البدء من زر المجموعة مجدداً.")
        return
    if session.step != "forward":
        return

    origin = message.forward_origin
    if not isinstance(origin, MessageOriginUser):
        await message.reply(
            "⚠️ هذا ليس تحويلاً رسمياً! يرجى عمل <b>تحويل (Forward)</b> لرسالة @SpamBot وليس نسخها أو تصويرها."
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
            f"⚠️ هذه الرسالة قديمة ({age_sec // 60} دقيقة). افتح @SpamBot واضغط /start ثم حوّل الرد الجديد (آخر {mins} دقائق)."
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
        await message.reply(
            "ℹ️ بحسب رد @SpamBot، حسابك <b>غير مقيّد</b>، لذلك تم رفض الطلب تلقائياً."
        )
        return
    if verdict == "unknown":
        await message.reply(
            "⚠️ لم أتمكن من قراءة حالة الحساب من هذه الرسالة. "
            "يرجى تحويل أول رد يصلك من @SpamBot بعد أمر /start."
        )
        return

    # دليل صالح 100% ومؤكد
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
        await message.reply(f"{'✅' if ok else '⚠️'} {info}")
        if ok:
            try:
                await bot.send_message(
                    chat_id,
                    f"✅ تم التحقق بالدليل من <a href=\"tg://user?id={user.id}\">{safe_name(user.full_name)}</a> "
                    f"(رد @SpamBot منذ {proof.age_seconds}ث) ورفعه بلقب «{CUSTOM_TITLE}» بدون صلاحيات خطيرة.",
                )
            except TelegramAPIError:
                pass
        return

    # وضع موافقة الأدمن (الافتراضي والأكثر أماناً)
    verified_proofs[(chat_id, user.id)] = proof
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ قبول ورفع «محظور»",
                    callback_data=f"appr:{chat_id}:{user.id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="❌ رفض الطلب",
                    callback_data=f"rejc:{chat_id}:{user.id}",
                ),
                InlineKeyboardButton(
                    text="🚫 حظر من الطلب",
                    callback_data=f"blck:{chat_id}:{user.id}",
                ),
            ],
        ]
    )
    try:
        await bot.send_message(
            chat_id,
            f"📩 <b>طلب جديد للقب «{CUSTOM_TITLE}» (بدليل رسمي ✅)</b>\n\n"
            f"• العضو: <a href=\"tg://user?id={user.id}\">{safe_name(user.full_name)}</a> ({safe_name(proof.username)})\n"
            f"• المصدر: <b>@SpamBot الرسمي</b> (منذ <b>{proof.age_seconds} ثانية</b>)\n"
            f"• مقتطف الرد:\n<blockquote>{safe_name(proof.excerpt)}</blockquote>\n"
            "بانتظار قرار أحد المشرفين:",
            reply_markup=keyboard,
        )
        await message.reply(
            "✅ <b>تم التحقق من الدليل الرسمي بنجاح!</b>\n"
            "أرسلنا طلبك مع إثبات @SpamBot لمشرفي المجموعة للموافقة عليه."
        )
    except TelegramAPIError:
        await message.reply("⚠️ تعذر إرسال الطلب إلى المجموعة. تأكد أن البوت ما زال فيها.")


# ---------------------------------------------------------------------------
# قرار الأدمن (قبول / رفض / حظر من الطلب)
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
        if callback.message:
            await callback.message.edit_text(
                f"❌ تم رفض الطلب بواسطة <b>{admin_name}</b>."
            )
        try:
            await bot.send_message(target_user_id, "❌ تم رفض طلبك للقب «محظور» من طرف مشرفي المجموعة.")
        except TelegramAPIError:
            pass
        return

    if action == "blck":
        verified_proofs.pop((chat_id, target_user_id), None)
        get_db().inc_stat(chat_id, "total_rejected")
        get_db().add_blacklist(chat_id, target_user_id, f"رفض وحظر بواسطة {callback.from_user.full_name}")
        if callback.message:
            await callback.message.edit_text(
                f"🚫 تم رفض الطلب وإضافة العضو للقائمة السوداء بواسطة <b>{admin_name}</b>."
            )
        return

    # قبول فقط إذا كان هناك دليل موثّق في هذه الجلسة
    proof = verified_proofs.pop((chat_id, target_user_id), None)
    try:
        target_member = await bot.get_chat_member(chat_id, target_user_id)
        target_name = target_member.user.full_name
    except TelegramAPIError:
        if callback.message:
            await callback.message.edit_text("⚠️ تعذر الوصول لبيانات العضو.")
        return

    if proof is None:
        if callback.message:
            await callback.message.edit_text(
                "⚠️ انتهت صلاحية بيانات الطلب أو تمت معالجته بالفعل."
            )
        return

    ok, info = await promote_with_banned_title(
        bot, chat_id, target_user_id, target_name, approved_by=callback.from_user.id
    )
    if callback.message:
        if ok:
            await callback.message.edit_text(
                f"✅ تمت الموافقة على <a href=\"tg://user?id={target_user_id}\">{safe_name(target_name)}</a> "
                f"ورفعه بلقب «{CUSTOM_TITLE}» (بدون صلاحيات خطيرة) بواسطة <b>{admin_name}</b>."
            )
        else:
            await callback.message.edit_text(f"⚠️ {info}")

    if ok:
        try:
            await bot.send_message(
                target_user_id,
                f"✅ مبروك! تمت الموافقة على طلبك وتم رفعك في المجموعة بلقب «{CUSTOM_TITLE}».",
            )
        except TelegramAPIError:
            pass


# ---------------------------------------------------------------------------
# المراقبة التلقائية ضد السبام بعد الرفع
# ---------------------------------------------------------------------------

@router.message(F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def monitor_promoted_messages(message: Message, bot: Bot) -> None:
    user = message.from_user
    if not user or user.is_bot:
        return
    chat_id = message.chat.id

    if not get_db().is_promoted(chat_id, user.id):
        return

    cfg = get_db().get_group(chat_id)

    # 1. الروابط -> إنذار 1/2 ثم تنزيل وتقييد 24 ساعة
    if cfg.anti_link and has_disallowed_link(message):
        try:
            await message.delete()
        except TelegramAPIError:
            pass
        warns = get_db().add_warning(chat_id, user.id)
        if warns >= MAX_LINK_WARNINGS:
            await punish_spammer(bot, message, user.id, "تكرار إرسال روابط أو معرّفات ممنوعة")
        else:
            await message.answer(
                f"⚠️ تحذير <b>{warns}/{MAX_LINK_WARNINGS}</b> لـ <b>{safe_name(user.full_name)}</b>: "
                "ممنوع إرسال الروابط أو المعرّفات لأصحاب لقب «محظور»."
            )
        return

    # 2. التكرار السريع (Flood) -> تنزيل وتقييد فوري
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
# نقطة الدخول
# ---------------------------------------------------------------------------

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

    logger.info("Starting SpamTitleBot v2 (custom title: %s)...", CUSTOM_TITLE)
    try:
        await dp.start_polling(bot)
    finally:
        db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
