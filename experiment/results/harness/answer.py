"""Isolated answerer: answers Intent's questions strictly from intended/decisions.md.
The decisions file is piped straight from git into a separate Claude process; nothing prints it."""
import json, subprocess, sys
key, gaps_file, out_file = sys.argv[1:4]
gaps = json.load(open(gaps_file))["gaps"]
decisions = subprocess.run(["git", "-C", "/home/user/Intent---Codegeist-Hackathon-Project", "show",
                            "origin/experiment:experiment/intended/decisions.md"], capture_output=True, check=True).stdout.decode()
system = f"""You answer a coding tool's clarifying questions about Jira ticket {key} on behalf of the product owner.
Answer strictly from the intended decisions for {key} in the document below, and only the questions asked.
For each question: if one of {key}'s intended decisions settles it, answer with exactly what that decision says about the
asked behavior, in one or two plain sentences, and list the label of each decision you used, as written in the document.
If no intended decision for {key} settles the question, set answer to null and decisions to [].
Never mention, hint at or include any decision the question does not ask about, and never use decisions of other tickets.

<intended_decisions>
{decisions}
</intended_decisions>"""
schema = {"type": "object", "properties": {"answers": {"type": "array", "items": {"type": "object", "properties": {
    "question": {"type": "string"}, "answer": {"type": ["string", "null"]}, "decisions": {"type": "array", "items": {"type": "string"}}},
    "required": ["question", "answer", "decisions"]}}}, "required": ["answers"]}
user = json.dumps({"questions": [{"question": g["question"], "options": g["options"]} for g in gaps]})
out = subprocess.run(["claude", "-p", "--model", "claude-sonnet-5-5", "--system-prompt", system, "--json-schema", json.dumps(schema),
                      "--setting-sources", "project", "--strict-mcp-config", "--no-session-persistence", "--tools", "",
                      "--output-format", "json"], input=user.encode(), capture_output=True, cwd="/tmp", check=True).stdout
ans = json.loads(out)["structured_output"]["answers"]
json.dump(ans, open(out_file + ".full", "w"), indent=2)
answered = [{"question": a["question"], "answer": a["answer"]} for a in ans if a.get("answer")]
json.dump(answered, open(out_file, "w"), indent=2)
print(json.dumps({"asked": len(gaps), "answered": len(answered),
                  "decisions": sorted({d for a in ans for d in (a.get("decisions") or [])})}))
