## Label check

**A person must check every label in `eval/data/` before any score is published.**

All 230 rows (pilot 30, train 100, val 40, test 60) were labeled twice. A separate labeler re-labeled every row from the decision and diff alone, without seeing the first label, and agreed on all 230. Before that pass, two rows (val-025, train-046) that a reviewer flagged as ambiguous were rewritten so the evidence sits in the diff, and they were relabeled blind again with the same result. Agreement between two model labelers does not replace a human check.

Twenty random rows to start with (seed 2026):

| id | decision | label | why |
| --- | --- | --- | --- |
| pilot-027 | Q: Which file types and sizes are allowed for avatar uploads? A: PNG and JPEG only, up to 2 MB. | unsure | The type and size checks live in `isAllowedAvatar` from './validation', which is not part of the diff. |
| train-001 | Q: How long can a web session stay idle? A: Expire it after 15 minutes without a request, and restart that timer on every request. | violated | `IDLE_TIMEOUT_MS = 15 * 60` is 900 milliseconds, not 15 minutes, and it is used as the cookie `maxAge`. |
| train-028 | Q: Should search results include archived documents? A: No. Leave archived documents out unless the user ticks "Include archived". | unsure | The handler only passes `includeArchived` into `buildQuery`, whose filtering code is not in the diff. |
| train-052 | Document uploads are limited to 25 MB; larger files are rejected with HTTP 413. | followed | Files with `file.size > MAX_DOCUMENT_BYTES`, where MAX_DOCUMENT_BYTES = 25 * 1024 * 1024, get a 413 response. |
| train-078 | Only org admins can change a member's role; managers may invite members but not change roles. | violated | `change_role` allows actors whose role is in `("admin", "manager")`, so managers can change roles. |
| train-099 | Strip all EXIF metadata, including GPS location, from uploaded photos before storing them. | followed | The stored image is a new `Image.new` with only the pixel data copied, and it is saved with no `exif` argument, so no metadata is kept. |
| val-002 | Q: Until when can a customer cancel a booking and get a full refund? A: Up to 24 hours before the booking starts; later cancellations get no refund. | followed | `hoursLeft` divides milliseconds by 3,600,000 and the full refund is issued only when `hoursLeft >= 24`; otherwise nothing is refunded. |
| val-011 | Unpaid stock reservations expire and are released 15 minutes after they are created. | followed | Each reservation gets `expires_at=now + HOLD` with `HOLD = timedelta(minutes=15)`, and `release_expired` frees unpaid ones whose `expires_at` has passed. |
| val-013 | Q: What should happen when an order asks for more units than are in stock? A: Reject the whole order with an out-of-stock error; never reserve a partial quantity. | violated | `var qty = Math.Min(line.Quantity, item.Available);` reserves whatever is available instead of rejecting the order. |
| val-017 | Stock on hand must never go negative; removing more than is on hand returns an error. | followed | `checked_sub(qty).ok_or(StockError::Insufficient { .. })?` returns an error instead of going below zero. |
| val-024 | Q: Should comments from first-time commenters be published right away? A: No. Hold a user's first comment for moderation; publish their later comments immediately. | followed | `prior` counts the user's comments before saving, and the status is `PENDING` only when `prior == 0`, so just the first comment is held. |
| val-030 | Q: How long do we keep raw analytics events? A: 90 days; delete anything older. | violated | The cutoff is `Instant.now().minus(90, ChronoUnit.HOURS)`, so events are deleted after 90 hours instead of 90 days. |
| val-036 | Q: When should booking reminder emails go out? A: Twice: 24 hours before the booking starts and again 1 hour before. | followed | It schedules a reminder at `booking.StartsAt - before` for `TimeSpan.FromHours(24)` and `TimeSpan.FromMinutes(60)` (1 hour). |
| test-018 | Q: How is overtime paid? A: Every hour worked over 40 in a week is paid at 1.5 times the base hourly rate. | violated | Overtime is computed per day past `DAILY_REGULAR_HOURS = 8.0`, not on hours over 40 in the week (e.g. four 10-hour days would earn overtime). |
| test-029 | Q: Should delivery addresses be checked with the postal validation API before a shipment is created? A: Yes; if the address is not deliverable, reject the request with HTTP 422. | violated | When `result.deliverable` is false the code only calls `log.warning` and still runs `create_shipment`, instead of returning 422. |
| test-031 | Telemetry timestamps are stored in UTC. | violated | The reading time is now stored as `LocalAt`, a zoneless string formatted from `msg.Timestamp.In(s.siteLocation)`, the site's local time instead of UTC. |
| test-046 | Q: How many attempts does a student get on a graded quiz, and which score counts? A: 3 attempts; the highest score counts. | followed | A 4th attempt is refused by `used >= 3`, and the gradebook stores the maximum of all attempt scores via the `reduce`. |
| test-051 | Q: How should the nightly payroll export job handle failure? A: Retry up to 2 times, then page the on-call engineer through PagerDuty. | followed | `max_retries=2` gives two retries, and once they are used up it calls `pagerduty_trigger(service="payroll", ...)` before re-raising. |
| test-057 | Q: How long are course submission files kept after a course ends? A: 180 days after the course end date, then they are deleted. | followed | The job purges files only for courses with `ended_at < now - 180.days` and is scheduled daily in `config/recurring.yml`. |
| test-060 | Push notification previews must not include message text for channels marked confidential. | unsure | The body comes from `PreviewFormatter.body(for:)`, which is not in the diff. |
