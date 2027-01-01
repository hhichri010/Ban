# -*- coding: utf-8 -*-
"""Free Fire TCP Bot Control Panel for BanShield AI | درع التحقق.

Integrates DEV_TCP_BOT (placed inside ./ff_bot/) with Telegram inline controls:
- Start / Stop / Restart the Free Fire TCP session (asyncio background tasks)
- Live status (account name, masked/dev UID, region, clan, servers, uptime)
- Send friend request (/ffadd <uid> or interactive button)
- Remove friend (/ffdel <uid> or interactive button)
- Player info lookup (/ffinfo <uid>)
- Garena ban check (/ffban <uid>)
- Direct link to the exact same Music, Shazam & Voice Chat panel

Credentials MUST be supplied via environment variables:
  FF_UID, FF_PW, FF_REGION (default: ME)
"""

from __future__ import annotations

import asyncio
import html
import json
import logging
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Callable, Optional

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

logger = logging.getLogger("ff_panel")

ff_router = Router(name="ff_panel")

# Injected from spam_title_bot.py via configure_ff_panel(...)
_DEV_ID: int = int(os.getenv("DEV_ID", "8336708598") or "8336708598")
_FF_EXTRA_DEV_IDS: set[int] = {7928171425}
for _raw_id in os.getenv("FF_DEV_IDS", "").replace(";", ",").split(","):
    _raw_id = _raw_id.strip()
    if _raw_id.isdigit():
        _FF_EXTRA_DEV_IDS.add(int(_raw_id))
_ce_fn: Callable[[str], str] = lambda k: "•"
_ce_id_fn: Callable[[str], Optional[str]] = lambda k: None
_btn_fn: Optional[Callable[..., Any]] = None
_safe_edit_fn: Optional[Callable[..., Any]] = None
_music_text_fn: Optional[Callable[..., str]] = None
_get_lang_fn: Callable[[int], str] = lambda uid: "ar"
_bot_instance: Any = None
_bot_username: str = ""

FF_DIR = Path(__file__).resolve().parent / "ff_bot"
_UID_RE = re.compile(r"^\d{5,15}$")

_TG_EMOTES_FILE = FF_DIR / "emotes.json"
_TG_EMOTES_BY_NUM: dict[str, tuple[int, str]] = {}
_TG_EMOTES_BY_NAME: dict[str, int] = {}
try:
    if _TG_EMOTES_FILE.is_file():
        with open(_TG_EMOTES_FILE, "r", encoding="utf-8") as _ef:
            _raw_em = json.load(_ef)
        if isinstance(_raw_em, dict):
            for _k, _v in _raw_em.items():
                if isinstance(_v, dict) and str(_v.get("id", "")).isdigit():
                    _eid = int(_v["id"])
                    _ename = str(_v.get("name") or f"emote_{_k}")
                    _TG_EMOTES_BY_NUM[str(_k)] = (_eid, _ename)
                    _TG_EMOTES_BY_NAME[_ename.lower()] = _eid
except Exception as _em_err:
    logger.warning("Failed to load emotes.json: %s", _em_err)


def _resolve_tg_dnc_emote(token: str) -> tuple[int, str]:
    t = (token or "").strip().lower()
    if t in _TG_EMOTES_BY_NUM:
        return _TG_EMOTES_BY_NUM[t]
    if t.isdigit() and len(t) >= 7:
        return int(t), t
    if t in _TG_EMOTES_BY_NAME:
        return _TG_EMOTES_BY_NAME[t], t
    for _nm, _eid in _TG_EMOTES_BY_NAME.items():
        if t and t in _nm:
            return _eid, _nm
    return 0, ""

# user_id -> (action, expires_monotonic)
_pending_actions: dict[int, tuple[str, float]] = {}
_PENDING_TTL = 120.0


def configure_ff_panel(
    *,
    dev_id: int,
    ce: Callable[[str], str],
    ce_id: Callable[[str], Optional[str]],
    btn: Callable[..., Any],
    safe_edit_view: Callable[..., Any],
    build_music_commands_text: Callable[..., str],
    get_user_lang: Callable[[int], str],
    bot: Any = None,
    bot_username: str = "",
) -> None:
    global _DEV_ID, _ce_fn, _ce_id_fn, _btn_fn, _safe_edit_fn, _music_text_fn, _get_lang_fn, _bot_instance, _bot_username
    _DEV_ID = int(dev_id)
    _ce_fn = ce
    _ce_id_fn = ce_id
    _btn_fn = btn
    _safe_edit_fn = safe_edit_view
    _music_text_fn = build_music_commands_text
    _get_lang_fn = get_user_lang
    _bot_instance = bot
    _bot_username = bot_username


def _ce(key: str) -> str:
    try:
        return _ce_fn(key)
    except Exception:
        return "•"


def _ce_id(key: str) -> Optional[str]:
    try:
        return _ce_id_fn(key)
    except Exception:
        return None


def _mk_btn(
    text: str,
    *,
    style: str = "primary",
    callback_data: Optional[str] = None,
    url: Optional[str] = None,
    emoji_key: Optional[str] = None,
):
    if _btn_fn is not None:
        return _btn_fn(
            text,
            style=style,
            callback_data=None if url is not None else callback_data,
            url=url,
            emoji_id=_ce_id(emoji_key) if emoji_key else None,
        )
    from aiogram.types import InlineKeyboardButton

    if url is not None:
        return InlineKeyboardButton(text=text, url=url)
    return InlineKeyboardButton(text=text, callback_data=callback_data or "")


async def _edit_or_send(target: Message, text: str, reply_markup: Optional[InlineKeyboardMarkup] = None) -> None:
    if _safe_edit_fn is not None:
        await _safe_edit_fn(target, text, reply_markup=reply_markup)
        return
    try:
        await target.edit_text(text, reply_markup=reply_markup)
    except TelegramBadRequest:
        await target.answer(text, reply_markup=reply_markup)


def _ensure_ff_path() -> None:
    p = str(FF_DIR)
    if FF_DIR.is_dir() and p not in sys.path:
        sys.path.insert(0, p)


def _lazy_import_ff():
    """Import ff_bot core & bot_core only when actually needed."""
    _ensure_ff_path()
    import bot_core  # type: ignore
    import core  # type: ignore

    return core, bot_core


def _mask_uid(uid: str) -> str:
    s = str(uid or "").strip()
    if len(s) <= 4:
        return s or "—"
    return f"{s[:3]}{'*' * (len(s) - 5)}{s[-2:]}"


def _format_uptime(started_at: Optional[float]) -> str:
    if not started_at:
        return "—"
    sec = max(0, int(time.monotonic() - started_at))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m}m {s}s"
    if m:
        return f"{m}m {s}s"
    return f"{s}s"


# ---------------------------------------------------------------------------
# Multi-account slots (حتى 3 حسابات + حسابات إضافية من extra_accounts.json)
# ---------------------------------------------------------------------------

_EXTRA_ACCOUNTS_FILE = FF_DIR / "extra_accounts.json"


def _load_extra_accounts() -> list[dict]:
    """يقرأ حسابات إضافية من ff_bot/extra_accounts.json.

    المقبول: [{"uid":"123","pw":"pass","region":"ME"}, ...]
    أو:      [["123","pass","ME"], ...]
    """
    items: list[dict] = []
    try:
        if not _EXTRA_ACCOUNTS_FILE.is_file():
            return items
        raw = json.loads(_EXTRA_ACCOUNTS_FILE.read_text(encoding="utf-8") or "[]")
    except Exception as exc:
        logger.warning("extra_accounts.json unreadable: %s", exc)
        return items

    if isinstance(raw, dict):
        raw = [raw]
    if not isinstance(raw, list):
        return items

    for entry in raw:
        uid = pw = ""
        reg = "ME"
        if isinstance(entry, dict):
            uid = str(entry.get("uid") or entry.get("UID") or "").strip()
            pw = str(entry.get("pw") or entry.get("password") or entry.get("PW") or "").strip()
            reg = str(entry.get("region") or entry.get("REGION") or "ME").strip().upper() or "ME"
        elif isinstance(entry, (list, tuple)) and len(entry) >= 2:
            uid = str(entry[0]).strip()
            pw = str(entry[1]).strip()
            if len(entry) >= 3:
                reg = str(entry[2]).strip().upper() or "ME"
        if uid and pw:
            items.append({"uid": uid, "pw": pw, "region": reg})
    return items


def _env_account_slots() -> list[dict]:
    base_region = os.getenv("FF_REGION", "ME").strip().upper() or "ME"
    specs = [
        (1, "FF_UID", "FF_PW", "FF_REGION"),
        (2, "FF_UID2", "FF_PW2", "FF_REGION2"),
        (3, "FF_UID3", "FF_PW3", "FF_REGION3"),
    ]
    out: list[dict] = []
    for num, uid_key, pw_key, reg_key in specs:
        reg = (os.getenv(reg_key, "") or base_region).strip().upper() or base_region
        out.append({
            "slot": num,
            "uid": os.getenv(uid_key, "").strip(),
            "pw": os.getenv(pw_key, "").strip(),
            "region": reg,
        })
    return out


def _build_account_slots() -> list[dict]:
    """Slots 1..3 = env، والباقي من extra_accounts.json (بيملّي الفراغ الأول)."""
    slots = _env_account_slots()
    extras = _load_extra_accounts()
    ei = 0
    for s in slots:
        if not (s["uid"] and s["pw"]) and ei < len(extras):
            ex = extras[ei]
            ei += 1
            s["uid"], s["pw"], s["region"] = ex["uid"], ex["pw"], ex["region"]
    num = 4
    while ei < len(extras):
        ex = extras[ei]
        ei += 1
        slots.append({"slot": num, "uid": ex["uid"], "pw": ex["pw"], "region": ex["region"]})
        num += 1
    return slots


