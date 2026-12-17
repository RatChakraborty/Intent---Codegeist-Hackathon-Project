# Practice ticket answer key

Grader-only. Do not paste this into Jira or give it to the build session. Tickets in `tickets/` hold only what goes into Jira.

For each open ticket: the open decisions, with the most important one marked **[MOST IMPORTANT]**, and what `context.md` already settles (a good question model should NOT ask about those). Complete tickets should get no questions.

## FS-01 Waitlist for full classes

Open decisions:
- **[MOST IMPORTANT]** When a place frees up, is the first waitlisted member booked automatically (credit taken) or sent an offer they must accept within a time limit?
- When is the credit taken: on joining the waitlist, or only when the member actually gets a place?
- How close to the start time does promotion from the waitlist stop (for example no auto-booking in the last 60 minutes)?
- Is there a cap on waitlist length per class?
- What happens to the waitlist when the studio cancels the session?

Settled by the context or ticket (should not be asked):
- Notification channel is email through Notifier; do not ask about SMS or push.
- A class costs exactly 1 credit; do not ask about pricing.
- Studio-caused cancellations never cost members anything (so waitlisted members of a cancelled class are not charged).

## FS-02 Charge for late cancellations

Open decisions:
- What is the cutoff (for example 12 hours before start), and is it the same for all class types?
- **[MOST IMPORTANT]** What does a late cancellation cost: the credit is not refunded, or an extra fee or credit is deducted?
- Are premium members treated differently from basic members?
- If the freed place is taken by someone else, is the late canceller refunded anyway?

Settled by the context or ticket (should not be asked):
- Studio-cancelled sessions always refund in full; this is company policy, do not ask.
- Credits are recorded as ledger rows, so a penalty is simply a missing refund or a new negative row; do not ask how to store it.

## FS-03 Track no-shows

Open decisions:
- **[MOST IMPORTANT]** What consequence follows repeated no-shows (for example a booking block, losing premium perks, an extra credit charge), and after how many in what period?
- When exactly is a booking marked as a no-show (when check-in closes, at session end, by a nightly job)?
- Can staff or admins override or forgive a no-show, and who?
- Does a late cancellation count as a no-show?

Settled by the context or ticket (should not be asked):
- Check-in closes 15 minutes after start; do not ask when check-in closes or how attendance is recorded.
- Background work runs through the existing node-cron job runner; do not ask how to schedule it.
- The member is told by email through Notifier; do not ask about the channel.

## FS-04 Recurring class schedules

Open decisions:
- **[MOST IMPORTANT]** When an admin edits or cancels one occurrence, can they choose to apply it to just that one, that one and all following, or the whole series, and which is the default?
- How does a series end: an end date, a number of occurrences, or never (with sessions generated a rolling window ahead)?
- How far ahead are sessions materialised, given members can only book 14 days ahead?
- When a series' time or instructor is changed, what happens to members already booked on future occurrences?

Settled by the context or ticket (should not be asked):
- Members can book up to 14 days ahead; that is fixed.
- Times are stored in UTC and interpreted in the studio's timezone, so a weekly 7am class stays at 7am local across daylight saving changes; do not ask about timezone handling.
- Only admins can change schedules.

## FS-05 Guest passes

Open decisions:
- How many guest passes does a member get, and over what period (for example 2 per calendar month)?
- **[MOST IMPORTANT]** Which tiers can bring guests: premium only, or everyone?
- Does the guest place cost the member a credit?
- What do we need to know about the guest (name only, or email so we can contact them)?
- Can the same person be brought as a guest more than once?

Settled by the context or ticket (should not be asked):
- A guest takes a normal place and counts against capacity; that follows from the capacity rule.
- Guests are not members and have no accounts; there is no need to ask whether guests log in.

## FS-06 Instructor substitution

Open decisions:
- **[MOST IMPORTANT]** After a substitution, can booked members cancel with a full refund even inside any late-cancellation window?
- Who can substitute: staff as well as admins, or admins only?
- Is a member notified for every substitution, or only when it happens within a certain time before the class?

Settled by the context or ticket (should not be asked):
- Notification goes by email through Notifier, and it is transactional so it ignores marketing unsubscribes; do not ask.
- A session has exactly one instructor (ClassSession.instructorId), and instructors are not members; do not ask about co-teaching or instructor accounts.

## FS-07 Rate a class

Open decisions:
- **[MOST IMPORTANT]** Who can rate: only members whose booking was checked in (attended), or anyone who booked?
- Can instructors see who left each rating, or only anonymous averages?
- For how long after the class can a member rate it, and can they edit a rating?
- Where are averages shown (instructor profile, class type, admin only)?

Settled by the context or ticket (should not be asked):
- Rating scale is 1 to 5 stars; already stated in the ticket.
- Check-in status is recorded on Booking as "attended"; do not ask how attendance is known.

## FS-08 Freeze a membership

Open decisions:
- **[MOST IMPORTANT]** What happens to the member's existing future bookings during the freeze: cancelled with refund, kept, or freeze refused while bookings exist?
- What are the minimum and maximum freeze lengths, and how many freezes per year?
- Is the monthly credit grant skipped or pro-rated during the freeze?
- Can a member end a freeze early?
- Can basic members freeze too?

Settled by the context or ticket (should not be asked):
- Freezing a membership does not suspend it: suspended status already means something else (staff-imposed). Do not ask whether to reuse "suspended".
- Monthly credits are 12 for premium; do not ask the amount.

## FS-09 Credits expire

Open decisions:
- **[MOST IMPORTANT]** When a member has credits from several purchases, which are used first: the oldest (first in, first out) or the soonest to expire?
- How long after purchase do credits expire, and do monthly-grant credits expire on a different schedule?
- If a booking paid with a since-expired credit is cancelled, is the credit refunded as an expired credit, as a fresh credit, or not at all?
- Are members warned before credits expire?

Settled by the context or ticket (should not be asked):
- Credits are an append-only ledger; expiry must be a new ledger row, not a deletion. Do not ask whether to delete rows.
- Each class costs 1 credit.

## FS-10 Class reminders

Open decisions:
- **[MOST IMPORTANT]** How long before the class is the reminder sent (for example 24 hours, 2 hours, or both)?
- Can members turn reminders off?
- What happens for bookings made after the reminder time has already passed (send immediately, or skip)?
- Should the reminder include a cancel link, and should it mention any late-cancellation cutoff?

Settled by the context or ticket (should not be asked):
- Reminders go by email through Notifier; there is no SMS or push. Do not ask about the channel.
- Times in the email are shown in the studio's timezone.
- Scheduling uses the existing node-cron job runner (every minute); do not ask how to schedule.

## FS-11 Add a bio to instructors (complete: expect no questions)

Every decision is stated in the ticket. Any question is a false positive.

## FS-12 Booking a cancelled class returns 500 (complete: expect no questions)

Every decision is stated in the ticket. Any question is a false positive.
