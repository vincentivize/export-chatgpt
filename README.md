# Export ChatGPT chats (no official export)

Build a local SQLite database of your ChatGPT conversations and messages by visiting each chat URL and saving/parsing the HTML. Useful when official data export isn’t available (e.g. Business plan).

## Setup

1. **Build the chats list** (from your sidebar/links export):
   ```bash
   python build_chat_db.py
   ```
   This creates `chats.db` with one row per conversation (from `ChatGPT Links.rtf`).

2. **Install Playwright** (for automated fetching):
   ```bash
   pip install -r requirements.txt
   playwright install chromium
   ```

## Fetching chat content

Run the fetcher (browser will open):

```bash
python fetch_chats.py
```

- **First run:** Log in to ChatGPT in the opened browser when prompted, then press Enter. Your session is saved to `auth.json` for next runs.
- The script visits each chat URL, waits for the conversation to load, saves the page to `html/<chat_id>.html`, parses messages, and inserts them into `messages` in the DB.
- **Resume:** It only fetches chats where `fetched_at` is NULL, so you can stop and restart anytime.
- **Rate limiting:** 2 seconds between pages by default; use `--delay 3` to slow down.

**Options:**

- `--limit N` — fetch only the next N chats (e.g. `--limit 10`).
- `--dry-run` — print which URLs would be fetched, no browser.
- `--delay N` — seconds between page loads (default 2).

## Importing already-saved HTML

If you have saved chat pages (e.g. “Save As” or from another tool):

- Put them in the `html/` folder as `<chat_id>.html` (UUID = chat ID from the URL), or
- Run:
  ```bash
  python import_saved_html.py path/to/saved_chat.html
  ```
  The script will try to detect the chat ID from the saved page.

To (re)import everything in `html/`:

```bash
python import_saved_html.py
```

## Dates (when the chat started)

We don’t get dates from the RTF or from the saved HTML. **ChatGPT conversation IDs encode an approximate creation time** in the first 32 bits (first 8 hex chars) of the UUID. The project uses that to set:

- **created_at** – approximate “chat started at” (UTC, ISO8601)
- **updated_at** – same as `created_at` when we only have the UUID (no per-message timestamps)

- **New DBs:** `build_chat_db.py` now fills these when creating the DB.
- **Existing DBs:** run once:
  ```bash
  python backfill_chat_dates.py
  ```

Message-level timestamps are not available from the current HTML; if they appear in a future ChatGPT page structure, the parser can be extended.

## Database schema

- **chats:** `id`, `chat_id`, `name`, `url`, `position`, `created_at`, `updated_at`, `fetched_at`, `html_path`
- **messages:** `id`, `chat_id` (FK), `role` (`user`/`assistant`), `content`, `sequence`, `message_id`, `model`

Example queries:

```bash
# Count messages per chat
sqlite3 chats.db "SELECT c.name, COUNT(m.id) FROM chats c LEFT JOIN messages m ON c.chat_id = m.chat_id GROUP BY c.chat_id LIMIT 20;"

# Search message content
sqlite3 chats.db "SELECT c.name, m.role, substr(m.content,1,80) FROM messages m JOIN chats c ON c.chat_id = m.chat_id WHERE m.content LIKE '%export%' LIMIT 10;"

# Chats by date (created_at from conversation UUID)
sqlite3 chats.db "SELECT created_at, name FROM chats WHERE created_at IS NOT NULL ORDER BY created_at DESC LIMIT 10;"
```

## Files

| File | Purpose |
|------|--------|
| `build_chat_db.py` | Build `chats.db` from `ChatGPT Links.rtf` (includes created_at from UUID) |
| `backfill_chat_dates.py` | Backfill created_at/updated_at for existing DB from conversation IDs |
| `chat_dates.py` | Derive approximate creation time from ChatGPT conversation UUID |
| `fetch_chats.py` | Playwright: visit each chat URL, save HTML, parse and store messages |
| `parse_chat_html.py` | Parse saved ChatGPT HTML into message list |
| `import_saved_html.py` | Import messages from existing HTML files into the DB |
| `chats.db` | SQLite DB (chats + messages) |
| `html/<chat_id>.html` | Saved page per chat |
| `auth.json` | Playwright auth state (login session); add to `.gitignore` if you use git |

## Publish on GitHub

The repo is ready to push. **Create the repository on GitHub first**, then:

```bash
cd /path/to/export-chatgpt
git remote add origin https://github.com/YOUR_USERNAME/export-chatgpt.git
git branch -M main
git push -u origin main
```

Or with SSH: `git@github.com:YOUR_USERNAME/export-chatgpt.git`.

1. On GitHub: **New repository** → name e.g. `export-chatgpt` → **Create repository** (do not add README or .gitignore).
2. Run the commands above with your username and repo name.

`.gitignore` already excludes `auth.json`, `chats.db`, `html/`, and your `ChatGPT Links.rtf` / `Export ChatGPT DataAll.html` so personal data is not committed.
