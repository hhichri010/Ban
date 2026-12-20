"""
BanShield AI v8 — English UI, Custom Emoji Only, Auto-Profile Setup.
Includes all features from v1-v7:
- Custom Emoji IDs only (zero standard Unicode emojis in UI/buttons)
- Auto-configures bot name, bio, description, and profile photo on startup
- Strict fresh @SpamBot forward verification (AR/EN/FR detection) + replay protection
- Captcha modes (math / symbol-word / single button) + max tries 1h cooldown
- Smart /start vs retry handling + auto-delete group verification prompt
- Auto-expire timer, Trust auto-unban, Emergency Lock Mode
- Whitelist, custom welcome message, word filter, short-link & forward blocker
- Auto-remove title & full state reset when a member leaves or is kicked
- Log channel + automated daily report + /backup & /restore JSON snapshots
- Telegram-security-only AI assistant (Gemini REST API + offline fallback)
"""

from __future__ import annotations

import asyncio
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
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    MessageOriginUser,
)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

BOT_NAME = os.getenv("BOT_NAME", "BanShield AI")
BOT_SHORT_DESC = os.getenv(
    "BOT_SHORT_DESC",
    "Automated @SpamBot verification, Restricted-title management, and 24/7 anti-spam security.",
)
BOT_DESC = os.getenv(
    "BOT_DESC",
    "BanShield AI\n\n"
    "- Instant fresh @SpamBot proof verification.\n"
    "- Auto-assign and auto-revoke Restricted title with trust counter.\n"
    "- Auto-revoke title and reset state immediately when a member leaves.\n"
    "- 24/7 anti-phishing, short-link, forward, flood, and word filters.\n"
    "- Security-only AI assistant and @SpamBot appeal generator.",
)
CUSTOM_TITLE = os.getenv("CUSTOM_TITLE", "Restricted")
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
    "You are BanShield AI, a Telegram security assistant specialized EXCLUSIVELY in:\n"
    "1. Protecting Telegram accounts from phishing and hijacking.\n"
    "2. Two-Step Verification (2FA), active sessions audit, and privacy settings.\n"
    "3. Understanding @SpamBot limits and drafting polite appeal messages.\n"
    "4. Group safety: suspicious links, spam, malicious bots, and admin rights.\n"
    "Strict rules:\n"
    "- Reply clearly and concisely in English (under 180 words).\n"
    "- If asked anything outside Telegram security, reply politely in one sentence: "
    "'I am dedicated strictly to Telegram account security, @SpamBot limits, and group safety.'\n"
    "- Never ask for passwords, login codes, cards, or bot tokens."
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("banshield_ai")

_SUPPORTS_BUTTON_STYLE = "style" in inspect.signature(InlineKeyboardButton).parameters
_SUPPORTS_BUTTON_ICON = "icon_custom_emoji_id" in inspect.signature(InlineKeyboardButton).parameters

# Verified Custom Emoji IDs (from user packs: TajalyanEmoji, G8fy_by_fStikBot, SawaMusic_by_MusicSawabot)
CE: dict[str, str] = {
    "shield": "5976567925778158529",
    "check": "5355334037789491413",
    "check_bold": "5354826321115493851",
    "check_white": "5354874136986399235",
    "red_badge": "5978724583476301154",
    "fake": "5355319714073555683",
    "ban": "5978911852640341293",
    "blocked": "5355218438744717412",
    "warn": "5355007079109115286",
    "bolt": "5354989130440784327",
    "ai": "5971796410385829300",
    "star": "5978776771623914876",
    "gear": "5355041185444410601",
    "admin": "5355087897508722749",
    "owner": "5354945042601490678",
    "user": "5355181579335381360",
    "user_ok": "5355194610266158984",
    "bell": "5355028025664614536",
    "mute": "5978945508004073060",
    "link": "5354970924074417429",
    "pin": "5355193802812305868",
    "refresh": "5355264644002885848",
    "loading": "5974235702701853774",
    "dots": "5971795547097402781",
    "bulb": "5355032359286617471",
    "wave": "5354902526720225494",
    "globe": "5352827894307503157",
    "stats": "6030739184346472937",
    "pulse": "6030614754848940813",
    "doc": "6032735639764476339",
    "info": "6032854511574327420",
    "close": "6030565019127653313",
    "dot_green": "5978649649181888551",
    "down": "5355194215129169036",
    "up": "5355115179140986384",
    "telegram": "5355319293166763440",
    "vip": "5354995255064147148",
    "clock": "6030590591362931723",
    "moon": "5978602365886925935",
}


def ce(key: str) -> str:
    """Returns a custom Telegram emoji HTML tag with a plain ASCII fallback."""
    emoji_id = CE.get(key)
    if USE_CUSTOM_EMOJI and emoji_id:
        return f'<tg-emoji emoji-id="{emoji_id}">•</tg-emoji>'
    return "•"


SpamCheckResult = Literal["limited", "free", "unknown"]
GroupMode = Literal["auto", "approval"]
ButtonStyleName = Literal["primary", "success", "danger"] | None

# Detection markers for official @SpamBot messages (kept multi-lingual for AR/EN/FR user accounts)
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
    r"(?i)(?:free\s*(?:telegram\s*)?premium|nitro|gift\s*card|login\s*code|otp|verify\s*wallet|claim\s*reward|airdrop|doubl[ei]ng|seed\s*phrase)"
)

SECURITY_KEYWORDS = (
    "2fa", "password", "session", "sessions", "device", "devices", "link", "links",
    "phishing", "scam", "fraud", "hack", "hacked", "spambot", "spam", "ban", "banned",
    "limit", "limited", "restrict", "restricted", "privacy", "security", "appeal",
    "bot", "admin", "group", "verify", "telegram", "token", "code", "login", "protect",
)

CHECKLIST_ITEMS: tuple[tuple[str, str], ...] = (
    ("2fa", "Enable Two-Step Verification (Cloud Password)"),
    ("sessions", "Review Active Sessions and terminate unknown devices"),
    ("phone", "Set Phone Number visibility to Nobody"),
    ("calls", "Restrict Calls & Group Invites to Contacts Only"),
    ("codes", "Never share your 5-digit Telegram login code"),
)

