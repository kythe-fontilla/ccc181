# Week 6 performance: indexes and EXPLAIN ANALYZE

**Test data:** 5,000 users and about 200,200 tickets (about 125,000 served, 50,000 no-show, 25,000 left, and 200 waiting). `ANALYZE` was run before each measurement. The data is fake and is deleted after this test.

**Indexes added** (migration `a9a45a379b47`, "add ticket indexes"):
- `ix_tickets_user_id` on `tickets(user_id)`
- `ix_tickets_waiting` on `tickets(service_id, created_at)` where `status = 'waiting'` (partial)
- `ix_tickets_created_at` on `tickets(created_at)`

## Query 1: the waiting list (the query the app runs)

```sql
EXPLAIN ANALYZE SELECT id, user_id, service_id, created_at FROM tickets WHERE status = 'waiting' ORDER BY created_at, id;
```

**Before**

```
 Sort  (cost=534.32..534.77 rows=180 width=20) (actual time=0.211..0.221 rows=200 loops=1)
   Sort Key: created_at, id
   Sort Method: quicksort  Memory: 32kB
   ->  Bitmap Heap Scan on tickets  (cost=9.09..527.58 rows=180 width=20) (actual time=0.092..0.156 rows=200 loops=1)
         Recheck Cond: ((status)::text = ANY ('{waiting,called}'::text[]))
         Filter: ((status)::text = 'waiting'::text)
         Heap Blocks: exact=2
         ->  Bitmap Index Scan on uq_tickets_one_active_per_user  (cost=0.00..9.04 rows=180 width=0) (actual time=0.068..0.068 rows=200 loops=1)
 Planning Time: 0.316 ms
 Execution Time: 0.276 ms
```

**After**

```
 Sort  (cost=502.86..503.28 rows=167 width=20) (actual time=0.119..0.130 rows=200 loops=1)
   Sort Key: created_at, id
   Sort Method: quicksort  Memory: 32kB
   ->  Bitmap Heap Scan on tickets  (cost=9.02..496.69 rows=167 width=20) (actual time=0.043..0.069 rows=200 loops=1)
         Recheck Cond: ((status)::text = 'waiting'::text)
         Heap Blocks: exact=2
         ->  Bitmap Index Scan on ix_tickets_waiting  (cost=0.00..8.98 rows=167 width=0) (actual time=0.029..0.030 rows=200 loops=1)
 Planning Time: 0.681 ms
 Execution Time: 0.172 ms
```

## Query 2: one player's tickets (used by the join and the one-active-ticket check)

```sql
EXPLAIN ANALYZE SELECT id, status, created_at FROM tickets WHERE user_id = 123;
```

**Before**

```
 Seq Scan on tickets  (cost=0.00..4101.50 rows=40 width=19) (actual time=0.225..18.983 rows=36 loops=1)
   Filter: (user_id = 123)
   Rows Removed by Filter: 200164
 Planning Time: 0.098 ms
 Execution Time: 19.019 ms
```

**After**

```
 Bitmap Heap Scan on tickets  (cost=4.60..146.13 rows=40 width=19) (actual time=0.099..0.152 rows=36 loops=1)
   Recheck Cond: (user_id = 123)
   Heap Blocks: exact=36
   ->  Bitmap Index Scan on ix_tickets_user_id  (cost=0.00..4.59 rows=40 width=0) (actual time=0.084..0.084 rows=36 loops=1)
         Index Cond: (user_id = 123)
 Planning Time: 0.106 ms
 Execution Time: 0.171 ms
```

## Comparison

Query 2 went from a Seq Scan that read all 200,000 rows (19.019 ms) to an index scan on ix_tickets_user_id (0.171 ms), about 110 times faster. Query 1 was already fast because the one-active-ticket index also covers waiting rows; the new partial index only makes the plan more exact, and the difference (0.276 ms to 0.172 ms) is small at this size. ix_tickets_created_at was not used by either query.