"""rain_hub.py — Slash-free Rain / مسلم-style Arabic Command Hub for BanShield AI."""
from __future__ import annotations

import random
from datetime import datetime, timezone
from typing import Any

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, ChatPermissions, InlineKeyboardButton, InlineKeyboardMarkup, Message

rain_router = Router(name="rain_hub")

_ctx: dict[str, Any] = {}
_FUN_RANKS: dict[int, dict[int, tuple[str, str]]] = {}   # chat_id -> {user_id: (rank, name)}
_RULES_TEXT: dict[int, str] = {}

def configure_rain_hub(**kwargs: Any) -> None:
    _ctx.update(kwargs)

_NUM_CIRCLES = ("❶", "❷", "❸", "❹", "❺", "❻")

_FUN_TITLE_WORDS = {
    "هطف", "بثر", "حمار", "كلب", "كلبه", "عتوي", "عتويه",
    "لحجي", "لحجيه", "خروف", "خفيف", "خفيفه", "بقلبي",
}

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

def _bot_name() -> str:
    return _ctx.get("BOT_NAME", "BanShield AI | درع التحقق")

def _cmds_home_text(user_name: str) -> str:
    sn = _ctx["safe_name"]
    return (
        f"<blockquote><b>{sn(_bot_name())}</b> • {sn(user_name)}</blockquote>\n"
        f"- أهلاً بك عزيزي في قائمة الأوامر :\n"
        f"━━━━━━━━━━━━━━\n"
        f"◄ ❶ : أوامر الأدمنية\n"
        f"◄ ❷ : أوامر الإعدادات\n"
        f"◄ ❸ : أوامر القفل - الفتح\n"
        f"◄ ❹ : أوامر المطوّر\n"
        f"◄ ❺ : أوامر التسلية\n"
        f"◄ ❻ : الأوامر الخدمية\n"
        f"━━━━━━━━━━━━━━"
    )

