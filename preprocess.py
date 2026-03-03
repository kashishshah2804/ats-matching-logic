from __future__ import annotations
import re
from typing import List, Tuple

BULLET_CHARS = ["•", "·", "●", "◦", "▪", "‣", "⁃", "–", "—", "-", "*", "+", "➤", "→", "»", "▸", "▶"]

BULLET_RE = re.compile(r"^\s*(?:[-*+•●▪‣⁃–—]|(?:\d+[\.\)]))\s+")
URL_RE = re.compile(r"(https?://\S+|www\.\S+)", re.IGNORECASE)

def normalize_bullets(line: str) -> str:
    if not line:
        return ""
    l = line.rstrip()
    # Convert common arrow bullets to standard bullet marker
    for ch in ["➤", "→", "»", "▸", "▶"]:
        if l.lstrip().startswith(ch):
            l = "• " + l.lstrip()[len(ch):].lstrip()
    # Convert unicode heavy bullets to •
    for ch in ["●", "▪", "‣", "⁃", "·", "◦"]:
        if l.lstrip().startswith(ch):
            l = "• " + l.lstrip()[len(ch):].lstrip()
    # Normalize numbered bullets "1." "2)" to •
    l = re.sub(r"^\s*\d+[\.\)]\s+", "• ", l)
    return l

def _is_bullet(line: str) -> bool:
    return bool(BULLET_RE.match(line or ""))

def _looks_like_hard_break(prev: str, cur: str) -> bool:
    # If prev ends with a colon or is a bullet, do not join
    if not prev or not cur:
        return True
    if _is_bullet(prev) or _is_bullet(cur):
        return True
    if prev.rstrip().endswith((".", ":", ";")):
        return True
    # URLs should not be joined
    if URL_RE.search(prev) or URL_RE.search(cur):
        return True
    return False

def join_wrapped_lines(lines: List[str]) -> List[str]:
    """
    Fix PDF line-wrap artifacts:
    - Join non-bullet lines that are likely wrapped mid-sentence.
    - Keep bullets as separate lines.
    """
    out: List[str] = []
    buf = ""

    def flush():
        nonlocal buf
        if buf.strip():
            out.append(buf.strip())
        buf = ""

    for raw in lines:
        l = normalize_bullets(raw.strip())
        if not l:
            flush()
            out.append("")  # keep paragraph break marker
            continue

        if not buf:
            buf = l
            continue

        # join if previous line doesn't look like a hard break and current line begins lowercase
        begins_lower = bool(re.match(r"^[a-z(]", l))
        if (not _looks_like_hard_break(buf, l)) and begins_lower:
            buf = (buf.rstrip("-") + " " + l).strip()
        else:
            flush()
            buf = l

    flush()
    # Collapse multiple blanks to single blank
    cleaned: List[str] = []
    for l in out:
        if l == "" and (cleaned and cleaned[-1] == ""):
            continue
        cleaned.append(l)
    return cleaned

def normalize_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\u00a0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    lines = [ln.rstrip() for ln in text.splitlines()]
    lines = join_wrapped_lines(lines)
    return "\n".join(lines).strip()
