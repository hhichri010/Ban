"""dev_commands.py — Standalone 60+ Developer Command Suite for BanShield AI (v137).

All commands are slashless Arabic, decorated with verified Telegram custom emojis
via ce()/ce_id() injected from spam_title_bot.py, and persisted to dev_state.json.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from io import BytesIO
from typing import Any

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BufferedInputFile, CallbackQuery, ChatPermissions, InlineKeyboardMarkup, Message

dev_router = Router(name="dev_commands")

_ctx: dict[str, Any] = {}
_STATE_FILE = os.getenv("DEV_STATE_FILE", "dev_state.json")
_START_TS = time.time()

# Persistent in-memory state synced to _STATE_FILE
STATE: dict[str, Any] = {
    "global_replies": {},       # trigger_norm -> reply_text
    "group_replies": {},        # str(chat_id) -> {trigger_norm: reply_text}
    "global_bans": [],          # list[int]
    "global_mutes": [],         # list[int]
    "blocked_words": [],        # list[str]
    "secondary_devs": [],       # list[int]
    "disabled_groups": [],      # list[int]
    "tracked_groups": [],       # list[int]
    "tracked_users": [],        # list[int]
    "global_fun_ranks": {},     # str(user_id) -> [rank, full_name]
    "global_replies_on": True,
    "group_replies_on": True,
    "maintenance": False,
    "contact_mode": False,
    "bot_name_override": "",
    "channel_url": "",
    "dev_bio": "",
}

_DIV = "━━━━━━━━━━━━━━"


def configure_dev_commands(**kwargs: Any) -> None:
    _ctx.update(kwargs)
    _load_state()


def _load_state() -> None:
    try:
        if os.path.exists(_STATE_FILE):
            with open(_STATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                for k in STATE:
                    if k in data:
                        STATE[k] = data[k]
    except Exception:
        pass


def _save_state() -> None:
    try:
        with open(_STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(STATE, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _ce(key: str) -> str:
    fn = _ctx.get("ce")
    return fn(key) if callable(fn) else "•"


def _ce_id(key: str) -> str | None:
    fn = _ctx.get("ce_id")
    return fn(key) if callable(fn) else None


def _sn(text: str) -> str:
    fn = _ctx.get("safe_name")
    return fn(text) if callable(fn) else str(text)


def _norm(text: str) -> str:
    t = " ".join((text or "").strip().split())
    return t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")


def get_primary_dev_id() -> int:
    return int(_ctx.get("DEV_ID", 8336708598))


def is_primary_dev(user_id: int) -> bool:
    return user_id == get_primary_dev_id()


def is_any_dev(user_id: int) -> bool:
    return user_id == get_primary_dev_id() or user_id in STATE["secondary_devs"]


def get_effective_bot_name() -> str:
    return STATE["bot_name_override"] or _ctx.get("BOT_NAME", "BanShield AI | درع التحقق")


def get_channel_url() -> str:
    return STATE["channel_url"] or ""


def track_chat_and_user(message: Message) -> None:
    changed = False
    cid = message.chat.id
    if message.chat.type in (ChatType.GROUP, ChatType.SUPERGROUP):
        if cid not in STATE["tracked_groups"]:
            STATE["tracked_groups"].append(cid)
            changed = True
    elif message.chat.type == ChatType.PRIVATE and message.from_user:
        uid = message.from_user.id
        if uid not in STATE["tracked_users"]:
            STATE["tracked_users"].append(uid)
            changed = True
    if changed:
        _save_state()


def _dev_uptime_str() -> str:
    secs = int(time.time() - _START_TS)
    h, rem = divmod(secs, 3600)
    m, s = divmod(rem, 60)
    return f"{h}س {m}د {s}ث"


def _dev_menu_text(page: int) -> str:
    hdr = f"<blockquote>{_ce('dev_coder')} <b>لوحة أوامر المطوّر الشاملة (60+ أمر)</b></blockquote>\n"
    if page == 1:
        return (
            hdr
            + f"{_ce('crown_gold')} <b>1/4 — الردود العامة والخاصة :</b>\n{_DIV}\n"
            + "• <code>اضف رد عام</code> كلمة | الرد\n"
            + "• <code>حذف رد عام</code> كلمة\n"
            + "• <code>الردود العامه</code> / <code>مسح الردود العامه</code>\n"
            + "• <code>تفعيل الردود العامه</code> / <code>تعطيل الردود العامه</code>\n"
            + "• <code>اضف رد</code> كلمة | الرد (للمجموعة)\n"
            + "• <code>حذف رد</code> كلمة\n"
            + "• <code>الردود</code> / <code>مسح الردود</code>\n"
            + "• <code>تفعيل الردود</code> / <code>تعطيل الردود</code>"
        )
    if page == 2:
        return (
            hdr
            + f"{_ce('group_pill')} <b>2/4 — إدارة المجموعات والإذاعة :</b>\n{_DIV}\n"
            + "• <code>غادر</code> / <code>غادر</code> + ايدي\n"
            + "• <code>تفعيل</code> / <code>تعطيل</code> (المجموعة)\n"
            + "• <code>عدد المجموعات</code> / <code>المجموعات</code>\n"
            + "• <code>المجموعات المعطله</code> / <code>الغاء تعطيل</code> + ايدي\n"
            + "• <code>جلب رابط</code> + ايدي / <code>معلومات مجموعه</code> + ايدي\n"
            + "• <code>مسح مجموعه</code> + ايدي\n"
            + "• <code>اذاعه</code> (بالرد) / <code>اذاعه بالتثبيت</code> (بالرد)\n"
            + "• <code>اذاعه توجيه</code> (بالرد) / <code>اذاعه خاص</code> (بالرد)\n"
            + "• <code>اعلان</code> + نص / <code>ثبت</code> / <code>الغاء التثبيت</code> / <code>مسح التثبيتات</code>"
        )
    if page == 3:
        return (
            hdr
            + f"{_ce('ban_red')} <b>3/4 — الحظر والكتم العام والرتب :</b>\n{_DIV}\n"
            + "• <code>حظر عام</code> / <code>الغاء حظر عام</code> (بالرد أو آيدي)\n"
            + "• <code>المحظورين عام</code> / <code>مسح المحظورين عام</code>\n"
            + "• <code>كتم عام</code> / <code>الغاء كتم عام</code> (بالرد أو آيدي)\n"
            + "• <code>المكتومين عام</code> / <code>مسح المكتومين عام</code>\n"
            + "• <code>رفع عام</code> + لقب (بالرد) / <code>تنزيل عام</code>\n"
            + "• <code>رتب التسليه عام</code> / <code>مسح رتب التسليه عام</code>\n"
            + "• <code>اضف كلمه ممنوعه</code> + كلمة\n"
            + "• <code>حذف كلمه ممنوعه</code> + كلمة\n"
            + "• <code>الكلمات الممنوعه</code> / <code>مسح الكلمات الممنوعه</code>"
        )
    return (
        hdr
        + f"{_ce('gears_blue')} <b>4/4 — المطورين والنظام والتشخيص :</b>\n{_DIV}\n"
        + "• <code>رفع مطور</code> / <code>تنزيل مطور</code> (المطوّر الأساسي)\n"
        + "• <code>المطورين</code> / <code>مسح المطورين</code>\n"
        + "• <code>ضع اسم البوت</code> + الاسم\n"
        + "• <code>ضع يوزر القناه</code> + الرابط/اليوزر\n"
        + "• <code>ضع كليشه المطور</code> + النص / <code>مسح كليشه المطور</code>\n"
        + "• <code>حاله الحمايه</code> / <code>احصائيات</code> / <code>تفريغ الكاش</code>\n"
        + "• <code>فحص البوت</code> / <code>بنج</code>\n"
        + "• <code>وضع الصيانه</code> / <code>ايقاف الصيانه</code>\n"
        + "• <code>تفعيل التواصل</code> / <code>تعطيل التواصل</code>\n"
        + "• <code>تحديث الاعدادات</code> / <code>نسخه احتياطيه</code>"
    )


def _dev_menu_kb(page: int = 1) -> InlineKeyboardMarkup:
    btn = _ctx["btn"]
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            btn("1" if page != 1 else "(1)", style="primary" if page != 1 else "danger", callback_data="devm:1"),
            btn("2" if page != 2 else "(2)", style="primary" if page != 2 else "danger", callback_data="devm:2"),
            btn("3" if page != 3 else "(3)", style="primary" if page != 3 else "danger", callback_data="devm:3"),
            btn("4" if page != 4 else "(4)", style="primary" if page != 4 else "danger", callback_data="devm:4"),
        ],
        [
            btn("إغلاق اللوحة", style="danger", callback_data="devm:close", emoji_id=_ce_id("close_circle_red")),
        ],
    ])


@dev_router.callback_query(F.data.startswith("devm:"))
async def cb_dev_menu(cb: CallbackQuery) -> None:
    if not cb.from_user or not is_any_dev(cb.from_user.id):
        await cb.answer("للمطوّر فقط.", show_alert=True)
        return
    act = (cb.data or "").split(":", 1)[1]
    if act == "close":
        try:
            await cb.message.delete()
        except TelegramAPIError:
            pass
        await cb.answer()
        return
    pg = int(act) if act.isdigit() else 1
    try:
        await cb.message.edit_text(_dev_menu_text(pg), parse_mode="HTML", reply_markup=_dev_menu_kb(pg))
    except TelegramAPIError:
        pass
    await cb.answer()


def _extract_target_id(message: Message, arg: str) -> int | None:
    if message.reply_to_message and message.reply_to_message.from_user:
        return message.reply_to_message.from_user.id
    arg = arg.strip()
    if arg.lstrip("-").isdigit():
        return int(arg)
    return None


async def handle_dev_passive_checks(message: Message, bot: Bot) -> bool:
    """Runs fast global ban/mute, blocked words, and auto-reply checks. Returns True if message consumed/deleted."""
    track_chat_and_user(message)
    user = message.from_user
    if not user:
        return False
    uid = user.id
    cid = message.chat.id
    is_group = message.chat.type in (ChatType.GROUP, ChatType.SUPERGROUP)

    if STATE["maintenance"] and not is_any_dev(uid):
        return False

    # Enforce Global Ban / Mute in groups (never on devs)
    if is_group and not is_any_dev(uid):
        if uid in STATE["global_bans"]:
            try:
                await message.delete()
            except TelegramAPIError:
                pass
            try:
                await bot.ban_chat_member(cid, uid)
            except TelegramAPIError:
                pass
            return True
        if uid in STATE["global_mutes"]:
            try:
                await message.delete()
            except TelegramAPIError:
                pass
            return True

    raw_text = (message.text or message.caption or "").strip()
    if not raw_text:
        return False
    norm_t = _norm(raw_text)

    # Global blocked words
    if is_group and STATE["blocked_words"] and not is_any_dev(uid):
        for w in STATE["blocked_words"]:
            if w and w in norm_t:
                try:
                    await message.delete()
                except TelegramAPIError:
                    pass
                return True

    # Auto-replies (only trigger exact match for clean UX)
    if is_group and cid not in STATE["disabled_groups"]:
        if STATE["group_replies_on"]:
            gr = STATE["group_replies"].get(str(cid), {})
            if norm_t in gr:
                try:
                    await message.answer(gr[norm_t], parse_mode="HTML")
                    return True
                except TelegramAPIError:
                    pass
        if STATE["global_replies_on"] and norm_t in STATE["global_replies"]:
            try:
                await message.answer(STATE["global_replies"][norm_t], parse_mode="HTML")
                return True
            except TelegramAPIError:
                pass

    return False


async def handle_dev_command(message: Message, bot: Bot, raw_text: str) -> bool:
    """Handles all 60+ slashless Arabic developer commands. Returns True if handled."""
    user = message.from_user
    if not user:
        return False
    uid = user.id
    cid = message.chat.id
    t = " ".join(raw_text.strip().split())
    norm = _norm(t)
    sa = _ctx["safe_answer"]

    # Public dev card command
    if norm == "المطور":
        bio = STATE["dev_bio"] or "مطوّر ومبرمج بوت الحماية والذكاء الاصطناعي."
        await sa(
            message,
            f"<blockquote>{_ce('crown_gold')} <b>بطاقة المطوّر</b></blockquote>\n"
            f"{_ce('dev_coder')} المعرّف ⇜ <code>{get_primary_dev_id()}</code>\n"
            f"{_ce('info')} النبذة ⇜ {_sn(bio)}",
        )
        return True

    # Only devs beyond this point
    if not is_any_dev(uid):
        return False

    # Open Dev Command Dashboard
    if norm in ("اوامر المطور", "اوامر dev", "لوحه المطور"):
        await message.answer(_dev_menu_text(1), parse_mode="HTML", reply_markup=_dev_menu_kb(1))
        return True

    # --- Category 1: Global & Group Auto-Replies ---
    if norm.startswith("اضف رد عام "):
        body = t.split(" ", 3)[3] if len(t.split(" ", 3)) >= 4 else ""
        if "|" not in body:
            await sa(message, f"{_ce('warn_yellow')} الصيغة: <code>اضف رد عام الكلمة | الرد</code>")
            return True
        k, v = body.split("|", 1)
        kn = _norm(k)
        if kn and v.strip():
            STATE["global_replies"][kn] = v.strip()[:1500]
            _save_state()
            await sa(message, f"{_ce('check_circle_green')} تم إضافة رد عام للكلمة: <b>{_sn(k.strip())}</b>")
        return True

    if norm.startswith("حذف رد عام "):
        kn = _norm(t.split(" ", 3)[3] if len(t.split(" ", 3)) >= 4 else "")
        if kn in STATE["global_replies"]:
            del STATE["global_replies"][kn]
            _save_state()
            await sa(message, f"{_ce('trash_bin')} تم حذف الرد العام.")
        else:
            await sa(message, f"{_ce('info')} لا يوجد رد عام بهذه الكلمة.")
        return True

    if norm == "مسح الردود العامه":
        n = len(STATE["global_replies"])
        STATE["global_replies"].clear()
        _save_state()
        await sa(message, f"{_ce('trash_bin')} تم مسح جميع الردود العامة (<code>{n}</code>).")
        return True

    if norm == "الردود العامه":
        gr = STATE["global_replies"]
        if not gr:
            await sa(message, f"{_ce('info')} لا توجد ردود عامة حالياً.")
        else:
            lines = [f"{_ce('dot_lime')} <code>{_sn(k)}</code>" for k in list(gr.keys())[:40]]
            await sa(message, f"<blockquote>{_ce('doc')} <b>الردود العامة ({len(gr)})</b></blockquote>\n" + "\n".join(lines))
        return True

    if norm in ("تفعيل الردود العامه", "تعطيل الردود العامه"):
        STATE["global_replies_on"] = norm.startswith("تفعيل")
        _save_state()
        await sa(message, f"{_ce('check_circle_green' if STATE['global_replies_on'] else 'off_red')} تم {'تفعيل' if STATE['global_replies_on'] else 'تعطيل'} الردود العامة.")
        return True

    if norm.startswith("اضف رد ") and not norm.startswith("اضف رد عام"):
        body = t.split(" ", 2)[2] if len(t.split(" ", 2)) >= 3 else ""
        if "|" not in body:
            await sa(message, f"{_ce('warn_yellow')} الصيغة: <code>اضف رد الكلمة | الرد</code>")
            return True
        k, v = body.split("|", 1)
        kn = _norm(k)
        if kn and v.strip():
            STATE["group_replies"].setdefault(str(cid), {})[kn] = v.strip()[:1500]
            _save_state()
            await sa(message, f"{_ce('check_circle_green')} تم إضافة رد للمجموعة: <b>{_sn(k.strip())}</b>")
        return True

    if norm.startswith("حذف رد ") and not norm.startswith("حذف رد عام"):
        kn = _norm(t.split(" ", 2)[2] if len(t.split(" ", 2)) >= 3 else "")
        gd = STATE["group_replies"].get(str(cid), {})
        if kn in gd:
            del gd[kn]
            _save_state()
            await sa(message, f"{_ce('trash_bin')} تم حذف الرد.")
        else:
            await sa(message, f"{_ce('info')} لا يوجد رد بهذه الكلمة.")
        return True

    if norm == "مسح الردود":
        n = len(STATE["group_replies"].pop(str(cid), {}))
        _save_state()
        await sa(message, f"{_ce('trash_bin')} تم مسح ردود المجموعة (<code>{n}</code>).")
        return True

    if norm == "الردود":
        gd = STATE["group_replies"].get(str(cid), {})
        if not gd:
            await sa(message, f"{_ce('info')} لا توجد ردود مضافة في هذه المجموعة.")
        else:
            lines = [f"{_ce('dot_lime')} <code>{_sn(k)}</code>" for k in list(gd.keys())[:40]]
            await sa(message, f"<blockquote>{_ce('doc')} <b>ردود المجموعة ({len(gd)})</b></blockquote>\n" + "\n".join(lines))
        return True

    if norm in ("تفعيل الردود", "تعطيل الردود"):
        STATE["group_replies_on"] = norm.startswith("تفعيل")
        _save_state()
        await sa(message, f"{_ce('check_circle_green' if STATE['group_replies_on'] else 'off_red')} تم {'تفعيل' if STATE['group_replies_on'] else 'تعطيل'} الردود.")
        return True

    # --- Category 2: Group Control & Leaving ---
    if norm == "غادر":
        await sa(message, f"{_ce('wave')} تم تنفيذ أمر المغادرة. إلى اللقاء.")
        try:
            await bot.leave_chat(cid)
        except TelegramAPIError:
            pass
        return True

    if norm.startswith("غادر "):
        target_cid = norm.split(" ", 1)[1].strip()
        if target_cid.lstrip("-").isdigit():
            tcid = int(target_cid)
            try:
                await bot.leave_chat(tcid)
                if tcid in STATE["tracked_groups"]:
                    STATE["tracked_groups"].remove(tcid)
                    _save_state()
                await sa(message, f"{_ce('check_circle_green')} غادرت المجموعة <code>{tcid}</code> بنجاح.")
            except TelegramAPIError as err:
                await sa(message, f"{_ce('warn_yellow')} تعذرت المغادرة: {_sn(err.message[:70])}")
            return True

    if norm == "تفعيل":
        if cid in STATE["disabled_groups"]:
            STATE["disabled_groups"].remove(cid)
        if cid not in STATE["tracked_groups"]:
            STATE["tracked_groups"].append(cid)
        _save_state()
        await sa(message, f"{_ce('check_circle_green')} تم تفعيل البوت في هذه المجموعة.")
        return True

    if norm == "تعطيل":
        if cid not in STATE["disabled_groups"]:
            STATE["disabled_groups"].append(cid)
            _save_state()
        await sa(message, f"{_ce('off_red')} تم تعطيل ردود البوت في هذه المجموعة مؤقتاً.")
        return True

    if norm in ("عدد المجموعات", "المجموعات"):
        grps = STATE["tracked_groups"]
        lines = [f"{_ce('group_pill')} <code>{g}</code>" for g in grps[:30]]
        await sa(
            message,
            f"<blockquote>{_ce('stats')} <b>المجموعات المسجّلة ({len(grps)})</b></blockquote>\n"
            + ("\n".join(lines) if lines else "لا توجد مجموعات مسجّلة بعد."),
        )
        return True

    if norm == "المجموعات المعطله":
        dg = STATE["disabled_groups"]
        await sa(
            message,
            f"<blockquote>{_ce('off_red')} <b>المجموعات المعطّلة ({len(dg)})</b></blockquote>\n"
            + ("\n".join(f"• <code>{g}</code>" for g in dg[:30]) if dg else "لا يوجد."),
        )
        return True

    if norm.startswith("الغاء تعطيل "):
        arg = norm.split(" ", 2)[2].strip()
        if arg.lstrip("-").isdigit() and int(arg) in STATE["disabled_groups"]:
            STATE["disabled_groups"].remove(int(arg))
            _save_state()
            await sa(message, f"{_ce('check_circle_green')} تم إلغاء تعطيل <code>{arg}</code>.")
        else:
            await sa(message, f"{_ce('info')} المجموعة غير معطّلة.")
        return True

    if norm.startswith("مسح مجموعه "):
        arg = norm.split(" ", 2)[2].strip()
        if arg.lstrip("-").isdigit():
            tcid = int(arg)
            if tcid in STATE["tracked_groups"]:
                STATE["tracked_groups"].remove(tcid)
            if tcid in STATE["disabled_groups"]:
                STATE["disabled_groups"].remove(tcid)
            _save_state()
            await sa(message, f"{_ce('trash_bin')} تم حذف <code>{tcid}</code> من السجل.")
        return True

    if norm.startswith("جلب رابط "):
        arg = norm.split(" ", 2)[2].strip()
        if arg.lstrip("-").isdigit():
            try:
                lnk = await bot.export_chat_invite_link(int(arg))
                await sa(message, f"{_ce('link_gold')} الرابط:\n{lnk}")
            except TelegramAPIError as err:
                await sa(message, f"{_ce('warn_yellow')} تعذّر جلب الرابط: {_sn(err.message[:70])}")
            return True

    if norm.startswith("معلومات مجموعه "):
        arg = norm.split(" ", 2)[2].strip()
        if arg.lstrip("-").isdigit():
            try:
                ch = await bot.get_chat(int(arg))
                cnt = await bot.get_chat_member_count(int(arg))
                await sa(
                    message,
                    f"<blockquote>{_ce('group_pill')} <b>{_sn(ch.title or arg)}</b></blockquote>\n"
                    f"{_ce('dot_lime')} الآيدي ⇜ <code>{ch.id}</code>\n"
                    f"{_ce('dot_lime')} الأعضاء ⇜ <code>{cnt}</code>",
                )
            except TelegramAPIError as err:
                await sa(message, f"{_ce('warn_yellow')} تعذّر جلب المعلومات: {_sn(err.message[:70])}")
            return True

    # --- Category 3: Broadcast & Pinning ---
    if norm in ("اذاعه", "اذاعه بالتثبيت", "اذاعه توجيه", "اذاعه خاص") and message.reply_to_message:
        src_msg = message.reply_to_message
        targets = STATE["tracked_users"] if norm == "اذاعه خاص" else STATE["tracked_groups"]
        if not targets:
            await sa(message, f"{_ce('info')} لا توجد وجهات مسجّلة للإذاعة بعد.")
            return True
        ok = 0
        fail = 0
        status_msg = await sa(message, f"{_ce('loading_blue')} جاري الإذاعة إلى <code>{len(targets)}</code> وجهة...")
        for tcid in list(targets):
            try:
                if norm == "اذاعه توجيه":
                    await bot.forward_message(tcid, cid, src_msg.message_id)
                else:
                    sent = await bot.copy_message(tcid, cid, src_msg.message_id)
                    if norm == "اذاعه بالتثبيت":
                        try:
                            await bot.pin_chat_message(tcid, sent.message_id, disable_notification=True)
                        except TelegramAPIError:
                            pass
                ok += 1
                await asyncio.sleep(0.08)
            except TelegramAPIError:
                fail += 1
        res = f"{_ce('check_circle_green')} اكتملت الإذاعة ⇜ نجح: <code>{ok}</code> | فشل: <code>{fail}</code>"
        if status_msg:
            try:
                await status_msg.edit_text(res, parse_mode="HTML")
                return True
            except TelegramAPIError:
                pass
        await sa(message, res)
        return True

    if norm.startswith("اعلان "):
        body = t.split(" ", 1)[1].strip()
        await sa(message, f"<blockquote>{_ce('channel_pill')} <b>إعلان مهم</b></blockquote>\n{body}")
        return True

    if norm == "ثبت" and message.reply_to_message:
        try:
            await bot.pin_chat_message(cid, message.reply_to_message.message_id, disable_notification=True)
            await sa(message, f"{_ce('pin_neon')} تم تثبيت الرسالة.")
        except TelegramAPIError:
            await sa(message, f"{_ce('warn_yellow')} تعذّر التثبيت.")
        return True

    if norm == "الغاء التثبيت" and message.reply_to_message:
        try:
            await bot.unpin_chat_message(cid, message.reply_to_message.message_id)
            await sa(message, f"{_ce('check_circle_green')} تم إلغاء التثبيت.")
        except TelegramAPIError:
            await sa(message, f"{_ce('warn_yellow')} تعذّر إلغاء التثبيت.")
        return True

    if norm == "مسح التثبيتات":
        try:
            await bot.unpin_all_chat_messages(cid)
            await sa(message, f"{_ce('trash_bin')} تم مسح جميع التثبيتات.")
        except TelegramAPIError:
            await sa(message, f"{_ce('warn_yellow')} تعذّر مسح التثبيتات.")
        return True

    # --- Category 4: Global Ban / Mute / Blocked Words / Global Ranks ---
    if norm == "حظر عام" or norm.startswith("حظر عام "):
        tid = _extract_target_id(message, norm.replace("حظر عام", "", 1))
        if tid and not is_any_dev(tid):
            if tid not in STATE["global_bans"]:
                STATE["global_bans"].append(tid)
                _save_state()
            try:
                await bot.ban_chat_member(cid, tid)
            except TelegramAPIError:
                pass
            await sa(message, f"{_ce('ban_red')} تم حظر <code>{tid}</code> <b>عام</b>.")
            return True

    if norm == "الغاء حظر عام" or norm.startswith("الغاء حظر عام "):
        tid = _extract_target_id(message, norm.replace("الغاء حظر عام", "", 1))
        if tid and tid in STATE["global_bans"]:
            STATE["global_bans"].remove(tid)
            _save_state()
            await sa(message, f"{_ce('check_circle_green')} تم إلغاء الحظر العام عن <code>{tid}</code>.")
            return True

    if norm == "المحظورين عام":
        gb = STATE["global_bans"]
        await sa(message, f"<blockquote>{_ce('ban_red')} <b>المحظورين عام ({len(gb)})</b></blockquote>\n" + ("\n".join(f"• <code>{u}</code>" for u in gb[:40]) if gb else "لا يوجد."))
        return True

    if norm == "مسح المحظورين عام":
        n = len(STATE["global_bans"])
        STATE["global_bans"].clear()
        _save_state()
        await sa(message, f"{_ce('trash_bin')} تم مسح المحظورين عام (<code>{n}</code>).")
        return True

    if norm == "كتم عام" or norm.startswith("كتم عام "):
        tid = _extract_target_id(message, norm.replace("كتم عام", "", 1))
        if tid and not is_any_dev(tid):
            if tid not in STATE["global_mutes"]:
                STATE["global_mutes"].append(tid)
                _save_state()
            await sa(message, f"{_ce('stop_hand')} تم كتم <code>{tid}</code> <b>عام</b>.")
            return True

    if norm == "الغاء كتم عام" or norm.startswith("الغاء كتم عام "):
        tid = _extract_target_id(message, norm.replace("الغاء كتم عام", "", 1))
        if tid and tid in STATE["global_mutes"]:
            STATE["global_mutes"].remove(tid)
            _save_state()
            await sa(message, f"{_ce('check_circle_green')} تم إلغاء الكتم العام عن <code>{tid}</code>.")
            return True

    if norm == "المكتومين عام":
        gm = STATE["global_mutes"]
        await sa(message, f"<blockquote>{_ce('stop_hand')} <b>المكتومين عام ({len(gm)})</b></blockquote>\n" + ("\n".join(f"• <code>{u}</code>" for u in gm[:40]) if gm else "لا يوجد."))
        return True

    if norm == "مسح المكتومين عام":
        n = len(STATE["global_mutes"])
        STATE["global_mutes"].clear()
        _save_state()
        await sa(message, f"{_ce('trash_bin')} تم مسح المكتومين عام (<code>{n}</code>).")
        return True

    if norm.startswith("رفع عام ") and message.reply_to_message and message.reply_to_message.from_user:
        tu = message.reply_to_message.from_user
        title = t.split(" ", 2)[2].strip()[:40]
        if title:
            STATE["global_fun_ranks"][str(tu.id)] = [title, tu.full_name]
            _save_state()
            await sa(message, f"{_ce('crown_gold')} تم رفع <b>{_sn(tu.full_name)}</b> عام ⇜ <b>{_sn(title)}</b>")
        return True

    if norm == "تنزيل عام" and message.reply_to_message and message.reply_to_message.from_user:
        tu = message.reply_to_message.from_user
        STATE["global_fun_ranks"].pop(str(tu.id), None)
        _save_state()
        await sa(message, f"{_ce('close_circle_red')} تم تنزيل <b>{_sn(tu.full_name)}</b> من الرتبة العامة.")
        return True

    if norm == "رتب التسليه عام":
        gfr = STATE["global_fun_ranks"]
        if not gfr:
            await sa(message, f"{_ce('info')} لا توجد رتب عامة حالياً.")
        else:
            lines = [f"{_ce('star_gold')} {_sn(v[1])} — <b>{_sn(v[0])}</b>" for v in list(gfr.values())[:30]]
            await sa(message, f"<blockquote>{_ce('vip_crown')} <b>رتب التسلية العامة</b></blockquote>\n" + "\n".join(lines))
        return True

    if norm == "مسح رتب التسليه عام":
        STATE["global_fun_ranks"].clear()
        _save_state()
        await sa(message, f"{_ce('trash_bin')} تم مسح جميع رتب التسلية العامة.")
        return True

    if norm.startswith("اضف كلمه ممنوعه "):
        w = _norm(t.split(" ", 3)[3] if len(t.split(" ", 3)) >= 4 else "")
        if w and w not in STATE["blocked_words"]:
            STATE["blocked_words"].append(w)
            _save_state()
            await sa(message, f"{_ce('no_entry')} تم منع الكلمة عام: <code>{_sn(w)}</code>")
        return True

    if norm.startswith("حذف كلمه ممنوعه "):
        w = _norm(t.split(" ", 3)[3] if len(t.split(" ", 3)) >= 4 else "")
        if w in STATE["blocked_words"]:
            STATE["blocked_words"].remove(w)
            _save_state()
            await sa(message, f"{_ce('check_circle_green')} تم إلغاء منع الكلمة: <code>{_sn(w)}</code>")
        return True

    if norm == "الكلمات الممنوعه":
        bw = STATE["blocked_words"]
        await sa(message, f"<blockquote>{_ce('no_entry')} <b>الكلمات الممنوعة ({len(bw)})</b></blockquote>\n" + ("\n".join(f"• <code>{_sn(w)}</code>" for w in bw[:40]) if bw else "لا يوجد."))
        return True

    if norm == "مسح الكلمات الممنوعه":
        STATE["blocked_words"].clear()
        _save_state()
        await sa(message, f"{_ce('trash_bin')} تم مسح جميع الكلمات الممنوعة.")
        return True

    # --- Category 5: Secondary Developers & Identity ---
    if norm == "رفع مطور" or norm.startswith("رفع مطور "):
        if not is_primary_dev(uid):
            await sa(message, f"{_ce('no_entry')} للمطوّر الأساسي فقط.")
            return True
        tid = _extract_target_id(message, norm.replace("رفع مطور", "", 1))
        if tid and tid not in STATE["secondary_devs"]:
            STATE["secondary_devs"].append(tid)
            _save_state()
            await sa(message, f"{_ce('crown_gold')} تم رفع <code>{tid}</code> إلى <b>مطوّر ثانوي</b>.")
        return True

    if norm == "تنزيل مطور" or norm.startswith("تنزيل مطور "):
        if not is_primary_dev(uid):
            await sa(message, f"{_ce('no_entry')} للمطوّر الأساسي فقط.")
            return True
        tid = _extract_target_id(message, norm.replace("تنزيل مطور", "", 1))
        if tid and tid in STATE["secondary_devs"]:
            STATE["secondary_devs"].remove(tid)
            _save_state()
            await sa(message, f"{_ce('close_circle_red')} تم تنزيل <code>{tid}</code> من قائمة المطورين.")
        return True

    if norm == "المطورين":
        sd = STATE["secondary_devs"]
        txt = (
            f"<blockquote>{_ce('crown_gold')} <b>قائمة المطورين</b></blockquote>\n"
            f"{_ce('owner')} الأساسي ⇜ <code>{get_primary_dev_id()}</code>\n"
            + ("\n".join(f"{_ce('dev_coder')} ثانوي ⇜ <code>{d}</code>" for d in sd) if sd else f"{_ce('info')} لا يوجد مطورون ثانويون.")
        )
        await sa(message, txt)
        return True

    if norm == "مسح المطورين":
        if not is_primary_dev(uid):
            return True
        STATE["secondary_devs"].clear()
        _save_state()
        await sa(message, f"{_ce('trash_bin')} تم مسح المطورين الثانويين.")
        return True

    if norm.startswith("ضع اسم البوت "):
        nm = t.split(" ", 3)[3].strip()[:60] if len(t.split(" ", 3)) >= 4 else ""
        if nm:
            STATE["bot_name_override"] = nm
            _save_state()
            await sa(message, f"{_ce('check_circle_green')} تم تغيير اسم البوت إلى: <b>{_sn(nm)}</b>")
        return True

    if norm.startswith("ضع يوزر القناه "):
        ch = t.split(" ", 3)[3].strip()[:120] if len(t.split(" ", 3)) >= 4 else ""
        if ch:
            if ch.startswith("@"):
                ch = f"https://t.me/{ch[1:]}"
            elif not ch.startswith("http"):
                ch = f"https://t.me/{ch}"
            STATE["channel_url"] = ch
            _save_state()
            await sa(message, f"{_ce('channel_pill')} تم حفظ رابط قناة التحديثات:\n{ch}")
        return True

    if norm.startswith("ضع كليشه المطور "):
        bio = t.split(" ", 3)[3].strip()[:500] if len(t.split(" ", 3)) >= 4 else ""
        if bio:
            STATE["dev_bio"] = bio
            _save_state()
            await sa(message, f"{_ce('check_circle_green')} تم حفظ كليشة المطوّر.")
        return True

    if norm == "مسح كليشه المطور":
        STATE["dev_bio"] = ""
        _save_state()
        await sa(message, f"{_ce('trash_bin')} تم مسح كليشة المطوّر.")
        return True

    # --- Category 6: Diagnostics & System ---
    if norm in ("بنج", "فحص البوت"):
        t0 = time.perf_counter()
        m = await sa(message, f"{_ce('loading_blue')} جاري الفحص...")
        ms = int((time.perf_counter() - t0) * 1000)
        res = (
            f"<blockquote>{_ce('bolt_blue')} <b>حالة النظام (v137)</b></blockquote>\n"
            f"{_ce('pulse')} السرعة ⇜ <code>{ms} ms</code>\n"
            f"{_ce('clock_24')} التشغيل ⇜ <code>{_dev_uptime_str()}</code>\n"
            f"{_ce('group_pill')} المجموعات ⇜ <code>{len(STATE['tracked_groups'])}</code>"
        )
        if m:
            try:
                await m.edit_text(res, parse_mode="HTML")
                return True
            except TelegramAPIError:
                pass
        await sa(message, res)
        return True

    if norm in ("وضع الصيانه", "ايقاف الصيانه"):
        STATE["maintenance"] = norm == "وضع الصيانه"
        _save_state()
        await sa(message, f"{_ce('warn_yellow' if STATE['maintenance'] else 'check_circle_green')} وضع الصيانة: <b>{'مفعّل' if STATE['maintenance'] else 'متوقف'}</b>")
        return True

    if norm in ("تفعيل التواصل", "تعطيل التواصل"):
        STATE["contact_mode"] = norm.startswith("تفعيل")
        _save_state()
        await sa(message, f"{_ce('check_circle_green' if STATE['contact_mode'] else 'off_red')} وضع التواصل: <b>{'مفعّل' if STATE['contact_mode'] else 'معطّل'}</b>")
        return True

    if norm == "تحديث الاعدادات":
        _load_state()
        try:
            await bot.delete_my_commands()
        except TelegramAPIError:
            pass
        await sa(message, f"{_ce('refresh')} تم تحديث الإعدادات وحذف قائمة أوامر السلاش.")
        return True

    if norm == "نسخه احتياطيه":
        payload = json.dumps(STATE, ensure_ascii=False, indent=2).encode("utf-8")
        doc = BufferedInputFile(payload, filename="bansheild_dev_state.json")
        await message.answer_document(doc, caption=f"{_ce('folder')} نسخة احتياطية من إعدادات المطوّر", parse_mode="HTML")
        return True

    if norm in ("حاله الحمايه", "حاله الاباحي", "فحص الحمايه"):
        if "_nsfw_status_text" in _ctx:
            await sa(message, _ctx["_nsfw_status_text"]())
        return True

    if norm == "احصائيات":
        base = _ctx["_dev_stats_text"]() if "_dev_stats_text" in _ctx else ""
        extra = (
            f"\n{_ce('group_pill')} مجموعات مسجّلة ⇜ <code>{len(STATE['tracked_groups'])}</code>\n"
            f"{_ce('user')} مستخدمون خاص ⇜ <code>{len(STATE['tracked_users'])}</code>\n"
            f"{_ce('ban_red')} محظورين عام ⇜ <code>{len(STATE['global_bans'])}</code>\n"
            f"{_ce('doc')} ردود عامة ⇜ <code>{len(STATE['global_replies'])}</code>\n"
            f"{_ce('clock_24')} وقت التشغيل ⇜ <code>{_dev_uptime_str()}</code>"
        )
        await sa(message, base + extra)
        return True

    if norm == "تفريغ الكاش":
        if "_clear_cache_fn" in _ctx:
            n = _ctx["_clear_cache_fn"]()
            await sa(message, f"{_ce('check_circle_green')} تم تفريغ كاش الفحص (<code>{n}</code> صورة).")
        return True

    return False


@dev_router.message(F.chat.type == ChatType.PRIVATE, F.text)
async def dm_dev_command_entry(message: Message, bot: Bot) -> None:
    track_chat_and_user(message)
    if message.from_user and is_any_dev(message.from_user.id):
        await handle_dev_command(message, bot, message.text or "")
