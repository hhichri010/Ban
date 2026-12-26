# -*- coding: utf-8 -*-
"""
RAYHAN TCP BOT - Music / Mic (voice) system
=========================================
Self-contained module. It does not touch any other bot feature.

Commands (hooked into the chat handler in RAYHAN_bot.py):
    /play <song name or YouTube link>   search, download and play in the squad voice
    /stop                               stop the music
    /say <text>                         the bot speaks the text in voice (TTS)
    /music                              music help + status

Needs: yt-dlp, ffmpeg (system), edge-tts (optional, only for /say).
"""

import asyncio
import glob
import os
import random
import re
import shutil
import struct
import sys
import tempfile
import time
import json
from collections import deque
from typing import Dict, List, Optional

try:
    import edge_tts
except ImportError:  # /say will tell the user to install it
    edge_tts = None

BOT_NAME = "BanShield"
WELCOME_FILE = "RAYHAN_welcome.mp3"   # put next to this script; played on the mic after joining a squad
WELCOME_DELAY = 3.0                 # seconds after joining before the welcome sound plays
WELCOME_REPEAT_GAP = 60
AMBIENT_FILE = "RAYHAN.mp3"          # /play 2 loops this file
FADE_SECONDS = 2.5                 # /play 2: fade out before the welcome, fade in after
DUCK_LEVEL = 0.25                  # music level while welcome / say is speaking            # same squad again within this many seconds -> no second welcome

# Safety limits
MAX_TRACK_SECONDS = 20 * 60      # refuse tracks longer than 20 minutes
IDLE_DISCONNECT_SECONDS = 300    # leave the voice channel after 5 idle minutes
DOWNLOAD_TIMEOUT_SECONDS = 240
TTS_MAX_CHARS = 400

# ═══════════════════════════════════════════════════════════════
# Voice protocol constants / packet builders
# ═══════════════════════════════════════════════════════════════
APP_ID = "FFD58FB4F76F648C2A5E21EBCFA3AAE81B4C9B7D97"
VOICE_DISPATCHERS = [("148.222.67.12", 6674), ("148.222.82.60", 6674)]
VOICE_UUID = "549d9699-0c7f-4b19-89c5-4f5b56ea9708"
UDP_TOKEN = 0x6050BE7E
UDP_HELLO_K = bytes.fromhex("e4060000")
UDP_SILENCE = b"\x48"


def _log(msg: str):
    print(f"[RAYHAN MUSIC] {msg}")


def _err(msg: str):
    print(f"❌ [RAYHAN MUSIC] {msg}")


def _voice_device_id(region: str = "BD") -> str:
    reg = str(region or "BD").upper()
    return f"{APP_ID}{reg}"


def _vi(n: int) -> bytes:
    o = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        o.append(b | (0x80 if n else 0))
        if not n:
            return bytes(o)


def _vs(f: int, v) -> bytes:
    b = v.encode() if isinstance(v, str) else v
    return _vi((f << 3) | 2) + _vi(len(b)) + b


def _vn(f: int, v: int) -> bytes:
    return _vi(f << 3) + _vi(int(v))


def _voice_inner(cmd_type: int, device_id: str) -> bytes:
    return (
        _vn(1, cmd_type) + _vn(2, 11) + _vn(3, 1) + _vs(4, "samsung") + _vs(5, "14")
        + _vn(6, 562135118) + _vs(7, "armeabi-v7a") + _vs(8, "") + _vs(9, VOICE_UUID)
        + _vs(10, device_id[:42]) + _vs(11, "voice") + _vs(12, "SM-E135F")
        + _vn(13, 1) + _vs(14, "exynos850")
    )


def built_voice_server_packet(chat_id: str, region: str = "BD") -> bytes:
    device_id = _voice_device_id(region)
    inner = _voice_inner(17, device_id)
    body = _vs(1, f"{device_id}_{chat_id}") + _vs(2, inner) + _vn(3, 2) + _vs(4, "ie")
    return struct.pack(">I", len(body)) + body


def built_voice_auth_packet(chat_id: str, uid: int, region: str = "BD") -> bytes:
    device_id = _voice_device_id(region)
    inner = _voice_inner(7, device_id)
    body = (
        _vs(1, inner) + _vs(2, f"{device_id}_{chat_id}") + _vn(4, 5) + _vn(5, 1) + _vn(6, 1104)
        + _vn(7, 0) + _vn(8, 0) + _vn(10, 1) + _vs(11, str(uid)) + _vn(12, 0) + _vn(14, 0) + _vn(16, 1)
    )
    return struct.pack(">I", len(body)) + body


def built_voice_ping_packet(session: int, region: str = "BD") -> bytes:
    device_id = _voice_device_id(region)
    inner = _voice_inner(9, device_id)
    body = _vs(1, inner) + _vn(2, int(session))
    return struct.pack(">I", len(body)) + body


def built_voice_bin_packet(session: int, uid: int, chat_id: str, server_ip: str, port: int,
                           stamp: int, region: str = "BD") -> bytes:
    device_id = _voice_device_id(region)
    s16 = lambda x: (lambda b: struct.pack(">H", len(b)) + b)(x.encode() if isinstance(x, str) else x)
    body = (
        bytes.fromhex("feffff7f04b50001")
        + s16(VOICE_UUID)
        + s16(device_id[:42])
        + s16(device_id[42:] + "_" + str(chat_id))
        + s16(str(uid))
        + b"\x00\x00\x00\x00"
        + struct.pack(">H", int(session))
        + s16("0.0.0.0")
        + s16(server_ip)
        + b"\x00\x00"
        + struct.pack(">H", int(port))
        + struct.pack(">I", stamp & 0xFFFFFFFF)
        + b"\x00\x00\x00\x00"
    )
    return struct.pack(">I", len(body)) + body


def built_voice_type30_packet(session: int, chat_id: str, value: int = 1073121296,
                              region: str = "BD") -> bytes:
    device_id = _voice_device_id(region)
    inner = _voice_inner(0x1E, device_id)
    body = _vs(1, inner) + _vn(2, int(session)) + _vs(3, f"{device_id}_{chat_id}") + _vn(4, int(value))
    return struct.pack(">I", len(body)) + body


def built_voice_join_batch(session: int, uid: int, chat_id: str, region: str = "BD") -> bytes:
    device_id = _voice_device_id(region)
    frame = lambda b: struct.pack(">I", len(b)) + b
    session = int(session)
    pkt_a = frame(_vs(1, _voice_inner(0x18, device_id)) + _vn(2, session) + _vs(3, str(uid)) + _vn(4, 0) + _vn(5, 0))
    pkt_b = frame(_vs(1, _voice_inner(0x18, device_id)) + _vn(2, session) + _vs(3, str(uid)) + _vn(4, 1) + _vn(5, 0))
    pkt_c = frame(
        _vs(1, _voice_inner(0x23, device_id)) + _vn(2, session) + _vs(3, f"{device_id}_{chat_id}")
        + _vn(4, 0) + _vn(5, 2 ** 64 - 1) + _vn(6, 1)
    )
    return pkt_a + pkt_b + pkt_c


def built_voice_all_packet(session: int, chat_id: str, region: str = "BD") -> bytes:
    device_id = _voice_device_id(region)
    body = _vs(1, _voice_inner(0x37, device_id)) + _vn(2, int(session)) + _vs(3, f"{device_id}_{chat_id}") + _vs(4, "all")
    return struct.pack(">I", len(body)) + body


def built_udp_hello(session: int, token: int = UDP_TOKEN) -> bytes:
    return bytes([0x71, 0, 0, 0]) + UDP_HELLO_K + struct.pack(">II", token, int(session))