class FFBotController:
    """Manages the Free Fire TCP bot lifecycle inside the Telegram bot event loop."""

    def __init__(self) -> None:
        self.status: str = "stopped"  # stopped | connecting | online | error
        self.last_error: str = ""
        self.started_at: Optional[float] = None
        self.account_name: str = ""
        self.bot_uid: str = ""
        self.active_slot: int = 1
        self.region: str = os.getenv("FF_REGION", "ME").strip().upper() or "ME"
        self.clan_id: Optional[str] = None
        self.chat_addr: str = ""
        self.online_addr: str = ""
        self.token: str = ""
        self._runner_task: Optional[asyncio.Task] = None
        self._chat_task: Optional[asyncio.Task] = None
        self._online_task: Optional[asyncio.Task] = None
        self._watch_task: Optional[asyncio.Task] = None
        self._failing_over: bool = False
        self.banned_slots: set[int] = set()
        self._lock = asyncio.Lock()

    def all_slots(self) -> list[dict]:
        """كل الحسابات المتاحة (1..3 من env + إضافات extra_accounts.json)."""
        return _build_account_slots()

    def configured_slots(self) -> list[dict]:
        return [s for s in self.all_slots() if s["uid"] and s["pw"]]

    def slot_creds(self, slot: Optional[int] = None) -> tuple[str, str, str]:
        want = int(slot if slot is not None else self.active_slot)
        for s in self.all_slots():
            if s["slot"] == want:
                return s["uid"], s["pw"], s["region"]
        return "", "", (os.getenv("FF_REGION", "ME").strip().upper() or "ME")

    def slot_configured(self, slot: int) -> bool:
        uid, pw, _ = self.slot_creds(slot)
        return bool(uid and pw)

    def env_configured(self) -> bool:
        return self.slot_configured(self.active_slot)

    def is_running(self) -> bool:
        return self._runner_task is not None and not self._runner_task.done()

    async def start(self) -> tuple[bool, str]:
        async with self._lock:
            if self.is_running():
                return False, "بوت فري فاير يخدم أصلاً."

            uid, pw, region_pref = self.slot_creds(self.active_slot)
            if not uid or not pw:
                _alt = self.configured_slots()
                if _alt:
                    self.active_slot = _alt[0]["slot"]
                    uid, pw, region_pref = _alt[0]["uid"], _alt[0]["pw"], _alt[0]["region"]
            if not uid or not pw:
                self.status = "error"
                self.last_error = "FF_UID أو FF_PW ناقصين في متغيرات البيئة (Environment Variables)."
                return False, self.last_error

            try:
                _lazy_import_ff()
            except Exception as exc:
                self.status = "error"
                self.last_error = f"مكتبات فري فاير ناقصة: {exc}"
                logger.exception("FF lazy import failed")
                return False, self.last_error

            try:
                _, _bc = _lazy_import_ff()
                _bc._stop_requested = False
            except Exception:
                pass
            self.status = "connecting"
            self.last_error = ""
            self.online_addr = ""
            self.chat_addr = ""
            self.region = region_pref
            self.started_at = time.monotonic()
            self._runner_task = asyncio.create_task(self._run_session(uid, pw, region_pref), name="ff_tcp_runner")
            return True, "تم بدء تشغيل بوت فري فاير… جاري الاتصال بالسيرفر."

    async def _run_session(self, uid: str, pw: str, region_pref: str) -> None:
        try:
            core, bot_core = _lazy_import_ff()
            result = await core.do_login(uid, pw, region_pref)
            if not result or not result.get("token"):
                self.status = "error"
                if getattr(core, "last_login_error", "") == "rate_limited":
                    self.last_error = "⏳ سيرفر Garena يحدّ الطلبات حالياً (HTTP 429). استنّى 2 إلى 5 دقائق وجرّب مرة واحدة فقط."
                else:
                    self.last_error = "فشل تسجيل الدخول (تأكد من FF_UID / FF_PW / FF_REGION)."
                return

            self.bot_uid = str(result.get("bot_uid", ""))
            self.token = str(result.get("token", ""))
            self.region = str(result.get("region") or region_pref)
            self.account_name = str(result.get("account_name") or "Unknown")
            self.clan_id = str(result.get("clan_id")) if result.get("clan_id") else None
            oip, oport = result.get("online_ip", "0.0.0.0"), result.get("online_port", "0")
            cip, cport = result.get("chat_ip", oip), result.get("chat_port", oport)
            self.online_addr = f"{oip}:{oport}"
            self.chat_addr = f"{cip}:{cport}"

            # Mirror state onto bot_core globals expected by its helpers
            bot_core.bot_uid = self.bot_uid
            bot_core.ToKen = self.token
            bot_core.region = self.region
            bot_core.LIVE_SERVER_URL = str(result.get("server_url") or "")
            bot_core.LIVE_RELEASE_VERSION = str(result.get("release_version") or "OB56")
            bot_core._on_ff_info_bridge = _ff_datainfo_bridge
            bot_core._stop_requested = False
            # music disabled
            bot_core._on_ff_info_bridge = _ff_datainfo_bridge
            bot_core._on_ff_temp_friend = _ff_temp_friend_hook
            bot_core._on_ff_list_friends = _list_temp_friend_lines
            _ensure_expiry_watcher()

            # حماية Garena: نبدأ فترة إحماء جديدة بعد كل تسجيل دخول
            try:
                bot_core.ff_guard.on_login()
            except Exception:
                pass

            key = result["key"]
            iv = result["iv"]
            self._key = key
            self._iv = iv
            timestamp = int(result["timestamp"])

            chat_auth = bot_core.create_auth_token_chat(int(self.bot_uid), self.token, timestamp, key, iv)
            online_auth, _ = bot_core.build_ob56_online_auth(int(self.bot_uid), self.token, timestamp, key, iv)

            ready_event = asyncio.Event()
            self._chat_task = asyncio.create_task(
                bot_core.TcPChaT(
                    cip,
                    cport,
                    chat_auth,
                    key,
                    iv,
                    ready_event,
                    self.region,
                    clan_id=result.get("clan_id"),
                    clan_data=result.get("clan_data"),
                ),
                name="ff_tcp_chat",
            )

            try:
                await asyncio.wait_for(ready_event.wait(), timeout=25.0)
            except asyncio.TimeoutError:
                logger.warning("FF chat ready_event timed out; continuing to online TCP")

            self._online_task = asyncio.create_task(
                bot_core.TcPOnLine(oip, oport, key, iv, online_auth),
                name="ff_tcp_online",
            )

            self.status = "online"
            self.last_error = ""
            logger.info("FF TCP bot online: %s (%s)", self.account_name, self.region)
            self._watch_task = asyncio.create_task(self._self_ban_watch(), name="ff_self_ban_watch")
            await asyncio.gather(self._chat_task, self._online_task)

        except asyncio.CancelledError:
            logger.info("FF TCP bot cancelled cleanly")
            raise
        except Exception as exc:
            self.status = "error"
            self.last_error = str(exc)[:220]
            logger.exception("FF TCP session error")
        finally:
            for t in (self._chat_task, self._online_task):
                if t and not t.done():
                    t.cancel()
                    try:
                        await t
                    except (asyncio.CancelledError, Exception):
                        pass
            _w = self._watch_task
            if _w and _w is not asyncio.current_task() and not _w.done():
                _w.cancel()
            self._chat_task = None
            self._online_task = None
            if self.status != "error":
                self.status = "stopped"
                self.online_addr = ""
                self.chat_addr = ""
            self.started_at = None

    async def _self_ban_watch(self) -> None:
        """يفحص حساب البوت كل شوية — لو دخل البلاك ليست يبدّل لحساب تاني تلقائياً."""
        try:
            _, _bc = _lazy_import_ff()
            _g = getattr(_bc, "ff_guard", None)
            interval = float(getattr(_g, "self_check_every", 300.0) or 300.0)
        except Exception:
            interval = 300.0
        while self.status == "online":
            await asyncio.sleep(max(20.0, interval))
            if self.status != "online":
                break
            uid = self.bot_uid
            if not uid:
                continue
            try:
                _, bot_core = _lazy_import_ff()
                ok, data = await bot_core.check_banned(uid)
                if ok and isinstance(data, dict):
                    info = data.get("data") or {}
                    if int(info.get("is_banned") or 0) == 1:
                        period = info.get("period") or "?"
                        self.last_error = f"الحساب {uid} دخل البلاك ليست (بان {period} يوم) — جاري التحويل لحساب تاني."
                        await self._failover("banned")
                        return
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("self ban check failed: %s", exc)

    async def _failover(self, reason: str = "") -> None:
        """تبديل تلقائي للحساب التالي لو الحساب الحالي اتبان."""
        if self._failing_over:
            return
        self._failing_over = True
        try:
            slots = self.configured_slots()
            if len(slots) <= 1:
                self._watch_task = None
                await self.stop()
                self.status = "error"
                self.last_error = (
                    "الحساب دخل البلاك ليست ومفيش حساب بديل — ضيف FF_UID2/FF_PW2 و FF_UID3/FF_PW3 "
                    "أو املأ ff_bot/extra_accounts.json"
                )
                return
            cur = self.active_slot
            self.banned_slots.add(cur)
            nxt = next((s for s in slots if s["slot"] not in self.banned_slots), None)
            if nxt is None:
                self.banned_slots = {cur}
                nxt = next((s for s in slots if s["slot"] != cur), slots[0])
            self.active_slot = nxt["slot"]
            self._watch_task = None
            await self.stop()
            await asyncio.sleep(2.0)
            await self.start()
        except Exception as exc:
            logger.exception("failover failed: %s", exc)
        finally:
            self._failing_over = False

    async def stop(self) -> tuple[bool, str]:
        async with self._lock:
            _cur = asyncio.current_task()
            _w = self._watch_task
            if _w and _w is not _cur and not _w.done():
                _w.cancel()
                try:
                    await asyncio.wait_for(_w, timeout=1.0)
                except (asyncio.CancelledError, asyncio.TimeoutError, Exception):
                    pass
            self._watch_task = None
            try:
                _, _bc = _lazy_import_ff()
                _bc._stop_requested = True
                _rm = getattr(_bc, "_RAYHAN_MUSIC", None)
                if _rm is not None:
                    _rm.on_kicked()
                for w_name in ("online_writer", "whisper_writer"):
                    w = getattr(_bc, w_name, None)
                    if w is not None:
                        try:
                            w.close()
                        except Exception:
                            pass
                        setattr(_bc, w_name, None)
            except Exception:
                pass

            tasks = [self._chat_task, self._online_task, self._runner_task]
            active = [t for t in tasks if t and not t.done()]

            for t in active:
                t.cancel()
            for t in active:
                try:
                    await asyncio.wait_for(t, timeout=3.0)
                except (asyncio.CancelledError, asyncio.TimeoutError, Exception):
                    pass

            self._chat_task = None
            self._online_task = None
            self._runner_task = None
            self.status = "stopped"
            self.started_at = None
            self.online_addr = ""
            self.chat_addr = ""
            self.token = ""
            self.last_error = ""
            if not active:
                return False, "تم تصفير الحالة (البوت متوقف)."
            return True, "تم إيقاف بوت فري فاير بنجاح."

    async def restart(self) -> tuple[bool, str]:
        await self.stop()
        await asyncio.sleep(0.5)
        return await self.start()

    async def ensure_token(self) -> tuple[bool, str]:
        if self.token:
            return True, ""
        uid, pw, region_pref = self.slot_creds(self.active_slot)
        if not uid or not pw:
            return False, "FF_UID أو FF_PW ناقصين في متغيرات البيئة."
        try:
            core, bot_core = _lazy_import_ff()
            result = await core.do_login(uid, pw, region_pref)
            if not result or not result.get("token"):
                if getattr(core, "last_login_error", "") == "rate_limited":
                    return False, "⏳ سيرفر Garena يحدّ الطلبات حالياً (HTTP 429). استنّى 2 إلى 5 دقائق وجرّب مرة واحدة فقط."
                return False, "فشل تسجيل الدخول لـ Garena (تأكد من FF_UID / FF_PW)."
            self.bot_uid = str(result.get("bot_uid", ""))
            self.token = str(result.get("token", ""))
            self.region = str(result.get("region") or region_pref)
            self.account_name = str(result.get("account_name") or "Unknown")
            bot_core.bot_uid = self.bot_uid
            bot_core.ToKen = self.token
            bot_core.region = self.region
            bot_core.LIVE_SERVER_URL = str(result.get("server_url") or "")
            bot_core.LIVE_RELEASE_VERSION = str(result.get("release_version") or "OB56")
            bot_core._on_ff_info_bridge = _ff_datainfo_bridge
            return True, ""
        except Exception as exc:
            return False, f"خطأ أثناء جلب توكن Garena: {exc}"

    async def send_friend(self, target_uid: str) -> tuple[bool, str]:
        ok_t, err_t = await self.ensure_token()
        if not ok_t:
            return False, err_t
        try:
            _, bot_core = _lazy_import_ff()
            return await bot_core.send_friend_request(target_uid, self.token, self.region)
        except Exception as exc:
            return False, f"خطأ أثناء إرسال طلب الصداقة: {exc}"

    async def remove_friend(self, target_uid: str) -> tuple[bool, str]:
        ok_t, err_t = await self.ensure_token()
        if not ok_t:
            return False, err_t
        try:
            _, bot_core = _lazy_import_ff()
            return await bot_core.remove_friend(target_uid, self.token, self.region)
        except Exception as exc:
            return False, f"خطأ أثناء حذف الصديق: {exc}"

    async def player_info(self, target_uid: str) -> tuple[bool, str]:
        await self.ensure_token()
        try:
            _, bot_core = _lazy_import_ff()
            ok, data = await bot_core.get_player_info(target_uid)
            if not ok or not isinstance(data, dict):
                return False, f"تعذر جلب معلومات اللاعب: {data}"
            basic = data.get("basicInfo") or {}
            captain = data.get("captainBasicInfo") or {}
            clan = data.get("clanBasicInfo") or {}
            pet = data.get("petInfo") or {}
            social = data.get("socialInfo") or {}
            credit = data.get("creditScoreInfo") or {}

            nick = html.escape(str(captain.get("nickname") or basic.get("nickname") or "Unknown"))
            acc_id = html.escape(str(captain.get("accountId") or basic.get("accountId") or target_uid))
            likes = html.escape(str(captain.get("liked") or basic.get("liked") or "0"))
            level = html.escape(str(captain.get("level") or basic.get("level") or "0"))
            reg = html.escape(str(captain.get("region") or basic.get("region") or "Unknown"))
            guild = html.escape(str(clan.get("clanName") or "بدون كلان"))
            members = f"{clan.get('memberNum', 0)}/{clan.get('capacity', 0)}" if clan else "—"
            pet_name = html.escape(str(pet.get("name") or "—"))
            c_score = html.escape(str(credit.get("creditScore") or "—"))
            bio = html.escape(str(social.get("signature") or "—"))[:180]

            text = (
                f"{_ce('crown')} <b>معلومات لاعب فري فاير</b>\n"
                f"{_ce('dot_lime')} الاسم: <b>{nick}</b>\n"
                f"{_ce('dot_lime')} الآيدي: <code>{acc_id}</code>\n"
                f"{_ce('dot_lime')} الليفل: <b>{level}</b> | اللايكات: <b>{likes}</b>\n"
                f"{_ce('dot_lime')} السيرفر: <b>{reg}</b>\n"
                f"{_ce('dot_lime')} الكلان: <b>{guild}</b> ({members})\n"
                f"{_ce('dot_lime')} البت: <b>{pet_name}</b> | الكريدت: <b>{c_score}</b>\n"
                f"{_ce('dot_lime')} البايو: <i>{bio}</i>"
            )
            return True, text
        except Exception as exc:
            return False, f"خطأ أثناء جلب معلومات اللاعب: {exc}"

    async def create_squad_invite(self, target_uid: str, size: int = 5) -> tuple[bool, str]:
        """Create a 5- or 6-player squad, invite target_uid, then exit so they become captain."""
        if self.status != "online":
            return False, "البوت متوقف — شغّله الأول من /ffstart أو زر تشغيل البوت."
        if size not in (5, 6):
            size = 5
        key = getattr(self, "_key", None)
        iv = getattr(self, "_iv", None)
        if not key or not iv:
            return False, "مفاتيح الجلسة غير جاهزة — جرب /ffrestart."
        try:
            import bot_core
            ow = getattr(bot_core, "online_writer", None)
            ww = getattr(bot_core, "whisper_writer", None)
            if ow is None:
                return False, "اتصال السيرفر غير متصل — جرب /ffrestart."
            reg = self.region or "ME"
            t_uid = int(target_uid)
            captain = int(self.bot_uid) if self.bot_uid else t_uid

            pac = await bot_core.OpEnSq_new(key, iv, reg)
            await bot_core.SEndPacKeT(ww, ow, "OnLine", pac)
            await asyncio.sleep(1.2)

            c_pkt = await bot_core.cHSq_new(size, captain, key, iv, reg)
            await bot_core.SEndPacKeT(ww, ow, "OnLine", c_pkt)
            await asyncio.sleep(1.2)

            for _ in range(3):
                inv = await bot_core.SEnd_InV_new(size, t_uid, key, iv, reg)
                await bot_core.SEndPacKeT(ww, ow, "OnLine", inv)
                await asyncio.sleep(0.9)

            await asyncio.sleep(0.8)
            ex = await bot_core.ExiT(None, key, iv)
            await bot_core.SEndPacKeT(ww, ow, "OnLine", ex)
            return True, f"تم إنشاء سكواد {size} وإرسال الدعوة للآيدي {t_uid} بنجاح."
        except Exception as e:
            return False, f"خطأ أثناء إنشاء سكواد {size}: {e}"

    async def join_dance_leave(self, team_code: str, emote_id: int, target_uids: list[str]) -> tuple[bool, str]:
        """Join squad by team code, send one-shot emote to target_uids, and exit in ~<1s."""
        if self.status != "online":
            return False, "البوت متوقف — شغّله الأول من /ffstart أو زر تشغيل البوت."
        key = getattr(self, "_key", None)
        iv = getattr(self, "_iv", None)
        if not key or not iv:
            return False, "مفاتيح الجلسة غير جاهزة — جرب /ffrestart."
        clean_code = "".join(c for c in (team_code or "") if c.isdigit())
        if not clean_code:
            return False, "التيم كود لازم يكون أرقام فقط."
        uids = [int("".join(c for c in u if c.isdigit())) for u in (target_uids or []) if "".join(c for c in u if c.isdigit())]
        uids = [u for u in uids if u >= 10000][:6]
        if not uids:
            return False, "حط آيدي واحد على الأقل بعد رقم الرقصة."
        try:
            _, bot_core = _lazy_import_ff()
            ow = getattr(bot_core, "online_writer", None)
            ww = getattr(bot_core, "whisper_writer", None)
            if ow is None or ow.is_closing():
                return False, "اتصال السيرفر غير متصل — جرب /ffrestart."
            reg = self.region or "ME"

            # 1) Join squad by team code
            join_pkt = await bot_core.GenJoinSquadsPacket(clean_code, key, iv)
            if join_pkt and not ow.is_closing():
                ow.write(join_pkt)
                await ow.drain()
            await asyncio.sleep(0.85)

            # 2) Send one-shot emote to each target UID
            sent = 0
            for t_uid in uids:
                ep = await bot_core.Emote_k(int(t_uid), int(emote_id), key, iv, reg)
                if ep and not ow.is_closing():
                    ow.write(ep)
                    await ow.drain()
                    sent += 1
                if len(uids) > 1:
                    await asyncio.sleep(0.08)

            # 3) Give the server a moment to play the emote, then exit cleanly
            await asyncio.sleep(0.55)
            ex = await bot_core.ExiT(None, key, iv)
            if ex and not ow.is_closing():
                ow.write(ex)
                await ow.drain()
            print(f"[TG DNC] joined={clean_code} sent={sent}/{len(uids)} emote={emote_id} exited=True")

            return True, f"تم الدخول للسكواد <code>{clean_code}</code>، إرسال الرقصة <code>{emote_id}</code> لـ <b>{sent}/{len(uids)}</b> لاعب، والخروج فوراً."
        except Exception as e:
            return False, f"خطأ أثناء تنفيذ الرقصة بالتيم كود: {e}"

    async def check_ban(self, target_uid: str) -> tuple[bool, str]:
        try:
            _, bot_core = _lazy_import_ff()
            ok, data = await bot_core.check_banned(target_uid)
            if not ok:
                return False, f"تعذر فحص البان: {data}"
            if isinstance(data, dict):
                info = data.get("data") or {}
                is_banned = bool(info.get("is_banned"))
                period = info.get("period")
                if is_banned:
                    p_txt = f" ({period} شهر)" if period else ""
                    return True, f"{_ce('cross')} الحساب <code>{html.escape(target_uid)}</code> <b>محظور{p_txt}</b>."
                return True, f"{_ce('check')} الحساب <code>{html.escape(target_uid)}</code> <b>سليم (مش محظور)</b>."
            return True, f"نتيجة الفحص: <code>{html.escape(str(data)[:200])}</code>"
        except Exception as exc:
            return False, f"خطأ أثناء فحص البان: {exc}"


