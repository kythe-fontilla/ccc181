# Week 6 queries

## Part 2: staff dashboard join

**Before:** one load of `/staff` with 3 tickets printed **15 SELECT statements**
(6 fixed + 3 per ticket: members, games played, user).

**After:** the same load prints **7 SELECT statements**, and the count no longer
grows with the number of tickets.

| Step | SELECTs | Why |
| --- | --- | --- |
| Before | 15 | N+1: members, games played and user loaded per ticket |
| Join query (`queries.waiting_list`) | 9 | Names, services, members and games now in one query, but the player count still loaded members per ticket |
| Plus `selectinload(Ticket.members)` | 7 | Members of all waiting tickets in one query |

**Row-count check:** `SELECT count(*) FROM tickets WHERE status IN ('waiting', 'called');`
returned **3**, which equals the 3 rows on the dashboard.

**Known limit:** `courts_in_use()` runs 3 times per page load (from `staff_dashboard`,
`first_free_court` and `short_court`). The count is fixed, so it does not grow with the
queue. It could be called once and reused.