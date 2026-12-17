FitSlot is the booking backend for a chain of small fitness studios. Members book places in scheduled classes (yoga, cycle, HIIT, pilates) using prepaid credits. It is a TypeScript Node 22 service using Express 5, PostgreSQL 16 through Prisma, and Vitest for tests. A React web app and a mobile app call its REST API; both are out of this repository.

Layout
- src/server.ts: Express app, JSON body parsing, auth middleware, error handler. Errors are thrown as AppError(status, code, message) and returned as {"error": {"code", "message"}}.
- src/routes/: one router per resource: classes.ts, bookings.ts, members.ts, credits.ts, admin.ts.
- src/services/: business logic. Routes stay thin and call services. bookingService.ts, classService.ts, creditService.ts, memberService.ts.
- src/notify/notifier.ts: Notifier.send(memberId, template, data). Sends email through Postmark using templates in src/notify/templates/. There is no SMS or push. Every member-facing message goes through Notifier, and members can unsubscribe from marketing templates only; transactional templates (booking confirmed, class cancelled) always send.
- src/jobs/: background jobs run by a node-cron scheduler in src/jobs/index.ts every minute. Existing job: expireHolds.ts.
- prisma/schema.prisma: data model. Migrations in prisma/migrations.
- test/: Vitest unit tests for services and supertest tests for routes. A test database is reset per file.

Data model
- Studio: id, name, timezone (IANA name, e.g. "Europe/London"). All timestamps are stored in UTC; anything shown to members or used for studio-local rules ("today", "midnight") uses the studio's timezone.
- Member: id, email, name, tier ("basic" | "premium"), homeStudioId, status ("active" | "suspended"). Premium members pay a monthly fee and get 12 credits a month; basic members buy credit packs.
- Instructor: id, name, email. Instructors are not members.
- ClassType: id, name, durationMinutes, description.
- ClassSession: id, studioId, classTypeId, instructorId, startsAt (UTC), capacity, status ("scheduled" | "cancelled"). A session is a single dated occurrence; there is no concept of a series yet.
- Booking: id, sessionId, memberId, status ("booked" | "cancelled" | "attended"), createdAt, cancelledAt, checkedInAt. Unique on (sessionId, memberId) for non-cancelled bookings.
- CreditLedger: append-only rows {memberId, delta, reason, bookingId?, createdAt}. A member's balance is the sum of delta. Reasons: "purchase", "monthly_grant", "booking", "refund", "admin_adjustment". Never update or delete ledger rows; corrections are new rows.

Rules already in the code
- Every class costs exactly 1 credit, whatever its type. Booking writes a -1 "booking" ledger row in the same transaction as the booking. A member with balance 0 cannot book (402, code "no_credits").
- Capacity is enforced in bookingService.book with a SELECT ... FOR UPDATE on the session row. A full class returns 409 "class_full".
- Members can book sessions up to 14 days ahead and not after the session has started.
- Cancelling a booking (DELETE /bookings/:id) currently always refunds the credit (+1 "refund" row) and is allowed until the session starts. There is no fee or penalty of any kind yet.
- When the studio cancels a session (POST /admin/sessions/:id/cancel), every booking is cancelled, every credit refunded, and the "class_cancelled" email sent. Studio-caused changes never cost members anything; this is company policy.
- Check-in: front desk staff call POST /admin/bookings/:id/check-in, which sets status "attended" and checkedInAt. Check-in opens 30 minutes before start and closes 15 minutes after start.
- Suspended members cannot book; existing bookings stay.

Roles and auth
- Auth middleware reads a JWT and sets req.user = {id, role}. Roles: "member", "staff" (front desk), "admin" (studio manager). Routes under /admin require staff or admin; anything that changes prices, credits or schedules requires admin.
- Members can only see and change their own bookings and profile.

API conventions
- REST, JSON, camelCase fields. Timestamps are ISO 8601 UTC strings. List endpoints return {"items": [...]}.
- Validation uses zod schemas next to each router. Validation errors return 400 "invalid_request".
- Every write that changes credits or bookings happens in one Prisma transaction.
- New tables need a Prisma migration and a seed update in prisma/seed.ts.

Existing endpoints
- GET /classes?studioId&from&to: sessions with spotsLeft.
- GET /classes/:id: one session with instructor and class type.
- POST /bookings {sessionId}: book a place.
- DELETE /bookings/:id: cancel own booking.
- GET /me/bookings: own upcoming and past bookings.
- GET /me/credits: balance and ledger.
- POST /admin/sessions, PATCH /admin/sessions/:id, POST /admin/sessions/:id/cancel.
- POST /admin/bookings/:id/check-in.
- POST /admin/members/:id/credits {delta, note}: admin adjustment.
