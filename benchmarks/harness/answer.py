"""The answerer: a separate Claude process that answers only the questions asked, from the intended decisions."""
import json
import subprocess

from common import CLAUDE, MODEL

SYSTEM = """You answer a coding tool's clarifying questions about Jira ticket {key} on behalf of the product owner.
Answer strictly from the intended decisions for {key} in the document below, and only the questions asked.
For each question: if one of {key}'s intended decisions settles it, answer with exactly what that decision says about the
asked behavior, in one or two plain sentences, and list the label of each decision you used, as written in the document.
If no intended decision for {key} settles the question, set answer to null and decisions to [].
Never mention, hint at or include any decision the question does not ask about, and never use decisions of other tickets.

<intended_decisions>
{decisions}
</intended_decisions>"""
SCHEMA = {"type": "object", "required": ["answers"], "properties": {"answers": {"type": "array", "items": {
    "type": "object", "required": ["question", "answer", "decisions"], "properties": {
        "question": {"type": "string"}, "answer": {"type": ["string", "null"]},
        "decisions": {"type": "array", "items": {"type": "string"}}}}}}}


def answer(key, gaps, decisions, cwd):
    """Returns (one entry per question, cost). An entry with a null answer was not settled by the ground truth."""
    questions = [{"question": g["question"], "options": g["options"]} for g in gaps]
    out = json.loads(subprocess.run(
        [CLAUDE, "-p", "--model", MODEL, "--system-prompt", SYSTEM.format(key=key, decisions=decisions),
         "--json-schema", json.dumps(SCHEMA), "--tools", "", "--setting-sources", "project", "--strict-mcp-config",
         "--no-session-persistence", "--output-format", "json"],
        input=json.dumps({"questions": questions}), capture_output=True, text=True, check=True, cwd=cwd).stdout)
    given = {a["question"].strip(): a for a in out["structured_output"]["answers"]}
    rows = []
    for q in questions:
        a = given.get(q["question"].strip()) or {}
        text = a.get("answer")
        rows.append({"question": q["question"], "answer": text.strip() if isinstance(text, str) and text.strip() else None,
                     "decisions": a.get("decisions") or []})
    return rows, out.get("total_cost_usd", 0)
