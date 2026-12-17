# Practice tickets for question quality (addendum C.2)

For tuning the "Find gaps" question prompt (addendum D.1). Never tune on the experiment tickets.

The project is FitSlot, a fictional booking backend for fitness studios. It is a different domain from the experiment service, and no feature or decision is reused from the experiment tickets.

| File | Use |
| --- | --- |
| `context.md` | Project context (about 4,900 characters, under the 8,000 limit). Paste it as the project context on the Intent rules page, or save it with `save-context`. |
| `tickets/FS-01.md` ... `FS-12.md` | One ticket per file. The `#` heading is the Jira summary; the rest is the description. |
| `tickets.json` | The same tickets plus the answer key, for scripts. |
| `answer_key.md` | Grader-only: open decisions per ticket, the most important one marked, and what the context already settles. Do not paste into Jira. |

FS-01 to FS-10 leave important decisions open. FS-11 and FS-12 are complete: the correct result is no questions.

## Scoring (D.1)

- A question is good if it hits a real open decision, its options lead to different code, and neither the ticket nor the context answers it. Asking about something listed under "settled" is a bad question.
- Targets: at least 8 in 10 questions good; the marked decision asked on at least 7 of the 10 open tickets; no questions on FS-11 and FS-12.
- Give the build session the failures, not this answer key.

| Ticket | Summary |
| --- | --- |
| FS-01 | Waitlist for full classes |
| FS-02 | Charge for late cancellations |
| FS-03 | Track no-shows |
| FS-04 | Recurring class schedules |
| FS-05 | Guest passes |
| FS-06 | Instructor substitution |
| FS-07 | Rate a class |
| FS-08 | Freeze a membership |
| FS-09 | Credits expire |
| FS-10 | Class reminders |
| FS-11 | Add a bio to instructors (complete) |
| FS-12 | Booking a cancelled class returns 500 (complete) |
