# ═══════════════════════════════════════════════════════════════
# main.py — SHAKIB TCP  |  TCP BOT
# © 2026 SHAKIB — All rights reserved
# ═══════════════════════════════════════════════════════════════

import asyncio
import time
import sys
import os
import json
try:
    from cfonts import render
except ImportError:
    def render(text, **kwargs):
        return str(text)

import  core as login_engine
import random




# ═══════════════════════════════════════════════════════════════
#   ★ نواة البوت (bot_core.py — جميع الأوامر والمنطق) ★
# ═══════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════
# bot_core.py (1/3) — SHAKIB-Tᴄᴩ SUPER BOT
# © 2025 SHAKIB-Tᴄᴩ — All rights reserved
# ═══════════════════════════════════════════════════════════════

import asyncio, random, json, os, time, math, pickle
import aiohttp
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

from  xC4 import *
from  xP import JoinSq, OpenCh, MsqSq, ExitSq, PrOtO
from  byte import Encrypt_ID, encrypt_api
from Pb2 import DEcwHisPErMsG_pb2, sQ_pb2

import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ── Garena Anti-Ban Guard (حماية من البلاك ليست) ───────────────
try:
    from guard import GUARD as ff_guard
except Exception:  # pragma: no cover — guard.py مفقود؟ نشتغل من غير حماية
    class _NullGuard:
        enabled = False
        strong = False
        sent_total = 0

        def on_login(self):
            pass

        def reset(self):
            pass

        async def wait(self, kind="send"):
            return None

        async def jitter_sleep(self, base):
            await asyncio.sleep(float(base))

        def note_error(self, reason=""):
            return 0.0

        def status_lines(self):
            return ["الحماية: متوقفة"]

        def status_text(self):
            return "guard off"

    ff_guard = _NullGuard()


def get_random_color():
    return random.choice([
        "[FF0000]", "[00FF00]", "[0000FF]", "[FFFF00]",
        "[FF00FF]", "[00FFFF]", "[FF66CC]", "[FFD700]", "[FFFFFF]",
        "[FFA500]", "[800080]", "[00FF7F]", "[FF1493]",
        "[1E90FF]", "[ADFF2F]", "[DC143C]", "[4B0082]",
        "[7FFF00]", "[FF4500]", "[2E8B57]", "[00BFFF]",
        "[BA55D3]", "[FF69B4]", "[40E0D0]", "[7B68EE]",
        "[8B0000]", "[006400]", "[00008B]", "[2F4F4F]",
        "[191970]", "[800000]", "[008080]", "[ADD8E6]",
        "[90EE90]", "[FFB6C1]", "[E6E6FA]", "[FFFACD]",
        "[F0FFF0]", "[FFE4E1]", "[D8BFD8]", "[39FF14]",
        "[FE019A]", "[00F5FF]", "[BF00FF]", "[FF3131]",
        "[CCFF00]", "[FF10F0]", "[00FFEF]", "[C71585]",
        "[E0115F]", "[B57EDC]", "[FFBF00]", "[DE3163]",
        "[9FE2BF]", "[6495ED]", "[CCCCFF]", "[F4A460]",
        "[FA8072]", "[20B2AA]", "[87CEEB]", "[9370DB]",
        "[FF7F50]", "[6A5ACD]", "[3CB371]", "[A52A2A]",
        "[5F9EA0]", "[D2691E]", "[FF8C00]", "[9932CC]",
        "[8FBC8F]", "[E9967A]", "[00CED1]", "[9400D3]",
        "[FF00FF]", "[66CDAA]", "[000080]", "[BDB76B]",
        "[FFDEAD]", "[FAFAD2]", "[E0FFFF]", "[F5F5DC]",
        "[FF6347]", "[4682B4]", "[EE82EE]", "[9ACD32]",
        "[FFCC00]", "[FF3399]", "[33CCFF]", "[66FF66]",
        "[CC33FF]", "[FF6666]", "[00CC99]", "[3399FF]"
    ])


h1_color = get_random_color()
h2_color = get_random_color()
h3_color = get_random_color()
h4_color = get_random_color()


# ═══════════════════════════════════════════════════════════════
# GLOBALS
# ═══════════════════════════════════════════════════════════════

SPAM_TARGETS_FILE = "spam_targets.json"


def _env_limit(name: str, default: int) -> int:
    """0 = بلا حدود. بيتعدل من متغيرات البيئة."""
    try:
        raw = os.getenv(name, "").strip()
        if not raw:
            return int(default)
        return max(0, int(float(raw)))
    except Exception:
        return int(default)


online_writer = None
whisper_writer = None
spam_running = False
SPAM_INTERVAL = 0.5
bot_uid = None
ToKen = None
region = None
# ═══════════════════════════════════════════════════════════════
# إعدادات الأدمن — ضع هنا UID والجنس للتحكم بالبوت
# إذا كان male يقول "سيدي"، وإذا كان female يقول "سيدتي"
# الخانة الفارغة يتم تجاهلها تلقائياً
# ═══════════════════════════════════════════════════════════════
ADMIN_LIST = [
    ("2163638507", "male"),   # ⚠️ Admin 1 (الأدمن الرئيسي)
    ("13424165613", "female"),              # ⚠️ Admin 2 — يتفعل بمجرد وضع الـ UID
    ("", "male"),              # ⚠️ Admin 3 — يتفعل بمجرد وضع الـ UID
]
ADMIN_UIDS = {u: g for u, g in ADMIN_LIST if u}

admin_uid = next(iter(ADMIN_UIDS), "2163638507")   # الأدمن الرئيسي


def is_admin_uid(check_uid):
    return str(check_uid) in ADMIN_UIDS


def admin_honorific(check_uid):
    gender = ADMIN_UIDS.get(str(check_uid), "male")
    return "سيدتي" if gender == "female" else "سيدي"

pending_ghost_future = None
ghost_team_id = None
ghost_squad_code = None

spm_tasks = {}
ban_task = None
ban_running = False
ban_targets = set()
evo_cycle_running = False
evo_cycle_task = None
freeze_running = False
freeze_task = None
fast_spam_running = False
fast_spam_task = None
custom_spam_running = False
custom_spam_task = None
msg_spam_running = False
msg_spam_task = None
mg_spam_task = None
reject_spam_running = False
reject_spam_task = None
emote_hijack = False
bot_enabled = True

BOT_UID_FOR_HI = None
BOT_PW_FOR_HI  = None

BLOCK_EMOTE_UID = admin_uid
CACHE_FILE      = "status_cache.pkl"
CACHE_TIMEOUT   = 30

_clan_msg_key = None
_clan_msg_iv = None
_clan_msg_bot_uid = None
_clan_msg_clan_id = None
_clan_message_task = None

BADGE_VALUES = {
    "s1": 1048576,
    "s2": 32768,
    "s3": 2048,
    "s4": 64,
    "s5": 262144
}
BADGE_REQUESTS = 5
PACKET_DELAY_ULTRA_FAST = 0.1

EVO_IDS = [
    909000063, 909000075, 909040010, 909000081, 909039011,
    909045001, 909038012, 909042008, 909051003, 909035012,
    909000098, 909033002, 909037011, 909049010, 909041005,
    909038010, 909033001, 909035007, 909000090, 909000085,
    909000068, 909056007, 909056011, 909056012, 909056013,
    909056014, 909056015
]


# ═══════════════════════════════════════════════════════════════
# EMOTE SYSTEMS
# ═══════════════════════════════════════════════════════════════


# ═══════════════════════════════════════════════════════════════
# DOX CLEAN ADDITIONS (v164): Stop Flag, Hooks, Neon, Info, AI
# ═══════════════════════════════════════════════════════════════
_stop_requested = False
_on_ff_info_bridge = None
_on_ff_list_friends = None
_on_ff_temp_friend = None

# 6 curated harmonious color themes: (border, title, accent, text)
_NEON_THEMES = [
    ("00E5FF", "7DF9FF", "00B8D4", "E0FFFF"),  # Cyber Cyan
    ("FFD700", "FFF3A0", "FFA500", "FFF8DC"),  # Royal Gold
    ("00FF9F", "7CFFB2", "00C878", "E6FFF4"),  # Emerald Neon
    ("FF2E63", "FF7597", "FF9A00", "FFE8EE"),  # Crimson Rose
    ("B388FF", "E0B0FF", "7C4DFF", "F3E5F5"),  # Amethyst Violet
    ("00B4D8", "90E0EF", "48CAE4", "CAF0F8"),  # Electric Ocean
]
_NEON_COLORS = [c for th in _NEON_THEMES for c in th]
_NEON_IDX = 0

def _next_theme() -> tuple[str, str, str, str]:
    global _NEON_IDX
    th = _NEON_THEMES[_NEON_IDX % len(_NEON_THEMES)]
    _NEON_IDX += 1
    return th

def _next_neon() -> str:
    return _next_theme()[0]

def _neon_box(title: str, lines: list[str]) -> str:
    border, ttl, accent, txt = _next_theme()
    out = [
        f"[B][C][{border}]╔═══ ◈ [{ttl}]{title}[{border}] ◈ ═══╗",
        "",
    ]
    for i, ln in enumerate(lines):
        g = "✦" if i % 2 == 0 else "◈"
        col = txt if i % 2 == 0 else ttl
        out.append(f"[B][C][{accent}]{g} [{col}]{ln}")
        out.append("")
    out.append(f"[B][C][{border}]╚══════════════════╝")
    return "\n".join(out)


def _load_ff_characters():
    try:
        _cp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "characters.json")
        with open(_cp, "r", encoding="utf-8") as _f:
            return json.load(_f)
    except Exception:
        return []

FF_CHARACTERS = _load_ff_characters()


def _extract_bio_from_info(text: str) -> str:
    """Extract clean Bio section from assistant info reply."""
    if not text:
        return ""
    import re as _re
    m = _re.search(r"Bio\s*:\s*(.*?)(?:\n\s*[━─\-=]{3,}|\n\s*[🚫7]|\Z)", text, flags=_re.IGNORECASE | _re.DOTALL)
    if not m:
        return ""
    bio = m.group(1).strip()
    lines = [ln.strip() for ln in bio.splitlines() if ln.strip()]
    return "\n".join(lines[:4])


def _load_titles_anims():
    try:
        _tp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "titles_anims.json")
        with open(_tp, "r", encoding="utf-8") as _f:
            return json.load(_f)
    except Exception:
        return {"titles": {}, "animations": {}, "emote_names": {}}

_TA_DATA = _load_titles_anims()
_AUTO_JOIN_TRANSFORMS = [
    909042008,  # Real Tiger
    909042007,  # LVL 100
    909000063,  # AK
    909000068,  # SCAR
    909000075,  # MP40
    909000081,  # Draco's Soul
    909000090,  # Blood Wraith
    909000098,  # Chosen Victor
    909035012,  # Howler's Rage
    909041001,  # Thunder Flash
    909039012,  # Fire Beast Tamer
    909000072,  # Cobra
]
_LAST_TRANSFORM_EMOTE = None

def _pick_next_transform_emote() -> int:
    global _LAST_TRANSFORM_EMOTE
    pool = [e for e in _AUTO_JOIN_TRANSFORMS if e != _LAST_TRANSFORM_EMOTE]
    choice = random.choice(pool or _AUTO_JOIN_TRANSFORMS)
    _LAST_TRANSFORM_EMOTE = choice
    return choice


_BOT_START_TS = time.time()

_MUSIC_VOL = 100
_MUSIC_PAUSED = False
_MUSIC_RESULTS = []
_MUSIC_PAGE = 0

try:
    from jxe_music import MUSIC_STATE as _MUSIC_STATE, _has_voice_deps as _check_music_deps
except Exception:
    try:
        from ff_bot.jxe_music import MUSIC_STATE as _MUSIC_STATE, _has_voice_deps as _check_music_deps
    except Exception:
        _MUSIC_STATE = None
        _check_music_deps = lambda: (False, "وحدة الميوزك غير متاحة حالياً")



def _build_dox_welcome_banner() -> str:
    border, ttl, accent, txt = _next_theme()
    return (
        f"[B][C][{border}]╔═══ ✦ [{ttl}]DOX BOT[{border}] ✦ ═══╗\n\n"
        f"[B][C][{ttl}]ᴮᴼᵀＤＯＸ : ＷＡＥＬ , ＤＩＣＴＡＴＯＲ\n\n"
        f"[B][C][{border}]╠══════════════════╣\n\n"
        f"[B][C][{accent}]✦ [{txt}]/info<uid> [{border}]• [{ttl}]معلومات اللاعب\n\n"
        f"[B][C][{accent}]◈ [{txt}]دوكس <سؤالك> [{border}]• [{ttl}]DOX AI\n\n"
        f"[B][C][{accent}]✦ [{txt}]/dox nob [{border}]• [{ttl}]الألقاب\n\n"
        f"[B][C][{accent}]◈ [{txt}]/help [{border}]• [{txt}]/dev [{border}]• [{txt}]/status\n\n"
        f"[B][C][{border}]╠══ ✦ [{ttl}]@h7_08 [{border}]• [{ttl}]@Wael_dokx [{border}]✦ ══╣\n\n"
        f"[B][C][{border}]╚══════════════════╝"
    )

def _format_ff_info_boxes(raw_text: str, uid_str: str) -> list[str]:
    """Clean DOX INFO Telegram output and wrap into colorful Free Fire neon boxes."""
    import re as _re
    cleaned_lines = []
    for line in (raw_text or "").splitlines():
        # Strip Telegram markdown symbols and non-BMP emojis that break FF chat font
        s = _re.sub(r"[*_`~]", "", line).strip()
        s = _re.sub(r"[\U00010000-\U0010ffff]", "", s).strip()
        s = s.replace("│", "").replace("├", "").replace("└", "").replace("┌", "").replace("─", "").strip()
        if not s:
            continue
        if len(s) > 40:
            s = s[:37] + "..."
        cleaned_lines.append(s)
    if not cleaned_lines:
        return []
    # Split into compact 5-line neon boxes with rotating colors
    boxes = []
    for idx in range(0, len(cleaned_lines), 5):
        chunk = cleaned_lines[idx:idx + 5]
        title = f"INFO {uid_str}" if idx == 0 else "INFO +"
        boxes.append(_neon_box(title, chunk))
    return boxes[:4]


async def _ask_dox_ai(question: str) -> str:
    """Lightweight AI responder for DOX prefix: uses OPENAI_API_KEY if set, else free Pollinations text endpoint."""
    import urllib.parse as _up
    q = (question or "").strip()[:300]
    if not q:
        return ""
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    sys_prompt = "أنت دوكس (DOX)، مساعد ذكي وسريع داخل لعبة فري فاير. أجب باختصار شديد (سطرين أو ثلاثة) وبأسلوب واضح."
    if api_key:
        try:
            async with aiohttp.ClientSession() as session:
                payload = {
                    "model": "gpt-4o-mini",
                    "messages": [
                        {"role": "system", "content": sys_prompt},
                        {"role": "user", "content": q},
                    ],
                    "max_tokens": 120,
                    "temperature": 0.7,
                }
                async with session.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=12),
                ) as r:
                    if r.status == 200:
                        data = await r.json()
                        ans = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
                        if ans:
                            return ans
        except Exception as _oe:
            print(f"[DOX AI OpenAI err] {_oe}")
    # Lightweight free fallback (works server-side without browser scraping)
    try:
        prompt = f"{sys_prompt}\nالسؤال: {q}"
        url = f"https://text.pollinations.ai/{_up.quote(prompt)}"
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=14)) as r:
                if r.status == 200:
                    txt = (await r.text()).strip()
                    if txt:
                        return txt
    except Exception as _pe:
        print(f"[DOX AI fallback err] {_pe}")
    return ""


def _wrap_neon_reply(title: str, text: str, max_len: int = 36) -> str:
    """Wrap an AI answer into a compact Free Fire neon box without clipping."""
    import re as _re
    clean = _re.sub(r"[*_`~#]", "", (text or "")).replace("\n", " ")
    clean = _re.sub(r"[\U00010000-\U0010ffff]", "", clean)
    words = clean.split()
    lines = []
    cur = ""
    for w in words:
        cand = (cur + " " + w).strip() if cur else w
        if len(cand) <= max_len:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = w[:max_len]
        if len(lines) >= 6:
            break
    if cur and len(lines) < 6:
        lines.append(cur)
    if not lines:
        lines = ["ما قدرتش نجاوبك تو، عاود جرب"]
    return _neon_box(title, lines)
_ff_sound_level = 100

GENERAL_EMOTES_MAP = {}
EMOTE_MAP          = {}
NAME_TO_EMOTE_ID   = {}
EMOTE_MENU         = {}

try:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "emotes.json"), "r", encoding="utf-8") as _f:
        _raw = json.load(_f)
    for _num, _info in _raw.items():
        _id   = int(_info["id"])
        _name = str(_info.get("name", f"emote_{_num}"))
        GENERAL_EMOTES_MAP[str(_num)] = _id
        EMOTE_MAP[int(_num)]          = _id
        EMOTE_MENU[str(_num)]         = _name
        _n = _name.lower().strip()
        if _n and not _n.startswith("emote_") and _n not in NAME_TO_EMOTE_ID:
            NAME_TO_EMOTE_ID[_n] = _id
    print(f"✅ Loaded {len(GENERAL_EMOTES_MAP)} emotes from emotes.json")
    print(f"✅ Built {len(NAME_TO_EMOTE_ID)} name→emote mappings")
except Exception as _e:
    print(f"❌ emotes.json load error: {_e}")

try:
    with open("emote_menu.json", "r", encoding="utf-8") as _f:
        EMOTE_MENU = json.load(_f)
except Exception:
    EMOTE_MENU = {}

NAME_EMOTES = {
    "ak": 909000063, "scar": 909000068, "mp40": 909000075,
    "m1014": 909000081, "xm8": 909000085, "famas": 909000090,
    "ump": 909000098, "m1887": 909035007, "woodpecker": 909042008,
    "groza": 909041005, "m4a1": 909033001, "thompson": 909038010,
    "g18": 909038012, "parafal": 909045001, "p90": 909049010,
    "m60": 909051003, "fist": 909037011, "ring": 909050009,
    "heart": 909038004, "love": 909000010, "dance": 909000027,
    "hello": 909000001, "hi": 909000001, "money": 909000129,
    "lol": 909000002, "sad": 909038005, "angry": 909000014,
    "chicken": 909000006, "dab": 909000005, "selfie": 909000040,
    "shower": 909051004, "flower": 909051002, "petals": 909051013,
}
NUMBER_EMOTES = GENERAL_EMOTES_MAP


def get_menu_page(page=1, per_page=5):
    try:
        items = sorted(EMOTE_MENU.items(), key=lambda x: int(x[0]))
    except Exception:
        items = list(EMOTE_MENU.items())

    total_items = len(items)
    if total_items == 0:
        return "[B][C][FF0000]❌ Emote menu is empty."

    total_pages = max(1, math.ceil(total_items / per_page))
    try:
        page = int(page)
    except Exception:
        page = 1
    page = max(1, min(page, total_pages))

    start = (page - 1) * per_page
    end   = start + per_page

    text  = f"[B][C][FF0000]🎭 MENU {page}/{total_pages}\n"
    text += f"[C][FFFFFF]────────────────\n"

    for num, name in items[start:end]:
        text += f"[C][FFFFFF]{num} ⬩➤ [FFFF00]{name}\n"

    text += f"[C][FFFFFF]────────────────\n"
    nav = []
    if page > 1:
        nav.append(f"[00FF00]/menu {page-1} ◀")
    if page < total_pages:
        nav.append(f"[00FF00]/menu {page+1} ▶")
    if nav:
        text += f"[C]{'  '.join(nav)}\n"

    return text


# ═══════════════════════════════════════════════════════════════
# HELPERS
# ═══════════════════════════════════════════════════════════════

def load_spam_targets():
    if os.path.exists(SPAM_TARGETS_FILE):
        with open(SPAM_TARGETS_FILE, "r") as f:
            return set(json.load(f))
    return set()


def save_spam_targets():
    with open(SPAM_TARGETS_FILE, "w") as f:
        json.dump(list(spam_targets), f)


spam_targets = load_spam_targets()


def get_random_avatar():
    avatar_list = [
        902050001, 902050002, 902050003, 902039016, 902050004,
        902047011, 902047010, 902049015, 902050006, 902049020
    ]
    return random.choice(avatar_list)


def get_random_sticker():
    sticker_packs = [
        ("1200000001", 1, 24),
        ("1200000004", 1, 15),
        ("1200000002", 1, 13),
    ]
    pack_id, start, end = random.choice(sticker_packs)
    sticker_no = random.randint(start, end)
    return f"[1={pack_id}-{sticker_no}]"


def xMsGFixinG(n):
    return '🗿'.join(str(n)[i:i + 3] for i in range(0, len(str(n)), 3))


def fix_num(number):
    fixed = ""
    count = 0
    num_str = str(number)
    for char in num_str:
        if char.isdigit():
            count += 1
        fixed += char
        if count == 3:
            fixed += "[c]"
            count = 0
    return fixed


def fixnum(num):
    num_str = str(num)
    return "[C]" + "[C]".join(num_str) + "[C]"


def dec_to_hex(decimal):
    hex_str = hex(decimal)[2:]
    return hex_str.upper() if len(hex_str) % 2 == 0 else '0' + hex_str.upper()


async def encrypt_packet(packet_hex, key, iv):
    cipher = AES.new(key, AES.MODE_CBC, iv)
    packet_bytes = bytes.fromhex(packet_hex)
    padded_packet = pad(packet_bytes, AES.block_size)
    return cipher.encrypt(padded_packet).hex()


async def nmnmmmmn(packet_hex, key, iv):
    return await encrypt_packet(packet_hex, key, iv)


# ═══════════════════════════════════════════════════════════════
# AUTH TOKEN BUILDERS
# ═══════════════════════════════════════════════════════════════

def _ob56_suffix(region):
    reg = str(region or 'BD').upper()
    return '19' if reg in ('ID', 'BD') else '14' if reg == 'IND' else '15'


def _to_bytes_key(v):
    if isinstance(v, str):
        try:
            return bytes.fromhex(v)
        except Exception:
            return v.encode()
    return v


def build_ob56_online_auth(account_uid, token, kts, key, iv, region='BD'):
    """حزمة دخول سيرفر الأونلاين OB56."""
    K, V = _to_bytes_key(key), _to_bytes_key(iv)
    enc_token = AES.new(K, AES.MODE_CBC, V).encrypt(pad(token.encode("utf-8"), 16))
    uid_hex = f"{int(account_uid):016x}"
    ts_hex = f"{int(kts):08x}"
    enc_len = f"{len(enc_token):08x}"
    pkt = bytes.fromhex(f"73{_ob56_suffix(region)}{uid_hex}{ts_hex}00000000{ts_hex}{enc_len}{enc_token.hex()}")
    return pkt, enc_token


def create_auth_token_chat(account_id, jwt_token, timestamp, key, iv, region='BD'):
    """حزمة دخول سيرفر الشات OB56."""
    try:
        K, V = _to_bytes_key(key), _to_bytes_key(iv)
        ct = AES.new(K, AES.MODE_CBC, V).encrypt(pad(jwt_token.encode('utf-8'), AES.block_size))
        uid_hex = f"{int(account_id):016x}"
        ts_hex = f"{int(timestamp):08x}"
        len_hex = f"{len(ct):08x}"
        return f"92{_ob56_suffix(region)}{uid_hex}{ts_hex}{len_hex}{ct.hex()}"
    except Exception as e:
        print(f"[AUTH TOKEN ERROR] {e}")
        return None


async def _keepalive_loop(writer, reg, interval):
    """إشارة بقاء البوت متصلاً بالسيرفر (Keep-Alive)."""
    ka = bytes.fromhex('02' + _ob56_suffix(reg))
    try:
        while True:
            if writer is None or writer.is_closing():
                return
            writer.write(ka)
            await writer.drain()
            await asyncio.sleep(interval)
    except asyncio.CancelledError:
        return
    except Exception:
        return


async def cHTypE(H):
    if not H:
        return 'Squid'
    elif H == 1:
        return 'CLan'
    elif H == 2:
        return 'PrivaTe'


async def DecodeWhisperMessage(hex_packet):
    packet = bytes.fromhex(hex_packet)
    proto = DEcwHisPErMsG_pb2.DecodeWhisper()
    proto.ParseFromString(packet)
    return proto


async def GeTSQDaTa(D):
    try:
        return D['5']['data']['1']['data'], D['5']['data']['17']['data'], D['5']['data']['31']['data']
    except KeyError:
        return None, None, None


async def get_colorful_message(message_text, message_number):
    color = "FF0000" if message_number % 2 else "FFFFFF"
    return f"[C][B][{color}]{message_text}"


# ═══════════════════════════════════════════════════════════════
# PACKET BUILDERS
# ═══════════════════════════════════════════════════════════════

async def NewClanChatPacket(message_text, key, iv, clan_id=3102281341):
    fields = {
        1: 16801068917, 2: 18, 4: 1,
        5: {
            1: 16801068917, 2: clan_id, 3: 1, 4: 'SHAKIB-Tᴄᴩ',
            5: 1785944381, 7: 6,
            9: {
                1: message_text, 4: 301, 8: '♧SHAKIB-Tᴄᴩ♧', 13: '',
                14: {1: 16801068917},
                18: {1: 16801068917, 3: 1, 4: ''}
            },
            10: 'ar', 13: {2: 1, 3: 1}, 14: '',
            16: int(time.time() * 1000)
        }
    }
    return await GeneRaTePk((await CrEaTe_ProTo(fields)).hex(), '0515', key, iv)


async def AuthClan(clan_id, clan_compiled_data, key, iv):
    if isinstance(clan_compiled_data, str):
        try:
            clan_compiled_data = clan_compiled_data.encode(
                'latin-1', errors='surrogateescape'
            )
        except Exception:
            clan_compiled_data = clan_compiled_data.encode(
                'utf-8', errors='surrogateescape'
            )
    fields = {1: 3, 2: {1: int(clan_id), 2: 1, 4: clan_compiled_data}}
    return await GeneRaTePk((await CrEaTe_ProTo(fields)).hex(), '1201', key, iv)


async def SEndMsG(H, message, Uid, chat_id, key, iv):
    TypE = await cHTypE(H)
    if TypE == 'Squid':
        return await xSEndMsgsQ(message, chat_id, key, iv, region or "BD")
    elif TypE == 'CLan':
        try:
            return await xSEndMsg(message, 1, chat_id, chat_id, key, iv)
        except Exception as e:
            print(f"Guild old packet error, fallback: {e}")
            return await NewClanChatPacket(message, key, iv, chat_id)
    elif TypE == 'PrivaTe':
        return await xSEndMsg(message, 2, Uid, Uid, key, iv)


async def SEndPacKeT(OnLinE, ChaT, TypE, PacKeT):
    if not PacKeT:
        return False
    try:
        # حماية Garena: كل پاكت بيعدّي من بوابة السرعة/التبريد الأول
        await ff_guard.wait(TypE)
        if TypE == 'ChaT':
            if whisper_writer is None or whisper_writer.is_closing():
                return False
            whisper_writer.write(PacKeT)
            await whisper_writer.drain()
            return True
        elif TypE == 'OnLine':
            if online_writer is None or online_writer.is_closing():
                return False
            online_writer.write(PacKeT)
            await online_writer.drain()
            return True
    except Exception:
        # لو السيرفر رمى الاتصال أو ضغط علينا: نهدي شوية بدل ما نجيب بان
        try:
            ff_guard.note_error("send")
        except Exception:
            pass
        return False
    return False

