"""Collect tickets with provenance into data/tickets.jsonl.

Sources:
  practice  - practice/tickets.json FS-01..FS-10 (fictional FitSlot project, written for this repo).
              FS-11/12 are complete tickets with no open decisions and are left out.
  apache    - public issues from issues.apache.org/jira (Apache Software Foundation, public REST API,
              no login). New Feature / Improvement issues with a 250-1400 character description.
DEMO-1 is not included: its text is not in the repository and the Jira API token did not authenticate.
"""
import json
import pathlib
import re
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = pathlib.Path(__file__).parent / "data" / "tickets.jsonl"
PROJECTS = ["KAFKA", "FLINK", "SOLR", "NIFI", "CASSANDRA", "IGNITE", "HIVE", "AMBARI"]
PER_PROJECT = 4


def practice():
    d = json.loads((ROOT / "practice" / "tickets.json").read_text())
    for t in d["tickets"]:
        if t["complete"]:
            continue
        yield {"id": t["key"], "source": "practice", "url": f"practice/tickets/{t['key']}.md",
               "title": t["title"], "description": t["description"], "context": "practice/context.md",
               "answerKey": t["openDecisions"]}


def clean(s):
    s = re.sub(r"\{code[^}]*\}.*?\{code\}", "[code]", s or "", flags=re.S)
    s = re.sub(r"\{noformat\}.*?\{noformat\}", "[text]", s, flags=re.S)
    s = re.sub(r"\[([^|\]]+)\|[^\]]+\]", r"\1", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def apache():
    for p in PROJECTS:
        jql = (f'project = {p} AND issuetype in ("New Feature", Improvement) AND created >= 2023-01-01 '
               'AND description is not EMPTY ORDER BY created DESC')
        q = urllib.parse.urlencode({"jql": jql, "maxResults": 60, "fields": "summary,description,issuetype,created"})
        req = urllib.request.Request(f"https://issues.apache.org/jira/rest/api/2/search?{q}",
                                     headers={"User-Agent": "research-script", "Accept": "application/json"})
        data = json.load(urllib.request.urlopen(req, timeout=30))
        n = 0
        for it in data["issues"]:
            desc = clean(it["fields"]["description"])
            if not 250 <= len(desc) <= 1400 or desc.count("[code]") > 1:
                continue
            yield {"id": it["key"], "source": "apache-jira", "url": f"https://issues.apache.org/jira/browse/{it['key']}",
                   "title": it["fields"]["summary"], "description": desc, "context": None, "answerKey": None,
                   "issueType": it["fields"]["issuetype"]["name"], "created": it["fields"]["created"][:10]}
            n += 1
            if n == PER_PROJECT:
                break
        time.sleep(1)


if __name__ == "__main__":
    rows = list(practice()) + list(apache())
    OUT.write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(len(rows), {s: sum(r["source"] == s for r in rows) for s in ("practice", "apache-jira")})
