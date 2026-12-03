# ShuttleStack: Week 6 Report

## 1. Title details

- **App:** ShuttleStack
- **Setting:** a public badminton venue with 3 courts in Wet Market, Iligan City and a flat 50-peso all-day entry fee
- **Name:** Kythe Florence Fontilla
- **Student ID:** 2024-0812
- **Section:** CS3B
- **Date:** December 3, 2026
- **Pull request:** https://github.com/kythe-fontilla/ccc181/pull/6

## 2. Plan

The full plan is in [plan.md](plan.md). Before writing any SQL I listed six questions that the data has to answer for my two personas, Jerald (the player) and Swishy (the caretaker). One of them is the fairness report for Swishy: games played and average wait per player (FR-06).

| Question | Who asks | Requirement | Kind of query |
| --- | --- | --- | --- |
| Who is waiting or called, with their name and service? | Caretaker (Swishy) | FR-03 | JOIN of three tables |
| What number am I in my line, out of how many? | Player (Jerald) | FR-02 | Window function |
| How many tickets joined, were served, no-show or left each day? | Caretaker (Swishy) | FR-03 | Aggregate with FILTER, in a CTE |
| Which services had tickets today, including ones with none? | Caretaker (Swishy) | FR-09 | LEFT JOIN with GROUP BY |
| Who has waited longer than average? | Caretaker (Swishy) | FR-06 | Scalar subquery |
| Which players have played the most games, and which waited longest, per day? | Caretaker (Swishy) | FR-06 | GROUP BY with HAVING |

I also planned the API before building it. These are the eight endpoints, all under `/api/v1`:

| Method and path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| `GET /services` | List active services | 200 | | FR-01 |
| `GET /tickets` | List tickets by status, paged | 200 | 400 | FR-03, FR-08 |
| `POST /tickets` | Join the queue | 201 | 400, 409, 422 | FR-01, FR-12 |
| `GET /tickets/{id}` | One ticket with position and court | 200 | 404 | FR-02 |
| `PATCH /tickets/{id}` | Change status | 200 | 404, 409, 422 | FR-03, FR-04 |
| `DELETE /tickets/{id}` | Delete a mistaken ticket | 204 | 404 | FR-10 |
| `GET /courts` | Courts in use or free | 200 | | FR-05 |
| `POST /courts/call-next` | Fill a court with a game of 4 | 200 | 409 | FR-07, NFR-06 |

## 3. Queries

All Week 6 SQL is in `queries.py`, and each query is explained in [queries.md](queries.md).

| Query | What it does | SQL features | Where it appears | Requirement |
| --- | --- | --- | --- | --- |
| `WAITING_LIST` | The staff dashboard list: person, service, members, games played and a "waiting long" flag, all in one query | JOIN, `string_agg`, correlated subquery | Staff dashboard | FR-03, FR-06 |
| `queue_position` | "You are number N of M in line" | Window functions `ROW_NUMBER()` and `COUNT(*) OVER ()` | My place and `GET /tickets/{id}` | FR-02 |
| `DAILY_SUMMARY` | Tickets joined, served, no-show and left per day, in Philippine time | GROUP BY, `FILTER`, CTE | Reports page | FR-03 |
| `SERVICES_TODAY` | Tickets per service today, including services with none | LEFT JOIN with the date condition in `ON` | Reports page | FR-09 |
| `FAIRNESS_TODAY` | Games played and average wait per player | GROUP BY, HAVING | Reports page | FR-06 |

**Position in line** (`queue_position`, FR-02)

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

**Daily summary** (`DAILY_SUMMARY`, Reports page)

```sql
WITH daily AS (
    SELECT (created_at AT TIME ZONE 'Asia/Manila')::date AS day,
           COUNT(*)                                     AS joined,
           COUNT(*) FILTER (WHERE status = 'served')    AS served,
           COUNT(*) FILTER (WHERE status = 'no-show')   AS no_show,
           COUNT(*) FILTER (WHERE status = 'left')      AS left_queue
    FROM tickets
    GROUP BY 1
)
SELECT day, joined, served, no_show, left_queue,
       ROUND(100.0 * served / joined, 1) AS served_pct
FROM daily
ORDER BY day DESC
LIMIT 7
```

**Fairness report** (`FAIRNESS_TODAY`, FR-06, the report Swishy asked for)

```sql
SELECT u.name,
       COUNT(*) FILTER (WHERE t.status = 'served')  AS games,
       AVG(t.called_at - t.created_at)              AS avg_wait
FROM users u
JOIN tickets t ON t.user_id = u.id
WHERE (t.created_at AT TIME ZONE 'Asia/Manila')::date
      = (now() AT TIME ZONE 'Asia/Manila')::date
GROUP BY u.id, u.name
HAVING COUNT(*) >= 1
ORDER BY games DESC, u.name
```

The dashboard query (`WAITING_LIST`) and the per-service report (`SERVICES_TODAY`) are in `queries.py`.

![Reports page](screenshots/reports.png)

## 4. Correctness

The full table of checks is in [queries.md](queries.md). The most important ones:

- **Dashboard query:** the join query returned 3 rows, the same as the 3 waiting or called tickets counted separately with `SELECT count(*)`.
- **Number of SELECTs per `/staff` load:** 15 before the join, 9 after the join, and 7 after `selectinload` for the members.
- **Position in line:** ticket #15 went from "6 of 6" to "5 of 5" within 10 seconds after ticket #10 was marked no-show.
- **Daily summary:** for the test day, 6 tickets joined, 5 served, 1 no-show and 0 left, which is 83.3% served. The per-service counts for services 1, 2 and 3 were 1, 1 and 4, which adds up to the same 6.