def built_udp_audio(seq: int, ts: int, session: int, opus_frame: bytes, ssrc: int) -> bytes:
    return b"\x41\x6f" + struct.pack(">HIII", seq & 0xFFFF, ts & 0xFFFFFFFF, ssrc & 0xFFFFFFFF, int(session)) + opus_frame


# ═══════════════════════════════════════════════════════════════
# Audio helpers
# ═══════════════════════════════════════════════════════════════
FRAME_SEC = 0.02
HEAD_SECONDS = 6.0        # first chunk is encoded fast so playback (and pause/volume) react quickly
SILENCE_TAIL_MS = 400     # real encoded silence after audio ends / is cut -> no buzzing sound


def _parse_ogg_opus(data: bytes) -> List[bytes]:
    pk, cur, p = [], b"", 0
    while p + 27 <= len(data) and data[p:p + 4] == b"OggS":
        n = data[p + 26]
        seg = data[p + 27:p + 27 + n]
        q = p + 27 + n
        for l in seg:
            cur += data[q:q + l]
            q += l
            if l < 255:
                pk.append(cur)
                cur = b""
        p = q
    return pk[2:]


async def _ffmpeg_opus(pre_args: List[str], out_args: List[str], bitrate: str = "24k") -> List[bytes]:
    ff = _ffmpeg_exe()
    if not ff:
        _err("[AUDIO] ffmpeg not found (pip install imageio-ffmpeg)")
        return []
    try:
        proc = await asyncio.create_subprocess_exec(
            ff, "-loglevel", "error", *pre_args, "-vn", "-ac", "1", "-ar", "48000", *out_args,
            "-c:a", "libopus", "-application", "voip", "-frame_duration", "20",
            "-b:a", bitrate, "-cutoff", "8000", "-f", "ogg", "pipe:1",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
    except FileNotFoundError:
        _err("[AUDIO] ffmpeg is not installed")
        return []
    data, err = await proc.communicate()
    if proc.returncode != 0 or not data:
        _err(f"[AUDIO] ffmpeg failed: {err.decode(errors='ignore')[:200]}")
        return []
    return _parse_ogg_opus(data)


async def opus_frames_from_file(path: str, bitrate: str = "24k", start: float = 0.0,
                                duration: Optional[float] = None, volume: float = 1.0,
                                fade_in: float = 0.0) -> List[bytes]:
    """Convert (a part of) an audio file into 20 ms Opus frames using ffmpeg."""
    if not path or not os.path.exists(path):
        return []
    pre = (["-ss", f"{start:.3f}"] if start > 0 else []) + ["-i", path]
    out: List[str] = []
    if duration:
        out += ["-t", f"{duration:.3f}"]
    filters = []
    if abs(volume - 1.0) > 0.001:
        filters.append(f"volume={max(0.0, volume):.3f}")
    if fade_in > 0:
        filters.append(f"afade=t=in:st=0:d={fade_in:.3f}")
    if filters:
        out += ["-af", ",".join(filters)]
    return await _ffmpeg_opus(pre, out, bitrate)


async def opus_silence_frames(ms: int = SILENCE_TAIL_MS) -> List[bytes]:
    """Properly encoded silence (not DTX). Sent after music so the game's decoder settles to silence."""
    return await _ffmpeg_opus(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono"],
                              ["-t", f"{ms / 1000:.3f}"])


def _clean_track_title(raw: str, max_len: int = 26) -> str:
    """Shorten YouTube titles cleanly for the narrow in-game chat box."""
    s = str(raw or "Unknown").strip()
    s = re.sub(r'["\'`]+', "", s)
    s = re.sub(r'\([^)]*(?:official|lyric|audio|video|hd|4k|8k|full\s*song|slowed|reverb|status)[^)]*\)', '', s, flags=re.I)
    s = re.sub(r'\[[^\]]*(?:official|lyric|audio|video|hd|4k|8k|full\s*song)[^\]]*\]', '', s, flags=re.I)
    if "|" in s:
        parts = [p.strip() for p in s.split("|") if p.strip()]
        ascii_parts = [p for p in parts if any("a" <= c.lower() <= "z" for c in p)]
        s = ascii_parts[0] if ascii_parts else parts[0]
    s = re.sub(r'\s+', ' ', s).strip(" -|/,.")
    if len(s) > max_len:
        cut = s[:max_len].rstrip(" -|/,(")
        if " " in cut and len(cut) > 12:
            cut = cut.rsplit(" ", 1)[0]
        s = cut.rstrip(" -|/,(")
    # '[' would be read by the game as a colour tag, so make sure none is left
    s = s.replace("[", "(").replace("]", ")")
    return s or "Track"


def _has_bangla(text: str) -> bool:
    return any("\u0980" <= ch <= "\u09FF" for ch in text)


_LAST_TTS_ERR: str = ""


def _has_arabic(text: str) -> bool:
    return any("\u0600" <= ch <= "\u06ff" or "\u0750" <= ch <= "\u077f" for ch in (text or ""))


async def generate_tts_audio(text: str) -> Optional[str]:
    """Generate a TTS mp3 with edge-tts (Arabic, Bangla, English). Returns file path or None."""
    global _LAST_TTS_ERR
    _LAST_TTS_ERR = ""
    if edge_tts is None:
        _LAST_TTS_ERR = "edge-tts not installed"
        _err("[TTS] edge-tts is not installed")
        return None
    text = (text or "").strip()
    if not text:
        _LAST_TTS_ERR = "empty text"
        return None
    if _has_arabic(text):
        voices = ["ar-TN-ReemNeural", "ar-SA-HamedNeural"]
    elif _has_bangla(text):
        voices = ["bn-BD-NabanitaNeural"]
    else:
        voices = ["en-US-ChristopherNeural"]

    for voice in voices:
        fd, tmp_mp3 = tempfile.mkstemp(suffix=".mp3", prefix="RAYHAN_tts_")
        os.close(fd)
        try:
            communicate = edge_tts.Communicate(text[:TTS_MAX_CHARS], voice, rate="-5%", pitch="+0Hz")
            await communicate.save(tmp_mp3)
            if os.path.exists(tmp_mp3) and os.path.getsize(tmp_mp3) > 500:
                _LAST_TTS_ERR = ""
                return tmp_mp3
            _LAST_TTS_ERR = f"{voice}: empty audio"
        except Exception as e:
            _LAST_TTS_ERR = str(e)[:60]
            _err(f"[TTS:{voice}] {e}")
        try:
            os.remove(tmp_mp3)
        except Exception:
            pass
    return None


def _ffmpeg_exe() -> Optional[str]:
    """System ffmpeg if present, otherwise the one bundled by `pip install imageio-ffmpeg`."""
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.exists(exe):
            return exe
    except Exception:
        pass
    return None


def _ytdlp_cmd() -> List[str]:
    exe = shutil.which("yt-dlp")
    if exe:
        return [exe]
    return [sys.executable, "-m", "yt_dlp"]


_HERE = os.path.dirname(os.path.abspath(__file__))
_COOKIE_NAMES = ("RAYHAN_cookies.txt", "cookies.txt", "youtube_cookies.txt")


def _cookies_file() -> Optional[str]:
    """Optional YouTube cookies (Netscape format). Fixes 'Sign in to confirm you're not a bot'.
    Put the file next to this script as RAYHAN_cookies.txt, or set env YT_COOKIES=/path/file."""
    env = os.environ.get("YT_COOKIES")
    if env and os.path.isfile(env):
        return env
    for name in _COOKIE_NAMES:
        for base in (_HERE, os.getcwd()):
            fp = os.path.join(base, name)
            if os.path.isfile(fp) and os.path.getsize(fp) > 50:
                return fp
    return None


def _remote_cfg() -> Optional[Dict]:
    """If set, YouTube search/download is done by the RAYHAN YT SERVER on another hosting.
    Set env RAYHAN_YT_API_URL + RAYHAN_YT_API_KEY, or create RAYHAN_yt_api.json: {"url": "http://IP:8080", "key": "..."}"""
    url = os.environ.get("RAYHAN_YT_API_URL", "").strip()
    key = os.environ.get("RAYHAN_YT_API_KEY", "").strip()
    if not url:
        fp = os.path.join(_HERE, "RAYHAN_yt_api.json")
        if os.path.isfile(fp):
            try:
                d = json.load(open(fp, encoding="utf-8"))
                url, key = str(d.get("url", "")).strip(), str(d.get("key", "")).strip()
            except Exception as e:
                _err(f"RAYHAN_yt_api.json unreadable: {e}")
    if not url or not key:
        return None
    return {"url": url.rstrip("/"), "key": key}


def _is_bot_block(text: str) -> bool:
    low = (text or "").lower()
    return "not a bot" in low or "sign in to confirm" in low or "cookies" in low and "sign in" in low


def _yt_attempts() -> List[List[str]]:
    """Extra yt-dlp args to try, in order, for YouTube downloads/searches."""
    attempts: List[List[str]] = []
    ck = _cookies_file()
    if ck:
        attempts.append(["--cookies", ck])
    # clients that usually work without login / without a PO token
    attempts.append(["--extractor-args", "youtube:player_client=android_vr,tv,web_safari"])
    attempts.append(["--extractor-args", "youtube:player_client=ios,mweb"])
    attempts.append([])  # plain default last
    return attempts


# ═══════════════════════════════════════════════════════════════
# UDP voice stream
# ═══════════════════════════════════════════════════════════════
class VoiceUDP:
    def __init__(self, ip: str, port: int, session: int, idle_silence: bool = True):
        self.ip, self.port, self.session = ip, int(port), int(session)
        self.idle_silence = idle_silence
        self.ssrc = random.getrandbits(32)
        self.start_ts = random.randint(0x10000000, 0x3FFFFFFF)
        self.ts = self.start_ts
        self.seq = random.getrandbits(16)
        self.transport = None
        self.task = None
        self.hello_ev = asyncio.Event()
        self.rx_count = 0
        self.queue = deque()
        self.popped = 0
        self.stats: Dict[int, list] = {}
        self.is_running = False

    def _rx(self, data: bytes):
        self.rx_count += 1
        if data[:1] == b"\x71":
            self.hello_ev.set()
            return
        if len(data) >= 16 and data[0] == 0x41:
            ssrc, sess = struct.unpack(">II", data[8:16])
            if ssrc == self.ssrc or sess == self.session:
                return
            payload = data[16:]
            st = self.stats.setdefault(sess, [0, 0])
            st[0] += 1
            if len(payload) > 1:
                st[1] += 1

    async def hello(self, tries: int = 3, wait: float = 1.0) -> bool:
        outer = self

        class _Proto(asyncio.DatagramProtocol):
            def datagram_received(self, data, addr):
                outer._rx(data)

        loop = asyncio.get_running_loop()
        self.transport, _ = await loop.create_datagram_endpoint(_Proto, remote_addr=(self.ip, self.port))
        for _ in range(tries):
            self.transport.sendto(built_udp_hello(self.session))
            try:
                await asyncio.wait_for(self.hello_ev.wait(), wait)
                return True
            except asyncio.TimeoutError:
                pass
        _log("UDP hello echo timeout (UDP may still work)")
        return False

    def start_stream(self):
        if self.task is None:
            self.is_running = True
            self.task = asyncio.create_task(self._run())

    async def _run(self):
        nxt = time.monotonic()
        try:
            while self.is_running:
                if self.queue:
                    frame = self.queue.popleft()
                    self.popped += 1
                else:
                    frame = UDP_SILENCE if self.idle_silence else None
                if frame is not None and self.transport is not None:
                    self.transport.sendto(built_udp_audio(self.seq, self.ts, self.session, frame, self.ssrc))
                    self.seq = (self.seq + 1) & 0xFFFF
                self.ts = (self.ts + 960) & 0xFFFFFFFF
                nxt += 0.02
                d = nxt - time.monotonic()
                if d > 0:
                    await asyncio.sleep(d)
                else:
                    nxt = time.monotonic()
        except asyncio.CancelledError:
            pass
        finally:
            self.is_running = False

    def stop_audio(self):
        self.queue.clear()

    async def stop(self):
        self.is_running = False
        self.queue.clear()
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except BaseException:
                pass
            self.task = None
        if self.transport:
            self.transport.close()
            self.transport = None


# ═══════════════════════════════════════════════════════════════
# Voice dispatcher lookup
# ═══════════════════════════════════════════════════════════════
def _read_varint(d: bytes, p: int):
    r = s = 0
    while p < len(d):
        b = d[p]
        p += 1
        r |= (b & 0x7F) << s
        if not (b & 0x80):
            return r, p
        s += 7
    raise ValueError("truncated varint")


def _decode_simple(body: bytes) -> Dict:
    out, p = {}, 0
    while p < len(body):
        t, p = _read_varint(body, p)
        fn, wt = t >> 3, t & 7
        if wt == 0:
            v, p = _read_varint(body, p)
        elif wt == 2:
            l, p = _read_varint(body, p)
            v = body[p:p + l]
            p += l
            try:
                x = v.decode()
                v = x if x.isprintable() else v
            except Exception:
                pass
        else:
            raise ValueError(f"unsupported wire type {wt}")
        out[fn] = v
    return out


async def send_voice_server(chat_id: str, region: str = "BD", timeout: float = 8.0) -> Optional[Dict]:
    pkt = built_voice_server_packet(chat_id, region)
    for host, port in VOICE_DISPATCHERS:
        writer = None
        try:
            _log(f"Connecting dispatcher {host}:{port} | room={region}_{chat_id}")
            reader, writer = await asyncio.wait_for(asyncio.open_connection(host, int(port)), timeout)
            writer.write(pkt[:4])
            await writer.drain()
            writer.write(pkt[4:])
            await writer.drain()
            hdr = await asyncio.wait_for(reader.readexactly(4), timeout)
            n = struct.unpack(">I", hdr)[0]
            if n == 0 or n > 65535:
                continue
            body = await asyncio.wait_for(reader.readexactly(n), timeout)
            res = _decode_simple(body)
            ip, prt = res.get(1), res.get(2)
            if isinstance(ip, str) and isinstance(prt, int):
                _log(f"Redirect -> {ip}:{prt}")
                return res
        except Exception as e:
            _log(f"Dispatcher {host}:{port} error: {e}")
        finally:
            if writer:
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass
    return None


def _decode_full(body: bytes) -> Dict:
    """Decoder used for the voice-session replies (nested messages allowed)."""
    out, p = {}, 0
    while p < len(body):
        t, p = _read_varint(body, p)
        fn, wt = t >> 3, t & 7
        if wt == 0:
            v, p = _read_varint(body, p)
        elif wt == 2:
            l, p = _read_varint(body, p)
            raw = body[p:p + l]
            p += l
            if not raw:
                v = ""
            else:
                try:
                    x = raw.decode()
                    if x.isprintable():
                        v = x
                    else:
                        raise ValueError
                except Exception:
                    try:
                        n = _decode_full(raw)
                        v = n if n else raw.hex()
                    except Exception:
                        v = raw.hex()
        else:
            raise ValueError(f"unsupported wire type {wt}")
        if fn in out:
            if not isinstance(out[fn], list):
                out[fn] = [out[fn]]
            out[fn].append(v)
        else:
            out[fn] = v
    return out


def _decode_bin(b: bytes) -> Dict:
    p = 8

    def s16():
        nonlocal p
        l = struct.unpack(">H", b[p:p + 2])[0]
        p += 2
        v = b[p:p + l].decode(errors="ignore")
        p += l
        return v

    d = {"type": "BIN", "uuid": s16(), "device42": s16(), "dev_chat": s16(), "uid": s16()}
    p += 4
    d["session"] = struct.unpack(">H", b[p:p + 2])[0]
    p += 2
    d["local_ip"] = s16()
    d["server_ip"] = s16()
    p += 2
    d["port"] = struct.unpack(">H", b[p:p + 2])[0]
    p += 2
    d["stamp"] = struct.unpack(">I", b[p:p + 4])[0]
    return d


STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "RAYHAN_music_state.json")

