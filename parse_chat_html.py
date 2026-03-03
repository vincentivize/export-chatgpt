#!/usr/bin/env python3
"""
Parse a saved ChatGPT chat HTML page and extract messages (user/assistant turns).
Returns a list of dicts: role, content, message_id, model, sequence.
"""
import re
from pathlib import Path
from typing import Optional


def parse_chat_html(html: str) -> list[dict]:
    """
    Extract conversation turns from ChatGPT saved HTML.
    Each turn has: role ('user' | 'assistant'), content (text), message_id, model (optional), sequence.
    """
    messages = []
    # Match each conversation turn: data-testid="conversation-turn-N" and data-turn="user" or "assistant"
    # Then capture content - user has .whitespace-pre-wrap, assistant has .markdown.prose with <p> etc.
    turn_pattern = re.compile(
        r'data-testid="conversation-turn-(\d+)"[^>]*data-turn="(user|assistant)"'
        r'(?:[^>]*data-message-id="([^"]*)")?'
        r'(?:[^>]*data-message-model-slug="([^"]*)")?'
        r'[^>]*>.*?'
        r'(?:data-message-author-role="(?:user|assistant)")[^>]*>'
        r'(.*?)'
        r'(?=</article>|data-testid="conversation-turn-|\Z)',
        re.DOTALL,
    )
    # Simpler: find turn blocks by splitting on conversation-turn and then parsing each block
    parts = re.split(r'data-testid="conversation-turn-(\d+)"[^>]*data-turn="(user|assistant)"', html)
    if len(parts) < 2:
        return messages
    # parts[0] is preamble, then (num, role), content, (num, role), content, ...
    i = 1
    seq = 0
    while i + 2 <= len(parts):
        turn_num, role = parts[i], parts[i + 1]
        block = parts[i + 2] if i + 2 < len(parts) else ""
        i += 3

        message_id = None
        model = None
        mid = re.search(r'data-message-id="([^"]*)"', block)
        if mid:
            message_id = mid.group(1)
        mdl = re.search(r'data-message-model-slug="([^"]*)"', block)
        if mdl:
            model = mdl.group(1) or None

        content = _extract_turn_content(block, role)
        if content is None and role == "user":
            content = ""
        if content is not None:
            messages.append({
                "sequence": seq,
                "role": role,
                "content": content.strip(),
                "message_id": message_id,
                "model": model,
            })
            seq += 1
    return messages


def _extract_turn_content(block: str, role: str) -> Optional[str]:
    """Get plain text content from a turn block."""
    if role == "user":
        m = re.search(r'<div[^>]*class="[^"]*whitespace-pre-wrap[^"]*"[^>]*>(.*?)</div>', block, re.DOTALL)
        if m:
            return _strip_html(m.group(1))
        # Fallback: any div with whitespace-pre-wrap
        m = re.search(r'whitespace-pre-wrap[^>]*>([^<]*)</div>', block)
        if m:
            return m.group(1).strip()
        return None
    # assistant: content is in .markdown.prose or in <p data-start=...>, multiple paragraphs
    # Get the inner part of the message div (after data-message-author-role)
    inner = block
    # Strip script/style and get text from prose/message area
    inner = re.sub(r'<script[^>]*>.*?</script>', '', inner, flags=re.DOTALL)
    inner = re.sub(r'<style[^>]*>.*?</style>', '', inner, flags=re.DOTALL)
    # Find markdown prose container or first substantial text block
    m = re.search(r'class="[^"]*markdown[^"]*prose[^"]*"[^>]*>(.*?)(?=</div>\s*</div>\s*</div>\s*<div class="z-0 flex|</article>|$)', inner, re.DOTALL)
    if m:
        return _strip_html(m.group(1))
    # Fallback: all <p data-start=...>...</p> in this block
    paras = re.findall(r'<p\s+data-start="[^"]*"[^>]*>(.*?)</p>', block, re.DOTALL)
    if paras:
        return "\n\n".join(_strip_html(p) for p in paras)
    # Last resort: any div with class containing "text-message" or similar, get text
    return _strip_html(block[:8000]) if block.strip() else None


def _strip_html(html: str) -> str:
    """Remove tags and decode entities."""
    text = re.sub(r'<[^>]+>', ' ', html)
    text = re.sub(r'\s+', ' ', text)
    text = text.replace('&nbsp;', ' ').replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>').replace('&quot;', '"')
    return text.strip()


def parse_chat_file(path: Path) -> list[dict]:
    """Read HTML file and return parsed messages."""
    html = path.read_text(encoding="utf-8", errors="replace")
    return parse_chat_html(html)


if __name__ == "__main__":
    import sys
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("Export ChatGPT DataAll.html")
    if not path.exists():
        print("Usage: parse_chat_html.py <path-to-saved-chat.html>")
        sys.exit(1)
    msgs = parse_chat_file(path)
    for m in msgs:
        print(f"[{m['role']}] ({m['sequence']}) {m['content'][:80]}...")
    print(f"\nTotal: {len(msgs)} messages")