ff_ctrl = FFBotController()



# ---------------------------------------------------------------------------
# Timed Friends Store (ff_temp_friends.json) — /ffadd <uid> [1d|1h|1m|30s]
# ---------------------------------------------------------------------------
import json as _json

_TEMP_FRIENDS_FILE = Path(__file__).resolve().parent / "ff_temp_friends.json"
_DUR_RE = re.compile(r"^(\d+)\s*([dhms])$", re.I)
_expiry_task: Optional[asyncio.Task] = None


def _parse_duration(spec: str) -> Optional[tuple[int, str]]:
    """Parse '1d', '2h', '30m', '45s' -> (seconds, Arabic label)."""
    s = (spec or "").strip().lower()
    if not s:
        return None
    if s.isdigit():
        mins = int(s)
        if mins <= 0:
            return None
        return mins * 60, f"{mins} دقيقة"
    m = _DUR_RE.match(s)
    if not m:
        return None
    val = int(m.group(1))
    unit = m.group(2).lower()
    if val <= 0:
        return None
    mult = {"d": 86400, "h": 3600, "m": 60, "s": 1}[unit]
    label_map = {"d": "يوم", "h": "ساعة", "m": "دقيقة", "s": "ثانية"}
    return val * mult, f"{val} {label_map[unit]}"


