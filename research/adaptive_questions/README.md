# Adaptive question styles (research, branch `research/adaptive-questions`)

Can Intent's Asker learn how each person answers, so that its questions close more of a ticket's
open decisions? This folder is a self-contained experiment. It does not change the app.

Results and caveats: [REPORT.md](REPORT.md).

## Setup

Each ticket has a set of gaps **P** (decisions it leaves open), the Asker asks questions **Q**, and
the person's answers **A** close some of P. The residual (weighted share of P still open) is what we
want to shrink. What can change per person is *how* a question is put, not what it asks.

- **P, from frames and slots.** Each ticket is read as a KOS situational model (`FRAMES.md`):
  activate event frames, fill slots from the text and project context, and keep each unfilled slot
  that changes the code as a typed, weighted gap with 2-3 example answers. Gap types follow the KOS
  layers: actor, scope, condition, quantity, timing, failure, outcome. Annotated by Claude subagents,
  which never saw the practice answer key. `validate_p.py` checks P against that key.
- **Asker.** The production `GAPS_PROMPT` from `src/prompts/gaps.ts`, read at run time, plus one
  sentence asking for a gap type per question. Follow-up rounds add the earlier questions and
  answers and ask only about what is still open. At most 5 questions per round, 3 rounds per ticket.
- **Styles (arms).** The same question, put five ways:
  `options` (production: options plus a recommendation), `yesno` (confirm the recommendation),
  `assume` ("unless you say otherwise, I'll assume ..."), `open` (the bare question), and
  `scenario` (a concrete situation, rewritten by the model).
- **Simulated users.** Six personas (`aq.PERSONAS`): terse, rambler, deferrer, storyteller,
  literal, skimmer. Each run gives the persona private intended decisions for every gap (one of the
  example answers, seeded), and the model answers in character. **These are simulated users, not
  people.**
- **Grader.** For every gap in P: filled, partial or open, which question settled it, and whether
  the stated decision agrees with the persona's intended one. Credit for a question = the gaps it
  newly filled (partial = 0.5), capped at 1.
- **Learner.** Per user, Thompson sampling over (gap type, style), with Beta(1,1) priors and
  partial pooling across gap types (`aq.Bandit`). It updates after every round.
- **Conditions.** `baseline` (always `options`), `random` (uniform style, control), `adaptive`,
  and, as a follow-up run, `scenario` (always `scenario`). All of them see the same tickets in the same order per (persona, seed), the same intended
  decisions, and the same round-1 questions (temperature 0, cached).

## Metrics

- First-round closure: weighted share of P filled after one round (partial = 0.5).
- First-round correct closure: the same, counting only decisions that agree with the intended one.
- Rounds to close: rounds until closure >= 0.9; 4 means not closed within 3 rounds.
- A learning curve: first-round closure by ticket position for each persona's run.
- Burden: questions asked and answer length.

## Running

The model is Qwen3-14B on vLLM (`modal_server.py`, one L40S on Modal), used for the Asker, the
personas and the grader.

```bash
python3 -m venv .venv-aq && .venv-aq/bin/pip install openai numpy
python fetch_tickets.py                       # data/tickets.jsonl
AQ_API_KEY=... modal serve modal_server.py    # in another terminal
AQ_URL=... AQ_API_KEY=... python run.py --seeds 3
AQ_URL=... AQ_API_KEY=... python run.py --seeds 3 --conditions scenario   # follow-up -> results/runs_scenario.jsonl
python analyze.py && AQ_URL=... AQ_API_KEY=... python validate_p.py
```

## Data provenance

- `practice/` FS-01..FS-10: fictional FitSlot tickets written for this repository. FS-11 and FS-12
  are complete tickets and are left out.
- 32 public issues from issues.apache.org/jira (KAFKA, FLINK, SOLR, NIFI, CASSANDRA, IGNITE, HIVE,
  AMBARI). These are New Feature or Improvement issues created since 2023, with a 250-1400 character
  description, fetched through the public REST API. Each row in `data/tickets.jsonl` keeps its URL.
- DEMO-1 is not included. Its text is not in the repository, and the Jira API token did not
  authenticate.
- `data/gaps_part*.jsonl`: annotated P, as above.