# delete downloads left behind by an earlier crash / restart (they fill the disk)
for _old in glob.glob(os.path.join(tempfile.gettempdir(), "RAYHAN_*")):
    shutil.rmtree(_old, ignore_errors=True) if os.path.isdir(_old) else os.remove(_old)


async def _duration(path: str) -> float:
    proc = await asyncio.create_subprocess_exec(
        _ffmpeg_exe(), "-hide_banner", "-i", path,
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
    _, err = await proc.communicate()
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err.decode(errors="ignore"))
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0.0


def _parse_mix(node, out: List[Dict]):
    if isinstance(node, dict):
        v = node.get("playlistPanelVideoRenderer")
        if v and v.get("videoId"):
            t = v.get("title") or {}
            title = t.get("simpleText") or "".join(r.get("text", "") for r in t.get("runs", []))
            secs = None
            try:
                secs = 0
                for x in v["lengthText"]["simpleText"].split(":"):
                    secs = secs * 60 + int(x)
            except Exception:
                secs = None
            out.append({"id": v["videoId"], "title": title or "Unknown", "duration": secs, "live": False,
                        "url": f"https://www.youtube.com/watch?v={v['videoId']}"})
        for x in node.values():
            _parse_mix(x, out)
    elif isinstance(node, list):
        for x in node:
            _parse_mix(x, out)


