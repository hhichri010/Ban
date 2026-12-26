"""rain_hub.py — Exact Rain / مسلم-style Arabic Command Hub (v138) for BanShield AI."""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Any

from aiogram import Bot, F, Router
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError
from aiogram.types import CallbackQuery, ChatPermissions, InlineKeyboardButton, InlineKeyboardMarkup, Message

import dev_commands

rain_router = Router(name="rain_hub")

_ctx: dict[str, Any] = {}
_FUN_RANKS: dict[int, dict[int, tuple[str, str]]] = {}   # chat_id -> {user_id: (rank, name)}
_RULES_TEXT: dict[int, str] = {}
_CUSTOM_LINKS: dict[int, str] = {}
_SELF_KICK_CHATS: set[int] = set()
_FUN_DISABLED_CHATS: set[int] = set()
_MARRIAGE_DISABLED_CHATS: set[int] = set()
_VOTEMUTE_DISABLED_CHATS: set[int] = set()
_GAMES_DISABLED_CHATS: set[int] = set()
_ID_DISABLED_CHATS: set[int] = set()
_LINK_DISABLED_CHATS: set[int] = set()
_PROMOTE_DISABLED_CHATS: set[int] = set()
_KICK_DISABLED_CHATS: set[int] = set()
_MARRIAGES: dict[int, dict[int, tuple[int, str]]] = {}   # chat_id -> {user_id: (partner_id, partner_name)}
_VOTE_MUTES: dict[tuple[int, int], set[int]] = {}        # (chat_id, target_id) -> set(voter_ids)


def configure_rain_hub(**kwargs: Any) -> None:
    _ctx.update(kwargs)


_NUM_CIRCLES = ("❶", "❷", "❸", "❹", "❺", "❻")

_FUN_TITLE_WORDS = {
    "هطف", "بثر", "حمار", "كلب", "كلبه", "عتوي", "عتويه",
    "لحجي", "لحجيه", "خروف", "خفيف", "خفيفه", "بقلبي",
}

# Exact 2-page Lock matrix matching screenshots 584b6882, e6d7d4d1, e1623bca
_LOCK_PAGES: list[list[tuple[str, str]]] = [
    [
        ("الروابط", "links"),
        ("الكلايش", "kalayesh"),
        ("الكيبورد", "keyboard"),
        ("الاغاني", "audio"),
        ("المتحركه", "gifs"),
        ("الملفات", "docs"),
        ("الدردشه", "chat"),
        ("الفيديو", "videos"),
        ("الصور", "photos"),
        ("المعرفات", "usernames"),
        ("التاك", "tag"),
        ("البوتات", "bots"),
        ("الاباحي", "nsfw"),
    ],
    [
        ("التوجيه", "forward"),
        ("الصوت", "voice"),
        ("الملصقات", "stickers"),
        ("الجهات", "contacts"),
        ("الدخول", "joins"),
        ("الاضافه", "invites"),
        ("بصمه فيديو", "videonote"),
        ("التثبيت", "pin"),
        ("الاشعارات", "notifications"),
        ("الماركدون", "markdown"),
        ("التعديل", "edits"),
        ("الالعاب", "games"),
        ("التكرار", "flood"),
        ("الليلي", "night"),
    ],
]

_DIV = "━━━━━━━━━━━━━━"


def _bot_name() -> str:
    return dev_commands.get_effective_bot_name()


def _ce(key: str) -> str:
    fn = _ctx.get("ce")
    return fn(key) if callable(fn) else "•"


def _ce_id(key: str) -> str | None:
    fn = _ctx.get("ce_id")
    return fn(key) if callable(fn) else None


def _full_chat_perms() -> ChatPermissions:
    return ChatPermissions(
        can_send_messages=True,
        can_send_audios=True,
        can_send_documents=True,
        can_send_photos=True,
        can_send_videos=True,
        can_send_video_notes=True,
        can_send_voice_notes=True,
        can_send_polls=True,
        can_send_other_messages=True,
        can_add_web_page_previews=True,
        can_invite_users=True,
    )


def _cmds_home_text(user_name: str) -> str:
    sn = _ctx["safe_name"]
    return (
        f"<blockquote>{_ce('crown_gold')} <b>{sn(_bot_name())}</b> {_ce('arrows_purple')} <i>{sn(user_name)}</i></blockquote>\n"
        f"{_ce('sparkle')} أهلاً بك عزيزي في <b>قائمة الأوامر</b> :\n"
        f"{_DIV}\n"
        f"◄ ❶ : {_ce('admin')} <b>أوامر الأدمنية</b>\n"
        f"◄ ❷ : {_ce('gears_blue')} <b>أوامر الإعدادات</b>\n"
        f"◄ ❸ : {_ce('lock_shield')} <b>أوامر القفل - الفتح</b>\n"
        f"◄ ❹ : {_ce('dev_coder')} <b>أوامر Dev</b>\n"
        f"◄ ❺ : {_ce('fireworks')} <b>أوامر التسلية</b>\n"
        f"◄ ❻ : {_ce('diamond')} <b>الأوامر الخدمية</b>\n"
        f"{_DIV}"
    )