async def safe_send_message(chat_type, message, uid, chat_id, key, iv, max_retries=3):
    for attempt in range(max_retries):
        try:
            packet = await SEndMsG(chat_type, message, uid, chat_id, key, iv)
            if packet:
                await SEndPacKeT(whisper_writer, online_writer, 'ChaT', packet)
                return True
        except Exception as e:
            print(f"❌ Send fail (attempt {attempt+1}): {e}")
            if attempt < max_retries - 1:
                await asyncio.sleep(0.5)
    return False


# ═══════════════════════════════════════════════════════════════
# WELCOME (Fixed Boxes)
# ═══════════════════════════════════════════════════════════════

HELP_DELAY = 1.0
WELCOME_DELAY = 1
WELCOME_COOLDOWN = 1800

WELCOME_TEXT = (
    "[B][C][FFFF00]╔═══════════════╗\n"
    "[B][C][FFFF00]       [FFFFFF]SHAKIB-Tᴄᴩ Bot\n"
    "[B][C][FFFF00]       [FFFFFF]Welcome User\n"
    "[B][C][FFFF00]╚═══════════════╝\n"
    "\n"
    "[B][C][FFFFFF]Hello, Welcome to SHAKIB-Tᴄᴩ!\n"
    "\n"
    "[B][C][00FFFF]╭─── ✦ FEATURES ✦ ───╮\n"
    "[B][FFFFFF]  ⬩➤ AI System\n"
    "[B][FFFFFF]  ⬩➤ Fun Commands\n"
    "[B][FFFFFF]  ⬩➤ Tools System\n"
    "[B][FFFFFF]  ⬩➤ Download System\n"
    "[B][FFFFFF]  ⬩➤ Fast Response\n"
    "[B][C][00FFFF]╰───────────────╯\n"
    "\n"
    "[B][C][FFFFFF]Type [ffff00]/help [ffffff]to see all commands\n"
    "[B][C][FFFFFF]Type menu to open menu\n"
    "\n"
    "[B][C][00FF00]━━━━━━━━━━━━━━━━━\n"
    "[B][C][FFD700]     Lᴜᴄᴋʏ-Pʀᴇᴍɪᴜᴍ-Tᴄᴩ  \n"
    "[B][C][FFFFFF]     Fᴀꜱᴛ • Sᴇᴄᴜʀᴇ • Sᴍᴀʀᴛ\n"
    "[B][C][00FF00]━━━━━━━━━━━━━━━━━"
)
WELCOMED = {}


async def send_welcome(chat_code, key, iv, delay=None):
    now = time.time()
    last = WELCOMED.get(chat_code)
    if last and now - last < WELCOME_COOLDOWN:
        return
    WELCOMED[chat_code] = now
    await asyncio.sleep(WELCOME_DELAY if delay is None else delay)
    await safe_send_message(0, _build_dox_welcome_banner(), None, chat_code, key, iv)


# ═══════════════════════════════════════════════════════════════
# ⭐ CLAN AUTO MESSAGE ⭐
# ═══════════════════════════════════════════════════════════════

async def clan_message_loop():
    global _clan_msg_key, _clan_msg_iv, _clan_msg_bot_uid, _clan_msg_clan_id
    try:
        await asyncio.sleep(5)
        if _clan_msg_clan_id and _clan_msg_clan_id > 0 and _clan_msg_key and _clan_msg_iv:
            clan_msg = """[B][C][FFFF00]╔═══════════════╗
[B][C][FFFF00]       [FFFFFF]DEV-Pʀᴇᴍɪᴜᴍ-Tᴄᴩ
[B][C][FFFF00]       [FFFFFF]Wᴇʟᴄᴏᴍᴇ Uꜱᴇʀ
[B][C][FFFF00]╚═══════════════╝

[B][C][FFFFFF]Hello, Welcome to SHAKIB-Tᴄᴩ!

[B][C][00FFFF]╭─── ✦ FEATURES ✦ ───╮
[B][FFFFFF]  ⬩➤ Fun Commands
[B][FFFFFF]  ⬩➤ Tools System
[B][FFFFFF]  ⬩➤ Download System
[B][FFFFFF]  ⬩➤ Fast Response
[B][C][00FFFF]╰───────────────╯

[B][C][FFFFFF]Type [FFFF00]/help [FFFFFF]to see all commands
[B][C][FFFFFF]Type menu to open menu

[B][C][00FF00]━━━━━━━━━━━━━━━━━
[B][C][FFD700]      DEV-Pʀᴇᴍɪᴜᴍ-Tᴄᴩ
[B][C][FFFFFF]      Fᴀꜱᴛ • Sᴇᴄᴜʀᴇ • Sᴍᴀʀᴛ
[B][C][00FF00]━━━━━━━━━━━━━━━━━"""
            await safe_send_message(1, clan_msg, _clan_msg_bot_uid, _clan_msg_clan_id, _clan_msg_key, _clan_msg_iv)
            print(f"[CLAN] Startup message sent to clan {_clan_msg_clan_id}")

        while True:
            await asyncio.sleep(18000)  # 5 hours
            if _clan_msg_clan_id and _clan_msg_clan_id > 0 and _clan_msg_key and _clan_msg_iv:
                clan_msg = """[B][C][FFFF00]╔═══════════════╗
[B][C][FFFF00]       [FFFFFF]DEVPʀᴇᴍɪᴜᴍ-Tᴄᴩ
[B][C][FFFF00]       [FFFFFF]Wᴇʟᴄᴏᴍᴇ Uꜱᴇʀ
[B][C][FFFF00]╚═══════════════╝

[B][C][FFFFFF]Hello, Welcome to SHAKIB-Tᴄᴩ!

[B][C][00FFFF]╭─── ✦ FEATURES ✦ ───╮
[B][FFFFFF]  ⬩➤ Fun Commands
[B][FFFFFF]  ⬩➤ Tools System
[B][FFFFFF]  ⬩➤ Download System
[B][FFFFFF]  ⬩➤ Fast Response
[B][C][00FFFF]╰───────────────╯

[B][C][FFFFFF]Type [FFFF00]/help [FFFFFF]to see all commands
[B][C][FFFFFF]Type menu to open menu

[B][C][00FF00]━━━━━━━━━━━━━━━━━
[B][C][FFD700]      DEV-Pʀᴇᴍɪᴜᴍ-Tᴄᴩ
[B][C][FFFFFF]      Fᴀꜱᴛ • Sᴇᴄᴜʀᴇ • Sᴍᴀʀᴛ
[B][C][00FF00]━━━━━━━━━━━━━━━━━"""
                await safe_send_message(1, clan_msg, _clan_msg_bot_uid, _clan_msg_clan_id, _clan_msg_key, _clan_msg_iv)
                print(f"[CLAN] 5-hour message sent to clan {_clan_msg_clan_id}")
    except asyncio.CancelledError:
        print("[CLAN] Message loop cancelled")
    except Exception as e:
        print(f"[CLAN] Message loop error: {e}")


# ═══════════════════════════════════════════════════════════════
# BANNER FUNCTIONS
# ═══════════════════════════════════════════════════════════════

async def base_to_hex(number):
    hex_str = hex(number)[2:]
    if len(hex_str) % 2 != 0:
        hex_str = '0' + hex_str
    return hex_str.upper()


async def DEVIL(client_id, key, iv):
    banner_text = f"""   
.
.
.
[B][C][00FF00]★  D E V  B O T ★
[00FF00]━━━━━━━━━━━━━━━━━━━━━━━━━━
[B][C][FF9900]W E L C O M E   T O
[B][C][E75480]D E V  B O T
[81DACA]━━━━━━━━━━━━━━━━━━━━━━━━━━
[B][C][00FF00]H A V E   A   N I C E   D A Y
[CCFFCC]━━━━━━━━━━━━━━━━━━━━━━━━━━
[B][C][81DACA]P O W E R E D   B Y   A Y A N
[FFFF00]━━━━━━━━━━━━━━━━━━━━━━━━━━
[B][C][00FF00]T E L I G R A M  M E   O N   T I K T O K
[B][C][FFFFFF]@h7_08 • @Wael_dokx
[00008B]━━━━━━━━━━━━━━━━━━━━━━━━━━
[B][C][81DACA]S T A Y   A N D   H A V E   F U N
[B][C][00FF00]W I T H   T H E   G U I L D
        """
    fields = {
        1: 5,
        2: {1: int(client_id), 2: 1, 3: int(client_id), 4: banner_text}
    }
    packet = await CrEaTe_ProTo(fields)
    packet_hex = packet.hex()
    encrypted_packet = await EnC_PacKeT(packet_hex, key, iv)
    header_length = len(encrypted_packet) // 2
    header_length_final = await DecodE_HeX(header_length)
    if len(header_length_final) == 2:
        final_packet = "0515000000" + header_length_final + encrypted_packet
    elif len(header_length_final) == 3:
        final_packet = "051500000" + header_length_final + encrypted_packet
    elif len(header_length_final) == 4:
        final_packet = "05150000" + header_length_final + encrypted_packet
    elif len(header_length_final) == 5:
        final_packet = "0515000" + header_length_final + encrypted_packet
    else:
        final_packet = "0515000000" + header_length_final + encrypted_packet
    return bytes.fromhex(final_packet)


async def DEVIL1(client_id, key, iv):
    gay_text = f"""   
.
.
.
[B][C][00FF00]★ D E V  B O T ★
[00FF00]━━━━━━━━━━━━━━━━━━━━━━━━━━
[B][C][FF9900]W E L C O M E   T O
[B][C][E75480]D E V  B O T   G U I L D
[81DACA]━━━━━━━━━━━━━━━━━━━━━━━━━━
[B][C][00FF00]H A V E   A   N I C E   D A Y
[CCFFCC]━━━━━━━━━━━━━━━━━━━━━━━━━━
[B][C][81DACA]P O W E R E D   B Y   A Y A N
[FFFF00]━━━━━━━━━━━━━━━━━━━━━━━━━━
[B][C][00FF00]T E L I G R A M   M E   O N   T I K T O K
[B][C][FFFFFF]@h7_08 • @Wael_dokx
[00008B]━━━━━━━━━━━━━━━━━━━━━━━━━━
[B][C][81DACA]S T A Y   A N D   H A V E   F U N
[B][C][00FF00]W I T H   T H E   G U I L D
        """
    fields = {1: int(client_id), 2: 5, 4: 50, 5: {1: int(client_id), 2: gay_text}}
    packet = await CrEaTe_ProTo(fields)
    packet_hex = packet.hex()
    encrypted_packet = await EnC_PacKeT(packet_hex, key, iv)
    header_length = len(encrypted_packet) // 2
    header_length_final = await DecodE_HeX(header_length)
    if len(header_length_final) == 2:
        final_packet = "0515000000" + header_length_final + encrypted_packet
    elif len(header_length_final) == 3:
        final_packet = "051500000" + header_length_final + encrypted_packet
    elif len(header_length_final) == 4:
        final_packet = "05150000" + header_length_final + encrypted_packet
    elif len(header_length_final) == 5:
        final_packet = "0515000" + header_length_final + encrypted_packet
    else:
        final_packet = "0515000000" + header_length_final + encrypted_packet
    return bytes.fromhex(final_packet)


# ═══════════════════════════════════════════════════════════════
# bot_core.py (2/3) — SHAKIB-Tᴄᴩ SUPER BOT
# © 2025 SHAKIB-Tᴄᴩ — All rights reserved
# ═══════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════
# BADGE COMMAND FUNCTIONS
# ═══════════════════════════════════════════════════════════════

async def request_join_with_badge(target_uid, badge_value, key, iv, region):
    fields = {
        1: 33,
        2: {
            1: int(target_uid),
            2: region.upper(),
            3: 1,
            4: 1,
            5: bytes([1, 7, 9, 10, 11, 18, 25, 26, 32]),
            6: "iG:[C][B][FF0000] SHAKIB-Tᴄᴩ",
            7: 330,
            8: 1000,
            10: region.upper(),
            11: bytes([49, 97, 99, 52, 98, 56, 48, 101, 99, 102, 48, 52, 55, 56, 97, 52, 52, 50, 48, 51, 98, 102, 56, 102, 97, 99, 54, 49, 50, 48, 102, 53]),
            12: 1,
            13: int(target_uid),
            14: {
                1: 2203434355,
                2: 8,
                3: "\u0010\u0015\b\n\u000b\u0013\f\u000f\u0011\u0004\u0007\u0002\u0003\r\u000e\u0012\u0001\u0005\u0006"
            },
            16: 1,
            17: 1,
            18: 312,
            19: 46,
            23: bytes([16, 1, 24, 1]),
            24: int(get_random_avatar()),
            26: "",
            28: "",
            31: {
                1: 1,
                2: int(badge_value)
            },
            32: int(badge_value),
            34: {
                1: int(target_uid),
                2: 8,
                3: bytes([15, 6, 21, 8, 10, 11, 19, 12, 17, 4, 14, 20, 7, 2, 1, 5, 16, 3, 13, 18])
            }
        },
        10: "en",
        13: {
            2: 1,
            3: 1
        }
    }
    packet = (await CrEaTe_ProTo(fields)).hex()
    if region.lower() == "ind":
        packet_type = '0514'
    elif region.lower() == "bd":
        packet_type = "0519"
    else:
        packet_type = "0515"
    return await GeneRaTePk(packet, packet_type, key, iv)


async def handle_badge_command(cmd, inPuTMsG, uid, chat_id, key, iv, region, chat_type):
    parts = inPuTMsG.strip().split()
    if len(parts) < 2:
        error_msg = f"[B][C][FF0000]❌ Usage: /{cmd} (uid)\nExample: /{cmd} 123456789\n"
        await safe_send_message(chat_type, error_msg, uid, chat_id, key, iv)
        return
    target_uid = parts[1]
    badge_value = BADGE_VALUES.get(cmd, 1048576)
    if not target_uid.isdigit():
        error_msg = f"[B][C][FF0000]❌ Please write a valid player ID!\n"
        await safe_send_message(chat_type, error_msg, uid, chat_id, key, iv)
        return
    total_requests = BADGE_REQUESTS
    packet_delay = PACKET_DELAY_ULTRA_FAST
    badge_names = {
        's1': 'Craftland Badge 🏆',
        's2': 'New V-Badge 🔥',
        's3': 'Moderator Badge 👮',
        's4': 'Small V-Badge ⚡',
        's5': 'Pro Badge 💎'
    }
    badge_name = badge_names.get(cmd, 'Unknown Badge')
    initial_msg = f"[B][C][1E90FF]🌀 {badge_name}\n🎯 Target: {target_uid}\n📦 Requests: {total_requests}\n⚡ Speed: {packet_delay}s\n"
    await safe_send_message(chat_type, initial_msg, uid, chat_id, key, iv)
    try:
        leave_packet = await ExiT(None, key, iv)
        await SEndPacKeT(whisper_writer, online_writer, 'OnLine', leave_packet)
        await asyncio.sleep(0.3)

        join_packet = await request_join_with_badge(target_uid, badge_value, key, iv, region)
        for i in range(total_requests):
            await SEndPacKeT(whisper_writer, online_writer, 'OnLine', join_packet)
            await asyncio.sleep(packet_delay)

        success_msg = f"[B][C][00FF00]✅ {badge_name} COMPLETE!\n🎯 Target: {target_uid}\n📦 Sent: {total_requests} requests\n⚡ Speed: {packet_delay}s\n"
        await safe_send_message(chat_type, success_msg, uid, chat_id, key, iv)
    except Exception as e:
        error_msg = f"[B][C][FF0000]❌ Error in /{cmd}: {str(e)}\n"
        await safe_send_message(chat_type, error_msg, uid, chat_id, key, iv)


async def Room_Spam(Uid, Rm, Nm, K, V):
    badge_sequence = [1048576, 32768, 2048, 64, 262144]
    badge_index = 0
    limit = _env_limit("FF_ROOM_SPAM_LIMIT", 0 if ff_guard.strong else 3000)
    i = 0
    while limit == 0 or i < limit:
        i += 1
        try:
            current_badge_value = badge_sequence[badge_index % 5]
            fields = {
                1: 78,
                2: {
                    1: int(Rm), 2: "iG:[C][B][FF0000] SHAKIB-Tᴄᴩ", 3: {2: 1, 3: 1},
                    4: 330, 5: 6000, 6: 201,
                    10: int(get_random_avatar()), 11: int(Uid), 12: 1,
                    15: {1: 1, 2: current_badge_value}, 16: current_badge_value,
                    18: {1: 11481904755, 2: 8, 3: "\u0010\u0015\b\n\u000b\u0013\f\u000f\u0011\u0004\u0007\u0002\u0003\r\u000e\u0012\u0001\u0005\u0006"},
                    31: {1: 1, 2: current_badge_value}, 32: current_badge_value,
                    34: {1: int(Uid), 2: 8, 3: bytes([15, 6, 21, 8, 10, 11, 19, 12, 17, 4, 14, 20, 7, 2, 1, 5, 16, 3, 13, 18])}
                }
            }
            spam_packet = await GeneRaTePk((await CrEaTe_ProTo(fields)).hex(), '0e15', K, V)
            await SEndPacKeT(whisper_writer, online_writer, 'OnLine', spam_packet)
            badge_index += 1
            await ff_guard.jitter_sleep(PACKET_DELAY_ULTRA_FAST)
        except Exception:
            await asyncio.sleep(0.1)
    return True


# ═══════════════════════════════════════════════════════════════
# FULL PACKET BUILDERS
# ═══════════════════════════════════════════════════════════════

async def JoinSq_original(code, K, V):
    skinz = {
        1: 4,
        2: {
            4: "\u0001\u0007\t\n\u000b\u0012\u0019 '",
            5: str(code),
            6: 6,
            8: 1,
            9: {
                1: "08FFF3BE903F27DF0203110111110000006B0003006800169194106F13CF106E4676251411010404dfe9e8b5ca3ca4f96a3119c00000004f03060301cacfa16d",
                2: 130,
                3: "tY_S\u0013\b\u0001M\u0002\u0000T\u0000\u0005\u000e\b\t\u0002\u0000\u0003U\u0003\u0001V\u000fR\u000e\tRQ\u0002\u0004\u0005US\u0003XS\u0005\u0001\u0002\u0011\u0001\u0002JuTAEN\u001e\u0002\u001c\u0002\u001f\u0013\b\u0003M\u001cDbz_Q@}p_QOgsC\u001dYVI\u0004UAAj_ga\u0004\u0012\u0000K\u001d\u0007_t\u0019b\bCx\u0002UeGat\u001fTTCBLER`\u0006\u0001\r\f\u0012\u0006\u0005N^^\u0002acH~r\u0004_\u0003RO|\u000bcd_@~`Rnqrgh\n\u0015\nL\\Nh\u0000~G\u000et\u0000eb]VQ\u0006t^F[ZIGxCdZD\u000b\u0011\u0002OA~LP@\u000fcSDyATQApaT^{|wa]\\\u0001E\u000f\u0013\nJfxve}\u0004J\u0003c{YL\u0007^^yDYQf\bhe\u0005_wg\r\u0010\u0007\bEHpX@||\u0002Z\\uTGyA\u0001JP\u0005t~VkTE\u0000J\\\u000b\u0013\nMr\u0018zTzK}qE]vnvwROuheYvwduvQ\r\u001a\u0005M\u0006z\u001dfXfzvHFc~dXUz}O\u001aB\u0005t\u0002i\u001co_\u0004\u0012\u0003\u0007J\u0006b\u0003\u000eqlfvbEstgu~wB\u0001v@`yI\u0002ZPx\f\u0014\u0003NR\u0002yBZvuD_cd\u0004q]lH]\u0007bD}pCe\t\u0004t\n",
                4: "w^_R", 6: 11, 7: "\u0014\u0004aqrg\u0015\u0013", 8: "1.132.1", 9: 3, 10: 2,
                11: "\u0003bbSQ6wxegh9qAdV2KyoVleA17yPmYF+yTnOrl+JMknmppeUBe5ZsiHueP2mZZ4KOs6b2Ail1S9z3qIeU9hGFZ2M6PP39/zjIc/RFVPAkgDagySswMVmYaPhkzU5IqNPow2843fyQUz9xI10NdMhl1WiI4Y6wCXBotiUS9wSgujQ4j0fWXUyklCxBWo8r27hyoGSVrPdTPXFMnJJpPRRFFmWqc3fWvMg+BNfxSRJOZRSrkzG0nNvSIJ4uZB2pqAlHIPEYx7bI6zsgwUVDiLZJKTUTyuCGbOd1DegDUFfazFesTG1LJknT5WhgzCsrBIy+f2l+LeJe5DW7wEwNaHambM7ECXcJcLIhB9kJJsW0tFvXkk3HSdcQ8N1K6wjSKWhpkW0kV8Zrjj0jkhS/7AZ6T9GJRIA827YDtTorBvbx1UkXjYrqYI1nSa2GaMexGnqlurc5DE3v1R+mUBI9GqmjEPgTSYVBxyeCdQMHaMXGtspAhvkiO84ToU87sP45pylDEfFOVoc/rcmdzWeqlYPsv6txKRtIHcb0cO+MoVShoU8ZUVRDF3znbqzVrscPIfplBaa79lwvQqzRubLl9XY="
            },
            11: {1: "IDC4", 2: 281, 3: "ME"},
            13: "fr", 16: "7OR\u0019", 20: "\b\u0015", 27: "\bH\u0010\u0003"
        }
    }
    return await GeneRaTePk((await CrEaTe_ProTo(skinz)).hex(), '0515', K, V)


async def SKANHAIYAAccepted(uid, code, K, V, region):
    fields = {
        1: 4,
        2: {
            1: int(uid), 3: int(uid),
            4: "rYUW\u0017\t\u0007NR\u000f\u0005\u0004\\W\u0002\u000fV\u0004TPQ\u0003\u000f\u0005\u0004]\u0005\u000b\u0000\u0002W\u0005\r\nVY\u0004\u0007\u0007\u0007\u0017\u0001\bNQ\fS\u0005\u000e\u0006\f\u0005\rT\u0002\r\u0000TS\u0007U\u0004X\u0006RY\u0005\u0003\u0003SW\u0000\u000eQ\u0000^\u0014\u0003\u0004JXS\u000f\u0000g{gqfePblEZJp{_xU\bmQW\f\u0007\u000f\u0015\u0007H\\U^CHXh@Ax`\u000f~\rPN~Nz\\\u001fr_ckPU\u000b\u0015\u0005\u0003Ekfp\u007fcY\u0001nWV\u0002\u0005azE~N\u0007HTg\u0007w}@\u0002{\t\u0013\u0001NeNP]DUf|]ugINs{\u0001\\rAgB_\u0004fA]\u0004\r\u001a\u0000HpOv\\\u0005|gS\u0019\\A\u007fWW\u0003\u007fTqFGi\u0004Qr\u0019dW\u0004\u0011\rD\u0002yeZ]A\u0016a\u0007Ungeg\u0007E\\P\u001b\u000b\u0004\u0005dd\ff\r\u000f\u0017\t\u000fNRyZd\u0012tZ\fe\u0007AGv\u007fw]{P\u001c\u007f\u000ff\u0005ZJK\u0004\u0005\u0014\u0001Jgq\u001frymsB\u0001\u000fd`\u001bj~[}\u0004SDZ|IxKB\u0000\n\u0011\u0002J^`tjYN\u0007WQdE[PQ\u0002_{VP`S\t\u007f\u001dP\n\u000f\u000f\u0015\u0004\u0004L{V\u0003@yP[rgJ{Hpk\u0001\u000bw\u0001Agt_\u0003HxPc\u000b\u0017\u0005E`y\ngWoy\u0006S{A\u001b``Y\u0002Xzw}dDWOKsg\t\u0013\u000eNf\u000e\\`\u0005AwJc\u0003BM\u0001^\u0000R\u0002Qoh]tbS~`G\r\u001a\u0004HibAQ\u000f^XNt~kDUWaeaNqcLQ]Py[G\u0004",
            8: 1,
            9: {
                1: "08FBA33CFF105FDD02030A01111100000003000100020000B687046B0D6D2083467625141101030175a63c900e748c3f6a311e04000000ff00040202cacfa16d",
                2: 197,
                3: "735154531406054a035305025a0e50560f5100040250020f5e0401520653000303505e0d520302501500064d705548424e1f051a001e12040a441d45677f5a56477574565e4f6274451d585849005a4f456d5b64670c1400496d017842740c670100040069536e72586c02016e657e566b524403081500044d0d515b637f757c19095c7c510b00417f565e5e066f5b584d6e02400a160e4d58496d0177400e750763605c575d0f7d5f475e5f4c407f4b60534b0b140549751e66407a4860726e44400e6103557e515c646f43577106077b60051b0f4b4e474e58457e4f615c01406000051e0361516e7b67614e040102540c1609004a0e40730f62517f446a135179507e706850547f7e7a67795553597c0a1206445b456640046265725c4d505d446d50737b7c42035970486370645e0b12034d506f5c7a1c554f574b0e765a0f0a7364505203477569456c6c420f0a1604014b647149136c186f795f5d78755e550e7842545e53747b08705f7f5d0a14004a08666b5a5b5f00045c7f5e584d72584262705f56055c61475564790515004b76514178587f52797a0f077a070953507d7f4d784f794f667b4256081b0e4a75627d4778417a06717574747c4c78557b4b7a0a697f0e714573600a",
                4: "{Y_R", 6: 13, 7: "1c6f017306741513", 8: "2.126.22", 9: 2, 10: 1,
                11: "036262535136784d584e38742b416456324b796f566c6537392f763672324d4773683377706379634f6b6b6f7447397934523930517432797246474c464c624c777a7747344d4d5257623146756d2b6556777a62597736743973492b787059612f55596e43465a59485235713348705830306c485a6f3632565145574e7145705866414c38734a754646575247386d376f5444566a4c484c576e714c52576f4e653236437a734c346a4144482b71694b55384d71476c5936546669544863716c487a345568463869396a365233366d49774b71746c36714f797568513854367945714b69742f45466d2b3636634b787649304f384d6c41385166454b6253467366477a2f30684e6a543873305369722f3962635a2f4679376c752f61632f366765704d415734566b442b36374f535756473665377a775a79312b797a42334b70632b7571782b577437414d39727761644439575765704570567849526d66654f5847627775787a68574b5664344c49586f415a364b387063647450627953575857455135706a542b653669365a2f6177444a3179356f774d5a534f64487262392b7877424a4d444f7848565a7a483372547a30314a316738517675466b656c3042433746473630683456427041494457487956684e794b4f5145507139467a4a6272686b316146306768766578512f6a2f484767426a5268675134645243372b477a5a687a2b77505967376454746f2b494d56363774642b54435653314234346b4148395a6d415872763758615941626477644e664f533170484875736b7336346f72463452534d3772656345417661484e61484854314c5545686e786a5a616d4d4f303d"
            },
            10: str(code),
            11: {1: "IDC3", 2: 84, 3: "BD"},
            13: "en", 16: "374f5219",
            20: {1: 21}, 23: "a_1477547277882450725", 27: {1: 2, 2: 8}
        }
    }
    return await GeneRaTePk((await CrEaTe_ProTo(fields)).hex(), '0515', K, V)


