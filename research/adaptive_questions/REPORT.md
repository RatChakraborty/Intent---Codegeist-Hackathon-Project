# Report: can the Asker learn how each person answers?

2026-12-20. Method and provenance are in [README.md](README.md), and the gap method is in [FRAMES.md](FRAMES.md).
Raw episodes are in `results/runs.jsonl.gz` and `results/runs_scenario.jsonl.gz` (follow-up), and all numbers are in `results/summary.json` and `results/tables.md`.

**All users in this experiment are simulated** (six LLM personas). Nothing here is measured on people.

## Short answer

**Follow-up result (added after the first run): a fixed `scenario` style beats the per-user bandit.**
Asking every question as a concrete scenario closed **0.482** of the weighted gaps after round 1,
against 0.388 for the bandit and 0.288 for the production `options` style. Scenario minus baseline is
+0.193; bandit minus scenario is **-0.094** (ticket-resampled CI -0.122 to -0.063). Scenario wins for
all six personas, on every metric except answer length, and from the first tickets on. Within this
simulation, per-user learning only gets part of the way to "always use scenarios", because it keeps
exploring the weaker styles. Details are in [Follow-up: always scenario](#follow-up-always-scenario).
The bullets below describe the first run (baseline, random, adaptive).

- **Putting questions differently closes more of a ticket's open decisions than the production
  style does, for every simulated persona.**
  - A per-user Thompson-sampling bandit over question styles closed **0.388** of the weighted
    gaps after the first round, against **0.288** for the production `options` style.
    That is +0.100, 95% CI +0.068 to +0.131 when whole tickets are resampled.
  - Decisions stated *the way the persona intended* rose from 0.256 to 0.363.
  - After up to three rounds the gain was +0.173 (0.374 to 0.547).
  - The share of tickets closed to 90% or more within three rounds went from 10% to 17%.
- **Most of the gain comes from moving away from `options`, not from personalising.**
  - A random style per question already gets +0.065 of the +0.100.
  - The bandit adds +0.034 over random (CI +0.017 to +0.052): a real effect, but a small one.
  - The bandit learns one main thing: the `scenario` style works best for all six personas. It
    picks scenario 31-51% of the time in the second half, and scenario has the highest credit per
    question for every persona under the random condition.
  - What differs between personas is the second choice. For example, `open` for deferrer and
    terse, and `options` for literal and storyteller. Those differences are small.
- **Learning is fast and then flat.** The adaptive arm is already ahead in tickets 1-7: +0.104 in
  the first half of each run and +0.096 in the second. Each ticket gives about 10 questions of
  feedback, and partial pooling across gap types shares it, so the posterior settles within a
  few tickets. There is no sign of a slow per-user learning curve.

## Results

Here 756 paired units means 6 personas × 3 seeds × 42 tickets. Each unit is run under all three
conditions with the same ticket order, the same intended decisions and the same round-1 questions.

| metric | baseline (`options`) | random style | adaptive (bandit) | adaptive - baseline [95% CI, ticket-resampled] | adaptive - random [95% CI] |
|---|---|---|---|---|---|
| First-round closure | 0.288 | 0.354 | 0.388 | +0.100 [+0.068, +0.131] | +0.034 [+0.017, +0.052] |
| First-round closure, as intended | 0.256 | 0.331 | 0.363 | +0.107 [+0.078, +0.138] | +0.033 [+0.013, +0.050] |
| Closure after up to 3 rounds | 0.431 | 0.542 | 0.588 | +0.157 [+0.114, +0.201] | +0.046 [+0.026, +0.064] |
| Same, as intended | 0.374 | 0.497 | 0.547 | +0.173 [+0.131, +0.217] | +0.050 [+0.030, +0.071] |
| Rounds to close (4 = not closed in 3) | 3.82 | 3.77 | 3.70 | -0.12 [-0.20, -0.05] | -0.07 [-0.14, -0.02] |
| Closed to 90% within 3 rounds | 10.1% | 13.0% | 16.7% | +6.6 pts [+2.5, +10.8] | +3.7 pts [+0.8, +6.6] |
| Questions asked per ticket | 10.5 | 10.6 | 10.5 | 0.0 | -0.05 |
| Words in the person's answers | 407 | 378 | 386 | -21 | +8 |

First-round closure by simulated persona:

| persona | baseline | random | adaptive | adaptive - baseline [95% CI] |
|---|---|---|---|---|
| deferrer | 0.261 | 0.374 | 0.421 | +0.161 [+0.110, +0.209] |
| rambler | 0.427 | 0.485 | 0.537 | +0.110 [+0.042, +0.175] |
| storyteller | 0.319 | 0.379 | 0.421 | +0.102 [+0.061, +0.144] |
| literal | 0.229 | 0.294 | 0.324 | +0.095 [+0.062, +0.127] |
| skimmer | 0.230 | 0.298 | 0.313 | +0.084 [+0.050, +0.117] |
| terse | 0.264 | 0.293 | 0.310 | +0.047 [+0.011, +0.085] |

First-round closure by ticket position in each persona's run:

| condition | 1-7 | 8-14 | 15-21 | 22-28 | 29-35 | 36-42 |
|---|---|---|---|---|---|---|
| baseline | 0.319 | 0.305 | 0.218 | 0.276 | 0.330 | 0.281 |
| random | 0.353 | 0.360 | 0.347 | 0.317 | 0.386 | 0.359 |
| adaptive | 0.370 | 0.401 | 0.381 | 0.379 | 0.409 | 0.385 |

Mean credit per question by style (gaps newly filled, capped at 1) under the random condition, where styles are assigned without bias, with the
bandit's second-half choice share in brackets:

| persona | options | yesno | assume | open | scenario |
|---|---|---|---|---|---|
| deferrer | 0.184 (7%) | 0.161 (17%) | 0.169 (15%) | 0.193 (30%) | **0.260** (31%) |
| literal | 0.180 (19%) | 0.106 (11%) | 0.179 (22%) | 0.205 (17%) | **0.241** (31%) |
| rambler | 0.191 (8%) | 0.172 (15%) | 0.200 (17%) | 0.220 (18%) | **0.293** (42%) |
| skimmer | 0.155 (12%) | 0.124 (8%) | 0.131 (9%) | 0.167 (19%) | **0.235** (51%) |
| storyteller | 0.166 (21%) | 0.167 (7%) | 0.175 (9%) | 0.182 (19%) | **0.250** (45%) |
| terse | 0.129 (21%) | 0.146 (10%) | 0.140 (14%) | 0.211 (23%) | **0.261** (32%) |

By source, first-round closure for baseline, random and adaptive:
- Practice tickets: 0.380, 0.429, 0.456.
- Apache Jira tickets: 0.259, 0.330, 0.366.

The gain holds on both sources.

## Follow-up: always scenario

Same 42 tickets, 6 personas and 3 seeds, paired with the first run on (persona, seed, ticket): the
round-1 Asker questions and the persona's intended decisions are the same; only the style differs.
756 episodes, 8,712 model calls plus 5,132 cache hits, about 1.7 hours.

| metric | baseline | adaptive | scenario | scenario - baseline [95% CI] | adaptive - scenario [95% CI] | adaptive - scenario, ticket CI |
|---|---|---|---|---|---|---|
| first-round closure | 0.288 | 0.388 | **0.482** | +0.193 [+0.172, +0.213] | -0.094 [-0.112, -0.076] | [-0.122, -0.063] |
| first-round correct | 0.256 | 0.363 | **0.469** | +0.213 [+0.193, +0.232] | -0.105 [-0.124, -0.087] | [-0.133, -0.077] |
| final correct (3 rounds) | 0.374 | 0.547 | **0.633** | +0.260 [+0.237, +0.283] | -0.086 [-0.105, -0.067] | [-0.112, -0.060] |
| closed within 3 rounds | 0.101 | 0.167 | **0.261** | +0.160 [+0.127, +0.193] | -0.094 [-0.126, -0.062] | [-0.136, -0.052] |
| rounds to close (4 = not closed) | 3.817 | 3.698 | **3.485** | -0.332 [-0.406, -0.265] | +0.213 [+0.147, +0.277] | [+0.127, +0.304] |
| answer words per ticket | 407 | 386 | 419 | +11.7 [-6.3, +30.4] | -32.9 [-47.7, -17.8] | [-53.8, -12.2] |

By persona (first-round closure): scenario is highest for every one, from 0.376 (terse) to 0.681
(rambler); the bandit trails it by 0.06 to 0.14. The scenario curve is flat across ticket positions
(0.46-0.51), as expected for a fixed policy.

Note that all-scenario does better than the per-question scenario credit in the random condition
suggests (0.24-0.29 per question vs 0.11-0.22 for the other styles). One reading: when every question in a round
is a scenario, the persona answers in the same concrete register throughout, which fills
neighbouring gaps too. Another is the self-preference concern in caveat 2, which is now the main
open question: the same model writes the scenarios, answers them and grades them.

## Checking P (the gap sets)

The Claude subagents that annotated P never saw the practice answer key.
- Against that key, P covers **79%** of the open decisions (33 of 42), and **8 of the 10** marked
  most important (`results/p_validation.json`, judged by Qwen3-14B).
- Misses are mostly second-order decisions, for example "can basic members freeze too?" and
  "where are averages shown?".
- So P is a reasonable but incomplete stand-in for "what a reviewer would want settled".

## Caveats (read these before using the numbers)

1. **The users are simulated.** I wrote the personas, and their habits (for example, "answers
   specific situations clearly") make some styles better by construction. Even so, `scenario`
   wins for *all* of them, including personas whose description says nothing about situations. So
   it is probably a property of the model playing the user, not only of the persona text. Real
   people may differ. This needs a small real-user check before any product change.
2. **One model plays every part.** Qwen3-14B is the Asker, rewrites the scenarios, plays the
   persona and grades. A model may understand and fill in its own rewrites more easily, which
   favours `scenario`. Grading with a different model family, or by people, would test this.
3. **The Asker is not production.** The prompt is the production `GAPS_PROMPT`, but production
   runs it on Claude Sonnet through Forge LLM. Qwen3-14B finds fewer of the right gaps, which
   lowers absolute closure for every condition. Absolute numbers (about 0.3-0.6) should not be
   compared with the app.
4. **Closure is bounded by the Asker's recall.** Style can only help with gaps the Asker asks
   about. The same questions go to all conditions, so the comparison is fair, but the headroom is
   limited.
5. **Grader noise.** The grader re-reads the conversation each round. Statuses are made
   monotone, so a filled gap stays filled. Credit assignment to a single question relies on the
   grader naming the question.
6. **The fixed-scenario condition was run as a follow-up**, and it beat the bandit. Because
   scenario wins so broadly here, caveat 2 matters more: a grader from another model family, or
   people, should check that the gain is not the model favouring its own phrasing.
7. **Ticket set.** The set is 42 tickets: 10 fictional practice tickets and 32 public Apache Jira
   issues. These are infrastructure tickets, not product tickets. DEMO-1 is not included.

## What this suggests for Intent

- Cheapest likely win: let the Asker phrase its questions as concrete scenarios ("A member
  cancels 3 hours before class. What should happen?") instead of always listing options. Keep the
  options as the answer choices in the panel. Test this with real people first (caveat 1).
- Do not build a per-user bandit now: in this simulation a fixed scenario style beats it by about
  0.09 of the gaps. Revisit per-user adaptation only if real answers show people differ much more
  than these personas do, and then start it from a scenario-heavy prior instead of uniform.

## Cost and compute

- Modal: Qwen3-14B on vLLM 0.10.2, L40S GPUs (at most 2), app `aq-qwen` in workspace `aarushagg12`.
- **Spend: $8.75 in total** (Modal billing report for the app, through the last full hour; the
  final partial hour may add a few tens of cents): $5.60 for the main run and about $3.15 for the
  always-scenario follow-up.
- Main run: 17,897 model calls plus 6,194 cache hits, about 2.7 hours. Follow-up: 8,712 calls plus
  5,132 cache hits, about 1.7 hours.
- The app was stopped after each run.
- Gap annotation was done by two Claude subagents (subscription, no API spend).