async def _youtube_mix(video_id: str) -> List[Dict]:
    import aiohttp
    body = {"context": {"client": {"clientName": "WEB", "clientVersion": "2.20250101.00.00", "hl": "en"}},
            "videoId": video_id, "playlistId": "RD" + video_id}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as ses:
            async with ses.post("https://www.youtube.com/youtubei/v1/next", json=body) as r:
                data = await r.json()
        out: List[Dict] = []
        _parse_mix(data, out)
        return out
    except Exception as e:
        _err(f"[MIX] {e}")
        return []


# ═══════════════════════════════════════════════════════════════
# Player (one voice session per bot)
# ═══════════════════════════════════════════════════════════════
def _m(*lines: str) -> str:
    """Format chat lines the same way the rest of RAYHAN bot does."""
    return "\n".join(f"[B][C]{ln}" for ln in lines)


def _normalize_room(chat_code, region: str) -> Optional[str]:
    if chat_code is None:
        return None
    s = str(chat_code).strip()
    if not s:
        return None
    for pfx in ("VN_", "BB_", "IDC1_", f"{str(region or 'BD').upper()}_"):
        if s.startswith(pfx):
            s = s[len(pfx):]
            break
    if s.isdigit() or "_" in s:
        return s
    return None


class MusicPlayer:
    def __init__(self):
        self.region = "BD"
        self.bot_uid: Optional[int] = None
        self.room_id: Optional[str] = None
        self.squad_id = None
        self.udp: Optional[VoiceUDP] = None
        self.voice_task: Optional[asyncio.Task] = None
        self._ready: Optional[asyncio.Event] = None
        self._lock: Optional[asyncio.Lock] = None
        self._tasks = set()
        self._cleanup_task: Optional[asyncio.Task] = None
        self._play_token = 0
        self._dl_proc = None
        self.now_playing: Optional[str] = None
        self.last_active = time.monotonic()
        self.volume = 100
        self.mode = "off"              # off | radio | loop
        self.paused = False
        self.current: Optional[Dict] = None
        self.queue_next: List[Dict] = []
        self.history: List[str] = []
        self.pos = 0.0
        self.track_path: Optional[str] = None
        self.overlay: Optional[tuple] = None      # (path, is_temp)
        self._next_file: Optional[tuple] = None   # (track id, path)
        self._prefetch: Optional[asyncio.Task] = None
        self._engine_task: Optional[asyncio.Task] = None
        self._gen = 0
        self._reply = None
        self._fade_in = False
        self._welcomed_squad = None
        self._welcomed_at = 0.0
        self.seed_title = ""
        self._load_state()

    # -- state --------------------------------------------------------
    def _get_lock(self) -> asyncio.Lock:
        if self._lock is None:
            self._lock = asyncio.Lock()
        return self._lock

    @property
    def voice_running(self) -> bool:
        return bool(self.udp and self.udp.is_running and self.voice_task and not self.voice_task.done())

    def set_squad(self, squad_id, chat_code, region, bot_uid):
        """Called by the bot whenever it learns about its current squad."""
        try:
            self.region = str(region or self.region or "BD").upper()
            if bot_uid:
                self.bot_uid = int(bot_uid)
            room = _normalize_room(chat_code, self.region)
            if not room:
                return
            changed = room != self.room_id
            self.room_id = room
            self.squad_id = squad_id
            if changed and self.voice_running:
                _log("Squad changed -> moving to the new voice room")
                self._gen += 1
                self._spawn(self.stop_voice())
            if changed:
                self._save_state()
            if self.mode != "off":
                self._start_engine()
        except Exception as e:
            _err(f"set_squad: {e}")

    def _spawn(self, coro):
        t = asyncio.create_task(coro)
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)
        return t

    # -- voice session ------------------------------------------------
    async def stop_voice(self):
        self.now_playing = None
        if self.udp is not None:
            try:
                await self.udp.stop()
            except Exception:
                pass
            self.udp = None
        if self.voice_task and not self.voice_task.done():
            self.voice_task.cancel()
            try:
                await asyncio.wait_for(asyncio.shield(self.voice_task), timeout=2.0)
            except BaseException:
                pass
        self.voice_task = None

    async def ensure_voice(self) -> bool:
        if self.voice_running:
            return True
        if not self.room_id or not self.bot_uid:
            return False
        async with self._get_lock():
            if self.voice_running:
                return True
            await self.stop_voice()
            res = await send_voice_server(self.room_id, self.region)
            if not res or not isinstance(res.get(1), str) or not isinstance(res.get(2), int):
                self.last_voice_error = "voice dispatcher failed"
                _err("Could not get the voice server")
                return False
            self.last_voice_error = ""
            self._ready = asyncio.Event()
            self.voice_task = asyncio.create_task(
                self._run_voice_session(res[1], res[2], self.room_id, self.bot_uid, self._ready)
            )
            try:
                await asyncio.wait_for(self._ready.wait(), 30)
            except asyncio.TimeoutError:
                pass
            return self.voice_running

    async def _run_voice_session(self, ip, port, chat_id, uid, ready: asyncio.Event, timeout: float = 8.0):
        region = self.region
        events: list = []
        writer = None
        pump_task = None
        ping_task = None
        udp = None

        async def rx(reader, t=None):
            t = t or timeout
            hdr = await asyncio.wait_for(reader.readexactly(4), t)
            n = struct.unpack(">I", hdr)[0]
            if n == 0 or n > 65535:
                raise ValueError(f"bad response length: {n}")
            body = await asyncio.wait_for(reader.readexactly(n), t)
            return _decode_bin(body) if body[:4] == b"\xfe\xff\xff\x7f" else _decode_full(body)

        async def rx_event(reader):
            hdr = await asyncio.wait_for(reader.readexactly(4), 180)
            n = struct.unpack(">I", hdr)[0]
            if n == 0 or n > 65535:
                raise ValueError(f"bad response length: {n}")
            body = await asyncio.wait_for(reader.readexactly(n), timeout)
            return _decode_bin(body) if body[:4] == b"\xfe\xff\xff\x7f" else _decode_full(body)

        async def tx(w, pkt):
            w.write(pkt[:4])
            await w.drain()
            w.write(pkt[4:])
            await w.drain()

        now_stamp = lambda: int(time.time() * 1000) & 0xFFFFFFFF

        try:
            _log(f"Voice connecting {ip}:{port} | room={chat_id} | uid={uid}")
            reader, writer = await asyncio.wait_for(asyncio.open_connection(ip, int(port)), timeout)

            await tx(writer, built_voice_auth_packet(chat_id, uid, region))
            auth = await rx(reader)
            st_obj = auth.get(1) if isinstance(auth.get(1), dict) else {}
            session = auth.get(3)
            udp_port = auth.get(2)
            if not isinstance(session, int) or not isinstance(udp_port, int):
                _err(f"Invalid voice AUTH response: {auth}")
                return
            _log(f"Voice status={st_obj.get(2)} session={session} udp_port={udp_port}")

            async def pump():
                try:
                    while True:
                        ev = await rx_event(reader)
                        events.append(ev)
                        if len(events) > 200:
                            del events[:100]
                except (asyncio.CancelledError, asyncio.IncompleteReadError, asyncio.TimeoutError):
                    pass
                except Exception as e:
                    _log(f"Voice reader error: {e}")

            pump_task = asyncio.create_task(pump())

            def seen(typ):
                return any(isinstance(e, dict) and isinstance(e.get(1), dict) and e[1].get(1) == typ for e in events)

            async def wait_type(typ, t):
                end = time.time() + t
                while time.time() < end:
                    if seen(typ):
                        return True
                    await asyncio.sleep(0.05)
                return False

            await tx(writer, built_voice_ping_packet(session, region))
            await asyncio.sleep(0.1)
            await tx(writer, built_voice_bin_packet(session, uid, chat_id, ip, int(port), now_stamp(), region))

            udp = VoiceUDP(ip, udp_port, session, idle_silence=True)
            await udp.hello()
            await asyncio.sleep(1.5)

            burst = (
                built_voice_type30_packet(session, chat_id, value=udp.start_ts, region=region)
                + built_voice_join_batch(session, uid, chat_id, region)
                + built_voice_all_packet(session, chat_id, region)
            )
            await tx(writer, burst)

            udp.start_stream()
            self.udp = udp

            ok_1f = await wait_type(0x1F, 4.0)
            ok_24 = await wait_type(0x24, 4.0)
            ok_38 = await wait_type(0x38, 4.0)
            _log(f"Voice ready acks: 0x1f={ok_1f} 0x24={ok_24} 0x38={ok_38}")
            await tx(writer, built_voice_bin_packet(session, uid, chat_id, ip, int(port), now_stamp(), region))

            self.last_active = time.monotonic()
            ready.set()
            _log("Voice active! Keep-alive ping running (5s).")

            async def ping_loop():
                try:
                    while not writer.is_closing():
                        await asyncio.sleep(5)
                        await tx(writer, built_voice_ping_packet(session, region))
                except asyncio.CancelledError:
                    pass
                except Exception as e:
                    _log(f"Voice ping error: {e}")

            ping_task = asyncio.create_task(ping_loop())
            while not pump_task.done():
                await asyncio.sleep(1)
                if udp.queue:
                    self.last_active = time.monotonic()
                elif self.mode == "off" and time.monotonic() - self.last_active > IDLE_DISCONNECT_SECONDS:
                    _log("Voice idle for too long - leaving the voice channel")
                    break
            _log("Voice connection closed.")
        except asyncio.CancelledError:
            pass
        except Exception as e:
            self.last_voice_error = str(e)[:60]
            _err(f"Voice session error: {e}")
        finally:
            ready.set()  # never leave ensure_voice() waiting
            if ping_task:
                ping_task.cancel()
            if udp:
                if self.udp is udp:
                    self.udp = None
                await udp.stop()
            if pump_task:
                pump_task.cancel()
            if writer:
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass
            self.now_playing = None

    # -- saved state --------------------------------------------------
    def _save_state(self):
        try:
            data = {k: getattr(self, k) for k in ("volume", "mode", "paused", "current", "queue_next",
                                                  "history", "pos", "room_id", "region")}
            with open(STATE_FILE + ".tmp", "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(STATE_FILE + ".tmp", STATE_FILE)
        except Exception as e:
            _err(f"save state: {e}")

    def _load_state(self):
        try:
            with open(STATE_FILE, encoding="utf-8") as f:
                for k, v in json.load(f).items():
                    setattr(self, k, v)
        except FileNotFoundError:
            pass
        except Exception as e:
            _err(f"load state: {e}")

    # -- playback engine ----------------------------------------------
    def _start_engine(self):
        if self._engine_task is None or self._engine_task.done():
            self._engine_task = self._spawn(self._engine())

    def _interrupt(self):
        """Make the engine re-read the state (new song, volume, pause, overlay...)."""
        self._gen += 1
        if self.udp:
            self.udp.queue.clear()

    def _drop_files(self):
        if self._prefetch and not self._prefetch.done():
            self._prefetch.cancel()
        self._prefetch = None
        if self._next_file:
            _remove_path(self._next_file[1])
            self._next_file = None
        if self.track_path and self.mode != "loop":
            _remove_path(self.track_path)
        self.track_path = None

    async def _engine(self):
        fails = 0
        while self.mode != "off" or self.overlay:
            try:
                active = self.mode != "off" and not self.paused
                if not active and not self.overlay:
                    await asyncio.sleep(0.5)
                    continue
                if active and not await self._ensure_file():
                    fails += 1
                    await asyncio.sleep(min(10 * fails, 60))
                    continue
                if not self.room_id or not self.bot_uid or not await self.ensure_voice():
                    await asyncio.sleep(5)
                    continue
                if self.overlay:
                    await self._play_overlay()
                    continue
                if not (self.mode != "off" and not self.paused and self.track_path):
                    continue
                if self.mode == "radio":
                    self._start_prefetch()
                gen, start = self._gen, self.pos
                vol = self.volume / 100.0
                filters = f"volume={vol:.3f}"
                if self._fade_in:
                    filters += f",afade=t=in:st=0:d={FADE_SECONDS}"
                    self._fade_in = False
                ended, sent = await self._stream(
                    ["-ss", f"{start:.2f}", "-i", self.track_path],
                    ["-af", filters], gen, track=True)
                if not ended:
                    continue
                if sent == 0 and start == 0:
                    fails += 1
                    _err("this audio could not be decoded")
                    await asyncio.sleep(min(10 * fails, 60))
                else:
                    fails = 0
                self._finish_track()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                _err(f"engine: {e}")
                await asyncio.sleep(3)

    def _finish_track(self):
        self.pos = 0.0
        if self.mode == "radio":
            _remove_path(self.track_path)
            self.track_path = None
            self.current = None
        self._save_state()

    async def _stream(self, in_args, out_args, gen, track=False, keep=False):
        """Feed ffmpeg output into the mic a little at a time (long files use almost no RAM).
        Returns (reached_the_end, frames_sent)."""
        udp = self.udp
        if not udp:
            return False, 0
        proc = await asyncio.create_subprocess_exec(
            _ffmpeg_exe(), "-loglevel", "error", "-nostdin", *in_args, "-vn", *out_args,
            "-ac", "1", "-ar", "48000", "-c:a", "libopus", "-application", "audio",
            "-frame_duration", "20", "-b:a", "24k", "-page_duration", "20000", "-f", "ogg", "pipe:1",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        if not keep:
            udp.queue.clear()
        # keep=True: append after what is still buffered, so there is no click or gap
        buffered = len(udp.queue)
        base, sent, packets, part = udp.popped + buffered, 0, 0, b""
        start = self.pos
        saved = time.monotonic()

        def alive():
            return gen == self._gen and udp is self.udp and udp.is_running

        def mark():
            nonlocal saved
            if track:
                self.pos = start + max(0, udp.popped - base) * FRAME_SEC
                if time.monotonic() - saved > 5:
                    saved = time.monotonic()
                    self._save_state()

        try:
            while alive():
                try:
                    head = await proc.stdout.readexactly(27)
                    seg = await proc.stdout.readexactly(head[26])
                    body = await proc.stdout.readexactly(sum(seg))
                except asyncio.IncompleteReadError:
                    break
                p = 0
                for size in seg:
                    part += body[p:p + size]
                    p += size
                    if size < 255:
                        packets += 1
                        if packets > 2 and alive():     # first two are Opus headers
                            udp.queue.append(part)
                            sent += 1
                        part = b""
                while alive() and len(udp.queue) > 50:  # keep about 1 second buffered
                    mark()
                    await asyncio.sleep(0.1)
                mark()
            while alive() and udp.queue:
                mark()
                await asyncio.sleep(0.1)
            return alive(), sent
        finally:
            if proc.returncode is None:
                proc.kill()
            await proc.communicate()      # drain the pipe, otherwise a long file hangs here

    async def _play_overlay(self):
        """Welcome / say voice. If music is on, it is lowered underneath, then returns to normal."""
        path, temp = self.overlay
        dur = await _duration(path)
        gen = self._gen
        if self.mode == "loop" and not self.paused and self.track_path:
            if not self._fade_in:
                buffered = len(self.udp.queue) * FRAME_SEC
                self.pos += buffered
                vol = self.volume / 100.0
                # -ss starts where the buffered audio ends
                ok, _ = await self._stream(
                    ["-ss", f"{self.pos:.2f}", "-i", self.track_path],
                    ["-af", f"volume={vol:.3f},afade=t=out:st=0:d={FADE_SECONDS}", "-t", str(FADE_SECONDS)],
                    gen, track=False, keep=True)
                if not ok:
                    self.pos -= buffered
                    return
                self.pos += FADE_SECONDS
                self._fade_in = True
                self._save_state()
            ended, _ = await self._stream(["-i", path], [], gen)
        elif self.mode != "off" and not self.paused and self.track_path and dur:
            vol = self.volume / 100.0 * DUCK_LEVEL
            graph = (f"[0:a]volume={vol:.3f}[m];[1:a]aformat=channel_layouts=mono[v];"
                     f"[m][v]amix=inputs=2:dropout_transition=0,volume=2")
            ended, _ = await self._stream(
                ["-ss", f"{self.pos:.2f}", "-i", self.track_path, "-i", path],
                ["-filter_complex", graph, "-t", f"{dur:.2f}"], gen, track=True)
        else:
            ended, _ = await self._stream(["-i", path], [], gen)
        if ended:
            self.overlay = None
            if temp:
                _remove_path(path)

    # -- songs ---------------------------------------------------------
    async def _ensure_file(self) -> bool:
        if self.mode == "loop":
            self.track_path = os.path.join(_HERE, AMBIENT_FILE)
            if os.path.isfile(self.track_path):
                return True
            self.track_path = None
            return False
        if self.track_path and os.path.isfile(self.track_path):
            return True
        token = self._play_token
        if not self.current:
            if not self.queue_next:
                await self._fill_queue()
            if not self.queue_next or token != self._play_token:
                return False
            self.current = self.queue_next.pop(0)
            self.history = (self.history + [self.current["id"]])[-60:]
            self.pos = 0.0
        track = self.current
        if self._prefetch and not self._prefetch.done():
            await asyncio.wait([self._prefetch])
        path = None
        if self._next_file and self._next_file[0] == track["id"]:
            path, self._next_file = self._next_file[1], None
        if not path:
            path = await self.download_audio(track["url"], title=track["title"])
        if token != self._play_token or self.current is not track:
            if path:
                _remove_path(path)
            return False
        if not path:
            self.current = None        # skip a broken song
            return False
        self.track_path = path
        self._save_state()
        if self._reply:
            try:
                await self._reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]Now playing: "
                                     f"[00FFFF]{_clean_track_title(track['title'], 22)}"))
            except Exception:
                pass
        return True

    def _start_prefetch(self):
        if self._next_file or (self._prefetch and not self._prefetch.done()):
            return

        async def job():
            token = self._play_token
            if not self.queue_next:
                await self._fill_queue()
            if not self.queue_next or token != self._play_token:
                return
            nxt = self.queue_next[0]
            path = await self.download_audio(nxt["url"], title=nxt["title"])
            if path and token == self._play_token:
                self._next_file = (nxt["id"], path)
            elif path:
                _remove_path(path)

        self._prefetch = self._spawn(job())

    async def _fill_queue(self):
        """Similar songs: YouTube Mix of the last song, else a search by its title."""
        if not self.history:
            return
        seed = self.history[-1]
        found = await _youtube_mix(seed)
        if not found:
            title = _clean_track_title((self.current or {}).get("title") or self.seed_title, 60)
            found = [r for r in await self.search_youtube(f"{title} similar songs") if not r["live"]]
        fresh = [r for r in found if r["id"] not in self.history
                 and (r["duration"] is None or 60 <= r["duration"] <= 600)]
        if not fresh and len(self.history) > 1:
            self.history = self.history[-1:]      # ran out: allow repeats again
        self.queue_next = fresh[:10]

    # -- controls ------------------------------------------------------
    def stop_audio(self) -> bool:
        was = self.mode != "off" or bool(self.overlay)
        self._play_token += 1
        self._drop_files()
        if self.overlay and self.overlay[1]:
            _remove_path(self.overlay[0])
        self.overlay = None
        self._fade_in = False
        self.mode, self.paused, self.current, self.pos = "off", False, None, 0.0
        self.queue_next, self.history = [], []
        self._interrupt()
        self._save_state()
        return was

    async def welcome_after_join(self, squad_id):
        fp = os.path.join(_HERE, WELCOME_FILE)
        await asyncio.sleep(WELCOME_DELAY)
        if squad_id != self.squad_id or not self.room_id or self.paused or not os.path.isfile(fp):
            return
        self.overlay = (fp, False)
        if self.mode == "loop":
            self._gen += 1            # keep the buffer, the engine fades it out
        else:
            self._interrupt()
        self._start_engine()

    async def cmd_pause(self, reply):
        if self.mode == "off" or self.paused:
            await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]Nothing is playing."))
            return
        self.paused = True
        self._interrupt()
        self._save_state()
        await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]Paused. Send [00FFFF]/resume"))

    async def cmd_resume(self, reply):
        if not self.paused:
            await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]Nothing is paused."))
            return
        self.paused = False
        self._save_state()
        self._start_engine()
        await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]Resumed."))

    async def cmd_volume(self, pct: Optional[int], reply):
        if pct is not None:
            self.volume = max(0, min(100, int(pct)))
            self._save_state()
            if not self.overlay:
                self._interrupt()
        filled = self.volume // 10
        bar = "█" * filled + "░" * (10 - filled)
        await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]Volume: [00FF00]{self.volume}% [FFFFFF]({bar})"))

    async def cmd_ambient(self, reply):
        if not os.path.isfile(os.path.join(_HERE, AMBIENT_FILE)):
            await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]{AMBIENT_FILE} not found on the hosting."))
            return
        if not self.room_id:
            await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]Invite me to your squad first."))
            return
        self.stop_audio()
        self.mode, self._reply = "loop", None
        self._save_state()
        self._start_engine()
        await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]Playing RAYHAN audio nonstop. [00FFFF]/stop 2"))

    # -- youtube ------------------------------------------------------
    async def _remote_search(self, query: str, cfg: Dict) -> List[Dict]:
        import aiohttp
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90)) as ses:
                async with ses.get(cfg["url"] + "/search", params={"q": query.strip()},
                                   headers={"X-Key": cfg["key"]}) as r:
                    if r.status != 200:
                        _err(f"[YT SERVER] search HTTP {r.status}")
                        return []
                    data = await r.json()
            return data.get("results", [])
        except Exception as e:
            _err(f"[YT SERVER] search failed: {e}")
            return []

    async def _remote_download(self, cfg: Dict, url: str, title: str, on_progress=None) -> Optional[str]:
        import aiohttp
        tmp_dir = tempfile.mkdtemp(prefix="RAYHAN_music_")
        try:
            timeout = aiohttp.ClientTimeout(total=DOWNLOAD_TIMEOUT_SECONDS + 120)
            async with aiohttp.ClientSession(timeout=timeout) as ses:
                async with ses.get(cfg["url"] + "/audio", params={"url": url, "title": title},
                                   headers={"X-Key": cfg["key"]}) as r:
                    if r.status != 200:
                        _err(f"[YT SERVER] download HTTP {r.status} | {(await r.text())[:200]}")
                        shutil.rmtree(tmp_dir, ignore_errors=True)
                        return None
                    ext = re.sub(r"[^a-z0-9]", "", (r.headers.get("X-Ext") or "m4a").lower()) or "m4a"
                    total = int(r.headers.get("Content-Length") or 0)
                    path = os.path.join(tmp_dir, f"track.{ext}")
                    got, last_pct = 0, -1
                    with open(path, "wb") as f:
                        async for chunk in r.content.iter_chunked(65536):
                            f.write(chunk)
                            got += len(chunk)
                            if total and on_progress:
                                step = (int(got * 100 / total) // 10) * 10
                                if last_pct < step <= 100:
                                    last_pct = step
                                    await on_progress(step)
            if got == 0:
                shutil.rmtree(tmp_dir, ignore_errors=True)
                return None
            return path
        except Exception as e:
            _err(f"[YT SERVER] download failed: {e}")
            shutil.rmtree(tmp_dir, ignore_errors=True)
            return None

    async def search_youtube(self, query: str) -> List[Dict]:
        cfg = _remote_cfg()
        if cfg:
            return await self._remote_search(query, cfg)
        is_url = bool(re.match(r"^https?://", query.strip(), re.I))
        target = query.strip() if is_url else f"ytsearch3:{query}"
        try:
            proc = await asyncio.create_subprocess_exec(
                *_ytdlp_cmd(), *(["--cookies", _cookies_file()] if _cookies_file() else []),
                target, "--dump-json", "--flat-playlist", "--no-playlist", "--no-warnings",
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), 60)
        except Exception as e:
            _err(f"[YT SEARCH] {e}")
            return []
        results = []
        for line in stdout.decode("utf-8", errors="ignore").strip().splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
            except Exception:
                continue
            vid = data.get("id")
            if not vid:
                continue
            dur = data.get("duration")
            results.append({
                "id": vid,
                "title": data.get("title", "Unknown"),
                "url": query.strip() if is_url else f"https://www.youtube.com/watch?v={vid}",
                "duration": dur if isinstance(dur, (int, float)) else None,
                "live": bool(data.get("is_live")) or data.get("live_status") == "is_live",
            })
        if not results:
            _err(f"[YT SEARCH] no results. {stderr.decode(errors='ignore')[:150]}")
        return results

    async def _download_once(self, target: str, extra: List[str], on_progress=None):
        """One yt-dlp run. Returns (file_path_or_None, output_tail_text)."""
        tmp_dir = tempfile.mkdtemp(prefix="RAYHAN_music_")
        out_tmpl = os.path.join(tmp_dir, "track.%(ext)s")
        last_pct = -1
        tail: List[str] = []
        try:
            proc = await asyncio.create_subprocess_exec(
                *_ytdlp_cmd(), *extra, "-f", "bestaudio/best", "-o", out_tmpl, "--no-playlist",
                "--newline", "--progress", "--no-warnings", target,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT
            )
            self._dl_proc = proc

            async def _read():
                nonlocal last_pct
                buffer = b""
                while True:
                    chunk = await proc.stdout.read(256)
                    if not chunk:
                        break
                    buffer += chunk
                    while b"\n" in buffer or b"\r" in buffer:
                        if b"\n" in buffer:
                            line, buffer = buffer.split(b"\n", 1)
                        else:
                            line, buffer = buffer.split(b"\r", 1)
                        text = line.decode("utf-8", errors="ignore").strip()
                        if text and not text.startswith("[download]"):
                            tail.append(text)
                            del tail[:-4]
                        mm = re.search(r"(\d+(?:\.\d+)?)%", text)
                        if mm and on_progress:
                            step = (int(float(mm.group(1))) // 10) * 10
                            if last_pct < step <= 100:
                                last_pct = step
                                await on_progress(step)

            await asyncio.wait_for(_read(), DOWNLOAD_TIMEOUT_SECONDS)
            await proc.wait()
            files = [f for f in glob.glob(os.path.join(tmp_dir, "track.*"))
                     if not f.endswith((".part", ".ytdl"))]
            if proc.returncode != 0 or not files:
                shutil.rmtree(tmp_dir, ignore_errors=True)
                return None, " / ".join(tail)[-400:]
            return files[0], ""
        except Exception as e:
            try:
                if self._dl_proc is not None and self._dl_proc.returncode is None:
                    self._dl_proc.kill()
            except Exception:
                pass
            shutil.rmtree(tmp_dir, ignore_errors=True)
            return None, str(e)
        finally:
            self._dl_proc = None

    async def download_audio(self, url: str, on_progress=None, title: str = "") -> Optional[str]:
        """Download best audio. Tries cookies / other YouTube clients, then SoundCloud as a last resort."""
        cfg = _remote_cfg()
        if cfg:
            return await self._remote_download(cfg, url, title, on_progress)
        token = self._play_token
        last_err = ""
        blocked = False
        for extra in _yt_attempts():
            if token != self._play_token:
                return None
            path, err = await self._download_once(url, extra, on_progress)
            if path:
                return path
            last_err = err or last_err
            if token != self._play_token:
                return None
            if _is_bot_block(err):
                blocked = True
        if blocked and not _cookies_file():
            _err("[YT DOWNLOAD] YouTube is blocking this IP. Fix: export YouTube cookies (Netscape format) "
                 "to a file named RAYHAN_cookies.txt next to RAYHAN_music.py, and run: pip install -U yt-dlp")
        # last resort: SoundCloud (no sign-in needed)
        if title and token == self._play_token:
            _log("YouTube failed - trying SoundCloud fallback")
            path, err = await self._download_once(f"scsearch1:{title}", [], on_progress)
            if path:
                return path
            last_err = err or last_err
        _err(f"[YT DOWNLOAD] all attempts failed | {last_err}")
        return None

    # -- commands -----------------------------------------------------
    async def cmd_play(self, query: str, reply):
        if not _ffmpeg_exe():
            await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]ffmpeg missing! Run: pip install imageio-ffmpeg"))
            return
        if not self.room_id:
            await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]Invite me to your squad first, then use /play"))
            return

        self.stop_audio()
        token = self._play_token
        await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]Searching: [00FFFF]{_clean_track_title(query, 30)}..."))
        results = await self.search_youtube(query)
        results = [r for r in results if not r["live"]
                   and (r["duration"] is None or r["duration"] <= MAX_TRACK_SECONDS)]
        if token != self._play_token:
            return
        if not results:
            await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]No playable result found. Try another name."))
            return
        first = results[0]
        self.seed_title, self._reply = query, reply
        self.current, self.pos, self.history = first, 0.0, [first["id"]]
        self.mode = "radio"
        self._save_state()
        self._start_engine()

    async def cmd_say(self, text: str, reply):
        if not self.room_id:
            await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]Invite me to your squad first, then use /say"))
            return
        mp3 = await generate_tts_audio(text)
        if not mp3:
            reason = _LAST_TTS_ERR or "unknown"
            await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]TTS failed: [FFFF00]{reason}"))
            return
        self.overlay = (mp3, True)
        self._interrupt()
        self._start_engine()

    def status_text(self) -> str:
        if self.mode == "off":
            return "Stopped" if self.room_id else "Not in a squad"
        if self.paused:
            return "Paused"
        if self.mode == "loop":
            return "RAYHAN audio (loop)"
        return f"Playing: {_clean_track_title((self.current or {}).get('title') or 'next song', 22)}"


