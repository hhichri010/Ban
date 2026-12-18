"""
بوت تلجرام لرفع المستخدمين المقيّدين (SpamBot) بلقب "محظور" بدون صلاحيات خطيرة
===========================================================================

التثبيت والتشغيل:
    pip install "aiogram>=3.13,<4.0"
    export BOT_TOKEN="YOUR_TELEGRAM_BOT_TOKEN"
    python3 spam_title_bot.py

الصلاحيات المطلوبة للبوت داخل المجموعة:
    1. إضافة مشرفين جدد (can_promote_members)
    2. حذف الرسائل (can_delete_messages)
    3. تقييد / حظر الأعضاء (can_restrict_members)

ملاحظة تقنية:
    - تلجرام لا يوفّر API مباشر للربط مع @SpamBot، لذلك يتحقق البوت من الحساب
      عبر طلب تحويل (Forward) رسالة رد @SpamBot إلى خاص البوت وفحص:
        * forward_origin (مصدرها فعلاً الحساب الرسمي @SpamBot)
        * حداثة الرسالة (خلال آخر 5 دقائق افتراضياً)
        * نص الرسالة (عربي / إنجليزي / فرنسي) للتأكد من وجود تقييد فعلي.
    - بعد الترقية بلقب "محظور" (مع أقل صلاحية شكلية can_manage_chat=True فقط)،
      يبقى البوت يراقب رسائل العضو لمنع السبام (فلود / روابط) وينزّله فوراً
      عند أي مخالفة.
"""

from __future__ import annotations

import asyncio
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
FORWARD_MAX_AGE_SECONDS = int(os.getenv("FORWARD_MAX_AGE_SECONDS", "300"))  # 5 دقائق
SESSION_TTL_SECONDS = 600  # 10 دقائق لإكمال التحقق
FLOOD_MAX_MESSAGES = 5
FLOOD_WINDOW_SECONDS = 4.0
MUTE_ON_SPAM_HOURS = 24
COOLDOWN_SECONDS = 60  # منع تكرار الطلبات لنفس الشخص بسرعة

LINK_PATTERN = re.compile(
    r"(https?://\S+|www\.\S+|t\.me/\S+|tg://\S+|@[A-Za-z0-9_]{4,})",
    re.IGNORECASE,
)

# عبارات تدل أن الحساب سليم / غير مقيد (تُفحص أولاً لمنع التطابق الخاطئ)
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

# عبارات تدل أن الحساب مقيّد فعلاً من SpamBot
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


# ---------------------------------------------------------------------------
# نماذج البيانات
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class GroupConfig:
    chat_id: int
    mode: Literal["auto", "approval"] = "approval"
    anti_flood: bool = True
    anti_link: bool = True
    max_msgs: int = FLOOD_MAX_MESSAGES
    window_sec: float = FLOOD_WINDOW_SECONDS


@dataclass
class VerifySession:
    user_id: int
    chat_id: int
    step: Literal["captcha", "forward"]
    captcha_answer: int
    expires_at: float


# ---------------------------------------------------------------------------
# قاعدة البيانات (SQLite)
# ---------------------------------------------------------------------------

