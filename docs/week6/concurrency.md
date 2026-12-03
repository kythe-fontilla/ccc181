# Week 6: concurrency

## Two-terminal test

**Test 1: `FOR UPDATE`.** Window 1 locked the oldest waiting ticket. The same
`SELECT` in window 2 waited until window 1 ran `COMMIT`, then returned.
![Window 1](screenshots/skip-locked-window1.png)

**Test 2: `FOR UPDATE SKIP LOCKED`.** Window 1 locked ticket #16. Window 2 did
not wait and returned the next ticket, #17.

![Window 2](screenshots/skip-locked-window2.png)

## The race in my own setting

**Race 1: the same ticket called twice.** Two caretakers press Call next at
the same moment. Both read the same earliest waiting tickets before either has
updated them, so both call the same players and the next team is skipped.
This is protected by a **row lock**: `pick_next_game` selects the waiting
tickets with `FOR UPDATE SKIP LOCKED`, and the locks are released at
`commit()`. A second request skips the locked tickets.

**Race 2: two games on the same court.** Two requests both see Court 1 as
free, lock different tickets, and both assign Court 1. A row lock on tickets
does not stop this, because the court is not a row. It is protected by a
**transaction advisory lock**: `call_next()` runs
`pg_advisory_xact_lock(1)` first, so the second request waits until the first
commits and then reads the updated courts.

**Race 3: the same player joining twice.** Two taps on Join at the same moment
could create two active tickets for one email. This is protected by a
**UNIQUE partial index**, `uq_tickets_one_active_per_user`, so PostgreSQL
refuses the second ticket, and `join()` catches the `IntegrityError`.