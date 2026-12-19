"""Jira Atlassian Document Format (ADF) to plain text with simple Markdown. Never produces HTML."""
from __future__ import annotations

MAX_DEPTH = 40


def _inline(node, depth: int) -> str:
    if depth > MAX_DEPTH or not isinstance(node, dict):
        return ""
    t = node.get("type")
    if t == "text":
        text = node.get("text") or ""
        if not isinstance(text, str):
            return ""
        for mark in node.get("marks") or []:
            if not isinstance(mark, dict):
                continue
            if mark.get("type") == "code":
                text = f"`{text}`"
            elif mark.get("type") == "link":
                href = (mark.get("attrs") or {}).get("href")
                if isinstance(href, str) and href and href != text:
                    text = f"{text} ({href})"
        return text
    if t == "hardBreak":
        return "\n"
    if t == "mention":
        return str((node.get("attrs") or {}).get("text") or "@someone")
    if t == "emoji":
        return str((node.get("attrs") or {}).get("text") or (node.get("attrs") or {}).get("shortName") or "")
    if t == "inlineCard":
        return str((node.get("attrs") or {}).get("url") or "")
    if t == "date":
        return str((node.get("attrs") or {}).get("timestamp") or "")
    if t == "status":
        return f"[{(node.get('attrs') or {}).get('text') or ''}]"
    return "".join(_inline(c, depth + 1) for c in node.get("content") or [])


def _block(node, depth: int, indent: str = "") -> list[str]:
    if depth > MAX_DEPTH or not isinstance(node, dict):
        return []
    t = node.get("type")
    content = node.get("content") or []
    if not isinstance(content, list):
        content = []
    if t == "doc":
        out: list[str] = []
        for c in content:
            part = _block(c, depth + 1, indent)
            if part:
                if out:
                    out.append("")
                out.extend(part)
        return out
    if t == "paragraph":
        text = "".join(_inline(c, depth + 1) for c in content)
        return [indent + l for l in text.split("\n")] if text.strip() else []
    if t == "heading":
        level = (node.get("attrs") or {}).get("level")
        level = level if isinstance(level, int) and 1 <= level <= 6 else 2
        return [indent + "#" * level + " " + "".join(_inline(c, depth + 1) for c in content)]
    if t in ("bulletList", "orderedList"):
        out = []
        for i, item in enumerate(content, 1):
            marker = f"{i}. " if t == "orderedList" else "- "
            lines = []
            for c in (item.get("content") or []) if isinstance(item, dict) else []:
                lines.extend(_block(c, depth + 2, indent + "  "))
            if lines:
                lines[0] = indent + marker + lines[0][len(indent) + 2:]
                out.extend(lines)
        return out
    if t == "codeBlock":
        lang = (node.get("attrs") or {}).get("language") or ""
        code = "".join(_inline(c, depth + 1) for c in content)
        return [indent + "```" + (lang if isinstance(lang, str) else "")] + \
            [indent + l for l in code.split("\n")] + [indent + "```"]
    if t == "blockquote":
        inner = []
        for c in content:
            inner.extend(_block(c, depth + 1))
        return [indent + "> " + l for l in inner]
    if t == "rule":
        return [indent + "---"]
    if t == "table":
        out = []
        for row in content:
            cells = []
            for cell in (row.get("content") or []) if isinstance(row, dict) else []:
                parts = []
                for c in (cell.get("content") or []) if isinstance(cell, dict) else []:
                    parts.extend(_block(c, depth + 3))
                cells.append(" ".join(p.strip() for p in parts))
            out.append(indent + "| " + " | ".join(cells) + " |")
        return out
    if t in ("panel", "expand", "nestedExpand", "layoutSection", "layoutColumn", "listItem", "taskList",
             "decisionList", "taskItem", "decisionItem"):
        out = []
        title = (node.get("attrs") or {}).get("title")
        if isinstance(title, str) and title:
            out.append(indent + title)
        for c in content:
            if isinstance(c, dict) and c.get("type") == "text":
                out.append(indent + _inline(c, depth + 1))
            else:
                out.extend(_block(c, depth + 1, indent))
        return out
    if t in ("mediaSingle", "mediaGroup", "media"):
        return [indent + "[attachment]"]
    text = _inline(node, depth)
    return [indent + text] if text.strip() else []


def to_text(adf) -> str:
    """Converts an ADF document (or a plain string) to text. Unknown nodes keep their text."""
    if adf is None:
        return ""
    if isinstance(adf, str):
        return adf
    if not isinstance(adf, dict):
        return ""
    return "\n".join(_block(adf, 0)).strip()
