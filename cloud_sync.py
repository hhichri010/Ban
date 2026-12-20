"""Automatic Telegram private-channel cloud backup & restore for BanShield AI v20.

Backs up EVERYTHING (the complete SQLite database via safe online .backup() +
YouTube cookies file if present) as a single pinned ZIP document inside the
developer's private Telegram channel configured via BACKUP_CHAT_ID.

On every startup (after any blitz.cloud rebuild/restart):
  - Fetches the pinned snapshot from BACKUP_CHAT_ID.
  - Extracts spam_title_bot.db and m.youtube.com_cookies.txt automatically.

During runtime:
  - Periodically hashes DB + cookies and uploads/pins a new snapshot ONLY when
    something actually changed (plus immediate sync after /setcookies or /syncnow).
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import os
import sqlite3
import tempfile
import zipfile
from pathlib import Path

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import BufferedInputFile

logger = logging.getLogger("banshield_sync")

SNAPSHOT_NAME = "banshield_cloud_state.zip"
_last_digest: str = ""
_sync_lock = asyncio.Lock()


def get_backup_chat_id() -> int:
    raw = os.getenv("BACKUP_CHAT_ID", "").strip()
    if not raw:
        return 0
    try:
        return int(raw)
    except ValueError:
        logger.warning("Invalid BACKUP_CHAT_ID: %r", raw)
        return 0


def _cookies_target_path() -> Path:
    return Path("/data/m.youtube.com_cookies.txt") if Path("/data").exists() else Path("m.youtube.com_cookies.txt")


def _dump_sqlite_safe(db_path: Path) -> bytes | None:
    if not db_path.exists() or db_path.stat().st_size == 0:
        return None
    tmp_path = Path(tempfile.gettempdir()) / "banshield_online_backup.db"
    try:
        src = sqlite3.connect(str(db_path), timeout=15)
        dst = sqlite3.connect(str(tmp_path))
        with dst:
            src.backup(dst)
        dst.close()
        src.close()
        return tmp_path.read_bytes()
    except Exception as err:
        logger.warning("SQLite online backup failed: %s", err)
        return None
    finally:
        tmp_path.unlink(missing_ok=True)


def _build_snapshot_zip(db_path: Path) -> tuple[bytes, str] | None:
    buf = io.BytesIO()
    has_any = False
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        db_bytes = _dump_sqlite_safe(db_path)
        if db_bytes:
            zf.writestr("spam_title_bot.db", db_bytes)
            has_any = True
        cookies_path = _cookies_target_path()
        if cookies_path.exists() and cookies_path.stat().st_size > 20:
            zf.writestr("m.youtube.com_cookies.txt", cookies_path.read_bytes())
            has_any = True
    if not has_any:
        return None
    raw = buf.getvalue()
    # Digest based on contents (ignore zip timestamp bytes by hashing included files directly)
    h = hashlib.sha256()
    if db_bytes:
        h.update(b"db:")
        h.update(db_bytes)
    cookies_path = _cookies_target_path()
    if cookies_path.exists():
        h.update(b"ck:")
        h.update(cookies_path.read_bytes())
    return raw, h.hexdigest()


async def restore_from_cloud(bot: Bot, db_path: Path) -> bool:
    """Download & restore the latest pinned snapshot from BACKUP_CHAT_ID."""
    chat_id = get_backup_chat_id()
    if not chat_id:
        return False
    try:
        chat = await bot.get_chat(chat_id)
        pinned = chat.pinned_message
        if not pinned or not pinned.document:
            logger.info("No pinned cloud snapshot found in BACKUP_CHAT_ID=%s", chat_id)
            return False
        doc = pinned.document
        if not (doc.file_name or "").endswith(".zip"):
            logger.info("Pinned message in BACKUP_CHAT_ID is not a zip snapshot.")
            return False
        fi = await bot.get_file(doc.file_id)
        if not fi.file_path:
            return False
        buf = io.BytesIO()
        await bot.download_file(fi.file_path, destination=buf)
        raw_zip = buf.getvalue()
    except TelegramAPIError as err:
        logger.warning("Could not restore from BACKUP_CHAT_ID=%s: %s", chat_id, err)
        return False

    restored_items: list[str] = []
    try:
        with zipfile.ZipFile(io.BytesIO(raw_zip), "r") as zf:
            names = set(zf.namelist())
            if "spam_title_bot.db" in names:
                db_path.parent.mkdir(parents=True, exist_ok=True)
                db_path.write_bytes(zf.read("spam_title_bot.db"))
                restored_items.append("DB")
            if "m.youtube.com_cookies.txt" in names:
                cp = _cookies_target_path()
                cp.parent.mkdir(parents=True, exist_ok=True)
                cp.write_bytes(zf.read("m.youtube.com_cookies.txt"))
                try:
                    cp.chmod(0o600)
                except OSError:
                    pass
                restored_items.append("cookies")
        # Record initial digest so startup doesn't immediately re-upload identical data
        snap = _build_snapshot_zip(db_path)
        if snap:
            global _last_digest
            _last_digest = snap[1]
        logger.info("Cloud restore completed (%s) from BACKUP_CHAT_ID=%s", ", ".join(restored_items), chat_id)
        return bool(restored_items)
    except Exception as err:
        logger.warning("Failed to extract cloud snapshot: %s", err)
        return False


async def push_to_cloud(bot: Bot, db_path: Path, force: bool = False) -> bool:
    """Create & pin a fresh snapshot in BACKUP_CHAT_ID if changed (or force=True)."""
    global _last_digest
    chat_id = get_backup_chat_id()
    if not chat_id:
        return False
    async with _sync_lock:
        snap = _build_snapshot_zip(db_path)
        if not snap:
            return False
        raw_zip, digest = snap
        if not force and digest == _last_digest:
            return False
        try:
            sent = await bot.send_document(
                chat_id=chat_id,
                document=BufferedInputFile(raw_zip, filename=SNAPSHOT_NAME),
                caption=f"☁️ BanShield AI Cloud Snapshot ({len(raw_zip):,} B)",
                disable_notification=True,
            )
            try:
                await bot.pin_chat_message(chat_id=chat_id, message_id=sent.message_id, disable_notification=True)
            except TelegramAPIError as pin_err:
                logger.warning("Pinning snapshot failed: %s", pin_err)
            _last_digest = digest
            logger.info("Cloud snapshot saved (%d bytes) to BACKUP_CHAT_ID=%s", len(raw_zip), chat_id)
            return True
        except TelegramAPIError as err:
            logger.warning("Failed to push cloud snapshot: %s", err)
            return False


async def cloud_sync_loop(bot: Bot, db_path: Path, interval_seconds: int = 300) -> None:
    """Background loop syncing changed state every 5 minutes."""
    if not get_backup_chat_id():
        return
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            await push_to_cloud(bot, db_path, force=False)
        except Exception as err:
            logger.warning("cloud_sync_loop error: %s", err)
