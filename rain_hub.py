"""rain_hub.py — Standalone Arabic Command Hub, Live Locks & Interactive Grids for BanShield AI."""
from __future__ import annotations

import random
from datetime import datetime, timezone
from typing import Any

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command
from aiogram.types import CallbackQuery, ChatPermissions, InlineKeyboardButton, InlineKeyboardMarkup, Message

rain_router = Router(name="rain_hub")

# Runtime references wired by spam_title_bot.py via configure_rain_hub()
_ctx: dict[str, Any] = {}

def configure_rain_hub(**kwargs: Any) -> None:
    _ctx.update(kwargs)

def _c(name: str) -> Any:
    return _ctx[name]

# ===== v130: Rain / مسلم Style Arabic Command Hub, Live Locks & Interactive Grids =====

_NUM_CIRCLES = ("❶", "❷", "❸", "❹", "❺", "❻")

def _cmds_home_text(user_name: str) -> str:
    return (
        f"<blockquote><b>{_ctx['safe_name'](_ctx['BOT_NAME'])}</b> • {_ctx['safe_name'](user_name)}</blockquote>\n"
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
    hdr = f"<blockquote><b>{_ctx['safe_name'](_ctx['BOT_NAME'])}</b> • {_ctx['safe_name'](user_name)}</blockquote>\n"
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
            _ctx['btn'](_lbl(1), style="primary" if active != 1 else "danger", callback_data="rcmd:1"),
            _ctx['btn'](_lbl(2), style="primary" if active != 2 else "danger", callback_data="rcmd:2"),
            _ctx['btn'](_lbl(3), style="primary" if active != 3 else "danger", callback_data="rcmd:3"),
        ],
        [
            _ctx['btn'](_lbl(4), style="primary" if active != 4 else "danger", callback_data="rcmd:4"),
            _ctx['btn'](_lbl(5), style="primary" if active != 5 else "danger", callback_data="rcmd:5"),
            _ctx['btn'](_lbl(6), style="primary" if active != 6 else "danger", callback_data="rcmd:6"),
        ],
        [
            _ctx['btn']("القفل والفتح", style="success", callback_data="rcmd:locks"),
            _ctx['btn']("التفعيل والتعطيل", style="success", callback_data="rcmd:toggles"),
        ],
        [
            _ctx['btn']("إخفاء الأوامر", style="danger", callback_data="rcmd:hide"),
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
        return bool(_ctx['get_db']().get_group(chat_id).anti_nsfw)
    if key == "night":
        return chat_id in _ctx['_NIGHT_MODE_CHATS']
    return key in _ctx['_CHAT_LOCKS'].get(chat_id, set())

def _build_locks_kb(chat_id: int, page: int = 0) -> InlineKeyboardMarkup:
    page = max(0, min(page, len(_LOCK_PAGES) - 1))
    rows: list[list[InlineKeyboardButton]] = []
    for label, key in _LOCK_PAGES[page]:
        locked = _is_lock_active(chat_id, key)
        # Rain/مسلم exact style: left = نعم(blue)/لا(red), right = name(green)
        rows.append([
            _ctx['btn']("نعم" if locked else "لا", style="primary" if locked else "danger", callback_data=f"rlk:{key}:{page}"),
            _ctx['btn'](f"{label} ⇜", style="success", callback_data=f"rlk:{key}:{page}"),
        ])
    if page == 0:
        rows.append([_ctx['btn']("التالي", style="primary", callback_data="rcmd:locks:1")])
    else:
        rows.append([_ctx['btn']("السابق", style="primary", callback_data="rcmd:locks:0")])
    rows.append([_ctx['btn']("القائمة الرئيسية", style="primary", callback_data="rcmd:home")])
    rows.append([_ctx['btn']("إخفاء الأمر", style="danger", callback_data="rcmd:hide")])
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
            _ctx['btn'](f"تعطيل {label}", style="danger", callback_data=f"rtg:{key}:0"),
            _ctx['btn'](f"تفعيل {label}", style="primary", callback_data=f"rtg:{key}:1"),
        ])
    rows.append([_ctx['btn']("القائمة الرئيسية", style="primary", callback_data="rcmd:home")])
    rows.append([_ctx['btn']("إخفاء الأمر", style="danger", callback_data="rcmd:hide")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

@rain_router.callback_query(F.data.startswith("rcmd:"))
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
            f"<blockquote><b>{_ctx['safe_name'](_ctx['BOT_NAME'])}</b> • {_ctx['safe_name'](cb.from_user.full_name)}</blockquote>\n"
            f"⇜ إعدادات المجموعة\n"
            f"⇜ علامة الـ(<b>نعم</b>) تعني مقفول\n"
            f"⇜ علامة الـ(<b>لا</b>) تعني مفتوح"
        )
        kb = _build_locks_kb(cid, pg)
    elif act == "toggles":
        txt = f"<blockquote>{_ctx['safe_name'](cb.from_user.full_name)} — التفعيل والتعطيل</blockquote>\nاضغط لتفعيل أو تعطيل أي نظام حماية:"
        kb = _build_toggles_kb(cid)
    else:
        try:
            pg = int(act)
        except ValueError:
            pg = 1
        txt = _cmds_page_text(pg, cb.from_user.full_name, cb.from_user.id == _ctx['DEV_ID'])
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
    if cb.from_user.id != _ctx['DEV_ID'] and not await _ctx['is_group_admin'](bot, cid, cb.from_user.id):
        await cb.answer("للمشرفين فقط.", show_alert=True)
        return
    parts = cb.data.split(":")
    key = parts[1] if len(parts) >= 2 else ""
    pg = int(parts[2]) if len(parts) >= 3 and parts[2].isdigit() else 0
    if key == "nsfw":
        cfg = _ctx['get_db']().get_group(cid)
        _ctx['get_db']().update_group_flag(cid, "anti_nsfw", 0 if cfg.anti_nsfw else 1)
    elif key == "night":
        if cid in _ctx['_NIGHT_MODE_CHATS']:
            _ctx['_NIGHT_MODE_CHATS'].discard(cid)
        else:
            _ctx['_NIGHT_MODE_CHATS'].add(cid)
    else:
        lk = _ctx['_CHAT_LOCKS'].setdefault(cid, set())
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
    if cb.from_user.id != _ctx['DEV_ID'] and not await _ctx['is_group_admin'](bot, cid, cb.from_user.id):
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
        cfg = _ctx['get_db']().get_group(cid)
        new_val = 0 if getattr(cfg, key, 0) else 1
    _ctx['get_db']().update_group_flag(cid, key, new_val)
    await cb.answer("تم التفعيل." if new_val else "تم التعطيل.")

@rain_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.text.regexp(r"^\s*(?:ال[اأ]وامر|[اأ]وامر)\s*$"),
)
@rain_router.message(Command("cmds"), F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}))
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
    norm = t.repla_ctx['ce']("أ", "ا").repla_ctx['ce']("إ", "ا").repla_ctx['ce']("آ", "ا").repla_ctx['ce']("ة", "ه").repla_ctx['ce']("ى", "ي")

    # 1. Command Hub (anyone can view, buttons protect admin actions)
    if norm in ("الاوامر", "اوامر"):
        await message.answer(_cmds_home_text(user.full_name), parse_mode="HTML", reply_markup=_build_cmds_kb(0))
        return True

    # 2. User self/reply info cards
    if norm in ("معلوماتي", "الايدي", "ايدي", "كشف"):
        target = message.reply_to_message.from_user if (message.reply_to_message and message.reply_to_message.from_user) else user
        uid = target.id
        role = await _ctx['_get_sender_role'](bot, cid, uid)
        role_lbl = {"creator": "مالك المجموعة", "administrator": "مشرف"}.get(role, "عضو")
        msgs = _ctx['get_db']().get_member_msg_count(cid, uid)
        uname = f"@{target.username}" if target.username else "لا يوجد"
        txt = (
            f"<blockquote>{_ctx['safe_name'](target.full_name)}</blockquote>\n"
            f"⇜ الآيدي ⇜ <code>{uid}</code>\n"
            f"⇜ اليوزر ⇜ {uname}\n"
            f"⇜ الرتبة ⇜ <b>{role_lbl}</b>\n"
            f"⇜ الرسائل ⇜ <code>{msgs}</code>"
        )
        m = await _ctx['safe_answer'](message, txt)
        _ctx['_schedule_delete'](m, 35.0)
        return True

    if norm == "التقرير":
        if user.id != _ctx['DEV_ID'] and not await _ctx['is_group_admin'](bot, cid, user.id):
            return True
        await _ctx['safe_answer'](message, _ctx['format_daily_report'](cid, datetime.now(timezone.utc).strftime("%Y-%m-%d")))
        return True

    if norm == "المجموعه":
        try:
            cnt = await bot.get_chat_member_count(cid)
        except TelegramAPIError:
            cnt = 0
        lk = _ctx['_CHAT_LOCKS'].get(cid, set())
        cfg = _ctx['get_db']().get_group(cid)
        txt = (
            f"<blockquote>معلومات المجموعة</blockquote>\n"
            f"⇜ الاسم ⇜ <b>{_ctx['safe_name'](message.chat.title or 'المجموعة')}</b>\n"
            f"⇜ الآيدي ⇜ <code>{cid}</code>\n"
            f"⇜ الأعضاء ⇜ <code>{cnt}</code>\n"
            f"⇜ مضاد الإباحي ⇜ <b>{'مفعّل' if cfg.anti_nsfw else 'معطّل'}</b>\n"
            f"⇜ الأقفال النشطة ⇜ <code>{len(lk)}</code>"
        )
        m = await _ctx['safe_answer'](message, txt)
        _ctx['_schedule_delete'](m, 35.0)
        return True

    if norm in ("الادمنيه", "المشرفين"):
        try:
            adms = await bot.get_chat_administrators(cid)
            lines = []
            for a in adms:
                if a.user and not a.user.is_bot:
                    tag = "مالك" if a.status == "creator" else "مشرف"
                    lines.append(f"⇜ {_ctx['safe_name'](a.user.full_name)} — <b>{tag}</b>")
            txt = "<blockquote>قائمة الأدمنية</blockquote>\n" + ("\n".join(lines[:25]) or "لا يوجد")
        except TelegramAPIError:
            txt = f"{_ctx['ce']('warn')} تعذّر جلب قائمة الأدمنية."
        m = await _ctx['safe_answer'](message, txt)
        _ctx['_schedule_delete'](m, 35.0)
        return True

    if norm in ("الحمايه", "الاعدادات"):
        cfg = _ctx['get_db']().get_group(cid)
        lk = _ctx['_CHAT_LOCKS'].get(cid, set())
        txt = (
            f"<blockquote>حالة الحماية</blockquote>\n"
            f"⇜ مضاد الإباحي ⇜ <b>{'مفعّل' if cfg.anti_nsfw else 'معطّل'}</b>\n"
            f"⇜ التشديد الفوري ⇜ <b>{'مفعّل' if cfg.nsfw_strict else 'معطّل'}</b>\n"
            f"⇜ الترحيب ⇜ <b>{'مفعّل' if cfg.welcome_enabled else 'معطّل'}</b>\n"
            f"⇜ قفل ميديا الجدد ⇜ <b>{'مفعّل' if cfg.new_member_media_lock else 'معطّل'}</b>\n"
            f"⇜ الوضع الليلي ⇜ <b>{'مفعّل' if cid in _ctx['_NIGHT_MODE_CHATS'] else 'معطّل'}</b>\n"
            f"⇜ الأقفال ⇜ <code>{', '.join(sorted(lk)) if lk else 'لا يوجد'}</code>"
        )
        m = await _ctx['safe_answer'](message, txt)
        _ctx['_schedule_delete'](m, 35.0)
        return True

    # Helper to check admin only for mutating commands
    async def _is_adm() -> bool:
        return user.id == _ctx['DEV_ID'] or await _ctx['is_group_admin'](bot, cid, user.id)

    if norm == "الرابط":
        if not await _is_adm():
            return True
        try:
            lnk = await bot.export_chat_invite_link(cid)
            m = await _ctx['safe_answer'](message, f"⇜ رابط المجموعة :\n{lnk}")
            _ctx['_schedule_delete'](m, 45.0)
        except TelegramAPIError:
            await _ctx['safe_answer'](message, f"{_ctx['ce']('warn')} تأكد أن البوت يملك صلاحية دعوة المستخدمين.")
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
            _ctx['get_db']().update_group_flag(cid, "anti_nsfw", 1 if is_lock else 0)
            m = await _ctx['safe_answer'](message, f"⇜ تم {'تفعيل منع' if is_lock else 'إيقاف منع'} المحتوى الإباحي.")
            _ctx['_schedule_delete'](m, 20.0)
            return True
        if target_word in ("الليلي", "ليلي"):
            if is_lock:
                _ctx['_NIGHT_MODE_CHATS'].add(cid)
            else:
                _ctx['_NIGHT_MODE_CHATS'].discard(cid)
            m = await _ctx['safe_answer'](message, f"⇜ تم {'تفعيل' if is_lock else 'إيقاف'} الوضع الليلي (النص فقط).")
            _ctx['_schedule_delete'](m, 20.0)
            return True
        if target_word in ("الدردشه", "الكتابه"):
            try:
                await bot.set_chat_permissions(
                    chat_id=cid,
                    permissions=ChatPermissions(can_send_messages=not is_lock, can_send_photos=not is_lock, can_send_videos=not is_lock, can_send_other_messages=not is_lock),
                )
                m = await _ctx['safe_answer'](message, f"⇜ تم {'قفل' if is_lock else 'فتح'} الدردشة.")
                _ctx['_schedule_delete'](m, 20.0)
            except TelegramAPIError:
                await _ctx['safe_answer'](message, f"{_ctx['ce']('warn')} تعذّر تعديل صلاحيات الدردشة.")
            return True
        if target_word == "الكل":
            if is_lock:
                _ctx['_CHAT_LOCKS'][cid] = {"photos", "videos", "gifs", "stickers", "links"}
                _ctx['get_db']().update_group_flag(cid, "anti_nsfw", 1)
            else:
                _ctx['_CHAT_LOCKS'][cid] = set()
                _ctx['_NIGHT_MODE_CHATS'].discard(cid)
            m = await _ctx['safe_answer'](message, f"⇜ تم {'قفل جميع الوسائط والروابط' if is_lock else 'فتح جميع الوسائط والروابط'}.")
            _ctx['_schedule_delete'](m, 20.0)
            return True
        if target_word in lock_map:
            lk = _ctx['_CHAT_LOCKS'].setdefault(cid, set())
            k = lock_map[target_word]
            if is_lock:
                lk.add(k)
            else:
                lk.discard(k)
            m = await _ctx['safe_answer'](message, f"⇜ تم {'قفل' if is_lock else 'فتح'} <b>{target_word}</b>.")
            _ctx['_schedule_delete'](m, 20.0)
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
            _ctx['get_db']().update_group_flag(cid, flag_map[tw], 1 if is_on else 0)
            m = await _ctx['safe_answer'](message, f"⇜ تم {'تفعيل' if is_on else 'تعطيل'} <b>{tw}</b>.")
            _ctx['_schedule_delete'](m, 20.0)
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
            m = await _ctx['safe_send'](bot, cid, f"⇜ تم مسح <code>{deleted}</code> رسالة.")
            _ctx['_schedule_delete'](m, 8.0)
            return True

    if norm in ("حظر", "الغاء الحظر", "طرد", "كتم", "الغاء الكتم") and message.reply_to_message and message.reply_to_message.from_user:
        if not await _is_adm():
            return True
        tu = message.reply_to_message.from_user
        if tu.id == _ctx['DEV_ID']:
            return True
        try:
            if norm == "حظر":
                await bot.ban_chat_member(cid, tu.id)
                m = await _ctx['safe_answer'](message, f"⇜ تم حظر <b>{_ctx['safe_name'](tu.full_name)}</b>.")
            elif norm == "الغاء الحظر":
                await bot.unban_chat_member(cid, tu.id, only_if_banned=True)
                m = await _ctx['safe_answer'](message, f"⇜ تم إلغاء حظر <b>{_ctx['safe_name'](tu.full_name)}</b>.")
            elif norm == "طرد":
                await bot.ban_chat_member(cid, tu.id)
                await bot.unban_chat_member(cid, tu.id)
                m = await _ctx['safe_answer'](message, f"⇜ تم طرد <b>{_ctx['safe_name'](tu.full_name)}</b>.")
            elif norm == "كتم":
                await bot.restrict_chat_member(cid, tu.id, permissions=ChatPermissions(can_send_messages=False))
                m = await _ctx['safe_answer'](message, f"⇜ تم كتم <b>{_ctx['safe_name'](tu.full_name)}</b>.")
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
                m = await _ctx['safe_answer'](message, f"⇜ تم إلغاء كتم <b>{_ctx['safe_name'](tu.full_name)}</b>.")
            _ctx['_schedule_delete'](m, 20.0)
        except TelegramAPIError as err:
            await _ctx['safe_answer'](message, f"{_ctx['ce']('warn')} تعذّر تنفيذ الأمر: {_ctx['safe_name'](err.message[:80])}")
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
        await _ctx['safe_answer'](message, f"<blockquote>أذكار</blockquote>\n⇜ {random.choi_ctx['ce'](_azkar)}")
        return True

    if norm in ("اقتباسات", "اقتباس", "شعر"):
        _quotes = [
            "من لم يحترم نفسه، لم يجبر أحداً على احترامه.",
            "الصمت أحياناً أبلغ من ألف جواب.",
            "لا تراهن على الوقت، بل راهن على عملك.",
            "العقول الراقية تناقش الأفكار لا الأشخاص.",
            "ما ذهب لم يكن لك، وما لك سيصل إليك.",
        ]
        await _ctx['safe_answer'](message, f"<blockquote>اقتباس</blockquote>\n⇜ {random.choi_ctx['ce'](_quotes)}")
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
            await _ctx['safe_answer'](message, "<blockquote>زخرفة الاسم</blockquote>\n" + "\n".join(f"• <code>{_ctx['safe_name'](s)}</code>" for s in _styles))
            return True

    if norm.startswith("العمر "):
        _yr_s = norm.split(" ", 1)[1].strip()
        if _yr_s.isdigit():
            _yr = int(_yr_s)
            _cur_yr = datetime.now(timezone.utc).year
            if 1920 <= _yr <= _cur_yr:
                await _ctx['safe_answer'](message, f"⇜ عمرك تقريباً: <b>{_cur_yr - _yr} سنة</b>")
                return True

    if norm in ("نسبه الحب", "تحبه") and message.reply_to_message and message.reply_to_message.from_user:
        _tu = message.reply_to_message.from_user
        _pct = random.randint(10, 100)
        await _ctx['safe_answer'](message, f"⇜ نسبة التوافق مع <b>{_ctx['safe_name'](_tu.full_name)}</b>: <b>{_pct}%</b>")
        return True

    return False