def _cmds_page_text(page: int, user_name: str, is_dev: bool) -> str:
    sn = _ctx["safe_name"]
    hdr = f"<blockquote>{_ce('crown_gold')} <b>{sn(_bot_name())}</b> {_ce('arrows_purple')} <i>{sn(user_name)}</i></blockquote>\n"
    if page == 1:
        return (
            hdr
            + f"{_ce('admin')} <b>قائمة أوامر الأدمنية</b>\n{_DIV}\n"
            + f"{_ce('crown_new')} <b>أوامر الرفع والتنزيل :</b>\n"
            + "• رفع - تنزيل مشرف\n"
            + "• رفع - تنزيل مميز\n"
            + f"{_DIV}\n"
            + f"{_ce('trash_bin')} <b>أوامر المسح :</b>\n"
            + "• مسح المميزين / مسح الترحيب / مسح الرابط\n"
            + "• مسح الردود / مسح رتب التسليه\n"
            + "• مسح + عدد / مسح (بالرد)\n"
            + f"{_DIV}\n"
            + f"{_ce('ban_red')} <b>أوامر الطرد والحظر :</b>\n"
            + "• تقييد + الوقت (بالساعات)\n"
            + "• حظر / الغاء الحظر / طرد\n"
            + "• كتم / الغاء الكتم / فك التقييد / رفع القيود\n"
            + "• طرد البوتات / كشف البوتات"
        )
    if page == 2:
        return (
            hdr
            + f"{_ce('gears_blue')} <b>قائمة أوامر الإعدادات</b>\n{_DIV}\n"
            + f"{_ce('info')} <b>أوامر رؤية الإعدادات :</b>\n"
            + "• الرابط / المالكين / المالكين الاساسين\n"
            + "• الادمنية / المميزين / القوانين\n"
            + "• معلوماتي / الحماية / الاعدادات / المجموعة / التقرير\n"
            + f"{_DIV}\n"
            + f"{_ce('gear_silver')} <b>أوامر وضع الإعدادات :</b>\n"
            + "• مسح الرابط / انشاء رابط / ضع رابط\n"
            + "• ضع الترحيب / ضع قوانين\n"
            + f"{_DIV}\n"
            + f"{_ce('download_blue')} <b>أوامر التحميل والميوزك :</b>\n"
            + "• اوامر ميوزك — لوحة SURAAKI AUDIO\n"
            + "• مساعدة ميوزك — التحميل والشازام"
        )
    if page == 3:
        return (
            hdr
            + f"{_ce('lock_shield')} <b>أوامر القفل والفتح - التفعيل والتعطيل</b>\n{_DIV}\n"
            + f"{_ce('stop_oct')} <b>قفل - فتح :</b>\n"
            + "• الروابط / الكلايش / الكيبورد / الاغاني\n"
            + "• المتحركه / الملفات / الدردشه / الفيديو / الصور\n"
            + "• المعرفات / التاك / البوتات / الاباحي\n"
            + "• التوجيه / الصوت / الملصقات / الجهات\n"
            + "• الدخول / الاضافه / بصمه فيديو / التثبيت\n"
            + "• الاشعارات / الماركدون / التعديل / الالعاب / التكرار / الليلي\n"
            + f"{_DIV}\n"
            + f"{_ce('bolt_blue')} <b>تفعيل - تعطيل :</b>\n"
            + "• الرابط / الترحيب / الايدي / الردود / الردود العامه\n"
            + "• الرفع / الطرد / الالعاب / اطردني\n"
            + "• الاباحي / التشديد / قفل الجدد / الروابط المختصره\n"
            + "• زوجني / اكتموه / التسليه"
        )
    if page == 4:
        if not is_dev:
            return (
                hdr
                + f"{_ce('no_entry')} اوامر ما تستفيد منها تخص <b>المطور</b> فقط\n"
                + f"{_ce('arrows_purple')} لا تصير فضولي وقفّلها"
            )
        return (
            hdr
            + f"{_ce('dev_coder')} <b>أوامر المطوّر (60+ أمر فعّال)</b>\n{_DIV}\n"
            + f"{_ce('dot_lime')} اكتب <code>اوامر المطور</code> لفتح اللوحة الكاملة (4 صفحات):\n"
            + "• الردود العامة والخاصة\n"
            + "• غادر / تفعيل / تعطيل / إدارة المجموعات\n"
            + "• اذاعه / اذاعه بالتثبيت / توجيه / خاص\n"
            + "• حظر عام / كتم عام / رفع عام / الكلمات الممنوعة\n"
            + "• رفع مطور / ضع اسم البوت / بنج / نسخة احتياطية\n"
            + "• حاله الحمايه / احصائيات / تفريغ الكاش"
        )
    if page == 5:
        return (
            hdr
            + f"{_ce('fireworks')} <b>أوامر التسلية</b>\n{_DIV}\n"
            + f"{_ce('star_gold')} <b>أوامر تسلية تظهر بالأيدي :</b>\n"
            + "• رفع - تنزيل : هطف / بثر / حمار / كلب / كلبه\n"
            + "• رفع - تنزيل : عتوي / عتويه / لحجي / لحجيه\n"
            + "• رفع - تنزيل : خروف / خفيف / خفيفه\n"
            + "• رفع بقلبي / تنزيل من قلبي\n"
            + f"{_DIV}\n"
            + f"{_ce('badge_gold')} <b>للمجموعة والعام :</b>\n"
            + "• رفع + اسم اختياري / رتب التسليه / مسح رتب التسليه\n"
            + "• رفع عام + اسم اختياري / رتب التسليه عام\n"
            + "• تفعيل - تعطيل : التسليه\n"
            + f"{_DIV}\n"
            + f"{_ce('heart')} <b>الزواج والتصويت :</b>\n"
            + "• زواج / طلاق / زوجي / زوجتي / تتزوجني\n"
            + "• اكتموه (تصويت)\n"
            + "• تفعيل - تعطيل : اكتموه / زوجني"
        )
    return (
        hdr
        + f"{_ce('diamond')} <b>الأوامر الخدمية</b>\n{_DIV}\n"
        + f"{_ce('heart')} نسبه الحب / نسبه الغباء / تحبه (بالرد)\n"
        + f"{_ce('sparkle')} نسبه انوثتها / نسبه رجولته (بالرد)\n"
        + f"{_ce('star_gold')} شبيهي / شبيهتي / اهديه / صيح\n"
        + f"{_ce('id_pill')} معلوماتي / الايدي / البايو / افتاره / من ضافني\n"
        + f"{_ce('clock_24')} العمر + سنة / زخرف + اسمك / معنى + اسمك\n"
        + f"{_ce('globe_new')} ترجم عربي / ترجم انقليزي\n"
        + f"{_ce('moon_new')} قران / اذكار / شعر / اقتباسات / قصص\n"
        + f"{_ce('music_note')} اطربني / اغاني / افلام / ثريد / ميمز\n"
        + f"{_ce('download_blue')} اوامر ميوزك / مساعدة ميوزك\n"
        + f"{_ce('ban_red')} اطردني (إن كان مفعّلاً)"
    )


