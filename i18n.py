"""Centralized persistent multi-language (Arabic / English / Brazilian Portuguese) helper.

Stores user_langs and group_langs inside spam_title_bot.db so cloud_sync.py automatically
backs up and restores language preferences across restarts and redeploys.
"""
from __future__ import annotations

import os
import sqlite3
import threading
from pathlib import Path

SUPPORTED_LANGS = ("ar", "en", "pt")
DEFAULT_LANG = "ar"

LANG_LABELS = {
    "ar": "العربية",
    "en": "English",
    "pt": "Português (BR)",
}

LANG_FLAGS = {
    "ar": "SA",
    "en": "US",
    "pt": "BR",
}

_lock = threading.Lock()
_user_cache: dict[int, str] = {}
_group_cache: dict[int, str] = {}
_inited = False


def _db_path() -> Path:
    return Path(os.getenv("DB_PATH", "spam_title_bot.db"))


def _norm_lang(lang: str | None) -> str:
    l = (lang or "").strip().lower()
    if l in ("pt-br", "pt_br", "br", "portuguese", "brazilian", "برازيلي", "برتغالي"):
        return "pt"
    if l in ("english", "انجليزي", "إنجليزي"):
        return "en"
    if l in ("arabic", "عربي", "عربية", "العربية"):
        return "ar"
    return l if l in SUPPORTED_LANGS else DEFAULT_LANG


def _ensure_tables() -> None:
    global _inited
    if _inited:
        return
    with _lock:
        if _inited:
            return
        try:
            with sqlite3.connect(str(_db_path()), timeout=10) as conn:
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS user_langs ("
                    "user_id INTEGER PRIMARY KEY, "
                    "lang TEXT NOT NULL DEFAULT 'ar')"
                )
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS group_langs ("
                    "chat_id INTEGER PRIMARY KEY, "
                    "lang TEXT NOT NULL DEFAULT 'ar')"
                )
                conn.commit()
            _inited = True
        except Exception:
            pass


def get_user_lang(user_id: int | None) -> str:
    if not user_id:
        return DEFAULT_LANG
    uid = int(user_id)
    if uid in _user_cache:
        return _user_cache[uid]
    _ensure_tables()
    try:
        with sqlite3.connect(str(_db_path()), timeout=10) as conn:
            row = conn.execute("SELECT lang FROM user_langs WHERE user_id = ?", (uid,)).fetchone()
        lang = _norm_lang(row[0]) if row else DEFAULT_LANG
        _user_cache[uid] = lang
        return lang
    except Exception:
        return DEFAULT_LANG


def set_user_lang(user_id: int, lang: str) -> str:
    uid = int(user_id)
    norm = _norm_lang(lang)
    _ensure_tables()
    try:
        with sqlite3.connect(str(_db_path()), timeout=10) as conn:
            conn.execute(
                "INSERT INTO user_langs (user_id, lang) VALUES (?, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET lang = excluded.lang",
                (uid, norm),
            )
            conn.commit()
    except Exception:
        pass
    _user_cache[uid] = norm
    return norm


def has_group_lang(chat_id: int) -> bool:
    cid = int(chat_id)
    if cid in _group_cache:
        return True
    _ensure_tables()
    try:
        with sqlite3.connect(str(_db_path()), timeout=10) as conn:
            row = conn.execute("SELECT lang FROM group_langs WHERE chat_id = ?", (cid,)).fetchone()
        if row:
            _group_cache[cid] = _norm_lang(row[0])
            return True
    except Exception:
        pass
    return False


def get_group_lang(chat_id: int | None, fallback_user_id: int | None = None) -> str:
    if not chat_id:
        return get_user_lang(fallback_user_id)
    cid = int(chat_id)
    if cid in _group_cache:
        return _group_cache[cid]
    _ensure_tables()
    try:
        with sqlite3.connect(str(_db_path()), timeout=10) as conn:
            row = conn.execute("SELECT lang FROM group_langs WHERE chat_id = ?", (cid,)).fetchone()
        if row:
            lang = _norm_lang(row[0])
            _group_cache[cid] = lang
            return lang
    except Exception:
        pass
    return get_user_lang(fallback_user_id) if fallback_user_id else DEFAULT_LANG


def set_group_lang(chat_id: int, lang: str) -> str:
    cid = int(chat_id)
    norm = _norm_lang(lang)
    _ensure_tables()
    try:
        with sqlite3.connect(str(_db_path()), timeout=10) as conn:
            conn.execute(
                "INSERT INTO group_langs (chat_id, lang) VALUES (?, ?) "
                "ON CONFLICT(chat_id) DO UPDATE SET lang = excluded.lang",
                (cid, norm),
            )
            conn.commit()
    except Exception:
        pass
    _group_cache[cid] = norm
    return norm


