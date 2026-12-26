"""rain_hub.py — Exact Rain / مسلم-style Arabic Command Hub (v145) for BanShield AI."""
from __future__ import annotations

import random
from urllib.parse import quote_plus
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
_GROUP_RANKS: dict[int, dict[str, dict[int, str]]] = {}  # chat_id -> role_key -> {user_id: full_name}
_GROUP_BANS: dict[int, set[int]] = {}
_GROUP_MUTES: dict[int, set[int]] = {}
_GROUP_BLOCKED_WORDS: dict[int, set[str]] = {}
_GROUP_BLOCKED_STICKERS: dict[int, set[str]] = {}
_GROUP_ADDED_CMDS: dict[int, dict[str, str]] = {}
_CUSTOM_ID_TEXT: dict[int, str] = {}
_REQUIRED_CHANNELS: dict[int, list[str]] = {}
_GENERIC_FLAGS: dict[int, dict[str, bool]] = {}
_DOWNLOAD_DISABLED_CHATS: set[int] = set()
_ROLE_KEY_MAP = {
    "مالك اساسي": "super_owner",
    "مالك": "owner",
    "منشئ": "creator_rank",
    "مدير": "manager",
    "ادمن": "admin_rank",
}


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
            + f"{_ce('admin')} <b>أهلاً بك عزيزي</b>\n"
            + f"{_ce('arrows_purple')} <b>قائمة اوامر الادمنيه</b>\n{_DIV}\n"
            + f"{_ce('crown_new')} <b>اوامر الرفع والتنزيل :</b>\n"
            + "• رفع - تنزيل مالك اساسي\n"
            + "• رفع - تنزيل مالك\n"
            + "• رفع - تنزيل مشرف\n"
            + "• رفع - تنزيل منشئ\n"
            + "• رفع - تنزيل مدير\n"
            + "• رفع - تنزيل ادمن\n"
            + "• رفع - تنزيل مميز\n"
            + "• تنزيل الكل - لازاله جميع الرتب اعلاه\n"
            + f"{_DIV}\n"
            + f"{_ce('trash_bin')} <b>اوامر المسح :</b>\n"
            + "• مسح الكل\n"
            + "• مسح المنشئين\n"
            + "• مسح المدراء\n"
            + "• مسح المالكين\n"
            + "• مسح الادمنيه\n"
            + "• مسح المميزين\n"
            + "• مسح المحظورين\n"
            + "• مسح المكتومين\n"
            + "• مسح قائمه المنع\n"
            + "• مسح الردود\n"
            + "• مسح الاوامر المضافه\n"
            + "• مسح + عدد\n"
            + "• مسح بالرد\n"
            + "• مسح الايدي\n"
            + "• مسح الترحيب\n"
            + "• مسح الرابط\n"
            + f"{_DIV}\n"
            + f"{_ce('ban_red')} <b>اوامر الطرد والحظر :</b>\n"
            + "• تقييد + الوقت\n"
            + "• حظر\n"
            + "• طرد\n"
            + "• كتم\n"
            + "• تقييد\n"
            + "• الغاء الحظر\n"
            + "• الغاء الكتم\n"
            + "• فك التقييد\n"
            + "• رفع القيود\n"
            + "• منع بالرد\n"
            + "• الغاء منع بالرد\n"
            + "• طرد البوتات\n"
            + "• طرد المحذوفين\n"
            + "• كشف البوتات"
        )
    if page == 2:
        return (
            hdr
            + f"{_ce('gears_blue')} <b>اهلا بك في قائمة اوامر الاعدادات :</b>\n{_DIV}\n"
            + f"{_ce('info')} <b>اوامر رؤية الاعدادات :</b>\n"
            + "• الرابط\n"
            + "• المالكين\n"
            + "• المالكين الاساسين\n"
            + "• المنشئين\n"
            + "• الادمنيه\n"
            + "• المدراء\n"
            + "• المميزين\n"
            + "• المحظورين\n"
            + "• القوانين\n"
            + "• المكتومين\n"
            + "• معلوماتي\n"
            + "• الحمايه\n"
            + "• الاعدادت\n"
            + "• المجموعه\n"
            + f"{_DIV}\n"
            + f"{_ce('gear_silver')} <b>اوامر وضع الاعدادات :</b>\n"
            + "• اضف رابط = بخاص البوت\n"
            + "• مسح الرابط\n"
            + "• انشاء رابط\n"
            + "• ضع الترحيب\n"
            + "• ضع قوانين\n"
            + "• ضع رابط\n"
            + "• اضف امر\n"
            + "• تعيين الايدي\n"
            + "• اضف قناه (باليوزر ، بالايدي)\n"
            + "• حذف قناه (باليوزر ، بالايدي)\n"
            + f"{_DIV}\n"
            + f"{_ce('download_blue')} <b>اوامر التحميل :</b>\n"
            + "• تفعيل - تعطيل التحميل\n"
            + "- لليوتيوب\n"
            + "• بحث + اسم الاغنيه\n"
            + "- للتيك توك\n"
            + "• تيك + الرابط\n"
            + "- للساوند\n"
            + "• ساوند + الرابط"
        )
    if page == 3:
        return (
            hdr
            + f"{_ce('lock_shield')} <b>اهلا بك في قائمة القفل والفتح - التفعيل والتعطيل :</b>\n{_DIV}\n"
            + f"{_ce('stop_oct')} <b>اوامر القفل والفتح :</b>\n"
            + "• قفل - فتح جمثون\n"
            + "• قفل - فتح السب\n"
            + "• قفل - فتح الايرانيه\n"
            + "• قفل - فتح الكتابه\n"
            + "• قفل - فتح الاباحي\n"
            + "• قفل - فتح تعديل الميديا\n"
            + "• قفل - فتح التعديل\n"
            + "• قفل - فتح الفيديو\n"
            + "• قفل - فتح الصور\n"
            + "• قفل - فتح الملصقات\n"
            + "• قفل - فتح المتحركه\n"
            + "• قفل - فتح الدردشه\n"
            + "• قفل - فتح الروابط\n"
            + "• قفل - فتح التاك\n"
            + "• قفل - فتح البوتات\n"
            + "• قفل - فتح المعرفات\n"
            + "• قفل البوتات بالطرد\n"
            + "• قفل - فتح الكلايش\n"
            + "• قفل - فتح التكرار\n"
            + "• قفل - فتح التوجيه\n"
            + "• قفل - فتح الانلاين\n"
            + "• قفل - فتح الجهات\n"
            + "• قفل - فتح الكل\n"
            + "• قفل - فتح الدخول\n"
            + "• قفل - فتح الصوت\n"
            + "• قفل - فتح التوجيه بالتقييد\n"
            + "• قفل - فتح الروابط بالتقييد\n"
            + "• قفل - فتح المتحركه بالتقييد\n"
            + "• قفل - فتح الصور بالتقييد\n"
            + "• قفل - فتح الفيديو بالتقييد\n"
            + f"{_DIV}\n"
            + f"{_ce('bolt_blue')} <b>اوامر التفعيل والتعطيل :</b>\n"
            + "• تفعيل - تعطيل ضافني\n"
            + "• تفعيل - تعطيل الاذكار\n"
            + "• تفعيل - تعطيل الثنائي\n"
            + "• تفعيل - تعطيل افتاري\n"
            + "• تفعيل - تعطيل التسليه\n"
            + "• تفعيل - تعطيل الكت\n"
            + "• تفعيل - تعطيل الترحيب\n"
            + "• تفعيل - تعطيل الردود\n"
            + "• تفعيل - تعطيل الانذار\n"
            + "• تفعيل - تعطيل التحذير\n"
            + "• تفعيل - تعطيل الايدي\n"
            + "• تفعيل - تعطيل الرابط\n"
            + "• تفعيل - تعطيل اطردني\n"
            + "• تفعيل - تعطيل الحظر\n"
            + "• تفعيل - تعطيل الرفع\n"
            + "• تفعيل - تعطيل التنزيل\n"
            + "• تفعيل - تعطيل التحويل\n"
            + "• تفعيل - تعطيل الحمايه\n"
            + "• تفعيل - تعطيل المنشن\n"
            + "• تفعيل - تعطيل وضع الاقتباسات\n"
            + "• تفعيل - تعطيل الخدميه\n"
            + "• تفعيل - تعطيل اليوتيوب\n"
            + "• تفعيل - تعطيل الايدي بالصوره\n"
            + "• تفعيل - تعطيل التحقق\n"
            + "• تفعيل - تعطيل ردود السورس"
        )
    if page == 4:
        if not is_dev:
            return (
                hdr
                + f"⇜ اوامر ما تستفيد منها تخص المطور فقط\n"
                + f"⇜ لا تصير فضولي وقفّلها\n"
                + f"{_DIV}\n"
                + f"{_ce('crown_gold')} <i>{sn(_bot_name())}</i>"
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
            + f"{_ce('fireworks')} <b>• اهلا بك عزيزي</b>\n"
            + f"- اوامر التسليه :\n{_DIV}\n"
            + f"{_ce('star_gold')} <b>- اوامر تسلية تظهر بالايدي :</b>\n"
            + "• رفع - تنزيل : هطف : الهطوف\n"
            + "• رفع - تنزيل : بثر : البثرين\n"
            + "• رفع - تنزيل : حمار : الحمير\n"
            + "• رفع - تنزيل : كلب : الكلاب\n"
            + "• رفع - تنزيل : كلبه : الكلبات\n"
            + "• رفع - تنزيل : عتوي : العتوين\n"
            + "• رفع - تنزيل : عتويه : العتويات\n"
            + "• رفع - تنزيل : لحجي : اللحوج\n"
            + "• رفع - تنزيل : لحجيه : اللحجيات\n"
            + "• رفع - تنزيل : خروف : الخرفان\n"
            + "• رفع - تنزيل : خفيفه : الخفيفات\n"
            + "• رفع - تنزيل : خفيف : الخفيفين\n"
            + "• رفع بقلبي : تنزيل من قلبي\n"
            + f"{_DIV}\n"
            + f"{_ce('badge_gold')} <b>للقروب:</b>\n"
            + "رفع + اسم اختياري\n"
            + "• مسح رتب التسليه\n"
            + "• رتب التسليه\n"
            + "• تعطيل التسليه\n"
            + f"{_DIV}\n"
            + f"{_ce('crown_new')} <b>للعام:</b>\n"
            + "• رفع عام + اسم اختياري\n"
            + "• رتب التسليه عام\n"
            + "• مسح رتب التسليه\n"
            + f"{_DIV}\n"
            + f"{_ce('heart')} • طلاق - زواج\n"
            + "• زوجي - زوجتي\n"
            + "• تتزوجني\n"
            + f"{_DIV}\n"
            + f"{_ce('stop_hand')} • اكتموه (تصويت)\n"
            + "• تعطيل - تفعيل : اكتموه\n"
            + "• تعطيل - تفعيل : زوجني"
        )
    return (
        hdr
        + f"{_ce('diamond')} <b>• اهلا بك عزيزي</b>\n"
        + f"- اوامر الخدميه :\n{_DIV}\n"
        + f"{_ce('heart')} • نسبه الحب\n"
        + f"{_ce('sparkle')} • نسبه الغباء - بالرد\n"
        + f"{_ce('heart')} • تحبه - بالرد\n"
        + f"{_ce('tg_plane')} • ارسل + الكلام + اليوزر زاجل\n"
        + f"{_ce('bell_new')} • صيح\n"
        + f"{_ce('bell_new')} • صيح + اليوزر يزعجه خاص\n"
        + f"{_ce('star_gold')} • شبيهي - شبيهتي\n"
        + f"{_ce('vip')} • اهديه بالرد\n"
        + f"{_ce('vip')} • اهديه + يوزر الشخص\n"
        + f"{_ce('sparkle')} • شرايك في افتاري\n"
        + f"{_ce('info')} • افتاره بالرد\n"
        + f"{_ce('info')} • البايو بالرد\n"
        + f"{_ce('owner')} • اضف رد المالك\n"
        + f"{_ce('fireworks')} • افلام\n"
        + f"{_ce('sparkle')} • نسبه انوثتها - بالرد\n"
        + f"{_ce('bolt_blue')} • نسبه رجولته - بالرد\n"
        + f"{_ce('ai')} • البوت السحري\n"
        + f"{_ce('globe_new')} • قوقل + كلام البحث\n"
        + f"{_ce('download_blue')} • تطبيق + اسم التطبيق\n"
        + f"{_ce('download_blue')} • تحميل لعبه + اسم اللعبه\n"
        + f"{_ce('info')} • معنى + اسمك\n"
        + f"{_ce('clock_24')} • العمر + عمرك\n"
        + f"{_ce('sparkle')} • زخرف + اسمك\n"
        + f"{_ce('globe_new')} • ترجم عربي + الكلام\n"
        + f"{_ce('globe_new')} • ترجم انقليزي + الكلام\n"
        + f"{_ce('moon_new')} • قران\n"
        + f"{_ce('moon_new')} • اذكار\n"
        + f"{_ce('doc')} • شعر ، قصائد\n"
        + f"{_ce('doc')} • اقتباسات\n"
        + f"{_ce('doc')} • ثريد\n"
        + f"{_ce('doc')} • قصص ، كتب\n"
        + f"{_ce('music_note')} • اطربني\n"
        + f"{_ce('music_note')} • اغاني\n"
        + f"{_ce('sparkle')} • هيدرات\n"
        + f"{_ce('sparkle')} • جداريات\n"
        + f"{_ce('fireworks')} • ميمز\n"
        + f"{_ce('fireworks')} • ايدت\n"
        + f"{_ce('star_gold')} • قيفات (اطفال ، رومنسيه ، كوكسال ، كيبوب ، عيال ، بنات )\n"
        + f"{_ce('star_gold')} • افتارات (بنات ، عيال ، فنانين ، تطقيم ، كيبوب ، انمي)\n"
        + f"{_ce('dev_coder')} • نادي المطور\n"
        + f"{_ce('dev_coder')} • تفعيل كليشة المطور : الافتار والبايو\n"
        + f"{_ce('info')} • من ضافني\n"
        + f"{_ce('bolt_blue')} • اضف رد أنلاين\n"
        + f"{_ce('bolt_blue')} • اضف رد متعدد\n"
        + f"{_DIV}\n"
        + f"{_ce('download_blue')} <b>التحميل :</b>\n"
        + "• ساوند + الرابط\n"
        + "• تيك + الرابط\n"
        + "• تويتر + الرابط\n"
        + "• تحويل الصيغ :\n"
        + "صوت - تحويل - متحركه - بصمه\n"
        + "تحويل : بالرد على الفيديو"
    )


