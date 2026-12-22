"""Jira Atlassian Document Format (ADF) to plain text with light Markdown. Standard library only.

Never produces HTML: the page inserts the result with textContent.
"""
from __future__ import annotations


def _inline(nodes) -> str:
    out = []
    for n in nodes or []:
        if not isinstance(n, dict):
            continue
        t = n.get("type")
        if t == "text":
            text = str(n.get("text", ""))
            for m in n.get("marks") or []:
                kind = m.get("type") if isinstance(m, dict) else None
                if kind == "code":
                    text = f"`{text}`"
                elif kind == "strong":
                    text = f"**{text}**"
                elif kind == "em":
                    text = f"*{text}*"
                elif kind == "link":
                    href = str((m.get("attrs") or {}).get("href", ""))
                    if href and href != text:
                        text = f"{text} ({href})"
            out.append(text)
        elif t == "hardBreak":
            out.append("\n")
        elif t in ("mention", "emoji", "date", "status", "inlineCard"):
            attrs = n.get("attrs") or {}
            out.append(str(attrs.get("text") or attrs.get("shortName") or attrs.get("url") or
                           attrs.get("timestamp") or ""))
        else:
            out.append(_inline(n.get("content")))
    return "".join(out)


def _block(node, depth: int = 0) -> list[str]:
    if not isinstance(node, dict):
        return []
    t = node.get("type")
    content = node.get("content") or []
    if t == "paragraph":
        return [_inline(content), ""]
    if t == "heading":
        level = int((node.get("attrs") or {}).get("level", 1) or 1)
        return ["#" * max(1, min(level, 6)) + " " + _inline(content), ""]
    if t in ("bulletList", "orderedList"):
        lines = []
        for i, item in enumerate(content, 1):
            marker = f"{i}." if t == "orderedList" else "-"
            inner = []
            for child in (item.get("content") or []) if isinstance(item, dict) else []:
                inner.extend(x for x in _block(child, depth + 1) if x != "")
            if inner:
                lines.append("  " * depth + f"{marker} {inner[0].lstrip()}")
                lines.extend(inner[1:])
        return lines + ([""] if depth == 0 else [])
    if t == "codeBlock":
        lang = (node.get("attrs") or {}).get("language") or ""
        return ["```" + str(lang), _inline(content), "```", ""]
    if t == "blockquote":
        inner = []
        for child in content:
            inner.extend(_block(child, depth))
        return ["> " + x if x else "" for x in inner]
    if t == "rule":
        return ["---", ""]
    if t == "table":
        rows = []
        for row in content:
            cells = []
            for cell in (row.get("content") or []) if isinstance(row, dict) else []:
                parts = []
                for child in cell.get("content") or []:
                    parts.extend(x for x in _block(child) if x)
                cells.append(" ".join(parts))
            rows.append("| " + " | ".join(cells) + " |")
        return rows + [""]
    if t in ("panel", "expand", "nestedExpand", "layoutSection", "layoutColumn", "doc"):
        lines = []
        for child in content:
            lines.extend(_block(child, depth))
        return lines
    if t in ("mediaSingle", "mediaGroup", "media"):
        return ["[attachment]", ""]
    text = _inline(content)
    return [text, ""] if text else []


def to_text(doc) -> str:
    """Converts an ADF document (or a plain string) to text."""
    if doc is None:
        return ""
    if isinstance(doc, str):
        return doc
    lines = _block(doc if doc.get("type") == "doc" else {"type": "doc", "content": [doc]})
    text = "\n".join(lines)
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")
    return text.strip()