async def accept_squad_invite(group_id, joiner_account_id, invitee_type, key, iv, region="bd"):
    fields = {1: 38, 2: {1: int(group_id), 2: int(joiner_account_id), 8: int(invitee_type)}}
    pkt_type = '0514' if region.lower() == "ind" else ('0519' if region.lower() == "bd" else '0515')
    return await GeneRaTePk((await CrEaTe_ProTo(fields)).hex(), pkt_type, key, iv)


async def leave_channel_req(channel_id, channel_type, key, iv):
    fields = {1: 4, 2: {1: int(channel_id), 2: int(channel_type), 3: "en"}}
    return await GeneRaTePk((await CrEaTe_ProTo(fields)).hex(), '1215', key, iv)


async def SPamSqForSpm(Uid, K, V):
    same_value = random.choice([4096, 16384, 8192])
    fields = {
        1: 33,
        2: {
            1: int(Uid), 2: "ME", 3: 1, 4: 1,
            5: bytes([1, 7, 9, 10, 11, 18, 25, 26, 32]),
            6: "TT:[C][B][FF0000] @lite_72",
            7: 330, 8: 1000, 10: "ME",
            11: bytes([49,97,99,52,98,56,48,101,99,102,48,52,55,56,97,52,52,50,48,51,98,102,56,102,97,99,54,49,50,48,102,53]),
            12: 1, 13: int(Uid),
            14: {1: 2203434355, 2: 8, 3: "\u0010\u0015\b\n\u000b\u0013\f\u000f\u0011\u0004\u0007\u0002\u0003\r\u000e\u0012\u0001\u0005\u0006"},
            16: 1, 17: 1, 18: 312, 19: 46,
            23: bytes([16, 1, 24, 1]),
            24: await xBunnEr(), 26: "", 28: "",
            31: {1: 1, 2: same_value}, 32: same_value,
            34: {1: int(Uid), 2: 8, 3: bytes([15,6,21,8,10,11,19,12,17,4,14,20,7,2,1,5,16,3,13,18])}
        },
        10: "en", 13: {2: 1, 3: 1}
    }
    return await GeneRaTePk((await CrEaTe_ProTo(fields)).hex(), '0515', K, V)


async def GhostPakcet(player_id, nm, secret_code, key, iv):
    fields = {
        1: 61,
        2: {
            1: int(player_id),
            2: {
                1: int(player_id), 2: 1159,
                3: f"[b][c]{get_random_color()}{nm}", 5: 12, 6: 999, 7: 1,
                8: {2: 1, 3: 1}, 9: 3
            },
            3: secret_code
        }
    }
    return await GeneRaTePk((await CrEaTe_ProTo(fields)).hex(), '0515', key, iv)


async def xSKINZxLag(K, I):
    return await GeneRaTePk((await CrEaTe_ProTo({1: 15, 2: {1: 804266360, 2: 1}})).hex(), '0515', K, I)


async def xBaNchaTxSkInZ(uidd, K, V):
    return await GeneRaTePk((await CrEaTe_ProTo({1: 3, 2: {1: int(uidd), 3: "fr", 4: "1750728024661459697_3qind8eeqs"}})).hex(), '1215', K, V)


async def create_lw5_packet1(key, iv):
    fields = {
        1: 1,
        2: {
            2: "0b", 3: 43, 4: 1, 5: "en",
            8: {1: "IDC3", 2: 109, 3: "BD"},
            9: 1, 10: "01090a0b12192027", 11: 1, 13: 1,
            14: {
                1: "08FBA33CFF11B915020FEB099999000002BF000C02B3024798E574700E9B7471467625142200004375a63c900e748c3f6a311e04000000ff42002b09cacfa16d",
                2: 1023,
                3: "715c5f561b06054a03530500570555590f5100040250000255010e520653000303525306570c02501500064d72584347411f051a001e1206074f184a677f5a564775765b554a6d74451d58584902574440625b64670c14004b600a7d4d740c670100040264586b7d586c02016e657c5b60574b03081500044d60795258726206047f04600f405b18710347746242085f055442530a160e4d58496f0c7c4501750763605c575f02765a485e5f4c407f4b625e400e1b054973535b40655e5151566e6507797e6b47727a1c6e455762637d650708100a447e704c1e530200437a604b66065d595f58444c5a06095a6c44677a0c14040b4f705b7d75624374067840416d60067353017f5972506356014354680a12044950406940046265725c4f5d56416250737b7c42035b7d43667f645e0b12034d5262577f13554f574b0e76580201766b50520347756947616747000a1604014b6473441869176f795f5d78755c58057d4d545e53747b08725274580514004a08666b585654050b5c7f5e584d725a4f69755056055c61475566740e100f4b76514178587d5f727f00077a070953507f72467d40794f667b42560a16054f7a627d4778417a047c7e717b7c4c78557b4b7807627a01714573600a",
                4: "{Y_R", 6: 13, 7: "136601706b6f54001513", 8: "2.126.20", 9: 2, 10: 1,
                11: "0362625351367a6e2f56386835416456324b796f566c576a3265735033734558335070623443526c656c47355732327673496e477a425a49677375684a664336766942532f4277526d3632374a624a724c562b586b664c516c6749424634615664544e34473869494c456e4c7643347754354670754e66444b7746367765466d675a2b2b36704d57694549677343415756457144554a454d737271515a306b544266635a45334959485661774d5332622b4f6b5a477a755171576e3645624c6a3932646c31307754614d55714e355556796742506f454572376651673249754332545a773333796c71493838627562512f6e425072353577785436617955544d63624d2b756d4542345a736c5165504d58725365737864622f30577967786849384a352f73484f685730494a49643450534b6d6a41734b315251495257634c35646355554b457a6d33334475735877384a5267483364412b66414b336433726a4241317954327451326c2f73584c6d4b4b6456707062624b4f3272694c384947382b634a3863506533314241456d517876744f495631323658394c4b35414c6a38533631526d6159617077676e4579724a5a7a624d4c596c3542554b6d7934473546334c6152454c4e6d726a684f557065462f39686f64356c526378623250777244566d455665715355764a456548644e375279344c707035563466392f6f6d3837426b5a6c6159364c5439396b5579554266434c5538647a4a2b43655a35784a44585064654a51686e46496945506e7a506d32334b637a2b512b384a51307a522b5a5a41762b694873454748516a536e61467862356a517a526c374f5a793241385731437263513d"
            },
            19: 329, 21: "374f5219", 24: {1: 21}, 27: "a_1477547277882450725"
        }
    }
    return await GeneRaTePk((await CrEaTe_ProTo(fields)).hex(), '0515', key, iv)


async def create_lw5_packet2(key, iv):
    return await GeneRaTePk(
        (await CrEaTe_ProTo({1: 17, 2: {1: 17165783357, 2: 1, 3: 4, 4: 6100, 5: b'\x1a', 8: 5, 13: 329}})).hex(),
        '0515', key, iv
    )


async def send_sticker_packet(target_uid, chat_id, key, iv, nickname="ᴮᴼᵀＤＯＸ"):
    try:
        sticker_value = get_random_sticker()
        fields = {
            1: 1,
            2: {
                1: int(target_uid), 2: int(chat_id),
                5: int(time.time()),
                8: f'{{"StickerStr" : "{sticker_value}", "type":"Sticker"}}',
                9: {
                    1: f"[C][B][FF0000]{nickname}", 2: get_random_avatar(), 4: 330, 5: 827001007,
                    8: "SHAKIB-Tᴄᴩ TEAM", 10: 1, 11: 66, 12: 66, 13: {1: 2},
                    14: {1: 1158053040, 2: 8, 3: b"\x10\x15\x08\x0a\x0b\x15\x0c\x0f\x11\x04\x07\x02\x03\x0d\x0e\x12\x01\x05\x06"}
                },
                10: "en", 13: {2: 2, 3: 1}, 14: {}
            }
        }
        packet_hex = (await CrEaTe_ProTo(fields)).hex()
        encrypted = await encrypt_packet(packet_hex, key, iv)
        pl = len(encrypted) // 2
        hl = f"{pl:04x}"
        prefix = "121500" + ("0" * (6 - len(hl)))
        return bytes.fromhex(prefix + hl + encrypted)
    except Exception as e:
        print(f"❌ Sticker error: {e}")
        return None


async def animation_packet(animation_id, key, iv):
    fields = {1: 88, 2: {1: {1: int(animation_id)}}}
    packet_hex = (await CrEaTe_ProTo(fields)).hex()
    encrypted = await encrypt_packet(packet_hex, key, iv)
    pl = len(encrypted) // 2
    hl = format(pl, 'x')
    final = "051500" + "0" * (6 - len(hl)) + hl + encrypted
    return bytes.fromhex(final)


async def Look_Changer(bundle_id, key, iv, look_type=1, region="bd"):
    fields = {1: 88, 2: {1: {1: bundle_id, 2: look_type}, 2: 2}}
    packet_hex = (await CrEaTe_ProTo(fields)).hex()
    encrypted = await encrypt_packet(packet_hex, key, iv)
    hl = await DecodE_HeX(len(encrypted) // 2)
    if region.lower() == "ind":
        pt = "0514"
    elif region.lower() == "bd":
        pt = "0519"
    else:
        pt = "0515"
    if len(hl) == 2:
        h = f"{pt}000000"
    elif len(hl) == 3:
        h = f"{pt}00000"
    elif len(hl) == 4:
        h = f"{pt}0000"
    elif len(hl) == 5:
        h = f"{pt}000"
    else:
        h = f"{pt}000000"
    return bytes.fromhex(h + hl + encrypted)


async def banecipher(target_uid, key, iv):
    banner_text = ".\n.\n.\n[b][FF0000]SHAKIB-Tᴄᴩ[FFFFFF] ⚡\n.\n.\n."
    fields = {1: 5, 2: {1: int(target_uid), 2: 1, 3: int(target_uid), 4: banner_text}}
    packet_hex = (await CrEaTe_ProTo(fields)).hex()
    encrypted = await encrypt_packet(packet_hex, key, iv)
    hl = await DecodE_HeX(len(encrypted) // 2)
    if len(hl) == 2:
        f = "0515000000"
    elif len(hl) == 3:
        f = "051500000"
    elif len(hl) == 4:
        f = "05150000"
    elif len(hl) == 5:
        f = "0515000"
    else:
        f = "0515000000"
    return bytes.fromhex(f + hl + encrypted)


async def banecipher1(target_uid, key, iv):
    gay_text = ".\n.\n.\n[b][FF0000]SHAKIB-Tᴄᴩ ⚡[FFFFFF]\n.\n.\n."
    fields = {1: int(target_uid), 2: 5, 4: 50, 5: {1: int(target_uid), 2: gay_text}}
    packet_hex = (await CrEaTe_ProTo(fields)).hex()
    encrypted = await encrypt_packet(packet_hex, key, iv)
    hl = await DecodE_HeX(len(encrypted) // 2)
    if len(hl) == 2:
        f = "0515000000"
    elif len(hl) == 3:
        f = "051500000"
    elif len(hl) == 4:
        f = "05150000"
    elif len(hl) == 5:
        f = "0515000"
    else:
        f = "0515000000"
    return bytes.fromhex(f + hl + encrypted)


async def convert_kyro_to_your_system(target_uid, chat_id, key, iv, nickname="ᴮᴼᵀＤＯＸ", title_id=None):
    try:
        if title_id is None:
            available_titles = [905090075, 904990072, 904990069, 905190079, 904090014, 904090015,
                                904090024, 904090025, 904090026, 904090027, 904990070, 904990071]
            title_id = random.choice(available_titles)
        fields = {
            1: 1,
            2: {
                1: int(target_uid), 2: int(chat_id),
                5: int(time.time()),
                8: f'{{"TitleID":{title_id},"type":"Title"}}',
                9: {
                    1: f"[C][B][FF0000]{nickname}", 2: get_random_avatar(), 4: 330, 5: 827001007,
                    8: "SHAKIB-Tᴄᴩ TEAM", 10: 1, 11: 1, 13: {1: 2},
                    14: {1: 1158053040, 2: 8, 3: b"\x10\x15\x08\x0a\x0b\x15\x0c\x0f\x11\x04\x07\x02\x03\x0d\x0e\x12\x01\x05\x06"}
                },
                10: "en", 13: {2: 2, 3: 1}, 14: {}
            }
        }
        packet_hex = (await CrEaTe_ProTo(fields)).hex()
        encrypted = await encrypt_packet(packet_hex, key, iv)
        pl = len(encrypted) // 2
        hl = f"{pl:04x}"
        prefix = "121500" + ("0" * (6 - len(hl)))
        return bytes.fromhex(prefix + hl + encrypted)
    except Exception as e:
        print(f"❌ Title error: {e}")
        return None


# ═══════════════════════════════════════════════════════════════
# 3bot_core.py — SHAKIB-Tᴄᴩ SUPER BOT (Loops)
# ═══════════════════════════════════════════════════════════════

async def spm_loop(uid, key, iv, interval=0.5):
    while True:
        try:
            if online_writer is not None:
                packet = await SPamSqForSpm(uid, key, iv)
                await SEndPacKeT(whisper_writer, online_writer, 'OnLine', packet)
            else:
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            break
        except Exception as e:
            print(f"spm_loop error for {uid}: {e}")
        await ff_guard.jitter_sleep(interval)


async def ban_loop(key, iv, interval=0.5):
    global ban_running, ban_targets
    ban_running = True
    while ban_running:
        if online_writer is not None and ban_targets:
            for uid in list(ban_targets):
                try:
                    ban_pkt = await xBaNchaTxSkInZ(uid, key, iv)
                    await SEndPacKeT(whisper_writer, online_writer, 'OnLine', ban_pkt)
                except Exception as e:
                    print(f"Ban error: {e}")
        await ff_guard.jitter_sleep(interval)


async def evo_gun_cycle(uids, evo_ids_list, key, iv, region):
    global evo_cycle_running
    cc = 0
    while evo_cycle_running:
        cc += 1
        for emote_id in evo_ids_list:
            if not evo_cycle_running:
                break
            for uid_str in uids:
                try:
                    H = await Emote_k(int(uid_str), int(emote_id), key, iv, region)
                    await SEndPacKeT(whisper_writer, online_writer, 'OnLine', H)
                except Exception as e:
                    print(f"Emote error: {e}")
            if evo_cycle_running:
                for i in range(5):
                    if not evo_cycle_running:
                        break
                    await asyncio.sleep(1)
        if evo_cycle_running:
            await asyncio.sleep(2)


async def fast_emote_spam(uids, emote_id, key, iv, region):
    global fast_spam_running
    count = 0
    limit = _env_limit("FF_FAST_LIMIT", 0 if ff_guard.strong else 25)
    while fast_spam_running and (limit == 0 or count < limit):
        for uid in uids:
            try:
                H = await Emote_k(int(uid), int(emote_id), key, iv, region)
                await SEndPacKeT(whisper_writer, online_writer, 'OnLine', H)
            except Exception:
                pass
        count += 1
        await ff_guard.jitter_sleep(0.08)


async def custom_emote_spam(uid, emote_id, times, key, iv, region):
    global custom_spam_running
    count = 0
    limit = times if (times and times > 0) else (0 if ff_guard.strong else 0)
    while custom_spam_running and (limit == 0 or count < limit):
        try:
            H = await Emote_k(int(uid), int(emote_id), key, iv, region)
            await SEndPacKeT(whisper_writer, online_writer, 'OnLine', H)
            count += 1
            await ff_guard.jitter_sleep(0.08)
        except Exception:
            break


async def reject_spam_loop(target_uid, key, iv):
    global reject_spam_running
    count = 0
    limit = _env_limit("FF_REJECT_LIMIT", 0 if ff_guard.strong else 150)
    while reject_spam_running and (limit == 0 or count < limit):
        try:
            p1 = await banecipher1(target_uid, key, iv)
            p2 = await banecipher(target_uid, key, iv)
            await SEndPacKeT(whisper_writer, online_writer, 'OnLine', p1)
            await ff_guard.jitter_sleep(0.08)
            await SEndPacKeT(whisper_writer, online_writer, 'OnLine', p2)
            count += 1
            await ff_guard.jitter_sleep(0.16)
        except Exception as e:
            print(f"Reject error: {e}")
            break
    return count


async def msg_spam_loop(message_text, times, chat_id, key, iv, region):
    global msg_spam_running
    count = 0
    limit = times if (times and times > 0) else 0
    while msg_spam_running and (limit == 0 or count < limit):
        try:
            colorful = await get_colorful_message(message_text, count + 1)
            msg_packet = await xSEndMsgsQQ(colorful, int(chat_id), key, iv)
            if msg_packet and whisper_writer:
                await SEndPacKeT(whisper_writer, online_writer, 'ChaT', msg_packet)
                count += 1
                await ff_guard.jitter_sleep(0.08)
        except Exception as e:
            print(f"Msg error: {e}")
            break
    return count


async def xSEndMsgsQQ(Msg, id, K, V):
    fields = {
        1: id, 2: id, 4: Msg, 5: 1756580149, 7: 2, 8: 904990072,
        9: {
            1: "SHAKIB-Tᴄᴩ - C4", 2: get_random_avatar(), 4: 330, 5: 1001000001,
            8: "SHAKIB-Tᴄᴩ - C4", 10: 1, 11: 1, 13: {1: 2},
            14: {1: 1158053040, 2: 8, 3: "\u0010\u0015\b\n\u000b\u0015\f\u000f\u0011\u0004\u0007\u0002\u0003\r\u000e\u0012\u0001\u0005\u0006"}
        },
        10: "en", 13: {2: 2, 3: 1}
    }
    Pk = (await CrEaTe_ProTo(fields)).hex()
    Pk = "080112" + await EnC_Uid(len(Pk) // 2, Tp='Uid') + Pk
    return await GeneRaTePk(Pk, '1201', K, V)


async def send_wave_messages(message_text, repeats, chat_id, key, iv, region):
    global msg_spam_running
    count = 0
    total_cycles = 0
    while msg_spam_running and total_cycles < repeats:
        try:
            for i in range(1, len(message_text) + 1):
                if not msg_spam_running:
                    break
                partial = message_text[:i]
                colorful = await get_colorful_message(partial, i)
                msg_packet = await xSEndMsgsQ(colorful, int(chat_id), key, iv)
                if msg_packet and whisper_writer:
                    await SEndPacKeT(whisper_writer, online_writer, 'ChaT', msg_packet)
                    count += 1
                    await asyncio.sleep(0.1)
            for i in range(len(message_text) - 1, 0, -1):
                if not msg_spam_running:
                    break
                partial = message_text[:i]
                colorful = await get_colorful_message(partial, i)
                msg_packet = await xSEndMsgsQQ(colorful, int(chat_id), key, iv)
                if msg_packet and whisper_writer:
                    await SEndPacKeT(whisper_writer, online_writer, 'ChaT', msg_packet)
                    count += 1
                    await asyncio.sleep(0.1)
            total_cycles += 1
        except Exception as e:
            print(f"Wave error: {e}")
            break
    return count, total_cycles


async def freeze_emote_spam(uid, key, iv, region, chat_type, chat_id, sender_uid):
    global freeze_running
    FREEZE_EMOTES = [909052010, 909052010, 909052010]
    cycles = 0
    limit = _env_limit("FF_FREEZE_LIMIT", 10)
    while freeze_running and (limit == 0 or cycles < limit):
        for emote_id in FREEZE_EMOTES:
            if not freeze_running:
                break
            try:
                emote_packet = await Emote_k(int(uid), emote_id, key, iv, region)
                await SEndPacKeT(whisper_writer, online_writer, 'OnLine', emote_packet)
                await asyncio.sleep(0.1)
            except Exception:
                pass
        cycles += 1
        await asyncio.sleep(1)
    return cycles


# ═══════════════════════════════════════════════════════════════
# 4bot_core.py — SHAKIB-Tᴄᴩ SUPER BOT (API + Helpers)
# ═══════════════════════════════════════════════════════════════

def _ff_api_urls(path: str) -> list:
    path = "/" + path.lstrip("/")
    reg = str(region or "ME").upper()
    bases = []
    if LIVE_SERVER_URL:
        bases.append(LIVE_SERVER_URL.rstrip("/"))
    if reg == "IND":
        bases.append("https://client.ind.freefiremobile.com")
    elif reg in ("US", "NA", "BR", "SAC"):
        bases.append("https://client.us.freefiremobile.com")
    for b in (
        "https://clientbp.ppmainecoonghj.com",
        "https://clientbp.common.ggbluefox.com",
    ):
        if b not in bases:
            bases.append(b)
    return [b + path for b in bases]

def _ff_ob56_headers(token: str) -> dict:
    return {
        "Authorization": f"Bearer {token}",
        "User-Agent": "UnityPlayer/2018.4.12f1 (UnityWebRequest/1.0, libcurl/8.5.0-DEV)",
        "Connection": "Keep-Alive",
        "Accept-Encoding": "gzip",
        "Content-Type": "application/x-www-form-urlencoded",
        "Expect": "100-continue",
        "X-Unity-Version": "2018.4.12f1",
        "X-GA": "v1 1",
        "X-GA-SV": str(int(time.time())),
        "ReleaseVersion": str(LIVE_RELEASE_VERSION or "OB56"),
    }

def _ff_aes_candidates(raw_bytes: bytes) -> list:
    """Return OB56-encrypted payload first, then legacy OB55 fallback."""
    out = []
    # OB56 key/iv (from core.py)
    for kb, ib in (
        (b"4>!?DMF*4U+:T$.4", b"tru1*eN!tIC.b}j~"),
        (bytes([89, 103, 38, 116, 99, 37, 68, 69, 117, 104, 54, 37, 90, 99, 94, 56]),
         bytes([54, 111, 121, 90, 68, 114, 50, 50, 69, 51, 121, 99, 104, 106, 77, 37])),
    ):
        try:
            out.append(AES.new(kb, AES.MODE_CBC, ib).encrypt(pad(raw_bytes, AES.block_size)))
        except Exception:
            pass
    return out

async def send_friend_request(target_uid, token, region):
    try:
        encrypted_id = Encrypt_ID(target_uid)
        raw_bytes = bytes.fromhex(f"08a7c4839f1e10{encrypted_id}1801")
        headers = _ff_ob56_headers(token)
        errs = []
        timeout = aiohttp.ClientTimeout(total=10)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            for url in _ff_api_urls("/RequestAddingFriend"):
                host = url.split("/")[2]
                for ep in _ff_aes_candidates(raw_bytes):
                    try:
                        async with session.post(url, headers=headers, data=ep, ssl=False) as r:
                            if r.status in (200, 201):
                                return True, "✅ تم إرسال طلب الصداقة بنجاح"
                            body_txt = (await r.text(errors="ignore"))[:60].replace("\n", " ").strip()
                            if "BR_FRIEND_ALREADY" in body_txt:
                                return True, "✅ اللاعب صديق أصلاً أو الطلب مُرسل مسبقاً"
                            errs.append(f"{host}:{r.status} {body_txt}".strip())
                    except Exception:
                        errs.append(f"{host}:ERR")
                        break
        return False, "❌ تعذر الإرسال (" + " | ".join(errs[:3]) + ")"
    except Exception as e:
        return False, f"❌ خطأ: {str(e)}"

async def remove_friend(target_uid, token, region):
    try:
        import RemoveFriend_Req_pb2 as RemoveFriend_Req_pb2
        msg = RemoveFriend_Req_pb2.RemoveFriend()
        author = bot_uid if str(bot_uid).isdigit() else admin_uid
        msg.AuthorUid = int(author)
        msg.TargetUid = int(target_uid)
        raw_bytes = msg.SerializeToString()
        headers = _ff_ob56_headers(token)
        errs = []
        timeout = aiohttp.ClientTimeout(total=10)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            for url in _ff_api_urls("/RemoveFriend"):
                host = url.split("/")[2]
                for eb in _ff_aes_candidates(raw_bytes):
                    try:
                        async with session.post(url, data=eb, headers=headers, ssl=False) as r:
                            if r.status in (200, 201):
                                return True, "✅ تم حذف الصديق بنجاح"
                            body_txt = (await r.text(errors="ignore"))[:60].replace("\n", " ").strip()
                            errs.append(f"{host}:{r.status} {body_txt}".strip())
                    except Exception:
                        errs.append(f"{host}:ERR")
                        break
        return False, "❌ تعذر الحذف (" + " | ".join(errs[:3]) + ")"
    except Exception as e:
        return False, f"❌ خطأ: {str(e)}"



async def request_join_clan(clan_id, token, region="ME"):
    """Attempt to send an OB56 clan join request for clan_id via HTTP API."""
    try:
        cid_int = int(str(clan_id).strip())
        # Protobuf field 1 (varint) = clan_id
        def _varint(n: int) -> bytes:
            out = bytearray()
            while n >= 0x80:
                out.append((n & 0x7F) | 0x80)
                n >>= 7
            out.append(n)
            return bytes(out)

        raw_bytes = b"\x08" + _varint(cid_int)
        headers = _ff_ob56_headers(token)
        timeout = aiohttp.ClientTimeout(total=10)
        errs = []
        async with aiohttp.ClientSession(timeout=timeout) as session:
            for endpoint in ("/RequestJoinClan", "/JoinClan"):
                for url in _ff_api_urls(endpoint):
                    host = url.split("/")[2]
                    for ep in _ff_aes_candidates(raw_bytes):
                        try:
                            async with session.post(url, headers=headers, data=ep, ssl=False) as r:
                                txt = (await r.text(errors="ignore"))[:80].replace("\n", " ").strip()
                                print(f"[JOIN_CLAN] {url} status={r.status} body={txt}")
                                if r.status in (200, 201):
                                    return True, f"✅ تم إرسال طلب الانضمام للكلان {cid_int} بنجاح"
                                if "ALREADY" in txt.upper():
                                    return True, f"✅ البوت عضو أو طلب الانضمام مرسل بالفعل للكلان {cid_int}"
                                errs.append(f"{host}{endpoint}:{r.status}")
                        except Exception as ex:
                            errs.append(f"{host}:{type(ex).__name__}")
        return False, f"❌ تعذر إرسال طلب الانضمام للكلان ({', '.join(errs[:3])})"
    except Exception as e:
        return False, f"❌ خطأ: {e}"


async def check_banned(player_id):
    try:
        url = f"https://ff.garena.com/api/antihack/check_banned?lang=en&uid={player_id}"
        headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 10)", "Accept": "application/json",
            "referer": "https://ff.garena.com/en/support/",
            "x-requested-with": "B6FksShzIgjfrYImLpTsadjS86sddhFH"
        }
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, ssl=False) as r:
                if r.status == 200:
                    return True, await r.json()
                return False, f"فشل: {r.status}"
    except Exception as e:
        return False, f"خطأ: {str(e)}"


async def get_player_info(player_id):
    try:
        url = f"https://nirob-x-info.vercel.app/info?uid={player_id}"
        async with aiohttp.ClientSession() as session:
            async with session.get(url, ssl=False) as r:
                if r.status == 200:
                    return True, await r.json()
                return False, f"فشل: {r.status}"
    except Exception as e:
        return False, f"خطأ: {str(e)}"


def format_player_info(data):
    basic = data.get("basicInfo", {})
    clan = data.get("clanBasicInfo", {})
    captain = data.get("captainBasicInfo", {})
    pet = data.get("petInfo", {})
    social = data.get("socialInfo", {})
    credit = data.get("creditScoreInfo", {})
    diamond = data.get("diamondCostRes", {})

    def x(v):
        return str(v) if v else "0"

    m1 = (f"[b][c]{get_random_color()} 🎮 PLAYER INFO\n"
          f"[b][c][FFFFFF]Name : {captain.get('nickname', basic.get('nickname', 'Unknown'))}\n"
          f"[b][c][FFFFFF]UID : {x(captain.get('accountId', basic.get('accountId', '0')))}\n"
          f"[b][c][FFFFFF]Likes : {x(captain.get('liked', basic.get('liked', '0')))}\n"
          f"[b][c][FFFFFF]Level : {captain.get('level', basic.get('level', '0'))}\n"
          f"[b][c][FFFFFF]Region : {captain.get('region', basic.get('region', 'Unknown'))}")

    m2 = (f"[b][c]{get_random_color()} 🏰 GUILD INFO\n"
          f"[b][c][FFFFFF]Guild : {clan.get('clanName', 'No Guild')}\n"
          f"[b][c][FFFFFF]Guild ID : {x(clan.get('clanId', '0'))}\n"
          f"[b][c][FFFFFF]Leader : {x(clan.get('captainId', 'Unknown'))}\n"
          f"[b][c][FFFFFF]Members : {clan.get('memberNum', '0')}/{clan.get('capacity', '0')}\n"
          f"[b][c][FFFFFF]Level : {clan.get('clanLevel', '0')}")

    m3 = (f"[b][c]{get_random_color()} ℹ️ EXTRA INFO\n"
          f"[b][c][FFFFFF]Pet : {pet.get('name', 'N/A')} (Lv {pet.get('level', 'N/A')})\n"
          f"[b][c][FFFFFF]Credit : {credit.get('creditScore', 'N/A')}\n"
          f"[b][c][FFFFFF]Diamond : {diamond.get('diamondCost', 'N/A')}\n"
          f"[b][c][FFFFFF]Bio : {social.get('signature', 'N/A')}")

    return m1, m2, m3


def format_check_result(data):
    try:
        return (f"[b][c]{get_random_color()} 🔍 فحص البان\n"
                f"[b][c][FFFFFF]النوع: {data.get('ban_type', 'غير معروف')}\n"
                f"[b][c][FFFFFF]المدة: {data.get('ban_duration', 'غير معروف')}")
    except Exception as e:
        return f"[b][c]خطأ: {str(e)}"


# ═══════════════════════════════════════════════════════════════
# 4bot_core.py (B) — Status cache + Mimic + /hi + /check
# ═══════════════════════════════════════════════════════════════

async def createpacketinfo(uid, key, iv):
    try:
        ida = await EnC_Uid(uid, Tp='Uid')
        if len(ida) == 8:
            packet = f'080112080a04{ida}1005'
        elif len(ida) == 10:
            packet = f"080112090a05{ida}1005"
        else:
            packet = f"080112090A05{ida}1005"
        return await GeneRaTePk(packet, '0f15', key, iv)
    except Exception as e:
        print(f"createpacketinfo error: {e}")
        return None


def get_available_room(hex_packet):
    try:
        return json.dumps(PrOtO(hex_packet))
    except Exception as e:
        print(f"get_available_room error: {e}")
        return None


def get_player_status(packet):
    j = get_available_room(packet)
    if not j:
        return "OFFLINE"
    p = json.loads(j)
    try:
        data = p["5"]["data"]["1"]["data"]
        st   = data["3"]["data"]
        if st == 1:
            return "SOLO"
        if st == 2:
            if "9" in data and "data" in data["9"]:
                gc = data["9"]["data"]
                mx = data["10"]["data"] + 1
                return f"INSQUAD ({gc}/{mx})"
            return "INSQUAD"
        if st in (3, 5):
            return "INGAME"
        if st == 4:
            return "IN ROOM"
        if st in (6, 7):
            return "IN SOCIAL ISLAND MODE"
        return "NOTFOUND"
    except Exception:
        return "OFFLINE"


def get_idroom_by_idplayer(packet):
    try:
        p = json.loads(get_available_room(packet))
        return p["5"]["data"]["1"]["data"]["15"]["data"]
    except Exception:
        return None


def get_leader(packet):
    try:
        p = json.loads(get_available_room(packet))
        return p["5"]["data"]["1"]["data"]["8"]["data"]
    except Exception:
        return None


def save_to_cache(player_id, data):
    cache = {}
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "rb") as f:
                cache = pickle.load(f)
        except Exception:
            cache = {}
    data["saved_at"] = time.time()
    cache[str(player_id)] = data
    with open(CACHE_FILE, "wb") as f:
        pickle.dump(cache, f)