def _remove_path(path: str):
    try:
        if path and os.path.exists(path):
            os.remove(path)
        parent = os.path.dirname(path)
        if os.path.basename(parent).startswith("RAYHAN_music_"):
            shutil.rmtree(parent, ignore_errors=True)
    except Exception:
        pass


# ═══════════════════════════════════════════════════════════════
# Public API used by RAYHAN_bot.py
# ═══════════════════════════════════════════════════════════════
player = MusicPlayer()

_CMD_RE = re.compile(r"^/(play|say|speak)(\s|$)", re.I)
# volume: "+50", "-50", "+100", "-10%", "/vol 70", "/volume 30"  (number = the volume percent)
_VOL_RE = re.compile(r"^(?:/vol(?:ume)?\s+|[+\-]\s*)(\d{1,3})\s*%?$", re.I)


def on_squad_joined(squad_id, chat_code, region, bot_uid):
    """Call when the bot gets squad info (squad id + chat/voice room code)."""
    player.set_squad(squad_id, chat_code, region, bot_uid)
    try:
        now = time.monotonic()
        if (player.room_id and squad_id is not None and os.path.isfile(os.path.join(_HERE, WELCOME_FILE))
                and (squad_id != player._welcomed_squad or now - player._welcomed_at > WELCOME_REPEAT_GAP)):
            player._welcomed_squad = squad_id
            player._welcomed_at = now
            player._spawn(player.welcome_after_join(squad_id))
    except Exception as e:
        _err(f"welcome schedule: {e}")


