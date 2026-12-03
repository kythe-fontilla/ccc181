from itertools import combinations

from sqlalchemy import func, text

from models import Ticket, db

COURTS = [1, 2, 3]
GAME_SIZE = 4


def players_of(t):
    return t.players


def courts_in_use():
    """Return {court_number: [tickets]} for courts with a game in progress."""
    stmt = (db.select(Ticket)
            .where(Ticket.status == "called", Ticket.court.is_not(None))
            .order_by(Ticket.id))
    used = {}
    for t in db.session.scalars(stmt):
        used.setdefault(t.court, []).append(t)
    return used


def court_players(game):
    return sum(players_of(t) for t in game)


def short_court():
    """Return (court_number, gap) for the first court with fewer than 4 players, else None."""
    for c, game in sorted(courts_in_use().items()):
        gap = GAME_SIZE - court_players(game)
        if gap > 0:
            return c, gap
    return None


def pick_next_game(needed=GAME_SIZE):
    """Find waiting tickets that add up to exactly `needed` players.
    Among the possible sets, choose the one with the earliest tickets,
    so nobody is split and passed-over tickets are tried first next time.
    Returns a list of tickets, or None if it cannot be filled yet."""
    waiting = db.session.scalars(
        db.select(Ticket).filter_by(status="waiting")
        .order_by(Ticket.created_at, Ticket.id).limit(12)
        .with_for_update(skip_locked=True)).all()
    best = None
    for size in range(1, len(waiting) + 1):
        for combo in combinations(waiting, size):
            if sum(players_of(t) for t in combo) == needed:
                key = sorted(t.id for t in combo)
                if best is None or key < best[0]:
                    best = (key, list(combo))
    return best[1] if best else None


def first_free_court():
    used = courts_in_use()
    for c in COURTS:
        if c not in used:
            return c
    return None


def call_next_game():
    """Fill a short court, or the first free court, with a game of 4.
    Shared by the web page and the API. It does not flash or redirect.
    Returns a dict: ok, reason, court, group, filled, gap."""
    db.session.execute(text("SELECT pg_advisory_xact_lock(1)"))
    short = short_court()
    if short:
        court, gap = short
        group = pick_next_game(gap)
        if group is None:
            return {"ok": False, "reason": "no_fit", "court": court,
                    "group": [], "filled": True, "gap": gap}
        filled = True
    else:
        court = first_free_court()
        if court is None:
            return {"ok": False, "reason": "all_full", "court": None,
                    "group": [], "filled": False, "gap": None}
        group = pick_next_game()
        if group is None:
            return {"ok": False, "reason": "not_enough", "court": court,
                    "group": [], "filled": False, "gap": None}
        filled = False

    for t in group:
        t.status = "called"
        t.court = court
        t.called_at = func.now()  # the database fills in the time
    db.session.commit()
    return {"ok": True, "reason": None, "court": court, "group": group,
            "filled": filled, "gap": None}