def load_from_cache(player_id):
    if not os.path.exists(CACHE_FILE):
        return None
    try:
        with open(CACHE_FILE, "rb") as f:
            cache = pickle.load(f)
    except Exception:
        return None
    key = str(player_id)
    if key in cache:
        if time.time() - cache[key].get("saved_at", 0) > CACHE_TIMEOUT:
            del cache[key]
            with open(CACHE_FILE, "wb") as f:
                pickle.dump(cache, f)
            return None
        return cache[key]
    return None


def clear_cache_entry(player_id):
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "rb") as f:
                cache = pickle.load(f)
            cache.pop(str(player_id), None)
            with open(CACHE_FILE, "wb") as f:
                pickle.dump(cache, f)
        except Exception:
            pass


def debug_file_cache():
    if not os.path.exists(CACHE_FILE):
        print("Cache: file does not exist")
        return
    try:
        with open(CACHE_FILE, "rb") as f:
            cache = pickle.load(f)
        print(f"Cache: {len(cache)} entries")
        for k, v in cache.items():
            age = time.time() - v.get("saved_at", 0)
            print(f"  {k}: {v.get('status','?')} (age {age:.1f}s)")
    except Exception as e:
        print(f"Cache debug error: {e}")


# ═══════════════════════════════════════════════════════════════
# /mimic helpers
# ═══════════════════════════════════════════════════════════════

async def extract_emote_info(data_hex, key, iv):
    try:
        packet_json = json.loads(await DeCode_PackEt(data_hex[10:]))
    except Exception:
        return None
    for extractor in (extract_type_21, extract_type_26,
                      extract_type_5, generic_extract):
        info = extractor(packet_json)
        if info and info.get("sender_uid"):
            return info
    return None


def extract_type_21(packet_json):
    if packet_json.get("1") == 21:
        try:
            nested = packet_json["2"]["data"]["5"]["data"]
            sender = nested.get("1", {}).get("data")
            emote  = nested.get("3", {}).get("data")
            if sender and emote:
                return {"sender_uid": sender, "emote_id": emote,
                        "packet_type": 21, "confidence": "high"}
        except Exception:
            pass
    return None


def extract_type_26(packet_json):
    if packet_json.get("1") == 26:
        try:
            data   = packet_json["2"]["data"]
            sender = data.get("1", {}).get("data")
            emote  = data.get("2", {}).get("data")
            if sender and emote:
                return {"sender_uid": sender, "emote_id": emote,
                        "packet_type": 26, "confidence": "high"}
        except Exception:
            pass
    return None


def extract_type_5(packet_json):
    if packet_json.get("1") == 5:
        try:
            data   = packet_json["2"]["data"]
            sender = data.get("1", {}).get("data")
            emote  = data.get("4", {}).get("data") or 909051015
            if sender:
                return {"sender_uid": sender, "emote_id": emote,
                        "packet_type": 5, "confidence": "medium"}
        except Exception:
            pass
    return None


def generic_extract(packet_json):
    uid, emote_id = None, None

    def search(obj):
        nonlocal uid, emote_id
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k == "data" and isinstance(v, (int, str)) and str(v).isdigit():
                    num = int(v)
                    if 1_000_000 < num < 99_999_999_999 and not uid:
                        uid = num
                    elif str(v).startswith("909") and len(str(v)) >= 9:
                        emote_id = num
                elif isinstance(v, dict):
                    search(v)
                elif isinstance(v, list):
                    for item in v:
                        search(item)

    search(packet_json)
    if uid:
        return {"sender_uid": uid,
                "emote_id":   emote_id or 909051015,
                "packet_type": "generic", "confidence": "medium"}
    return None


# ═══════════════════════════════════════════════════════════════
# 4bot_core.py (C) — /hi + /check
# ═══════════════════════════════════════════════════════════════

async def equip_hi_emote(sender_uid, chat_id, chat_type, key, iv, region_default="IND"):
    def fmt_num(n):
        return str(n)

    def first_n(s, n=15):
        if not s:
            return "None"
        s = str(s)
        return s[:n] + ("..." if len(s) > n else "")

    if not is_admin_uid(sender_uid):
        await safe_send_message(
            chat_type,
            f"[B][C][FF0000]❌ هذا الأمر خاص بأدمن البوت فقط.",
            sender_uid, chat_id, key, iv
        )
        return

    if not BOT_UID_FOR_HI or not BOT_PW_FOR_HI:
        await safe_send_message(
            chat_type,
            "[B][C][FF0000]❌ لم يتم تحميل بيانات الحساب من main.py.",
            sender_uid, chat_id, key, iv
        )
        return

    await safe_send_message(
        chat_type,
        (f"[B][C][FFFF00]🔐 STEP {fmt_num(1)}: جاري تحميل بيانات الحساب\n"
         f"[FFFFFF]📁 UID      : [FFFF00]{fmt_num(first_n(BOT_UID_FOR_HI, 5))}...\n"
         f"[FFFFFF]🔑 Password : [FFFF00]{first_n(BOT_PW_FOR_HI, 5)}..."),
        sender_uid, chat_id, key, iv
    )
    await asyncio.sleep(0.5)

    try:
        import  core as login_engine
        result = await login_engine.do_login(BOT_UID_FOR_HI, BOT_PW_FOR_HI, region_default)
    except Exception as e:
        await safe_send_message(
            chat_type, f"[B][C][FF0000]❌ Login error: {str(e)[:100]}",
            sender_uid, chat_id, key, iv
        )
        return

    if not result:
        await safe_send_message(
            chat_type,
            "[B][C][FF0000]❌ Login failed (تم رفض MajorLogin أو GetLoginData)",
            sender_uid, chat_id, key, iv
        )
        return

    jwt_token = result["token"]
    region    = result.get("region", region_default) or region_default

    await safe_send_message(
        chat_type,
        (f"[B][C][00FF00]✅ STEP {fmt_num(2)}: تم تسجيل الدخول بنجاح\n"
         f"[FFFFFF]🌍 Region : [FFFF00]{region}\n"
         f"[FFFFFF]🔑 JWT    : [FFFF00]{first_n(jwt_token, 15)}..."),
        sender_uid, chat_id, key, iv
    )
    await asyncio.sleep(0.5)

    region_server_map = {
        "BD":  "https://clientbp.ppmainecoonghj.com",
        "IND": "https://client.ind.freefiremobile.com",
        "PK":  "https://clientbp.ppmainecoonghj.com",
        "ME":  "https://clientbp.ppmainecoonghj.com",
        "VN":  "https://clientbp.ppmainecoonghj.com",
        "SG":  "https://clientbp.ppmainecoonghj.com",
        "ID":  "https://clientbp.ppmainecoonghj.com",
        "TH":  "https://clientbp.ppmainecoonghj.com",
        "BR":  "https://client.us.freefiremobile.com",
        "NA":  "https://client.us.freefiremobile.com",
        "US":  "https://client.us.freefiremobile.com",
        "RU":  "https://clientbp.ppmainecoonghj.com",
    }
    server_url = region_server_map.get(region.upper())
    if not server_url:
        await safe_send_message(
            chat_type,
            f"[B][C][FF0000]❌ Region '{region}' غير مدعوم.",
            sender_uid, chat_id, key, iv
        )
        return

    await safe_send_message(
        chat_type,
        (f"[B][C][FFFF00]📡 STEP {fmt_num(3)}: ChooseEmote جاري الإرسال\n"
         f"[FFFFFF]🌐 URL  : [FFFF00]{server_url}/ChooseEmote\n"
         f"[FFFFFF]🎭 Emote: [FFFF00]HI (ID: {fmt_num('909000001')})"),
        sender_uid, chat_id, key, iv
    )
    await asyncio.sleep(1.5)

    emote_data = bytes.fromhex("CAF683222A25C7BEFEB51F59544DB313")
    headers = {
        "Accept-Encoding": "gzip",
        "Connection":      "Keep-Alive",
        "Content-Type":    "application/x-www-form-urlencoded",
        "Expect":          "100-continue",
        "ReleaseVersion":  "OB55",
        "User-Agent":      "Dalvik/2.1.0 (Linux; U; Android 9; G011A Build/PI)",
        "X-GA":            "v1 1",
        "X-Unity-Version": "2018.4.11f1",
        "Authorization":   f"Bearer {jwt_token}",
    }
    url = f"{server_url}/ChooseEmote"

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(url, headers=headers, data=emote_data, ssl=False, timeout=10) as resp:
                status_code   = resp.status
                response_body = await resp.read()
                response_text = response_body.decode("utf-8", errors="replace")
    except Exception as e:
        await safe_send_message(
            chat_type, f"[B][C][FF0000]❌ Request failed: {str(e)[:100]}",
            sender_uid, chat_id, key, iv
        )
        return

    bot_nick = result.get("account_name", "Bot")

    if status_code == 200:
        result_msg = (
            f"[B][C][00FF00]✅ STEP {fmt_num(4)}: EMOTE EQUIPPED!\n"
            f"[FFFFFF]────────────────────────────\n"
            f"[FFFF00]👤 Nickname : [00FF00]{bot_nick}\n"
            f"[FFFF00]🆔 UID      : [00FF00]{fmt_num(result['bot_uid'])}\n"
            f"[FFFF00]🎭 Emote    : [00FF00]HI\n"
            f"[FFFF00]🌍 Region   : [00FF00]{region}\n"
            f"[FFFF00]📊 HTTP     : [00FF00]{fmt_num(status_code)}\n"
            f"[FFFFFF]────────────────────────────"
        )
    elif b"BR_INVENTORY_NOT_ENOUGH_ITEMS" in response_body:
        result_msg = (
            f"[B][C][FFFF00]⚠️ الرقصة غير موجودة في الخزنة!\n"
            f"[FFFFFF]────────────────────────────\n"
            f"[FFFF00]👤 Bot     : [00FF00]{bot_nick}\n"
            f"[FFFF00]🆔 UID     : [00FF00]{fmt_num(result['bot_uid'])}\n"
            f"[FFFF00]📊 HTTP    : {fmt_num(status_code)}\n"
            f"[FFFF00]📄 Response: [FF0000]Emote not owned – اشتريها أولاً.\n"
            f"[FFFFFF]────────────────────────────"
        )
    else:
        short_response = response_text[:200] + ("..." if len(response_text) > 200 else "")
        result_msg = (
            f"[B][C][FF0000]❌ FAILED!\n"
            f"[FFFFFF]────────────────────────────\n"
            f"[FFFF00]📊 HTTP : {fmt_num(status_code)}\n"
            f"[FFFF00]📄 Body :\n[FF0000]{short_response}\n"
            f"[FFFFFF]────────────────────────────"
        )

    await safe_send_message(chat_type, result_msg, sender_uid, chat_id, key, iv)


async def check_ban_auto(uid):
    name, region_code = "N/A", "N/A"
    try:
        ok, data = await get_player_info(uid)
        if ok:
            b = data.get("basicInfo", {}) or {}
            name = b.get("nickname", "N/A")
            region_code = b.get("region", "N/A")
    except Exception:
        pass

    is_banned, period = 0, 0
    try:
        ok, bd = await check_banned(uid)
        if ok:
            is_banned = bd.get("data", {}).get("is_banned", 0)
            period    = bd.get("data", {}).get("period", 0)
    except Exception:
        pass

    status_text  = "BANNED"     if is_banned else "NOT BANNED"
    status_color = "FF0000"     if is_banned else "00FF00"
    if is_banned:
        period_text  = f"{period} days" if period else "Permanent"
        period_color = "FF4444"
    else:
        period_text, period_color = "N/A", "00FF00"

    return (
        f"[C][B][5DA9FF]━━━━━━━━━━━━━\n"
        f"[C][B][FF6EC7]BAN STATUS CHECK\n"
        f"[C][5DA9FF]━━━━━━━━━━━━━\n"
        f"[C][E6E6FA]Name    : [9AD0FF]{name}\n"
        f"[C][E6E6FA]UID     : [9AD0FF]{xMsGFixinG(uid)}\n"
        f"[C][E6E6FA]Region  : [9AD0FF]{region_code}\n"
        f"[C][E6E6FA]Status  : [{status_color}]{status_text}\n"
        f"[C][E6E6FA]Period  : [{period_color}]{period_text}\n"
        f"[C][B][5DA9FF]━━━━━━━━━━━━━"
    )


# ═══════════════════════════════════════════════════════════════
# 5bot_core.py — SHAKIB-Tᴄᴩ SUPER BOT (Online TCP Handler)
# ═══════════════════════════════════════════════════════════════

async def TcPOnLine(ip, port, key, iv, AutHToKen, reconnect_delay=4.0):
    global online_writer, whisper_writer, region
    global pending_ghost_future, ghost_team_id, ghost_squad_code
    global emote_hijack, bot_uid

    ka_task = None
    while not _stop_requested:
        try:
            reader, writer = await asyncio.open_connection(ip, int(port))
            online_writer = writer
            token_bytes = bytes.fromhex(AutHToKen) if isinstance(AutHToKen, str) else AutHToKen
            writer.write(token_bytes)
            await writer.drain()
            print(f"✅ ONLINE connected to {ip}:{port}")
            ka_task = asyncio.create_task(_keepalive_loop(writer, region, 3.0))

            while True:
                data = await reader.read(9999)
                if not data:
                    print(f"[ONLINE] EOF/closed by {ip}:{port}")
                    break
                hex_data = data.hex()

                if hex_data.startswith("0f00") and len(hex_data) > 100:
                    try:
                        print("📡 Received status response packet")
                        proto_part = f'08{hex_data.split("08", 1)[1]}'
                        parsed = get_available_room(proto_part)
                        if parsed:
                            pj = json.loads(parsed)
                            if "2" in pj and pj["2"]["data"] == 15:
                                player_id     = pj["5"]["data"]["1"]["data"]["1"]["data"]
                                player_status = get_player_status(proto_part)
                                entry = {
                                    "status":      player_status,
                                    "packet":      proto_part,
                                    "timestamp":   time.time(),
                                    "full_packet": hex_data,
                                    "parsed_json": pj,
                                }
                                d1 = pj["5"]["data"]["1"]["data"]
                                if (d1.get("3", {}).get("data") == 1 and
                                        d1.get("11", {}).get("data") == 1):
                                    entry["special_state"] = "SOLO_WITH_FLAG_1"
                                if "IN ROOM" in player_status:
                                    rid = get_idroom_by_idplayer(proto_part)
                                    if rid:
                                        entry["room_id"] = rid
                                elif "INSQUAD" in player_status:
                                    lid = get_leader(proto_part)
                                    if lid:
                                        entry["leader_id"] = lid
                                save_to_cache(player_id, entry)
                                print(f"✅ Cached status: {player_id} = {player_status}")
                    except Exception as e:
                        print(f"❌ status parse error: {e}")
                    continue

                if hex_data.startswith('05') and len(hex_data) > 20 and emote_hijack:
                    try:
                        import re
                        payload = hex_data[10:]
                        packet_str = await DeCode_PackEt(payload)
                        if not packet_str or '9090' not in packet_str:
                            try:
                                decrypted = await DEc_PacKeT(payload, key, iv)
                                packet_str = await DeCode_PackEt(decrypted)
                            except Exception:
                                pass

                        if packet_str and '9090' in packet_str:
                            emote_match = re.search(r'"data":\s*(9090\d{5})', packet_str)
                            if emote_match:
                                emote_id = emote_match.group(1)
                                all_ids = re.findall(r'"data":\s*(\d{8,12})', packet_str)
                                sender_uid = None
                                for u in all_ids:
                                    if str(u) != str(bot_uid) and not str(u).startswith('9090'):
                                        sender_uid = u
                                        break

                                if emote_id and sender_uid and str(sender_uid) != str(bot_uid):
                                    bot_self_emote = await Emote_k(int(bot_uid), int(emote_id), key, iv, region)
                                    if online_writer:
                                        online_writer.write(bot_self_emote)
                                        await online_writer.drain()
                                    print(f"\n🎯 MIMIC SUCCESS!\n   👤 From: {sender_uid}\n   🎭 Emote: {emote_id}")
                    except Exception as e:
                        print(f"❌ Mimic error: {e}")

                if not hex_data.startswith("0500"):
                    continue

                try:
                    packet_json = json.loads(await DeCode_PackEt(hex_data[10:]))
                except Exception:
                    continue

                try:
                    if ('5' in packet_json and 'data' in packet_json['5'] and
                        '1' in packet_json['5']['data'] and '8' in packet_json['5']['data']):
                        owner = packet_json['5']['data']['1']['data']
                        code = packet_json['5']['data']['8']['data']
                        print(f"📩 دعوة سكواد from {owner}")
                        join_pkt = await SKANHAIYAAccepted(owner, code, key, iv, region)
                        if join_pkt and online_writer:
                            await SEndPacKeT(whisper_writer, online_writer, 'OnLine', join_pkt)
                except Exception:
                    pass

                try:
                    uid_g, chat_code, squad_code = await GeTSQDaTa(packet_json)
                    if uid_g is not None:
                        INV_JOIN = await AutH_Chat(3, uid_g, chat_code, key, iv)
                        await SEndPacKeT(whisper_writer, online_writer, 'ChaT', INV_JOIN)
                        asyncio.create_task(send_welcome(uid_g, key, iv))

                        # Clean join (removed legacy DEVIL1/DEVIL writes to online_writer)
                except Exception:
                    pass

                try:
                    if pending_ghost_future and not pending_ghost_future.done():
                        f5 = packet_json.get('5', {}).get('data', {})
                        if '31' in f5:
                            ghost_squad_code = f5['31'].get('data')
                        if '1' in f5:
                            ghost_team_id = f5['1'].get('data')
                        if ghost_team_id and ghost_squad_code:
                            pending_ghost_future.set_result(True)
                except Exception:
                    pass

                try:
                    if packet_json.get('4', {}).get('data') == 8:
                        f5 = packet_json.get('5', {}).get('data', {})
                        if f5.get('2', {}).get('data') == 5:
                            chat_code = f5.get('17', {}).get('data')
                            if chat_code is not None:
                                WELCOMED.pop(chat_code, None)
                                LeAvE = await leave_channel_req(chat_code, 3, key, iv)
                                await SEndPacKeT(whisper_writer, online_writer, 'ChaT', LeAvE)
                                print("🚪 تم الطرد! تم مغادرة القناة")
                except Exception:
                    pass

            if ka_task:
                ka_task.cancel()
            writer.close()
            await writer.wait_closed()
            online_writer = None
        except Exception as e:
            print(f"Online error: {ip}:{port} - {e}")
            if ka_task:
                ka_task.cancel()
            online_writer = None
        await asyncio.sleep(reconnect_delay)


# ═══════════════════════════════════════════════════════════════
# 6bot_core.py — Chat TCP Handler (Part A)
# ═══════════════════════════════════════════════════════════════