def _cmds_page_text(page: int, user_name: str, is_dev: bool) -> str:
    sn = _ctx["safe_name"]
    hdr = f"<blockquote><b>{sn(_bot_name())}</b> • {sn(user_name)}</blockquote>\n"
    if page == 1:
        return (
            hdr
            + "• أهلاً بك عزيزي — <b>قائمة أوامر الأدمنية</b>\n━━━━━━━━━━━━━━\n"
            + "- أوامر الرفع والتنزيل :\n"
            + "• رفع - تنزيل : مشرف\n• رفع - تنزيل : مميز\n"
            + "━━━━━━━━━━━━━━\n"
            + "- أوامر المسح :\n"
            + "• مسح المميزين\n• مسح الترحيب\n• مسح + عدد (مثال: مسح 10)\n• مسح (بالرد)\n"
            + "━━━━━━━━━━━━━━\n"
            + "- أوامر الطرد والحظر :\n"
            + "• حظر / الغاء الحظر\n• طرد / كتم / الغاء الكتم\n• تقييد / فك التقييد / رفع القيود"
        )
    if page == 2:
        return (
            hdr
            + "• أهلاً بك في <b>قائمة أوامر الإعدادات</b>\n━━━━━━━━━━━━━━\n"
            + "- أوامر رؤية الإعدادات :\n"
            + "• الرابط\n• المالكين\n• الادمنية\n• المميزين\n• القوانين\n• معلوماتي\n• الحماية\n• الاعدادات\n• المجموعة\n• التقرير\n"
            + "━━━━━━━━━━━━━━\n"
            + "- أوامر وضع الإعدادات :\n"
            + "• ضع الترحيب + نص\n• ضع قوانين + نص\n• مسح الترحيب"
        )
    if page == 3:
        return (
            hdr
            + "• قائمة <b>القفل والفتح - التفعيل والتعطيل</b>\n━━━━━━━━━━━━━━\n"
            + "- أوامر القفل والفتح :\n"
            + "• قفل - فتح : الاباحي\n• قفل - فتح : الليلي\n• قفل - فتح : الصور\n• قفل - فتح : الفيديو\n"
            + "• قفل - فتح : المتحركة\n• قفل - فتح : الملصقات\n• قفل - فتح : الروابط\n• قفل - فتح : التوجيه\n"
            + "• قفل - فتح : الصوت\n• قفل - فتح : الملفات\n• قفل - فتح : المعرفات\n• قفل - فتح : الجهات\n"
            + "• قفل - فتح : الدردشة\n• قفل - فتح : الكل\n"
            + "━━━━━━━━━━━━━━\n"
            + "- أوامر التفعيل والتعطيل :\n"
            + "• تفعيل - تعطيل : الاباحي\n• تفعيل - تعطيل : التشديد\n• تفعيل - تعطيل : الترحيب\n"
            + "• تفعيل - تعطيل : قفل الجدد\n• تفعيل - تعطيل : الروابط المختصرة"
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
            + "• حاله الحمايه — فحص OpenAI + Sightengine + Render\n"
            + "• احصائيات — إحصائيات عامة للبوت\n"
            + "• تفريغ الكاش — مسح كاش الصور فوراً\n"
            + "• المطور — بطاقة المطوّر"
        )
    if page == 5:
        return (
            hdr
            + "• أهلاً بك عزيزي — <b>أوامر التسلية</b>\n━━━━━━━━━━━━━━\n"
            + "• رفع - تنزيل : هطف / بثر / حمار / كلب / كلبه\n"
            + "• رفع - تنزيل : عتوي / عتويه / لحجي / لحجيه\n"
            + "• رفع - تنزيل : خروف / خفيف / خفيفه\n"
            + "• رفع بقلبي / تنزيل من قلبي\n"
            + "• رتب التسليه / مسح رتب التسليه\n"
            + "━━━━━━━━━━━━━━\n"
            + "• اوامر ميوزك — لوحة SURAAKI AUDIO\n"
            + "• مساعدة ميوزك — أوامر التحميل والشازام"
        )
    return (
        hdr
        + "• أهلاً بك عزيزي — <b>الأوامر الخدمية</b>\n━━━━━━━━━━━━━━\n"
        + "• نسبه الحب (بالرد)\n• تحبه (بالرد)\n• زخرف + اسمك\n• العمر + سنة الميلاد\n"
        + "• اذكار\n• اقتباسات / شعر\n• معلوماتي / الايدي / كشف\n• البايو (بالرد)"
    )

def _build_cmds_kb(active: int = 0) -> InlineKeyboardMarkup:
    btn = _ctx["btn"]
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
            btn("القفل والفتح", style="success", callback_data="rcmd:locks:0"),
            btn("التفعيل والتعطيل", style="success", callback_data="rcmd:toggles"),
        ],
        [
            btn("إخفاء الأوامر", style="danger", callback_data="rcmd:hide"),
        ],
    ])

def _is_lock_active(chat_id: int, key: str) -> bool:
    if key == "nsfw":
        return bool(_ctx["get_db"]().get_group(chat_id).anti_nsfw)
    if key == "night":
        return chat_id in _ctx["_NIGHT_MODE_CHATS"]
    return key in _ctx["_CHAT_LOCKS"].get(chat_id, set())