def inherit_group_lang_from_user(chat_id: int, adder_user_id: int | None) -> str:
    """When added to a group, inherit the adding user's DM language if group has none set yet."""
    if not adder_user_id:
        return get_group_lang(chat_id)
    user_lang = get_user_lang(adder_user_id)
    if not has_group_lang(chat_id):
        return set_group_lang(chat_id, user_lang)
    return get_group_lang(chat_id)


def get_lang(chat_id: int | None, user_id: int | None = None, is_private: bool = False) -> str:
    if is_private:
        return get_user_lang(user_id or chat_id)
    return get_group_lang(chat_id, fallback_user_id=None)


# Core localized strings dictionary used across spam_title_bot, music_bot, and vc_player.
TEXTS: dict[str, dict[str, str]] = {
    # Language picker
    "lang_title_dm": {
        "ar": "اختر لغة البوت (تُطبَّق في الخاص وعند إضافته لأي مجموعة):",
        "en": "Choose the bot language (applies in private chat and when added to groups):",
        "pt": "Escolha o idioma do bot (aplica no privado e ao adicioná-lo a grupos):",
    },
    "lang_title_group": {
        "ar": "اختر لغة البوت في هذه المجموعة:",
        "en": "Choose the bot language for this group:",
        "pt": "Escolha o idioma do bot neste grupo:",
    },
    "lang_saved_dm": {
        "ar": "تم تغيير لغة البوت إلى <b>العربية</b>.",
        "en": "Bot language changed to <b>English</b>.",
        "pt": "Idioma do bot alterado para <b>Português (BR)</b>.",
    },
    "lang_saved_group": {
        "ar": "تم تغيير لغة المجموعة إلى <b>العربية</b>.",
        "en": "Group language changed to <b>English</b>.",
        "pt": "Idioma do grupo alterado para <b>Português (BR)</b>.",
    },
    "lang_btn": {
        "ar": "اللغة / Language",
        "en": "Language / اللغة",
        "pt": "Idioma / Language",
    },
    "back_menu": {
        "ar": "رجوع للقائمة",
        "en": "Back to Menu",
        "pt": "Voltar ao Menu",
    },
    "admin_only": {
        "ar": "هذا الأمر للمشرفين فقط.",
        "en": "This command is for admins only.",
        "pt": "Este comando é apenas para administradores.",
    },
    "panel_admin_only": {
        "ar": "لوحة التحكم للمشرفين فقط.",
        "en": "The control panel is for admins only.",
        "pt": "O painel de controle é apenas para administradores.",
    },
    "cancelled": {
        "ar": "تم إلغاء العملية الحالية.",
        "en": "Current action cancelled.",
        "pt": "Ação atual cancelada.",
    },
    "group_welcome_added": {
        "ar": "تم تفعيل <b>{bot}</b> في المجموعة بنجاح!\nاكتب <code>/panel</code> للوحة التحكم أو <code>/lang</code> لتغيير اللغة، أو <code>/music</code> لأوامر الميوزك.",
        "en": "<b>{bot}</b> is now active in this group!\nUse <code>/panel</code> for the control panel, <code>/lang</code> to change language, or <code>/music</code> for music commands.",
        "pt": "<b>{bot}</b> está ativo neste grupo!\nUse <code>/panel</code> para o painel, <code>/lang</code> para mudar o idioma ou <code>/music</code> para comandos de música.",
    },
    # Music / Shazam
    "share_btn": {
        "ar": "شاركها",
        "en": "Share",
        "pt": "Compartilhar",
    },
    "cancel_btn": {
        "ar": "الغاء",
        "en": "Cancel",
        "pt": "Cancelar",
    },
    "search_results": {
        "ar": "نتائج البحث ← {q}",
        "en": "Search Results ← {q}",
        "pt": "Resultados da Busca ← {q}",
    },
    "no_results": {
        "ar": "ما لقيتش نتائج لـ <code>{q}</code>.",
        "en": "No results found for <code>{q}</code>.",
        "pt": "Nenhum resultado encontrado para <code>{q}</code>.",
    },
    "shazam_working": {
        "ar": "جارٍ التعرّف على الأغنية من الصوت...",
        "en": "Identifying the song from audio...",
        "pt": "Identificando a música pelo áudio...",
    },
    "shazam_miss": {
        "ar": "لم يتم التعرّف على الأغنية.",
        "en": "Could not identify the song.",
        "pt": "Não foi possível identificar a música.",
    },
    "yt_audio_loading": {
        "ar": "جارٍ جلب الصوت MP3 من يوتيوب...",
        "en": "Fetching MP3 audio from YouTube...",
        "pt": "Baixando áudio MP3 do YouTube...",
    },
    "yt_audio_fail": {
        "ar": "تعذّر جلب الصوت من رابط يوتيوب حالياً.",
        "en": "Could not fetch audio from this YouTube link right now.",
        "pt": "Não foi possível baixar o áudio deste link do YouTube agora.",
    },
    "yt_video_fail": {
        "ar": "تعذّر جلب فيديو يوتيوب حالياً.",
        "en": "Could not fetch YouTube video right now.",
        "pt": "Não foi possível baixar o vídeo do YouTube agora.",
    },
    # Voice Chat
    "vc_track": {
        "ar": "المقطع",
        "en": "Track",
        "pt": "Faixa",
    },
    "vc_duration": {
        "ar": "المدة",
        "en": "Duration",
        "pt": "Duração",
    },
    "vc_requested": {
        "ar": "بطلب",
        "en": "Requested by",
        "pt": "Pedido por",
    },
    "vc_queued_pos": {
        "ar": "أُضيف لقائمة الانتظار (#{pos})",
        "en": "Added to queue (#{pos})",
        "pt": "Adicionado à fila (#{pos})",
    },
    "vc_ended": {
        "ar": "انتهى البثّ وغادر المساعد المكالمة بهدوء.",
        "en": "Stream ended and assistant left the call.",
        "pt": "Transmissão encerrada e o assistente saiu da chamada.",
    },
    "vc_preparing": {
        "ar": "جارٍ تجهيز المساعد والمقطع...",
        "en": "Preparing assistant and track...",
        "pt": "Preparando o assistente e a faixa...",
    },
    "vc_usage": {
        "ar": "<b>الاستخدام :</b> <code>تشغيل</code> + اسم الأغنية أو الرابط\nأو ردّ على أي ملف <b>صوتي / بصمة / فيديو</b> بكلمة <code>تشغيل</code>",
        "en": "<b>Usage:</b> <code>تشغيل</code> / <code>play</code> + song name or link\nOr reply to any <b>audio / voice / video</b> file.",
        "pt": "<b>Uso:</b> <code>تشغيل</code> / <code>play</code> + nome da música ou link\nOu responda a qualquer arquivo de <b>áudio / voz / vídeo</b>.",
    },
    "vc_no_call": {
        "ar": "لم يتم العثور على مكالمة نشطة — يرجى بدء المكالمة أولاً.",
        "en": "No active voice chat found — please start one first.",
        "pt": "Nenhuma chamada de voz ativa — inicie uma primeiro.",
    },
    "vc_stopped": {
        "ar": "تم إيقاف البثّ والخروج من المكالمة.",
        "en": "Playback stopped and left the voice chat.",
        "pt": "Reprodução parada e saída da chamada de voz.",
    },
    "vc_skipped": {
        "ar": "تم تخطي المقطع.",
        "en": "Track skipped.",
        "pt": "Faixa pulada.",
    },
    "vc_paused": {
        "ar": "تم إيقاف البثّ مؤقتاً.",
        "en": "Playback paused.",
        "pt": "Reprodução pausada.",
    },
    "vc_resumed": {
        "ar": "تم استكمال البثّ.",
        "en": "Playback resumed.",
        "pt": "Reprodução retomada.",
    },
    "vc_muted": {
        "ar": "تم كتم الصوت.",
        "en": "Muted.",
        "pt": "Silenciado.",
    },
    "vc_unmuted": {
        "ar": "تم إلغاء كتم الصوت.",
        "en": "Unmuted.",
        "pt": "Som ativado.",
    },
    "vc_replayed": {
        "ar": "تمت إعادة المقطع من البداية.",
        "en": "Track restarted from the beginning.",
        "pt": "Faixa reiniciada do início.",
    },
    "vc_queue_empty": {
        "ar": "قائمة الانتظار فارغة.",
        "en": "The queue is empty.",
        "pt": "A fila está vazia.",
    },
    "vc_queue_title": {
        "ar": "قائمة الانتظار ({count}):",
        "en": "Queue ({count}):",
        "pt": "Fila ({count}):",
    },
    "vc_connect_fail": {
        "ar": "تعذّر ربط بثّ الصوت في المكالمة بعد 3 محاولات.",
        "en": "Failed to connect audio stream after 3 attempts.",
        "pt": "Falha ao conectar o áudio na chamada após 3 tentativas.",
    },
}


def t(key: str, lang: str = "ar", **kwargs) -> str:
    norm = _norm_lang(lang)
    entry = TEXTS.get(key)
    if not entry:
        return key
    raw = entry.get(norm) or entry.get("ar") or key
    if kwargs:
        try:
            return raw.format(**kwargs)
        except Exception:
            return raw
    return raw