def _build_cmds_kb(active: int = 0) -> InlineKeyboardMarkup:
    btn = _ctx["btn"]

    def _lbl(n: int) -> str:
        return f"({_NUM_CIRCLES[n - 1]})" if active == n else _NUM_CIRCLES[n - 1]

    rows = [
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
            btn("القفل والفتح", style="success", callback_data="rcmd:locks:0", emoji_id=_ce_id("lock_shield")),
            btn("التفعيل والتعطيل", style="success", callback_data="rcmd:toggles", emoji_id=_ce_id("bolt_blue")),
        ],
    ]
    ch_url = dev_commands.get_channel_url()
    if ch_url:
        rows.append([btn("قناة التحديثات", style="primary", url=ch_url, emoji_id=_ce_id("sparkle"))])
    rows.append([btn("إخفاء الأوامر", style="danger", callback_data="rcmd:hide", emoji_id=_ce_id("close_circle_red"))])
    return InlineKeyboardMarkup(inline_keyboard=rows)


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
    rows.append([btn("القائمة الرئيسية", style="primary", callback_data="rcmd:home", emoji_id=_ce_id("crest"))])
    rows.append([btn("إخفاء الأمر", style="danger", callback_data="rcmd:hide", emoji_id=_ce_id("close_circle_red"))])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _build_toggles_kb(chat_id: int) -> InlineKeyboardMarkup:
    btn = _ctx["btn"]
    rows: list[list[InlineKeyboardButton]] = []
    # Exact toggles from screenshot abcd1391 + BanShield AI toggles
    toggle_pairs = [
        ("الرابط", "link_on"),
        ("الترحيب", "welcome_enabled"),
        ("الايدي", "id_on"),
        ("الردود", "group_replies_on"),
        ("الردود العامه", "global_replies_on"),
        ("الرفع", "promote_on"),
        ("الطرد", "kick_on"),
        ("الالعاب", "games_on"),
        ("اطردني", "self_kick"),
        ("الاباحي", "anti_nsfw"),
        ("التشديد", "nsfw_strict"),
        ("قفل الجدد", "new_member_media_lock"),
        ("التسليه", "fun_on"),
        ("زوجني", "marriage_on"),
        ("اكتموه", "votemute_on"),
    ]
    for label, key in toggle_pairs:
        rows.append([
            btn(f"تعطيل {label}", style="danger", callback_data=f"rtg:{key}:0"),
            btn(f"تفعيل {label}", style="primary", callback_data=f"rtg:{key}:1"),
        ])
    rows.append([btn("القائمة الرئيسية", style="primary", callback_data="rcmd:home", emoji_id=_ce_id("crest"))])
    rows.append([btn("إخفاء الأمر", style="danger", callback_data="rcmd:hide", emoji_id=_ce_id("close_circle_red"))])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@rain_router.message(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}),
    F.text.regexp(r"^\s*(?:ال[اأإآ]وامر|[اأإآ]وامر)\s*$"),
)
async def cmd_rain_cmds(message: Message) -> None:
    if not message.from_user:
        return
    txt = _cmds_home_text(message.from_user.full_name)
    kb = _build_cmds_kb(0)
    sa = _ctx.get("safe_answer")
    if callable(sa):
        await sa(message, txt, reply_markup=kb)
    else:
        try:
            await message.answer(txt, parse_mode="HTML", reply_markup=kb)
        except TelegramAPIError:
            await message.answer(txt, parse_mode="HTML")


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
            f"<blockquote>{_ce('lock_shield')} <b>{sn(_bot_name())}</b> {_ce('arrows_purple')} الاوامر</blockquote>\n"
            f"{_ce('gear_silver')} إعدادات المجموعة\n"
            f"{_ce('check_circle_green')} علامة الـ(<b>نعم</b>) تعني مقفول\n"
            f"{_ce('off_red')} علامة الـ(<b>لا</b>) تعني مفتوح"
        )
        kb = _build_locks_kb(cid, pg)
    elif act == "toggles":
        txt = (
            f"<blockquote>{_ce('bolt_blue')} <b>{sn(_bot_name())}</b> {_ce('arrows_purple')} أوامر التفعيل والتعطيل</blockquote>\n"
            f"{_ce('toggle')} اختر تفعيل أو تعطيل :"
        )
        kb = _build_toggles_kb(cid)
    else:
        pg = int(act) if act.isdigit() else 1
        txt = _cmds_page_text(pg, cb.from_user.full_name, dev_commands.is_any_dev(cb.from_user.id))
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
    if not dev_commands.is_any_dev(cb.from_user.id) and not await _ctx["is_group_admin"](bot, cid, cb.from_user.id):
        await cb.answer("للمشرفين فقط.", show_alert=True)
        return
    parts = cb.data.split(":")
    key = parts[1] if len(parts) >= 2 else ""
    pg = int(parts[2]) if len(parts) >= 3 and parts[2].isdigit() else 0
    if key == "nsfw":
        cfg = _ctx["get_db"]().get_group(cid)
        _ctx["get_db"]().update_group_flag(cid, "anti_nsfw", 0 if cfg.anti_nsfw else 1)
    elif key == "night":
        (_ctx["_NIGHT_MODE_CHATS"].discard if cid in _ctx["_NIGHT_MODE_CHATS"] else _ctx["_NIGHT_MODE_CHATS"].add)(cid)
    else:
        lk = _ctx["_CHAT_LOCKS"].setdefault(cid, set())
        (lk.discard if key in lk else lk.add)(key)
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
    if not dev_commands.is_any_dev(cb.from_user.id) and not await _ctx["is_group_admin"](bot, cid, cb.from_user.id):
        await cb.answer("للمشرفين فقط.", show_alert=True)
        return
    parts = cb.data.split(":")
    key = parts[1] if len(parts) >= 2 else ""
    val = int(parts[2]) if len(parts) >= 3 and parts[2] in ("0", "1") else 1
    set_map = {
        "self_kick": (_SELF_KICK_CHATS, True),
        "link_on": (_LINK_DISABLED_CHATS, False),
        "id_on": (_ID_DISABLED_CHATS, False),
        "promote_on": (_PROMOTE_DISABLED_CHATS, False),
        "kick_on": (_KICK_DISABLED_CHATS, False),
        "games_on": (_GAMES_DISABLED_CHATS, False),
        "fun_on": (_FUN_DISABLED_CHATS, False),
        "marriage_on": (_MARRIAGE_DISABLED_CHATS, False),
        "votemute_on": (_VOTEMUTE_DISABLED_CHATS, False),
    }
    if key in set_map:
        s, active_means_in_set = set_map[key]
        if active_means_in_set:
            (s.add if val else s.discard)(cid)
        else:
            (s.discard if val else s.add)(cid)
        await cb.answer("تم التفعيل." if val else "تم التعطيل.")
        return
    if key in ("group_replies_on", "global_replies_on"):
        if not dev_commands.is_any_dev(cb.from_user.id):
            await cb.answer("للمطوّر فقط.", show_alert=True)
            return
        dev_commands.STATE[key] = bool(val)
        dev_commands._save_state()
        await cb.answer("تم التفعيل." if val else "تم التعطيل.")
        return
    if key in {"anti_nsfw", "nsfw_strict", "welcome_enabled", "new_member_media_lock", "block_short_links"}:
        _ctx["get_db"]().update_group_flag(cid, key, val)
        await cb.answer("تم التفعيل." if val else "تم التعطيل.")
        return
    await cb.answer()


