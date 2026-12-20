import adf


def test_adf_basic():
    doc = {"type": "doc", "version": 1, "content": [
        {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Goal"}]},
        {"type": "paragraph", "content": [
            {"type": "text", "text": "POST to "},
            {"type": "text", "text": "the hook", "marks": [{"type": "link", "attrs": {"href": "https://x.example"}}]},
            {"type": "hardBreak"}, {"type": "text", "text": "now", "marks": [{"type": "strong"}]}]},
        {"type": "bulletList", "content": [
            {"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "one"}]}]},
            {"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "two"}]}]}]},
        {"type": "codeBlock", "attrs": {"language": "py"}, "content": [{"type": "text", "text": "print(1)"}]},
    ]}
    text = adf.to_text(doc)
    assert "## Goal" in text
    assert "the hook (https://x.example)" in text and "**now**" in text
    assert "- one\n- two" in text
    assert "```py\nprint(1)\n```" in text


def test_adf_no_html_and_robust():
    doc = {"type": "doc", "content": [{"type": "paragraph", "content": [{"type": "text", "text": "<script>x</script>"}]},
                                      {"type": "mystery", "content": [{"type": "text", "text": "kept"}]}, "junk"]}
    text = adf.to_text(doc)
    assert "<script>x</script>" in text and "kept" in text  # left as text; the page inserts with textContent
    assert adf.to_text(None) == "" and adf.to_text("plain") == "plain"