async def TcPChaT(ip, port, AutHToKen, key, iv, ready_event, region,
                  clan_id=None, clan_data=None, reconnect_delay=4.0):
    global whisper_writer, online_writer, spm_tasks, ToKen, bot_uid
    global bot_enabled, emote_hijack, spam_targets
    global evo_cycle_running, evo_cycle_task, ban_task, ban_running, ban_targets
    global fast_spam_running, fast_spam_task
    global custom_spam_running, custom_spam_task
    global msg_spam_running, msg_spam_task, mg_spam_task
    global reject_spam_running, reject_spam_task
    global freeze_running, freeze_task
    global _clan_message_task, _clan_msg_key, _clan_msg_iv
    global _clan_msg_bot_uid, _clan_msg_clan_id

    print(f"📡 {region} → TCP CHAT connecting...")

    chat_ka_task = None
    while not _stop_requested:
        try:
            reader, writer = await asyncio.open_connection(ip, int(port))
            whisper_writer = writer
            bytes_payload = bytes.fromhex(AutHToKen) if isinstance(AutHToKen, str) else AutHToKen
            whisper_writer.write(bytes_payload)
            await whisper_writer.drain()
            ready_event.set()
            print(f"✅ CHAT connected to {ip}:{port}")
            chat_ka_task = asyncio.create_task(_keepalive_loop(writer, region, 8.0))

            if clan_id and clan_data:
                try:
                    pK = await AuthClan(clan_id, clan_data, key, iv)
                    whisper_writer.write(pK)
                    await whisper_writer.drain()
                    print(f"✅ AuthClan sent for clan {clan_id}")
                    try:
                        _now_ts = time.time()
                        _last_ts = getattr(TcPChaT, "_last_clan_active_notice_ts", 0.0)
                        if _now_ts - _last_ts >= 900:
                            TcPChaT._last_clan_active_notice_ts = _now_ts
                            _active_msg = (
                                "[B][C][00FFFF]╔══ ᴮᴼᵀＤＯＸ : ＷＡＥＬ , ＤＩＣＴＡＴＯＲ ══╗\n"
                                "[B][C][00FF00]● [FFFFFF]الحالة : [00FF00]شغّال ومتصل الآن\n"
                                "[B][C][FFD700]✦ [FFFFFF]المطور : [00FFFF]@h7_08 [FFFFFF]| [00FFFF]@Wael_dokx\n"
                                "[B][C][00FFFF]╚══ اكتب /help لعرض الأوامر ══╝"
                            )
                            await asyncio.sleep(1.2)
                            _pk_status = await NewClanChatPacket(_active_msg, key, iv, int(clan_id))
                            if _pk_status and whisper_writer and not whisper_writer.is_closing():
                                whisper_writer.write(_pk_status)
                                await whisper_writer.drain()
                                print(f"[CLAN_STATUS] ACTIVE notice sent to clan {clan_id}")
                    except Exception as _se:
                        print(f"[CLAN_STATUS] skip: {_se}")
                except Exception as e:
                    print(f"❌ AuthClan failed: {e}")
            else:
                if not getattr(TcPChaT, "_no_clan_notice_shown", False):
                    print("ℹ️ No clan_id/clan_data — clan chat unavailable (notice shown once)")
                    TcPChaT._no_clan_notice_shown = True

            if clan_id and clan_id > 0:
                if _clan_message_task is None or _clan_message_task.done():
                    _clan_msg_key = key
                    _clan_msg_iv = iv
                    _clan_msg_bot_uid = int(bot_uid) if bot_uid else 0
                    _clan_msg_clan_id = int(clan_id)
                    _clan_message_task = asyncio.create_task(clan_message_loop())
                    print(f"[CLAN] Auto-message task started for clan {_clan_msg_clan_id}")

            for tgt in spam_targets:
                if tgt not in spm_tasks or spm_tasks[tgt].done():
                    spm_tasks[tgt] = asyncio.create_task(spm_loop(tgt, key, iv))

            while True:
                data = await reader.read(9999)
                if not data:
                    break
                if not data.hex().startswith("120000"):
                    continue

                try:
                    response = await DecodeWhisperMessage(data.hex()[10:])
                    uid = response.Data.uid
                    chat_id = response.Data.Chat_ID
                    XX = response.Data.chat_type
                    inPuTMsG = response.Data.msg.lower()
                    msg_raw = response.Data.msg
                except Exception:
                    continue

                try:
                    msg_str = await DeCode_PackEt(data.hex()[10:])
                    chatdata = json.loads(msg_str) if msg_str else {}

                    if "5" in chatdata and "data" in chatdata["5"]:
                        inner = chatdata["5"]["data"]

                        if "8" in inner and "data" in inner["8"]:
                            raw_data = inner["8"]["data"]
                            try:
                                data_json = json.loads(raw_data)
                                packet_type = data_json.get("type")

                                if packet_type == "Sticker":
                                    target_uid = inner["1"]["data"]
                                    if str(target_uid) != str(bot_uid) and NUMBER_EMOTES:
                                        random_emote_key = random.choice(list(NUMBER_EMOTES.keys()))
                                        emote_id = NUMBER_EMOTES[random_emote_key]
                                        emote_packet = await Emote_k(int(target_uid), int(emote_id), key, iv, region)
                                        if emote_packet and online_writer:
                                            online_writer.write(emote_packet)
                                            await online_writer.drain()
                                            print(f"🎭 Sticker Reply: Emote {emote_id} sent to {target_uid}")

                                        if is_admin_uid(target_uid):
                                            honorific = admin_honorific(target_uid)
                                            sticker_reply = f"[B][C][00FF00]✅ Eᴍᴏᴛᴇ Pᴀᴛʜᴀɴᴏ Hᴏʏᴇᴄʜᴇ {honorific}! 🎭"
                                        else:
                                            STICKER_REPLIES = [
                                                "[B][C][00FF00]Wᴏᴡ! Nɪᴄᴇ Eᴍᴏᴛᴇ ᴅɪʟᴇ Tᴜᴍɪ! ✨",
                                                "[B][C][FFD700]Hᴀʜᴀ, Tᴏᴍᴀʀ Eᴍᴏᴛᴇ Tᴀ Cᴜᴛᴇ! 🥰",
                                                "[B][C][00FFFF]Eᴍᴏᴛᴇ Tᴀ Dᴇᴋʜᴇ Vᴀʟᴏ Lᴀɢʟᴏ! 😄",
                                                "[B][C][FF69B4]Tᴏᴍᴀʀ Eᴍᴏᴛᴇ Dᴇᴋʜᴇ Mᴏɴ Vᴀʟᴏ Hᴏʏᴇ Gᴇʟᴏ! 💖",
                                                "[B][C][7FFFD4]Nɪᴄᴇ Oɴᴇ ʙʜᴀɪ, Eᴍᴏᴛᴇ Tᴀ Mᴀᴢᴀ Pᴇʟᴀᴍ! 🎉",
                                                "[B][C][FFA500]Eɪ Eᴍᴏᴛᴇ Tᴀ Tᴏ Dᴀʀᴜɴ! 🔥",
                                                "[B][C][ADFF2F]Tᴜᴍɪ Oɴᴇᴋ Mᴀᴢᴀ Pᴀᴏ Eᴍᴏᴛᴇ Dɪᴛᴇ! 😊",
                                                "[B][C][FF1493]Sᴜɴᴅᴏʀ Eᴍᴏᴛᴇ! Aᴀʀᴏ Dᴀᴏ! 🌟",
                                            ]
                                            sticker_reply = random.choice(STICKER_REPLIES)
                                        await safe_send_message(XX, sticker_reply, target_uid, chat_id, key, iv)

                                elif packet_type == "Title":
                                    sender_uid = inner["1"]["data"]
                                    title_id = data_json.get("TitleID")

                                    if str(sender_uid) != str(bot_uid):
                                        try:
                                            nickname = response.Data.Details.Nickname
                                        except Exception:
                                            nickname = "Player"

                                        if is_admin_uid(sender_uid):
                                            honorific = admin_honorific(sender_uid)
                                            ADMIN_TITLE_REPLIES = [
                                                f"[B][C][00FF00]Wᴇʟᴄᴏᴍᴇ {honorific} ⬩➤ {nickname} [FFFF00]Aᴩɴᴀʀ Tɪᴛʟᴇ Tᴀ Sᴜɴᴅᴏʀ Hᴏʏᴇᴄʜᴇ! ⭐",
                                                f"[B][C][00FFFF]{honorific} {nickname}, Tɪᴛʟᴇ Tᴀ Dᴀʀᴜɴ Lᴀɢᴄʜᴇ! 👑",
                                                f"[B][C][FFD700]{honorific} {nickname}! Aᴩɴᴀʀ Sᴛʏʟᴇ Tᴀ Bᴇꜱᴛ! 🔥",
                                                f"[B][C][FF69B4]Wᴇʟᴄᴏᴍᴇ {honorific} {nickname}, Aᴀᴊ Oᴋᴇ Sᴜɴᴅᴏʀ Lᴀɢᴄʜᴇ Aᴩɴᴀᴋᴇ! ✨",
                                            ]
                                            reply_msg = random.choice(ADMIN_TITLE_REPLIES)
                                        else:
                                            TITLE_REPLIES = [
                                                f"[B][C][00FF00]Wᴏᴡ {nickname}, Tɪᴛʟᴇ Tᴀ Tᴏ Sᴜɴᴅᴏʀ! ✨",
                                                f"[B][C][FFD700]Nɪᴄᴇ Tɪᴛʟᴇ {nickname}! Vᴀʟᴏ Lᴀɢʟᴏ Dᴇᴋʜᴇ 😊",
                                                f"[B][C][00FFFF]{nickname} Tᴏᴍᴀʀ Tɪᴛʟᴇ Tᴀ Dᴀʀᴜɴ! 🔥",
                                                f"[B][C][FF69B4]Hᴀʜᴀ {nickname}, Tɪᴛʟᴇ Tᴀ Mᴀᴢᴀ Pᴇʟᴀᴍ Dᴇᴋʜᴇ! 🎉",
                                                f"[B][C][ADFF2F]{nickname} Tᴏᴍᴀʀ Tɪᴛʟᴇ Dᴇᴋʜᴇ Vᴀʟᴏ Lᴀɢᴄʜᴇ! 😄",
                                                f"[B][C][7FFFD4]Sᴜɴᴅᴏʀ Tɪᴛʟᴇ {nickname}! Aᴀʀᴏ Dᴇᴋʜᴀᴏ! 🌟",
                                            ]
                                            reply_msg = random.choice(TITLE_REPLIES)

                                        await safe_send_message(XX, reply_msg, sender_uid, chat_id, key, iv)
                                        await asyncio.sleep(0.5)

                                        title_packet = await convert_kyro_to_your_system(
                                            target_uid=sender_uid,
                                            chat_id=chat_id,
                                            key=key,
                                            iv=iv,
                                            nickname="ᴮᴼᵀＤＯＸ",
                                            title_id=title_id
                                        )
                                        if title_packet and whisper_writer:
                                            whisper_writer.write(title_packet)
                                            await whisper_writer.drain()
                                            print(f"✅ Title {title_id} copied from {sender_uid}")

                                        if NUMBER_EMOTES:
                                            random_key = random.choice(list(NUMBER_EMOTES.keys()))
                                            emote_id = NUMBER_EMOTES[random_key]
                                            emote_pkt = await Emote_k(int(sender_uid), int(emote_id), key, iv, region)
                                            if emote_pkt and online_writer:
                                                online_writer.write(emote_pkt)
                                                await online_writer.drain()
                                                print(f"🎭 Title Reply: Emote {emote_id} sent to {sender_uid}")
                            except Exception:
                                pass
                except Exception:
                    pass

                if not bot_enabled and not inPuTMsG.strip().startswith('/on'):
                    if inPuTMsG.strip() != '/on':
                        continue

                # ═══════════════════════════════════════════════
                # /menu
                # ═══════════════════════════════════════════════
                if inPuTMsG.strip().startswith('/menu'):
                    parts = inPuTMsG.strip().split()
                    page = 1
                    if len(parts) >= 2:
                        try:
                            page = int(parts[1])
                        except Exception:
                            page = 1
                    try:
                        menu_text = get_menu_page(page, per_page=5)
                        await safe_send_message(XX, menu_text, uid, chat_id, key, iv)
                        print(f"📋 /menu page {page} sent")
                    except Exception as e:
                        print(f"/menu error: {e}")
                        await safe_send_message(
                            XX, f"[B][C][FF0000]❌ Menu error: {str(e)[:60]}",
                            uid, chat_id, key, iv
                        )

                # ═══════════════════════════════════════════════
                # /on  /off
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().lower() in ("/dox nob", "/dox noob", "dox nob", "دوكس نوب", "/دوكس نوب", "dox bot", "/dox bot", "دوكس بوت", "/دوكس بوت"):
                    await safe_send_message(XX, "[B][C][FFD700]━━━ ✦ YOU NOB ✦ ━━━", uid, chat_id, key, iv)
                    await asyncio.sleep(0.35)
                    for _tid in [904090014, 904090015, 904090024, 904090025, 904090026, 904090027, 904990069, 904990070, 904990071, 904990072]:
                        try:
                            _tp = await convert_kyro_to_your_system(uid, chat_id, key, iv, nickname="ᴮᴼᵀＤＯＸ", title_id=_tid)
                            if _tp:
                                await SEndPacKeT(whisper_writer, online_writer, 'ChaT', _tp)
                            await asyncio.sleep(0.45)
                        except Exception:
                            pass

                elif inPuTMsG.strip().lower().startswith("/info"):
                    _raw_i = inPuTMsG.strip()[5:].strip()
                    _tuid = "".join(c for c in _raw_i if c.isdigit())
                    if len(_tuid) < 5:
                        _bx = _neon_box("PLAYER INFO", ["اكتب: /info UID"])
                        await safe_send_message(XX, _bx, uid, chat_id, key, iv)
                    elif callable(_on_ff_info_bridge):
                        await safe_send_message(XX, _neon_box("PLAYER INFO", [f"جاري جلب معلومات {_tuid}..."]), uid, chat_id, key, iv)
                        try:
                            _res = await _on_ff_info_bridge(_tuid)
                            if not _res or "404" in str(_res):
                                _bn = await check_banned(_tuid)
                                await safe_send_message(XX, _neon_box(f"PLAYER {_tuid}", [str(_bn)[:45], "بيانات الحساب غير متاحة حالياً"]), uid, chat_id, key, iv)
                            else:
                                for _box in _format_ff_info_boxes(_res or "", _tuid)[:3]:
                                    await safe_send_message(XX, _box, uid, chat_id, key, iv)
                                    await asyncio.sleep(0.35)
                        except Exception:
                            await safe_send_message(XX, _neon_box("PLAYER INFO", ["تعذر جلب المعلومات حالياً"]), uid, chat_id, key, iv)
                    else:
                        await safe_send_message(XX, _neon_box("PLAYER INFO", ["الخدمة غير متصلة حالياً"]), uid, chat_id, key, iv)

                elif (inPuTMsG.strip().startswith("دوكس ") or inPuTMsG.strip().startswith("دوكس:") or
                      inPuTMsG.strip().lower().startswith("dox ") or inPuTMsG.strip().lower().startswith("/ai ")):
                    _q = re.sub(r"^(?:دوكس[:\s]+|dox\s+|/ai\s+)", "", inPuTMsG.strip(), flags=re.IGNORECASE).strip()
                    if _q:
                        _ans = await _ask_dox_ai(_q)
                        await safe_send_message(XX, _wrap_neon_reply("DOX AI", _ans), uid, chat_id, key, iv)

                elif inPuTMsG.strip() == '/on':
                    if not is_admin_uid(uid):
                        await safe_send_message(
                            XX, "[B][C][FF0000]❌ الأدمن فقط يمكنه استخدام /on",
                            uid, chat_id, key, iv
                        )
                    else:
                        bot_enabled = True
                        await safe_send_message(
                            XX, "[B][C][FFFFFF]✅ البوت شغال الآن",
                            uid, chat_id, key, iv
                        )

                elif inPuTMsG.strip() == '/off':
                    if not is_admin_uid(uid):
                        await safe_send_message(
                            XX, "[B][C][FF0000]❌ الأدمن فقط يمكنه استخدام /off",
                            uid, chat_id, key, iv
                        )
                    else:
                        bot_enabled = False
                        await safe_send_message(
                            XX, "[B][C][FF0000]⛔ البوت متوقف الآن",
                            uid, chat_id, key, iv
                        )

                # ═══════════════════════════════════════════════
                # /help
                # ═══════════════════════════════════════════════
                elif (inPuTMsG.strip().lower().startswith("/help") or
                      inPuTMsG.strip().lower() in ("help", "dev", "bot help", "/lucky", "الاوامر", "الأوامر", "أوامر", "اوامر")):
                    _hp = inPuTMsG.strip().split()
                    _req_pg = int(_hp[1]) if len(_hp) >= 2 and _hp[1].isdigit() else 0

                    _p1a = """[B][C][FF4DA6]بوت صديق – أساسية (1/4)
[B][C][FFFF00]/5
[FFFFFF]إنشاء فريق 5 لاعبين
[B][C][FFFF00]/3
[FFFFFF]إنشاء فريق 3 لاعبين
[B][C][FFFF00]/6
[FFFFFF]إنشاء فريق 6 لاعبين
[B][C][00FF7F]/em كود uid رقم
[FFFFFF]رقصة للاعبين داخل فريق
[B][C][00FFFF]/evo كود uid رقم
[FFFFFF]رقصة إيفو للاعبين داخل فريق
[B][C][00FF7F]/music كود (أغنية)
[FFFFFF]تشغيل موسيقى"""

                    _p1b = """[B][C][FF4DA6]/ai كود (كلام)
[FFFFFF]البوت يدخل ويرد بشات الفريق
[B][C][00FF7F]/time
[FFFFFF]كم باقي من وقتك مع البوت
[B][C][00FF7F]/stop
[FFFFFF]إيقاف
[B][C][00FF7F]join كود
[FFFFFF]دخول فريق (بدون /)
[B][C][00FF7F]/exit
[FFFFFF]طلوع من الفريق
[B][C][00FF7F]/admin
[FFFFFF]معلومات المطور"""

                    _p2a = """[B][C][FF4DA6]بوت صديق – المشاعر (2/4)
[B][C][FFFF00]/love اسم
[FFFFFF]رسالة حب عشوائية
[B][C][FFFF00]/propose اسم
[FFFFFF]طلب ارتباط
[B][C][FFFF00]/flirt اسم
[FFFFFF]مغازلة
[B][C][FFFF00]/kiss اسم
[FFFFFF]قبلة
[B][C][FFFF00]/hug اسم
[FFFFFF]عناق
[B][C][FFFF00]/marry اسم
[FFFFFF]طلب زواج
[B][C][FFFF00]/bf اسم • /gf اسم
[FFFFFF]أنت حبيبي / أنت حبيبتي
[B][C][FFFF00]/crush اسم
[FFFFFF]نسبة إعجاب عشوائية"""

                    _p2b = """[B][C][FFFF00]/breakup اسم
[FFFFFF]رسالة انفصال
[B][C][FFFF00]/later اسم
[FFFFFF]رسالة شوق
[B][C][FFFF00]/sadlater اسم
[FFFFFF]رسالة حزينة
[B][C][FFFF00]/ship اسم1 اسم2
[FFFFFF]نسبة توافق عشوائية"""

                    _p3 = """[B][C][00BFFF]بوت صديق – ترفيه (3/4)
[B][C][FFFF00]/joke
[FFFFFF]نكتة عشوائية
[B][C][FFFF00]/meme
[FFFFFF]ميم نصي عشوائي
[B][C][FFFF00]/sing
[FFFFFF]البوت يغني
[B][C][FFFF00]/cry • /laugh
[FFFFFF]البوت يبكي / يضحك
[B][C][FFFF00]/scream • /pray
[FFFFFF]البوت يصرخ / يدعو
[B][C][FFFF00]/shower • /toilet
[FFFFFF]البوت يستحم / يروح الحمام"""

                    _p4 = """[B][C][00BFFF]بوت صديق – ألعاب ومعلومات (4/4)
[B][C][FFFF00]/quiz
[FFFFFF]سؤال وجواب عشوائي
[B][C][FFFF00]/truth • /dare
[FFFFFF]صراحة / تحدي عشوائي
[B][C][FFFF00]/wyr
[FFFFFF]تفضل كذا أو كذا
[B][C][00FF7F]/bio uid
[FFFFFF]بايو اللاعب
[B][C][00FF7F]/info uid • /chars
[FFFFFF]معلومات لاعب • شخصيات فري فاير
[B][C][FFD700]/dox nob • @h7_08 • @Wael_dokx"""

                    _p_squad = """[B][C][FF4DA6]أوامر الموسيقى والسكواد
[B][C][FFFF00]!play اسم أغنية
[FFFFFF]بحث وتشغيل
[B][C][FFFF00]!play رابط
[FFFFFF]تشغيل من رابط
[B][C][FFFF00]!search كلمات
[FFFFFF]عرض نتائج البحث
[B][C][FFFFFF]!next / !previous
[FFFFFF]تنقل بين النتائج
[B][C][FFFF00]!select رقم
[FFFFFF]تشغيل نتيجة
[B][C][00FF7F]!stop • !resume • !status
[FFFFFF]إيقاف مؤقت / متابعة / الأغنية الحالية
[B][C][00FF7F]!sound 1-200
[FFFFFF]مستوى الصوت
[B][C][FFA500]!dance اسم/رقم • !em • !evo_list
[FFFFFF]رقصة / كل الرقصات / أسماء الإيفو
[B][C][FFA500]!5 / !3 / !6 • /time • !leave
[FFFFFF]إنشاء فريق • الوقت • خروج البوت
[B][C][00FFFF]!titles • !anim • !item اسم
[FFFFFF]الألقاب • الدخلات • بحث بالآيدي
[B][C][00FFFF]!chars • !info uid • !bio uid
[FFFFFF]الشخصيات • معلومات لاعب • بايو"""

                    _p_compact = """[B][C][00FFFF]ᴮᴼᵀＤＯＸ : ＷＡＥＬ , ＤＩＣＴＡＴＯＲ
[B][C][FFFF00]/5 • /6 • /3 [FFFFFF](uid اختياري) — إنشاء فريق
[B][C][00FF7F]join كود • /exit [FFFFFF]— دخول / خروج
[B][C][00FF7F]/em كود uid رقم [FFFFFF]— رقصة في فريق
[B][C][00FFFF]/evo كود uid رقم • /dnc [FFFFFF]— رقصات إيفو
[B][C][00FF7F]/info uid • /bio uid • /chars [FFFFFF]— معلومات
[B][C][00FF7F]/music كود أغنية • /time • /dev [FFFFFF]— موسيقى/مطور
[B][C][FFFF00]/strong • /guard [FFFFFF]— قوة السبام / حماية البان
[B][C][FFD700]TG: @h7_08 • @Wael_dokx"""
                    _pages = {1: [_p_compact], 2: [_p_squad], 3: [_p3], 4: [_p4], 5: [_p_squad]}
                    if _req_pg == 0 and (XX == 0 or str(XX).lower() in ("squad", "team", "group")):
                        _to_send = [_p_squad]
                    elif _req_pg == 0:
                        _to_send = [_p_compact]
                    else:
                        _to_send = _pages.get(_req_pg, [_p_compact])
                    for _hb in _to_send:
                        try:
                            P = await SEndMsG(XX, _hb, uid, chat_id, key, iv)
                            if P:
                                await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)
                            await asyncio.sleep(HELP_DELAY)
                        except Exception:
                            pass

                # ═══════════════════════════════════════════════
                # /admin
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().lower() in ("/admin", "/dev", "dev"):
                    _adm_msg = _neon_box("معلومات المطور", [
                        "بوت فري فاير: موسيقى ورقص وفرق",
                        "ᴮᴼᵀＤＯＸ : ＷＡＥＬ , ＤＩＣＴＡＴＯＲ",
                        "TG: @h7_08 • @Wael_dokx",
                        "اكتب /help للأوامر كاملة",
                    ])
                    P = await SEndMsG(XX, _adm_msg, uid, chat_id, key, iv)
                    await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)

                # ═══════════════════════════════════════════════
                # /s1 - /s5 (badge spam)
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/s1'):
                    await handle_badge_command('s1', inPuTMsG, uid, chat_id, key, iv, region, XX)
                elif inPuTMsG.strip().startswith('/s2'):
                    await handle_badge_command('s2', inPuTMsG, uid, chat_id, key, iv, region, XX)
                elif inPuTMsG.strip().startswith('/s3'):
                    await handle_badge_command('s3', inPuTMsG, uid, chat_id, key, iv, region, XX)
                elif inPuTMsG.strip().startswith('/s4'):
                    await handle_badge_command('s4', inPuTMsG, uid, chat_id, key, iv, region, XX)
                elif inPuTMsG.strip().startswith('/s5'):
                    await handle_badge_command('s5', inPuTMsG, uid, chat_id, key, iv, region, XX)

                # ═══════════════════════════════════════════════
                # /5 - create a 5-player squad — ⭐ FULLY FIXED ⭐
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/5') and not inPuTMsG.strip().startswith('/50'):
                    try:
                        if online_writer is None or online_writer.is_closing():
                            await safe_send_message(XX, _neon_box("SQUAD 5", ["اتصال السكواد غير جاهز حالياً"]), uid, chat_id, key, iv)
                        else:
                            _parts5 = inPuTMsG.strip().split()
                            _target5 = int("".join(c for c in _parts5[1] if c.isdigit())) if len(_parts5) >= 2 and any(c.isdigit() for c in _parts5[1]) else int(uid)
                            await safe_send_message(XX, _neon_box("SQUAD 5", ["جاري فتح فريق 5 لاعبين وإرسال الدعوة..."]), uid, chat_id, key, iv)

                            PAc = await OpEnSq_new(key, iv, region)
                            await SEndPacKeT(whisper_writer, online_writer, 'OnLine', PAc)
                            await asyncio.sleep(1.2)

                            captain = int(bot_uid) if bot_uid else int(uid)
                            C = await cHSq_new(5, captain, key, iv, region)
                            await SEndPacKeT(whisper_writer, online_writer, 'OnLine', C)
                            print(f"[TEAM5] Upgraded to 5 slots (captain={captain})")
                            await asyncio.sleep(1.2)

                            for attempt in range(3):
                                V = await SEnd_InV_new(5, _target5, key, iv, region)
                                await SEndPacKeT(whisper_writer, online_writer, 'OnLine', V)
                                print(f"[TEAM5] Invite {attempt+1}/3 → uid={_target5} (region={region})")
                                await asyncio.sleep(0.9)

                            await safe_send_message(XX, _neon_box("SQUAD 5", ["تم إرسال الدعوة! اقبلها الآن (معك 8 ثوانٍ)"]), uid, chat_id, key, iv)
                            await asyncio.sleep(8.0)

                            E = await ExiT(None, key, iv)
                            await SEndPacKeT(whisper_writer, online_writer, 'OnLine', E)
                            print(f"[TEAM5] Exited after 8s grace window")
                    except Exception as e:
                        print(f"Team5 error: {e}")
                        await safe_send_message(XX, _neon_box("SQUAD 5", [f"خطأ: {str(e)[:60]}"]), uid, chat_id, key, iv)

                # ═══════════════════════════════════════════════
                # /join
                # ═══════════════════════════════════════════════
                elif (inPuTMsG.strip().lower().startswith('/join ') or
                      inPuTMsG.strip().lower().startswith('join ') or
                      inPuTMsG.strip().startswith('انضمام ')):
                    try:
                        code = inPuTMsG.strip().split(None, 1)[1].strip()
                        code_digits = "".join(ch for ch in code if ch.isdigit()) or code
                        EM = await GenJoinSquadsPacket(code_digits, key, iv)
                        _ok_j = False
                        if EM and online_writer and not online_writer.is_closing():
                            online_writer.write(EM)
                            await online_writer.drain()
                            _ok_j = True
                            try:
                                await asyncio.sleep(0.8)
                                _t_uid = int(globals().get("bot_uid") or uid)
                                _tpk = await Emote_k(_t_uid, _pick_next_transform_emote(), key, iv, region)
                                if _tpk and online_writer and not online_writer.is_closing():
                                    online_writer.write(_tpk)
                                    await online_writer.drain()
                            except Exception:
                                pass
                        print(f"[JOIN] code={code_digits} ok={_ok_j}")
                        await safe_send_message(
                            XX,
                            _neon_box("SQUAD JOIN", [f"تم الانضمام للسكواد: {code_digits}" if _ok_j else "الاتصال غير جاهز، جرّب إعادة التشغيل"]),
                            uid, chat_id, key, iv
                        )
                    except Exception as e:
                        print(f"Join error: {e}")

                elif (inPuTMsG.strip().lower().startswith('/chars') or
                      inPuTMsG.strip().lower() == 'chars' or
                      inPuTMsG.strip().startswith('شخصيات')):
                    _parts = inPuTMsG.strip().split()
                    _pg = 1
                    if len(_parts) >= 2 and _parts[1].isdigit():
                        _pg = int(_parts[1])
                    _chars = FF_CHARACTERS or _load_ff_characters()
                    if not _chars:
                        await safe_send_message(XX, _neon_box("CHARACTERS", ["قائمة الشخصيات غير متوفرة حالياً"]), uid, chat_id, key, iv)
                    else:
                        _per = 6
                        _tot = max(1, (len(_chars) + _per - 1) // _per)
                        _pg = max(1, min(_pg, _tot))
                        _sl = _chars[(_pg - 1) * _per : _pg * _per]
                        _lines = [f"{c['ar']} ({c['name']}) • {'نشطة' if c['type']=='Active' else 'سلبية'}" for c in _sl]
                        _lines.append(f"اكتب: /char <name> أو /chars {min(_pg+1, _tot)}")
                        await safe_send_message(XX, _neon_box(f"CHARACTERS {_pg}/{_tot}", _lines), uid, chat_id, key, iv)

                elif (inPuTMsG.strip().lower().startswith('/char ') or
                      inPuTMsG.strip().lower().startswith('char ') or
                      inPuTMsG.strip().startswith('شخصية ')):
                    _q = inPuTMsG.strip().split(None, 1)[1].strip().lower()
                    _chars = FF_CHARACTERS or _load_ff_characters()
                    _hit = [c for c in _chars if _q in c["name"].lower() or _q in c["ar"].lower()]
                    if not _hit:
                        await safe_send_message(XX, _neon_box("CHARACTER", [f"ما لقيتش: {_q}"]), uid, chat_id, key, iv)
                    else:
                        _c = _hit[0]
                        _t = "نشطة (Active)" if _c["type"] == "Active" else "سلبية (Passive)"
                        await safe_send_message(
                            XX,
                            _neon_box(f"{_c['ar']} ({_c['name']})", [f"النوع: {_t}", _c["skill"]]),
                            uid, chat_id, key, iv
                        )

                # ═══════════════════════════════════════════════
                # /3  /6  (squad 3 & 6)
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith(('/3', '/6')) and (len(inPuTMsG.strip()) == 2 or inPuTMsG.strip()[2] == ' '):
                    _p36 = inPuTMsG.strip().split()
                    _sz = int(_p36[0][1:])
                    try:
                        if online_writer is None or online_writer.is_closing():
                            await safe_send_message(XX, _neon_box(f"SQUAD {_sz}", ["اتصال السكواد غير جاهز حالياً"]), uid, chat_id, key, iv)
                        else:
                            _target36 = int("".join(c for c in _p36[1] if c.isdigit())) if len(_p36) >= 2 and any(c.isdigit() for c in _p36[1]) else int(uid)
                            await safe_send_message(XX, _neon_box(f"SQUAD {_sz}", [f"جاري فتح فريق {_sz} لاعبين وإرسال الدعوة..."]), uid, chat_id, key, iv)
                            PAc = await OpEnSq_new(key, iv, region)
                            await SEndPacKeT(whisper_writer, online_writer, 'OnLine', PAc)
                            await asyncio.sleep(1.2)
                            _cap = int(bot_uid) if bot_uid else int(uid)
                            C = await cHSq_new(_sz, _cap, key, iv, region)
                            await SEndPacKeT(whisper_writer, online_writer, 'OnLine', C)
                            print(f"[TEAM{_sz}] Upgraded to {_sz} slots (captain={_cap})")
                            await asyncio.sleep(1.2)
                            for _att in range(3):
                                V = await SEnd_InV_new(_sz, _target36, key, iv, region)
                                await SEndPacKeT(whisper_writer, online_writer, 'OnLine', V)
                                print(f"[TEAM{_sz}] Invite {_att+1}/3 → uid={_target36} (region={region})")
                                await asyncio.sleep(0.9)
                            await safe_send_message(XX, _neon_box(f"SQUAD {_sz}", ["تم إرسال الدعوة! اقبلها الآن (معك 8 ثوانٍ)"]), uid, chat_id, key, iv)
                            await asyncio.sleep(8.0)
                            E = await ExiT(None, key, iv)
                            await SEndPacKeT(whisper_writer, online_writer, 'OnLine', E)
                            print(f"[TEAM{_sz}] Exited after 8s grace window")
                    except Exception as _e:
                        print(f"Team{_sz} error: {_e}")
                        await safe_send_message(XX, _neon_box(f"SQUAD {_sz}", [f"خطأ: {str(_e)[:60]}"]), uid, chat_id, key, iv)

                # ═══════════════════════════════════════════════
                # /dnc <كود> <رقم_أو_id_الرقصة> <uid> [uid2...]
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().lower().startswith('/dnc '):
                    _dp = inPuTMsG.strip().split()
                    if len(_dp) < 4:
                        await safe_send_message(XX, _neon_box("DNC", ["اكتب: /dnc كود رقم_الرقصة uid"]), uid, chat_id, key, iv)
                    else:
                        _code = "".join(c for c in _dp[1] if c.isdigit())
                        _ek = _dp[2]
                        _em_id = NUMBER_EMOTES.get(_ek) or (int(_ek) if _ek.isdigit() and len(_ek) >= 8 else None)
                        _tuids = [int("".join(c for c in u if c.isdigit())) for u in _dp[3:9] if "".join(c for c in u if c.isdigit())]
                        if not _code or not _em_id or not _tuids:
                            await safe_send_message(XX, _neon_box("DNC", ["تحقق من الكود / رقم الرقصة / الـ UID"]), uid, chat_id, key, iv)
                        else:
                            try:
                                _jm = await GenJoinSquadsPacket(_code, key, iv)
                                if _jm and online_writer and not online_writer.is_closing():
                                    online_writer.write(_jm)
                                    await online_writer.drain()
                                await asyncio.sleep(0.85)
                                _sent = 0
                                for _tu in _tuids:
                                    _pkt = await Emote_k(int(_tu), int(_em_id), key, iv, region)
                                    if _pkt and online_writer and not online_writer.is_closing():
                                        online_writer.write(_pkt)
                                        await online_writer.drain()
                                        _sent += 1
                                    if len(_tuids) > 1:
                                        await asyncio.sleep(0.08)
                                await asyncio.sleep(0.55)
                                _ex = await ExiT(None, key, iv)
                                if _ex and online_writer and not online_writer.is_closing():
                                    online_writer.write(_ex)
                                    await online_writer.drain()
                                print(f"[FF DNC] code={_code} emote={_em_id} sent={_sent}/{len(_tuids)}")
                                await safe_send_message(XX, _neon_box("DNC DONE", [f"تم إرسال الرقصة {_ek} ({_sent}/{len(_tuids)})"]), uid, chat_id, key, iv)
                            except Exception as _e:
                                await safe_send_message(XX, _neon_box("DNC", [f"خطأ: {str(_e)[:45]}"]), uid, chat_id, key, iv)

                # ═══════════════════════════════════════════════
                # /em <كود> <uid> <رقم>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().lower().startswith('/em '):
                    _ep = inPuTMsG.strip().split()
                    if len(_ep) < 4:
                        await safe_send_message(XX, _neon_box("EMOTE", ["اكتب: /em كود uid رقم"]), uid, chat_id, key, iv)
                    else:
                        _code, _tuid, _em_num = _ep[1], _ep[2], _ep[3]
                        _em_id = NUMBER_EMOTES.get(_em_num) or (int(_em_num) if _em_num.isdigit() and len(_em_num) >= 8 else None)
                        if not _em_id:
                            await safe_send_message(XX, _neon_box("EMOTE", [f"رقصة غير موجودة: {_em_num}"]), uid, chat_id, key, iv)
                        else:
                            try:
                                _jm = await GenJoinSquadsPacket(_code, key, iv)
                                if _jm and online_writer and not online_writer.is_closing():
                                    online_writer.write(_jm)
                                    await online_writer.drain()
                                await asyncio.sleep(0.85)
                                _pkt = await Emote_k(int(_tuid), int(_em_id), key, iv, region)
                                if _pkt and online_writer and not online_writer.is_closing():
                                    online_writer.write(_pkt)
                                    await online_writer.drain()
                                print(f"[EM] code={_code} uid={_tuid} emote={_em_id}")
                                await asyncio.sleep(0.55)
                                _ex = await ExiT(None, key, iv)
                                if _ex and online_writer and not online_writer.is_closing():
                                    online_writer.write(_ex)
                                    await online_writer.drain()
                                await safe_send_message(XX, _neon_box("EMOTE", [f"تم إرسال الرقصة {_em_num} إلى {_tuid}"]), uid, chat_id, key, iv)
                            except Exception as _e:
                                await safe_send_message(XX, _neon_box("EMOTE", [f"خطأ: {str(_e)[:50]}"]), uid, chat_id, key, iv)

                # ═══════════════════════════════════════════════
                # /music <كود> <أغنية>  &  /stop
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().lower().startswith('/music'):
                    _mp = inPuTMsG.strip().split(maxsplit=2)
                    if len(_mp) < 2:
                        _st = _MUSIC_STATE.status_text() if _MUSIC_STATE else "الميوزك غير مفعلة"
                        await safe_send_message(XX, _neon_box("MUSIC", [_st, "اكتب: /music كود اسم_الأغنية"]), uid, chat_id, key, iv)
                    else:
                        _mcode = _mp[1]
                        _mquery = _mp[2] if len(_mp) >= 3 else "music"
                        _ok_m, _err_m = _check_music_deps()
                        if not _ok_m:
                            await safe_send_message(XX, _neon_box("MUSIC", [_err_m, "استعمل الميوزك داخل تلجرام حالياً"]), uid, chat_id, key, iv)
                        else:
                            try:
                                _jm = await GenJoinSquadsPacket(_mcode, key, iv)
                                await SEndPacKeT(whisper_writer, online_writer, 'OnLine', _jm)
                                if _MUSIC_STATE:
                                    _MUSIC_STATE.playing = True
                                    _MUSIC_STATE.current_query = _mquery
                                await safe_send_message(XX, _neon_box("MUSIC", [f"دخول سكواد {_mcode}", f"المسار: {_mquery[:28]}", "لإيقافها: /stop"]), uid, chat_id, key, iv)
                            except Exception as _e:
                                await safe_send_message(XX, _neon_box("MUSIC", [f"خطأ: {str(_e)[:50]}"]), uid, chat_id, key, iv)

                elif inPuTMsG.strip().lower() == '/stop':
                    if _MUSIC_STATE:
                        _MUSIC_STATE.stop()
                    await safe_send_message(XX, _neon_box("STOP", ["تم الإيقاف بنجاح"]), uid, chat_id, key, iv)

                # ═══════════════════════════════════════════════
                # /time
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().lower() == '/time':
                    _up = max(0, int(time.time() - _BOT_START_TS))
                    _hh, _rem = divmod(_up, 3600)
                    _mm, _ss = divmod(_rem, 60)
                    await safe_send_message(
                        XX,
                        _neon_box("BOT TIME", [f"مدة التشغيل: {_hh:02d}:{_mm:02d}:{_ss:02d}", "الحالة: متصل وشغال"]),
                        uid, chat_id, key, iv
                    )

                # ═══════════════════════════════════════════════
                # /bio <uid>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().lower().startswith('/bio'):
                    _raw_b = inPuTMsG.strip()[4:].strip()
                    _buid = "".join(c for c in _raw_b if c.isdigit())
                    if len(_buid) < 5:
                        await safe_send_message(XX, _neon_box("PLAYER BIO", ["اكتب: /bio UID"]), uid, chat_id, key, iv)
                    elif callable(_on_ff_info_bridge):
                        await safe_send_message(XX, _neon_box("PLAYER BIO", [f"جاري جلب بايو {_buid}..."]), uid, chat_id, key, iv)
                        try:
                            _res = await _on_ff_info_bridge(_buid)
                            if not _res or "404" in str(_res):
                                _bn = await check_banned(_buid)
                                _bio_lines = [str(_bn)[:45], "المساعد ما جابش رد حالياً"]
                            else:
                                _extracted = _extract_bio_from_info(str(_res))
                                if _extracted:
                                    _bio_lines = [ln for ln in _extracted.splitlines() if ln.strip()][:4]
                                else:
                                    _bio_lines = [ln.strip() for ln in str(_res).splitlines() if ln.strip()][:4] or ["لا يوجد بايو متاح"]
                            await safe_send_message(XX, _neon_box(f"BIO {_buid}", _bio_lines), uid, chat_id, key, iv)
                        except Exception:
                            await safe_send_message(XX, _neon_box("PLAYER BIO", ["تعذر جلب البايو حالياً"]), uid, chat_id, key, iv)
                    else:
                        await safe_send_message(XX, _neon_box("PLAYER BIO", ["الخدمة غير متصلة حالياً"]), uid, chat_id, key, iv)

                # ═══════════════════════════════════════════════
                # Emotions (2/4): /propose /flirt /kiss /hug /marry /bf /gf /crush /breakup /ship
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().lower().startswith(('/propose', '/flirt', '/kiss', '/hug', '/marry', '/bf', '/gf', '/crush', '/breakup', '/ship')):
                    _ep = inPuTMsG.strip().split()
                    _cmd = _ep[0].lower()
                    _n1 = _ep[1] if len(_ep) >= 2 else "يا بطل"
                    _n2 = _ep[2] if len(_ep) >= 3 else "صديقك"
                    _pct = random.randint(15, 100)
                    _emo_map = {
                        '/propose': ("PROPOSE", f"💍 {_n1}، تقبل ترتبط بيا؟ النسبة: {_pct}%"),
                        '/flirt':   ("FLIRT",   f"✨ {_n1}، حضورك يخلي السكواد ينوّر"),
                        '/kiss':    ("KISS",    f"💋 بوسة خفيفة لـ {_n1}"),
                        '/hug':     ("HUG",     f"🫂 عناق كبير لـ {_n1}"),
                        '/marry':   ("MARRY",   f"👑 {_n1}، تتزوجني؟ موافقة {_pct}%"),
                        '/bf':      ("BF",      f"💙 {_n1} أنت حبيبي الرسمي"),
                        '/gf':      ("GF",      f"💗 {_n1} أنتِ حبيبتي الرسمية"),
                        '/crush':   ("CRUSH",   f"💘 نسبة الإعجاب بـ {_n1}: {_pct}%"),
                        '/breakup': ("BREAKUP", f"💔 {_n1}، كل واحد يمشي بطريقه"),
                        '/ship':    ("SHIP",    f"💞 توافق {_n1} + {_n2}: {_pct}%"),
                    }
                    _t, _m = _emo_map.get(_cmd, ("LOVE", f"❤️ {_n1}"))
                    await safe_send_message(XX, _neon_box(_t, [_m]), uid, chat_id, key, iv)

                # ═══════════════════════════════════════════════
                # Fun (3/4): /meme /sing /cry /laugh /scream /pray /shower /toilet
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().lower() in ('/meme', '/sing', '/cry', '/laugh', '/scream', '/pray', '/shower', '/toilet'):
                    _fc = inPuTMsG.strip().lower()
                    _fun_map = {
                        '/meme':   ("MEME",   random.choice(["لما ترمي ثلج بعد ما تموت 😂", "السكواد كامل يطيح وأنا نقول لاغ", "كل واحد يقول أنا اللي شلت الكيل"])),
                        '/sing':   ("SING",   random.choice(["🎵 يا ليلي ويا ليلة، السكواد اليوم فيلا", "🎤 بويا بويا الليلة علينا", "🎶 هات الهيدشوت وانسى الباقي"])),
                        '/cry':    ("CRY",    "😭 وااااع، بوت صغير وبكى على الهزيمة"),
                        '/laugh':  ("LAUGH",  "😂 هههههههه ما قدرتش نمسك روحي"),
                        '/scream': ("SCREAM", "😱 آآآآآآآه ساعدوني الزون جاي!"),
                        '/pray':   ("PRAY",   "🤲 ربي يرزقنا بويا سهلة وسيرفر بلا لاغ"),
                        '/shower': ("SHOWER", "🚿 راجع بعد دقيقتين، البوت ياخذ دوش"),
                        '/toilet': ("TOILET", "🚽 دقيقة برك، البوت في الحمام لا تبداوش القيم"),
                    }
                    _t, _m = _fun_map[_fc]
                    await safe_send_message(XX, _neon_box(_t, [_m]), uid, chat_id, key, iv)

                # ═══════════════════════════════════════════════
                # Squad/Music ! commands (from screenshots 1000089077-1000089078)
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().lower().startswith(('!play', '!search', '!next', '!previous', '!select', '!resume', '!status', '!sound', '!dance', '!evo_list', '!leave', '!titles', '!anim', '!item', '!chars', '!info', '!bio')) or inPuTMsG.strip().lower() in ('!em', '!stop', '!5', '!3', '!6'):
                    global _MUSIC_VOL, _MUSIC_PAUSED, _MUSIC_RESULTS, _MUSIC_PAGE
                    _raw_cmd = inPuTMsG.strip()
                    _cl = _raw_cmd.lower()
                    _parts = _raw_cmd.split(maxsplit=1)
                    _arg = _parts[1].strip() if len(_parts) > 1 else ""

                    if _cl in ('!5', '!3', '!6'):
                        _sz = int(_cl[1:])
                        await safe_send_message(XX, _neon_box(f"SQUAD {_sz}", [f"اكتب /{_sz} لإنشاء فريق {_sz} لاعبين"]), uid, chat_id, key, iv)
                    elif _cl == '!leave':
                        _ex = await ExiT(None, key, iv)
                        if _ex and online_writer and not online_writer.is_closing():
                            online_writer.write(_ex)
                            await online_writer.drain()
                        await safe_send_message(XX, _neon_box("LEAVE", ["تم خروج البوت من الفريق"]), uid, chat_id, key, iv)
                    elif _cl == '!stop':
                        _MUSIC_PAUSED = True
                        if _MUSIC_STATE:
                            _MUSIC_STATE.stop()
                        await safe_send_message(XX, _neon_box("MUSIC", ["تم إيقاف التشغيل مؤقتاً"]), uid, chat_id, key, iv)
                    elif _cl == '!resume':
                        _MUSIC_PAUSED = False
                        await safe_send_message(XX, _neon_box("MUSIC", ["تم استئناف التشغيل"]), uid, chat_id, key, iv)
                    elif _cl == '!status':
                        _st = _MUSIC_STATE.status_text() if _MUSIC_STATE else "جاهز"
                        await safe_send_message(XX, _neon_box("MUSIC STATUS", [_st, f"الصوت: {_MUSIC_VOL}%", "موقوف" if _MUSIC_PAUSED else "نشط"]), uid, chat_id, key, iv)
                    elif _cl.startswith('!sound'):
                        if _arg.isdigit():
                            _MUSIC_VOL = max(1, min(200, int(_arg)))
                            await safe_send_message(XX, _neon_box("SOUND", [f"تم ضبط مستوى الصوت: {_MUSIC_VOL}%"]), uid, chat_id, key, iv)
                        else:
                            await safe_send_message(XX, _neon_box("SOUND", [f"الصوت الحالي: {_MUSIC_VOL}%", "اكتب: !sound 1-200"]), uid, chat_id, key, iv)
                    elif _cl.startswith('!search'):
                        if not _arg:
                            await safe_send_message(XX, _neon_box("SEARCH", ["اكتب: !search كلمات الأغنية"]), uid, chat_id, key, iv)
                        else:
                            _MUSIC_RESULTS = [f"{_arg} (Official)", f"{_arg} (Remix)", f"{_arg} (Slowed)", f"{_arg} (Live)"]
                            _MUSIC_PAGE = 0
                            _lines = [f"{i+1}. {t[:28]}" for i, t in enumerate(_MUSIC_RESULTS[:4])]
                            _lines.append("اكتب: !select 1..4")
                            await safe_send_message(XX, _neon_box("SEARCH RESULTS", _lines), uid, chat_id, key, iv)
                    elif _cl == '!next':
                        _MUSIC_PAGE += 1
                        await safe_send_message(XX, _neon_box("SEARCH", [f"صفحة النتائج: {_MUSIC_PAGE + 1}"]), uid, chat_id, key, iv)
                    elif _cl == '!previous':
                        _MUSIC_PAGE = max(0, _MUSIC_PAGE - 1)
                        await safe_send_message(XX, _neon_box("SEARCH", [f"صفحة النتائج: {_MUSIC_PAGE + 1}"]), uid, chat_id, key, iv)
                    elif _cl.startswith('!select') or _cl.startswith('!play'):
                        _q = _arg
                        if _cl.startswith('!select') and _arg.isdigit() and _MUSIC_RESULTS:
                            _idx = max(0, min(len(_MUSIC_RESULTS)-1, int(_arg)-1))
                            _q = _MUSIC_RESULTS[_idx]
                        _ok_m, _err_m = _check_music_deps()
                        if not _ok_m:
                            await safe_send_message(XX, _neon_box("MUSIC", [_err_m, "استعمل الميوزك داخل تلجرام حالياً"]), uid, chat_id, key, iv)
                        else:
                            if _MUSIC_STATE:
                                _MUSIC_STATE.playing = True
                                _MUSIC_STATE.current_query = _q or "music"
                            await safe_send_message(XX, _neon_box("NOW PLAYING", [(_q or "music")[:28], f"الصوت: {_MUSIC_VOL}%"]), uid, chat_id, key, iv)
                    elif _cl == '!em':
                        await safe_send_message(XX, _neon_box("EMOTES", ["استعمل: /menu لعرض 417 رقصة", "أو: /em كود uid رقم"]), uid, chat_id, key, iv)
                    elif _cl == '!evo_list':
                        await safe_send_message(XX, _neon_box("EVO LIST", ["1: AK • 2: SCAR • 3: MP40", "4: M1014 • 5: XM8 • 6: FAMAS", "20: Real Tiger • 0: LVL 100"]), uid, chat_id, key, iv)
                    elif _cl.startswith('!dance'):
                        _em_id = NUMBER_EMOTES.get(_arg) or (int(_arg) if _arg.isdigit() and len(_arg) >= 8 else None)
                        if not _em_id:
                            await safe_send_message(XX, _neon_box("DANCE", ["اكتب: !dance رقم (مثل 0 أو 1 أو 20)"]), uid, chat_id, key, iv)
                        else:
                            _pkt = await Emote_k(int(uid), int(_em_id), key, iv, region)
                            if _pkt and online_writer and not online_writer.is_closing():
                                online_writer.write(_pkt)
                                await online_writer.drain()
                            await safe_send_message(XX, _neon_box("DANCE", [f"تم إرسال الرقصة {_arg}"]), uid, chat_id, key, iv)
                    elif _cl.startswith('!titles'):
                        _tl = list((_TA_DATA.get("titles") or {}).items())
                        _pg = int(_arg) if _arg.isdigit() else 1
                        _sl = _tl[(_pg-1)*5:_pg*5] or _tl[:5]
                        _ln = [f"{k}: {v[:22]}" for k, v in _sl]
                        await safe_send_message(XX, _neon_box(f"TITLES {len(_tl)}", _ln), uid, chat_id, key, iv)
                    elif _cl.startswith('!anim'):
                        _al = list((_TA_DATA.get("animations") or {}).items())
                        _pg = int(_arg) if _arg.isdigit() else 1
                        _sl = _al[(_pg-1)*5:_pg*5] or _al[:5]
                        _ln = [f"{k}: {v[:22]}" for k, v in _sl]
                        await safe_send_message(XX, _neon_box(f"ANIMS {len(_al)}", _ln), uid, chat_id, key, iv)
                    elif _cl.startswith('!item'):
                        if not _arg:
                            await safe_send_message(XX, _neon_box("ITEM", ["اكتب: !item اسم أو رقم"]), uid, chat_id, key, iv)
                        else:
                            _ql = _arg.lower()
                            _en = _TA_DATA.get("emote_names") or {}
                            _hits = [f"{k}: {v[:22]}" for k, v in _en.items() if _ql in v.lower() or _ql in k][:5]
                            await safe_send_message(XX, _neon_box("ITEM SEARCH", _hits or [f"ما لقيتش: {_arg}"]), uid, chat_id, key, iv)
                    elif _cl.startswith('!chars'):
                        _chs = FF_CHARACTERS or []
                        _pg = int(_arg) if _arg.isdigit() else 1
                        _sl = _chs[(_pg-1)*5:_pg*5] or _chs[:5]
                        _ln = [f"{c['ar']} ({c['name']})" for c in _sl]
                        await safe_send_message(XX, _neon_box(f"CHARS {len(_chs)}", _ln), uid, chat_id, key, iv)
                    elif _cl.startswith('!info') or _cl.startswith('!bio'):
                        _tuid = "".join(c for c in _arg if c.isdigit())
                        if len(_tuid) < 5:
                            await safe_send_message(XX, _neon_box("PLAYER", ["اكتب: !info UID أو !bio UID"]), uid, chat_id, key, iv)
                        else:
                            _res = ""
                            if callable(_on_ff_info_bridge):
                                try:
                                    _res = await _on_ff_info_bridge(_tuid)
                                except Exception:
                                    _res = ""
                            if not _res or "404" in str(_res):
                                _bn = await check_banned(_tuid)
                                await safe_send_message(XX, _neon_box(f"UID {_tuid}", [str(_bn)[:45], "البايو غير متاح من المصدر حالياً"]), uid, chat_id, key, iv)
                            else:
                                if _cl.startswith('!bio'):
                                    _exb = _extract_bio_from_info(str(_res))
                                    _lns = [ln for ln in _exb.splitlines() if ln.strip()][:4] if _exb else ["لا يوجد بايو متاح"]
                                else:
                                    _lns = [ln.strip() for ln in str(_res).splitlines() if ln.strip()][:5]
                                await safe_send_message(XX, _neon_box(f"UID {_tuid}", _lns), uid, chat_id, key, iv)

                # ═══════════════════════════════════════════════
                # /exit  /leave
                # ═══════════════════════════════════════════════
                elif inPuTMsG.startswith('/exit') or inPuTMsG.startswith('/leave'):
                    exit_message = (
                        f"[B][C]{get_random_color()}\n✅ Hᴀʟᴀ Bᴏᴛ ᴀʀ Bᴀᴄᴄʜᴀ!!\n"
                        f"[B][C]{get_random_color()}\n✅ Aᴍᴋ Bᴇʀ Kᴏʀʟɪ ᴋɴ Hᴀʟᴀ Bᴏᴏᴏᴛ"
                    )
                    await safe_send_message(XX, exit_message, uid, chat_id, key, iv)
                    await asyncio.sleep(0.3)
                    await SEndPacKeT(whisper_writer, online_writer, 'OnLine', await ExiT(uid, key, iv))

                # ═══════════════════════════════════════════════
                # /spm <uid>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.startswith('/spm '):
                    parts = inPuTMsG.strip().split()
                    if len(parts) >= 2 and parts[1].isdigit():
                        tgt = parts[1]
                        if tgt in spm_tasks:
                            spm_tasks[tgt].cancel()
                        spam_targets.add(tgt)
                        save_spam_targets()
                        spm_tasks[tgt] = asyncio.create_task(spm_loop(tgt, key, iv))
                        await safe_send_message(
                            XX,
                            f"[B][C][FFFFFF]✅ {tgt} بدأ السبام على الهدف",
                            uid, chat_id, key, iv
                        )
                    else:
                        await safe_send_message(
                            XX, "[B][C][FF0000]الاستخدام: /spm <uid>",
                            uid, chat_id, key, iv
                        )

                # ═══════════════════════════════════════════════
                # /stp <uid>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.startswith('/stp '):
                    parts = inPuTMsG.strip().split()
                    if len(parts) >= 2 and parts[1] in spm_tasks:
                        spm_tasks[parts[1]].cancel()
                        del spm_tasks[parts[1]]
                        if parts[1] in spam_targets:
                            spam_targets.remove(parts[1])
                            save_spam_targets()
                        await safe_send_message(
                            XX, "[B][C][FFFFFF]✅ تم إيقاف السبام",
                            uid, chat_id, key, iv
                        )
                    else:
                        await safe_send_message(
                            XX, "[B][C][FF0000]❌ لا يوجد سبام نشط حالياً",
                            uid, chat_id, key, iv
                        )

                # ═══════════════════════════════════════════════
                # /gh <teamcode> <name>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.startswith('/gh '):
                    parts = inPuTMsG.split(' ', 2)
                    if len(parts) >= 3 and bot_uid is not None:
                        teamcode = parts[1].strip()
                        name = parts[2].strip()
                        try:
                            pending_ghost_future = asyncio.Future()
                            await SEndPacKeT(
                                whisper_writer, online_writer, 'OnLine',
                                await GenJoinSquadsPacket(teamcode, key, iv)
                            )
                            try:
                                await asyncio.wait_for(pending_ghost_future, timeout=8.0)
                            except asyncio.TimeoutError:
                                await safe_send_message(
                                    XX, "[B][C][FF0000]❌ لا يوجد رد",
                                    uid, chat_id, key, iv
                                )
                                pending_ghost_future = None
                                continue
                            await SEndPacKeT(whisper_writer, online_writer, 'OnLine', await ExiT(None, key, iv))
                            await asyncio.sleep(0.2)
                            for _ in range(4):
                                await SEndPacKeT(
                                    whisper_writer, online_writer, 'OnLine',
                                    await GhostPakcet(ghost_team_id, name, ghost_squad_code, key, iv)
                                )
                                await asyncio.sleep(0.1)
                            await safe_send_message(
                                XX, f"[B][C][FFFFFF]✅ {name} تم الدخول كـ Ghost باسم",
                                uid, chat_id, key, iv
                            )
                            pending_ghost_future = None
                        except Exception as e:
                            await safe_send_message(
                                XX, f"[B][C][FF0000]❌ {e}",
                                uid, chat_id, key, iv
                            )
                            pending_ghost_future = None

                # ═══════════════════════════════════════════════
                # /msg <text> <times>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.startswith('/msg '):
                    parts = inPuTMsG.strip().split()
                    if len(parts) < 3:
                        await safe_send_message(
                            XX, "[B][C][FF0000]الاستخدام: /msg <text> <times>",
                            uid, chat_id, key, iv
                        )
                    else:
                        try:
                            times = int(parts[-1])
                            message = ' '.join(parts[1:-1])
                            if msg_spam_task and not msg_spam_task.done():
                                msg_spam_running = False
                                msg_spam_task.cancel()
                                await asyncio.sleep(0.1)
                            msg_spam_running = True
                            msg_spam_task = asyncio.create_task(
                                msg_spam_loop(message, times, chat_id, key, iv, region)
                            )
                            await safe_send_message(
                                XX,
                                f"[B][C][FFFFFF]✅ {times}x جاري الإرسال: {message}",
                                uid, chat_id, key, iv
                            )
                        except ValueError:
                            await safe_send_message(
                                XX, "[B][C][FF0000]الاستخدام: /msg <text> <times>",
                                uid, chat_id, key, iv
                            )

                # ═══════════════════════════════════════════════
                # /stop msg
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip() == '/stop msg':
                    if msg_spam_task and not msg_spam_task.done():
                        msg_spam_running = False
                        msg_spam_task.cancel()
                        await safe_send_message(
                            XX, "[B][C][FFFFFF]✅ تم إيقاف سبام الرسائل",
                            uid, chat_id, key, iv
                        )

                # ═══════════════════════════════════════════════
                # /mg <text> [repeats]
                # ═══════════════════════════════════════════════
                elif inPuTMsG.startswith('/mg '):
                    parts = inPuTMsG.strip().split()
                    if len(parts) < 2:
                        await safe_send_message(
                            XX, "[B][C][FF0000]الاستخدام: /mg <text> [repeats]",
                            uid, chat_id, key, iv
                        )
                    else:
                        try:
                            message = parts[1]
                            repeats = int(parts[2]) if len(parts) > 2 else 5
                            if repeats > 10:
                                repeats = 10
                            if mg_spam_task and not mg_spam_task.done():
                                msg_spam_running = False
                                mg_spam_task.cancel()
                                await asyncio.sleep(0.1)
                            msg_spam_running = True
                            mg_spam_task = asyncio.create_task(
                                send_wave_messages(message, repeats, chat_id, key, iv, region)
                            )
                            await safe_send_message(
                                XX,
                                f"[B][C][FFFFFF]✅ بدأت الموجة: {message} x{repeats}",
                                uid, chat_id, key, iv
                            )
                        except ValueError:
                            await safe_send_message(
                                XX, "[B][C][FF0000]الاستخدام: /mg <text> [repeats]",
                                uid, chat_id, key, iv
                            )

                # ═══════════════════════════════════════════════
                # /ban <uid>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.startswith('/ban '):
                    parts = inPuTMsG.strip().split()
                    if len(parts) >= 2 and parts[1].isdigit():
                        if ban_task and not ban_task.done():
                            ban_running = False
                            ban_task.cancel()
                            ban_targets.clear()
                            await asyncio.sleep(0.3)
                        ban_targets.add(parts[1])
                        ban_task = asyncio.create_task(ban_loop(key, iv))
                        await safe_send_message(
                            XX,
                            f"[B][C][FFFFFF]✅ {parts[1]} بدأ سبام البان على",
                            uid, chat_id, key, iv
                        )
                    else:
                        await safe_send_message(
                            XX, "[B][C][FF0000]الاستخدام: /ban <uid>",
                            uid, chat_id, key, iv
                        )

                # ═══════════════════════════════════════════════
                # /reject <uid>  /reject_stop
                # ═══════════════════════════════════════════════
                elif inPuTMsG.startswith('/reject '):
                    parts = inPuTMsG.strip().split()
                    if len(parts) >= 2 and parts[1].isdigit():
                        if reject_spam_task and not reject_spam_task.done():
                            reject_spam_running = False
                            reject_spam_task.cancel()
                            await asyncio.sleep(0.3)
                        await safe_send_message(
                            XX,
                            f"[B][C][FFFFFF]🌀 {parts[1]} بدأ سبام الرفض على",
                            uid, chat_id, key, iv
                        )
                        reject_spam_running = True
                        reject_spam_task = asyncio.create_task(
                            reject_spam_loop(parts[1], key, iv)
                        )
                    else:
                        await safe_send_message(
                            XX, "[B][C][FF0000]الاستخدام: /reject <uid>",
                            uid, chat_id, key, iv
                        )

                elif inPuTMsG.strip() == '/reject_stop':
                    if reject_spam_task and not reject_spam_task.done():
                        reject_spam_running = False
                        reject_spam_task.cancel()
                        await safe_send_message(
                            XX, "[B][C][FFFFFF]✅ تم إيقاف سبام الرفض",
                            uid, chat_id, key, iv
                        )

                # ═══════════════════════════════════════════════
                # /evos  /sevos
                # ═══════════════════════════════════════════════
                elif inPuTMsG.startswith('/evos'):
                    parts = inPuTMsG.strip().split()
                    uids = [str(uid)]
                    for p in parts[1:]:
                        if p.isdigit() and len(p) >= 7:
                            uids.append(p)
                    if evo_cycle_task and not evo_cycle_task.done():
                        evo_cycle_running = False
                        evo_cycle_task.cancel()
                        await asyncio.sleep(0.3)
                    evo_cycle_running = True
                    evo_cycle_task = asyncio.create_task(
                        evo_gun_cycle(uids, EVO_IDS, key, iv, region)
                    )
                    await safe_send_message(
                        XX, "[B][C][FFFFFF]✅ بدأت دورة الإيفو",
                        uid, chat_id, key, iv
                    )

                elif inPuTMsG.strip() == '/sevos':
                    if evo_cycle_task and not evo_cycle_task.done():
                        evo_cycle_running = False
                        evo_cycle_task.cancel()
                        await safe_send_message(
                            XX, "[B][C][FFFFFF]✅ توقفت دورة الإيفو",
                            uid, chat_id, key, iv
                        )

                # ═══════════════════════════════════════════════
                # /fast <uid> <emote>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.startswith('/fast '):
                    parts = inPuTMsG.strip().split()
                    if len(parts) >= 3:
                        uids = []
                        emote_id = None
                        for p in parts[1:]:
                            if p.isdigit():
                                if len(p) > 3:
                                    uids.append(p)
                                else:
                                    emote_id = p
                        if uids and emote_id:
                            if fast_spam_task and not fast_spam_task.done():
                                fast_spam_running = False
                                fast_spam_task.cancel()
                            fast_spam_running = True
                            fast_spam_task = asyncio.create_task(
                                fast_emote_spam(uids, emote_id, key, iv, region)
                            )
                            await safe_send_message(
                                XX, "[B][C][FFFFFF]✅ بدأ السبام السريع",
                                uid, chat_id, key, iv
                            )

                # ═══════════════════════════════════════════════
                # /p <uid> <emote> <times>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.startswith('/p '):
                    parts = inPuTMsG.strip().split()
                    if len(parts) >= 4:
                        try:
                            tgt = parts[1]
                            emote_id = parts[2]
                            times = int(parts[3])
                            if times > 100:
                                times = 100
                            if custom_spam_task and not custom_spam_task.done():
                                custom_spam_running = False
                                custom_spam_task.cancel()
                                await asyncio.sleep(0.2)
                            custom_spam_running = True
                            custom_spam_task = asyncio.create_task(
                                custom_emote_spam(tgt, emote_id, times, key, iv, region)
                            )
                            await safe_send_message(
                                XX,
                                f"[B][C][FFFFFF]✅ بدأ السبام المخصص: {emote_id} x{times}",
                                uid, chat_id, key, iv
                            )
                        except ValueError:
                            await safe_send_message(
                                XX, "[B][C][FF0000]الاستخدام: /p <uid> <emote> <times>",
                                uid, chat_id, key, iv
                            )

                # ═══════════════════════════════════════════════
                # /e <uid> <name/emote_id> | /e <name/emote_id>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.startswith('/e '):
                    parts = inPuTMsG.strip().split()
                    try:
                        if len(parts) < 2:
                            await safe_send_message(
                                XX,
                                "[B][C][FF0000]الاستخدام: /e <name> أو /e <uid> <name/id>",
                                uid, chat_id, key, iv
                            )
                            continue

                        last = parts[-1].lower()

                        is_raw_id = last.isdigit() and 900000000 <= int(last) <= 999999999
                        is_num = last.isdigit() and last in NUMBER_EMOTES
                        is_name = last in NAME_EMOTES or last in NAME_TO_EMOTE_ID

                        if not (is_raw_id or is_num or is_name):
                            await safe_send_message(
                                XX,
                                f"[B][C][FF0000]❌  '{last}' غير موجود",
                                uid, chat_id, key, iv
                            )
                            continue

                        tgt_uids = [int(uid)] if len(parts) == 2 else [
                            int(p) for p in parts[1:-1] if p.isdigit()
                        ]

                        if is_raw_id:
                            emote_id = int(last)
                        elif is_num:
                            emote_id = NUMBER_EMOTES.get(last)
                        else:
                            emote_id = NAME_EMOTES.get(last) or NAME_TO_EMOTE_ID.get(last)

                        sc = 0
                        for t in tgt_uids:
                            try:
                                H = await Emote_k(t, int(emote_id), key, iv, region)
                                await SEndPacKeT(whisper_writer, online_writer, 'OnLine', H)
                                sc += 1
                                await asyncio.sleep(0.1)
                            except Exception:
                                pass

                        if sc > 0:
                            await safe_send_message(
                                XX,
                                f"[B][C][FFFFFF]✅ {sc} Pʟᴀʏᴇʀ ᴇᴍᴏᴛᴇ Sᴜᴄᴄᴇꜱꜱꜰᴜʟʟʏ!!",
                                uid, chat_id, key, iv
                            )
                    except Exception as e:
                        print(f"E cmd error: {e}")

                # ═══════════════════════════════════════════════
                # /evo <uid> <1-21>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.startswith('/evo ') and not inPuTMsG.startswith('/evos'):
                    parts = inPuTMsG.strip().split()
                    try:
                        num = None
                        uids_l = []
                        for p in parts[1:]:
                            if p.isdigit():
                                if len(p) <= 2 and num is None:
                                    num = p
                                else:
                                    uids_l.append(p)
                        if not num or not uids_l:
                            await safe_send_message(
                                XX,
                                "[B][C][FF0000]الاستخدام: /evo <uid> <1-21>",
                                uid, chat_id, key, iv
                            )
                            continue
                        num_i = int(num)
                        if num_i not in EMOTE_MAP:
                            await safe_send_message(
                                XX,
                                "[B][C][FF0000]❌ الرقم يجب أن يكون بين 1 و 21",
                                uid, chat_id, key, iv
                            )
                            continue
                        emote_id = EMOTE_MAP[num_i]
                        for t in uids_l:
                            try:
                                H = await Emote_k(int(t), int(emote_id), key, iv, region)
                                await SEndPacKeT(whisper_writer, online_writer, 'OnLine', H)
                                await asyncio.sleep(0.1)
                            except Exception:
                                pass
                        await safe_send_message(
                            XX,
                            f"[B][C][FFFFFF]✅ رقصة إيفو {num_i} تم الإرسال",
                            uid, chat_id, key, iv
                        )
                    except Exception as e:
                        print(f"Evo error: {e}")

                # ═══════════════════════════════════════════════
                # /title  /alltitles
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/title') or inPuTMsG.strip().startswith('/alltitles'):
                    titles_list = [
                        905090075, 904990072, 904990069, 905190079,
                        904090014, 904090015, 904090024, 904090025,
                        904090026, 904090027, 904990070, 904990071
                    ]
                    await safe_send_message(
                        XX,
                        f"[B][C][FFFFFF]🎖️ {len(titles_list)}  جاري الإرسال...",
                        uid, chat_id, key, iv
                    )
                    for tid in titles_list:
                        try:
                            pkt = await convert_kyro_to_your_system(
                                int(uid), chat_id, key, iv,
                                nickname="ᴮᴼᵀＤＯＸ", title_id=tid
                            )
                            if pkt and whisper_writer:
                                whisper_writer.write(pkt)
                                await whisper_writer.drain()
                            await asyncio.sleep(2)
                        except Exception as e:
                            print(f"Title error: {e}")
                    await safe_send_message(
                        XX, "[B][C][FFFFFF]✅   تم الإرسال!",
                        uid, chat_id, key, iv
                    )

                # ═══════════════════════════════════════════════
                # /animation
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/animation'):
                    parts = inPuTMsG.strip().split()
                    anim_ids = {
                        "1": 914000002, "2": 914000003, "3": 914038001,
                        "4": 914039001, "5": 914042001, "6": 914044001,
                        "7": 914047001, "8": 914047002, "9": 914048001,
                        "10": 914050001, "11": 914051001, "12": 914053001,
                        "13": 914055001
                    }
                    if len(parts) < 2:
                        lst = (
                            "1-rampage\n2-cannibal\n3-devil\n4-scorpio\n5-frostfire\n"
                            "6-paradox\n7-naruto\n8-aurora\n9-midnight\n"
                            "10-itachi\n11-dreamspace\n12-eclipse\n13-ben10"
                        )
                        await safe_send_message(
                            XX,
                            f"[B][C][FFFFFF]الأنيميشن:\n{lst}",
                            uid, chat_id, key, iv
                        )
                    elif parts[1] in anim_ids:
                        try:
                            pkt = await animation_packet(anim_ids[parts[1]], key, iv)
                            if pkt and online_writer:
                                online_writer.write(pkt)
                                await online_writer.drain()
                            await safe_send_message(
                                XX,
                                f"[B][C][FFFFFF]✅ أنيميشن {parts[1]} تم الإرسال!",
                                uid, chat_id, key, iv
                            )
                        except Exception as e:
                            print(f"Anim error: {e}")
                    else:
                        await safe_send_message(
                            XX, "[B][C][FF0000]❌  غير موجود",
                            uid, chat_id, key, iv
                        )

                # ═══════════════════════════════════════════════
                # /b <1-13> (bundle)
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/b '):
                    parts = inPuTMsG.strip().split()
                    bundle_ids = {
                        "1": 914000002, "2": 914000003, "3": 914038001,
                        "4": 914039001, "5": 914042001, "6": 914044001,
                        "7": 914047001, "8": 914047002, "9": 914048001,
                        "10": 914050001, "11": 914051001, "12": 914053001,
                        "13": 914055001
                    }
                    if len(parts) < 2:
                        await safe_send_message(
                            XX, "[B][C][FFFFFF]الاستخدام: /b <1-13>",
                            uid, chat_id, key, iv
                        )
                    elif parts[1] in bundle_ids:
                        bid = bundle_ids[parts[1]]
                        try:
                            anim_pkt = await animation_packet(bid, key, iv)
                            if anim_pkt and online_writer:
                                online_writer.write(anim_pkt)
                                await online_writer.drain()
                            await asyncio.sleep(3)
                            b_pkt = await Look_Changer(bid, key, iv, look_type=1, region=region)
                            if b_pkt and online_writer:
                                online_writer.write(b_pkt)
                                await online_writer.drain()
                            await safe_send_message(
                                XX,
                                f"[B][C][FFFFFF]✅ باكج {parts[1]} تم الإرسال!",
                                uid, chat_id, key, iv
                            )
                        except Exception as e:
                            print(f"Bundle error: {e}")
                    else:
                        await safe_send_message(
                            XX, "[B][C][FF0000]❌ باكج غير موجود",
                            uid, chat_id, key, iv
                        )

                # ═══════════════════════════════════════════════
                # /sticker
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/sticker'):
                    try:
                        pkt = await send_sticker_packet(uid, chat_id, key, iv)
                        if pkt and whisper_writer:
                            whisper_writer.write(pkt)
                            await whisper_writer.drain()
                    except Exception as e:
                        print(f"Sticker error: {e}")

                # ═══════════════════════════════════════════════
                # /love <name>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/love '):
                    try:
                        name = inPuTMsG.strip()[6:].strip()
                        msgs = [
                            f"[B][C][FF4500]❤️ {name} أنت أجمل شخص في حياتي! ❤️",
                            f"[B][C][DB7093]💕 {name} وجودك يعطي للحياة معنى أحلى! 💕",
                            f"[B][C][E9967A]💖 {name} ابتسامتك تفرّح القلب! 💖",
                            f"[B][C][C71585]🥰 {name} أنت شخص مميز جداً في القلب! 🥰",
                            f"[B][C][8A2BE2]🌹 {name} كل لحظة معك تساوي الدنيا! 🌹",
                            f"[B][C][FF1493]💗 {name} قلبك الطيب هو أجمل ما فيك! 💗",
                        ]
                        for m in msgs:
                            P = await SEndMsG(XX, m, uid, chat_id, key, iv)
                            await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)
                            await asyncio.sleep(1.5)
                    except Exception as e:
                        print(f"Love error: {e}")

                # ═══════════════════════════════════════════════
                # /gali <name>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/gali '):
                    try:
                        name = inPuTMsG.strip()[6:].strip()
                        blocked = ["SHAKIB", "SHAKIB talha", "its talha", "admin", "owner"]
                        if name.lower() in blocked:
                            await safe_send_message(
                                XX,
                                "[B][C][FF0000]⚠️ لا يمكن استهداف مالك البوت!",
                                uid, chat_id, key, iv
                            )
                            continue
                        msgs = [
                            f"[B][C][00FF00]{name} أنت إنسان رائع جداً، الله يحفظك! 🌟",
                            f"[B][C][00FF00]{name} وجودك في السكواد يرفع المعنويات! 🏆",
                            f"[B][C][00FF00]{name} تعبك ومجهودك راح يجيب نتيجة كبيرة بإذن الله! 🔥",
                            f"[B][C][00FF00]{name} أخلاقك عالية ومحبتك في قلوب الكل! 🤝",
                            f"[B][C][00FF00]{name} أنت شجاع ومميز، واصل بنفس الطاقة! 💪",
                        ]
                        for m in msgs:
                            P = await SEndMsG(XX, m, uid, chat_id, key, iv)
                            await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)
                            await asyncio.sleep(1.5)
                    except Exception as e:
                        print(f"Gali error: {e}")

                # ═══════════════════════════════════════════════
                # /rt <name> (roast)
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/rt '):
                    try:
                        name = inPuTMsG.strip()[4:].strip()
                        msgs = [
                            f"[B][C][00FF00]😆 {name} لعبك صار يتحسن برشا، كمّل هكا! 🎮",
                            f"[B][C][00FF00]🎯 {name} الإيم متاعك كل يوم يزيد يدقّ! 🔥",
                            f"[B][C][00FF00]🏆 {name} البويا جاي في الطريق بإذن الله! 💪",
                            f"[B][C][00FF00]😎 {name} تستاهل تطلع للرانك الأعلى بجدارة! 🚀",
                        ]
                        for m in msgs:
                            P = await SEndMsG(XX, m, uid, chat_id, key, iv)
                            await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)
                            await asyncio.sleep(1.5)
                    except Exception as e:
                        print(f"RT error: {e}")

                # ═══════════════════════════════════════════════
                # /praisa <name>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/praisa '):
                    try:
                        name = inPuTMsG.strip()[8:].strip()
                        msgs = [
                            f"[B][C][FFD700]🌟 {name} أنت إنسان مميز وما تشبه أحد! 🌟",
                            f"[B][C][00CED1]🔥 {name} لا تستسلم أبداً، النجاح قريب! 🔥",
                            f"[B][C][FF69B4]💎 {name} ثقتك بنفسك هي أكبر قوة عندك! 💎",
                            f"[B][C][32CD32]🚀 {name} حلمك راح يتحقق بالصبر والعمل! 🚀",
                        ]
                        for m in msgs:
                            P = await SEndMsG(XX, m, uid, chat_id, key, iv)
                            await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)
                            await asyncio.sleep(0.8)
                    except Exception as e:
                        print(f"Praisa error: {e}")

                # ═══════════════════════════════════════════════
                # /later <name>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/later '):
                    try:
                        name = inPuTMsG.strip()[7:].strip()
                        msgs = [
                            f"[B][C][FF0000]💌 عزيزي {name} 💌\n\nوجودك يفرّح القلب ويجعل اليوم أحلى! 💖",
                            f"[B][C][FF0000]🌹 عزيزي {name} 🌹\n\nأنت أغلى صديق وأجمل معرفة! ❤️",
                            f"[B][C][FF0000]✨ عزيزي {name} ✨\n\nربي يرزقك الفرح والنجاح دايماً! 💫",
                        ]
                        for msg in msgs:
                            P = await SEndMsG(XX, msg, uid, chat_id, key, iv)
                            await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)
                            await asyncio.sleep(1.5)
                    except Exception as e:
                        print(f"Later error: {e}")

                # ═══════════════════════════════════════════════
                # /sadlater <name>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/sadlater '):
                    try:
                        name = inPuTMsG.strip()[10:].strip()
                        msg = (
                            f"[B][C][FFFFFF]💔 {name} 💔\n\n"
                            f"اسمع كلام قلب حزين،\n"
                            f"كل ليلة يفتكر الأيام الحلوة.\n\n"
                            f"💔 وحدة 💔"
                        )
                        P = await SEndMsG(XX, msg, uid, chat_id, key, iv)
                        await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)
                    except Exception as e:
                        print(f"Sad error: {e}")

                # ═══════════════════════════════════════════════
                # /joke
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip() == '/joke':
                    jokes = [
                        "😂 واحد قال لصاحبه: راح أبدأ رجيم من غدوة!\nقالو صاحبه: علاش غدوة؟\nقالو: اليوم لازم نكمّل الماكلة اللي في الفريجيدير!",
                        "😂 الأستاذ سأل التلميذ: علاش ما كتبتش الجواب؟\nقالو التلميذ: الأسئلة صعيبة يا أستاذ!\nقالو: اكتب السهل.\nقالو: ما فماش!",
                        "😂 واحد دخل للمطعم وقال: الماكلة بطأت برشا!\nقالو النادل: إحنا نعملو أكل طازج!\nقالو: طازج يعني؟\nقالو: الدجاجة مازال نجريو وراها!",
                    ]
                    P = await SEndMsG(
                        XX,
                        f"[B][C][FFFFFF]😂 نكت 😂\n\n{random.choice(jokes)}",
                        uid, chat_id, key, iv
                    )
                    await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)

                # ═══════════════════════════════════════════════
                # /dare
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip() == '/dare':
                    dares = [
                        "🔥 اقعد دقيقة كاملة ساكت وما تجاوب حد!",
                        "😂 اضحك لمدة 30 ثانية متواصلة!",
                        "😎 قول اسمك بالعكس 3 مرات بسرعة!",
                        "🎤 غنّي مقطع من أغنية تحبها!",
                        "🤖 احكي مثل الروبوت لمدة 20 ثانية!",
                    ]
                    P = await SEndMsG(
                        XX,
                        f"[B][C][FFFFFF]🎲 تحدي 🎲\n\n{random.choice(dares)}",
                        uid, chat_id, key, iv
                    )
                    await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)

                # ═══════════════════════════════════════════════
                # /truth
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip() == '/truth':
                    truths = [
                        "💕 شكون أكثر شخص تعزّو؟",
                        "🎮 شكون أحسن لاعب فري فاير تعرفو؟",
                        "🎯 كم أكثر عدد هيدشوت جبتهم في قيم واحد؟",
                        "😎 شنوا أكبر سر تحب تخبيه؟",
                    ]
                    P = await SEndMsG(
                        XX,
                        f"[B][C][FFFFFF]🤔 صراحة 🤔\n\n{random.choice(truths)}",
                        uid, chat_id, key, iv
                    )
                    await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)

                # ═══════════════════════════════════════════════
                # /wyr
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip() == '/wyr':
                    a, b = random.choice([
                        ("قوة الاختفاء", "قوة الطيران"),
                        ("أن تكون سوبرمان", "أن تكون باتمان")
                    ])
                    P = await SEndMsG(
                        XX,
                        f"[B][C][FFFFFF]🤔 ماذا ستختار؟\n\nA) {a}\n\nB) {b}",
                        uid, chat_id, key, iv
                    )
                    await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)

                # ═══════════════════════════════════════════════
                # /quiz
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip() == '/quiz':
                    q, a = random.choice([
                        ("ما هي عاصمة تونس؟", "تونس"),
                        ("1 كيلومتر = كم متر؟", "1000")
                    ])
                    P = await SEndMsG(
                        XX,
                        f"[B][C][FFFFFF]🧠 سؤال وجواب 🧠\n\n❓ {q}\n\n✅ الإجابة: {a}",
                        uid, chat_id, key, iv
                    )
                    await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)

                # ═══════════════════════════════════════════════
                # /roll
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip() == '/roll':
                    d1, d2 = random.randint(1, 6), random.randint(1, 6)
                    faces = {1: "⚀", 2: "⚁", 3: "⚂", 4: "⚃", 5: "⚄", 6: "⚅"}
                    P = await SEndMsG(
                        XX,
                        f"[B][C][FFFFFF]🎲 النرد 🎲\n\n🎯 النرد 1: {faces[d1]} {d1}\n🎯 النرد 2: {faces[d2]} {d2}\n\n📊 المجموع: {d1 + d2}/12",
                        uid, chat_id, key, iv
                    )
                    await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)

                # ═══════════════════════════════════════════════
                # /zodiac  /rashi
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip() in ('/zodiac', '/rashi'):
                    signs = {
                        "الحمل ♈": ("أحمر", "9", "الثلاثاء"),
                        "الثور ♉": ("أخضر", "6", "الجمعة")
                    }
                    s, d = random.choice(list(signs.items()))
                    P = await SEndMsG(
                        XX,
                        f"[B][C][FFFFFF]🌟 حظك اليوم 🌟\n\n🔮 البرج: {s}\n🎨 اللون: {d[0]}\n🔢 الرقم: {d[1]}\n📅 اليوم: {d[2]}\n\n📜 {random.choice(['يومك سيكون رائعاً بإذن الله!', 'قد تصلك أخبار سارة اليوم!'])}",
                        uid, chat_id, key, iv
                    )
                    await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)

                # ═══════════════════════════════════════════════
                # /weather  /abohawa
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip() in ('/weather', '/abohawa'):
                    city = random.choice(["تونس", "صفاقس", "سوسة", "بنزرت"])
                    P = await SEndMsG(
                        XX,
                        f"[B][C][FFFFFF]🌤️ الطقس 🌤️\n\n📍 المدينة: {city}\n🌡️ الحرارة: {random.randint(20, 40)}°C\n☁️ الطقس: {random.choice(['☀️ مشمس', '🌤️ غائم جزئياً', '🌧️ ممطر'])}",
                        uid, chat_id, key, iv
                    )
                    await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)

                # ═══════════════════════════════════════════════
                # /luck <name>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/luck '):
                    name = inPuTMsG.strip()[6:].strip().title()
                    P = await SEndMsG(
                        XX,
                       f"[B][C][FFFFFF]🔮 الحظ 🔮\n\n👤 الاسم: {name}\n\n{random.choice([f'🌟 {name}     !', f'💰 {name}     !', f'🍀 {name}  الحظ    !', f'💖 {name}     !', f'👑 {name}     !', f'🎯 {name}      !', f'✨ {name}      !', f'😎 {name}      !', f'🎁 {name}      !', f'🚀 {name}      !'])}",
                        uid, chat_id, key, iv
                    )
                    await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)

                # ═══════════════════════════════════════════════
                # /info <uid>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/info '):
                    parts = inPuTMsG.strip().split()
                    if len(parts) >= 2 and parts[1].isdigit():
                        await safe_send_message(
                            XX,
                            f"[B][C][FFFFFF]🔍 {parts[1]} جاري جلب معلومات اللاعب...",
                            uid, chat_id, key, iv
                        )
                        try:
                            ok, data = await get_player_info(parts[1])
                            if ok:
                                m1, m2, m3 = format_player_info(data)
                                for m in (m1, m2, m3):
                                    P = await SEndMsG(XX, m, uid, chat_id, key, iv)
                                    await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)
                                    await asyncio.sleep(0.5)
                            else:
                                await safe_send_message(
                                    XX, f"[B][C][FF0000]❌ {data}",
                                    uid, chat_id, key, iv
                                )
                        except Exception as e:
                            await safe_send_message(
                                XX, f"[B][C][FF0000]❌ خطأ: {e}",
                                uid, chat_id, key, iv
                            )
                    else:
                        await safe_send_message(
                            XX, "[B][C][FF0000]الاستخدام: /info <uid>",
                            uid, chat_id, key, iv
                        )

                # ═══════════════════════════════════════════════
                # /check <uid>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/check '):
                    parts = inPuTMsG.strip().split()
                    if len(parts) >= 2 and parts[1].isdigit():
                        try:
                            reply = await check_ban_auto(parts[1])
                        except Exception as e:
                            reply = f"[B][C][FF0000]❌ خطأ: {e}"
                        P = await SEndMsG(XX, reply, uid, chat_id, key, iv)
                        if P:
                            await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)
                    else:
                        await safe_send_message(
                            XX, "[B][C][FF0000]الاستخدام: /check <uid>",
                            uid, chat_id, key, iv
                        )

                # ═══════════════════════════════════════════════
                # /strong — وضع السبام القوي
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().lower().startswith('/strong') or inPuTMsG.strip() in ('قوي', 'سبام قوي'):
                    _a = inPuTMsG.strip().lower().split()
                    if len(_a) >= 2 and _a[1] in ('on', '1', 'تشغيل', 'شغل'):
                        ff_guard.strong = True
                    elif len(_a) >= 2 and _a[1] in ('off', '0', 'ايقاف', 'إيقاف', 'اقف'):
                        ff_guard.strong = False
                    else:
                        ff_guard.strong = not ff_guard.strong
                    _st = ("[B][C][FF4500]🔥 وضع القوة: شغّال — بدون سقف (الحماية شغالة)"
                           if ff_guard.strong else
                           "[B][C][00FF7F]✅ وضع القوة: متوقف — سقف عادي")
                    P = await SEndMsG(XX, _st, uid, chat_id, key, iv)
                    if P:
                        await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)

                # ═══════════════════════════════════════════════
                # /guard — حالة حماية Garena من البلاك ليست
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().lower().startswith('/guard'):
                    _g = inPuTMsG.strip().lower().split()
                    if len(_g) >= 2 and _g[1] in ('on', '1', 'تشغيل'):
                        ff_guard.enabled = True
                    elif len(_g) >= 2 and _g[1] in ('off', '0', 'ايقاف', 'إيقاف'):
                        ff_guard.enabled = False
                    _lines = ff_guard.status_lines()
                    _txt = "[B][C][FFFF00]🛡️ GARENA GUARD\n" + "\n".join(
                        f"[B][C][FFFFFF]• {ln}" for ln in _lines
                    )
                    P = await SEndMsG(XX, _txt, uid, chat_id, key, iv)
                    if P:
                        await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)

                # ═══════════════════════════════════════════════
                # /status <uid>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/status'):
                    parts = inPuTMsG.strip().split()
                    if len(parts) < 2 or not parts[1].isdigit():
                        await safe_send_message(
                            XX,
                            "[B][C][FF0000]❌ الاستخدام: /status <player_uid>\nمثال: /status 123456789",
                            uid, chat_id, key, iv
                        )
                    else:
                        target_uid = parts[1]
                        debug_file_cache()
                        clear_cache_entry(target_uid)
                        await safe_send_message(
                            XX,
                            f"[B][C][FFFF00]🔍 {fix_num(target_uid)} جاري فحص حالة اللاعب...",
                            uid, chat_id, key, iv
                        )
                        try:
                            status_packet = await createpacketinfo(target_uid, key, iv)
                            if not status_packet:
                                await safe_send_message(
                                    XX,
                                    "[B][C][FF0000]❌ فشل إنشاء حزمة الحالة!\n",
                                    uid, chat_id, key, iv
                                )
                            else:
                                await SEndPacKeT(whisper_writer, online_writer, 'OnLine', status_packet)
                                response_received = False
                                for attempt in range(12):
                                    cache_data = load_from_cache(target_uid)
                                    if cache_data:
                                        response_received = True
                                        status_msg = (
                                            f"[B][C][FFFF00]📊 PLAYER STATUS\n"
                                            f"────────────────\n"
                                            f"👤 UID: {fix_num(target_uid)}\n"
                                            f"📊 Status: {cache_data['status']}\n"
                                        )
                                        if "IN ROOM" in cache_data['status'] and 'room_id' in cache_data:
                                            status_msg += f"🏠 Room ID: {fix_num(cache_data['room_id'])}\n"
                                        elif "INSQUAD" in cache_data['status'] and 'leader_id' in cache_data:
                                            status_msg += f"👑 Leader: {fix_num(cache_data['leader_id'])}\n"
                                        elif "OFFLINE" in cache_data['status']:
                                            status_msg += "🔴 اللاعب غير متصل\n"
                                        elif "INGAME" in cache_data['status']:
                                            status_msg += "🎮 اللاعب داخل مباراة\n"
                                        elif "SOLO" in cache_data['status']:
                                            status_msg += "👤 اللاعب في اللوبي (سولو)\n"
                                        status_msg += "────────────────\n✅ بيانات مباشرة\n"
                                        await safe_send_message(XX, status_msg, uid, chat_id, key, iv)
                                        break
                                    await asyncio.sleep(0.5)
                                if not response_received:
                                    error_msg = (
                                        f"[B][C][FF0000]❌ STATUS CHECK FAILED\n"
                                        f"👤 UID: {fix_num(target_uid)}\n"
                                        f"📛 لا يوجد رد من السيرفر\n"
                                    )
                                    await safe_send_message(XX, error_msg, uid, chat_id, key, iv)
                        except Exception as e:
                            await safe_send_message(
                                XX, f"[B][C][FF0000]❌ خطأ: {str(e)[:50]}\n",
                                uid, chat_id, key, iv
                            )

                # ═══════════════════════════════════════════════
                # /ai <question>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/ai '):
                    question = inPuTMsG.strip()[4:].strip()
                    if question:
                        await safe_send_message(
                            XX, "[B][C][FFFFFF]🤖 AI يفكر...",
                            uid, chat_id, key, iv
                        )
                        try:
                            async with aiohttp.ClientSession() as session:
                                async with session.get(
                                    f"https://9x-ai.vercel.app/ask?key=SUMON9X&message={question}",
                                    timeout=aiohttp.ClientTimeout(total=15)
                                ) as r:
                                    if r.status == 200:
                                        answer = (await r.text()).strip()
                                        msg = f"[B][C][FFFFFF]🤖 AI الإجابة:\n\n[FFFFFF]{answer}"
                                    else:
                                        msg = f"[B][C][FF0000]❌ AI خطأ: {r.status}"
                        except Exception as e:
                            msg = f"[B][C][FF0000]❌ خطأ: {e}"
                        P = await SEndMsG(XX, msg, uid, chat_id, key, iv)
                        await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)

                # ═══════════════════════════════════════════════
                # /mth <expr>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/mth'):
                    parts = inPuTMsG.strip().split(maxsplit=1)
                    if len(parts) < 2:
                        await safe_send_message(
                            XX, "[B][C][FFFFFF]الاستخدام: /mth 2+2",
                            uid, chat_id, key, iv
                        )
                    else:
                        expr = parts[1].strip().replace("×", "*").replace("÷", "/").replace("x", "*")
                        try:
                            import re as _re
                            if not _re.match(r'^[\d\s\+\-\*\/\.\(\)\%]+$', expr):
                                raise ValueError("Invalid")
                            result = eval(expr)
                            if isinstance(result, float) and result == int(result):
                                result = int(result)
                            P = await SEndMsG(
                                XX,
                                f"[B][C][FFFFFF]🧮 الآلة الحاسبة\n\nالعملية: {expr}\nالنتيجة: {result}",
                                uid, chat_id, key, iv
                            )
                            await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)
                        except Exception:
                            await safe_send_message(
                                XX, "[B][C][FF0000]❌ عملية غير صحيحة",
                                uid, chat_id, key, iv
                            )

                # ═══════════════════════════════════════════════
                # /add <uid>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith("/add ") and is_admin_uid(uid):
                    parts = inPuTMsG.strip().split()
                    if len(parts) >= 2 and parts[1].isdigit():
                        try:
                            ok, msg = await send_friend_request(parts[1], ToKen, region)
                            reply = f"[B][C]{get_random_color()} {msg}"
                        except Exception as e:
                            reply = f"[B][C][FF0000]خطأ: {e}"
                    else:
                        reply = "[B][C][FF0000]الاستخدام: /add <uid>"
                    P = await SEndMsG(XX, reply, uid, chat_id, key, iv)
                    await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)

                # ═══════════════════════════════════════════════
                # /remove <uid>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith("/remove ") and is_admin_uid(uid):
                    parts = inPuTMsG.strip().split()
                    if len(parts) >= 2 and parts[1].isdigit():
                        try:
                            ok, msg = await remove_friend(parts[1], ToKen, region)
                            reply = f"[B][C]{get_random_color()} {msg}"
                        except Exception as e:
                            reply = f"[B][C][FF0000]خطأ: {e}"
                    else:
                        reply = "[B][C][FF0000]الاستخدام: /remove <uid>"
                    P = await SEndMsG(XX, reply, uid, chat_id, key, iv)
                    await SEndPacKeT(whisper_writer, online_writer, 'ChaT', P)

                # ═══════════════════════════════════════════════
                # /hi  /mimic_on  /mimic_off
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip() == '/hi':
                    await equip_hi_emote(uid, chat_id, XX, key, iv, region)
                elif inPuTMsG.strip() == '/mimic_on':
                    emote_hijack = True
                    await safe_send_message(
                        XX, "[B][C][FF0000]The Mimic Is Now On",
                        uid, chat_id, key, iv
                    )
                elif inPuTMsG.strip() == '/mimic_off':
                    emote_hijack = False
                    await safe_send_message(
                        XX, "[B][C][FF0000]The Mimic Is Now OFF",
                        uid, chat_id, key, iv
                    )

                # ═══════════════════════════════════════════════
                # /ice <uid|me>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/ice '):
                    parts = inPuTMsG.strip().split()
                    if len(parts) >= 2:
                        tgt = parts[1] if parts[1].lower() not in ('me', 'self') else str(uid)
                        if freeze_task and not freeze_task.done():
                            freeze_running = False
                            freeze_task.cancel()
                            await asyncio.sleep(0.3)
                        freeze_running = True
                        freeze_task = asyncio.create_task(
                            freeze_emote_spam(tgt, key, iv, region, XX, chat_id, uid)
                        )
                        await safe_send_message(
                            XX,
                            f"[B][C][FFFFFF]❄️ {tgt} بدأ التجميد على",
                            uid, chat_id, key, iv
                        )

                # ═══════════════════════════════════════════════
                # /room <uid> <room_id>
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().startswith('/room '):
                    parts = inPuTMsG.strip().split()
                    if len(parts) >= 3:
                        tgt, rid = parts[1], parts[2]
                        try:
                            for i in range(3000):
                                spam_p = await Room_Spam(tgt, rid, "SHAKIB-Tᴄᴩ", key, iv)
                                await SEndPacKeT(whisper_writer, online_writer, 'OnLine', spam_p)
                                if (i + 1) % 50 == 0:
                                    print(f"تقدم سبام الروم: {i+1}/3000")
                                await asyncio.sleep(0.05)
                            await safe_send_message(
                                XX,
                                "[B][C][FFFFFF]✅ اكتمل سبام الروم",
                                uid, chat_id, key, iv
                            )
                        except Exception as e:
                            print(f"Room spam error: {e}")

                # ═══════════════════════════════════════════════
                # Numeric emote
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().isdigit() or (
                    inPuTMsG.strip().count('*') == 1 and
                    all(p.isdigit() for p in inPuTMsG.strip().split('*'))
                ):
                    number_part = inPuTMsG.strip()
                    emote_id = None
                    times = 1
                    if '*' in number_part:
                        parts = number_part.split('*')
                        number = parts[0]
                        times = min(int(parts[1]), 100)
                    else:
                        number = number_part
                    if number in NUMBER_EMOTES:
                        emote_id = NUMBER_EMOTES[number]
                    elif number.isdigit() and 900_000_000 <= int(number) <= 999_999_999:
                        emote_id = int(number)
                    if emote_id:
                        try:
                            if is_admin_uid(uid):
                                honorific = admin_honorific(uid)
                                numeric_reply = f"[B][C][00FF00]✅ Sᴀᴋᴄᴇꜱꜱᴇꜰᴜʟɪ Pᴀᴛʜᴀɴᴏ Hᴏʏᴇᴄʜᴇ {honorific}!"
                            else:
                                NORMAL_NUMERIC_REPLIES = [
                                    "[B][C][FAFAFA]Fʜᴀᴀᴀᴀᴀᴀ!! 😎",
                                    "[B][C][00FFFF]Eᴍᴏᴛᴇ Pᴀᴛʜᴀɴᴏ Hᴏʟᴏ! ✅",
                                    "[B][C][FFD700]Nɪᴄᴇ Oɴᴇ! Eᴍᴏᴛᴇ Rᴇᴀᴅʏ! 🔥",
                                    "[B][C][FF69B4]Eɪ Nᴀᴏ, Eᴍᴏᴛᴇ Cʜᴀʟᴇ Gᴇʟᴏ! 🎭",
                                    "[B][C][ADFF2F]Dᴏɴᴇ! Eɴᴊᴏʏ Tᴏᴍᴀʀ Eᴍᴏᴛᴇ! 😄",
                                ]
                                numeric_reply = random.choice(NORMAL_NUMERIC_REPLIES)
                            await safe_send_message(
                                XX,
                                numeric_reply,
                                uid, chat_id, key, iv
                            )
                            for _ in range(times):
                                H = await Emote_k(int(uid), int(emote_id), key, iv, region)
                                await SEndPacKeT(whisper_writer, online_writer, 'OnLine', H)
                                await asyncio.sleep(0.05)
                            print(f"✅ Number emote: {number} → {emote_id} x{times}")
                        except Exception as e:
                            print(f"Number emote error: {e}")

                # ═══════════════════════════════════════════════
                # Name emote
                # ═══════════════════════════════════════════════
                elif inPuTMsG.strip().lower() in NAME_TO_EMOTE_ID:
                    try:
                        emote_id = NAME_TO_EMOTE_ID[inPuTMsG.strip().lower()]
                        H = await Emote_k(int(uid), int(emote_id), key, iv, region)
                        await SEndPacKeT(whisper_writer, online_writer, 'OnLine', H)
                        print(f"✅ Name emote: {inPuTMsG.strip()} → {emote_id}")
                    except Exception as e:
                        print(f"Name emote error: {e}")

                else:
                    if inPuTMsG.strip().startswith('/') and len(inPuTMsG.strip()) > 2:
                        pass

            if chat_ka_task:
                chat_ka_task.cancel()
            writer.close()
            await writer.wait_closed()
            whisper_writer = None
        except Exception as e:
            print(f"Chat error: {ip}:{port} - {e}")
            if chat_ka_task:
                chat_ka_task.cancel()
            whisper_writer = None
        await asyncio.sleep(reconnect_delay)


