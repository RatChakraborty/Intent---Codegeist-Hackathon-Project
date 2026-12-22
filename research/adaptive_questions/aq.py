"""Adaptive question styles: engine for the experiment (see README.md and FRAMES.md).

One run = one simulated user (persona) x one condition x one seed, going through every ticket in a
seeded order. For each ticket, up to MAX_ROUNDS rounds of: the Asker finds open decisions (the
production GAPS_PROMPT), each question is rendered in a style (the arm), the simulated user answers,
and the grader marks which gaps in P are now filled. The condition decides the style:

  baseline  - always `options`, the production style (question, 2-3 options, a recommendation)
  random    - a uniformly random style per question (control: variety without learning)
  adaptive  - Thompson sampling per user over (gap type, style), updated from the grader's credit
  scenario  - always `scenario` (follow-up: the best fixed style found by the first run)
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import pathlib
import random
import re
import sqlite3

import numpy as np
from openai import AsyncOpenAI

HERE = pathlib.Path(__file__).parent
ROOT = HERE.parents[1]
MODEL = "qwen3-14b"
MAX_ROUNDS = 3
MAX_QUESTIONS = 5
CLOSED = 0.9
TYPES = ["actor", "scope", "condition", "quantity", "timing", "failure", "outcome"]
ARMS = ["options", "yesno", "assume", "open", "scenario"]
CONDITIONS = ["baseline", "random", "adaptive", "scenario"]

# --------------------------------------------------------------------------- LLM client with cache


class LLM:
    def __init__(self, url: str, key: str, concurrency: int = 64):
        self.client = AsyncOpenAI(base_url=url.rstrip("/") + "/v1", api_key=key, timeout=600, max_retries=6)
        self.sem = asyncio.Semaphore(concurrency)
        (HERE / "cache").mkdir(exist_ok=True)
        self.db = sqlite3.connect(HERE / "cache" / "llm.sqlite")
        self.db.execute("create table if not exists c (k text primary key, v text)")
        self.calls = 0
        self.hits = 0

    async def __call__(self, system: str, user: str, schema: dict | None = None, temperature: float = 0.0,
                       seed: int = 0, max_tokens: int = 1200) -> str | dict:
        payload = json.dumps([MODEL, system, user, schema, temperature, seed, max_tokens], sort_keys=True)
        k = hashlib.sha256(payload.encode()).hexdigest()
        row = self.db.execute("select v from c where k=?", (k,)).fetchone()
        if row:
            self.hits += 1
            out = row[0]
        else:
            kw = {}
            if schema:
                kw["response_format"] = {"type": "json_schema", "json_schema": {"name": "out", "schema": schema}}
            async with self.sem:
                for attempt in range(3):
                    r = await self.client.chat.completions.create(
                        model=MODEL, temperature=temperature, seed=seed, max_tokens=max_tokens,
                        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                        extra_body={"chat_template_kwargs": {"enable_thinking": False}}, **kw)
                    out = r.choices[0].message.content or ""
                    if not schema:
                        break
                    try:
                        json.loads(out)
                        break
                    except json.JSONDecodeError:
                        seed += 1000
            self.calls += 1
            self.db.execute("insert or replace into c values (?,?)", (k, out))
            self.db.commit()
        if schema:
            try:
                return json.loads(out)
            except json.JSONDecodeError:
                return {}
        return out.strip()


# --------------------------------------------------------------------------- data


def load_jsonl(p):
    return [json.loads(l) for l in pathlib.Path(p).read_text().splitlines() if l.strip()]


def load_data():
    tickets = {t["id"]: t for t in load_jsonl(HERE / "data" / "tickets.jsonl")}
    gaps = {}
    for part in sorted((HERE / "data").glob("gaps_part*.jsonl")):
        for g in load_jsonl(part):
            gaps[g["id"]] = g
    ctx = (ROOT / "practice" / "context.md").read_text()
    for t in tickets.values():
        t["contextText"] = ctx if t.get("context") == "practice/context.md" else None
    return [tickets[k] for k in tickets if k in gaps], gaps


def gaps_prompt() -> str:
    src = (ROOT / "src" / "prompts" / "gaps.ts").read_text()
    return re.search(r"GAPS_PROMPT = `(.*?)`;", src, re.S).group(1)


# --------------------------------------------------------------------------- Asker (production prompt)

ASK_SCHEMA = {
    "type": "object", "required": ["gaps"],
    "properties": {"gaps": {"type": "array", "maxItems": 8, "items": {
        "type": "object", "required": ["question", "options", "why", "recommended", "type"],
        "properties": {"question": {"type": "string"}, "options": {"type": "array", "items": {"type": "string"},
                                                                   "minItems": 2, "maxItems": 3},
                       "why": {"type": "string"}, "recommended": {"type": "integer"},
                       "type": {"type": "string", "enum": TYPES}}}}}}
ASK_EXTRA = ("\nAlso label each gap with its type: actor (who triggers or may do it), scope (which items or "
             "cases), condition (when it applies), quantity (limits, amounts), timing (when, how long, order), "
             "failure (errors, conflicts, the negative path) or outcome (resulting state, what is stored or shown).")
FOLLOW_UP = ("\nThe input includes earlier rounds: the questions asked and the person's answers. Ask only about "
             "decisions that are still open or were answered unclearly. Do not repeat a question that was "
             "answered. If nothing important is open, return no gaps.")


def ticket_input(t, rounds=None):
    d = {"ticket": {"key": t["id"], "summary": t["title"], "description": t["description"]}, "rules": []}
    if t["contextText"]:
        d["projectContext"] = t["contextText"]
    if rounds:
        d["earlierRounds"] = [{"questions": [q["text"] for q in r["questions"]], "answer": r["answer"]}
                              for r in rounds]
    return json.dumps(d, ensure_ascii=False)


async def ask(llm, t, rounds):
    system = gaps_prompt() + ASK_EXTRA + (FOLLOW_UP if rounds else "")
    out = await llm(system, ticket_input(t, rounds), ASK_SCHEMA)
    qs = []
    for g in (out.get("gaps") or [])[:MAX_QUESTIONS]:
        opts = [o for o in g.get("options", []) if o][:3]
        if len(opts) < 2 or not g.get("question"):
            continue
        rec = g.get("recommended", 0)
        g["recommended"] = rec if isinstance(rec, int) and 0 <= rec < len(opts) else 0
        g["options"] = opts
        g["type"] = g.get("type") if g.get("type") in TYPES else "scope"
        qs.append(g)
    return qs


# --------------------------------------------------------------------------- styles (arms)

SCENARIO_SYS = ("Rewrite a product question as one short, concrete scenario a person can react to: a specific "
                "user doing a specific thing, then 'What should happen?' Keep the decision the same, do not "
                "suggest an answer, do not list options. One or two sentences. Output only the rewritten question.")


async def render(llm, t, g, arm):
    rec = g["options"][g["recommended"]]
    if arm == "options":
        opts = " ".join(f"({i + 1}) {o}" for i, o in enumerate(g["options"]))
        return f"{g['question']} Options: {opts}. Recommended: ({g['recommended'] + 1}). Why it matters: {g['why']}"
    if arm == "yesno":
        return f"{g['question']} Should we go with: {rec}? (yes/no)"
    if arm == "assume":
        return f"On \"{g['question']}\": unless you say otherwise, I'll assume: {rec}."
    if arm == "open":
        return g["question"]
    return await llm(SCENARIO_SYS, f"Ticket: {t['title']}\nQuestion: {g['question']}", max_tokens=200)


# --------------------------------------------------------------------------- simulated users

PERSONAS = {
    "terse": "A very busy senior engineer. Replies in a few words per question, often just 'yes', 'no', a "
             "number or a short phrase. Never explains. If a question needs several things decided at once, "
             "gives a vague one- or two-word answer.",
    "rambler": "A product manager who thinks out loud. Writes long paragraphs mixing background, opinions and "
               "the actual decision, and sometimes drifts off and forgets to answer one of the questions.",
    "deferrer": "A busy team lead who trusts the team and dislikes choosing. When a question comes with a "
                "recommended option or a stated assumption, goes along with it unless it is clearly the "
                "opposite of what they decided. When a question is open-ended, often answers 'whatever is "
                "standard' unless the question is concrete enough that the answer is obvious to them.",
    "storyteller": "A non-technical founder who thinks in customer situations. Abstract policy questions get "
                   "vague, hand-wavy answers; when a question describes a specific situation, answers clearly "
                   "and specifically.",
    "literal": "A precise engineer. Answers exactly what is asked and nothing more. If one question bundles two "
               "decisions, answers only the first. When given numbered options, picks one by number.",
    "skimmer": "Reads on a phone between meetings. Answers the first two questions properly, then gives very "
               "short or no answers to the rest. Prefers questions that can be answered in a word.",
}

PERSONA_SYS = (
    "You are role-playing a person who wrote or owns a Jira ticket, answering a developer's questions about it. "
    "This is a simulation for research. Stay in character:\n{persona}\n\n"
    "Your private decisions about this ticket are listed below. They are what you actually want. Use them to "
    "answer, in your own manner and words. Do not volunteer decisions nobody asked about. If a question is "
    "about something not in your list, answer as your character would when they have no strong view. "
    "Never mention this list or that you are simulated. Write only your reply message.\n\nYour decisions:\n{decisions}")


def intents(gaps, persona, seed):
    rng = random.Random(f"{gaps['id']}|{persona}|{seed}")
    return {g["gid"]: rng.choice(g["example_answers"]) for g in gaps["gaps"]}


async def answer(llm, t, gaps, intent, persona, seed, rounds, questions):
    decisions = "\n".join(f"- {g['decides']}: {intent[g['gid']]}" for g in gaps["gaps"])
    convo = "".join(f"Earlier questions:\n" + "\n".join(f"{i + 1}. {q['text']}" for i, q in enumerate(r["questions"]))
                    + f"\nYour earlier reply: {r['answer']}\n\n" for r in rounds)
    user = (f"Ticket: {t['title']}\n{t['description']}\n\n{convo}The developer now asks:\n"
            + "\n".join(f"{i + 1}. {q['text']}" for i, q in enumerate(questions)))
    return await llm(PERSONA_SYS.format(persona=PERSONAS[persona], decisions=decisions), user,
                     temperature=0.7, seed=seed, max_tokens=700)


# --------------------------------------------------------------------------- grader

GRADE_SYS = (
    "You grade a requirements conversation. For each decision (gap) listed, decide from the person's replies "
    "only whether the decision is now made:\n"
    "- filled: a reply clearly states the choice, or clearly accepts an offered option or assumption\n"
    "- partial: a reply narrows it but leaves a real choice open\n"
    "- open: not answered, vague ('whatever', 'up to you'), or only the question mentions it\n"
    "Silence after 'unless you say otherwise' does not count as acceptance; an explicit 'fine', 'ok', 'yes' does.\n"
    "For filled or partial gaps give: the reply's round and question number that settled it (q is 1-based, "
    "0 if it cannot be tied to one question), the decision stated, and whether it agrees with the person's "
    "intended decision (given for reference only; never use it to decide the status).")
GRADE_SCHEMA = {
    "type": "object", "required": ["gaps"],
    "properties": {"gaps": {"type": "array", "items": {
        "type": "object", "required": ["gid", "status", "round", "q", "stated", "agrees"],
        "properties": {"gid": {"type": "string"}, "status": {"type": "string", "enum": ["filled", "partial", "open"]},
                       "round": {"type": "integer"}, "q": {"type": "integer"}, "stated": {"type": "string"},
                       "agrees": {"type": "boolean"}}}}}}


async def grade(llm, gaps, intent, rounds):
    gl = "\n".join(f"{g['gid']}: {g['decides']} (intended: {intent[g['gid']]})" for g in gaps["gaps"])
    conv = "\n\n".join(f"Round {i + 1} questions:\n" + "\n".join(f"{j + 1}. {q['text']}" for j, q in enumerate(r["questions"]))
                       + f"\nRound {i + 1} reply:\n{r['answer']}" for i, r in enumerate(rounds))
    out = await llm(GRADE_SYS, f"Gaps:\n{gl}\n\nConversation:\n{conv}", GRADE_SCHEMA, max_tokens=1500)
    by = {g["gid"]: g for g in (out.get("gaps") or []) if isinstance(g, dict)}
    res = {}
    for g in gaps["gaps"]:
        x = by.get(g["gid"], {})
        st = x.get("status") if x.get("status") in ("filled", "partial", "open") else "open"
        res[g["gid"]] = {"status": st, "round": x.get("round", 0), "q": x.get("q", 0),
                         "agrees": bool(x.get("agrees")) and st != "open"}
    return res


def closure(gaps, graded, correct=False):
    tot = sum(g["weight"] for g in gaps["gaps"])
    s = 0.0
    for g in gaps["gaps"]:
        r = graded[g["gid"]]
        v = {"filled": 1.0, "partial": 0.5, "open": 0.0}[r["status"]]
        if correct and not r["agrees"]:
            v = 0.0
        s += g["weight"] * v
    return s / tot


# --------------------------------------------------------------------------- bandit


class Bandit:
    """Thompson sampling per user over (gap type, style) with partial pooling to the style's
    all-type record: theta ~ Beta(1 + s_ta + POOL*s_a, 1 + f_ta + POOL*f_a)."""
    POOL = 0.5

    def __init__(self, rng):
        self.rng = rng
        self.s = np.zeros((len(TYPES), len(ARMS)))
        self.f = np.zeros((len(TYPES), len(ARMS)))

    def choose(self, typ):
        t = TYPES.index(typ)
        a = 1 + self.s[t] + self.POOL * self.s.sum(0)
        b = 1 + self.f[t] + self.POOL * self.f.sum(0)
        return ARMS[int(np.argmax(self.rng.beta(a, b)))]

    def update(self, typ, arm, reward):
        t, a = TYPES.index(typ), ARMS.index(arm)
        self.s[t, a] += reward
        self.f[t, a] += 1 - reward

    def means(self):
        return ((1 + self.s.sum(0)) / (2 + self.s.sum(0) + self.f.sum(0))).round(3).tolist()


# --------------------------------------------------------------------------- one run


async def run(llm, tickets, gaps, persona, condition, seed, log):
    rng = random.Random(f"order|{persona}|{seed}")  # same ticket order for all conditions of a persona/seed
    order = tickets[:]
    rng.shuffle(order)
    arm_rng = random.Random(f"arm|{persona}|{condition}|{seed}")
    bandit = Bandit(np.random.default_rng(int(hashlib.sha256(f"bandit|{persona}|{seed}|{condition}".encode()).hexdigest()[:8], 16)))
    pseed = 1000 * seed + list(PERSONAS).index(persona)
    for pos, t in enumerate(order):
        G = gaps[t["id"]]
        intent = intents(G, persona, seed)
        rounds, curve, graded = [], [], None
        for r in range(MAX_ROUNDS):
            base = await ask(llm, t, rounds)
            if not base:
                break
            arms = []
            for g in base:
                if condition == "baseline":
                    arms.append("options")
                elif condition == "random":
                    arms.append(arm_rng.choice(ARMS))
                elif condition == "scenario":
                    arms.append("scenario")
                else:
                    arms.append(bandit.choose(g["type"]))
            texts = await asyncio.gather(*(render(llm, t, g, a) for g, a in zip(base, arms)))
            qs = [{"text": x, "arm": a, "type": g["type"], "base": g["question"]} for g, a, x in zip(base, arms, texts)]
            ans = await answer(llm, t, G, intent, persona, pseed + 7 * pos + r, rounds, qs)
            rounds.append({"questions": qs, "answer": ans})
            prev = graded
            graded = await grade(llm, G, intent, rounds)
            if prev:  # a decision once made stays made: the grader re-reads the whole conversation and can drift
                rank = {"open": 0, "partial": 1, "filled": 2}
                for gid in graded:
                    if rank[prev[gid]["status"]] >= rank[graded[gid]["status"]]:
                        graded[gid] = prev[gid]
            # credit: a question earns 1 per gap it newly filled (0.5 partial), capped at 1
            credit = [0.0] * len(qs)
            for gid, x in graded.items():
                was = prev[gid]["status"] if prev else "open"
                gain = {"filled": 1.0, "partial": 0.5, "open": 0.0}[x["status"]] - {"filled": 1.0, "partial": 0.5, "open": 0.0}[was]
                if gain > 0 and x["round"] == r + 1 and 1 <= x["q"] <= len(qs):
                    credit[x["q"] - 1] += gain
            for q, c in zip(qs, credit):
                q["credit"] = min(1.0, c)
                if condition == "adaptive":
                    bandit.update(q["type"], q["arm"], q["credit"])
            curve.append({"closure": closure(G, graded), "correct": closure(G, graded, True)})
            if curve[-1]["closure"] >= CLOSED:
                break
        log.write(json.dumps({
            "persona": persona, "condition": condition, "seed": seed, "pos": pos, "ticket": t["id"],
            "source": t["source"], "nGaps": len(G["gaps"]), "curve": curve, "rounds": rounds,
            "graded": graded, "armMeans": bandit.means() if condition == "adaptive" else None}) + "\n")
        log.flush()
