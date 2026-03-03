#!/usr/bin/env python3
"""
Visit each ChatGPT chat URL from the DB (while logged in), save the page HTML,
parse messages, and link them to the chats database.

Usage:
  1. Ensure chats.db exists (run build_chat_db.py first).
  2. pip install playwright && playwright install chromium
  3. Run: python fetch_chats.py
     First run: a browser opens — log in at chatgpt.com, then the script will start fetching.
     Later runs: uses saved session (auth.json) so no login needed.
  4. Optional: python fetch_chats.py --limit 10   (only fetch 10 chats)
             python fetch_chats.py --dry-run       (print URLs only, no browser)
"""
import argparse
import sqlite3
import time
from pathlib import Path
from typing import List, Optional, Tuple

from parse_chat_html import parse_chat_html

# Optional: Playwright is only needed when actually fetching
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "chats.db"
HTML_DIR = BASE_DIR / "html"
AUTH_STATE_PATH = BASE_DIR / "auth.json"
CHAT_URL_BASE = "https://chatgpt.com"


def ensure_schema(conn: sqlite3.Connection) -> None:
    """Add messages table and fetched_at/html_path columns if missing."""
    cur = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='messages'"
    )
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
    try:
        conn.execute("ALTER TABLE chats ADD COLUMN fetched_at TEXT")
    except sqlite3.OperationalError:
        pass
    try:
        conn.execute("ALTER TABLE chats ADD COLUMN html_path TEXT")
    except sqlite3.OperationalError:
        pass
    conn.commit()


def get_pending_chats(conn: sqlite3.Connection, limit: Optional[int] = None) -> List[Tuple]:
    """Return (id, chat_id, url) for chats not yet fetched."""
    q = "SELECT id, chat_id, url FROM chats WHERE fetched_at IS NULL ORDER BY position"
    if limit is not None:
        q += f" LIMIT {limit}"
    return conn.execute(q).fetchall()


def save_and_import(
    conn: sqlite3.Connection,
    chat_id: str,
    html: str,
) -> int:
    """Save HTML to html/<chat_id>.html, parse messages, insert into DB; return message count."""
    HTML_DIR.mkdir(parents=True, exist_ok=True)
    path = HTML_DIR / f"{chat_id}.html"
    path.write_text(html, encoding="utf-8", errors="replace")
    messages = parse_chat_html(html)
    for m in messages:
        conn.execute(
            """
            INSERT INTO messages (chat_id, role, content, sequence, message_id, model)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                chat_id,
                m["role"],
                m["content"],
                m["sequence"],
                m.get("message_id"),
                m.get("model"),
            ),
        )
    conn.execute(
        "UPDATE chats SET fetched_at = datetime('now'), html_path = ? WHERE chat_id = ?",
        (str(path), chat_id),
    )
    conn.commit()
    return len(messages)


def fetch_one_page(page, url: str, wait_selector: str, timeout: int = 15000) -> Optional[str]:
    """Navigate to url, wait for conversation content, return page HTML or None."""
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=timeout)
        page.wait_for_selector(wait_selector, timeout=timeout)
        # Scroll to bottom so lazy content may load
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        time.sleep(0.5)
        return page.content()
    except Exception as e:
        print(f"  Error: {e}")
        return None


def run_fetcher(limit: Optional[int] = None, dry_run: bool = False, delay: float = 2.0) -> None:
    conn = sqlite3.connect(DB_PATH)
    ensure_schema(conn)
    pending = get_pending_chats(conn, limit=limit)
    if not pending:
        print("No pending chats to fetch.")
        conn.close()
        return
    print(f"Found {len(pending)} chat(s) to fetch.")
    if dry_run:
        for _, chat_id, url in pending[:20]:
            print(f"  {url}")
        if len(pending) > 20:
            print(f"  ... and {len(pending) - 20} more")
        conn.close()
        return

    if sync_playwright is None:
        print("Install Playwright: pip install playwright && playwright install chromium")
        conn.close()
        return

    HTML_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context(
            viewport={"width": 1280, "height": 900},
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        )
        if AUTH_STATE_PATH.exists():
            context.add_cookies([])  # clear then load
            context.storage_state(path=str(AUTH_STATE_PATH))
        page = context.new_page()
        # First page: if we need to log in, go to chatgpt.com and wait
        page.goto(CHAT_URL_BASE, wait_until="domcontentloaded", timeout=15000)
        need_login = "Log in" in page.content() or page.locator('a[href*="login"]').count() > 0
        if need_login:
            print("Please log in to ChatGPT in the browser window. When you're done, press Enter here.")
            input()
            context.storage_state(path=str(AUTH_STATE_PATH))
        done = 0
        for row_id, chat_id, url in pending:
            print(f"[{done + 1}/{len(pending)}] {chat_id[:8]}... ", end="", flush=True)
            html = fetch_one_page(
                page,
                url,
                wait_selector='[data-testid^="conversation-turn-"]',
                timeout=20000,
            )
            if html:
                n = save_and_import(conn, chat_id, html)
                print(f"ok ({n} messages)")
            else:
                print("skip (no content)")
            done += 1
            if done < len(pending):
                time.sleep(delay)
        browser.close()
    conn.close()
    print("Done.")


def main():
    ap = argparse.ArgumentParser(description="Fetch ChatGPT chat pages and import messages into DB")
    ap.add_argument("--limit", type=int, default=None, help="Max number of chats to fetch")
    ap.add_argument("--dry-run", action="store_true", help="Only list URLs, no browser")
    ap.add_argument("--delay", type=float, default=2.0, help="Seconds between page loads (default 2)")
    args = ap.parse_args()
    run_fetcher(limit=args.limit, dry_run=args.dry_run, delay=args.delay)


if __name__ == "__main__":
    main()