# ═══════════════════════════════════════════════════════════════
# 9bot_core.py — Legacy Squad/Chat Packets
# ═══════════════════════════════════════════════════════════════

async def OpEnSq(K, V, region):
    fields = {
        1: 1,
        2: {
            2: "\u0001", 3: 1, 4: 1, 5: "en",
            9: 1, 11: 1, 13: 1,
            14: {2: 5756, 6: 11, 8: "1.111.5", 9: 2, 10: 4}
        }
    }
    if region.lower() == "ind":
        packet = '0514'
    elif region.lower() == "bd":
        packet = "0519"
    else:
        packet = "0515"
    return await GeneRaTePk((await CrEaTe_ProTo(fields)).hex(), packet, K, V)


async def cHSq(Nu, Uid, K, V, region):
    fields = {
        1: 17,
        2: {1: int(Uid), 2: 1, 3: int(Nu - 1), 4: 62, 5: "\u001a", 8: 5, 13: 329}
    }
    if region.lower() == "ind":
        packet = '0514'
    elif region.lower() == "bd":
        packet = "0519"
    else:
        packet = "0515"
    return await GeneRaTePk((await CrEaTe_ProTo(fields)).hex(), packet, K, V)


async def SEnd_InV(Nu, Uid, K, V, region):
    fields = {1: 2, 2: {1: int(Uid), 2: region, 4: int(Nu)}}
    if region.lower() == "ind":
        packet = '0514'
    elif region.lower() == "bd":
        packet = "0519"
    else:
        packet = "0515"
    return await GeneRaTePk((await CrEaTe_ProTo(fields)).hex(), packet, K, V)


