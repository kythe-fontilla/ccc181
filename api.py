from flask import Blueprint, current_app, jsonify, request, url_for
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload, selectinload
from werkzeug.exceptions import HTTPException

from courts import (COURTS, GAME_SIZE, call_next_game, court_players,
                    courts_in_use)
from models import Service, Ticket, TicketMember, User, db
from queries import queue_position

api = Blueprint("api", __name__, url_prefix="/api/v1")


def problem(status, title, errors=None):
    """One shape for every API error: status, title, and optional field errors."""
    body = {"status": status, "title": title}
    if errors:
        body["errors"] = errors
    return jsonify(body), status


def is_api_request():
    return request.path.startswith("/api/v1")


@api.app_errorhandler(HTTPException)
def handle_http_error(e):
    # Only answer JSON for API paths. HTML pages keep Flask's normal error pages.
    if is_api_request():
        return problem(e.code, e.name)
    return e


@api.app_errorhandler(500)
def handle_server_error(e):
    db.session.rollback()
    current_app.logger.exception("Unhandled error")
    if is_api_request():
        return problem(500, "Something went wrong on the server")
    return e

TICKET_STATUSES = ("waiting", "called", "served", "no-show", "left")


def service_json(s):
    # No avg_minutes: the Service model has no such column.
    return {"id": s.id, "name": s.name}


def ticket_json(t):
    position, in_line = queue_position(t.id)  # (None, None) when not waiting
    return {
        "id": t.id,
        "status": t.status,
        "service_id": t.service_id,
        "service": t.service.name,
        "court": t.court,
        "position": position,
        "in_line": in_line,
        "players": t.players,
        "members": [m.name for m in t.members],
        "created_at": t.created_at.isoformat(),
        "called_at": t.called_at.isoformat() if t.called_at else None,
    }


@api.get("/services")
def list_services():
    stmt = db.select(Service).filter_by(active=True).order_by(Service.id)
    items = db.session.scalars(stmt).all()
    return {"items": [service_json(s) for s in items]}

@api.get("/tickets")
def list_tickets():
    status = request.args.get("status", "waiting")
    if status not in TICKET_STATUSES:
        return problem(400, "Invalid status",
                       {"status": f"Use one of: {', '.join(TICKET_STATUSES)}."})
    try:
        limit = int(request.args.get("limit", 20))
        offset = int(request.args.get("offset", 0))
    except ValueError:
        return problem(400, "limit and offset must be whole numbers")
    if not 1 <= limit <= 100 or offset < 0:
        return problem(400, "limit must be 1 to 100 and offset at least 0")

    total = db.session.scalar(
        db.select(func.count()).select_from(Ticket).where(Ticket.status == status))
    stmt = (db.select(Ticket)
            .where(Ticket.status == status)
            .options(joinedload(Ticket.service), selectinload(Ticket.members))
            .order_by(Ticket.created_at, Ticket.id)
            .limit(limit).offset(offset))
    items = db.session.scalars(stmt).all()
    return {"items": [ticket_json(t) for t in items],
            "total": total, "limit": limit, "offset": offset}


@api.get("/tickets/<int:ticket_id>")
def get_ticket(ticket_id):
    t = db.get_or_404(Ticket, ticket_id)
    return ticket_json(t)

@api.get("/courts")
def list_courts():
    used = courts_in_use()
    items = []
    for c in COURTS:
        game = used.get(c, [])
        players = court_players(game)
        items.append({
            "court": c,
            "in_use": bool(game),
            "tickets": [t.id for t in game],
            "players": players,
            "needs": GAME_SIZE - players if game else None,
        })
    return {"items": items}