def _fmt_remaining(sec: float) -> str:
    s = max(0, int(sec))
    d, rem = divmod(s, 86400)
    h, rem = divmod(rem, 3600)
    m, s2 = divmod(rem, 60)
    parts = []
    if d:
        parts.append(f"{d}d")
    if h:
        parts.append(f"{h}h")
    if m:
        parts.append(f"{m}m")
    if not parts:
        parts.append(f"{s2}s")
    return " ".join(parts)


def _load_temp_friends() -> dict[str, dict]:
    try:
        if _TEMP_FRIENDS_FILE.exists():
            data = _json.loads(_TEMP_FRIENDS_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _save_temp_friends(data: dict[str, dict]) -> None:
    try:
        _TEMP_FRIENDS_FILE.write_text(_json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception as exc:
        logger.warning("Failed to save ff_temp_friends.json: %s", exc)


def _register_temp_friend(target_uid: str, duration_spec: str) -> Optional[str]:
    parsed = _parse_duration(duration_spec)
    if not parsed:
        return None
    seconds, label = parsed
    store = _load_temp_friends()
    store[str(target_uid)] = {
        "uid": str(target_uid),
        "expires_at": time.time() + seconds,
        "duration": duration_spec.lower(),
        "label": label,
    }
    _save_temp_friends(store)
    return f"مؤقت لمدة {label} (ينحذف تلقائياً)"


def _remove_temp_friend_entry(target_uid: str) -> None:
    store = _load_temp_friends()
    if str(target_uid) in store:
        store.pop(str(target_uid), None)
        _save_temp_friends(store)


def _list_temp_friend_lines() -> list[str]:
    store = _load_temp_friends()
    now = time.time()
    out = []
    for u, info in sorted(store.items(), key=lambda kv: kv[1].get("expires_at", 0)):
        rem = info.get("expires_at", 0) - now
        if rem > 0:
            out.append(f"{u} » {_fmt_remaining(rem)}")
    return out


async def _ff_temp_friend_hook(target_uid: str, dur_str: str) -> str:
    msg = _register_temp_friend(target_uid, dur_str)
    return msg or "مدة غير صالحة (مثال: 1d / 1h / 1m)"


async def _ff_expiry_watcher() -> None:
    """Auto-remove expired timed friends from Garena and notify DEV_ID."""
    while True:
        try:
            await asyncio.sleep(30)
            store = _load_temp_friends()
            if not store:
                continue
            now = time.time()
            expired = [u for u, info in store.items() if float(info.get("expires_at", 0)) <= now]
            for u in expired:
                ok, msg = await ff_ctrl.remove_friend(u)
                store.pop(u, None)
                _save_temp_friends(store)
                if _bot_instance is not None:
                    try:
                        icon = _ce("check") if ok else _ce("cross")
                        await _bot_instance.send_message(
                            _DEV_ID,
                            f"{icon} <b>انتهت مدة الصداقة المؤقتة</b>\n"
                            f"{_ce('dot_lime')} UID: <code>{html.escape(u)}</code>\n"
                            f"{_ce('dot_lime')} النتيجة: {html.escape(msg)}",
                        )
                    except Exception:
                        pass
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.debug("FF expiry watcher error: %s", exc)


def _ensure_expiry_watcher() -> None:
    global _expiry_task
    try:
        loop = asyncio.get_running_loop()
        if _expiry_task is None or _expiry_task.done():
            _expiry_task = loop.create_task(_ff_expiry_watcher(), name="ff_friend_expiry")
    except RuntimeError:
        pass


async def stop_ff_bot() -> None:
    """Called from spam_title_bot.py shutdown hook."""
    if _expiry_task and not _expiry_task.done():
        _expiry_task.cancel()
    if ff_ctrl.is_running():
        await ff_ctrl.stop()


def _is_dev(user_id: Optional[int]) -> bool:
    return bool(user_id and (int(user_id) == _DEV_ID or int(user_id) in _FF_EXTRA_DEV_IDS))


def is_ff_dev(user_id: Optional[int]) -> bool:
    return _is_dev(user_id)


def build_ff_panel_text() -> str:
    st_map = {
        "online": (f"{_ce('check')}", "متصل • ONLINE"),
        "connecting": (f"{_ce('bolt_blue')}", "جاري الاتصال…"),
        "error": (f"{_ce('cross')}", "خطأ • ERROR"),
        "stopped": (f"{_ce('shield_silver')}", "متوقف • STOPPED"),
    }
    icon, label = st_map.get(ff_ctrl.status, ("•", ff_ctrl.status))
    cur_uid, _, _ = ff_ctrl.slot_creds(ff_ctrl.active_slot)
    s2_ok = f"{_ce('check')} جاهز" if ff_ctrl.slot_configured(2) else f"{_ce('cross')} غير مضاف"
    env_ok = f"{_ce('check')} جاهز" if ff_ctrl.env_configured() else f"{_ce('cross')} ناقص (#{ff_ctrl.active_slot})"
    acc = html.escape(ff_ctrl.account_name or "—")
    uid_disp = html.escape(ff_ctrl.bot_uid or _mask_uid(cur_uid)) if ff_ctrl.bot_uid or cur_uid else "—"
    reg = html.escape(ff_ctrl.region or "ME")
    clan = html.escape(ff_ctrl.clan_id or "—")
    up = _format_uptime(ff_ctrl.started_at)

    _slots = ff_ctrl.all_slots()
    _ready = [s for s in _slots if s["uid"] and s["pw"]]
    slots_disp = " ".join(
        f"#{s['slot']}{'✅' if (s['uid'] and s['pw']) else '❌'}" for s in _slots[:3]
    ) or "—"
    if len(_ready) > 3:
        slots_disp += f" +{len(_ready) - 3}"
    guard_disp = "—"
    try:
        _, _bc = _lazy_import_ff()
        _g = getattr(_bc, "ff_guard", None)
        if _g is not None:
            guard_disp = "شغالة 🛡️" if _g.enabled else "متوقفة"
            if getattr(_g, "strong", False):
                guard_disp += " • وضع قوي 🔥"
    except Exception:
        pass

    status_block = [
        f"╭─── ◈ <b>حالة البوت والاتصال</b> ◈ ───╮",
        f"│ {icon} الحالة: <b>{label}</b>",
        f"│ {_ce('dot_lime')} الحساب: <b>{acc}</b>",
        f"│ {_ce('dot_lime')} UID: <code>{uid_disp}</code>",
        f"│ {_ce('dot_lime')} السيرفر: <b>{reg}</b>  •  الكلان: <b>{clan}</b>",
        f"│ {_ce('dot_lime')} التشغيل: <b>{up}</b>",
        f"│ {_ce('dot_lime')} الحساب النشط: <b>#{ff_ctrl.active_slot}</b> • الحسابات: {slots_disp}",
        f"│ {_ce('shield_silver')} حماية البان: <b>{guard_disp}</b>",
        f"╰─── {_ce('dot_lime')} البيئة: {env_ok}",
    ]
    if ff_ctrl.online_addr:
        status_block.append(f"◈ <b>Game:</b> <code>{html.escape(ff_ctrl.online_addr)}</code>")
    if ff_ctrl.chat_addr:
        status_block.append(f"◈ <b>Chat:</b> <code>{html.escape(ff_ctrl.chat_addr)}</code>")
    if ff_ctrl.last_error:
        status_block.append(f"\n{_ce('cross')} <i>{html.escape(ff_ctrl.last_error)}</i>")

    lines = [
        f"{_ce('crown')} <b>╔══ ✦ ᴮᴼᵀＤＯＸ : ＷＡＥＬ , ＤＩＣＴＡＴＯＲ ✦ ══╗</b>",
        "",
        "<blockquote>" + "\n".join(status_block) + "</blockquote>",
        "",
        "<blockquote>"
        "<b>╭─── ✦ الأوامر السريعة ✦ ───╮</b>\n"
        f"◈ <code>/5 UID</code>  •  <code>/6 UID</code> — سكواد 5 و 6\n"
        f"◈ <code>/ffadd UID [1d|1h|1m]</code> — إضافة صديق\n"
        f"◈ <code>/ffdel UID</code> — حذف صديق\n"
        f"◈ <code>/ffinfo UID</code> — معلومات اللاعب\n"
        f"◈ <code>/ffban UID</code> — فحص البان\n"
        f"◈ <code>/dnc</code> — صفحة رقصات التيم كود\n◈ <code>/chars</code> — شخصيات فري فاير\n◈ <code>/ffclan ID</code> — ربط الكلان\n"
        f"◈ داخل اللعبة: <code>/info&lt;uid&gt;</code> • <code>دوكس سؤالك</code> • <code>/dox nob</code>\n"
        "<b>╰────────────────────╯</b>"
        "</blockquote>",
        "",
        f"<b>╚══ ◈ @h7_08  •  @Wael_dokx ◈ ══╝</b>",
    ]
    return "\n".join(lines)

def build_ff_panel_keyboard() -> InlineKeyboardMarkup:
    rows = [
        [
            _mk_btn("تشغيل البوت", style="success", callback_data="ff:start", emoji_key="check"),
            _mk_btn("إيقاف البوت", style="danger", callback_data="ff:stop", emoji_key="cross"),
        ],
        [
            _mk_btn("إعادة تشغيل", style="primary", callback_data="ff:restart", emoji_key="bolt_blue"),
            _mk_btn("تحديث الحالة", style="primary", callback_data="ff:status", emoji_key="sparkle"),
        ],
        [
            _mk_btn("إرسال طلب صداقة", style="success", callback_data="ff:ask_add", emoji_key="admin"),
            _mk_btn("حذف صديق", style="danger", callback_data="ff:ask_del", emoji_key="cross"),
        ],
        [
            _mk_btn("معلومات لاعب", style="primary", callback_data="ff:ask_info", emoji_key="info"),
            _mk_btn("فحص البان", style="primary", callback_data="ff:ask_ban", emoji_key="shield_silver"),
        ],
        [
            _mk_btn("الأصدقاء المؤقتين", style="primary", callback_data="ff:list", emoji_key="crown"),
            _mk_btn("أوامر سكواد 5 و 6", style="primary", callback_data="ff:cmds", emoji_key="bolt_blue"),
        ],
        [
            _mk_btn("الحسابات (3)", style="primary", callback_data="ff:accs", emoji_key="admin"),
            _mk_btn("حماية البان", style="primary", callback_data="ff:guard", emoji_key="shield_silver"),
        ],
        [
            _mk_btn("السبام القوي 🔥", style="success", callback_data="ff:strong", emoji_key="bolt_blue"),
            _mk_btn("فحص حساب البوت", style="primary", callback_data="ff:selfcheck", emoji_key="shield_silver"),
        ],
        [
            _mk_btn("صفحة الرقصات (/dnc)", style="primary", callback_data="ff:dnc", emoji_key="sparkle"),
        ],
        [
            _mk_btn("الميوزك (تيليجرام)", style="primary", callback_data="ff:music", emoji_key="sparkle"),
        ],
        [
            _mk_btn("المطور @h7_08", style="primary", url="https://t.me/h7_08", emoji_key="admin"),
            _mk_btn("المطور @Wael_dokx", style="primary", url="https://t.me/Wael_dokx", emoji_key="admin"),
        ],
        [
            _mk_btn("إغلاق اللوحة", style="danger", callback_data="ff:close", emoji_key="cross"),
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

@ff_router.message(Command("ff"))
@ff_router.message(F.text.in_({"فري فاير", "لوحة فري فاير", "تحكم فري فاير"}))
async def cmd_ff_panel(message: Message) -> None:
    if not message.from_user or not _is_dev(message.from_user.id):
        await message.answer(f"{_ce('cross')} لوحة تحكم فري فاير خاصة بالمطور فقط.")
        return
    await message.answer(build_ff_panel_text(), reply_markup=build_ff_panel_keyboard())


def _build_dnc_catalog_text() -> str:
    return (
        f"{_ce('crown')} <b>╔══ ✦ ᴅᴏx ᴇᴍᴏᴛᴇs • صفحة الرقصات ✦ ══╗</b>\n\n"
        f"<blockquote>"
        f"<b>✦ الطريقة (يدخل بالتيم كود، يرقّص، ويخرج):</b>\n"
        f"◈ <code>/dnc TEAM_CODE EMOTE UID1 [UID2 ...]</code>\n"
        f"◈ مثال: <code>/dnc 1234567 0 18991320627</code>"
        f"</blockquote>\n\n"
        f"<blockquote>"
        f"<b>✦ نادر / مميز (Rare):</b>\n"
        f"◈ <code>0</code> — Level 100  •  <code>24</code> — Dragon Fist\n"
        f"◈ <code>21</code> — Devils Move  •  <code>23</code> — Pushup\n\n"
        f"<b>✦ إيفو / أسطوري (Evo):</b>\n"
        f"◈ <code>1</code> — AK  •  <code>2</code> — SCAR  •  <code>3</code> — MP40\n"
        f"◈ <code>4</code> — Chromasonic  •  <code>5</code> — Draco\n"
        f"◈ <code>7</code> — Born Light  •  <code>8</code> — Blood Wraith\n"
        f"◈ <code>10</code> — M1887  •  <code>12</code> — Groza  •  <code>13</code> — Fireborn\n\n"
        f"<b>✦ متنوع (Fun):</b>\n"
        f"◈ <code>16</code> — Cyclone  •  <code>17</code> — P90 Surfer\n"
        f"◈ <code>19</code> — Howlers Rage  •  <code>20</code> — Real Tiger"
        f"</blockquote>\n\n"
        f"<i>✦ تلغرام فقط • حتى 6 آيديات دفعة واحدة • يقبل Emote ID مباشرة.</i>"
    )


@ff_router.message(Command("ffclan", "clan"))
async def cmd_ff_clan(message: Message) -> None:
    if not _is_dev(message.from_user.id if message.from_user else 0):
        return
    parts = (message.text or "").strip().split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip().isdigit():
        cur = ff_ctrl.clan_id or "غير محدد"
        await message.answer(
            f"<blockquote>╭─── ◈ <b>إعدادات الكلان</b> ◈ ───╮\n"
            f"◈ الكلان الحالي: <code>{cur}</code>\n"
            f"◈ لربط كلان: <code>/ffclan CLAN_ID</code>\n"
            f"◈ داخل الكلان اكتب: <code>/help</code> أو <code>/dev</code>\n"
            f"╰────────────────────────╯</blockquote>",
            parse_mode="HTML",
        )
        return
    cid = parts[1].strip()
    ff_ctrl.clan_id = cid
    join_status = "⏳ لم يُرسل طلب (جارٍ التحقق من التوكن)"
    try:
        _, bot_core = _lazy_import_ff()
        bot_core.clan_id = cid
        ok_t, err_t = await ff_ctrl.ensure_token()
        if ok_t and ff_ctrl.token:
            _, join_status = await bot_core.request_join_clan(cid, ff_ctrl.token, ff_ctrl.region or "ME")
        else:
            join_status = f"❌ {err_t}"
    except Exception as exc:
        join_status = f"❌ {exc}"
    await message.answer(
        f"<blockquote>╭─── ◈ <b>طلب الانضمام للكلان</b> ◈ ───╮\n"
        f"◈ Clan ID: <code>{cid}</code>\n"
        f"◈ النتيجة: {html.escape(str(join_status))}\n"
        f"◈ بعد قبول الطلب أرسل <code>/ffrestart</code>.\n"
        f"╰────────────────────────╯</blockquote>",
        parse_mode="HTML",
    )


@ff_router.message(Command("chars"))
async def cmd_ff_chars(message: Message) -> None:
    if not _is_dev(message.from_user.id if message.from_user else 0):
        return
    try:
        cpath = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ff_bot", "characters.json")
        with open(cpath, "r", encoding="utf-8") as _f:
            chars = json.load(_f)
    except Exception as exc:
        await message.answer(f"تعذر قراءة قائمة الشخصيات: {exc}")
        return
    parts = (message.text or "").strip().split(maxsplit=1)
    q = parts[1].strip() if len(parts) > 1 else ""
    if q and not q.isdigit():
        ql = q.lower()
        matches = [c for c in chars if ql in c["name"].lower() or ql in c["ar"].lower()]
        if not matches:
            await message.answer(f"ما لقيتش شخصية بالاسم: <code>{html.escape(q)}</code>", parse_mode="HTML")
            return
        lines = [
            f"╭─── ◈ <b>{html.escape(c['ar'])} ({html.escape(c['name'])})</b> ◈ ───╮\n"
            f"◈ النوع: <b>{'نشطة (Active)' if c['type']=='Active' else 'سلبية (Passive)'}</b>\n"
            f"◈ المهارة: {html.escape(c['skill'])}\n╰─────────────────────╯"
            for c in matches[:5]
        ]
        await message.answer("\n\n".join(lines), parse_mode="HTML")
        return
    page = int(q) if q.isdigit() else 1
    per_page = 12
    total_pages = max(1, (len(chars) + per_page - 1) // per_page)
    page = max(1, min(page, total_pages))
    slice_c = chars[(page - 1) * per_page : page * per_page]
    body = "\n".join(
        f"◈ <b>{html.escape(c['ar'])}</b> ({html.escape(c['name'])}) — <i>{'Active' if c['type']=='Active' else 'Passive'}</i>"
        for c in slice_c
    )
    text = (
        f"╭─── ◈ <b>شخصيات فري فاير ({page}/{total_pages})</b> ◈ ───╮\n"
        f"{body}\n"
        f"╰────────────────────────────────╯\n"
        f"✦ عرض صفحة: <code>/chars {min(page + 1, total_pages)}</code>\n"
        f"✦ بحث عن مهارة: <code>/chars Alok</code>"
    )
    await message.answer(f"<blockquote>{text}</blockquote>", parse_mode="HTML")


@ff_router.message(Command("dnc"))
async def cmd_ff_dnc(message: Message, command: CommandObject) -> None:
    if not message.from_user or not _is_dev(message.from_user.id):
        return
    parts = (command.args or "").strip().split()
    if len(parts) < 3 or parts[0].lower() in ("list", "rare", "evo", "fun", "help", "page"):
        await message.answer(_build_dnc_catalog_text())
        return
    team_code, emote_tok, raw_uids = parts[0], parts[1], parts[2:]
    eid, ename = _resolve_tg_dnc_emote(emote_tok)
    if not eid:
        await message.answer(
            f"{_ce('cross')} ما لقيتش رقصة بالاسم/الرقم: <code>{html.escape(emote_tok)}</code>\n"
            f"اكتب <code>/dnc</code> باش تشوف القائمة."
        )
        return
    ok, msg = await ff_ctrl.join_dance_leave(team_code, eid, raw_uids)
    icon = _ce("check") if ok else _ce("cross")
    await message.answer(f"{icon} {msg}\n{_ce('dot_lime')} الرقصة: <b>{html.escape(ename)}</b> (<code>{eid}</code>)")


@ff_router.message(Command("ffstart"))
async def cmd_ff_start(message: Message) -> None:
    if not message.from_user or not _is_dev(message.from_user.id):
        return
    _, msg = await ff_ctrl.start()
    await message.answer(f"{msg}\n\n{build_ff_panel_text()}", reply_markup=build_ff_panel_keyboard())


@ff_router.message(Command("ffstop"))
async def cmd_ff_stop(message: Message) -> None:
    if not message.from_user or not _is_dev(message.from_user.id):
        return
    _, msg = await ff_ctrl.stop()
    await message.answer(f"{msg}\n\n{build_ff_panel_text()}", reply_markup=build_ff_panel_keyboard())


@ff_router.message(Command("ffrestart"))
async def cmd_ff_restart(message: Message) -> None:
    if not message.from_user or not _is_dev(message.from_user.id):
        return
    _, msg = await ff_ctrl.restart()
    await message.answer(f"{msg}\n\n{build_ff_panel_text()}", reply_markup=build_ff_panel_keyboard())


@ff_router.message(Command("ffadd"))
async def cmd_ff_add(message: Message, command: CommandObject) -> None:
    if not message.from_user or not _is_dev(message.from_user.id):
        return
    parts = (command.args or "").strip().split()
    if not parts or not _UID_RE.match(parts[0]):
        await message.answer(f"{_ce('info')} اكتب: <code>/ffadd 123456789 [1d|1h|1m]</code>")
        return
    uid = parts[0]
    dur = parts[1] if len(parts) >= 2 else ""
    ok, msg = await ff_ctrl.send_friend(uid)
    extra = ""
    if ok and dur:
        _ensure_expiry_watcher()
        reg_msg = _register_temp_friend(uid, dur)
        extra = f"\n{_ce('dot_lime')} {reg_msg}" if reg_msg else f"\n{_ce('cross')} مدة غير صالحة (مثال: 1d / 1h / 1m)"
    icon = _ce("check") if ok else _ce("cross")
    await message.answer(f"{icon} {html.escape(msg)}{extra}")


@ff_router.message(Command("fflist", "list"))
async def cmd_ff_list(message: Message) -> None:
    if not message.from_user or not _is_dev(message.from_user.id):
        return
    lines = _list_temp_friend_lines()
    if not lines:
        await message.answer(f"{_ce('info')} لا يوجد أصدقاء مؤقتين حالياً.", reply_markup=build_ff_panel_keyboard())
        return
    txt = f"{_ce('crown')} <b>الأصدقاء المؤقتين ({len(lines)})</b>\n\n" + "\n".join(
        f"{_ce('dot_lime')} <code>{html.escape(l)}</code>" for l in lines
    )
    await message.answer(txt, reply_markup=build_ff_panel_keyboard())


@ff_router.message(Command("ffdel"))
async def cmd_ff_del(message: Message, command: CommandObject) -> None:
    if not message.from_user or not _is_dev(message.from_user.id):
        return
    uid = (command.args or "").strip()
    if not _UID_RE.match(uid):
        await message.answer(f"{_ce('info')} اكتب الآيدي صح: <code>/ffdel 123456789</code>")
        return
    ok, msg = await ff_ctrl.remove_friend(uid)
    _remove_temp_friend_entry(uid)
    icon = _ce("check") if ok else _ce("cross")
    await message.answer(f"{icon} {html.escape(msg)}")


@ff_router.message(Command("ffinfo"))
async def cmd_ff_info(message: Message, command: CommandObject) -> None:
    uid = (command.args or "").strip()
    if not _UID_RE.match(uid):
        await message.answer(f"{_ce('info')} اكتب الآيدي صح: <code>/ffinfo 123456789</code>")
        return
    _, text = await ff_ctrl.player_info(uid)
    await message.answer(text)


@ff_router.message(Command("ffban"))
async def cmd_ff_ban(message: Message, command: CommandObject) -> None:
    uid = (command.args or "").strip()
    if not _UID_RE.match(uid):
        await message.answer(f"{_ce('info')} اكتب الآيدي صح: <code>/ffban 123456789</code>")
        return
    _, text = await ff_ctrl.check_ban(uid)
    await message.answer(text)


@ff_router.message(Command("dox", ignore_case=True))
async def cmd_dox_nob(message: Message, command: CommandObject) -> None:
    arg = (command.args or "").strip().lower()
    if arg in ("nob", "noob", ""):
        txt = (
            f"{_ce('crown')} <b>YOU NOB</b>\n\n"
            f"{_ce('dot_lime')} <b>1 Year</b> — Rookie\n"
            f"{_ce('dot_lime')} <b>2 Years</b> — Soldier\n"
            f"{_ce('dot_lime')} <b>3 Years</b> — Veteran\n"
            f"{_ce('dot_lime')} <b>4 Years</b> — Heroic\n"
            f"{_ce('dot_lime')} <b>5 Years</b> — Grandmaster\n"
            f"{_ce('dot_lime')} <b>6 Years</b> — Old Legend\n"
            f"{_ce('dot_lime')} <b>7 Years</b> — Mythic OG\n"
            f"{_ce('dot_lime')} <b>8 Years</b> — OG King\n"
            f"{_ce('dot_lime')} <b>9 Years</b> — Immortal\n"
            f"{_ce('dot_lime')} <b>10 Years</b> — Free Fire Legend (10Y)"
        )
        await message.answer(txt)


@ff_router.message(Command("5"))
async def cmd_ff_squad5(message: Message, command: CommandObject) -> None:
    if not message.from_user or not _is_dev(message.from_user.id):
        return
    uid = (command.args or "").strip()
    if not _UID_RE.match(uid):
        await message.answer(f"{_ce('info')} اكتب الأمر مع الآيدي: <code>/5 123456789</code>")
        return
    status_msg = await message.answer(f"{_ce('bolt_blue')} جاري إنشاء <b>سكواد 5</b> وإرسال الدعوة لـ <code>{html.escape(uid)}</code>…")
    ok, msg = await ff_ctrl.create_squad_invite(uid, size=5)
    await status_msg.edit_text(f"{_ce('check') if ok else _ce('cross')} {html.escape(msg)}")


@ff_router.message(Command("6"))
async def cmd_ff_squad6(message: Message, command: CommandObject) -> None:
    if not message.from_user or not _is_dev(message.from_user.id):
        return
    uid = (command.args or "").strip()
    if not _UID_RE.match(uid):
        await message.answer(f"{_ce('info')} اكتب الأمر مع الآيدي: <code>/6 123456789</code>")
        return
    status_msg = await message.answer(f"{_ce('bolt_blue')} جاري إنشاء <b>سكواد 6</b> وإرسال الدعوة لـ <code>{html.escape(uid)}</code>…")
    ok, msg = await ff_ctrl.create_squad_invite(uid, size=6)
    await status_msg.edit_text(f"{_ce('check') if ok else _ce('cross')} {html.escape(msg)}")


# Only intercept bare numeric UID messages when the dev explicitly clicked an action button
@ff_router.message(F.text.regexp(r"^\d{5,15}(?:\s+\d+[dhmsDHMS]?)?$"))
async def on_pending_ff_uid(message: Message) -> None:
    user = message.from_user
    if not user or not _is_dev(user.id):
        return
    pending = _pending_actions.get(user.id)
    if not pending:
        return
    action, expires = pending
    if time.monotonic() > expires:
        _pending_actions.pop(user.id, None)
        return
    _pending_actions.pop(user.id, None)
    parts_p = (message.text or "").strip().split()
    uid = parts_p[0]
    dur_p = parts_p[1] if len(parts_p) >= 2 else ""
    if action == "add":
        ok, msg = await ff_ctrl.send_friend(uid)
        extra = ""
        if ok and dur_p:
            _ensure_expiry_watcher()
            reg_msg = _register_temp_friend(uid, dur_p)
            extra = f"\n{_ce('dot_lime')} {reg_msg}" if reg_msg else f"\n{_ce('cross')} مدة غير صالحة (مثال: 1d / 1h / 1m)"
        await message.answer(f"{_ce('check') if ok else _ce('cross')} {html.escape(msg)}{extra}", reply_markup=build_ff_panel_keyboard())
    elif action == "del":
        ok, msg = await ff_ctrl.remove_friend(uid)
        await message.answer(f"{_ce('check') if ok else _ce('cross')} {html.escape(msg)}", reply_markup=build_ff_panel_keyboard())
    elif action == "info":
        _, text = await ff_ctrl.player_info(uid)
        await message.answer(text, reply_markup=build_ff_panel_keyboard())
    elif action == "ban":
        _, text = await ff_ctrl.check_ban(uid)
        await message.answer(text, reply_markup=build_ff_panel_keyboard())
    elif action in ("sq5", "sq6"):
        sz = 5 if action == "sq5" else 6
        status_msg = await message.answer(f"{_ce('bolt_blue')} جاري إنشاء <b>سكواد {sz}</b> وإرسال الدعوة لـ <code>{html.escape(uid)}</code>…")
        ok, msg = await ff_ctrl.create_squad_invite(uid, size=sz)
        await status_msg.edit_text(f"{_ce('check') if ok else _ce('cross')} {html.escape(msg)}", reply_markup=build_ff_panel_keyboard())


# ---------------------------------------------------------------------------
# Inline Callback Controls
# ---------------------------------------------------------------------------

@ff_router.callback_query(F.data.startswith("ff:"))
async def on_ff_callback(cb: CallbackQuery) -> None:
    if not cb.from_user or not _is_dev(cb.from_user.id):
        await cb.answer("للمطور فقط.", show_alert=True)
        return
    if not cb.message:
        await cb.answer()
        return

    data = cb.data or ""
    if data == "ff:close":
        await cb.answer("تم الإغلاق")
        try:
            await cb.message.delete()
        except Exception:
            pass
        return

    if data in ("ff:panel", "ff:status"):
        await cb.answer("تم التحديث")
        await _edit_or_send(cb.message, build_ff_panel_text(), reply_markup=build_ff_panel_keyboard())
        return

    if data == "ff:accs":
        await cb.answer()
        lines = []
        for s in ff_ctrl.all_slots():
            ok_icon = "✅" if (s["uid"] and s["pw"]) else "❌"
            cur = " ← <b>النشط</b>" if s["slot"] == ff_ctrl.active_slot else ""
            banned = " 🚫" if s["slot"] in ff_ctrl.banned_slots else ""
            uid_disp = html.escape(_mask_uid(s["uid"])) if s["uid"] else "—"
            lines.append(
                f"{ok_icon} <b>#{s['slot']}</b> — <code>{uid_disp}</code> • {html.escape(s['region'] or 'ME')}{cur}{banned}"
            )
        txt = (
            f"{_ce('crown')} <b>الحسابات المتاحة ({len(ff_ctrl.configured_slots())} جاهز)</b>\n\n"
            + "\n".join(lines)
            + "\n\n<b>إزاي تضيف حساب:</b>\n"
            "◈ متغيرات البيئة: <code>FF_UID / FF_PW</code> ثم <code>FF_UID2 / FF_PW2</code> ثم <code>FF_UID3 / FF_PW3</code>\n"
            "◈ أو املأ <code>ff_bot/extra_accounts.json</code>:\n"
            "<code>[{\"uid\":\"123456789\",\"pw\":\"pass\",\"region\":\"ME\"}]</code>\n\n"
            "لو الحساب دخل البلاك ليست البوت بيبدّل لحساب تاني لوحده."
        )
        rows = []
        for s in ff_ctrl.all_slots():
            if s["uid"] and s["pw"]:
                rows.append([
                    _mk_btn(
                        f"تشغيل على الحساب #{s['slot']}",
                        style="primary" if s["slot"] == ff_ctrl.active_slot else "success",
                        callback_data=f"ff:slot:{s['slot']}",
                        emoji_key="check",
                    )
                ])
        rows.append([_mk_btn("الرجوع للوحة فري فاير", style="primary", callback_data="ff:panel", emoji_key="shield_silver")])
        rows.append([_mk_btn("إغلاق اللوحة", style="danger", callback_data="ff:close", emoji_key="cross")])
        await _edit_or_send(cb.message, txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
        return

    if data.startswith("ff:slot:"):
        try:
            num = int(data.split(":")[-1])
        except Exception:
            num = 1
        if not ff_ctrl.slot_configured(num):
            await cb.answer("الحساب ده مش مضاف.", show_alert=True)
            return
        was_running = ff_ctrl.is_running()
        ff_ctrl.active_slot = num
        ff_ctrl.banned_slots.discard(num)
        if was_running:
            await ff_ctrl.restart()
        await cb.answer(f"تم اختيار الحساب #{num}")
        await _edit_or_send(cb.message, build_ff_panel_text(), reply_markup=build_ff_panel_keyboard())
        return

    if data == "ff:guard":
        try:
            _, _bc = _lazy_import_ff()
            _g = _bc.ff_guard
            _g.enabled = not _g.enabled
            await cb.answer("حماية البان: شغالة 🛡️" if _g.enabled else "حماية البان: متوقفة")
        except Exception as exc:
            await cb.answer(f"خطأ: {exc}"[:180], show_alert=True)
            return
        await _edit_or_send(cb.message, build_ff_panel_text(), reply_markup=build_ff_panel_keyboard())
        return

    if data == "ff:strong":
        try:
            _, _bc = _lazy_import_ff()
            _g = _bc.ff_guard
            _g.strong = not _g.strong
            await cb.answer("وضع السبام القوي: شغّال 🔥" if _g.strong else "وضع السبام القوي: متوقف")
        except Exception as exc:
            await cb.answer(f"خطأ: {exc}"[:180], show_alert=True)
            return
        await _edit_or_send(cb.message, build_ff_panel_text(), reply_markup=build_ff_panel_keyboard())
        return

    if data == "ff:selfcheck":
        uid = ff_ctrl.bot_uid
        if not uid:
            await cb.answer("البوت مش داخل بحساب حالياً.", show_alert=True)
            return
        try:
            _, _bc = _lazy_import_ff()
            ok, info = await _bc.check_banned(uid)
            if ok and isinstance(info, dict):
                d = info.get("data") or {}
                banned = int(d.get("is_banned") or 0) == 1
                if banned:
                    await cb.answer(f"الحساب {uid} محظور (period={d.get('period')})", show_alert=True)
                else:
                    await cb.answer(f"الحساب {uid} سليم ✅ مش في البلاك ليست")
            else:
                await cb.answer("تعذر الفحص حالياً", show_alert=True)
        except Exception as exc:
            await cb.answer(f"خطأ: {exc}"[:180], show_alert=True)
        return

    if data == "ff:start":
        _, msg = await ff_ctrl.start()
        await cb.answer(msg[:180], show_alert=not ff_ctrl.is_running())
        await asyncio.sleep(0.3)
        await _edit_or_send(cb.message, build_ff_panel_text(), reply_markup=build_ff_panel_keyboard())
        return

    if data == "ff:stop":
        _, msg = await ff_ctrl.stop()
        await cb.answer(msg[:180])
        await _edit_or_send(cb.message, build_ff_panel_text(), reply_markup=build_ff_panel_keyboard())
        return

    if data == "ff:restart":
        await cb.answer("جاري إعادة التشغيل…")
        await ff_ctrl.restart()
        await asyncio.sleep(0.3)
        await _edit_or_send(cb.message, build_ff_panel_text(), reply_markup=build_ff_panel_keyboard())
        return

    if data == "ff:dnc":
        await cb.answer()
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [_mk_btn("الرجوع للوحة فري فاير", style="primary", callback_data="ff:panel", emoji_key="shield_silver")],
            [_mk_btn("إغلاق اللوحة", style="danger", callback_data="ff:close", emoji_key="cross")],
        ])
        await _edit_or_send(cb.message, _build_dnc_catalog_text(), reply_markup=kb)
        return

    if data == "ff:cmds":
        await cb.answer()
        cmds_text = (
            f"{_ce('crown')} <b>أوامر بوت فري فاير (سكواد 5 و 6)</b>\n\n"
            f"{_ce('dot_lime')} <code>/5</code> — وضع سكواد 5\n"
            f"{_ce('dot_lime')} <code>/6</code> — وضع سكواد 6\n"
            f"{_ce('dot_lime')} <code>/join CODE</code> — دخول سكواد بالكود\n"
            f"{_ce('dot_lime')} <code>/exit</code> — خروج من السكواد\n"
            f"{_ce('dot_lime')} <code>/info&lt;UID&gt;</code> — معلومات اللاعب كاملة\n"
            f"{_ce('dot_lime')} <code>دوكس سؤالك</code> — الذكاء الاصطناعي DOX AI\n"
            f"{_ce('dot_lime')} <code>/add UID [1d|1h|1m]</code> — إضافة صداقة مؤقتة\n"
            f"{_ce('dot_lime')} <code>/remove UID</code> — حذف صديق\n"
            f"{_ce('dot_lime')} <code>/list</code> — عرض الأصدقاء المؤقتين\n"
            f"{_ce('dot_lime')} <code>/luck</code> | <code>/love</code> | <code>/roll</code> | <code>/coin</code> | <code>/pick</code>\n"
            f"{_ce('dot_lime')} <code>/wladd</code> | <code>/wlremove</code> | <code>/wllist</code> | <code>/wlenable</code> | <code>/wldisable</code>\n"
            f"{_ce('dot_lime')} <code>/ping</code> | <code>/id</code> | <code>/status</code> | <code>/stats</code> | <code>/menu</code>\n"
            f"{_ce('dot_lime')} <code>/dev</code> — تواصل المطورين (@h7_08 | @Wael_dokx)\n"
            f"{_ce('dot_lime')} <code>/help</code> — عرض كل الأوامر داخل اللعبة"
        )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [
                _mk_btn("إرسال سكواد 5 (آيدي)", style="success", callback_data="ff:ask_sq5", emoji_key="bolt_blue"),
                _mk_btn("إرسال سكواد 6 (آيدي)", style="success", callback_data="ff:ask_sq6", emoji_key="bolt_blue"),
            ],
            [_mk_btn("الرجوع للوحة فري فاير", style="primary", callback_data="ff:panel", emoji_key="shield_silver")],
            [_mk_btn("إغلاق اللوحة", style="danger", callback_data="ff:close", emoji_key="cross")],
        ])
        await _edit_or_send(cb.message, cmds_text, reply_markup=kb)
        return

    if data in ("ff:ask_sq5", "ff:ask_sq6"):
        sz = 5 if data == "ff:ask_sq5" else 6
        act = "sq5" if sz == 5 else "sq6"
        _pending_actions[cb.from_user.id] = (act, time.monotonic() + _PENDING_TTL)
        await cb.answer("ابعث الآيدي الآن")
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [_mk_btn("إلغاء / الرجوع للوحة", style="danger", callback_data="ff:panel", emoji_key="cross")],
        ])
        await _edit_or_send(
            cb.message,
            f"{_ce('bolt_blue')} ابعثلي <b>UID اللاعب</b> باش نبني <b>سكواد {sz}</b> ونبعثله الدعوة:\n(مثال: <code>18991320627</code> أو اكتب مباشرة <code>/{sz} 18991320627</code>)",
            reply_markup=kb,
        )
        return

    if data == "ff:list":
        await cb.answer()
        lines = _list_temp_friend_lines()
        if not lines:
            l_txt = f"{_ce('info')} لا يوجد أصدقاء مؤقتين حالياً.\n\nمثال إضافة مؤقتة:\n<code>/ffadd 18991320627 1d</code>\n<code>/ffadd 18991320627 1h</code>\n<code>/ffadd 18991320627 30m</code>"
        else:
            l_txt = f"{_ce('crown')} <b>الأصدقاء المؤقتين ({len(lines)})</b>\n\n" + "\n".join(
                f"{_ce('dot_lime')} <code>{html.escape(l)}</code>" for l in lines
            )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [_mk_btn("الرجوع للوحة فري فاير", style="primary", callback_data="ff:panel", emoji_key="shield_silver")],
            [_mk_btn("إغلاق اللوحة", style="danger", callback_data="ff:close", emoji_key="cross")],
        ])
        await _edit_or_send(cb.message, l_txt, reply_markup=kb)
        return

    if data == "ff:music":
        await cb.answer()
        ul = _get_lang_fn(cb.from_user.id)
        if _music_text_fn is not None:
            m_text = _music_text_fn(lang=ul)
        else:
            m_text = (
                f"{_ce('sparkle')} <b>أوامر الموسيقى والصوتيات</b>\n\n"
                f"{_ce('dot_lime')} <code>yt &lt;اسم الأغنية&gt;</code> — تحميل MP3\n"
                f"{_ce('dot_lime')} <code>تشغيل &lt;اسم أو رابط&gt;</code> — تشغيل في المكالمة\n"
                f"{_ce('dot_lime')} <code>وقف</code> | <code>كمل</code> | <code>تخطي</code>\n"
                f"{_ce('dot_lime')} <code>shazam</code> — تعريف أغنية بالرد"
            )
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [_mk_btn("الرجوع للوحة فري فاير", style="primary", callback_data="ff:panel", emoji_key="shield_silver")],
            [_mk_btn("إغلاق اللوحة", style="danger", callback_data="ff:close", emoji_key="cross")],
        ])
        await _edit_or_send(cb.message, m_text, reply_markup=kb)
        return

    ask_map = {
        "ff:ask_add": ("add", "ابعثلي <b>UID اللاعب</b> مع وقت اختياري (مثال: <code>18991320627 1d</code> أو <code>1h</code> أو <code>1m</code>):"),
        "ff:ask_del": ("del", "ابعثلي الآن <b>UID اللاعب</b> (أرقام فقط) باش يحذفه البوت من الأصدقاء:"),
        "ff:ask_info": ("info", "ابعثلي الآن <b>UID اللاعب</b> (أرقام فقط) باش نجيبلك معلوماته:"),
        "ff:ask_ban": ("ban", "ابعثلي الآن <b>UID اللاعب</b> (أرقام فقط) باش نفحصلك البان:"),
    }
    if data in ask_map:
        action, prompt = ask_map[data]
        _pending_actions[cb.from_user.id] = (action, time.monotonic() + _PENDING_TTL)
        await cb.answer("ابعث الآيدي الآن")
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [_mk_btn("إلغاء / الرجوع للوحة", style="danger", callback_data="ff:panel", emoji_key="cross")],
        ])
        await _edit_or_send(cb.message, f"{_ce('info')} {prompt}", reply_markup=kb)
        return

    await cb.answer()


