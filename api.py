from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import func
from sqlalchemy.orm import joinedload, selectinload
from werkzeug.exceptions import HTTPException

from models import Service, Ticket, db
from queries import queue_position
from courts import COURTS, GAME_SIZE, court_players, courts_in_use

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