CAPTCHA_WORD_ITEMS: tuple[tuple[str, str], ...] = (
    ("Shield", "shield"),
    ("Lock", "admin"),
    ("Star", "star"),
    ("Bolt", "bolt"),
    ("Globe", "globe"),
    ("Bell", "bell"),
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
    return html.escape(name or "User")


def short_excerpt(text: str, max_len: int = 180) -> str:
    cleaned = " ".join(text.split())
    return cleaned if len(cleaned) <= max_len else cleaned[: max_len - 1] + "..."


def fmt_time_ago(ts: int) -> str:
    diff = max(0, int(time.time()) - ts)
    if diff < 60:
        return f"{diff}s ago"
    if diff < 3600:
        return f"{diff // 60}m ago"
    if diff < 86400:
        return f"{diff // 3600}h ago"
    return f"{diff // 86400}d ago"


def fmt_expire_label(hours: int) -> str:
    if hours <= 0:
        return "Permanent"
    if hours == 24:
        return "24h"
    if hours == 72:
        return "3d"
    if hours == 168:
        return "7d"
    return f"{hours}h"


def fmt_trust_label(target: int) -> str:
    return "Off" if target <= 0 else f"{target} msgs"


def fmt_captcha_mode_label(mode: str) -> str:
    return {"math": "Math", "word": "Icon Pick", "button": "1-Tap"}.get(mode, "Math")


def fmt_captcha_tries_label(tries: int) -> str:
    return "Unlimited" if tries <= 0 else f"{tries} tries"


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
# Security AI Assistant
# ---------------------------------------------------------------------------

def is_security_related(question: str) -> bool:
    low = question.lower()
    return any(k in low for k in SECURITY_KEYWORDS)


def offline_security_answer(question: str) -> str:
    low = question.lower()
    if "spambot" in low or "limit" in low or "appeal" in low:
        return (
            "To check or appeal a Telegram restriction:\n"
            "1. Open @SpamBot and press Start.\n"
            "2. If limited by mistake, choose 'This is a mistake' and send a polite English explanation.\n"
            "3. Avoid unsolicited DMs and rapid group invites until the limit clears."
        )
    if "2fa" in low or "password" in low or "hack" in low or "session" in low:
        return (
            "Secure your Telegram account right now:\n"
            "1. Settings > Privacy and Security > Two-Step Verification.\n"
            "2. Settings > Devices > Terminate all unknown sessions.\n"
            "3. Never share your 5-digit login code or cloud password with anyone."
        )
    if "phish" in low or "scam" in low or "link" in low:
        return (
            "Common Telegram scams promise free Premium, coins, or verification codes.\n"
            "Never sign in with your phone number on third-party sites. Use only official Telegram apps."
        )
    return (
        "Enable Two-Step Verification, audit Active Sessions regularly, hide your phone number, "
        "and never share login codes. Ask about @SpamBot limits, 2FA, phishing, or group safety."
    )


async def ask_security_ai(question: str) -> str:
    if not is_security_related(question):
        return "I am dedicated strictly to Telegram account security, @SpamBot limits, and group safety."
    if not GEMINI_API_KEY:
        return offline_security_answer(question)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    payload = {
        "system_instruction": {"parts": [{"text": AI_SYSTEM_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": question[:800]}]}],
        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 320},
    }
    try:
        timeout = aiohttp.ClientTimeout(total=15)
        async with aiohttp.ClientSession(timeout=timeout) as session:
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
# Data Models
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


# ---------------------------------------------------------------------------
# SQLite Database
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
        cols = {row["name"] for row in self.conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if column not in cols:
            self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    def upsert_group_title(self, chat_id: int, title: str) -> None:
        if not title:
            return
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
        return self.conn.execute(
            "SELECT chat_id, title, mode FROM groups ORDER BY rowid DESC LIMIT ?", (limit,)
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
            self.conn.execute(f"UPDATE groups SET {field} = ? WHERE chat_id = ?", (value, chat_id))

    def set_pending_prompt(self, chat_id: int, user_id: int, message_id: int) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO pending_prompts (chat_id, user_id, message_id, created_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(chat_id, user_id) DO UPDATE SET message_id = excluded.message_id, created_at = excluded.created_at",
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
            self.conn.execute("DELETE FROM pending_prompts WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))
        return int(row["message_id"])

    def add_banned_word(self, chat_id: int, word: str) -> None:
        clean = word.strip().lower()[:60]
        if clean:
            with self.conn:
                self.conn.execute("INSERT OR IGNORE INTO banned_words (chat_id, word) VALUES (?, ?)", (chat_id, clean))

    def remove_banned_word(self, chat_id: int, word: str) -> bool:
        with self.conn:
            cur = self.conn.execute(
                "DELETE FROM banned_words WHERE chat_id = ? AND word = ?", (chat_id, word.strip().lower())
            )
        return cur.rowcount > 0

    def list_banned_words(self, chat_id: int) -> list[str]:
        return [
            str(r["word"])
            for r in self.conn.execute(
                "SELECT word FROM banned_words WHERE chat_id = ? ORDER BY word", (chat_id,)
            ).fetchall()
        ]

    def add_whitelist(self, chat_id: int, user_id: int, full_name: str = "") -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO whitelist (chat_id, user_id, full_name, added_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(chat_id, user_id) DO UPDATE SET full_name = excluded.full_name, added_at = excluded.added_at",
                (chat_id, user_id, full_name[:120], int(time.time())),
            )

    def remove_whitelist(self, chat_id: int, user_id: int) -> bool:
        with self.conn:
            cur = self.conn.execute("DELETE FROM whitelist WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))
        return cur.rowcount > 0

    def is_whitelisted(self, chat_id: int, user_id: int) -> bool:
        return (
            self.conn.execute(
                "SELECT 1 FROM whitelist WHERE chat_id = ? AND user_id = ?", (chat_id, user_id)
            ).fetchone()
            is not None
        )

    def list_whitelist(self, chat_id: int, limit: int = 50) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT user_id, full_name, added_at FROM whitelist WHERE chat_id = ? ORDER BY added_at DESC LIMIT ?",
            (chat_id, limit),
        ).fetchall()

    def add_promoted(
        self, chat_id: int, user_id: int, full_name: str, approved_by: int, expire_hours: int
    ) -> None:
        now_ts = int(time.time())
        expires_at = (now_ts + expire_hours * 3600) if expire_hours > 0 else 0
        with self.conn:
            self.conn.execute(
                "INSERT INTO promoted_users (chat_id, user_id, full_name, promoted_at, expires_at, approved_by, warnings, msg_count) "
                "VALUES (?, ?, ?, ?, ?, ?, 0, 0) "
                "ON CONFLICT(chat_id, user_id) DO UPDATE SET "
                "full_name=excluded.full_name, promoted_at=excluded.promoted_at, expires_at=excluded.expires_at, "
                "approved_by=excluded.approved_by, warnings=0, msg_count=0",
                (chat_id, user_id, full_name[:120], now_ts, expires_at, approved_by),
            )
            self._inc_stat(chat_id, "total_promoted")

    def get_expired_promotions(self, now_ts: int) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT chat_id, user_id, full_name FROM promoted_users WHERE expires_at > 0 AND expires_at <= ?",
            (now_ts,),
        ).fetchall()

    def increment_msg_count(self, chat_id: int, user_id: int) -> tuple[int, int]:
        with self.conn:
            self.conn.execute(
                "UPDATE promoted_users SET msg_count = msg_count + 1 WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            )
            row = self.conn.execute(
                "SELECT msg_count, warnings FROM promoted_users WHERE chat_id = ? AND user_id = ?",
                (chat_id, user_id),
            ).fetchone()
        return (int(row["msg_count"]), int(row["warnings"])) if row else (0, 0)

    def remove_promoted(self, chat_id: int, user_id: int, count_demote: bool = True) -> None:
        with self.conn:
            cur = self.conn.execute("DELETE FROM promoted_users WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))
            if count_demote and cur.rowcount > 0:
                self._inc_stat(chat_id, "total_demoted")

    def add_warning(self, chat_id: int, user_id: int) -> int:
        with self.conn:
            self.conn.execute(
                "UPDATE promoted_users SET warnings = warnings + 1 WHERE chat_id = ? AND user_id = ?",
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
                "SELECT 1 FROM promoted_users WHERE chat_id = ? AND user_id = ?", (chat_id, user_id)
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
        promoted_cnt = self.conn.execute("SELECT COUNT(*) AS c FROM promoted_users WHERE user_id = ?", (user_id,)).fetchone()["c"]
        warnings_sum = self.conn.execute("SELECT COALESCE(SUM(warnings), 0) AS s FROM promoted_users WHERE user_id = ?", (user_id,)).fetchone()["s"]
        banned_cnt = self.conn.execute("SELECT COUNT(*) AS c FROM blacklist WHERE user_id = ?", (user_id,)).fetchone()["c"]
        msg_sum = self.conn.execute("SELECT COALESCE(SUM(msg_count), 0) AS m FROM promoted_users WHERE user_id = ?", (user_id,)).fetchone()["m"]
        return {
            "promoted_groups": int(promoted_cnt),
            "warnings": int(warnings_sum),
            "blacklisted_groups": int(banned_cnt),
            "clean_messages": int(msg_sum),
        }

    def toggle_checklist_item(self, user_id: int, item_key: str) -> bool:
        row = self.conn.execute(
            "SELECT checked FROM user_checklists WHERE user_id = ? AND item_key = ?", (user_id, item_key)
        ).fetchone()
        new_val = 0 if (row and row["checked"]) else 1
        with self.conn:
            self.conn.execute(
                "INSERT INTO user_checklists (user_id, item_key, checked) VALUES (?, ?, ?) "
                "ON CONFLICT(user_id, item_key) DO UPDATE SET checked = excluded.checked",
                (user_id, item_key, new_val),
            )
        return bool(new_val)

    def get_checklist(self, user_id: int) -> set[str]:
        rows = self.conn.execute(
            "SELECT item_key FROM user_checklists WHERE user_id = ? AND checked = 1", (user_id,)
        ).fetchall()
        return {str(r["item_key"]) for r in rows}

    def add_blacklist(self, chat_id: int, user_id: int, reason: str) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO blacklist (chat_id, user_id, reason, banned_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(chat_id, user_id) DO UPDATE SET reason = excluded.reason, banned_at = excluded.banned_at",
                (chat_id, user_id, reason[:200], int(time.time())),
            )

    def remove_blacklist(self, chat_id: int, user_id: int) -> bool:
        with self.conn:
            cur = self.conn.execute("DELETE FROM blacklist WHERE chat_id = ? AND user_id = ?", (chat_id, user_id))
        return cur.rowcount > 0

    def is_blacklisted(self, chat_id: int, user_id: int) -> bool:
        return (
            self.conn.execute(
                "SELECT 1 FROM blacklist WHERE chat_id = ? AND user_id = ?", (chat_id, user_id)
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
                "INSERT OR IGNORE INTO used_proofs (chat_id, user_id, origin_ts) VALUES (?, ?, ?)",
                (chat_id, user_id, origin_ts),
            )

    def log_event(self, chat_id: int, user_id: int, action: str, detail: str = "") -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO audit_logs (chat_id, user_id, action, detail, created_at) VALUES (?, ?, ?, ?, ?)",
                (chat_id, user_id, action[:40], detail[:120], int(time.time())),
            )

    def get_recent_logs(self, chat_id: int, limit: int = 10) -> list[sqlite3.Row]:
        return self.conn.execute(
            "SELECT user_id, action, detail, created_at FROM audit_logs WHERE chat_id = ? ORDER BY id DESC LIMIT ?",
            (chat_id, limit),
        ).fetchall()

    def _today_str(self) -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    def _inc_daily(self, chat_id: int, field: str, day: str | None = None, word: str | None = None) -> None:
        d = day or self._today_str()
        self.conn.execute("INSERT OR IGNORE INTO daily_stats (chat_id, day) VALUES (?, ?)", (chat_id, d))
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
        row = self.conn.execute("SELECT * FROM daily_stats WHERE chat_id = ? AND day = ?", (chat_id, d)).fetchone()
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
            "SELECT chat_id, title, log_chat_id FROM groups WHERE log_chat_id != 0 AND last_report_day < ?",
            (target_day,),
        ).fetchall()

    def _inc_stat(self, chat_id: int, field: str) -> None:
        self.conn.execute("INSERT OR IGNORE INTO stats (chat_id) VALUES (?)", (chat_id,))
        self.conn.execute(f"UPDATE stats SET {field} = {field} + 1 WHERE chat_id = ?", (chat_id,))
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
        row = self.conn.execute("SELECT * FROM stats WHERE chat_id = ?", (chat_id,)).fetchone()
        active = self.conn.execute("SELECT COUNT(*) AS c FROM promoted_users WHERE chat_id = ?", (chat_id,)).fetchone()["c"]
        banned = self.conn.execute("SELECT COUNT(*) AS c FROM blacklist WHERE chat_id = ?", (chat_id,)).fetchone()["c"]
        if not row:
            return {"active": int(active), "blacklisted": int(banned), "total_promoted": 0, "total_rejected": 0, "total_demoted": 0, "total_spam": 0}
        return {
            "active": int(active),
            "blacklisted": int(banned),
            "total_promoted": int(row["total_promoted"]),
            "total_rejected": int(row["total_rejected"]),
            "total_demoted": int(row["total_demoted"]),
            "total_spam": int(row["total_spam"]),
        }

    def export_backup(self, chat_ids: list[int]) -> dict:
        if not chat_ids:
            return {"version": 8, "exported_at": int(time.time()), "groups": []}
        placeholders = ",".join("?" for _ in chat_ids)
        def fetch(table: str) -> list[dict]:
            return [dict(r) for r in self.conn.execute(f"SELECT * FROM {table} WHERE chat_id IN ({placeholders})", chat_ids).fetchall()]
        return {
            "version": 8,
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
                    "INSERT INTO groups (chat_id, title, mode, anti_flood, anti_link, welcome_enabled, "
                    "lock_mode, expire_hours, log_chat_id, trust_target, captcha_mode, captcha_max_tries, "
                    "block_forwards, block_short_links, welcome_text, last_report_day, max_msgs, window_sec) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT(chat_id) DO UPDATE SET "
                    "title=excluded.title, mode=excluded.mode, anti_flood=excluded.anti_flood, "
                    "anti_link=excluded.anti_link, welcome_enabled=excluded.welcome_enabled, "
                    "lock_mode=excluded.lock_mode, expire_hours=excluded.expire_hours, "
                    "log_chat_id=excluded.log_chat_id, trust_target=excluded.trust_target, "
                    "captcha_mode=excluded.captcha_mode, captcha_max_tries=excluded.captcha_max_tries, "
                    "block_forwards=excluded.block_forwards, block_short_links=excluded.block_short_links, "
                    "welcome_text=excluded.welcome_text, last_report_day=excluded.last_report_day, "
                    "max_msgs=excluded.max_msgs, window_sec=excluded.window_sec",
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
                if cid in allowed_chat_ids:
                    self.conn.execute(
                        "INSERT OR REPLACE INTO promoted_users (chat_id, user_id, full_name, promoted_at, expires_at, approved_by, warnings, msg_count) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (cid, int(p["user_id"]), str(p.get("full_name", "")), int(p.get("promoted_at", 0)), int(p.get("expires_at", 0)), int(p.get("approved_by", 0)), int(p.get("warnings", 0)), int(p.get("msg_count", 0))),
                    )
                    counts["promoted_users"] += 1
            for w in data.get("banned_words", []):
                cid = int(w.get("chat_id", 0))
                if cid in allowed_chat_ids:
                    self.conn.execute("INSERT OR IGNORE INTO banned_words (chat_id, word) VALUES (?, ?)", (cid, str(w["word"]).lower()[:60]))
                    counts["banned_words"] += 1
            for wl in data.get("whitelist", []):
                cid = int(wl.get("chat_id", 0))
                if cid in allowed_chat_ids:
                    self.conn.execute("INSERT OR REPLACE INTO whitelist (chat_id, user_id, full_name, added_at) VALUES (?, ?, ?, ?)", (cid, int(wl["user_id"]), str(wl.get("full_name", "")), int(wl.get("added_at", 0))))
                    counts["whitelist"] += 1
            for b in data.get("blacklist", []):
                cid = int(b.get("chat_id", 0))
                if cid in allowed_chat_ids:
                    self.conn.execute("INSERT OR REPLACE INTO blacklist (chat_id, user_id, reason, banned_at) VALUES (?, ?, ?, ?)", (cid, int(b["user_id"]), str(b.get("reason", "")), int(b.get("banned_at", 0))))
                    counts["blacklist"] += 1
        return counts

    def close(self) -> None:
        self.conn.close()


# ---------------------------------------------------------------------------
# Runtime State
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


async def cleanup_group_prompt(
    bot: Bot, chat_id: int, user_id: int, fallback_msg_id: int | None = None
) -> None:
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
            f"{ce('shield')} <b>[{safe_name(cfg.title or str(chat_id))}]</b>\n{text}",
        )
    except TelegramAPIError as err:
        logger.warning("Failed sending to log chat %s: %s", cfg.log_chat_id, err)


def format_daily_report(chat_id: int, day: str) -> str:
    cfg = get_db().get_group(chat_id)
    d = get_db().get_daily_stats(chat_id, day)
    hits = d["word_hits"]
    if hits:
        top = sorted(hits.items(), key=lambda kv: kv[1], reverse=True)[:5]
        words_txt = ", ".join(f"{safe_name(k)} ({v})" for k, v in top)
    else:
        words_txt = "None"
    return (
        f"{ce('stats')} <b>Daily Report — {safe_name(cfg.title or str(chat_id))}</b>\n"
        f"{ce('clock')} Date: <code>{day}</code>\n\n"
        f"{ce('check_white')} Verified (real limited): <b>{d['verified']}</b>\n"
        f"{ce('fake')} Rejected (free/invalid): <b>{d['rejected']}</b>\n"
        f"{ce('ban')} Deleted / spam: <b>{d['deleted']}</b>\n"
        f"{ce('warn')} Warnings issued: <b>{d['warnings']}</b>\n"
        f"{ce('down')} Revoked / trust clear: <b>{d['demoted']}</b>\n"
        f"{ce('doc')} Top blocked words: <b>{words_txt}</b>"
    )


def make_captcha(mode: str = "math") -> tuple[str, int, InlineKeyboardMarkup]:
    if mode == "button":
        kb = InlineKeyboardMarkup(
            inline_keyboard=[[btn("I am human", style="success", callback_data="cap:1", emoji_id=CE["check"])]]
        )
        return f"{ce('shield')} Tap the button below to confirm you are human:", 1, kb
    if mode == "word":
        chosen = random.sample(CAPTCHA_WORD_ITEMS, 4)
        target_idx = random.randint(0, 3)
        target_label, target_icon = chosen[target_idx]
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    btn(chosen[i][0], style="primary", callback_data=f"cap:{i + 1}", emoji_id=CE[chosen[i][1]])
                    for i in range(2)
                ],
                [
                    btn(chosen[i][0], style="primary", callback_data=f"cap:{i + 1}", emoji_id=CE[chosen[i][1]])
                    for i in range(2, 4)
                ],
            ]
        )
        return f"{ce(target_icon)} Select <b>{target_label}</b> to verify you are human:", target_idx + 1, kb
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
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[btn(str(opt), style="primary", callback_data=f"cap:{opt}") for opt in shuffled]]
    )
    return f"{ce('gear')} What is <b>{a} + {b}</b>?", answer, kb


# ---------------------------------------------------------------------------
# UI Builders (English Only + Custom Emojis Only)
# ---------------------------------------------------------------------------

def build_home_caption(user_name: str) -> str:
    ai_badge = "Gemini AI" if GEMINI_API_KEY else "Built-in Security Engine"
    return (
        f"{ce('shield')} <b>Welcome, {safe_name(user_name)}, to {safe_name(BOT_NAME)}!</b>\n\n"
        f"Your automated <b>@SpamBot verifier</b> and <b>24/7 Telegram group shield</b>.\n\n"
        f"{ce('star')} <b>Features:</b>\n"
        f"{ce('bolt')} Instant fresh @SpamBot verification for the <b>{CUSTOM_TITLE}</b> title.\n"
        f"{ce('ai')} Security-only AI assistant ({ai_badge}).\n"
        f"{ce('check')} Account checklist, appeal generator, and anti-spam protection."
    )


def build_home_keyboard(bot_username: str) -> InlineKeyboardMarkup:
    add_url = f"https://t.me/{bot_username}?startgroup=true"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [btn("Start Verification", style="success", callback_data="home:pick_group", emoji_id=CE["bolt"])],
            [btn("Security AI Assistant", style="primary", callback_data="home:ai", emoji_id=CE["ai"])],
            [
                btn("Security Checklist", style="primary", callback_data="home:checklist", emoji_id=CE["shield"]),
                btn("Appeal Template", style="primary", callback_data="home:appeal", emoji_id=CE["doc"]),
            ],
            [
                btn("My Status", style="primary", callback_data="home:profile", emoji_id=CE["stats"]),
                btn("How It Works", style="primary", callback_data="home:guide", emoji_id=CE["info"]),
            ],
            [btn("Add to Group", style="success", url=add_url, emoji_id=CE["admin"])],
        ]
    )


def build_checklist_view(user_id: int) -> tuple[str, InlineKeyboardMarkup]:
    done = get_db().get_checklist(user_id)
    lines = []
    rows = []
    for key, label in CHECKLIST_ITEMS:
        is_done = key in done
        icon = ce("check_bold") if is_done else ce("ban")
        lines.append(f"{icon} {safe_name(label)}")
        rows.append([btn(label, style="success" if is_done else "primary", callback_data=f"chk:{key}", emoji_id=CE["check"] if is_done else CE["shield"])])
    rows.append([btn("Back to Menu", style="primary", callback_data="home:back", emoji_id=CE["refresh"])])
    text = f"{ce('shield')} <b>Telegram Security Checklist ({len(done)}/{len(CHECKLIST_ITEMS)})</b>\n\n" + "\n".join(lines)
    return text, InlineKeyboardMarkup(inline_keyboard=rows)


def build_panel_view(chat_id: int) -> tuple[str, InlineKeyboardMarkup]:
    cfg = get_db().get_group(chat_id)
    stats = get_db().get_stats(chat_id)
    words_cnt = len(get_db().list_banned_words(chat_id))
    wl_cnt = len(get_db().list_whitelist(chat_id))
    mode_txt = "Auto after proof" if cfg.mode == "auto" else "Admin approval"
    log_txt = f"Set ({cfg.log_chat_id})" if cfg.log_chat_id else "Not set"

    text = (
        f"{ce('gear')} <b>{safe_name(BOT_NAME)} Control Panel</b>\n"
        f"{ce('globe')} Group: <b>{safe_name(cfg.title or str(chat_id))}</b>\n\n"
        f"{ce('bolt')} Mode: <b>{mode_txt}</b> | Trust Target: <b>{fmt_trust_label(cfg.trust_target)}</b>\n"
        f"{ce('shield')} Captcha: <b>{fmt_captcha_mode_label(cfg.captcha_mode)}</b> | Max: <b>{fmt_captcha_tries_label(cfg.captcha_max_tries)}</b>\n"
        f"{ce('clock')} Title Duration: <b>{fmt_expire_label(cfg.expire_hours)}</b> | Lock: <b>{'ON' if cfg.lock_mode else 'OFF'}</b>\n"
        f"{ce('link')} Short Links: <b>{'ON' if cfg.block_short_links else 'OFF'}</b> | Forwards: <b>{'ON' if cfg.block_forwards else 'OFF'}</b>\n"
        f"{ce('wave')} Welcome: <b>{'ON' if cfg.welcome_enabled else 'OFF'}</b> | Links: <b>{'ON' if cfg.anti_link else 'OFF'}</b> | Flood: <b>{'ON' if cfg.anti_flood else 'OFF'}</b>\n"
        f"{ce('doc')} Words: <b>{words_cnt}</b> | Whitelist: <b>{wl_cnt}</b> | Log: <b>{log_txt}</b>\n"
        f"{ce('user_ok')} Active: <b>{stats['active']}</b> | Blacklist: <b>{stats['blacklisted']}</b>"
    )

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                btn(f"Mode: {'Auto' if cfg.mode == 'auto' else 'Admin'}", style="success" if cfg.mode == "auto" else "primary", callback_data="pnl:mode", emoji_id=CE["bolt"]),
                btn(f"Expire: {fmt_expire_label(cfg.expire_hours)}", style="primary", callback_data="pnl:expire", emoji_id=CE["clock"]),
            ],
            [
                btn(f"Trust: {fmt_trust_label(cfg.trust_target)}", style="success" if cfg.trust_target > 0 else "primary", callback_data="pnl:trust", emoji_id=CE["star"]),
                btn(f"Captcha: {fmt_captcha_mode_label(cfg.captcha_mode)}", style="primary", callback_data="pnl:capmode", emoji_id=CE["shield"]),
            ],
            [
                btn(f"Max: {fmt_captcha_tries_label(cfg.captcha_max_tries)}", style="primary", callback_data="pnl:captries", emoji_id=CE["warn"]),
                btn(f"Lock: {'ON' if cfg.lock_mode else 'OFF'}", style="danger" if cfg.lock_mode else "success", callback_data="pnl:lock", emoji_id=CE["blocked"] if cfg.lock_mode else CE["check"]),
            ],
            [
                btn(f"Short Links: {'ON' if cfg.block_short_links else 'OFF'}", style="success" if cfg.block_short_links else "danger", callback_data="pnl:shortlinks", emoji_id=CE["link"]),
                btn(f"Forwards: {'ON' if cfg.block_forwards else 'OFF'}", style="success" if cfg.block_forwards else "danger", callback_data="pnl:forwards", emoji_id=CE["refresh"]),
            ],
            [
                btn(f"Welcome: {'ON' if cfg.welcome_enabled else 'OFF'}", style="success" if cfg.welcome_enabled else "danger", callback_data="pnl:welcome", emoji_id=CE["wave"]),
                btn(f"Links: {'ON' if cfg.anti_link else 'OFF'}", style="success" if cfg.anti_link else "danger", callback_data="pnl:antilink", emoji_id=CE["link"]),
            ],
            [
                btn(f"Flood: {'ON' if cfg.anti_flood else 'OFF'}", style="success" if cfg.anti_flood else "danger", callback_data="pnl:antiflood", emoji_id=CE["bolt"]),
                btn("Daily Report", style="primary", callback_data="pnl:daily", emoji_id=CE["stats"]),
            ],
            [
                btn("Active List", style="primary", callback_data="pnl:list", emoji_id=CE["user_ok"]),
                btn("Stats", style="primary", callback_data="pnl:stats", emoji_id=CE["pulse"]),
            ],
            [
                btn("Audit Logs", style="primary", callback_data="pnl:logs", emoji_id=CE["doc"]),
                btn("Post Verify Button", style="success", callback_data="pnl:publish", emoji_id=CE["pin"]),
            ],
            [btn("Close Panel", style="danger", callback_data="pnl:close", emoji_id=CE["close"])],
        ]
    )
    return text, kb


