#!/usr/bin/env python3
"""
Import messages from already-saved chat HTML files into the database.

Use this if you've manually saved chat pages (e.g. Save As) or have HTML files
from another source. Files should be named <chat_id>.html (UUID) or placed in
the html/ folder. Alternatively, pass a path to a single HTML file and we'll
try to detect the chat ID from the page (saved URL comment or meta).

Usage:
  python import_saved_html.py                    # import all html/*.html
  python import_saved_html.py path/to/chat.html   # import one file
"""
import re
import sqlite3
import sys
from pathlib import Path
from typing import Optional

from parse_chat_html import parse_chat_html

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "chats.db"
HTML_DIR = BASE_DIR / "html"
UUID_PATTERN = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def chat_id_from_html(html: str) -> Optional[str]:
    """Try to get chat ID from saved ChatGPT page (e.g. saved from url=(...)https://chatgpt.com/c/UUID)."""
    m = re.search(r"chatgpt\.com/c/([0-9a-f-]{36})", html, re.I)
    return m.group(1) if m else None


def chat_id_from_path(path: Path) -> Optional[str]:
    """If filename is UUID.html, return the UUID."""
    stem = path.stem
    if UUID_PATTERN.fullmatch(stem):
        return stem
    return None


def ensure_schema(conn: sqlite3.Connection) -> None:
    cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='messages'")
    if not cur.fetchone():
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
    for col in ("fetched_at", "html_path"):
        try:
            conn.execute(f"ALTER TABLE chats ADD COLUMN {col} TEXT")
        except sqlite3.OperationalError:
            pass
    conn.commit()


def import_file(conn: sqlite3.Connection, path: Path, chat_id: Optional[str] = None) -> int:
    """Parse HTML, insert messages, update chat. Return number of messages."""
    html = path.read_text(encoding="utf-8", errors="replace")
    if chat_id is None:
        chat_id = chat_id_from_path(path) or chat_id_from_html(html)
    if not chat_id:
        print(f"  Skip {path.name}: could not determine chat_id")
        return 0
    cur = conn.execute("SELECT 1 FROM chats WHERE chat_id = ?", (chat_id,))
    if not cur.fetchone():
        conn.execute(
            "INSERT INTO chats (chat_id, name, url, position, created_at, updated_at, fetched_at, html_path) VALUES (?, ?, ?, ?, NULL, NULL, datetime('now'), ?)",
            (chat_id, path.stem, f"https://chatgpt.com/c/{chat_id}", 999999, str(path)),
        )
    conn.execute("DELETE FROM messages WHERE chat_id = ?", (chat_id,))
    messages = parse_chat_html(html)
    for m in messages:
        conn.execute(
            "INSERT INTO messages (chat_id, role, content, sequence, message_id, model) VALUES (?, ?, ?, ?, ?, ?)",
            (chat_id, m["role"], m["content"], m["sequence"], m.get("message_id"), m.get("model")),
        )
    conn.execute(
        "UPDATE chats SET fetched_at = datetime('now'), html_path = ? WHERE chat_id = ?",
        (str(path), chat_id),
    )
    conn.commit()
    return len(messages)


def main():
    conn = sqlite3.connect(DB_PATH)
    ensure_schema(conn)
    if len(sys.argv) > 1:
        paths = [Path(p) for p in sys.argv[1:]]
    else:
        if not HTML_DIR.exists():
            print("No html/ folder and no files given. Create html/ and add <chat_id>.html files, or run fetch_chats.py.")
            conn.close()
            return
        paths = list(HTML_DIR.glob("*.html"))
    if not paths:
        print("No HTML files to import.")
        conn.close()
        return
    for path in paths:
        if not path.is_file():
            continue
        chat_id = chat_id_from_path(path)
        n = import_file(conn, path, chat_id)
        print(f"  {path.name}: {n} messages")
    conn.close()


if __name__ == "__main__":
    main()
