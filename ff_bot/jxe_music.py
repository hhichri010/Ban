"""
Optional Free Fire Squad Voice/Music Helper (adapted cleanly from JXE_MusicBOT).
- Zero Flask server
- Zero separate Garena login (reuses active bot_core session)
- Graceful fallback if `opuslib` (libopus) or `ffmpeg` are not installed on host.
"""
import asyncio
import os
import shutil
import socket
import struct
import subprocess
import tempfile
from typing import List, Optional

UDP_TOKEN = 0x5A5A5A5A

def _has_voice_deps() -> tuple[bool, str]:
    missing = []
    if shutil.which("ffmpeg") is None:
        missing.append("ffmpeg")
    try:
        import opuslib  # noqa: F401
    except Exception:
        missing.append("opuslib/libopus")
    if missing:
        return False, "الميوزك الصوتية تحتاج على السيرفر: " + " + ".join(missing)
    return True, ""


def _vi(n: int) -> bytes:
    out = bytearray()
    n = max(0, int(n))
    while n >= 0x80:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    out.append(n)
    return bytes(out)


def _vs(f: int, v) -> bytes:
    b = v.encode("utf-8") if isinstance(v, str) else bytes(v)
    return _vi((f << 3) | 2) + _vi(len(b)) + b


def _vn(f: int, v: int) -> bytes:
    return _vi((f << 3) | 0) + _vi(v)


def build_udp_hello(session: int, token: int = UDP_TOKEN) -> bytes:
    return struct.pack("<BII", 0x01, session & 0xFFFFFFFF, token & 0xFFFFFFFF)


def build_udp_audio(seq: int, ts: int, session: int, opus_frame: bytes, ssrc: int) -> bytes:
    hdr = struct.pack("<BBHIII", 0x80, 0x78, seq & 0xFFFF, ts & 0xFFFFFFFF,
                      ssrc & 0xFFFFFFFF, session & 0xFFFFFFFF)
    return hdr + opus_frame


async def encode_file_to_opus(path: str, bitrate: str = "24k") -> List[bytes]:
    ok, err = _has_voice_deps()
    if not ok:
        raise RuntimeError(err)
    import opuslib
    pcm_path = path + ".pcm"
    cmd = [
        "ffmpeg", "-y", "-i", path,
        "-f", "s16le", "-ar", "48000", "-ac", "1",
        "-b:a", bitrate, pcm_path
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
    )
    await proc.wait()
    if not os.path.exists(pcm_path):
        raise RuntimeError("تعذر تحويل الملف الصوتي بواسطة ffmpeg")
    enc = opuslib.Encoder(48000, 1, opuslib.APPLICATION_AUDIO)
    frame_size = 960  # 20ms @ 48kHz
    byte_size = frame_size * 2
    frames: List[bytes] = []
    try:
        with open(pcm_path, "rb") as f:
            while True:
                chunk = f.read(byte_size)
                if len(chunk) < byte_size:
                    break
                frames.append(enc.encode(chunk, frame_size))
    finally:
        try:
            os.remove(pcm_path)
        except Exception:
            pass
    return frames


class SquadMusicState:
    def __init__(self) -> None:
        self.playing: bool = False
        self.current_query: str = ""
        self.task: Optional[asyncio.Task] = None

    def status_text(self) -> str:
        ok, missing = _has_voice_deps()
        if not ok:
            return missing
        if self.playing and self.current_query:
            return f"جاري التشغيل: {self.current_query}"
        return "جاهز — أرسل /music كود اسم_الأغنية"

    def stop(self) -> None:
        self.playing = False
        self.current_query = ""
        if self.task and not self.task.done():
            self.task.cancel()
        self.task = None


MUSIC_STATE = SquadMusicState()