def build_verify_button_markup(bot_username: str, chat_id: int, group_msg_id: int | None = None) -> InlineKeyboardMarkup:
    suffix = f"{chat_id}_{group_msg_id}" if group_msg_id else str(chat_id)
    return InlineKeyboardMarkup(
        inline_keyboard=[[btn("Verify in DM", style="success", url=f"https://t.me/{bot_username}?start=verify_{suffix}", emoji_id=CE["bolt"])]]
    )


# ---------------------------------------------------------------------------
# Group Actions
# ---------------------------------------------------------------------------

async def is_group_admin(bot: Bot, chat_id: int, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in {ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}
    except TelegramAPIError:
        return False


async def check_bot_permissions(bot: Bot, chat_id: int) -> list[str]:
    me = await bot.get_me()
    try:
        member = await bot.get_chat_member(chat_id, me.id)
    except TelegramAPIError:
        return ["Could not verify bot permissions."]
    if member.status != ChatMemberStatus.ADMINISTRATOR:
        return ["Promote the bot to administrator first."]
    missing = []
    if not getattr(member, "can_promote_members", False):
        missing.append("Add New Admins")
    if not getattr(member, "can_delete_messages", False):
        missing.append("Delete Messages")
    if not getattr(member, "can_restrict_members", False):
        missing.append("Ban Users")
    return missing


async def promote_with_banned_title(
    bot: Bot, chat_id: int, user_id: int, full_name: str, approved_by: int
) -> tuple[bool, str]:
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        if member.status == ChatMemberStatus.CREATOR:
            return False, "Group owner cannot be assigned this title."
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
        await bot.set_chat_administrator_custom_title(chat_id=chat_id, user_id=user_id, custom_title=CUSTOM_TITLE)
    except TelegramAPIError as err:
        return False, f"Promotion failed: {err}"

    cfg = get_db().get_group(chat_id)
    get_db().add_promoted(chat_id, user_id, full_name, approved_by, cfg.expire_hours)
    get_db().log_event(chat_id, user_id, "Promoted", f"{safe_name(full_name)} ({fmt_expire_label(cfg.expire_hours)})")
    await send_log_to_channel(
        bot, chat_id,
        f"{ce('check_white')} Promoted <b>{safe_name(full_name)}</b> (<code>{user_id}</code>) with title <b>{CUSTOM_TITLE}</b> ({fmt_expire_label(cfg.expire_hours)}).",
    )
    return True, f"Verified and assigned the <b>{CUSTOM_TITLE}</b> title ({fmt_expire_label(cfg.expire_hours)})."


async def demote_from_title(bot: Bot, chat_id: int, user_id: int, reason: str = "Manual revoke") -> bool:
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
    get_db().log_event(chat_id, user_id, "Revoked", reason)
    await send_log_to_channel(bot, chat_id, f"{ce('down')} Revoked <code>{user_id}</code> — {safe_name(reason)}")
    return True


async def reset_member_on_leave(
    bot: Bot, chat_id: int, user_id: int, full_name: str = "", reason: str = "Left group"
) -> bool:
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
        get_db().log_event(chat_id, user_id, "Revoked (Leave)", reason)
        await send_log_to_channel(
            bot, chat_id,
            f"{ce('down')} Auto-revoked <b>{CUSTOM_TITLE}</b> from {safe_name(full_name or str(user_id))} (<code>{user_id}</code>) — {safe_name(reason)}. Must re-verify from scratch if they return.",
        )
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
            chat_id=chat_id,
            user_id=user_id,
            permissions=ChatPermissions(can_send_messages=False),
            until_date=datetime.now(timezone.utc) + timedelta(hours=MUTE_ON_SPAM_HOURS),
        )
    except TelegramAPIError:
        pass
    await send_log_to_channel(
        bot, chat_id,
        f"{ce('ban')} <b>Anti-Spam Action:</b> User <code>{user_id}</code> muted {MUTE_ON_SPAM_HOURS}h — {safe_name(reason)}.",
    )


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
    target_msg = message_or_cb.message if isinstance(message_or_cb, CallbackQuery) else message_or_cb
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

    ban_until = captcha_ban_until.get((chat_id, user_id), 0.0)
    if now < ban_until:
        rem_min = max(1, int((ban_until - now) // 60) + 1)
        pending_retry.pop(user_id, None)
        await reply(f"{ce('blocked')} Verification temporarily locked after too many wrong attempts. Try again in <b>{rem_min} min</b>.")
        return

    if not bypass_cooldown:
        last_req = request_cooldown.get((chat_id, user_id), 0.0)
        if now - last_req < COOLDOWN_SECONDS:
            wait = int(COOLDOWN_SECONDS - (now - last_req))
            await reply(f"{ce('clock')} Please wait <b>{wait}s</b> before trying again.")
            return
    request_cooldown[(chat_id, user_id)] = now

    if get_db().is_blacklisted(chat_id, user_id):
        await cleanup_group_prompt(bot, chat_id, user_id, group_prompt_msg_id)
        pending_retry.pop(user_id, None)
        await reply(f"{ce('ban')} You are blacklisted from verification in this group.")
        return

    if get_db().is_promoted(chat_id, user_id):
        await cleanup_group_prompt(bot, chat_id, user_id, group_prompt_msg_id)
        pending_retry.pop(user_id, None)
        await reply(f"{ce('check_white')} You already hold the <b>{CUSTOM_TITLE}</b> title in this group.")
        return

    missing = await check_bot_permissions(bot, chat_id)
    if missing:
        await reply(f"{ce('warn')} Missing bot permissions in group: <b>{', '.join(missing)}</b>.")
        return

    try:
        member = await bot.get_chat_member(chat_id, user_id)
        if member.status in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}:
            await reply(f"{ce('ban')} Please join the group first before verifying.")
            return
    except TelegramAPIError:
        pass

    cfg = get_db().get_group(chat_id)
    prompt, answer, kb = make_captcha(cfg.captcha_mode)
    sessions[user_id] = VerifySession(
        user_id=user_id,
        chat_id=chat_id,
        step="captcha",
        captcha_answer=answer,
        expires_at=now + SESSION_TTL_SECONDS,
        group_prompt_msg_id=group_prompt_msg_id,
    )
    pending_retry.pop(user_id, None)
    await reply(f"{ce('shield')} <b>Step 1 of 2 — Human Check</b>\n\n{prompt}", kb)


# ---------------------------------------------------------------------------
# Group Join / Leave Handlers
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
            await reset_member_on_leave(bot, message.chat.id, member.id, member.full_name, reason="Rejoined — full reset")
        if get_db().is_blacklisted(message.chat.id, member.id) or get_db().is_whitelisted(message.chat.id, member.id):
            continue
        kb = InlineKeyboardMarkup(
            inline_keyboard=[[
                btn("Yes, I am limited", style="danger", callback_data=f"wyes:{member.id}", emoji_id=CE["red_badge"]),
                btn("No, I am free", style="success", callback_data=f"wno:{member.id}", emoji_id=CE["dot_green"]),
            ]]
        )
        mention = f'<a href="tg://user?id={member.id}">{safe_name(member.full_name)}</a>'
        if cfg.welcome_text:
            body = safe_name(cfg.welcome_text).replace("{name}", mention).replace("{title}", safe_name(CUSTOM_TITLE))
        else:
            body = (
                f"{ce('wave')} Welcome, {mention}.\n\n"
                f"Is your account currently <b>limited by @SpamBot</b>?\n"
                f"{ce('red_badge')} Tap <b>Yes</b> to verify in DM and receive the <b>{CUSTOM_TITLE}</b> title.\n"
                f"{ce('dot_green')} Tap <b>No</b> to dismiss this message."
            )
        sent = await message.answer(body, reply_markup=kb)
        get_db().set_pending_prompt(message.chat.id, member.id, sent.message_id)


@router.callback_query(F.data.startswith(("wyes:", "wno:")))
async def on_welcome_choice(callback: CallbackQuery, bot: Bot) -> None:
    parts = (callback.data or "").split(":", 1)
    if len(parts) != 2 or not parts[1].isdigit() or not callback.message:
        await callback.answer()
        return
    action, target_id = parts[0], int(parts[1])
    if callback.from_user.id != target_id:
        await callback.answer("This prompt is only for the new member.", show_alert=True)
        return
    chat_id = callback.message.chat.id
    msg_id = callback.message.message_id
    if action == "wno":
        await callback.answer("Welcome!")
        await cleanup_group_prompt(bot, chat_id, target_id, msg_id)
        return
    await callback.answer("Open DM to verify your @SpamBot status.")
    if get_db().is_blacklisted(chat_id, target_id):
        await cleanup_group_prompt(bot, chat_id, target_id, msg_id)
        return
    get_db().set_pending_prompt(chat_id, target_id, msg_id)
    me = await bot.get_me()
    mention = f'<a href="tg://user?id={target_id}">{safe_name(callback.from_user.full_name)}</a>'
    await callback.message.edit_text(
        f"{ce('bolt')} {mention}, tap the button below to verify with <b>{safe_name(BOT_NAME)}</b> in DM.\n"
        f"This message deletes automatically once verification finishes.",
        reply_markup=build_verify_button_markup(me.username or "", chat_id, msg_id),
    )


@router.message(F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}), F.left_chat_member)
async def on_left_member(message: Message, bot: Bot) -> None:
    left = message.left_chat_member
    if left and not left.is_bot:
        await reset_member_on_leave(bot, message.chat.id, left.id, left.full_name, reason="Left group")


