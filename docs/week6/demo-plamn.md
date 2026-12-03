# ShuttleStack demo plan (7 minutes)

## Timing

| Time | Part | What I show | What I say |
| --- | --- | --- | --- |
| 1 min | Problem | Join page on a phone-width window | At the Wet Market court there is no written list. Players ask the playing team "naay musunod sa inyoha?" and the caretaker tracks who is next from memory. That causes arguments and sometimes an idle court. |
| 2 min | User flow | Join as a player, then My place, then the staff dashboard: Call next game, Serve | The player joins with a name, email and who they play with, and gets a ticket. My place shows "number 1 of 3 in line" and updates itself every 10 seconds. The caretaker presses Call next game and the app picks four players and a court. Serve finishes the game. |
| 1 min | Data | `\d tickets` in psql, then restart Docker and Flask and show the tickets are still there | Everything is stored in PostgreSQL, so a restart loses nothing. The database also enforces rules: a person can only have one waiting or called ticket at a time. |
| 2 min | API | Postman Collection Runner (47 tests), then `POST /courts/call-next` | There are 8 endpoints, and the 47 tests cover success and error cases. Call-next is its own endpoint because calling needs a full game of 4 and a court. PATCH cannot set `called`, so it returns 409. |
| 1 min | Code | `courts.py`, the `call_next_game()` function | It takes a database lock first, so two Call next presses cannot pick the same players. Then it picks waiting tickets that add up to exactly 4. |

## Before I start (failure plan)

1. Start Docker Desktop and run `docker compose up -d`. Wait for **healthy**.
2. Run `flask --app app db upgrade` and `flask --app app seed`.
3. Start Flask with `flask --app app run --debug`.
4. Create a small demo set: [fill in, for example 4 players across 2 or 3 tickets], so Call next has a game ready.
5. Open these tabs: `/join`, `/staff`, `/staff/reports`, Postman with the ShuttleStack collection.
6. Keep the screenshots from `docs/week6/screenshots/` open in a folder in case the app will not run.

**If Docker or the app will not start:** show the screenshots and the Collection Runner result, and walk through `courts.py` and `docs/api.md` instead.

## Questions and my answers

**Data: why these tables, and what does one constraint prevent?**
There are four tables. `users` is the person, `services` is the type of game, `tickets` is one visit, and `ticket_members` holds the names of the other players, one name per row. I did not keep the names in one text cell, because a list in one cell is hard to count and check. One constraint is `uq_tickets_one_active_per_user`. It allows only one waiting or called ticket per person, so nobody can hold two places in line, even if two requests arrive at once.

**Queries: what does the window function do, and why is position not stored?**
`ROW_NUMBER() OVER (ORDER BY created_at, id)` gives each waiting ticket its number in line, and `COUNT(*) OVER ()` gives how many are waiting. Position is computed because a stored position would have to be rewritten for many rows every time someone joins or leaves. What is stored is when the ticket was created.

**Concurrency: what happens if two staff press Call next at the same time?**
The first line of `call_next_game()` takes a database lock (`pg_advisory_xact_lock`). The second request waits until the first one commits. When it continues, it sees that court as in use, so it cannot give the same court to two games. The query for waiting tickets also uses `FOR UPDATE SKIP LOCKED`, so a ticket that another request is working on is skipped, not called twice.

**API design: why 409 and 422, and why can PATCH not set called?**
422 means a field in the body is wrong, like a bad email. 409 means the request is fine but conflicts with the current state, like an email that already has a ticket, or an illegal status change. 400 means the body is not a JSON object or a query parameter is wrong. PATCH cannot set `called` because calling needs a court and a full game of 4. Only `POST /courts/call-next` knows how to do that safely.

**Validation: where is each rule checked?**
In three layers. The browser (`required`, `maxlength`) helps honest users. Flask and the API check every field again, because anyone can skip the form with curl, and return 400 or 422. The database is the last line: CHECK, foreign keys and UNIQUE reject bad data even if my code has a bug. For example, `ck_tickets_court` only allows a court number while the ticket is `called`.

**Process: what went wrong this week and how did I find it?**
Two things. First, `flask db migrate` generated a script that added a `user_id` column to the `users` table, because an `index=True` line was in the wrong class. I found it because I read the migration before running `upgrade`, and I fixed the model and regenerated it. Second, in Postman, the duplicated create requests all saved to the same variable, so the later PATCH and DELETE requests pointed at the wrong tickets. I found it from the failing tests, and I gave each create request its own variable.

## Weak spots I will say out loud

- Service ids 1, 2 and 3 are hardcoded in the join form and the API.
- There is no login: anyone can use the staff pages and the API.
- Position is order of arrival, not a guaranteed call order, because a ticket whose size does not fit can be skipped.
- Games played counts the ticket owner only.
- Singles (FR-11) is not built.
