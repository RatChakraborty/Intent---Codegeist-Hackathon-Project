"""Isolated grader for practice question quality (addendum D.1). The answer key goes straight into a separate
Claude process; this script prints only the per-ticket verdict counts."""
import json, subprocess, sys
P = "/home/user/Intent---Codegeist-Hackathon-Project/practice"; S = "/tmp/claude-0/s/118263121475/scratchpad/exp/practice"
key_text = open(f"{P}/answer_key.md").read(); ctx = open(f"{P}/context.md").read()
schema = {"type": "object", "properties": {
    "questions": {"type": "array", "items": {"type": "object", "properties": {
        "question": {"type": "string"}, "good": {"type": "boolean"}, "reason": {"type": "string"}},
        "required": ["question", "good", "reason"]}},
    "markedDecisionAsked": {"type": ["boolean", "null"]}}, "required": ["questions", "markedDecisionAsked"]}
out = {}
for n in range(1, 13):
    k = f"FS-{n:02d}"
    ticket = json.load(open(f"{S}/{k}.json")); gaps = json.load(open(f"{S}/gaps-{k}.json"))["gaps"]
    system = f"""You grade clarifying questions that a tool asked about ticket {k} before implementation.
A question is good only if it hits a real open decision for {k} in the answer key, its options lead to different code,
and neither the ticket nor the project context already answers it. Asking about anything the key lists as settled is bad.
If the key says {k} is complete, every question is bad. Set markedDecisionAsked to whether any question asks about the
decision the key marks as most important for {k} (null if {k} has no marked decision). Grade strictly by the key.

<answer_key>
{key_text}
</answer_key>

<project_context>
{ctx}
</project_context>"""
    user = json.dumps({"ticket": ticket, "questions": gaps})
    r = subprocess.run(["claude", "-p", "--model", "claude-sonnet-5-5", "--system-prompt", system, "--json-schema", json.dumps(schema),
                        "--setting-sources", "project", "--strict-mcp-config", "--no-session-persistence", "--tools", "",
                        "--output-format", "json"], input=user.encode(), capture_output=True, cwd="/tmp", check=True).stdout
    g = json.loads(r)["structured_output"]; out[k] = g
    print(k, "questions", len(gaps), "good", sum(q["good"] for q in g["questions"]), "marked asked", g["markedDecisionAsked"], flush=True)
json.dump(out, open(f"{S}/grades.json", "w"), indent=2)