def _build_locks_kb(chat_id: int, page: int = 0) -> InlineKeyboardMarkup:
    btn = _ctx["btn"]
    page = max(0, min(page, len(_LOCK_PAGES) - 1))
    rows: list[list[InlineKeyboardButton]] = []
    for label, key in _LOCK_PAGES[page]:
        locked = _is_lock_active(chat_id, key)
        rows.append([
            btn("نعم" if locked else "لا", style="primary" if locked else "danger", callback_data=f"rlk:{key}:{page}"),
            btn(f"{label} ⇜", style="success", callback_data=f"rlk:{key}:{page}"),
        ])
    rows.append([btn("التالي" if page == 0 else "السابق", style="primary", callback_data=f"rcmd:locks:{1 if page == 0 else 0}")])
    rows.append([btn("القائمة الرئيسية", style="primary", callback_data="rcmd:home")])
    rows.append([btn("إخفاء الأمر", style="danger", callback_data="rcmd:hide")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def _build_toggles_kb(chat_id: int) -> InlineKeyboardMarkup:
    btn = _ctx["btn"]
    items = [
        ("الإباحي", "anti_nsfw"),
        ("التشديد", "nsfw_strict"),
        ("الترحيب", "welcome_enabled"),
        ("قفل الجدد", "new_member_media_lock"),
        ("الروابط المختصرة", "block_short_links"),
    ]
    rows: list[list[InlineKeyboardButton]] = []
    for label, key in items:
        rows.append([
            btn(f"تعطيل {label}", style="danger", callback_data=f"rtg:{key}:0"),
            btn(f"تفعيل {label}", style="primary", callback_data=f"rtg:{key}:1"),
        ])
    rows.append([btn("القائمة الرئيسية", style="primary", callback_data="rcmd:home")])
    rows.append([btn("إخفاء الأمر", style="danger", callback_data="rcmd:hide")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

@rain_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.text.regexp(r"^\s*(?:ال[اأ]وامر|[اأ]وامر)\s*$"),
)
async def cmd_rain_cmds(message: Message) -> None:
    if message.from_user:
        await message.answer(_cmds_home_text(message.from_user.full_name), parse_mode="HTML", reply_markup=_build_cmds_kb(0))

@rain_router.callback_query(F.data.startswith("rcmd:"))
async def cb_rain_cmds(cb: CallbackQuery) -> None:
    if not cb.message or not cb.from_user or not cb.data:
        return
    sn = _ctx["safe_name"]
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
            f"<blockquote><b>{sn(_bot_name())}</b> • الأوامر</blockquote>\n"
            f"⇜ إعدادات المجموعة\n"
            f"⇜ علامة الـ(<b>نعم</b>) تعني مقفول\n"
            f"⇜ علامة الـ(<b>لا</b>) تعني مفتوح"
        )
        kb = _build_locks_kb(cid, pg)
    elif act == "toggles":
        txt = f"<blockquote><b>{sn(_bot_name())}</b> • أوامر التفعيل والتعطيل</blockquote>\n⇜ اختر تفعيل أو تعطيل:"
        kb = _build_toggles_kb(cid)
    else:
        pg = int(act) if act.isdigit() else 1
        txt = _cmds_page_text(pg, cb.from_user.full_name, cb.from_user.id == _ctx["DEV_ID"])
        kb = _build_cmds_kb(pg)
    try:
        await cb.message.edit_text(txt, parse_mode="HTML", reply_markup=kb)
    except TelegramAPIError:
        pass
    await cb.answer()

@rain_router.callback_query(F.data.startswith("rlk:"))
async def cb_rain_lock_toggle(cb: CallbackQuery, bot: Bot) -> None:
    if not cb.message or not cb.from_user or not cb.data:
        return
    cid = cb.message.chat.id
    if cb.from_user.id != _ctx["DEV_ID"] and not await _ctx["is_group_admin"](bot, cid, cb.from_user.id):
        await cb.answer("للمشرفين فقط.", show_alert=True)
        return
    parts = cb.data.split(":")
    key = parts[1] if len(parts) >= 2 else ""
    pg = int(parts[2]) if len(parts) >= 3 and parts[2].isdigit() else 0
    if key == "nsfw":
        cfg = _ctx["get_db"]().get_group(cid)
        _ctx["get_db"]().update_group_flag(cid, "anti_nsfw", 0 if cfg.anti_nsfw else 1)
    elif key == "night":
        if cid in _ctx["_NIGHT_MODE_CHATS"]:
            _ctx["_NIGHT_MODE_CHATS"].discard(cid)
        else:
            _ctx["_NIGHT_MODE_CHATS"].add(cid)
    else:
        lk = _ctx["_CHAT_LOCKS"].setdefault(cid, set())
        if key in lk:
            lk.discard(key)
        else:
            lk.add(key)
    try:
        await cb.message.edit_reply_markup(reply_markup=_build_locks_kb(cid, pg))
    except TelegramAPIError:
        pass
    await cb.answer("تم التحديث.")

@rain_router.callback_query(F.data.startswith("rtg:"))
async def cb_rain_flag_toggle(cb: CallbackQuery, bot: Bot) -> None:
    if not cb.message or not cb.from_user or not cb.data:
        return
    cid = cb.message.chat.id
    if cb.from_user.id != _ctx["DEV_ID"] and not await _ctx["is_group_admin"](bot, cid, cb.from_user.id):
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
        cfg = _ctx["get_db"]().get_group(cid)
        new_val = 0 if getattr(cfg, key, 0) else 1
    _ctx["get_db"]().update_group_flag(cid, key, new_val)
    await cb.answer("تم التفعيل." if new_val else "تم التعطيل.")

async def handle_arabic_hub_command(message: Message, bot: Bot, raw_text: str) -> bool:
    user = message.from_user
    if not user:
        return False
    sn = _ctx["safe_name"]
    sa = _ctx["safe_answer"]
    sd = _ctx["_schedule_delete"]
    db = _ctx["get_db"]()
    dev_id = _ctx["DEV_ID"]
    cid = message.chat.id
    t = " ".join(raw_text.strip().split())
    norm = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")

    async def _is_adm() -> bool:
        return user.id == dev_id or await _ctx["is_group_admin"](bot, cid, user.id)

    # Developer slashless commands
    if norm in ("حاله الحمايه", "حاله الاباحي", "فحص الحمايه"):
        if user.id != dev_id:
            return True
        if "_nsfw_status_text" in _ctx:
            await sa(message, _ctx["_nsfw_status_text"]())
        return True

    if norm == "احصائيات":
        if user.id != dev_id:
            return True
        if "_dev_stats_text" in _ctx:
            await sa(message, _ctx["_dev_stats_text"]())
        return True

    if norm == "تفريغ الكاش":
        if user.id != dev_id:
            return True
        if "_clear_cache_fn" in _ctx:
            n = _ctx["_clear_cache_fn"]()
            await sa(message, f"⇜ تم تفريغ كاش الفحص (<code>{n}</code> صورة).")
        return True

    # Info & Display commands
    if norm in ("معلوماتي", "الايدي", "ايدي", "كشف"):
        target = message.reply_to_message.from_user if (message.reply_to_message and message.reply_to_message.from_user) else user
        uid = target.id
        role = await _ctx["_get_sender_role"](bot, cid, uid)
        role_lbl = {"creator": "مالك المجموعة", "administrator": "مشرف"}.get(role, "عضو")
        msgs = db.get_member_msg_count(cid, uid)
        uname = f"@{target.username}" if target.username else "لا يوجد"
        fun_r = _FUN_RANKS.get(cid, {}).get(uid)
        fun_line = f"\n⇜ رتبة التسلية ⇜ <b>{sn(fun_r[0])}</b>" if fun_r else ""
        txt = (
            f"<blockquote><b>{sn(target.full_name)}</b></blockquote>\n"
            f"⇜ الآيدي ⇜ <code>{uid}</code>\n"
            f"⇜ اليوزر ⇜ {uname}\n"
            f"⇜ الرتبة ⇜ <b>{role_lbl}</b>\n"
            f"⇜ الرسائل ⇜ <code>{msgs}</code>{fun_line}"
        )
        m = await sa(message, txt)
        sd(m, 35.0)
        return True

    if norm == "البايو" and message.reply_to_message and message.reply_to_message.from_user:
        tu = message.reply_to_message.from_user
        bio_fn = _ctx.get("assistant_inspect_user_bio")
        bio = await bio_fn(tu.id) if bio_fn else ""
        await sa(message, f"<blockquote>بايو {sn(tu.full_name)}</blockquote>\n⇜ {sn(bio[:300]) if bio else 'لا يوجد بايو متاح.'}")
        return True

    if norm == "التقرير":
        if not await _is_adm():
            return True
        await sa(message, _ctx["format_daily_report"](cid, datetime.now(timezone.utc).strftime("%Y-%m-%d")))
        return True

    if norm == "المجموعه":
        try:
            cnt = await bot.get_chat_member_count(cid)
        except TelegramAPIError:
            cnt = 0
        lk = _ctx["_CHAT_LOCKS"].get(cid, set())
        cfg = db.get_group(cid)
        txt = (
            f"<blockquote>معلومات المجموعة</blockquote>\n"
            f"⇜ الاسم ⇜ <b>{sn(message.chat.title or 'المجموعة')}</b>\n"
            f"⇜ الآيدي ⇜ <code>{cid}</code>\n"
            f"⇜ الأعضاء ⇜ <code>{cnt}</code>\n"
            f"⇜ مضاد الإباحي ⇜ <b>{'مفعّل' if cfg.anti_nsfw else 'معطّل'}</b>\n"
            f"⇜ الأقفال النشطة ⇜ <code>{len(lk)}</code>"
        )
        m = await sa(message, txt)
        sd(m, 35.0)
        return True

    if norm in ("الادمنيه", "المشرفين", "المالكين"):
        try:
            adms = await bot.get_chat_administrators(cid)
            lines = []
            for a in adms:
                if a.user and not a.user.is_bot:
                    if norm == "المالكين" and a.status != "creator":
                        continue
                    tag = "مالك" if a.status == "creator" else "مشرف"
                    lines.append(f"⇜ {sn(a.user.full_name)} — <b>{tag}</b>")
            txt = f"<blockquote>{norm}</blockquote>\n" + ("\n".join(lines[:30]) or "لا يوجد")
        except TelegramAPIError:
            txt = "⇜ تعذّر جلب القائمة."
        m = await sa(message, txt)
        sd(m, 35.0)
        return True

    if norm == "القوانين":
        rules = _RULES_TEXT.get(cid, "")
        await sa(message, f"<blockquote>قوانين المجموعة</blockquote>\n{sn(rules) if rules else 'لا توجد قوانين مضافة بعد. اكتب: ضع قوانين + النص'}")
        return True

    if norm.startswith("ضع قوانين "):
        if not await _is_adm():
            return True
        _RULES_TEXT[cid] = t.split(" ", 2)[2].strip()[:1000]
        await sa(message, "⇜ تم حفظ قوانين المجموعة بنجاح.")
        return True

    if norm.startswith("ضع الترحيب "):
        if not await _is_adm():
            return True
        db.update_group_flag(cid, "welcome_text", t.split(" ", 2)[2].strip()[:1000])
        await sa(message, "⇜ تم حفظ رسالة الترحيب الجديدة.")
        return True

    if norm == "مسح الترحيب":
        if not await _is_adm():
            return True
        db.update_group_flag(cid, "welcome_text", "")
        await sa(message, "⇜ تم إرجاع الترحيب الافتراضي.")
        return True

    if norm in ("الحمايه", "الاعدادات"):
        cfg = db.get_group(cid)
        lk = _ctx["_CHAT_LOCKS"].get(cid, set())
        txt = (
            f"<blockquote>حالة الحماية</blockquote>\n"
            f"⇜ مضاد الإباحي ⇜ <b>{'مفعّل' if cfg.anti_nsfw else 'معطّل'}</b>\n"
            f"⇜ التشديد الفوري ⇜ <b>{'مفعّل' if cfg.nsfw_strict else 'معطّل'}</b>\n"
            f"⇜ الترحيب ⇜ <b>{'مفعّل' if cfg.welcome_enabled else 'معطّل'}</b>\n"
            f"⇜ قفل ميديا الجدد ⇜ <b>{'مفعّل' if cfg.new_member_media_lock else 'معطّل'}</b>\n"
            f"⇜ الوضع الليلي ⇜ <b>{'مفعّل' if cid in _ctx['_NIGHT_MODE_CHATS'] else 'معطّل'}</b>\n"
            f"⇜ الأقفال ⇜ <code>{', '.join(sorted(lk)) if lk else 'لا يوجد'}</code>"
        )
        m = await sa(message, txt)
        sd(m, 35.0)
        return True

    if norm == "الرابط":
        if not await _is_adm():
            return True
        try:
            lnk = await bot.export_chat_invite_link(cid)
            m = await sa(message, f"⇜ رابط المجموعة :\n{lnk}")
            sd(m, 45.0)
        except TelegramAPIError:
            await sa(message, "⇜ تأكد أن البوت يملك صلاحية دعوة المستخدمين.")
        return True

    # Promote / Demote (مشرف / مميز)
    if norm in ("رفع مميز", "تنزيل مميز") and message.reply_to_message and message.reply_to_message.from_user:
        if not await _is_adm():
            return True
        tu = message.reply_to_message.from_user
        if norm == "رفع مميز":
            db.add_whitelist(cid, tu.id)
            await sa(message, f"⇜ تم رفع <b>{sn(tu.full_name)}</b> إلى <b>مميز</b>.")
        else:
            db.remove_whitelist(cid, tu.id)
            await sa(message, f"⇜ تم تنزيل <b>{sn(tu.full_name)}</b> من <b>مميز</b>.")
        return True

    if norm in ("رفع مشرف", "تنزيل مشرف") and message.reply_to_message and message.reply_to_message.from_user:
        if not await _is_adm():
            return True
        tu = message.reply_to_message.from_user
        try:
            is_up = norm == "رفع مشرف"
            await bot.promote_chat_member(
                chat_id=cid, user_id=tu.id,
                can_manage_chat=is_up, can_delete_messages=is_up,
                can_restrict_members=is_up, can_invite_users=is_up,
                can_pin_messages=is_up, can_manage_video_chats=is_up,
            )
            await sa(message, f"⇜ تم {'رفع' if is_up else 'تنزيل'} <b>{sn(tu.full_name)}</b> {'كمشرف' if is_up else 'من الإشراف'}.")
        except TelegramAPIError as err:
            await sa(message, f"⇜ تعذّر التنفيذ: {sn(err.message[:70])}")
        return True

    # Lock / Unlock commands
    lock_map = {
        "الصور": "photos", "صوره": "photos",
        "الفيديو": "videos", "فيديو": "videos",
        "المتحركه": "gifs", "متحركه": "gifs",
        "الملصقات": "stickers", "ملصقات": "stickers",
        "الروابط": "links", "روابط": "links",
        "الملفات": "docs", "ملفات": "docs",
        "الصوت": "voice", "صوت": "voice",
        "بصمه فيديو": "videonote",
        "الجهات": "contacts",
        "التوجيه": "forward",
        "المعرفات": "usernames",
        "التعديل": "edits",
        "البوتات": "bots",
        "التكرار": "flood",
    }
    if norm.startswith("قفل ") or norm.startswith("فتح "):
        if not await _is_adm():
            return True
        is_lock = norm.startswith("قفل ")
        tw = norm.split(" ", 1)[1].strip()
        if tw in ("الاباحي", "اباحي"):
            db.update_group_flag(cid, "anti_nsfw", 1 if is_lock else 0)
            m = await sa(message, f"⇜ تم {'قفل' if is_lock else 'فتح'} <b>الإباحي</b>.")
            sd(m, 20.0)
            return True
        if tw in ("الليلي", "ليلي"):
            (_ctx["_NIGHT_MODE_CHATS"].add if is_lock else _ctx["_NIGHT_MODE_CHATS"].discard)(cid)
            m = await sa(message, f"⇜ تم {'تفعيل' if is_lock else 'إيقاف'} <b>الوضع الليلي</b>.")
            sd(m, 20.0)
            return True
        if tw in ("الدردشه", "الكتابه"):
            try:
                await bot.set_chat_permissions(
                    chat_id=cid,
                    permissions=ChatPermissions(can_send_messages=not is_lock, can_send_photos=not is_lock, can_send_videos=not is_lock, can_send_other_messages=not is_lock),
                )
                m = await sa(message, f"⇜ تم {'قفل' if is_lock else 'فتح'} <b>الدردشة</b>.")
                sd(m, 20.0)
            except TelegramAPIError:
                await sa(message, "⇜ تعذّر تعديل صلاحيات الدردشة.")
            return True
        if tw == "الكل":
            if is_lock:
                _ctx["_CHAT_LOCKS"][cid] = {"photos", "videos", "gifs", "stickers", "links", "docs", "voice", "forward"}
                db.update_group_flag(cid, "anti_nsfw", 1)
            else:
                _ctx["_CHAT_LOCKS"][cid] = set()
                _ctx["_NIGHT_MODE_CHATS"].discard(cid)
            m = await sa(message, f"⇜ تم {'قفل' if is_lock else 'فتح'} <b>الكل</b>.")
            sd(m, 20.0)
            return True
        if tw in lock_map:
            lk = _ctx["_CHAT_LOCKS"].setdefault(cid, set())
            (lk.add if is_lock else lk.discard)(lock_map[tw])
            m = await sa(message, f"⇜ تم {'قفل' if is_lock else 'فتح'} <b>{tw}</b>.")
            sd(m, 20.0)
            return True

    # Enable / Disable commands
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
            db.update_group_flag(cid, flag_map[tw], 1 if is_on else 0)
            m = await sa(message, f"⇜ تم {'تفعيل' if is_on else 'تعطيل'} <b>{tw}</b>.")
            sd(m, 20.0)
            return True

    # Bulk delete & single reply delete
    if norm == "مسح" and message.reply_to_message:
        if not await _is_adm():
            return True
        for msg_to_del in (message.reply_to_message, message):
            try:
                await msg_to_del.delete()
            except TelegramAPIError:
                pass
        return True

    if norm.startswith("مسح ") and norm.split(" ", 1)[1].strip().isdigit():
        if not await _is_adm():
            return True
        n = min(max(1, int(norm.split(" ", 1)[1].strip())), 50)
        deleted = 0
        cur_id = message.message_id
        for mid in range(cur_id, max(0, cur_id - n - 1), -1):
            try:
                await bot.delete_message(cid, mid)
                deleted += 1
            except TelegramAPIError:
                pass
        m = await _ctx["safe_send"](bot, cid, f"⇜ تم مسح <code>{deleted}</code> رسالة.")
        sd(m, 8.0)
        return True

    # Ban / Unban / Kick / Mute / Unmute by reply
    if norm in ("حظر", "الغاء الحظر", "طرد", "كتم", "الغاء الكتم") and message.reply_to_message and message.reply_to_message.from_user:
        if not await _is_adm():
            return True
        tu = message.reply_to_message.from_user
        if tu.id == dev_id:
            return True
        try:
            if norm == "حظر":
                await bot.ban_chat_member(cid, tu.id)
                m = await sa(message, f"⇜ تم حظر <b>{sn(tu.full_name)}</b>.")
            elif norm == "الغاء الحظر":
                await bot.unban_chat_member(cid, tu.id, only_if_banned=True)
                m = await sa(message, f"⇜ تم إلغاء حظر <b>{sn(tu.full_name)}</b>.")
            elif norm == "طرد":
                await bot.ban_chat_member(cid, tu.id)
                await bot.unban_chat_member(cid, tu.id)
                m = await sa(message, f"⇜ تم طرد <b>{sn(tu.full_name)}</b>.")
            elif norm == "كتم":
                await bot.restrict_chat_member(cid, tu.id, permissions=ChatPermissions(can_send_messages=False))
                m = await sa(message, f"⇜ تم كتم <b>{sn(tu.full_name)}</b>.")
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
                m = await sa(message, f"⇜ تم إلغاء كتم <b>{sn(tu.full_name)}</b>.")
            sd(m, 20.0)
        except TelegramAPIError as err:
            await sa(message, f"⇜ تعذّر تنفيذ الأمر: {sn(err.message[:80])}")
        return True

    # Fun ranks (رفع / تنزيل + لقب)
    if (norm.startswith("رفع ") or norm.startswith("تنزيل ")) and message.reply_to_message and message.reply_to_message.from_user:
        tu = message.reply_to_message.from_user
        rank_word = norm.split(" ", 1)[1].strip()
        if rank_word == "من قلبي":
            rank_word = "بقلبي"
        if rank_word in _FUN_TITLE_WORDS:
            gd = _FUN_RANKS.setdefault(cid, {})
            if norm.startswith("رفع "):
                gd[tu.id] = (rank_word, tu.full_name)
                await sa(message, f"⇜ تم رفع <b>{sn(tu.full_name)}</b> — <b>{rank_word}</b>")
            else:
                gd.pop(tu.id, None)
                await sa(message, f"⇜ تم تنزيل <b>{sn(tu.full_name)}</b> من <b>{rank_word}</b>")
            return True

    if norm == "رتب التسليه":
        gd = _FUN_RANKS.get(cid, {})
        if not gd:
            await sa(message, "⇜ لا توجد رتب تسلية حالياً.")
        else:
            lines = [f"⇜ {sn(nm)} — <b>{sn(rk)}</b>" for rk, nm in list(gd.values())[:25]]
            await sa(message, "<blockquote>رتب التسلية</blockquote>\n" + "\n".join(lines))
        return True

    if norm == "مسح رتب التسليه":
        if not await _is_adm():
            return True
        _FUN_RANKS.pop(cid, None)
        await sa(message, "⇜ تم مسح جميع رتب التسلية.")
        return True

    # Service & Fun commands
    if norm == "اذكار":
        _azkar = [
            "سبحان الله وبحمده، سبحان الله العظيم.",
            "لا إله إلا الله وحده لا شريك له، له الملك وله الحمد وهو على كل شيء قدير.",
            "أستغفر الله العظيم وأتوب إليه.",
            "اللهم صلّ وسلّم على نبينا محمد.",
            "الحمد لله حمداً كثيراً طيباً مباركاً فيه.",
            "حسبي الله لا إله إلا هو عليه توكلت وهو رب العرش العظيم.",
        ]
        await sa(message, f"<blockquote>أذكار</blockquote>\n⇜ {random.choice(_azkar)}")
        return True

    if norm in ("اقتباسات", "اقتباس", "شعر"):
        _quotes = [
            "من لم يحترم نفسه، لم يجبر أحداً على احترامه.",
            "الصمت أحياناً أبلغ من ألف جواب.",
            "لا تراهن على الوقت، بل راهن على عملك.",
            "العقول الراقية تناقش الأفكار لا الأشخاص.",
            "ما ذهب لم يكن لك، وما لك سيصل إليك.",
        ]
        await sa(message, f"<blockquote>اقتباس</blockquote>\n⇜ {random.choice(_quotes)}")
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
            await sa(message, "<blockquote>زخرفة الاسم</blockquote>\n" + "\n".join(f"• <code>{sn(s)}</code>" for s in _styles))
            return True

    if norm.startswith("العمر "):
        _yr_s = norm.split(" ", 1)[1].strip()
        if _yr_s.isdigit():
            _yr = int(_yr_s)
            _cur_yr = datetime.now(timezone.utc).year
            if 1920 <= _yr <= _cur_yr:
                await sa(message, f"⇜ عمرك تقريباً: <b>{_cur_yr - _yr} سنة</b>")
                return True

    if norm in ("نسبه الحب", "تحبه") and message.reply_to_message and message.reply_to_message.from_user:
        _tu = message.reply_to_message.from_user
        await sa(message, f"⇜ نسبة التوافق مع <b>{sn(_tu.full_name)}</b>: <b>{random.randint(10, 100)}%</b>")
        return True

    return False
