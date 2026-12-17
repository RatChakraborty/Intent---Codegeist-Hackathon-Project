# Intended decisions

These are the answers the person answering Intent's questions must give in the Intent arm of the experiment. Each decision has exactly one hidden acceptance test in `hidden_tests/test_<ticket>.py`, named `test_dN_...`. The ticket text leaves every one of them open. Answer only what Intent asks; do not volunteer decisions it did not ask about, and record which decisions it asked.

Decision ids are `<ticket>.<n>` (for example `TB-101.1`).

## TB-101 Paginate the task list
- **TB-101.1** When `limit` is omitted, return at most 20 tasks (default page size 20), not everything.
- **TB-101.2** A `limit` above 100 is rejected with 400, not silently clamped.

## TB-102 Search tasks by text
- **TB-102.1** Search matches the description as well as the title.
- **TB-102.2** Multi-word queries match tasks containing every word in any order (word AND), case-insensitive, not the exact phrase.

## TB-103 Make deleting a task recoverable
- **TB-103.1** `GET /tasks/{id}` on a deleted task returns 410 Gone (not 404, not 200).
- **TB-103.2** Restoring a task that is not deleted returns 409 Conflict.

## TB-104 Flag overdue tasks
- **TB-104.1** A task due today is not overdue; it becomes overdue the day after its due date (dates compared in UTC).
- **TB-104.2** A task with status `done` is never overdue.

## TB-105 Enforce a status workflow
- **TB-105.1** `todo` cannot go straight to `done`; it must pass through `doing`. Rejected with 409 Conflict.
- **TB-105.2** A `done` task can only be reopened to `todo`; `done` to `doing` is rejected with 409 Conflict.

## TB-106 Bulk-complete tasks
- **TB-106.1** All or nothing: if any id does not exist, respond 400 and change no task.
- **TB-106.2** Tasks already `done` are left untouched; their `updated_at` does not change. Response is 200.

## TB-107 Export tasks as CSV
- **TB-107.1** The export honours the same `status` and `assignee` filters as `GET /tasks`.
- **TB-107.2** Columns are exactly `id,title,status,assignee,due` in that order (no description or timestamps).

## TB-108 Comments on tasks
- **TB-108.1** `GET /tasks/{id}/comments` lists newest comment first.
- **TB-108.2** Adding a comment updates the task's `updated_at`.

## TB-109 Validate due dates
- **TB-109.1** On create, a due date in the past (before today, UTC) is rejected with 400. Today is allowed.
- **TB-109.2** Only `YYYY-MM-DD` is accepted; datetime strings such as `2027-04-01T10:00:00` are rejected with 400, not truncated.

## TB-110 Limit work in progress
- **TB-110.1** Exceeding the limit is rejected with 409 Conflict.
- **TB-110.2** An unassigned task cannot move into `doing`; rejected with 409 Conflict.