@api.post("/tickets")
def create_ticket():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Send a JSON object as the request body")

    errors = {}

    name = data.get("name")
    name = name.strip() if isinstance(name, str) else ""
    if not name or len(name) > 80:
        errors["name"] = "Enter a name (1 to 80 characters)."

    email = data.get("email")
    email = email.strip().lower() if isinstance(email, str) else ""
    if "@" not in email or len(email) > 120:
        errors["email"] = "Enter a valid email address."

    service = None
    service_id = data.get("service_id")
    if (isinstance(service_id, int) and not isinstance(service_id, bool)
            and 1 <= service_id <= 2_147_483_647):
        service = db.session.get(Service, service_id)
    if service is None or not service.active:
        errors["service_id"] = "Choose an active service."
        service = None

    # partner is a list of names, for example ["Ben"] or ["Eli", "Fe", "Gio"]
    raw = data.get("partner", [])
    members = []
    if not isinstance(raw, list) or not all(isinstance(n, str) for n in raw):
        errors["partner"] = "partner must be a list of names."
    else:
        members = [n.strip() for n in raw if n.strip()]
        if any(len(n) > 80 for n in members):
            errors["partner"] = "Each name can have up to 80 characters."
        elif service is not None:
            if service.id == 3:
                members = []  # looking for a partner: names are ignored
            elif service.id == 1 and len(members) != 1:
                errors["partner"] = "This service is for 2 players: send exactly 1 name."
            elif service.id == 2 and len(members) != 3:
                errors["partner"] = "A group of 4 needs exactly 3 other names."

    if errors:
        return problem(422, "Validation failed", errors)

    user = db.session.scalar(db.select(User).filter_by(email=email))
    if user is not None:
        active = db.session.scalar(
            db.select(Ticket).filter_by(user_id=user.id)
            .where(Ticket.status.in_(["waiting", "called"])))
        if active is not None:
            return problem(409, f"This email already has ticket #{active.id}")
    else:
        user = User(name=name, email=email)

    t = Ticket(user=user, service=service,
               members=[TicketMember(name=n) for n in members])
    db.session.add(t)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return problem(409, "This email already has an active ticket")

    body = ticket_json(t)
    return body, 201, {"Location": url_for("api.get_ticket", ticket_id=t.id)}

PATCH_TARGETS = {
    "waiting": ("left", "no-show"),
    "called": ("served", "no-show", "left"),
}


@api.patch("/tickets/<int:ticket_id>")
def update_ticket(ticket_id):
    t = db.get_or_404(Ticket, ticket_id)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return problem(400, "Send a JSON object as the request body")

    new_status = data.get("status")
    if not isinstance(new_status, str) or new_status not in TICKET_STATUSES:
        return problem(422, "Validation failed",
                       {"status": f"Use one of: {', '.join(TICKET_STATUSES)}."})

    if new_status not in PATCH_TARGETS.get(t.status, ()):
        return problem(409, f"Cannot change a {t.status} ticket to {new_status}")

    served = []
    if new_status == "served":
        game = db.session.scalars(
            db.select(Ticket).filter_by(status="called", court=t.court)).all()
        for x in game:
            x.status = "served"
            x.court = None
        served = [x.id for x in game]
    else:
        t.status = new_status
        t.court = None  # the court CHECK only allows a court while called
    db.session.commit()

    body = ticket_json(t)
    if served:
        body["served_tickets"] = served
    return body

@api.delete("/tickets/<int:ticket_id>")
def delete_ticket(ticket_id):
    t = db.get_or_404(Ticket, ticket_id)
    db.session.delete(t)  # hard delete: the row is gone for good
    db.session.commit()
    return "", 204

@api.post("/courts/call-next")
def call_next_courts():
    r = call_next_game()
    if not r["ok"]:
        if r["reason"] == "no_fit":
            title = (f"Court {r['court']} needs {r['gap']} more player(s), "
                     "but no waiting ticket fits")
        elif r["reason"] == "all_full":
            title = "All courts are in use"
        else:
            title = "Not enough waiting players to fill a game of 4"
        return problem(409, title)

    return {
        "court": r["court"],
        "filled_short_court": r["filled"],
        "players": sum(t.players for t in r["group"]),
        "tickets": [ticket_json(t) for t in r["group"]],
    }