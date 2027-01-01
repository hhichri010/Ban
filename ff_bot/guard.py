# -*- coding: utf-8 -*-
"""Garena Anti-Ban Guard — حامي البوت من البلاك ليست.

A tiny, dependency-free safety layer that sits in front of every outgoing
packet of the Free Fire TCP bot:

  * token-bucket rate limiting (packets / second ceiling)
  * human-like jitter + minimum gap between packets
  * warm-up window right after login (slower for the first N seconds)
  * exponential cool-down when the server pushes back (flood / kick / drop)
  * global "strong mode" switch used by the /strong in-game command

Everything is configurable from environment variables (all optional):

    FF_GUARD=1                 enable/disable the whole guard (default on)
    FF_GUARD_MAX_PPS=14        steady packets per second
    FF_GUARD_MIN_GAP=0.045     hard minimum gap between two packets (seconds)
    FF_GUARD_JITTER=0.05       random extra delay added on top of the gap
    FF_GUARD_WARMUP=45         seconds of slow warm-up right after login
    FF_GUARD_WARMUP_FACTOR=0.35  speed multiplier during warm-up
    FF_GUARD_COOLDOWN=2.5      first cool-down after a server push-back (s)
    FF_GUARD_COOLDOWN_MAX=30   maximum cool-down (s)
    FF_STRONG=0                start with strong mode on/off (1/0)
"""

from __future__ import annotations

import asyncio
import os
import random
import time


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name, "")
    if str(raw).strip() == "":
        return float(default)
    try:
        return float(raw)
    except Exception:
        return float(default)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name, "")
    if str(raw).strip() == "":
        return bool(default)
    return str(raw).strip().lower() not in ("0", "false", "off", "no", "لا")


class AntiBanGuard:
    """Global send gate for the FF TCP bot."""

    def __init__(self) -> None:
        self.enabled = _env_bool("FF_GUARD", True)
        self.max_pps = max(1.0, _env_float("FF_GUARD_MAX_PPS", 14.0))
        self.min_gap = max(0.0, _env_float("FF_GUARD_MIN_GAP", 0.045))
        self.jitter = max(0.0, _env_float("FF_GUARD_JITTER", 0.05))
        self.warmup = max(0.0, _env_float("FF_GUARD_WARMUP", 45.0))
        self.warmup_factor = min(1.0, max(0.05, _env_float("FF_GUARD_WARMUP_FACTOR", 0.35)))
        self.cooldown_base = max(0.5, _env_float("FF_GUARD_COOLDOWN", 2.5))
        self.cooldown_max = max(self.cooldown_base, _env_float("FF_GUARD_COOLDOWN_MAX", 30.0))
        self.self_check_every = max(15.0, _env_float("FF_GUARD_SELF_CHECK", 300.0))

        # Strong mode = highest speed the guard still considers "safe"
        self.strong = _env_bool("FF_STRONG", False)
        self.strong_factor = max(1.0, _env_float("FF_STRONG_FACTOR", 1.8))

        self._tokens = 0.0
        self._last_refill = time.monotonic()
        self._last_send = 0.0
        self._logged_in_at = time.monotonic()
        self._cooldown_until = 0.0
        self._storm = 0
        self._ok_streak = 0

        self.sent_total = 0
        self.throttled_total = 0
        self.cooldowns_total = 0

    # ------------------------------------------------------------------ lifecycle
    def on_login(self) -> None:
        """Call once after a successful login — starts a fresh warm-up window."""
        self._logged_in_at = time.monotonic()
        self._cooldown_until = 0.0
        self._storm = 0
        self._ok_streak = 0
        self._tokens = 0.0
        self._last_refill = time.monotonic()

    def reset(self) -> None:
        self._storm = 0
        self._cooldown_until = 0.0
        self._ok_streak = 0

    # ------------------------------------------------------------------ internals
    def _in_warmup(self) -> bool:
        return self.warmup > 0 and (time.monotonic() - self._logged_in_at) < self.warmup

    def effective_pps(self) -> float:
        pps = self.max_pps
        if self._in_warmup():
            pps *= self.warmup_factor
        if self.strong:
            pps *= self.strong_factor
        return max(0.5, pps)

    def cooldown_left(self) -> float:
        return max(0.0, self._cooldown_until - time.monotonic())

    # ------------------------------------------------------------------ gate
    async def wait(self, kind: str = "send") -> None:
        """Await before writing a packet to the socket."""
        if not self.enabled:
            return

        # 1) cool-down after a server push-back
        while True:
            left = self._cooldown_until - time.monotonic()
            if left <= 0:
                break
            await asyncio.sleep(min(left, 2.0))

        # 2) token bucket
        now = time.monotonic()
        pps = self.effective_pps()
        burst = max(1.0, pps)  # up to 1 second worth of packets
        self._tokens = min(burst, self._tokens + (now - self._last_refill) * pps)
        self._last_refill = now
        if self._tokens < 1.0:
            need = (1.0 - self._tokens) / pps
            self.throttled_total += 1
            await asyncio.sleep(need)
            self._tokens = 0.0
            self._last_refill = time.monotonic()
        else:
            self._tokens -= 1.0

        # 3) hard minimum gap + human jitter
        gap = self.min_gap + (random.random() * self.jitter if self.jitter else 0.0)
        delta = time.monotonic() - self._last_send
        if delta < gap:
            await asyncio.sleep(gap - delta)

        self._last_send = time.monotonic()
        self.sent_total += 1
        self._ok_streak += 1
        if self._storm and self._ok_streak > 250:
            self._storm = 0

    async def jitter_sleep(self, base: float) -> None:
        """Sleep `base` seconds plus a random 0..75% so loops never look robotic."""
        b = max(0.0, float(base))
        await asyncio.sleep(b + random.uniform(0.0, b * 0.75))

    def note_error(self, reason: str = "") -> float:
        """Server pushed back (flood / kick / drop) -> exponential cool-down."""
        self._storm += 1
        self._ok_streak = 0
        wait = min(self.cooldown_max, self.cooldown_base * (2 ** min(self._storm - 1, 6)))
        wait += random.uniform(0.0, min(1.5, wait * 0.25))
        self._cooldown_until = max(self._cooldown_until, time.monotonic() + wait)
        self.cooldowns_total += 1
        if reason:
            print(f"[GUARD] cool-down {wait:.1f}s ({reason})")
        return wait

    # ------------------------------------------------------------------ reporting
    def status(self) -> dict:
        return {
            "enabled": self.enabled,
            "strong": self.strong,
            "pps": round(self.effective_pps(), 2),
            "warmup": self._in_warmup(),
            "cooldown": round(self.cooldown_left(), 1),
            "storm": self._storm,
            "sent": self.sent_total,
            "throttled": self.throttled_total,
            "cooldowns": self.cooldowns_total,
        }

    def status_lines(self) -> list[str]:
        s = self.status()
        state = "شغّال" if s["enabled"] else "متوقف"
        lines = [
            f"الحماية: {state}",
            f"وضع القوة: {'مفعّل 🔥' if s['strong'] else 'عادي'}",
            f"السرعة: {s['pps']} پاكت/ث",
            f"الإحماء: {'جاري' if s['warmup'] else 'خلاص'}",
            f"تبريد: {s['cooldown']}ث • ضغطات: {s['storm']}",
            f"مُرسل: {s['sent']} • مكتوم: {s['throttled']} • تبريدات: {s['cooldowns']}",
        ]
        return lines

    def status_text(self) -> str:
        return " | ".join(self.status_lines())


GUARD = AntiBanGuard()