async def handle_arabic_hub_command(message: Message, bot: Bot, raw_text: str) -> bool:
    user = message.from_user
    if not user:
        return False

    # 1. Check 60+ Developer Commands first
    if await dev_commands.handle_dev_command(message, bot, raw_text):
        return True

    sn = _ctx["safe_name"]
    sa = _ctx["safe_answer"]
    sd = _ctx["_schedule_delete"]
    db = _ctx["get_db"]()
    dev_id = _ctx["DEV_ID"]
    cid = message.chat.id
    t = " ".join(raw_text.strip().split())
    norm = t.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")

    async def _is_adm() -> bool:
        return dev_commands.is_any_dev(user.id) or await _ctx["is_group_admin"](bot, cid, user.id)

    # Info & Display commands
    if norm in ("معلوماتي", "الايدي", "ايدي", "كشف"):
        if cid in _ID_DISABLED_CHATS and not await _is_adm():
            return True
        target = message.reply_to_message.from_user if (message.reply_to_message and message.reply_to_message.from_user) else user
        uid = target.id
        role = await _ctx["_get_sender_role"](bot, cid, uid)
        role_lbl = {"creator": "مالك المجموعة", "administrator": "مشرف"}.get(role, "عضو")
        msgs = db.get_member_msg_count(cid, uid)
        uname = f"@{target.username}" if target.username else "لا يوجد"
        fun_r = _FUN_RANKS.get(cid, {}).get(uid)
        g_fun_r = dev_commands.STATE["global_fun_ranks"].get(str(uid))
        fun_line = f"\n{_ce('star_gold')} رتبة التسلية ⇜ <b>{sn(fun_r[0])}</b>" if fun_r else ""
        if g_fun_r:
            fun_line += f"\n{_ce('vip_crown')} رتبة عامة ⇜ <b>{sn(g_fun_r[0])}</b>"
        txt = (
            f"<blockquote>{_ce('id_pill')} <b>{sn(target.full_name)}</b></blockquote>\n"
            f"{_ce('dot_lime')} الآيدي ⇜ <code>{uid}</code>\n"
            f"{_ce('dot_lime')} اليوزر ⇜ {uname}\n"
            f"{_ce('owner' if role == 'creator' else 'admin' if role == 'administrator' else 'user')} الرتبة ⇜ <b>{role_lbl}</b>\n"
            f"{_ce('stats')} الرسائل ⇜ <code>{msgs}</code>{fun_line}"
        )
        m = await sa(message, txt)
        sd(m, 35.0)
        return True

    if norm == "البايو" and message.reply_to_message and message.reply_to_message.from_user:
        tu = message.reply_to_message.from_user
        bio_fn = _ctx.get("assistant_inspect_user_bio")
        bio = await bio_fn(tu.id) if bio_fn else ""
        await sa(
            message,
            f"<blockquote>{_ce('info')} بايو {sn(tu.full_name)}</blockquote>\n"
            f"{_ce('arrows_purple')} {sn(bio[:300]) if bio else 'لا يوجد بايو متاح.'}",
        )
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
            f"<blockquote>{_ce('group_pill')} <b>معلومات المجموعة</b></blockquote>\n"
            f"{_ce('dot_lime')} الاسم ⇜ <b>{sn(message.chat.title or 'المجموعة')}</b>\n"
            f"{_ce('dot_lime')} الآيدي ⇜ <code>{cid}</code>\n"
            f"{_ce('dot_lime')} الأعضاء ⇜ <code>{cnt}</code>\n"
            f"{_ce('shield_silver')} مضاد الإباحي ⇜ <b>{'مفعّل' if cfg.anti_nsfw else 'معطّل'}</b>\n"
            f"{_ce('lock_shield')} الأقفال النشطة ⇜ <code>{len(lk)}</code>"
        )
        m = await sa(message, txt)
        sd(m, 35.0)
        return True

    if norm in ("الادمنيه", "المشرفين", "المالكين", "المالكين الاساسين"):
        try:
            adms = await bot.get_chat_administrators(cid)
            lines = []
            for a in adms:
                if a.user and not a.user.is_bot:
                    if norm in ("المالكين", "المالكين الاساسين") and a.status != "creator":
                        continue
                    ic = _ce("crown_gold") if a.status == "creator" else _ce("admin")
                    tag = "مالك أساسي" if a.status == "creator" else "مشرف"
                    lines.append(f"{ic} {sn(a.user.full_name)} — <b>{tag}</b>")
            txt = f"<blockquote>{_ce('crown_new')} <b>{t}</b></blockquote>\n" + ("\n".join(lines[:30]) or "لا يوجد")
        except TelegramAPIError:
            txt = f"{_ce('warn_yellow')} تعذّر جلب القائمة."
        m = await sa(message, txt)
        sd(m, 35.0)
        return True

    if norm == "المميزين":
        rows = db.list_whitelist(cid, limit=40)
        if not rows:
            await sa(message, f"{_ce('info')} لا يوجد أعضاء مميزون حالياً.")
        else:
            lines = [f"{_ce('star_gold')} {sn(r['full_name'] or str(r['user_id']))} — <code>{r['user_id']}</code>" for r in rows]
            m = await sa(message, f"<blockquote>{_ce('vip_crown')} <b>قائمة المميزين</b></blockquote>\n" + "\n".join(lines))
            sd(m, 35.0)
        return True

    if norm == "مسح المميزين":
        if not await _is_adm():
            return True
        rows = db.list_whitelist(cid, limit=200)
        for r in rows:
            db.remove_whitelist(cid, int(r["user_id"]))
        await sa(message, f"{_ce('trash_bin')} تم مسح قائمة المميزين (<code>{len(rows)}</code>).")
        return True

    if norm == "كشف البوتات":
        if not await _is_adm():
            return True
        try:
            adms = await bot.get_chat_administrators(cid)
            bots = [a.user for a in adms if a.user and a.user.is_bot]
            lines = [f"{_ce('bot_gold')} {sn(b.full_name)} (@{b.username or b.id})" for b in bots]
            txt = (
                f"<blockquote>{_ce('bot_gold')} <b>البوتات المشرفة المرصودة</b></blockquote>\n"
                + ("\n".join(lines) if lines else "لا توجد بوتات مشرفة أخرى.")
                + f"\n\n{_ce('info')} <i>ملاحظة: Bot API يكشف البوتات المشرفة فقط.</i>"
            )
            m = await sa(message, txt)
            sd(m, 35.0)
        except TelegramAPIError:
            await sa(message, f"{_ce('warn_yellow')} تعذّر فحص البوتات.")
        return True

    if norm == "طرد البوتات":
        if not await _is_adm():
            return True
        me = await bot.get_me()
        kicked = 0
        try:
            adms = await bot.get_chat_administrators(cid)
            for a in adms:
                if a.user and a.user.is_bot and a.user.id != me.id:
                    try:
                        await bot.ban_chat_member(cid, a.user.id)
                        await bot.unban_chat_member(cid, a.user.id)
                        kicked += 1
                    except TelegramAPIError:
                        pass
        except TelegramAPIError:
            pass
        await sa(message, f"{_ce('ban_red')} تم طرد <code>{kicked}</code> بوت (مما يسمح به تلجرام).")
        return True

    if norm == "القوانين":
        rules = _RULES_TEXT.get(cid, "")
        await sa(
            message,
            f"<blockquote>{_ce('pin_neon')} <b>قوانين المجموعة</b></blockquote>\n"
            + (sn(rules) if rules else f"{_ce('info')} لا توجد قوانين مضافة بعد.\nاكتب: <code>ضع قوانين + النص</code>"),
        )
        return True

    if norm.startswith("ضع قوانين "):
        if not await _is_adm():
            return True
        _RULES_TEXT[cid] = t.split(" ", 2)[2].strip()[:1000]
        await sa(message, f"{_ce('check_circle_green')} تم حفظ قوانين المجموعة بنجاح.")
        return True

    if norm.startswith("ضع الترحيب "):
        if not await _is_adm():
            return True
        db.update_group_flag(cid, "welcome_text", t.split(" ", 2)[2].strip()[:1000])
        await sa(message, f"{_ce('check_circle_green')} تم حفظ رسالة الترحيب الجديدة.")
        return True

    if norm == "مسح الترحيب":
        if not await _is_adm():
            return True
        db.update_group_flag(cid, "welcome_text", "")
        await sa(message, f"{_ce('trash_bin')} تم إرجاع الترحيب الافتراضي.")
        return True

    if norm in ("الحمايه", "الاعدادات"):
        cfg = db.get_group(cid)
        lk = _ctx["_CHAT_LOCKS"].get(cid, set())
        txt = (
            f"<blockquote>{_ce('crest')} <b>حالة الحماية والإعدادات</b></blockquote>\n"
            f"{_ce('shield_silver')} مضاد الإباحي ⇜ <b>{'مفعّل' if cfg.anti_nsfw else 'معطّل'}</b>\n"
            f"{_ce('bolt_blue')} التشديد الفوري ⇜ <b>{'مفعّل' if cfg.nsfw_strict else 'معطّل'}</b>\n"
            f"{_ce('bell_new')} الترحيب ⇜ <b>{'مفعّل' if cfg.welcome_enabled else 'معطّل'}</b>\n"
            f"{_ce('lock_shield')} قفل ميديا الجدد ⇜ <b>{'مفعّل' if cfg.new_member_media_lock else 'معطّل'}</b>\n"
            f"{_ce('moon_new')} الوضع الليلي ⇜ <b>{'مفعّل' if cid in _ctx['_NIGHT_MODE_CHATS'] else 'معطّل'}</b>\n"
            f"{_ce('ban_red')} اطردني ⇜ <b>{'مفعّل' if cid in _SELF_KICK_CHATS else 'معطّل'}</b>\n"
            f"{_ce('gear_silver')} الأقفال ⇜ <code>{', '.join(sorted(lk)) if lk else 'لا يوجد'}</code>"
        )
        m = await sa(message, txt)
        sd(m, 35.0)
        return True

    # Invite Link commands
    if norm == "الرابط":
        if cid in _LINK_DISABLED_CHATS and not await _is_adm():
            return True
        saved = _CUSTOM_LINKS.get(cid)
        if saved:
            m = await sa(message, f"{_ce('link_gold')} <b>رابط المجموعة :</b>\n{saved}")
            sd(m, 45.0)
            return True
        try:
            lnk = await bot.export_chat_invite_link(cid)
            m = await sa(message, f"{_ce('link_gold')} <b>رابط المجموعة :</b>\n{lnk}")
            sd(m, 45.0)
        except TelegramAPIError:
            await sa(message, f"{_ce('warn_yellow')} تأكد أن البوت يملك صلاحية دعوة المستخدمين.")
        return True

    if norm.startswith("ضع رابط "):
        if not await _is_adm():
            return True
        new_link = t.split(" ", 2)[2].strip()[:300]
        if new_link.startswith(("https://t.me/", "http://t.me/", "t.me/")):
            _CUSTOM_LINKS[cid] = new_link
            await sa(message, f"{_ce('check_circle_green')} تم حفظ رابط المجموعة بنجاح.")
        else:
            await sa(message, f"{_ce('warn_yellow')} أرسل رابط تلجرام صالحاً يبدأ بـ <code>https://t.me/</code>")
        return True

    if norm == "مسح الرابط":
        if not await _is_adm():
            return True
        _CUSTOM_LINKS.pop(cid, None)
        await sa(message, f"{_ce('trash_bin')} تم مسح الرابط المحفوظ.")
        return True

    if norm == "انشاء رابط":
        if not await _is_adm():
            return True
        try:
            inv = await bot.create_chat_invite_link(cid)
            _CUSTOM_LINKS[cid] = inv.invite_link
            m = await sa(message, f"{_ce('link_pill')} <b>تم إنشاء رابط جديد :</b>\n{inv.invite_link}")
            sd(m, 45.0)
        except TelegramAPIError:
            await sa(message, f"{_ce('warn_yellow')} تعذّر إنشاء رابط — تحقق من صلاحية الدعوة.")
        return True

    # Promote / Demote (مشرف / مميز)
    if norm in ("رفع مميز", "تنزيل مميز") and message.reply_to_message and message.reply_to_message.from_user:
        if cid in _PROMOTE_DISABLED_CHATS or not await _is_adm():
            return True
        tu = message.reply_to_message.from_user
        if norm == "رفع مميز":
            db.add_whitelist(cid, tu.id, tu.full_name)
            await sa(message, f"{_ce('star_gold')} تم رفع <b>{sn(tu.full_name)}</b> إلى <b>مميز</b>.")
        else:
            db.remove_whitelist(cid, tu.id)
            await sa(message, f"{_ce('close_circle_red')} تم تنزيل <b>{sn(tu.full_name)}</b> من <b>مميز</b>.")
        return True

    if norm in ("رفع مشرف", "تنزيل مشرف") and message.reply_to_message and message.reply_to_message.from_user:
        if cid in _PROMOTE_DISABLED_CHATS or not await _is_adm():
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
            ic = _ce("verified_gold") if is_up else _ce("close_circle_red")
            await sa(message, f"{ic} تم {'رفع' if is_up else 'تنزيل'} <b>{sn(tu.full_name)}</b> {'كمشرف' if is_up else 'من الإشراف'}.")
        except TelegramAPIError as err:
            await sa(message, f"{_ce('warn_yellow')} تعذّر التنفيذ: {sn(err.message[:70])}")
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
        "الكلايش": "kalayesh",
        "الكيبورد": "keyboard",
        "الاغاني": "audio",
        "التاك": "tag",
        "الدخول": "joins",
        "الاضافه": "invites",
        "التثبيت": "pin",
        "الاشعارات": "notifications",
        "الماركدون": "markdown",
        "الالعاب": "games",
    }
    if norm.startswith("قفل ") or norm.startswith("فتح "):
        if not await _is_adm():
            return True
        is_lock = norm.startswith("قفل ")
        tw = norm.split(" ", 1)[1].strip()
        ic = _ce("lock_shield") if is_lock else _ce("open_pill")
        if tw in ("الاباحي", "اباحي"):
            db.update_group_flag(cid, "anti_nsfw", 1 if is_lock else 0)
            m = await sa(message, f"{ic} تم {'قفل' if is_lock else 'فتح'} <b>الإباحي</b>.")
            sd(m, 20.0)
            return True
        if tw in ("الليلي", "ليلي"):
            (_ctx["_NIGHT_MODE_CHATS"].add if is_lock else _ctx["_NIGHT_MODE_CHATS"].discard)(cid)
            m = await sa(message, f"{_ce('moon_new') if is_lock else _ce('sun_new')} تم {'تفعيل' if is_lock else 'إيقاف'} <b>الوضع الليلي</b>.")
            sd(m, 20.0)
            return True
        if tw in ("الدردشه", "الكتابه"):
            try:
                await bot.set_chat_permissions(
                    chat_id=cid,
                    permissions=ChatPermissions(
                        can_send_messages=not is_lock, can_send_photos=not is_lock,
                        can_send_videos=not is_lock, can_send_other_messages=not is_lock,
                    ),
                )
                m = await sa(message, f"{ic} تم {'قفل' if is_lock else 'فتح'} <b>الدردشة</b>.")
                sd(m, 20.0)
            except TelegramAPIError:
                await sa(message, f"{_ce('warn_yellow')} تعذّر تعديل صلاحيات الدردشة.")
            return True
        if tw == "الكل":
            if is_lock:
                _ctx["_CHAT_LOCKS"][cid] = {"photos", "videos", "gifs", "stickers", "links", "docs", "voice", "forward"}
                db.update_group_flag(cid, "anti_nsfw", 1)
            else:
                _ctx["_CHAT_LOCKS"][cid] = set()
                _ctx["_NIGHT_MODE_CHATS"].discard(cid)
            m = await sa(message, f"{ic} تم {'قفل' if is_lock else 'فتح'} <b>الكل</b>.")
            sd(m, 20.0)
            return True
        if tw in lock_map:
            lk = _ctx["_CHAT_LOCKS"].setdefault(cid, set())
            (lk.add if is_lock else lk.discard)(lock_map[tw])
            m = await sa(message, f"{ic} تم {'قفل' if is_lock else 'فتح'} <b>{tw}</b>.")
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
        ic = _ce("check_circle_green") if is_on else _ce("off_red")
        toggle_sets = {
            "اطردني": (_SELF_KICK_CHATS, True),
            "التسليه": (_FUN_DISABLED_CHATS, False),
            "زوجني": (_MARRIAGE_DISABLED_CHATS, False),
            "اكتموه": (_VOTEMUTE_DISABLED_CHATS, False),
            "الالعاب": (_GAMES_DISABLED_CHATS, False),
            "الايدي": (_ID_DISABLED_CHATS, False),
            "الرابط": (_LINK_DISABLED_CHATS, False),
            "الرفع": (_PROMOTE_DISABLED_CHATS, False),
            "الطرد": (_KICK_DISABLED_CHATS, False),
        }
        if tw in toggle_sets:
            s, active_means_in = toggle_sets[tw]
            if active_means_in:
                (s.add if is_on else s.discard)(cid)
            else:
                (s.discard if is_on else s.add)(cid)
            m = await sa(message, f"{ic} تم {'تفعيل' if is_on else 'تعطيل'} <b>{tw}</b>.")
            sd(m, 20.0)
            return True
        if tw in flag_map:
            db.update_group_flag(cid, flag_map[tw], 1 if is_on else 0)
            m = await sa(message, f"{ic} تم {'تفعيل' if is_on else 'تعطيل'} <b>{tw}</b>.")
            sd(m, 20.0)
            return True

    # Self-kick (اطردني)
    if norm == "اطردني":
        if cid not in _SELF_KICK_CHATS:
            return True
        if dev_commands.is_any_dev(user.id) or await _ctx["is_group_admin"](bot, cid, user.id):
            await sa(message, f"{_ce('crown_gold')} ما أقدر أطردك لأنك من الإدارة.")
            return True
        try:
            await bot.ban_chat_member(cid, user.id)
            await bot.unban_chat_member(cid, user.id)
            await sa(message, f"{_ce('ban_red')} تم تنفيذ طلبك وطرد <b>{sn(user.full_name)}</b>.")
        except TelegramAPIError:
            await sa(message, f"{_ce('warn_yellow')} تعذّر التنفيذ.")
        return True

    # Vote mute (اكتموه)
    if norm == "اكتموه" and message.reply_to_message and message.reply_to_message.from_user:
        if cid in _VOTEMUTE_DISABLED_CHATS:
            return True
        tu = message.reply_to_message.from_user
        if dev_commands.is_any_dev(tu.id) or await _ctx["is_group_admin"](bot, cid, tu.id):
            await sa(message, f"{_ce('admin')} ما ينفع تصوت لكتم الإدارة.")
            return True
        voters = _VOTE_MUTES.setdefault((cid, tu.id), set())
        voters.add(user.id)
        if len(voters) >= 3:
            voters.clear()
            try:
                await bot.restrict_chat_member(
                    cid, tu.id,
                    permissions=ChatPermissions(can_send_messages=False),
                    until_date=datetime.now(timezone.utc) + timedelta(minutes=10),
                )
                await sa(message, f"{_ce('stop_hand')} اكتمل التصويت! تم كتم <b>{sn(tu.full_name)}</b> لمدة 10 دقائق.")
            except TelegramAPIError:
                await sa(message, f"{_ce('warn_yellow')} تعذّر الكتم.")
        else:
            await sa(message, f"{_ce('bell_new')} صوت لكتم <b>{sn(tu.full_name)}</b> ({len(voters)}/3).")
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
        m = await _ctx["safe_send"](bot, cid, f"{_ce('trash_bin')} تم مسح <code>{deleted}</code> رسالة.")
        sd(m, 8.0)
        return True

    # Timed restrict
    if (norm == "تقييد" or (norm.startswith("تقييد ") and norm.split(" ", 1)[1].strip().isdigit())) and message.reply_to_message and message.reply_to_message.from_user:
        if not await _is_adm():
            return True
        tu = message.reply_to_message.from_user
        if dev_commands.is_any_dev(tu.id):
            return True
        hrs = int(norm.split(" ", 1)[1].strip()) if " " in norm else 0
        until_dt = (datetime.now(timezone.utc) + timedelta(hours=min(hrs, 8760))) if hrs > 0 else None
        try:
            await bot.restrict_chat_member(cid, tu.id, permissions=ChatPermissions(can_send_messages=False), until_date=until_dt)
            dur_lbl = f" لمدة <code>{hrs}</code> ساعة" if hrs > 0 else ""
            m = await sa(message, f"{_ce('stop_hand')} تم تقييد <b>{sn(tu.full_name)}</b>{dur_lbl}.")
            sd(m, 20.0)
        except TelegramAPIError as err:
            await sa(message, f"{_ce('warn_yellow')} تعذّر التقييد: {sn(err.message[:80])}")
        return True

    # Ban / Unban / Kick / Mute / Unmute / Unrestrict
    if norm in ("حظر", "الغاء الحظر", "طرد", "كتم", "الغاء الكتم", "فك التقييد") and message.reply_to_message and message.reply_to_message.from_user:
        if (norm == "طرد" and cid in _KICK_DISABLED_CHATS) or not await _is_adm():
            return True
        tu = message.reply_to_message.from_user
        if dev_commands.is_any_dev(tu.id):
            return True
        try:
            if norm == "حظر":
                await bot.ban_chat_member(cid, tu.id)
                m = await sa(message, f"{_ce('ban_red')} تم حظر <b>{sn(tu.full_name)}</b>.")
            elif norm == "الغاء الحظر":
                await bot.unban_chat_member(cid, tu.id, only_if_banned=True)
                m = await sa(message, f"{_ce('check_circle_green')} تم إلغاء حظر <b>{sn(tu.full_name)}</b>.")
            elif norm == "طرد":
                await bot.ban_chat_member(cid, tu.id)
                await bot.unban_chat_member(cid, tu.id)
                m = await sa(message, f"{_ce('ban_red')} تم طرد <b>{sn(tu.full_name)}</b>.")
            elif norm == "كتم":
                await bot.restrict_chat_member(cid, tu.id, permissions=ChatPermissions(can_send_messages=False))
                m = await sa(message, f"{_ce('stop_hand')} تم كتم <b>{sn(tu.full_name)}</b>.")
            else:
                await bot.restrict_chat_member(cid, tu.id, permissions=_full_chat_perms())
                m = await sa(message, f"{_ce('check_circle_green')} تم رفع القيود عن <b>{sn(tu.full_name)}</b>.")
            sd(m, 20.0)
        except TelegramAPIError as err:
            await sa(message, f"{_ce('warn_yellow')} تعذّر تنفيذ الأمر: {sn(err.message[:80])}")
        return True

    # Marriage (زواج / طلاق / زوجي / زوجتي / تتزوجني)
    if norm in ("زواج", "تتزوجني") and message.reply_to_message and message.reply_to_message.from_user:
        if cid in _MARRIAGE_DISABLED_CHATS or cid in _FUN_DISABLED_CHATS:
            return True
        tu = message.reply_to_message.from_user
        if tu.id == user.id:
            return True
        m_map = _MARRIAGES.setdefault(cid, {})
        m_map[user.id] = (tu.id, tu.full_name)
        m_map[tu.id] = (user.id, user.full_name)
        await sa(message, f"{_ce('heart')} ألف مبروك! تم عقد قران <b>{sn(user.full_name)}</b> و <b>{sn(tu.full_name)}</b>")
        return True

    if norm == "طلاق":
        if cid in _MARRIAGE_DISABLED_CHATS:
            return True
        m_map = _MARRIAGES.get(cid, {})
        partner = m_map.pop(user.id, None)
        if partner:
            m_map.pop(partner[0], None)
            await sa(message, f"{_ce('close_circle_red')} تم الطلاق من <b>{sn(partner[1])}</b>.")
        else:
            await sa(message, f"{_ce('info')} أنت غير متزوج حالياً في هذه المجموعة.")
        return True

    if norm in ("زوجي", "زوجتي"):
        partner = _MARRIAGES.get(cid, {}).get(user.id)
        if partner:
            await sa(message, f"{_ce('heart')} شريكك هو: <b>{sn(partner[1])}</b>")
        else:
            await sa(message, f"{_ce('info')} لست متزوجاً حالياً — رد على شخص واكتب <code>زواج</code>.")
        return True

    # Fun ranks (fixed + custom title)
    if (norm.startswith("رفع ") or norm.startswith("تنزيل ")) and message.reply_to_message and message.reply_to_message.from_user:
        if cid in _FUN_DISABLED_CHATS:
            return True
        tu = message.reply_to_message.from_user
        rank_word = norm.split(" ", 1)[1].strip()
        if rank_word == "من قلبي":
            rank_word = "بقلبي"
        if rank_word in _FUN_TITLE_WORDS or (norm.startswith("رفع ") and await _is_adm() and rank_word not in ("مشرف", "مميز", "مطور", "عام")):
            gd = _FUN_RANKS.setdefault(cid, {})
            if norm.startswith("رفع "):
                title_disp = t.split(" ", 1)[1].strip()[:30]
                gd[tu.id] = (title_disp, tu.full_name)
                await sa(message, f"{_ce('fireworks')} تم رفع <b>{sn(tu.full_name)}</b> {_ce('arrows_purple')} <b>{sn(title_disp)}</b>")
            else:
                gd.pop(tu.id, None)
                await sa(message, f"{_ce('close_circle_red')} تم تنزيل <b>{sn(tu.full_name)}</b> من <b>{sn(rank_word)}</b>")
            return True

    if norm == "رتب التسليه":
        gd = _FUN_RANKS.get(cid, {})
        if not gd:
            await sa(message, f"{_ce('info')} لا توجد رتب تسلية حالياً.")
        else:
            lines = [f"{_ce('star_gold')} {sn(nm)} — <b>{sn(rk)}</b>" for rk, nm in list(gd.values())[:25]]
            await sa(message, f"<blockquote>{_ce('fireworks')} <b>رتب التسلية</b></blockquote>\n" + "\n".join(lines))
        return True

    if norm == "مسح رتب التسليه":
        if not await _is_adm():
            return True
        _FUN_RANKS.pop(cid, None)
        await sa(message, f"{_ce('trash_bin')} تم مسح جميع رتب التسلية.")
        return True

    # Service & Fun commands (exact screenshot additions)
    if norm == "اذكار":
        _azkar = [
            "سبحان الله وبحمده، سبحان الله العظيم.",
            "لا إله إلا الله وحده لا شريك له، له الملك وله الحمد وهو على كل شيء قدير.",
            "أستغفر الله العظيم وأتوب إليه.",
            "اللهم صلّ وسلّم على نبينا محمد.",
            "الحمد لله حمداً كثيراً طيباً مباركاً فيه.",
            "حسبي الله لا إله إلا هو عليه توكلت وهو رب العرش العظيم.",
        ]
        await sa(message, f"<blockquote>{_ce('moon_new')} <b>أذكار</b></blockquote>\n{_ce('sparkle')} {random.choice(_azkar)}")
        return True

    if norm == "قران":
        _ayat = [
            "﴿إِنَّ مَعَ الْعُسْرِ يُسْرًا﴾ [الشرح: 6]",
            "﴿وَمَن يَتَوَكَّلْ عَلَى اللَّهِ فَهُوَ حَسْبُهُ﴾ [الطلاق: 3]",
            "﴿فَاذْكُرُونِي أَذْكُرْكُمْ وَاشْكُرُوا لِي وَلَا تَكْفُرُونِ﴾ [البقرة: 152]",
            "﴿لَا يُكَلِّفُ اللَّهُ نَفْسًا إِلَّا وُسْعَهَا﴾ [البقرة: 286]",
            "﴿وَاصْبِرْ فَإِنَّ اللَّهَ لَا يُضِيعُ أَجْرَ الْمُحْسِنِينَ﴾ [هود: 115]",
        ]
        await sa(message, f"<blockquote>{_ce('moon_new')} <b>آية قرآنية</b></blockquote>\n{_ce('sparkle')} {random.choice(_ayat)}")
        return True

    if norm in ("اقتباسات", "اقتباس", "شعر", "قصائد"):
        _quotes = [
            "من لم يحترم نفسه، لم يجبر أحداً على احترامه.",
            "الصمت أحياناً أبلغ من ألف جواب.",
            "لا تراهن على الوقت، بل راهن على عملك.",
            "العقول الراقية تناقش الأفكار لا الأشخاص.",
            "ما ذهب لم يكن لك، وما لك سيصل إليك.",
        ]
        await sa(message, f"<blockquote>{_ce('doc')} <b>اقتباس</b></blockquote>\n{_ce('arrows_purple')} {random.choice(_quotes)}")
        return True

    if norm in ("قصص", "كتب", "ثريد"):
        _stories = [
            "حكمة اليوم: من أراد صعود الجبل، فلا يشتكي من ثقل الحذاء.",
            "ثريد سريع: 3 أشياء تضيع وقتك بدون فائدة — المقارنة، التسويف، وإرضاء الجميع.",
            "قصة قصيرة: سئل حكيم من هو أسعد الناس؟ قال: من قنع بما لديه وسعى لغده.",
        ]
        await sa(message, f"<blockquote>{_ce('doc')} <b>{t}</b></blockquote>\n{_ce('arrows_purple')} {random.choice(_stories)}")
        return True

    if norm in ("افلام", "اطربني", "اغاني", "ميمز"):
        _replies = {
            "افلام": "جرب تكتب فيلمك المفضل في البحث أو استمتع بسهرة هادئة الليلة!",
            "اطربني": "اكتب <code>اوامر ميوزك</code> أو <code>بحث + اسم الأغنية</code> وشغّل اللي يعجبك!",
            "اغاني": "اكتب <code>بحث + اسم الأغنية</code> لتحميلها فوراً!",
            "ميمز": "أحياناً القروب نفسه أحلى من أي ميمز!",
        }
        await sa(message, f"{_ce('sparkle')} {_replies.get(norm, '')}")
        return True

    if norm.startswith("زخرف "):
        _name = t.split(" ", 1)[1].strip()[:40]
        if _name:
            _styles = [f"𓆩 {_name} 𓆪", f"꧁༺ {_name} ༻꧂", f"『 {_name} 』", f"╰─▸ {_name} ◂─╯", f"✦ {_name} ✦"]
            await sa(message, f"<blockquote>{_ce('sparkle')} <b>زخرفة الاسم</b></blockquote>\n" + "\n".join(f"{_ce('dot_lime')} <code>{sn(s)}</code>" for s in _styles))
            return True

    if norm.startswith("معنى "):
        _nm = t.split(" ", 1)[1].strip()[:30]
        _meanings = ["النقاء والسمو والوفاء", "القوة والعزيمة والإصرار", "الجمال والرفعة والأمل", "الحكمة والاتزان والذكاء"]
        await sa(message, f"{_ce('info')} معنى <b>{sn(_nm)}</b>: {random.choice(_meanings)}.")
        return True

    if norm.startswith("العمر "):
        _yr_s = norm.split(" ", 1)[1].strip()
        if _yr_s.isdigit():
            _yr = int(_yr_s)
            _cur_yr = datetime.now(timezone.utc).year
            if 1920 <= _yr <= _cur_yr:
                await sa(message, f"{_ce('clock_24')} عمرك تقريباً: <b>{_cur_yr - _yr} سنة</b>")
                return True

    if norm in ("نسبه الحب", "تحبه", "نسبه الغباء", "نسبه انوثتها", "نسبه رجولته") and message.reply_to_message and message.reply_to_message.from_user:
        if cid in _FUN_DISABLED_CHATS:
            return True
        _tu = message.reply_to_message.from_user
        lbl_map = {
            "نسبه الحب": "نسبة الحب",
            "تحبه": "نسبة محبتك له",
            "نسبه الغباء": "نسبة الغباء",
            "نسبه انوثتها": "نسبة الأنوثة",
            "نسبه رجولته": "نسبة الرجولة",
        }
        await sa(message, f"{_ce('heart' if 'حب' in norm else 'sparkle')} {lbl_map[norm]} لـ <b>{sn(_tu.full_name)}</b>: <b>{random.randint(5, 100)}%</b>")
        return True

    if norm in ("شبيهي", "شبيهتي"):
        _look = ["القمر", "أسد", "بطل أفلام", "شخصية أنمي هادئة", "نجم سينمائي"]
        await sa(message, f"{_ce('star_gold')} شبيهك اليوم: <b>{random.choice(_look)}</b>!")
        return True

    if norm == "صيح" or norm.startswith("صيح "):
        target_lbl = sn(t.split(" ", 1)[1].strip()[:30]) if " " in norm else "يا جماعة"
        await sa(message, f"{_ce('bell_new')} <b>{target_lbl}!! اصحوووا!!</b>")
        return True

    if norm == "اهديه" and message.reply_to_message and message.reply_to_message.from_user:
        _tu = message.reply_to_message.from_user
        _gifts = ["وردة حمراء", "فنجان قهوة", "خاتم ألماس", "سيارة فخمة", "تاج ذهب"]
        await sa(message, f"{_ce('vip')} أهديت <b>{sn(_tu.full_name)}</b>: <b>{random.choice(_gifts)}</b>!")
        return True

    if norm in ("شرايك في افتاري", "افتاره"):
        await sa(message, f"{_ce('sparkle')} أفتار فخم وذوقه راقي جداً!")
        return True

    if norm == "من ضافني":
        await sa(message, f"{_ce('info')} لا يتوفر سجل الإضافة المباشر لهذه الرسالة حالياً.")
        return True

    return False