def _build_cmds_kb(active: int = 0) -> InlineKeyboardMarkup:
    btn = _ctx["btn"]

    def _lbl(n: int) -> str:
        return f"({_NUM_CIRCLES[n - 1]})" if active == n else _NUM_CIRCLES[n - 1]

    rows = [
        [
            btn(_lbl(1), style="primary" if active != 1 else None, callback_data="rcmd:1"),
            btn(_lbl(2), style="primary" if active != 2 else None, callback_data="rcmd:2"),
            btn(_lbl(3), style="primary" if active != 3 else None, callback_data="rcmd:3"),
        ],
        [
            btn(_lbl(4), style="primary" if active != 4 else None, callback_data="rcmd:4"),
            btn(_lbl(5), style="primary" if active != 5 else None, callback_data="rcmd:5"),
            btn(_lbl(6), style="primary" if active != 6 else None, callback_data="rcmd:6"),
        ],
        [
            btn("القفل والفتح", style="success", callback_data="rcmd:locks:0"),
            btn("التفعيل والتعطيل", style="success", callback_data="rcmd:toggles"),
        ],
    ]
    ch_url = dev_commands.get_channel_url()
    if ch_url:
        rows.append([btn("قناة التحديثات", style="primary", url=ch_url)])
    rows.append([btn("إخفاء الأوامر", style="danger", callback_data="rcmd:hide")])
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
    rows.append([btn("القائمة الرئيسية", style="primary", callback_data="rcmd:home")])
    rows.append([btn("إخفاء الأمر", style="danger", callback_data="rcmd:hide")])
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
    rows.append([btn("القائمة الرئيسية", style="primary", callback_data="rcmd:home")])
    rows.append([btn("إخفاء الأمر", style="danger", callback_data="rcmd:hide")])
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
    await cb.answer()
    sev = _ctx.get("safe_edit_view")
    if callable(sev):
        await sev(cb.message, txt, kb)
    else:
        try:
            await cb.message.edit_text(txt, parse_mode="HTML", reply_markup=kb)
        except TelegramAPIError:
            pass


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
    await cb.answer("تم التحديث.")
    try:
        await cb.message.edit_reply_markup(reply_markup=_build_locks_kb(cid, pg))
    except TelegramAPIError:
        pass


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

    # Enforce per-group blocked stickers & words (from منع بالرد)
    if message.sticker and message.sticker.file_unique_id in _GROUP_BLOCKED_STICKERS.get(cid, set()):
        if not await _is_adm():
            try:
                await message.delete()
            except TelegramAPIError:
                pass
            return True
    _g_bw = _GROUP_BLOCKED_WORDS.get(cid)
    if _g_bw and not norm.startswith(("منع بالرد", "الغاء منع بالرد", "مسح قائمه المنع")) and not await _is_adm():
        _nl = norm.lower()
        if any(w in _nl for w in _g_bw):
            try:
                await message.delete()
            except TelegramAPIError:
                pass
            return True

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

    # View Role & Ban/Mute lists (المنشئين / المدراء / المحظورين / المكتومين)
    _view_role_map = {
        "المنشئين": ("creator_rank", "المنشئين"),
        "المدراء": ("manager", "المدراء"),
    }
    if norm in _view_role_map:
        rk, lbl = _view_role_map[norm]
        rmap = _GROUP_RANKS.get(cid, {}).get(rk, {})
        if not rmap:
            await sa(message, f"{_ce('info')} لا يوجد أعضاء في قائمة <b>{lbl}</b> حالياً.")
        else:
            lines = [f"{_ce('crown_new')} {sn(nm)} — <code>{u_id}</code>" for u_id, nm in list(rmap.items())[:30]]
            m = await sa(message, f"<blockquote>{_ce('crown_gold')} <b>قائمة {lbl}</b></blockquote>\n" + "\n".join(lines))
            sd(m, 35.0)
        return True

    if norm == "المحظورين":
        b_set = _GROUP_BANS.get(cid, set())
        if not b_set:
            await sa(message, f"{_ce('info')} لا يوجد محظورون مسجلون حالياً.")
        else:
            lines = [f"{_ce('ban_red')} <code>{u_id}</code>" for u_id in list(b_set)[:40]]
            await sa(message, f"<blockquote>{_ce('ban_red')} <b>المحظورين ({len(b_set)})</b></blockquote>\n" + "\n".join(lines))
        return True

    if norm == "المكتومين":
        m_set = _GROUP_MUTES.get(cid, set())
        if not m_set:
            await sa(message, f"{_ce('info')} لا يوجد مكتومون مسجلون حالياً.")
        else:
            lines = [f"{_ce('stop_hand')} <code>{u_id}</code>" for u_id in list(m_set)[:40]]
            await sa(message, f"<blockquote>{_ce('stop_hand')} <b>المكتومين ({len(m_set)})</b></blockquote>\n" + "\n".join(lines))
        return True

    if norm.startswith("اضف امر "):
        if not await _is_adm():
            return True
        body = t.split(" ", 2)[2].strip() if len(t.split(" ", 2)) >= 3 else ""
        if "|" not in body:
            await sa(message, f"{_ce('warn_yellow')} الصيغة: <code>اضف امر الكلمة | الرد</code>")
            return True
        k, v = body.split("|", 1)
        kn = k.strip().replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
        if kn and v.strip():
            _GROUP_ADDED_CMDS.setdefault(cid, {})[kn] = v.strip()[:1000]
            await sa(message, f"{_ce('check_circle_green')} تم إضافة الأمر: <b>{sn(k.strip())}</b>")
        return True

    if norm.startswith("تعيين الايدي "):
        if not await _is_adm():
            return True
        tpl = t.split(" ", 2)[2].strip()[:500]
        if tpl:
            _CUSTOM_ID_TEXT[cid] = tpl
            await sa(message, f"{_ce('check_circle_green')} تم تعيين قالب الآيدي بنجاح.")
        return True

    if norm.startswith("اضف قناه "):
        if not await _is_adm():
            return True
        ch = t.split(" ", 2)[2].strip()[:100]
        if ch:
            cl = _REQUIRED_CHANNELS.setdefault(cid, [])
            if ch not in cl:
                cl.append(ch)
            await sa(message, f"{_ce('channel_pill')} تم إضافة القناة: <code>{sn(ch)}</code>")
        return True

    if norm.startswith("حذف قناه "):
        if not await _is_adm():
            return True
        ch = t.split(" ", 2)[2].strip()[:100]
        cl = _REQUIRED_CHANNELS.get(cid, [])
        if ch in cl:
            cl.remove(ch)
            await sa(message, f"{_ce('trash_bin')} تم حذف القناة: <code>{sn(ch)}</code>")
        else:
            await sa(message, f"{_ce('info')} القناة غير موجودة في القائمة.")
        return True

    if norm in ("تفعيل التحميل", "تعطيل التحميل"):
        if not await _is_adm():
            return True
        is_on = norm.startswith("تفعيل")
        (_DOWNLOAD_DISABLED_CHATS.discard if is_on else _DOWNLOAD_DISABLED_CHATS.add)(cid)
        await sa(message, f"{_ce('check_circle_green' if is_on else 'off_red')} تم {'تفعيل' if is_on else 'تعطيل'} <b>التحميل</b>.")
        return True

    # Trigger group added commands if exact match
    if cid in _GROUP_ADDED_CMDS and norm in _GROUP_ADDED_CMDS[cid]:
        await sa(message, _GROUP_ADDED_CMDS[cid][norm])
        return True

    if norm in ("الحمايه", "الاعدادات", "الاعدادت"):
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
        "جمثون": "jmthon",
        "السب": "swears",
        "الايرانيه": "persian",
        "تعديل الميديا": "edit_media",
        "البوتات بالطرد": "bots_kick",
        "الانلاين": "inline",
        "التوجيه بالتقييد": "forward_restrict",
        "الروابط بالتقييد": "links_restrict",
        "المتحركه بالتقييد": "gifs_restrict",
        "الصور بالتقييد": "photos_restrict",
        "الفيديو بالتقييد": "videos_restrict",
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
        _extra_flags = {
            "ضافني", "الاذكار", "الثنائي", "افتاري", "الكت", "الردود",
            "الانذار", "التحذير", "الحظر", "التنزيل", "التحويل", "الحمايه",
            "المنشن", "وضع الاقتباسات", "الخدميه", "اليوتيوب",
            "الايدي بالصوره", "التحقق", "ردود السورس",
        }
        if tw in _extra_flags:
            _GENERIC_FLAGS.setdefault(cid, {})[tw] = is_on
            if tw == "الردود":
                dev_commands.STATE["group_replies_on"] = is_on
                dev_commands._save_state()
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

    # Extra Rank Promote / Demote (مالك اساسي / مالك / منشئ / مدير / ادمن / تنزيل الكل)
    if (norm.startswith("رفع ") or norm.startswith("تنزيل ")) and message.reply_to_message and message.reply_to_message.from_user:
        r_tail = norm.split(" ", 1)[1].strip()
        if r_tail in _ROLE_KEY_MAP:
            if cid in _PROMOTE_DISABLED_CHATS or not await _is_adm():
                return True
            tu = message.reply_to_message.from_user
            rk = _ROLE_KEY_MAP[r_tail]
            g_map = _GROUP_RANKS.setdefault(cid, {}).setdefault(rk, {})
            if norm.startswith("رفع "):
                g_map[tu.id] = tu.full_name
                await sa(message, f"{_ce('crown_gold')} تم رفع <b>{sn(tu.full_name)}</b> إلى <b>{r_tail}</b>.")
            else:
                g_map.pop(tu.id, None)
                await sa(message, f"{_ce('close_circle_red')} تم تنزيل <b>{sn(tu.full_name)}</b> من <b>{r_tail}</b>.")
            return True

    if norm == "تنزيل الكل" and message.reply_to_message and message.reply_to_message.from_user:
        if not await _is_adm():
            return True
        tu = message.reply_to_message.from_user
        for rk_dict in _GROUP_RANKS.get(cid, {}).values():
            rk_dict.pop(tu.id, None)
        db.remove_whitelist(cid, tu.id)
        try:
            await bot.promote_chat_member(
                chat_id=cid, user_id=tu.id,
                can_manage_chat=False, can_delete_messages=False,
                can_restrict_members=False, can_invite_users=False,
                can_pin_messages=False, can_manage_video_chats=False,
            )
        except TelegramAPIError:
            pass
        await sa(message, f"{_ce('close_circle_red')} تم تنزيل <b>{sn(tu.full_name)}</b> من جميع الرتب.")
        return True

    # Extra Delete (مسح ...) commands matching screenshot 1000088247/1000088248
    _clear_role_cmds = {
        "مسح المنشئين": ("creator_rank", "المنشئين"),
        "مسح المدراء": ("manager", "المدراء"),
        "مسح المالكين": ("owner", "المالكين"),
        "مسح الادمنيه": ("admin_rank", "الأدمنية"),
    }
    if norm in _clear_role_cmds:
        if not await _is_adm():
            return True
        rk, lbl = _clear_role_cmds[norm]
        cnt = len(_GROUP_RANKS.get(cid, {}).pop(rk, {}))
        await sa(message, f"{_ce('trash_bin')} تم مسح قائمة <b>{lbl}</b> (<code>{cnt}</code>).")
        return True

    if norm == "مسح المحظورين":
        if not await _is_adm():
            return True
        b_set = _GROUP_BANS.pop(cid, set())
        for uid_b in list(b_set)[:50]:
            try:
                await bot.unban_chat_member(cid, uid_b, only_if_banned=True)
            except TelegramAPIError:
                pass
        await sa(message, f"{_ce('trash_bin')} تم مسح المحظورين المسجلين (<code>{len(b_set)}</code>).")
        return True

    if norm == "مسح المكتومين":
        if not await _is_adm():
            return True
        m_set = _GROUP_MUTES.pop(cid, set())
        for uid_m in list(m_set)[:50]:
            try:
                await bot.restrict_chat_member(cid, uid_m, permissions=_full_chat_perms())
            except TelegramAPIError:
                pass
        await sa(message, f"{_ce('trash_bin')} تم مسح المكتومين المسجلين (<code>{len(m_set)}</code>).")
        return True

    if norm == "مسح قائمه المنع":
        if not await _is_adm():
            return True
        n_w = len(_GROUP_BLOCKED_WORDS.pop(cid, set()))
        n_s = len(_GROUP_BLOCKED_STICKERS.pop(cid, set()))
        await sa(message, f"{_ce('trash_bin')} تم مسح قائمة المنع (<code>{n_w + n_s}</code>).")
        return True

    if norm == "مسح الردود":
        if not await _is_adm():
            return True
        n_r = len(dev_commands.STATE["group_replies"].pop(str(cid), {}))
        dev_commands._save_state()
        await sa(message, f"{_ce('trash_bin')} تم مسح الردود (<code>{n_r}</code>).")
        return True

    if norm == "مسح الاوامر المضافه":
        if not await _is_adm():
            return True
        n_c = len(_GROUP_ADDED_CMDS.pop(cid, {}))
        await sa(message, f"{_ce('trash_bin')} تم مسح الأوامر المضافة (<code>{n_c}</code>).")
        return True

    if norm == "مسح الايدي":
        if not await _is_adm():
            return True
        _CUSTOM_ID_TEXT.pop(cid, None)
        await sa(message, f"{_ce('trash_bin')} تم مسح قالب الآيدي المخصص.")
        return True

    if norm == "مسح الكل":
        if not await _is_adm():
            return True
        _GROUP_RANKS.pop(cid, None)
        _GROUP_BLOCKED_WORDS.pop(cid, None)
        _GROUP_BLOCKED_STICKERS.pop(cid, None)
        _GROUP_ADDED_CMDS.pop(cid, None)
        _CUSTOM_ID_TEXT.pop(cid, None)
        _CUSTOM_LINKS.pop(cid, None)
        _FUN_RANKS.pop(cid, None)
        dev_commands.STATE["group_replies"].pop(str(cid), None)
        dev_commands._save_state()
        db.update_group_flag(cid, "welcome_text", "")
        for r in db.list_whitelist(cid, limit=200):
            db.remove_whitelist(cid, int(r["user_id"]))
        await sa(message, f"{_ce('trash_bin')} تم مسح جميع القوائم والإعدادات الفرعية في المجموعة.")
        return True

    # Block / Unblock by reply (منع بالرد / الغاء منع بالرد)
    if norm in ("منع بالرد", "الغاء منع بالرد") and message.reply_to_message:
        if not await _is_adm():
            return True
        rm = message.reply_to_message
        is_add = norm == "منع بالرد"
        if rm.sticker:
            s_set = _GROUP_BLOCKED_STICKERS.setdefault(cid, set())
            (s_set.add if is_add else s_set.discard)(rm.sticker.file_unique_id)
            await sa(message, f"{_ce('no_entry' if is_add else 'check_circle_green')} تم {'منع' if is_add else 'إلغاء منع'} الملصق بالرد.")
            return True
        w_txt = (rm.text or rm.caption or "").strip()
        if w_txt:
            wn = w_txt.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي").lower()
            w_set = _GROUP_BLOCKED_WORDS.setdefault(cid, set())
            (w_set.add if is_add else w_set.discard)(wn)
            await sa(message, f"{_ce('no_entry' if is_add else 'check_circle_green')} تم {'منع' if is_add else 'إلغاء منع'} النص بالرد.")
            return True

    # Kick deleted accounts (طرد المحذوفين)
    if norm == "طرد المحذوفين":
        if not await _is_adm():
            return True
        kicked = 0
        try:
            adms = await bot.get_chat_administrators(cid)
            for a in adms:
                if a.user and not (a.user.first_name or "").strip():
                    try:
                        await bot.ban_chat_member(cid, a.user.id)
                        await bot.unban_chat_member(cid, a.user.id)
                        kicked += 1
                    except TelegramAPIError:
                        pass
        except TelegramAPIError:
            pass
        await sa(
            message,
            f"{_ce('ban_red')} تم فحص وطرد <code>{kicked}</code> حساب محذوف (ملاحظة: Bot API يقتصر على القائمة المتاحة).",
        )
        return True

    # Bulk delete & single reply delete (مسح / مسح بالرد)
    if norm in ("مسح", "مسح بالرد") and message.reply_to_message:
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
                _GROUP_BANS.setdefault(cid, set()).add(tu.id)
                m = await sa(message, f"{_ce('ban_red')} تم حظر <b>{sn(tu.full_name)}</b>.")
            elif norm == "الغاء الحظر":
                await bot.unban_chat_member(cid, tu.id, only_if_banned=True)
                _GROUP_BANS.get(cid, set()).discard(tu.id)
                m = await sa(message, f"{_ce('check_circle_green')} تم إلغاء حظر <b>{sn(tu.full_name)}</b>.")
            elif norm == "طرد":
                await bot.ban_chat_member(cid, tu.id)
                await bot.unban_chat_member(cid, tu.id)
                m = await sa(message, f"{_ce('ban_red')} تم طرد <b>{sn(tu.full_name)}</b>.")
            elif norm == "كتم":
                await bot.restrict_chat_member(cid, tu.id, permissions=ChatPermissions(can_send_messages=False))
                _GROUP_MUTES.setdefault(cid, set()).add(tu.id)
                m = await sa(message, f"{_ce('stop_hand')} تم كتم <b>{sn(tu.full_name)}</b>.")
            else:
                await bot.restrict_chat_member(cid, tu.id, permissions=_full_chat_perms())
                _GROUP_MUTES.get(cid, set()).discard(tu.id)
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

    _plural_fun_map = {
        "الهطوف": "هطف", "البثرين": "بثر", "الحمير": "حمار",
        "الكلاب": "كلب", "الكلبات": "كلبه", "العتوين": "عتوي",
        "العتويات": "عتويه", "اللحوج": "لحجي", "اللحجيات": "لحجيه",
        "الخرفان": "خروف", "الخفيفات": "خفيفه", "الخفيفين": "خفيف",
    }
    if norm in _plural_fun_map:
        rk_target = _plural_fun_map[norm]
        gd = _FUN_RANKS.get(cid, {})
        matched = [sn(nm) for rk, nm in gd.values() if rk == rk_target]
        if not matched:
            await sa(message, f"{_ce('info')} لا يوجد أعضاء في قائمة <b>{norm}</b> حالياً.")
        else:
            await sa(message, f"<blockquote>{_ce('fireworks')} <b>قائمة {norm}</b></blockquote>\n" + "\n".join(f"{_ce('star_gold')} {n}" for n in matched[:30]))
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

    if norm.startswith("معني "):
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

    if norm in ("شرايك في افتاري", "افتاره", "افتاري"):
        tu = message.reply_to_message.from_user if (norm == "افتاره" and message.reply_to_message and message.reply_to_message.from_user) else user
        try:
            photos = await bot.get_user_profile_photos(tu.id, limit=1)
            if photos.total_count > 0 and photos.photos:
                await message.answer_photo(
                    photos.photos[0][-1].file_id,
                    caption=f"{_ce('sparkle')} <b>{sn(tu.full_name)}</b> — أفتار فخم وذوقه راقي جداً!",
                    parse_mode="HTML",
                )
                return True
        except TelegramAPIError:
            pass
        await sa(message, f"{_ce('info')} لا توجد صورة بروفايل ظاهرة لـ <b>{sn(tu.full_name)}</b>.")
        return True

    if norm.startswith("قوقل "):
        q = t.split(" ", 1)[1].strip()[:120]
        if q:
            await sa(message, f"{_ce('globe_new')} <b>بحث قوقل :</b>\nhttps://www.google.com/search?q={quote_plus(q)}")
            return True

    if norm.startswith("تطبيق "):
        q = t.split(" ", 1)[1].strip()[:100]
        if q:
            await sa(message, f"{_ce('download_blue')} <b>بحث تطبيق ({sn(q)}) :</b>\nhttps://play.google.com/store/search?q={quote_plus(q)}&c=apps")
            return True

    if norm.startswith("تحميل لعبه "):
        q = t.split(" ", 2)[2].strip()[:100]
        if q:
            await sa(message, f"{_ce('download_blue')} <b>تحميل لعبة ({sn(q)}) :</b>\nhttps://play.google.com/store/search?q={quote_plus(q)}&c=games")
            return True

    if norm.startswith("ترجم عربي "):
        q = t.split(" ", 2)[2].strip()[:300]
        if q:
            await sa(message, f"{_ce('globe_new')} <b>ترجمة إلى العربية :</b>\nhttps://translate.google.com/?sl=auto&tl=ar&text={quote_plus(q)}")
            return True

    if norm.startswith("ترجم انقليزي ") or norm.startswith("ترجم انجليزي "):
        q = t.split(" ", 2)[2].strip()[:300]
        if q:
            await sa(message, f"{_ce('globe_new')} <b>Translation to English :</b>\nhttps://translate.google.com/?sl=auto&tl=en&text={quote_plus(q)}")
            return True

    if norm.startswith("ارسل "):
        body = t.split(" ", 1)[1].strip()[:400]
        await sa(message, f"<blockquote>{_ce('tg_plane')} <b>رسالة زاجل</b></blockquote>\n{_ce('arrows_purple')} {sn(body)}")
        return True

    if norm.startswith("اهديه ") and not message.reply_to_message:
        tgt = t.split(" ", 1)[1].strip()[:50]
        _gifts = ["وردة حمراء", "فنجان قهوة", "خاتم ألماس", "سيارة فخمة", "تاج ذهب"]
        await sa(message, f"{_ce('vip')} أهديت <b>{sn(tgt)}</b>: <b>{random.choice(_gifts)}</b>!")
        return True

    if norm == "البوت السحري":
        _magic = ["ايوه أكيد!", "غالباً لا.", "حاول بعدين!", "الفرصة ممتازة!", "مستحيل!"]
        await sa(message, f"{_ce('ai')} <b>البوت السحري يقول :</b> {random.choice(_magic)}")
        return True

    if norm == "نادي المطور":
        await sa(message, f"{_ce('crown_gold')} <a href=\"tg://user?id={dev_id}\">المطوّر</a> — تم توجيه ندائك!")
        return True

    if norm in ("هيدرات", "جداريات", "ايدت", "قيفات", "افتارات") or norm.startswith(("قيفات ", "افتارات ")):
        await sa(message, f"{_ce('sparkle')} قسم <b>{sn(t)}</b> جاهز — أرسل وصفك أو رابط البحث وسنضيف لك أفضل المقترحات.")
        return True

    if norm in ("اضف رد المالك", "اضف رد انلاين", "اضف رد متعدد", "تفعيل كليشه المطور"):
        if not await _is_adm():
            return True
        await sa(message, f"{_ce('info')} لإضافة رد مخصص استعمل: <code>اضف رد الكلمة | الرد</code> أو للمطوّر <code>اضف رد عام الكلمة | الرد</code>.")
        return True

    if norm == "من ضافني":
        await sa(message, f"{_ce('info')} لا يتوفر سجل الإضافة المباشر لهذه الرسالة حالياً.")
        return True


    # Helpful hints when a reply-only command is sent without replying
    _reply_only_cmds = {
        "حظر", "الغاء الحظر", "طرد", "كتم", "الغاء الكتم", "تقييد", "فك التقييد",
        "رفع مشرف", "تنزيل مشرف", "رفع مميز", "تنزيل مميز",
        "رفع مالك اساسي", "تنزيل مالك اساسي", "رفع مالك", "تنزيل مالك",
        "رفع منشئ", "تنزيل منشئ", "رفع مدير", "تنزيل مدير", "رفع ادمن", "تنزيل ادمن",
        "تنزيل الكل", "منع بالرد", "الغاء منع بالرد", "البايو", "زواج", "تتزوجني",
        "اكتموه", "نسبه الحب", "تحبه", "نسبه الغباء", "نسبه انوثتها", "نسبه رجولته", "اهديه",
    }
    if norm in _reply_only_cmds and not message.reply_to_message:
        await sa(message, f"{_ce('info')} رد على رسالة الشخص أولاً لتنفيذ: <b>{sn(t)}</b>")
        return True

    return False