class Database:
    """طبقة حفظ خفيفة ومتزامنة لبيانات المجموعات والمرفوعين والقائمة السوداء."""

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
                    chat_id    INTEGER PRIMARY KEY,
                    mode       TEXT NOT NULL DEFAULT 'approval',
                    anti_flood INTEGER NOT NULL DEFAULT 1,
                    anti_link  INTEGER NOT NULL DEFAULT 1,
                    max_msgs   INTEGER NOT NULL DEFAULT 5,
                    window_sec REAL NOT NULL DEFAULT 4.0
                );

                CREATE TABLE IF NOT EXISTS promoted_users (
                    chat_id     INTEGER NOT NULL,
                    user_id     INTEGER NOT NULL,
                    full_name   TEXT NOT NULL DEFAULT '',
                    promoted_at INTEGER NOT NULL,
                    approved_by INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (chat_id, user_id)
                );

                CREATE TABLE IF NOT EXISTS blacklist (
                    chat_id   INTEGER NOT NULL,
                    user_id   INTEGER NOT NULL,
                    reason    TEXT NOT NULL DEFAULT '',
                    banned_at INTEGER NOT NULL,
                    PRIMARY KEY (chat_id, user_id)
                );
                """
            )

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
        mode: Literal["auto", "approval"] = (
            "auto" if row["mode"] == "auto" else "approval"
        )
        return GroupConfig(
            chat_id=row["chat_id"],
            mode=mode,
            anti_flood=bool(row["anti_flood"]),
            anti_link=bool(row["anti_link"]),
            max_msgs=int(row["max_msgs"]),
            window_sec=float(row["window_sec"]),
        )

    def set_group_mode(self, chat_id: int, mode: Literal["auto", "approval"]) -> None:
        self.get_group(chat_id)
        with self.conn:
            self.conn.execute(
                "UPDATE groups SET mode = ? WHERE chat_id = ?", (mode, chat_id)
            )

    def set_group_antilink(self, chat_id: int, enabled: bool) -> None:
        self.get_group(chat_id)
        with self.conn:
            self.conn.execute(
                "UPDATE groups SET anti_link = ? WHERE chat_id = ?",
                (1 if enabled else 0, chat_id),
            )

    def set_group_antiflood(self, chat_id: int, enabled: bool) -> None:
        self.get_group(chat_id)
        with self.conn:
            self.conn.execute(
                "UPDATE groups SET anti_flood = ? WHERE chat_id = ?",
                (1 if enabled else 0, chat_id),
            )

    def add_promoted(
        self, chat_id: int, user_id: int, full_name: str, approved_by: int
    ) -> None:
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO promoted_users (chat_id, user_id, full_name, promoted_at, approved_by)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(chat_id, user_id) DO UPDATE SET
                    full_name = excluded.full_name,
                    promoted_at = excluded.promoted_at,
                    approved_by = excluded.approved_by
                """,
                (chat_id, user_id, full_name[:120], int(time.time()), approved_by),
            )

    def remove_promoted(self, chat_id: int, user_id: int) -> None:
        with self.conn:
            self.conn.execute(
                "DELETE FROM promoted_users WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            )

    def is_promoted(self, chat_id: int, user_id: int) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM promoted_users WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()
        return row is not None

    def list_promoted(self, chat_id: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT user_id, full_name, promoted_at FROM promoted_users "
            "WHERE chat_id = ? ORDER BY promoted_at DESC LIMIT 50",
            (chat_id,),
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

    def is_blacklisted(self, chat_id: int, user_id: int) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM blacklist WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        ).fetchone()
        return row is not None

    def close(self) -> None:
        self.conn.close()


# ---------------------------------------------------------------------------
# منطق التحقق النقي (قابل للاختبار مباشرة)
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
    """يتحقق من وجود روابط أو معرّفات إعلانية في نص الرسالة أو entities."""
    text = message.text or message.caption or ""
    if LINK_PATTERN.search(text):
        return True
    entities = (message.entities or []) + (message.caption_entities or [])
    return any(
        ent.type in {"url", "text_link", "mention", "text_mention"}
        for ent in entities
    )


def make_captcha() -> tuple[str, int, InlineKeyboardMarkup]:
    """يولّد تحدي حسابي بسيط مع 4 أزرار."""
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
                InlineKeyboardButton(
                    text=str(opt),
                    callback_data=f"cap:{opt}",
                )
                for opt in shuffled
            ]
        ]
    )
    return f"كم ناتج: <b>{a} + {b}</b> ؟", answer, keyboard


# ---------------------------------------------------------------------------
# الحالة المؤقتة في الذاكرة
# ---------------------------------------------------------------------------

sessions: dict[int, VerifySession] = {}
flood_tracker: dict[tuple[int, int], Deque[float]] = defaultdict(deque)
request_cooldown: dict[tuple[int, int], float] = {}

db: Database | None = None
router = Router()


