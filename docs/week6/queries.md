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

## Part 3: position in line (window function)

```sql
WITH line AS (
    SELECT id,
           ROW_NUMBER() OVER (ORDER BY created_at, id) AS position,
           COUNT(*)     OVER ()                        AS in_line
    FROM tickets
    WHERE status = 'waiting'
)
SELECT position, in_line FROM line WHERE id = :ticket_id
```

**Design decision:** the activity partitions by `service_id`. I removed the
partition because my `pick_next_game` ignores services, so one venue-wide line
matches how players are really called. The position is the order of arrival,
not a guaranteed call order, because `pick_next_game` can skip a ticket whose
size does not fit.

**Test by hand:** with 6 waiting tickets, ticket #15 showed "number 6 of 6".
After marking #10 as no-show, it changed to "number 5 of 5" within 10 seconds,
without reloading.