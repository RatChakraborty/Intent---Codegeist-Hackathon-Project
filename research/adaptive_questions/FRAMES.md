# Gap extraction: tickets as situational models

Adapted from the KOS methodology (`project-wind/methodology`: situational model, frame semantics,
the 9-layer draft). A ticket is a short signal that compresses a change to a system. Reading it
means rebuilding the situation it describes: which events the change introduces or alters, and
which slots of those events the text fills. **An activated slot the text and context do not fill is
a gap.** Do not fill a slot from background knowledge or guess a likely value; that is exactly the
behaviour a coding agent would guess at.

## Steps

1. **Drop noise.** Motivation, history and politeness that do not change behaviour.
2. **Activate frames.** For each behaviour the ticket asks for, name the event frame, with the KOS
   family where it fits (for example `TRANSFORMATIVE/creation`, `TRANSFER/charge`,
   `VOLITIONAL/permission`, `COMMUNICATIVE/notify`, `STATE/limit`). Usually 1 to 3 frames.
3. **Fill slots** from the ticket (and the project context, when given). Quote the evidence span.
4. **Flag unknowns.** Every slot the frame activates that the text leaves open is a gap, but keep a
   gap only if different answers lead to different code (a developer would otherwise guess).
5. **Type and weigh each gap.**

## Gap types (the bandit's context)

The types map KOS layers onto what a ticket leaves open:

| type | KOS layer | the slot asks |
| --- | --- | --- |
| `actor` | referential, predicate-argument | who triggers, who is allowed, who is affected |
| `scope` | referential | exactly which items, cases or variants are included or excluded |
| `condition` | causal/conditional | when it applies, triggers, preconditions, interactions |
| `quantity` | quantitative | limits, thresholds, amounts, sizes, counts |
| `timing` | temporal | when, how long, ordering, deadlines, expiry |
| `failure` | modality, causal | what happens on error, conflict, refusal or the negative path |
| `outcome` | event structure (result state) | resulting state, what is stored, shown, returned or kept |

Weight: 3 = the code cannot be written correctly without it, 2 = important, 1 = minor.

## Output (one JSON object per line in `data/gaps.jsonl`)

```json
{"id": "FS-02",
 "frames": [{"frame": "TRANSFER/charge", "trigger": "cancelling too close to the class costs something",
             "filled": [{"slot": "agent", "value": "member", "evidence": "Members cancel"}]}],
 "gaps": [{"gid": "g1", "frame": 0, "slot": "penalty_amount", "type": "quantity", "weight": 3,
           "decides": "What a late cancellation costs: credit kept, a fee, or credits deducted",
           "example_answers": ["The credit is not refunded", "Deduct one extra credit"]}]}
```

`decides` states the decision neutrally, without leaning to an answer. `example_answers` are two or
three distinct answers that would each fill the gap; the simulated users pick or paraphrase these
so the grader has a fixed reference. Aim for 3 to 7 gaps per ticket.
