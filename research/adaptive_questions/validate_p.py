"""Check the extracted gap sets P against the practice answer key (held out from the annotators).

For FS-01..FS-10, for each open decision in practice/tickets.json, ask the model whether some gap in P
covers it. Reports recall overall and for the decisions marked most important.
"""
import asyncio
import json
import os
import pathlib

import aq

SYS = ("Does any gap in the list ask for the same decision as the reference decision (same choice to be made, "
       "even if worded differently or narrower)? Answer with the matching gid or 'none'.")
SCHEMA = {"type": "object", "required": ["gid"], "properties": {"gid": {"type": "string"}}}


async def main():
    llm = aq.LLM(os.environ["AQ_URL"], os.environ["AQ_API_KEY"])
    tickets, gaps = aq.load_data()
    res = []
    for t in tickets:
        if t["source"] != "practice":
            continue
        gl = "\n".join(f"{g['gid']}: {g['decides']}" for g in gaps[t["id"]]["gaps"])
        for d in t["answerKey"]:
            out = await llm(SYS, f"Gaps:\n{gl}\n\nReference decision: {d['text']}", SCHEMA, max_tokens=50)
            res.append({"ticket": t["id"], "decision": d["text"], "important": d["mostImportant"],
                        "covered": out.get("gid", "none").strip().lower() != "none"})
    imp = [r for r in res if r["important"]]
    s = {"decisions": len(res), "recall": round(sum(r["covered"] for r in res) / len(res), 3),
         "importantRecall": round(sum(r["covered"] for r in imp) / len(imp), 3),
         "missed": [f"{r['ticket']}: {r['decision']}" for r in res if not r["covered"]]}
    (pathlib.Path(__file__).parent / "results" / "p_validation.json").write_text(json.dumps(s, indent=1))
    print(json.dumps(s, indent=1))


asyncio.run(main())
