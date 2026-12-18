"""
نقطة تشغيل السيرفر للبوت (متوافقة مع Render / Railway / Koyeb / Docker / VPS)
==========================================================================
تشغّل البوت (aiogram polling) وتفتح بنفس الوقت سيرفر فحص صحة بسيط (/health)
على المنفذ المحدد في متغير البيئة PORT (افتراضياً 8080) باستخدام asyncio فقط.
"""

from __future__ import annotations

import asyncio
import logging
import os

import spam_title_bot

logger = logging.getLogger("spam_title_bot.server")


async def _handle_health(
    reader: asyncio.StreamReader, writer: asyncio.StreamWriter
) -> None:
    try:
        await reader.read(1024)
        body = b"OK"
        response = (
            b"HTTP/1.1 200 OK\r\n"
            b"Content-Type: text/plain; charset=utf-8\r\n"
            b"Content-Length: " + str(len(body)).encode() + b"\r\n"
            b"Connection: close\r\n\r\n" + body
        )
        writer.write(response)
        await writer.drain()
    except OSError:
        pass
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except OSError:
            pass


async def run_health_server(host: str, port: int) -> asyncio.AbstractServer:
    server = await asyncio.start_server(_handle_health, host, port)
    logger.info("Health server listening on %s:%d", host, port)
    return server


async def main() -> None:
    port_raw = os.getenv("PORT", "").strip()
    health_server: asyncio.AbstractServer | None = None
    if port_raw:
        try:
            port = int(port_raw)
            health_server = await run_health_server("0.0.0.0", port)
        except ValueError:
            logger.warning("Invalid PORT value %r; skipping health server.", port_raw)

    try:
        await spam_title_bot.main()
    finally:
        if health_server is not None:
            health_server.close()
            await health_server.wait_closed()


if __name__ == "__main__":
    asyncio.run(main())