def on_bot_online(bot_uid, region):
    """After login: continue whatever was playing before the restart."""
    player.bot_uid, player.region = int(bot_uid), str(region or "BD").upper()
    if player.mode != "off":
        player._start_engine()


def on_kicked():
    """Out of the squad: keep the song position and continue on the next invite."""
    player.room_id = None
    player._gen += 1
    player._save_state()
    player._spawn(player.stop_voice())


def is_music_command(message: str) -> bool:
    low = " ".join((message or "").lower().split())
    return (low in ("/play2", "/stop2", "/stop 2", "/stop", "/music", "/vdiag", "/pause", "/resume", "/vol", "/volume")
            or bool(_CMD_RE.match(low)) or bool(_VOL_RE.match(low)))


async def handle_command(message: str, reply):
    """
    message : the original chat text (keeps upper/lower case for links)
    reply   : async function reply(text) that sends text back to the same chat
    Returns quickly - long work (download/play) runs in a background task.
    """
    cmd = (message or "").strip()
    low = " ".join(cmd.lower().split())

    if low in ("/play 2", "/play2"):
        player._spawn(_guard(player.cmd_ambient(reply), reply))
        return

    if low in ("/stop", "/stop 2", "/stop2"):
        if player.stop_audio():
            await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]Music stopped."))
        else:
            await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]Nothing is playing."))
        return

    if low == "/pause":
        player._spawn(_guard(player.cmd_pause(reply), reply))
        return

    if low == "/resume":
        player._spawn(_guard(player.cmd_resume(reply), reply))
        return

    if low in ("/vol", "/volume"):
        player._spawn(_guard(player.cmd_volume(None, reply), reply))
        return

    mv = _VOL_RE.match(low)
    if mv:
        if low[0] in "+-" and not player.room_id:
            return   # plain "+5"/"-5" chat text while the bot is not in a squad: ignore
        player._spawn(_guard(player.cmd_volume(int(mv.group(1)), reply), reply))
        return

    if low == "/music":
        await reply(
            _m(
                "[FFD700]━━━ MUSIC ━━━",
                "[FFFFFF]┣ ⬩➤ /play <song> [00FFFF]» play a song",
                "[FFFFFF]┣ ⬩➤ /pause [00FFFF]» pause music",
                "[FFFFFF]┣ ⬩➤ /resume [00FFFF]» continue music",
                "[FFFFFF]┣ ⬩➤ /stop [00FFFF]» stop music",
                "[FFFFFF]┣ ⬩➤ /play 2 [00FFFF]» long audio loop",
                "[FFFFFF]┣ ⬩➤ +50 or -50 [00FFFF]» volume 50%",
                f"[FFFFFF]┣ ⬩➤ Volume: [00FF00]{player.volume}%",
                "[FFFFFF]┣ ⬩➤ /say <text> [00FFFF]» bot speaks",
                f"[FFFFFF]┣ ⬩➤ /vdiag [00FFFF]» voice check",
                f"[FF0000]{BOT_NAME} [FFFFFF]Status: [00FF00]{player.status_text()}",
            )
        )
        return

    if low == "/vdiag":
        ff_ok = "OK" if _ffmpeg_exe() else "MISSING"
        tts_ok = "OK" if edge_tts is not None else "MISSING"
        v_ok = "ON" if player.voice_running else "OFF"
        verr = (getattr(player, "last_voice_error", "") or "-")[:40]
        await reply(
            _m(
                "[00FFFF]━━ VOICE DIAG ━━",
                f"[FFFFFF]┣ ⬩➤ Region: [FFD700]{player.region} [FFFFFF]| Room: [FFD700]{bool(player.room_id)}",
                f"[FFFFFF]┣ ⬩➤ Voice: [00FF00]{v_ok} [FFFFFF]| Err: [FF6666]{verr}",
                f"[FFFFFF]┣ ⬩➤ FFmpeg: [00FF00]{ff_ok} [FFFFFF]| TTS: [00FF00]{tts_ok}",
                f"[FFFFFF]┣ ⬩➤ Devs: [00FFFF]@h7_08 [FFFFFF]& [00FFFF]@Wael_dokx",
            )
        )
        return

    m = _CMD_RE.match(low)
    if not m:
        return
    name = m.group(1)
    arg = cmd[m.end(1):].strip()

    if name == "play":
        if not arg:
            await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]Usage: /play <song name>"))
            return
        player._spawn(_guard(player.cmd_play(arg, reply), reply))
    else:  # say / speak
        if not arg:
            await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]Usage: /say <text>"))
            return
        await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]Speaking: [00FFFF]{_clean_track_title(arg, 40)}"))
        player._spawn(_guard(player.cmd_say(arg, reply), reply))


async def _guard(coro, reply):
    try:
        await coro
    except asyncio.CancelledError:
        raise
    except Exception as e:
        _err(f"command error: {e}")
        try:
            await reply(_m(f"[FF0000]{BOT_NAME} [FFFFFF]Music error! Please try again."))
        except Exception:
            pass
