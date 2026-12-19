import adf


def doc(*content):
    return {"type": "doc", "version": 1, "content": list(content)}


def p(*inline):
    return {"type": "paragraph", "content": list(inline)}


def text(s, marks=None):
    n = {"type": "text", "text": s}
    if marks:
        n["marks"] = marks
    return n


def test_paragraphs_headings_lists_code_links():
    d = doc(
        {"type": "heading", "attrs": {"level": 2}, "content": [text("Goal")]},
        p(text("Send "), text("updates", [{"type": "code"}]), text(" to "),
          text("the docs", [{"type": "link", "attrs": {"href": "https://example.com/d"}}])),
        {"type": "bulletList", "content": [
            {"type": "listItem", "content": [p(text("first"))]},
            {"type": "listItem", "content": [p(text("second"))]}]},
        {"type": "orderedList", "content": [{"type": "listItem", "content": [p(text("one"))]}]},
        {"type": "codeBlock", "attrs": {"language": "python"}, "content": [text("print(1)\nprint(2)")]},
    )
    out = adf.to_text(d)
    assert "## Goal" in out
    assert "Send `updates` to the docs (https://example.com/d)" in out
    assert "- first\n- second" in out
    assert "1. one" in out
    assert "```python\nprint(1)\nprint(2)\n```" in out


def test_unknown_nodes_keep_text_and_html_is_not_interpreted():
    d = doc({"type": "mysteryBlock", "content": [text("<script>alert(1)</script>")]},
            p({"type": "hardBreak"}, text("after")), {"type": "mediaSingle", "content": []})
    out = adf.to_text(d)
    assert "<script>alert(1)</script>" in out  # kept as text; the page inserts it with textContent
    assert "[attachment]" in out


def test_bad_input():
    assert adf.to_text(None) == ""
    assert adf.to_text("plain") == "plain"
    assert adf.to_text({"type": "doc", "content": "nope"}) == ""
    deep = text("x")
    for _ in range(200):
        deep = {"type": "paragraph", "content": [deep]}
    adf.to_text(doc(deep))  # no recursion error
