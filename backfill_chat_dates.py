#!/usr/bin/env python3
"""
Backfill created_at (and updated_at) for existing chats using the conversation ID.

ChatGPT encodes an approximate creation timestamp in the first 32 bits of the
conversation UUID. This script updates all chats that have NULL created_at.
Safe to run multiple times.
"""
import sqlite3
from pathlib import Path

from chat_dates import created_at_from_chat_id

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "chats.db"


def main() -> None:
    if not DB_PATH.exists():
        print("No chats.db found. Run build_chat_db.py first.")
        return
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute(
        "SELECT chat_id, created_at FROM chats WHERE created_at IS NULL"
    ).fetchall()
    if not rows:
        print("All chats already have created_at set.")
        conn.close()
        return
    updated = 0
    for chat_id, _ in rows:
        created_at = created_at_from_chat_id(chat_id)
        if created_at:
            conn.execute(
                "UPDATE chats SET created_at = ?, updated_at = ? WHERE chat_id = ?",
                (created_at, created_at, chat_id),
            )
            updated += 1
    conn.commit()
    conn.close()
    print(f"Updated created_at for {updated} chat(s).")


if __name__ == "__main__":
    main()