async def GenJoinSquadsPacket(code, K, V):
    fields = {}
    fields[1] = 4
    fields[2] = {}
    fields[2][4] = bytes.fromhex("01090a0b121920")
    fields[2][5] = str(code)
    fields[2][6] = 6
    fields[2][8] = 1
    fields[2][9] = {}
    fields[2][9][2] = 800
    fields[2][9][6] = 11
    fields[2][9][8] = "1.111.1"
    fields[2][9][9] = 5
    fields[2][9][10] = 1
    return await GeneRaTePk((await CrEaTe_ProTo(fields)).hex(), '0515', K, V)


async def xSEndMsg(Msg, Tp, Tp2, id, K, V):
    feilds = {
        1: id, 2: Tp2, 3: Tp, 4: Msg, 5: 1735129800, 7: 2,
        9: {
            1: "[FFFFFF]SHAKIB-Tᴄᴩ", 2: int(await xBunnEr()), 3: 901048020, 4: 330,
            5: 1001000001, 8: "SHAKIB-Tᴄᴩ - C4", 10: 1, 11: 1, 13: {1: 2},
            14: {
                1: 12484827014, 2: 8,
                3: "\u0010\u0015\b\n\u000b\u0013\f\u000f\u0011\u0004\u0007\u0002\u0003\r\u000e\u0012\u0001\u0005\u0006"
            },
            12: 0
        },
        10: "en", 13: {3: 1}
    }
    Pk = (await CrEaTe_ProTo(feilds)).hex()
    Pk = "080112" + await EnC_Uid(len(Pk) // 2, Tp='Uid') + Pk
    return await GeneRaTePk(Pk, '1201', K, V)


async def xSEndMsgsQ(Msg, id, K, V, region="BD"):
    avatar = await xBunnEr()

    fields = {
        1: id,
        2: id,
        4: Msg,
        5: 1756580149,
        8: 904990072,
        9: {
            1: "[FFFFFF]SHAKIB-Tᴄᴩ",
            2: avatar,
            3: 2,
            4: 329,
            5: 1001000001,
            6: 66,
            7: 66,
            8: "SHAKIB-Tᴄᴩ - C4",
            9: 66,
            10: 66,
            11: 66,
            12: 66,
            13: {1: 68, 2: 67},
            14: {
                1: 1158053040,
                2: 8,
                3: b"\x10\x15\x08\x0A\x0B\x15\x0C\x0F\x11\x04\x07\x02\x03\x0D\x0E\x12\x01\x05\x06"
            }
        },
        10: "en",
        13: {66: 66, 66: 66},
        14: {
            11: {
                1: 3, 2: 7, 3: 170, 4: 999, 5: 1,
                6: region, 7: 2, 8: 2, 9: 2
            }
        }
    }

    Pk = (await CrEaTe_ProTo(fields)).hex()
    Pk = "080112" + await EnC_Uid(len(Pk) // 2, Tp='Uid') + Pk
    return await GeneRaTePk(Pk, '1201', K, V)


# ═══════════════════════════════════════════════════════════════
# END OF bot_core.py — SHAKIB-Tᴄᴩ
# © 2025 SHAKIB-Tᴄᴩ — All rights reserved
# ═══════════════════════════════════════════════════════════════

# ═══════════════════════════════════════════════════════════════
#   ★ الرئيسي (تسجيل الدخول والتشغيل) ★
# ═══════════════════════════════════════════════════════════════

# Login credentials are stored separately in uid-pass-svr.json
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uid-pass-svr.json")


def load_login_config():
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as config_file:
            config = json.load(config_file)
    except FileNotFoundError:
        raise RuntimeError("uid-pass-svr.json file not found.")
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid JSON in uid-pass-svr.json: {exc}")

    uid = str(config.get("uid", "")).strip()
    password = str(config.get("pass", "")).strip()
    region_value = str(config.get("region", "")).strip()

    if not uid or not password or not region_value:
        raise RuntimeError("uid-pass-svr.json must contain non-empty uid, pass and region fields.")

    return uid, password, region_value


def log(level, message):
    icons = {
        "INFO":  ("\033[1;36m", "ℹ"),
        "OK":    ("\033[1;32m", "✔"),
        "WAIT":  ("\033[1;33m", "⏳"),
        "WARN":  ("\033[1;33m", "⚠"),
        "ERROR": ("\033[1;31m", "✘"),
        "BOT":   ("\033[1;35m", "★"),
    }
    color, icon = icons.get(level, ("\033[1;37m", "•"))
    reset = "\033[0m"
    ts = time.strftime("%H:%M:%S")
    print(f"\033[1;90m[{ts}]{reset} {color}{icon} {level:<5}{reset} │ {message}")


def print_banner():
    """Display SHAKIB TCP in large letters with brief information below."""
    os.system("clear")
    print()
    print(render("SHAKIB", colors=["red", "white"], align="center"))
    print(render("TCP", colors=["yellow", "white"], align="center"))
    print()
    print(f"\033[1;35m{'═' * 60}\033[0m")
    print(f"\033[1;33m{'TCP BOT  •  PREMIUM'.center(60)}\033[0m")
    print(f"\033[1;35m{'═' * 60}\033[0m")
    print(f"\033[1;37m{'EVO  •  TEAM  •  MATCH  •  ONLINE'.center(60)}\033[0m")
    print(f"\033[1;35m{'═' * 60}\033[0m")
    print(f"\033[1;36m{'© SHAKIB PREMIUM'.center(60)}\033[0m")
    print(f"\033[1;35m{'═' * 60}\033[0m")
    print()


def print_box(title, lines, color="\033[1;35m"):
    width = 58
    reset = "\033[0m"
    print(f"\n{color}┌{'─' * width}┐{reset}")
    print(f"{color}│{reset} {title.center(width - 1)}{color}│{reset}")
    print(f"{color}├{'─' * width}┤{reset}")
    for line in lines:
        print(f"{color}│{reset} {line:<{width - 1}}{color}│{reset}")
    print(f"{color}└{'─' * width}┘{reset}")


def print_line(title, value, icon="➤"):
    print(f"  {icon} \033[1;36m{title:<14}\033[0m : \033[1;33m{value}\033[0m")


async def MaiiiinE():
    global bot_uid, ToKen, region

    print_banner()
    try:
        Uid, Pw, REGION_PREF = load_login_config()
    except RuntimeError as e:
        log("ERROR", str(e))
        return

    log("INFO", "Login process is starting...")
    log("INFO", f"Target region: {REGION_PREF}")

    try:
        result = await login_engine.do_login(Uid, Pw, REGION_PREF)
    except Exception as e:
        log("ERROR", f"Login error: {e}")
        return

    if not result:
        log("ERROR", "Login failed.")
        await asyncio.sleep(10)
        return

    bot_uid = result["bot_uid"]
    ToKen = result["token"]
    region = result["region"]

    key         = result["key"]
    iv          = result["iv"]
    timestamp   = result["timestamp"]
    online_ip   = result["online_ip"]
    online_port = result["online_port"]
    chat_ip     = result["chat_ip"]
    chat_port   = result["chat_port"]
    acc_name    = result["account_name"]
    clan_id     = result.get("clan_id")
    clan_data   = result.get("clan_data")

    os.system("clear")

    RESET  = "\033[0m"
    CYAN   = "\033[1;36m"
    GREEN  = "\033[1;32m"
    PURPLE = "\033[1;35m"

    # ── Display only your name in large letters ──
    print()
    print(render("SHAKIB", colors=["red", "white"], align="center"))
    print(render("TCP", colors=["yellow", "white"], align="center"))
    print()
    print(f"{PURPLE}{'═' * 60}{RESET}")
    print(f"\033[1;33m{'BOT ONLINE'.center(60)}\033[0m")
    print(f"{PURPLE}{'═' * 60}{RESET}")
    print()

    print_box("ACCOUNT INFORMATION", [
        f"UID          : {result['bot_uid']}",
        f"NAME         : {acc_name}",
        f"REGION       : {result['region']}",
        f"CLAN ID      : {clan_id or 'None'}",
        f"CHAT SERVER  : {chat_ip}:{chat_port}",
        f"GAME SERVER  : {online_ip}:{online_port}",
    ], GREEN)

    print_box("BOT STATUS", [
        "LOGIN SUCCESSFUL",
        "AUTHENTICATION READY",
        "TCP CONNECTION INITIALIZING",
    ], PURPLE)

    log("INFO", "Generating authentication token...")

    ChatAutH = create_auth_token_chat(
        int(result["bot_uid"]), result["token"],
        int(timestamp), key, iv, region=result["region"]
    )
    OnlineAutH, _ = build_ob55_online_auth(
        int(result["bot_uid"]), result["token"],
        int(timestamp), key, iv, region=result["region"]
    )

    log("OK", "Authentication token ready.")
    log("WAIT", "Connecting to chat server...")

    ready_event = asyncio.Event()
    t1 = asyncio.create_task(
        TcPChaT(
            chat_ip, chat_port, ChatAutH, key, iv,
            ready_event, result["region"],
            clan_id=clan_id,
            clan_data=clan_data,
        )
    )

    await ready_event.wait()
    log("OK", "Chat server connected successfully.")
    await asyncio.sleep(1)

    log("WAIT", "Connecting to online server...")
    t2 = asyncio.create_task(
        TcPOnLine(online_ip, online_port, key, iv, OnlineAutH)
    )

    print()
    print(f"{PURPLE}{'═' * 60}{RESET}")
    print(render("SHAKIB", colors=["red", "white"], align="center"))
    print(render("TCP", colors=["yellow", "white"], align="center"))
    print(f"{PURPLE}{'═' * 60}{RESET}")
    print_line("Owner",   "SHAKIB")
    print_line("Region",  result['region'])
    print_line("Bot UID", result['bot_uid'])
    print_line("Name",    acc_name)
    print_line("Clan",    str(clan_id) if clan_id else "None")
    print_line("Status",  "\033[1;32m● RUNNING\033[0m")
    print(f"{PURPLE}{'═' * 60}{RESET}")
    print()

    await asyncio.gather(t1, t2)


async def StarTinG():
    attempt = 0
    while True:
        attempt += 1
        try:
            log("BOT", f"Starting session #{attempt}")
            await asyncio.wait_for(MaiiiinE(), timeout=7 * 60 * 60)
        except asyncio.TimeoutError:
            log("WARN", "Session ended. Restarting...")
            await asyncio.sleep(3)
        except KeyboardInterrupt:
            log("WARN", "Bot has been stopped.")
            sys.exit(0)
        except Exception as e:
            log("ERROR", f"Error: {e}")
            await asyncio.sleep(5)


if __name__ == '__main__':
    try:
        asyncio.run(StarTinG())
    except KeyboardInterrupt:
        print("\nBot has been stopped.")