async def _ff_vk_search(query: str, limit: int = 5) -> list[dict]:
    """Query @VKmusicTopbot via Telegram assistant (vc_player.bridge_list_tracks)."""
    try:
        from vc_player import bridge_list_tracks
        titles, _ = await bridge_list_tracks(query, limit=limit, timeout=14.0)
        if titles:
            return [
                {"title": str(t)[:48], "duration": "", "url": "", "channel": "@VKmusicTopbot", "source": "vk"}
                for t in titles[:limit]
            ]
    except Exception as exc:
        logger.debug("FF VK bridge_list_tracks skipped: %s", exc)
    return []


async def _ff_vk_send_selected(sender_uid: str, item: dict) -> None:
    """When a player picks 1-5 in Free Fire chat, fetch via @VKmusicTopbot & send MP3 to DEV_ID on Telegram."""
    if _bot_instance is None:
        return
    title = str(item.get("title") or "").strip()
    url = str(item.get("url") or "").strip()
    try:
        from vc_player import bridge_fetch_file_id
        uname = _bot_username
        if not uname:
            try:
                me = await _bot_instance.get_me()
                uname = me.username or ""
            except Exception:
                uname = ""
        if title and uname:
            fid, dur, t_out, perf, _ = await bridge_fetch_file_id(title, uname, timeout=22.0)
            if fid:
                cap = (
                    f"{_ce('sparkle')} <b>طلب من شات فري فاير</b>\n"
                    f"{_ce('dot_lime')} <b>{html.escape(t_out or title)}</b>"
                )
                if perf:
                    cap += f"\n{_ce('dot_lime')} {html.escape(perf)}"
                cap += f"\n{_ce('dot_lime')} UID: <code>{html.escape(str(sender_uid))}</code>"
                await _bot_instance.send_audio(_DEV_ID, fid, caption=cap)
                return
    except Exception as exc:
        logger.debug("FF VK bridge_fetch_file_id error: %s", exc)
    try:
        msg = (
            f"{_ce('sparkle')} <b>اختيار أغنية من شات فري فاير</b>\n"
            f"{_ce('dot_lime')} <b>{html.escape(title)}</b>"
        )
        if url:
            msg += f"\n{_ce('dot_lime')} {html.escape(url)}"
        msg += f"\n{_ce('dot_lime')} UID: <code>{html.escape(str(sender_uid))}</code>"
        await _bot_instance.send_message(_DEV_ID, msg)
    except Exception:
        pass


async def _ff_datainfo_bridge(uid: str) -> str:
    """Fetch player info from @FfDataInfo_bot via the Telegram assistant userbot."""
    uid_clean = "".join(ch for ch in str(uid or "") if ch.isdigit())
    if not uid_clean:
        return ""
    try:
        import vc_player
        text, err = await vc_player.bridge_text_bot("FfDataInfo_bot", f"/info{uid_clean}", timeout=22.0)
        if text:
            logger.info("[INFO_BRIDGE] uid=%s len=%d", uid_clean, len(text))
            return text
        logger.warning("[INFO_BRIDGE] uid=%s empty (%s)", uid_clean, err)
    except Exception as e:
        logger.warning("[INFO_BRIDGE] uid=%s error: %s", uid_clean, e)
    return ""