@router.chat_member()
async def on_chat_member_update(event: ChatMemberUpdated, bot: Bot) -> None:
    if event.chat.type not in {ChatType.GROUP, ChatType.SUPERGROUP}:
        return
    target = event.new_chat_member.user
    if not target or target.is_bot:
        return
    active = {ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.RESTRICTED, ChatMemberStatus.CREATOR}
    gone = {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}
    if event.old_chat_member.status in active and event.new_chat_member.status in gone:
        reason = "Removed/Banned" if event.new_chat_member.status == ChatMemberStatus.KICKED else "Left group"
        await reset_member_on_leave(bot, event.chat.id, target.id, target.full_name, reason=reason)


# ---------------------------------------------------------------------------
# Admin Panel & Group Commands
# ---------------------------------------------------------------------------

@router.message(Command("panel", "setup"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_panel(message: Message, bot: Bot) -> None:
    if message.chat.title:
        get_db().upsert_group_title(message.chat.id, message.chat.title)
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        await message.answer(f"{ce('ban')} Admin access required.")
        return
    text, kb = build_panel_view(message.chat.id)
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data.startswith("pnl:"))
async def on_panel_action(callback: CallbackQuery, bot: Bot) -> None:
    if not callback.message:
        await callback.answer()
        return
    chat_id = callback.message.chat.id
    if not await is_group_admin(bot, chat_id, callback.from_user.id):
        await callback.answer("Admins only.", show_alert=True)
        return
    action = (callback.data or "").split(":", 1)[1]
    cfg = get_db().get_group(chat_id)
    back_kb = InlineKeyboardMarkup(inline_keyboard=[[btn("Back to Panel", style="primary", callback_data="pnl:back", emoji_id=CE["refresh"])]])

    if action == "close":
        await callback.answer("Closed.")
        try:
            await callback.message.delete()
        except TelegramAPIError:
            pass
        return
    if action == "mode":
        get_db().update_group_flag(chat_id, "mode", "approval" if cfg.mode == "auto" else "auto")
        await callback.answer("Mode updated.")
    elif action == "expire":
        idx = EXPIRE_OPTIONS_HOURS.index(cfg.expire_hours) if cfg.expire_hours in EXPIRE_OPTIONS_HOURS else 0
        nxt = EXPIRE_OPTIONS_HOURS[(idx + 1) % len(EXPIRE_OPTIONS_HOURS)]
        get_db().update_group_flag(chat_id, "expire_hours", nxt)
        await callback.answer(f"Expire: {fmt_expire_label(nxt)}")
    elif action == "trust":
        idx = TRUST_TARGET_OPTIONS.index(cfg.trust_target) if cfg.trust_target in TRUST_TARGET_OPTIONS else 0
        nxt = TRUST_TARGET_OPTIONS[(idx + 1) % len(TRUST_TARGET_OPTIONS)]
        get_db().update_group_flag(chat_id, "trust_target", nxt)
        await callback.answer(f"Trust target: {fmt_trust_label(nxt)}")
    elif action == "capmode":
        idx = CAPTCHA_MODE_OPTIONS.index(cfg.captcha_mode) if cfg.captcha_mode in CAPTCHA_MODE_OPTIONS else 0
        nxt = CAPTCHA_MODE_OPTIONS[(idx + 1) % len(CAPTCHA_MODE_OPTIONS)]
        get_db().update_group_flag(chat_id, "captcha_mode", nxt)
        await callback.answer(f"Captcha: {fmt_captcha_mode_label(nxt)}")
    elif action == "captries":
        idx = CAPTCHA_MAX_TRIES_OPTIONS.index(cfg.captcha_max_tries) if cfg.captcha_max_tries in CAPTCHA_MAX_TRIES_OPTIONS else 0
        nxt = CAPTCHA_MAX_TRIES_OPTIONS[(idx + 1) % len(CAPTCHA_MAX_TRIES_OPTIONS)]
        get_db().update_group_flag(chat_id, "captcha_max_tries", nxt)
        await callback.answer(f"Max tries: {fmt_captcha_tries_label(nxt)}")
    elif action == "lock":
        get_db().update_group_flag(chat_id, "lock_mode", 0 if cfg.lock_mode else 1)
        await callback.answer("Lock mode toggled.")
    elif action == "shortlinks":
        get_db().update_group_flag(chat_id, "block_short_links", 0 if cfg.block_short_links else 1)
        await callback.answer("Short links toggled.")
    elif action == "forwards":
        get_db().update_group_flag(chat_id, "block_forwards", 0 if cfg.block_forwards else 1)
        await callback.answer("Forwards toggled.")
    elif action == "welcome":
        get_db().update_group_flag(chat_id, "welcome_enabled", 0 if cfg.welcome_enabled else 1)
        await callback.answer("Welcome toggled.")
    elif action == "antilink":
        get_db().update_group_flag(chat_id, "anti_link", 0 if cfg.anti_link else 1)
        await callback.answer("Anti-link toggled.")
    elif action == "antiflood":
        get_db().update_group_flag(chat_id, "anti_flood", 0 if cfg.anti_flood else 1)
        await callback.answer("Anti-flood toggled.")
    elif action == "publish":
        me = await bot.get_me()
        await bot.send_message(
            chat_id,
            f"{ce('shield')} <b>{safe_name(BOT_NAME)} Verification</b>\n\n"
            f"If your account is currently limited by <b>@SpamBot</b>, tap below to verify in DM and receive the <b>{CUSTOM_TITLE}</b> title.",
            reply_markup=build_verify_button_markup(me.username or "", chat_id),
        )
        await callback.answer("Posted.")
        return
    elif action == "daily":
        await callback.answer()
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        await callback.message.edit_text(format_daily_report(chat_id, today), reply_markup=back_kb)
        return
    elif action == "stats":
        st = get_db().get_stats(chat_id)
        await callback.answer()
        await callback.message.edit_text(
            f"{ce('pulse')} <b>{safe_name(BOT_NAME)} Stats</b>\n\n"
            f"{ce('user_ok')} Active: <b>{st['active']}</b>\n"
            f"{ce('check_white')} Total verified: <b>{st['total_promoted']}</b>\n"
            f"{ce('fake')} Rejected: <b>{st['total_rejected']}</b>\n"
            f"{ce('down')} Revoked: <b>{st['total_demoted']}</b>\n"
            f"{ce('ban')} Spam stopped: <b>{st['total_spam']}</b>\n"
            f"{ce('blocked')} Blacklisted: <b>{st['blacklisted']}</b>",
            reply_markup=back_kb,
        )
        return
    elif action == "logs":
        logs = get_db().get_recent_logs(chat_id, limit=10)
        await callback.answer()
        if not logs:
            txt = f"{ce('doc')} No events recorded yet."
        else:
            txt = f"{ce('doc')} <b>Recent Events:</b>\n\n" + "\n".join(
                f"{ce('dot_green')} <b>{safe_name(r['action'])}</b> — {safe_name(r['detail'])} ({fmt_time_ago(int(r['created_at']))})"
                for r in logs
            )
        await callback.message.edit_text(txt, reply_markup=back_kb)
        return
    elif action == "list":
        rows = get_db().list_promoted(chat_id, limit=15)
        await callback.answer()
        buttons = []
        if not rows:
            txt = f"{ce('info')} No users currently hold the <b>{CUSTOM_TITLE}</b> title."
        else:
            lines = []
            for r in rows:
                uid = int(r["user_id"])
                nm = safe_name(r["full_name"] or str(uid))
                lines.append(f"{ce('user')} <a href=\"tg://user?id={uid}\">{nm}</a> — {int(r['msg_count'])} msgs | {int(r['warnings'])}/{MAX_LINK_WARNINGS} warns")
                buttons.append([btn(f"Revoke {(r['full_name'] or str(uid))[:18]}", style="danger", callback_data=f"dem:{chat_id}:{uid}", emoji_id=CE["down"])])
            txt = f"{ce('user_ok')} <b>Active ({len(rows)}):</b>\n" + "\n".join(lines)
        buttons.append([btn("Back to Panel", style="primary", callback_data="pnl:back", emoji_id=CE["refresh"])])
        await callback.message.edit_text(txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
        return
    elif action == "back":
        await callback.answer()

    text, kb = build_panel_view(chat_id)
    try:
        await callback.message.edit_text(text, reply_markup=kb)
    except TelegramBadRequest:
        pass


@router.callback_query(F.data.startswith("dem:"))
async def on_quick_demote(callback: CallbackQuery, bot: Bot) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 3:
        await callback.answer()
        return
    chat_id, uid = int(parts[1]), int(parts[2])
    if not await is_group_admin(bot, chat_id, callback.from_user.id):
        await callback.answer("Admins only.", show_alert=True)
        return
    ok = await demote_from_title(bot, chat_id, uid, reason=f"Revoked by {callback.from_user.id}")
    await callback.answer("Revoked." if ok else "Failed.")
    if callback.message:
        text, kb = build_panel_view(chat_id)
        try:
            await callback.message.edit_text(text, reply_markup=kb)
        except TelegramBadRequest:
            pass


@router.message(Command("addword"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_addword(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    word = (command.args or "").strip()
    if not word:
        await message.answer("Usage: <code>/addword phrase</code>")
        return
    get_db().add_banned_word(message.chat.id, word)
    await message.answer(f"{ce('check')} Added blocked word: <code>{safe_name(word)}</code>")


@router.message(Command("delword"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_delword(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    word = (command.args or "").strip()
    if not word:
        await message.answer("Usage: <code>/delword phrase</code>")
        return
    ok = get_db().remove_banned_word(message.chat.id, word)
    await message.answer(f"{ce('check')} Removed." if ok else f"{ce('info')} Word not found.")


@router.message(Command("words"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_words(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    words = get_db().list_banned_words(message.chat.id)
    if not words:
        await message.answer(f"{ce('info')} Word filter is empty.")
        return
    await message.answer(f"{ce('doc')} <b>Blocked words ({len(words)}):</b>\n" + ", ".join(f"<code>{safe_name(w)}</code>" for w in words))


@router.message(Command("setlog"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_setlog(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    raw = (command.args or "").strip()
    try:
        log_id = int(raw)
    except ValueError:
        await message.answer("Usage: <code>/setlog -1001234567890</code>")
        return
    get_db().update_group_flag(message.chat.id, "log_chat_id", log_id)
    await message.answer(f"{ce('check')} Log channel set to <code>{log_id}</code>.")


@router.message(Command("clearlog"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_clearlog(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    get_db().update_group_flag(message.chat.id, "log_chat_id", 0)
    await message.answer(f"{ce('check')} Log channel cleared.")


@router.message(Command("wl"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_wl(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    tid, tname = None, ""
    if message.reply_to_message and message.reply_to_message.from_user:
        tid = message.reply_to_message.from_user.id
        tname = message.reply_to_message.from_user.full_name
    elif command.args and command.args.strip().isdigit():
        tid = int(command.args.strip())
        tname = str(tid)
    if not tid:
        await message.answer("Reply to a user or run <code>/wl USER_ID</code>.")
        return
    get_db().add_whitelist(message.chat.id, tid, tname)
    await message.answer(f"{ce('check')} Whitelisted <b>{safe_name(tname)}</b>.")


@router.message(Command("unwl"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_unwl(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    tid = None
    if message.reply_to_message and message.reply_to_message.from_user:
        tid = message.reply_to_message.from_user.id
    elif command.args and command.args.strip().isdigit():
        tid = int(command.args.strip())
    if not tid:
        await message.answer("Reply to a user or run <code>/unwl USER_ID</code>.")
        return
    ok = get_db().remove_whitelist(message.chat.id, tid)
    await message.answer(f"{ce('check')} Removed from whitelist." if ok else f"{ce('info')} User not whitelisted.")


@router.message(Command("wllist"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_wllist(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    rows = get_db().list_whitelist(message.chat.id)
    if not rows:
        await message.answer(f"{ce('info')} Whitelist is empty.")
        return
    lines = [f"{ce('user_ok')} <a href=\"tg://user?id={int(r['user_id'])}\">{safe_name(r['full_name'] or str(r['user_id']))}</a>" for r in rows]
    await message.answer(f"{ce('shield')} <b>Whitelist ({len(rows)}):</b>\n" + "\n".join(lines))


@router.message(Command("setwelcome"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_setwelcome(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    txt = (command.args or "").strip()
    if not txt:
        await message.answer("Usage: <code>/setwelcome Welcome {name}! Are you limited?</code>")
        return
    get_db().update_group_flag(message.chat.id, "welcome_text", txt[:600])
    await message.answer(f"{ce('check')} Custom welcome updated.")


@router.message(Command("resetwelcome"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_resetwelcome(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    get_db().update_group_flag(message.chat.id, "welcome_text", "")
    await message.answer(f"{ce('check')} Welcome message reset to default.")


@router.message(Command("report"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_report(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    await message.answer(format_daily_report(message.chat.id, datetime.now(timezone.utc).strftime("%Y-%m-%d")))


@router.message(Command("untitle"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_untitle(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    if not message.reply_to_message or not message.reply_to_message.from_user:
        await message.answer("Reply to a member to revoke their title.")
        return
    ok = await demote_from_title(bot, message.chat.id, message.reply_to_message.from_user.id, reason="Manual /untitle")
    await message.answer(f"{ce('check')} Title revoked." if ok else f"{ce('warn')} Could not revoke title.")


@router.message(Command("banreq"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_banreq(message: Message, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    if not message.reply_to_message or not message.reply_to_message.from_user:
        await message.answer("Reply to a member to blacklist them.")
        return
    target = message.reply_to_message.from_user
    get_db().add_blacklist(message.chat.id, target.id, f"Blocked by {message.from_user.id}")
    await message.answer(f"{ce('ban')} <b>{safe_name(target.full_name)}</b> added to blacklist.")


@router.message(Command("unbanreq"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
async def cmd_unbanreq(message: Message, command: CommandObject, bot: Bot) -> None:
    if not message.from_user or not await is_group_admin(bot, message.chat.id, message.from_user.id):
        return
    tid = None
    if message.reply_to_message and message.reply_to_message.from_user:
        tid = message.reply_to_message.from_user.id
    elif command.args and command.args.strip().isdigit():
        tid = int(command.args.strip())
    if not tid:
        await message.answer("Reply to a member or run <code>/unbanreq USER_ID</code>.")
        return
    ok = get_db().remove_blacklist(message.chat.id, tid)
    await message.answer(f"{ce('check')} Removed from blacklist." if ok else f"{ce('info')} Not found in blacklist.")


async def _get_admin_group_ids(bot: Bot, user_id: int) -> list[int]:
    allowed = []
    for row in get_db().list_groups(limit=50):
        cid = int(row["chat_id"])
        if await is_group_admin(bot, cid, user_id):
            allowed.append(cid)
    return allowed


@router.message(Command("backup"))
async def cmd_backup(message: Message, bot: Bot) -> None:
    if not message.from_user:
        return
    allowed = await _get_admin_group_ids(bot, message.from_user.id)
    if not allowed:
        await message.answer(f"{ce('ban')} Only admins of connected groups can run /backup.")
        return
    payload = get_db().export_backup(allowed)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M")
    tmp_path = Path(tempfile.gettempdir()) / f"banshield_backup_{stamp}.json"
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        await bot.send_document(
            message.from_user.id,
            document=FSInputFile(str(tmp_path), filename=tmp_path.name),
            caption=f"{ce('doc')} <b>{safe_name(BOT_NAME)} Backup</b>\nReply to this file with <code>/restore</code> in DM to restore.",
        )
        if message.chat.type != ChatType.PRIVATE:
            await message.answer(f"{ce('check')} Backup sent to your DM.")
    except TelegramForbiddenError:
        await message.answer(f"{ce('warn')} Start the bot in DM first so I can send the backup file.")
    finally:
        tmp_path.unlink(missing_ok=True)


@router.message(Command("restore"), F.chat.type == ChatType.PRIVATE)
async def cmd_restore(message: Message, bot: Bot) -> None:
    if not message.from_user:
        return
    reply = message.reply_to_message
    if not reply or not reply.document or not (reply.document.file_name or "").endswith(".json"):
        await message.answer("Reply to a <code>.json</code> backup file with <code>/restore</code>.")
        return
    allowed = set(await _get_admin_group_ids(bot, message.from_user.id))
    if not allowed:
        await message.answer(f"{ce('ban')} No managed groups found for restore.")
        return
    tmp_path = Path(tempfile.gettempdir()) / f"banshield_restore_{message.from_user.id}.json"
    try:
        file_info = await bot.get_file(reply.document.file_id)
        if not file_info.file_path:
            return
        await bot.download_file(file_info.file_path, destination=tmp_path)
        data = json.loads(tmp_path.read_text(encoding="utf-8"))
        counts = get_db().import_backup(data, allowed)
        await message.answer(
            f"{ce('check_bold')} <b>Restore Complete</b>\n"
            f"Groups: <b>{counts['groups']}</b> | Active: <b>{counts['promoted_users']}</b> | "
            f"Words: <b>{counts['banned_words']}</b> | Whitelist: <b>{counts['whitelist']}</b> | Blacklist: <b>{counts['blacklist']}</b>"
        )
    except Exception as err:
        logger.warning("Restore error: %s", err)
        await message.answer(f"{ce('warn')} Restore failed. Check the JSON file.")
    finally:
        tmp_path.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Private Chat Handlers
# ---------------------------------------------------------------------------

@router.message(Command("ai"))
async def cmd_ai(message: Message, command: CommandObject) -> None:
    if not message.from_user:
        return
    q = (command.args or "").strip()
    if not q:
        ai_chat_users.add(message.from_user.id)
        await message.answer(f"{ce('ai')} Ask me anything about Telegram account security, 2FA, phishing, or @SpamBot limits.")
        return
    now = time.monotonic()
    if now - ai_cooldown.get(message.from_user.id, 0.0) < AI_COOLDOWN_SECONDS:
        return
    ai_cooldown[message.from_user.id] = now
    ans = await ask_security_ai(q)
    await message.answer(f"{ce('ai')} {safe_name(ans)}")


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        f"{ce('info')} <b>{safe_name(BOT_NAME)} Commands</b>\n\n"
        f"<code>/start</code> — Main menu\n"
        f"<code>/ai</code> — Security AI assistant\n"
        f"<code>/panel</code> — Group admin panel\n"
        f"<code>/addword</code> / <code>/delword</code> / <code>/words</code>\n"
        f"<code>/wl</code> / <code>/unwl</code> / <code>/wllist</code>\n"
        f"<code>/setlog</code> / <code>/clearlog</code> / <code>/report</code>\n"
        f"<code>/setwelcome</code> / <code>/resetwelcome</code>\n"
        f"<code>/backup</code> / <code>/restore</code>"
    )


@router.message(Command("cancel"), F.chat.type == ChatType.PRIVATE)
async def cmd_cancel(message: Message) -> None:
    if message.from_user:
        sessions.pop(message.from_user.id, None)
        pending_retry.pop(message.from_user.id, None)
        ai_chat_users.discard(message.from_user.id)
    await message.answer(f"{ce('check')} Current operation cancelled.")


@router.message(CommandStart(), F.chat.type == ChatType.PRIVATE)
async def cmd_start_dm(message: Message, command: CommandObject, bot: Bot) -> None:
    user = message.from_user
    if not user:
        return
    payload = (command.args or "").strip()
    parsed = parse_verify_payload(payload)
    if parsed:
        chat_id, group_msg_id = parsed
        await start_verification_session(message, bot, user.id, chat_id, group_prompt_msg_id=group_msg_id)
        return

    retry_info = pending_retry.pop(user.id, None)
    if retry_info:
        r_chat_id, r_msg_id = retry_info
        await start_verification_session(message, bot, user.id, r_chat_id, group_prompt_msg_id=r_msg_id, bypass_cooldown=True)
        return

    me = await bot.get_me()
    caption = build_home_caption(user.full_name)
    kb = build_home_keyboard(me.username or "")
    if BANNER_PATH.exists():
        await message.answer_photo(FSInputFile(str(BANNER_PATH)), caption=caption, reply_markup=kb)
    else:
        await message.answer(caption, reply_markup=kb)


@router.callback_query(F.data.startswith(("home:", "chk:", "retry:")))
async def on_home_action(callback: CallbackQuery, bot: Bot) -> None:
    await callback.answer()
    if not callback.message:
        return
    user = callback.from_user
    data = callback.data or ""

    async def set_view(text: str, kb: InlineKeyboardMarkup | None = None) -> None:
        try:
            await callback.message.edit_caption(caption=text, reply_markup=kb)
        except TelegramBadRequest:
            await callback.message.edit_text(text=text, reply_markup=kb)

    if data.startswith("retry:"):
        try:
            cid = int(data.split(":", 1)[1])
        except ValueError:
            return
        pr = pending_retry.pop(user.id, None)
        g_msg_id = pr[1] if (pr and pr[0] == cid) else None
        await start_verification_session(callback, bot, user.id, cid, group_prompt_msg_id=g_msg_id, bypass_cooldown=True)
        return

    if data.startswith("chk:"):
        key = data.split(":", 1)[1]
        get_db().toggle_checklist_item(user.id, key)
        text, kb = build_checklist_view(user.id)
        await set_view(text, kb)
        return

    action = data.split(":", 1)[1]
    back_kb = InlineKeyboardMarkup(inline_keyboard=[[btn("Back to Menu", style="primary", callback_data="home:back", emoji_id=CE["refresh"])]])

    if action == "back":
        me = await bot.get_me()
        ai_chat_users.discard(user.id)
        await set_view(build_home_caption(user.full_name), build_home_keyboard(me.username or ""))
    elif action == "ai":
        ai_chat_users.add(user.id)
        await set_view(f"{ce('ai')} <b>Security AI Mode Active</b>\nSend your question about Telegram security, 2FA, phishing, or @SpamBot limits.", back_kb)
    elif action == "checklist":
        text, kb = build_checklist_view(user.id)
        await set_view(text, kb)
    elif action == "appeal":
        appeal = (
            "Hello Telegram Support,\n"
            "My account seems to be limited by mistake. I follow all Telegram Terms of Service and do not send spam. "
            "Could you please review and lift the restriction on my account? Thank you."
        )
        await set_view(f"{ce('doc')} <b>@SpamBot Appeal Template</b>\n\n<code>{safe_name(appeal)}</code>", back_kb)
    elif action == "profile":
        s = get_db().get_user_summary(user.id)
        await set_view(
            f"{ce('stats')} <b>Your Status</b>\n\n"
            f"{ce('user_ok')} Active titled groups: <b>{s['promoted_groups']}</b>\n"
            f"{ce('check')} Clean messages: <b>{s['clean_messages']}</b>\n"
            f"{ce('warn')} Total warnings: <b>{s['warnings']}</b>\n"
            f"{ce('ban')} Blacklisted groups: <b>{s['blacklisted_groups']}</b>",
            back_kb,
        )
    elif action == "guide":
        await set_view(
            f"{ce('info')} <b>How Verification Works</b>\n\n"
            f"1. Open the group verification button or select a group here.\n"
            f"2. Pass the quick human check.\n"
            f"3. Send <code>/start</code> to <b>@SpamBot</b> and forward its fresh reply here.\n"
            f"4. The bot verifies it, deletes the group prompt, and assigns the <b>{CUSTOM_TITLE}</b> title.",
            back_kb,
        )
    elif action == "pick_group":
        groups = get_db().list_groups(limit=12)
        rows = []
        for g in groups:
            cid = int(g["chat_id"])
            try:
                m = await bot.get_chat_member(cid, user.id)
                if m.status not in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}:
                    rows.append([btn(str(g["title"] or cid), style="success", callback_data=f"pick:{cid}", emoji_id=CE["globe"])])
            except TelegramAPIError:
                pass
        if not rows:
            await set_view(f"{ce('info')} No connected groups found for your account yet. Join a group using {safe_name(BOT_NAME)} first.", back_kb)
        else:
            rows.append([btn("Back to Menu", style="primary", callback_data="home:back", emoji_id=CE["refresh"])])
            await set_view(f"{ce('globe')} <b>Select a group to verify:</b>", InlineKeyboardMarkup(inline_keyboard=rows))


@router.callback_query(F.data.startswith("pick:"))
async def on_pick_group(callback: CallbackQuery, bot: Bot) -> None:
    try:
        cid = int((callback.data or "").split(":", 1)[1])
    except ValueError:
        await callback.answer()
        return
    await callback.answer()
    await start_verification_session(callback, bot, callback.from_user.id, cid)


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
        retry_kb = None
        if session:
            pending_retry[user.id] = (session.chat_id, session.group_prompt_msg_id)
            retry_kb = InlineKeyboardMarkup(inline_keyboard=[[btn("Retry Now", style="success", callback_data=f"retry:{session.chat_id}", emoji_id=CE["refresh"])]])
        sessions.pop(user.id, None)
        await set_msg(f"{ce('clock')} Session expired. Tap Retry or send /start to restart verification.", retry_kb)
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
            get_db().log_event(session.chat_id, user.id, "Captcha Lock", f"{fails} wrong tries")
            await set_msg(f"{ce('blocked')} Too many wrong attempts ({cfg.captcha_max_tries}). Verification locked for <b>1 hour</b>.")
            return
        pending_retry[user.id] = (session.chat_id, session.group_prompt_msg_id)
        rem = f" ({cfg.captcha_max_tries - fails} left)" if cfg.captcha_max_tries > 0 else ""
        retry_kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [btn("Retry Now", style="success", callback_data=f"retry:{session.chat_id}", emoji_id=CE["refresh"])],
                [btn("Main Menu", style="primary", callback_data="home:back", emoji_id=CE["shield"])],
            ]
        )
        await set_msg(f"{ce('ban')} <b>Wrong answer{rem}.</b> Tap Retry or send <code>/start</code> to try again.", retry_kb)
        return

    captcha_failures.pop((session.chat_id, user.id), None)
    session.step = "forward"
    session.expires_at = time.time() + SESSION_TTL_SECONDS
    mins = max(1, FORWARD_MAX_AGE_SECONDS // 60)
    spambot_kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [btn("Open @SpamBot", style="primary", url="https://t.me/SpamBot", emoji_id=CE["telegram"])],
            [btn("Cancel", style="danger", callback_data="vfy:cancel", emoji_id=CE["close"])],
        ]
    )
    await set_msg(
        f"{ce('check_bold')} <b>Step 2 of 2 — Forward Proof</b>\n\n"
        f"1. Open <b>@SpamBot</b> and send <code>/start</code>.\n"
        f"2. <b>Forward</b> the fresh reply directly to this chat.\n"
        f"{ce('clock')} Must be sent within the last <b>{mins} minutes</b>.",
        spambot_kb,
    )


@router.callback_query(F.data == "vfy:cancel")
async def on_cancel_button(callback: CallbackQuery) -> None:
    await callback.answer("Cancelled.")
    sessions.pop(callback.from_user.id, None)
    pending_retry.pop(callback.from_user.id, None)
    if callback.message:
        try:
            await callback.message.edit_caption(caption=f"{ce('close')} Verification cancelled.")
        except TelegramBadRequest:
            await callback.message.edit_text(f"{ce('close')} Verification cancelled.")


@router.message(F.chat.type == ChatType.PRIVATE)
async def on_private_message(message: Message, bot: Bot) -> None:
    user = message.from_user
    if not user:
        return
    session = sessions.get(user.id)
    if not session or session.step != "forward":
        if user.id in ai_chat_users and message.text:
            now = time.monotonic()
            if now - ai_cooldown.get(user.id, 0.0) < AI_COOLDOWN_SECONDS:
                return
            ai_cooldown[user.id] = now
            ans = await ask_security_ai(message.text)
            await message.answer(f"{ce('ai')} {safe_name(ans)}")
        return

    if time.time() > session.expires_at:
        pending_retry[user.id] = (session.chat_id, session.group_prompt_msg_id)
        sessions.pop(user.id, None)
        await message.answer(f"{ce('clock')} Session expired. Send /start to restart verification.")
        return

    origin = message.forward_origin
    if not isinstance(origin, MessageOriginUser):
        await message.answer(f"{ce('warn')} Please <b>forward</b> the official message directly from <b>@SpamBot</b> (do not copy-paste).")
        return

    sender = origin.sender_user
    if not sender.is_bot or (sender.username or "").lower() != "spambot":
        await message.answer(f"{ce('ban')} Forwarded message is not from the official <b>@SpamBot</b>.")
        return

    origin_dt = origin.date if origin.date.tzinfo else origin.date.replace(tzinfo=timezone.utc)
    origin_ts = int(origin_dt.timestamp())
    age = int(datetime.now(timezone.utc).timestamp()) - origin_ts
    if age > FORWARD_MAX_AGE_SECONDS or age < -30:
        await message.answer(f"{ce('clock')} That @SpamBot message is too old. Request a fresh reply with <code>/start</code> and forward it now.")
        return

    if get_db().is_proof_used(session.chat_id, user.id, origin_ts):
        await message.answer(f"{ce('fake')} This @SpamBot message was already used. Send a fresh <code>/start</code> to @SpamBot.")
        return

    verdict = analyze_spambot_text(message.text or message.caption or "")
    if verdict == "free":
        get_db().inc_stat(session.chat_id, "total_rejected")
        get_db().log_event(session.chat_id, user.id, "Rejected (Free)", "Account not limited")
        await cleanup_group_prompt(bot, session.chat_id, user.id, session.group_prompt_msg_id)
        sessions.pop(user.id, None)
        pending_retry.pop(user.id, None)
        await message.answer(f"{ce('fake')} Verification rejected: @SpamBot reports your account has <b>no limits</b>.")
        await send_log_to_channel(bot, session.chat_id, f"{ce('fake')} Rejected {safe_name(user.full_name)} (<code>{user.id}</code>) — account is not limited.")
        return

    if verdict != "limited":
        await message.answer(f"{ce('warn')} Could not determine limit status from that message. Forward the full @SpamBot response.")
        return

    get_db().mark_proof_used(session.chat_id, user.id, origin_ts)
    cfg = get_db().get_group(session.chat_id)
    chat_id = session.chat_id
    g_msg_id = session.group_prompt_msg_id
    sessions.pop(user.id, None)
    pending_retry.pop(user.id, None)

    if cfg.mode == "auto":
        await cleanup_group_prompt(bot, chat_id, user.id, g_msg_id)
        ok, info = await promote_with_banned_title(bot, chat_id, user.id, user.full_name, approved_by=0)
        icon = ce("check_bold") if ok else ce("warn")
        await message.answer(f"{icon} {info}")
        return

    verified_proofs[(chat_id, user.id)] = VerifiedProof(
        chat_id=chat_id, user_id=user.id, full_name=user.full_name,
        username=user.username or "", age_seconds=age,
        excerpt=short_excerpt(message.text or ""), origin_ts=origin_ts, created_at=time.time(),
    )
    await cleanup_group_prompt(bot, chat_id, user.id, g_msg_id)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[[
            btn("Approve", style="success", callback_data=f"appr:{chat_id}:{user.id}", emoji_id=CE["check"]),
            btn("Reject", style="danger", callback_data=f"rejc:{chat_id}:{user.id}", emoji_id=CE["close"]),
            btn("Blacklist", style="danger", callback_data=f"blck:{chat_id}:{user.id}", emoji_id=CE["blocked"]),
        ]]
    )
    await bot.send_message(
        chat_id,
        f"{ce('shield')} <b>Verification Request</b>\n"
        f"{ce('user')} <a href=\"tg://user?id={user.id}\">{safe_name(user.full_name)}</a> (<code>{user.id}</code>)\n"
        f"{ce('clock')} Proof age: <b>{age}s</b>\n"
        f"{ce('doc')} <i>{safe_name(short_excerpt(message.text or ''))}</i>",
        reply_markup=kb,
    )
    await message.answer(f"{ce('dots')} Proof verified and sent to group admins for approval.")


@router.callback_query(F.data.startswith(("appr:", "rejc:", "blck:")))
async def on_admin_decision(callback: CallbackQuery, bot: Bot) -> None:
    parts = (callback.data or "").split(":")
    if len(parts) != 3 or not callback.message:
        await callback.answer()
        return
    action, chat_id, target_id = parts[0], int(parts[1]), int(parts[2])
    if not await is_group_admin(bot, chat_id, callback.from_user.id):
        await callback.answer("Admins only.", show_alert=True)
        return
    proof = verified_proofs.pop((chat_id, target_id), None)
    name = proof.full_name if proof else str(target_id)
    if action == "rejc":
        get_db().inc_stat(chat_id, "total_rejected")
        await callback.message.edit_text(f"{ce('close')} Request rejected for <b>{safe_name(name)}</b>.")
        await callback.answer("Rejected.")
        return
    if action == "blck":
        get_db().inc_stat(chat_id, "total_rejected")
        get_db().add_blacklist(chat_id, target_id, f"Blocked by {callback.from_user.id}")
        await callback.message.edit_text(f"{ce('blocked')} <b>{safe_name(name)}</b> blacklisted.")
        await callback.answer("Blacklisted.")
        return
    ok, info = await promote_with_banned_title(bot, chat_id, target_id, name, approved_by=callback.from_user.id)
    await callback.message.edit_text(f"{ce('check_bold') if ok else ce('warn')} {info}")
    await callback.answer("Done.")


# ---------------------------------------------------------------------------
# Group Message Monitor (Filters + Trust Auto-Unban)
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

    if not is_wl and not is_prom:
        if cfg.block_short_links and has_short_link(raw_text):
            if not await is_group_admin(bot, chat_id, user.id):
                try:
                    await message.delete()
                except TelegramAPIError:
                    pass
                get_db().record_daily_event(chat_id, "deleted")
                get_db().log_event(chat_id, user.id, "Short Link", short_excerpt(raw_text, 60))
                await message.answer(f"{ce('link')} <b>{safe_name(user.full_name)}</b>: Shortened links are blocked.")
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
            await punish_spammer(bot, message, user.id, "Repeated forwarded messages")
        else:
            await message.answer(f"{ce('warn')} Warning <b>{warns}/{MAX_LINK_WARNINGS}</b> for <b>{safe_name(user.full_name)}</b>: Forwards are restricted.")
        return

    if (cfg.anti_link and analyze_suspicious_link(raw_text)) or (cfg.block_short_links and has_short_link(raw_text)):
        await punish_spammer(bot, message, user.id, "Suspicious or shortened link")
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
            await punish_spammer(bot, message, user.id, f"Blocked word: {bad_word}")
        else:
            await message.answer(f"{ce('warn')} Warning <b>{warns}/{MAX_LINK_WARNINGS}</b> for <b>{safe_name(user.full_name)}</b>: Blocked word.")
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
            await punish_spammer(bot, message, user.id, "Repeated links or mentions")
        else:
            await message.answer(f"{ce('warn')} Warning <b>{warns}/{MAX_LINK_WARNINGS}</b> for <b>{safe_name(user.full_name)}</b>: Links are restricted.")
        return

    if cfg.anti_flood:
        now = time.monotonic()
        dq = flood_tracker[(chat_id, user.id)]
        dq.append(now)
        while dq and now - dq[0] > cfg.window_sec:
            dq.popleft()
        if len(dq) >= cfg.max_msgs:
            dq.clear()
            await punish_spammer(bot, message, user.id, "Flood / spam")
            return

    msg_count, warns = get_db().increment_msg_count(chat_id, user.id)
    if cfg.trust_target > 0 and warns == 0 and msg_count >= cfg.trust_target:
        ok = await demote_from_title(bot, chat_id, user.id, reason=f"Trust clear ({msg_count} clean msgs)")
        if ok:
            await message.answer(
                f"{ce('vip')} Congrats <b>{safe_name(user.full_name)}</b>! "
                f"You reached <b>{msg_count}</b> clean messages. The <b>{CUSTOM_TITLE}</b> title has been removed."
            )
            await send_log_to_channel(
                bot, chat_id,
                f"{ce('star')} Auto-removed title (trust): {safe_name(user.full_name)} (<code>{user.id}</code>) after {msg_count} clean messages.",
            )


# ---------------------------------------------------------------------------
# Background Tasks & Auto Profile Setup
# ---------------------------------------------------------------------------

async def expire_watcher_loop(bot: Bot) -> None:
    while True:
        try:
            await asyncio.sleep(60)
            for row in get_db().get_expired_promotions(int(time.time())):
                cid, uid = int(row["chat_id"]), int(row["user_id"])
                if await demote_from_title(bot, cid, uid, reason="Title duration expired"):
                    try:
                        await bot.send_message(uid, f"{ce('clock')} Your <b>{CUSTOM_TITLE}</b> title expired. Re-verify if your account is still limited.")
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
            if now_utc.hour == 0 and now_utc.minute < 5:
                continue
            yesterday = (now_utc - timedelta(days=1)).strftime("%Y-%m-%d")
            for row in get_db().get_groups_for_daily_report(yesterday):
                cid, log_cid = int(row["chat_id"]), int(row["log_chat_id"])
                try:
                    await bot.send_message(log_cid, format_daily_report(cid, yesterday))
                    get_db().update_group_flag(cid, "last_report_day", yesterday)
                except TelegramAPIError as err:
                    logger.warning("Daily report failed %s -> %s: %s", cid, log_cid, err)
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
            url = f"https://api.telegram.org/bot{token}/setMyProfilePhoto"
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
                async with session.post(url, data=form) as resp:
                    body = await resp.json(content_type=None)
                    if body.get("ok"):
                        logger.info("Bot profile photo updated automatically.")
                    else:
                        logger.warning("setMyProfilePhoto failed: %s", body.get("description", body))
        except Exception as err:
            logger.warning("setMyProfilePhoto error: %s", err)


async def setup_bot_commands(bot: Bot) -> None:
    try:
        await bot.set_my_commands(
            [
                BotCommand(command="start", description="Open main menu"),
                BotCommand(command="ai", description="Ask Security AI"),
                BotCommand(command="backup", description="Export group backup"),
                BotCommand(command="restore", description="Restore JSON backup"),
                BotCommand(command="help", description="List commands"),
                BotCommand(command="cancel", description="Cancel active step"),
            ],
            scope=BotCommandScopeAllPrivateChats(),
        )
        await bot.set_my_commands(
            [
                BotCommand(command="panel", description="Open admin panel"),
                BotCommand(command="addword", description="Add blocked word"),
                BotCommand(command="delword", description="Remove blocked word"),
                BotCommand(command="words", description="Show blocked words"),
                BotCommand(command="wl", description="Whitelist user"),
                BotCommand(command="unwl", description="Remove from whitelist"),
                BotCommand(command="wllist", description="List whitelisted users"),
                BotCommand(command="setlog", description="Set log channel ID"),
                BotCommand(command="report", description="Show daily report"),
                BotCommand(command="setwelcome", description="Custom welcome text"),
                BotCommand(command="backup", description="Send backup to DM"),
            ],
            scope=BotCommandScopeAllGroupChats(),
        )
    except TelegramAPIError as err:
        logger.warning("Could not register commands: %s", err)


async def main() -> None:
    global db
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token:
        raise RuntimeError("BOT_TOKEN environment variable is missing.")

    db = Database(DB_PATH)
    bot = Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(router)
    await setup_bot_profile(bot, token)
    await setup_bot_commands(bot)
    watcher = asyncio.create_task(expire_watcher_loop(bot))
    reporter = asyncio.create_task(daily_report_loop(bot))

    logger.info("Starting %s v8 (style=%s, icon=%s, custom_emoji=%s)", BOT_NAME, _SUPPORTS_BUTTON_STYLE, _SUPPORTS_BUTTON_ICON, USE_CUSTOM_EMOJI)
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        watcher.cancel()
        reporter.cancel()
        db.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