**Position is venue-wide, not per service.** The activity partitions the position by service, but my `pick_next_game` ignores services, so I removed `PARTITION BY`. One limit: position is the order of arrival, not a guaranteed call order, because `pick_next_game` can skip a ticket whose size does not fit the court.

## 5. Concurrency

Full notes are in [concurrency.md](concurrency.md). I wrote down three races and how each one is stopped:

1. **The same ticket called twice.** The waiting-ticket query uses `FOR UPDATE SKIP LOCKED`, so a ticket that another request is already working on is skipped.
2. **The same court given to two games.** `call_next_game()` starts with `pg_advisory_xact_lock(1)`. A second Call next waits until the first one commits, then sees the court as in use. The key is a constant, so all Call next requests run one at a time. That is on purpose, because there are only 3 courts.
3. **The same player joining twice.** The partial unique index `uq_tickets_one_active_per_user` allows only one waiting or called ticket per person, and the API and the web form turn the database error into a 409 or a form error.

I tested the locks with two psql windows. In the first test, `FOR UPDATE` made the second window wait. In the second test, `FOR UPDATE SKIP LOCKED` gave the second window the next tickets (#16 and #17) instead of waiting.

![Window 1](screenshots/skip-locked-window1.png)
![Window 2](screenshots/skip-locked-window2.png)

## 6. Performance

Full output is in [performance.md](performance.md). I loaded about 200,200 tickets and 5,000 users of fake data (200 of the tickets waiting), ran `ANALYZE`, and measured two queries with `EXPLAIN ANALYZE` before and after adding three indexes in the migration `add ticket indexes`.

| Query | Before | After |
| --- | --- | --- |
| One player's tickets (`WHERE user_id = 123`) | Seq Scan, 200,164 rows removed by the filter, **19.019 ms** | Bitmap Index Scan on `ix_tickets_user_id`, **0.171 ms** |
| The waiting list (`WHERE status = 'waiting' ORDER BY created_at, id`) | Bitmap scan on `uq_tickets_one_active_per_user`, **0.276 ms** | Bitmap scan on `ix_tickets_waiting`, **0.172 ms** |

- The `user_id` index is the real improvement, about 110 times faster. It also helps the join and the one-active-ticket check.
- The waiting list was already fast, because the unique index for FR-12 also covers waiting rows. The new partial index only makes the plan exact: it holds only `waiting` rows, so the filter step is gone. At 200 rows the time difference is small.
- `ix_tickets_created_at` was not used by either query, so I cannot claim it helped. Planning time for the waiting list went from 0.316 ms to 0.681 ms because there are more indexes to consider.

After the test I rebuilt the database from scratch with `docker compose down -v`, `up -d`, `db upgrade` and `seed`. `\d tickets` then showed all four indexes, so the migrations rebuild everything.

## 7. API

The full reference, with one success and one error example for every endpoint, is in [../api.md](../api.md). The endpoint table is in section 2.

**Success: `POST /tickets` returns 201**

![POST /tickets, 201](screenshots/api-success.png)

**Error: `POST /tickets` with invalid data returns 422, and every wrong field is listed**

![POST /tickets, 422](screenshots/api-error.png)

Design decisions I can explain:

- `POST /courts/call-next` is its own endpoint, because calling needs a court and a full game of exactly 4 players. The web page and the API call the same function, `call_next_game()` in `courts.py`, so they use the same lock.
- `PATCH` cannot set `called`. A `PATCH` to `called` returns 409. Serving a called ticket serves the whole game on that court.
- 422 means a field is wrong. 409 means the request is fine but conflicts with the current data, such as an email that already has an active ticket. 400 means the body is not a JSON object, or a query parameter is wrong.
- Errors always have the same shape, `{"status": ..., "title": ...}`, and the JSON error handlers only answer for paths that start with `/api/v1`, so the web pages keep their normal HTML error pages.

## 8. Tests

I built a Postman collection named ShuttleStack with a `base_url` variable. It has a success request and a failure request for every endpoint. Each create request saves its ticket id in its own variable (`t1` to `t5`), so the later PATCH and DELETE requests use the right tickets. The collection ends by serving the game it called, so it can be run again without clearing the data.

The final run in the Collection Runner: **47 tests, 0 errors**.

![Collection Runner](screenshots/collection-runner.png)

The collection is exported to [shuttlestack.postman_collection.json](shuttlestack.postman_collection.json).

## 9. Reflection

**What was hardest.** The hardest part was the places where the activity's sample code did not fit my app. The activity calls one ticket at a time and counts position per service. My app calls a whole game of 4 players, and the queue is venue-wide. So I had to change the window function, move the court code into `courts.py`, and make `call-next` a group action. I also had to read my own migrations carefully. The first one for the indexes would have added a `user_id` column to the `users` table, because one line was in the wrong class. I only caught it because I read the script before running `upgrade`.

**What I would do differently.** I would write the Postman requests in order from the start and give each create request its own variable. When I duplicated them, `t2` to `t5` all saved into the same variable, and the PATCH and DELETE tests pointed at the wrong tickets until I found it.

**One thing to change in the API before Flutter uses it.** The staff endpoints (`PATCH`, `DELETE` and `call-next`) have no login, so anyone who can reach the server can serve or delete tickets. Before the Flutter app calls them, they need authentication. Smaller known problems: service ids 1, 2 and 3 are hardcoded in the join rules, "games played" counts only the ticket owner, and singles (FR-11) is not built.

## 10. Declaration

I used Claude (an AI assistant) for guidance on this week's work: SQL queries, the locking approach, the API code, the Postman test scripts, and drafts of the documentation and this report. I ran every command and test myself, checked the results against my own app, and changed the code and text where it did not fit ShuttleStack. The test data, the EXPLAIN output and the Postman results in this report come from my own runs.
