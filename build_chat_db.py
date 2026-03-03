#!/usr/bin/env python3
"""
Build a SQLite database of ChatGPT conversations from ChatGPT Links.rtf.
Each row = one chat with columns: chat_id, name, url, position (sidebar order).
"""
import re
import sqlite3
from pathlib import Path

from chat_dates import created_at_from_chat_id

RTF_PATH = Path(__file__).parent / "ChatGPT Links.rtf"
DB_PATH = Path(__file__).parent / "chats.db"
BASE_URL = "https://chatgpt.com"

UUID_PATTERN = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
# href="/c/UUID" ... dir="auto">TITLE</span>
LINK_TITLE_PATTERN = re.compile(
    rf'href="/c/({UUID_PATTERN})"[^>]*>.*?dir="auto">([^<]*)</span>',
    re.DOTALL,
)


def extract_conversations(rtf_path: Path) -> list[dict]:
    """Parse RTF and return list of {chat_id, name, position} in order."""
    text = rtf_path.read_text(encoding="utf-8", errors="replace")
    rows = []
    for pos, (chat_id, name) in enumerate(LINK_TITLE_PATTERN.findall(text)):
        name = name.strip()
        rows.append({
            "chat_id": chat_id,
            "name": name or None,
            "position": pos,
        })
    return rows


def main():
    if not RTF_PATH.exists():
        raise SystemExit(f"Missing file: {RTF_PATH}")

    conversations = extract_conversations(RTF_PATH)
    print(f"Extracted {len(conversations)} conversations from {RTF_PATH.name}")

    DB_PATH.unlink(missing_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE chats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id TEXT NOT NULL UNIQUE,
            name TEXT,
            url TEXT NOT NULL,
            position INTEGER NOT NULL,
            created_at TEXT,
            updated_at TEXT,
            fetched_at TEXT,
            html_path TEXT
        )
    """)
    conn.execute(
        "CREATE INDEX idx_chats_position ON chats(position)"
    )
    conn.execute(
        "CREATE INDEX idx_chats_name ON chats(name)"
    )
    conn.execute("""
        CREATE TABLE messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id TEXT NOT NULL REFERENCES chats(chat_id),
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            sequence INTEGER NOT NULL,
            message_id TEXT,
            model TEXT
        )
    """)
    conn.execute("CREATE INDEX idx_messages_chat_id ON messages(chat_id)")

    for row in conversations:
        created_at = created_at_from_chat_id(row["chat_id"])
        conn.execute(
            """
            INSERT INTO chats (chat_id, name, url, position, created_at, updated_at, fetched_at, html_path)
            VALUES (?, ?, ?, ?, ?, ?, NULL, NULL)
            """,
            (
                row["chat_id"],
                row["name"],
                f"{BASE_URL}/c/{row['chat_id']}",
                row["position"],
                created_at,
                created_at,  # updated_at: same as created when we only have UUID
            ),
        )

    conn.commit()
    conn.close()
    print(f"Created {DB_PATH} with {len(conversations)} rows.")


if __name__ == "__main__":
    main()