def get_db() -> Database:
    if db is None:
        raise RuntimeError("Database has not been initialized.")
    return db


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
    """يرجّع قائمة بالصلاحيات الناقصة للبوت داخل المجموعة."""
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
    يرفع المستخدم كمشرف بأقل صلاحية شكلية فقط (can_manage_chat=True)
    وباقي الصلاحيات الخطيرة كلها False، ثم يعيّن له اللقب "محظور".
    """
    try:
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
        return False, "تم طرد البوت أو سُحبت منه الصلاحيات في هذه المجموعة."

    get_db().add_promoted(chat_id, user_id, full_name, approved_by)
    return True, "تمت الترقية بنجاح بلقب «محظور»."


async def demote_from_title(bot: Bot, chat_id: int, user_id: int) -> bool:
    """ينزّل العضو من الإشراف (يعمل فقط لمن رفعهم البوت نفسه)."""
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
    get_db().remove_promoted(chat_id, user_id)
    return True


async def punish_spammer(
    bot: Bot, message: Message, user_id: int, reason: str
) -> None:
    """إجراء تلقائي فوري عند مخالفة أحد المرفوعين بلقب محظور."""
    chat_id = message.chat.id
    try:
        await message.delete()
    except TelegramAPIError:
        pass

    await demote_from_title(bot, chat_id, user_id)
    get_db().add_blacklist(chat_id, user_id, reason)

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

    name = message.from_user.full_name if message.from_user else str(user_id)
    try:
        await bot.send_message(
            chat_id,
            f"🚫 تم تنزيل <b>{name}</b> من لقب «{CUSTOM_TITLE}» "
            f"وتقييده {MUTE_ON_SPAM_HOURS} ساعة.\nالسبب: {reason}",
        )
    except TelegramAPIError:
        pass


# ---------------------------------------------------------------------------
# أوامر المجموعة (للأدمن)
# ---------------------------------------------------------------------------

@router.message(Command("setup"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_setup(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(
        bot, message.chat.id, message.from_user.id
    ):
        await message.reply("هذا الأمر مخصص لمشرفي المجموعة فقط.")
        return

    missing = await check_bot_permissions(bot, message.chat.id)
    if missing:
        items = "\n".join(f"• {m}" for m in missing)
        await message.reply(
            f"⚠️ يرجى منح البوت الصلاحيات التالية أولاً:\n{items}"
        )
        return

    cfg = get_db().get_group(message.chat.id)
    me = await bot.get_me()
    deep_link = f"https://t.me/{me.username}?start=verify_{message.chat.id}"
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"🔒 أنا مقيد — طلب لقب «{CUSTOM_TITLE}»",
                    url=deep_link,
                )
            ]
        ]
    )
    mode_label = "تلقائي بعد التحقق" if cfg.mode == "auto" else "بموافقة أدمن"
    link_label = "مفعّل" if cfg.anti_link else "متوقف"
    await message.answer(
        f"👋 <b>نظام رفع المقيّدين بلقب «{CUSTOM_TITLE}»</b>\n\n"
        "إذا كان حسابك مقيّداً من تلجرام (SpamBot)، اضغط الزر بالأسفل "
        "وأكمل التحقق السريع.\n\n"
        f"• وضع القبول: <b>{mode_label}</b>\n"
        f"• منع الروابط للمرفوعين: <b>{link_label}</b>\n"
        f"• الحماية من التكرار: <b>{cfg.max_msgs} رسائل / {int(cfg.window_sec)} ثوانٍ</b>",
        reply_markup=keyboard,
    )


@router.message(Command("mode"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_mode(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(
        bot, message.chat.id, message.from_user.id
    ):
        await message.reply("هذا الأمر مخصص لمشرفي المجموعة فقط.")
        return
    cfg = get_db().get_group(message.chat.id)
    new_mode: Literal["auto", "approval"] = (
        "auto" if cfg.mode == "approval" else "approval"
    )
    get_db().set_group_mode(message.chat.id, new_mode)
    label = "تلقائي بعد التحقق" if new_mode == "auto" else "بموافقة الأدمن"
    await message.reply(f"✅ تم تغيير وضع القبول إلى: <b>{label}</b>")


@router.message(Command("antilink"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_antilink(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(
        bot, message.chat.id, message.from_user.id
    ):
        await message.reply("هذا الأمر مخصص لمشرفي المجموعة فقط.")
        return
    cfg = get_db().get_group(message.chat.id)
    new_state = not cfg.anti_link
    get_db().set_group_antilink(message.chat.id, new_state)
    state_text = "مفعّل ✅" if new_state else "متوقف ⏸️"
    await message.reply(f"منع الروابط لأصحاب لقب «{CUSTOM_TITLE}»: <b>{state_text}</b>")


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
        await message.reply(f"✅ تم تنزيل <b>{target.full_name}</b> من لقب «{CUSTOM_TITLE}».")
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
        f"🚫 تم منع <b>{target.full_name}</b> من طلب لقب «{CUSTOM_TITLE}» مجدداً."
    )


@router.message(Command("list"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_list(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(
        bot, message.chat.id, message.from_user.id
    ):
        return
    rows = get_db().list_promoted(message.chat.id)
    if not rows:
        await message.reply(f"لا يوجد حالياً أي أعضاء مرفوعين بلقب «{CUSTOM_TITLE}».")
        return
    lines = [
        f"• <a href=\"tg://user?id={r['user_id']}\">{r['full_name'] or r['user_id']}</a>"
        for r in rows
    ]
    await message.reply(
        f"📋 <b>المرفوعون بلقب «{CUSTOM_TITLE}» ({len(rows)}):</b>\n" + "\n".join(lines)
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.reply(
        "<b>أوامر البوت (للمشرفين داخل المجموعة):</b>\n"
        "/setup — نشر زر طلب لقب «محظور»\n"
        "/mode — التبديل بين القبول التلقائي وموافقة الأدمن\n"
        "/antilink — تفعيل/إيقاف منع الروابط للمرفوعين\n"
        "/untitle — (بالرد) تنزيل عضو من لقب «محظور»\n"
        "/banreq — (بالرد) منعه من طلب اللقب مجدداً\n"
        "/list — عرض قائمة المرفوعين\n\n"
        "<b>في الخاص:</b>\n"
        "/cancel — إلغاء عملية التحقق الحالية"
    )


# ---------------------------------------------------------------------------
# مسار التحقق في الخاص (DM)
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
            "أهلاً بك! لاستخدام البوت، اضغط زر «طلب لقب محظور» داخل المجموعة "
            "التي يتوفر فيها البوت."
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

    # التأكد أن المستخدم عضو في المجموعة
    try:
        member = await bot.get_chat_member(chat_id, user.id)
    except TelegramAPIError:
        await message.reply("⚠️ تعذر التحقق من وجودك داخل المجموعة.")
        return

    if member.status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}:
        await message.reply("⚠️ يجب أن تكون عضواً داخل المجموعة أولاً.")
        return

    if member.status == ChatMemberStatus.ADMINISTRATOR or member.status == ChatMemberStatus.CREATOR:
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
    if callback.message:
        await callback.message.edit_text(
            "✅ <b>نجحت في الكابتشا!</b>\n\n"
            "<b>الخطوة 2 من 2 — التحقق من التقييد:</b>\n"
            "1. افتح البوت الرسمي @SpamBot واضغط <code>/start</code>.\n"
            "2. اعمل <b>تحويل (Forward)</b> لرد @SpamBot مباشرة إلى هنا.\n\n"
            f"⏱️ يجب أن تكون الرسالة جديدة (خلال آخر {FORWARD_MAX_AGE_SECONDS // 60} دقائق)."
        )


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
            "⚠️ يرجى <b>تحويل (Forward)</b> الرسالة مباشرة من @SpamBot وليس نسخها."
        )
        return

    sender = origin.sender_user
    if not sender.is_bot or (sender.username or "").lower() != "spambot":
        await message.reply("⚠️ هذه الرسالة ليست محوّلة من البوت الرسمي @SpamBot.")
        return

    origin_dt = origin.date
    if origin_dt.tzinfo is None:
        origin_dt = origin_dt.replace(tzinfo=timezone.utc)
    age_sec = (datetime.now(timezone.utc) - origin_dt).total_seconds()
    if age_sec > FORWARD_MAX_AGE_SECONDS:
        await message.reply(
            "⚠️ هذه الرسالة قديمة. افتح @SpamBot واضغط /start ثم حوّل الرد الجديد."
        )
        return

    verdict = analyze_spambot_text(message.text or "")
    if verdict == "free":
        sessions.pop(user.id, None)
        await message.reply(
            "ℹ️ بحسب رد @SpamBot، حسابك <b>غير مقيّد</b>، لذلك لا تحتاج إلى لقب «محظور»."
        )
        return
    if verdict == "unknown":
        await message.reply(
            "⚠️ لم أتمكن من قراءة حالة الحساب من هذه الرسالة. "
            "يرجى تحويل أول رد يصلك من @SpamBot بعد أمر /start."
        )
        return

    # تم التأكد أن الحساب مقيد فعلاً
    chat_id = session.chat_id
    sessions.pop(user.id, None)
    cfg = get_db().get_group(chat_id)

    if cfg.mode == "auto":
        ok, info = await promote_with_banned_title(
            bot, chat_id, user.id, user.full_name, approved_by=0
        )
        await message.reply(f"{'✅' if ok else '⚠️'} {info}")
        if ok:
            try:
                await bot.send_message(
                    chat_id,
                    f"✅ تم التحقق من <b>{user.full_name}</b> عبر @SpamBot "
                    f"ورفعه بلقب «{CUSTOM_TITLE}» بدون صلاحيات خطيرة.",
                )
            except TelegramAPIError:
                pass
        return

    # وضع موافقة الأدمن
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ قبول ورفع «محظور»",
                    callback_data=f"appr:{chat_id}:{user.id}",
                ),
                InlineKeyboardButton(
                    text="❌ رفض",
                    callback_data=f"rejc:{chat_id}:{user.id}",
                ),
            ]
        ]
    )
    try:
        await bot.send_message(
            chat_id,
            f"📩 <b>طلب جديد للقب «{CUSTOM_TITLE}»</b>\n"
            f"العضو: <a href=\"tg://user?id={user.id}\">{user.full_name}</a>\n"
            "الحالة: <b>مؤكّد التقييد من @SpamBot ✅</b>\n\n"
            "بانتظار قرار أحد المشرفين:",
            reply_markup=keyboard,
        )
        await message.reply("✅ تم التحقق وإرسال طلبك لمشرفي المجموعة للموافقة.")
    except TelegramAPIError:
        await message.reply("⚠️ تعذر إرسال الطلب إلى المجموعة. تأكد أن البوت ما زال فيها.")


# ---------------------------------------------------------------------------
# موافقة / رفض الأدمن
# ---------------------------------------------------------------------------

@router.callback_query(F.data.startswith(("appr:", "rejc:")))
async def on_admin_decision(callback: CallbackQuery, bot: Bot) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 3:
        await callback.answer("بيانات غير صالحة.", show_alert=True)
        return

    action, chat_id_str, user_id_str = parts
    chat_id, target_user_id = int(chat_id_str), int(user_id_str)

    if not await is_group_admin(bot, chat_id, callback.from_user.id):
        await callback.answer("هذا الزر لمشرفي المجموعة فقط.", show_alert=True)
        return

    await callback.answer()

    if action == "rejc":
        if callback.message:
            await callback.message.edit_text(
                f"❌ تم رفض الطلب بواسطة <b>{callback.from_user.full_name}</b>."
            )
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
                f"✅ تمت الموافقة على <b>{target_name}</b> ورفعه بلقب «{CUSTOM_TITLE}» "
                f"بواسطة <b>{callback.from_user.full_name}</b>."
            )
        else:
            await callback.message.edit_text(f"⚠️ {info}")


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

    # 1. فحص الروابط
    if cfg.anti_link and has_disallowed_link(message):
        await punish_spammer(bot, message, user.id, "إرسال رابط أو معرّف ممنوع")
        return

    # 2. فحص التكرار (Flood)
    if cfg.anti_flood:
        now = time.monotonic()
        dq = flood_tracker[(chat_id, user.id)]
        dq.append(now)
        while dq and now - dq[0] > cfg.window_sec:
            dq.popleft()
        if len(dq) >= cfg.max_msgs:
            dq.clear()
            await punish_spammer(bot, message, user.id, "تكرار رسائل (سبام)")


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

    logger.info("Starting SpamTitleBot (custom title: %s)...", CUSTOM_TITLE)
    try:
        await dp.start_polling(bot)
    finally:
        db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
