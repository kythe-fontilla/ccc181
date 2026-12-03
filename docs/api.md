# ShuttleStack API

Base URL: `http://127.0.0.1:5000/api/v1`

All responses are JSON. Errors have this shape:

```json
{"status": 404, "title": "Not Found"}
```

Validation errors (422) add an `errors` object keyed by field name.

There is no login yet: anyone who can reach the server can call every endpoint.

## Endpoints

| Method and path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| `GET /services` | List active services | 200 | | FR-01 |
| `GET /tickets?status=&limit=&offset=` | List tickets by status, paged | 200 | 400 | FR-03, FR-08 |
| `POST /tickets` | Join the queue | 201 | 400, 409, 422 | FR-01, FR-12 |
| `GET /tickets/{id}` | One ticket with position and court | 200 | 404 | FR-02 |
| `PATCH /tickets/{id}` | Change status (served, no-show, left) | 200 | 404, 409, 422 | FR-03, FR-04 |
| `DELETE /tickets/{id}` | Delete a mistaken ticket | 204 | 404 | FR-10 |
| `GET /courts` | Courts in use or free, with tickets and players | 200 | | FR-05 |
| `POST /courts/call-next` | Fill the next free or short court with a game of 4 | 200 | 409 | FR-07, NFR-06 |

## Notes for clients

- `PATCH` cannot set `called`. Calling needs a court and a full game of 4 players, so only `POST /courts/call-next` does it. A `PATCH` to `called` returns 409.
- Serving a called ticket serves the whole game on that court. The response lists them in `served_tickets`.
- `position` and `in_line` are `null` for a ticket that is not waiting. Position is order of arrival across all services, not a guaranteed call order.
- `POST /tickets` takes `partner` as a list of names. Service 1 needs exactly 1 name, service 2 needs exactly 3, and service 3 ignores names.

## GET /services

Lists the active services. Switched-off services are not shown.

**Success: 200**

```json
{
    "items": [
        {
            "id": 1,
            "name": "Doubles: with a partner"
        },
        {
            "id": 2,
            "name": "Doubles: group of 4"
        },
        {
            "id": 3,
            "name": "Doubles: looking for a partner"
        }
    ]
}
```

## GET /tickets

Lists tickets with one status, oldest first, in pages.

| Parameter | Default | Rule |
| --- | --- | --- |
| `status` | `waiting` | One of `waiting`, `called`, `served`, `no-show`, `left` |
| `limit` | 20 | 1 to 100 |
| `offset` | 0 | 0 or more |

`total` is the number of tickets with that status, not the size of the page.

**Success: 200** for `GET /tickets?status=served&limit=2`

```json
{
    "items": [
        {
            "called_at": "2026-12-03T02:12:28.309501+00:00",
            "court": null,
            "created_at": "2026-12-03T02:12:26.353050+00:00",
            "id": 1,
            "in_line": null,
            "members": [],
            "players": 1,
            "position": null,
            "service": "Doubles: looking for a partner",
            "service_id": 3,
            "status": "served"
        },
        {
            "called_at": "2026-12-03T02:12:28.309501+00:00",
            "court": null,
            "created_at": "2026-12-03T02:12:26.681882+00:00",
            "id": 2,
            "in_line": null,
            "members": [],
            "players": 1,
            "position": null,
            "service": "Doubles: looking for a partner",
            "service_id": 3,
            "status": "served"
        }
    ],
    "limit": 2,
    "offset": 0,
    "total": 8
}
```

**Error: 400** for `GET /tickets?status=nope`

```json
{
    "errors": {
        "status": "Use one of: waiting, called, served, no-show, left."
    },
    "status": 400,
    "title": "Invalid status"
}
```

## GET /tickets/{id}

Returns one ticket. `position` and `in_line` are `null` unless the ticket is waiting.

**Success: 200** for `GET /tickets/11`

```json
{
    "called_at": null,
    "court": null,
    "created_at": "2026-12-03T02:36:30.347347+00:00",
    "id": 11,
    "in_line": 1,
    "members": [],
    "players": 1,
    "position": 1,
    "service": "Doubles: looking for a partner",
    "service_id": 3,
    "status": "waiting"
}
```

**Error: 404** for `GET /tickets/99999`

```json
{
    "status": 404,
    "title": "Not Found"
}
```

## POST /tickets

Joins the queue and returns the new ticket with its position.

**Body** (JSON)

| Field | Rule |
| --- | --- |
| `name` | Required, 1 to 80 characters |
| `email` | Required, contains `@`, at most 120 characters |
| `service_id` | Required whole number of an active service |
| `partner` | List of names. Service 1: exactly 1. Service 2: exactly 3. Service 3: ignored |

A person can have only one waiting or called ticket at a time (FR-12).

**Success: 201** for `{"name": "Mia", "email": "t1_...@test.local", "service_id": 3}`. The `Location` header is the path of the new ticket, for example `/api/v1/tickets/11`.

```json
{
    "called_at": null,
    "court": null,
    "created_at": "2026-12-03T02:36:30.347347+00:00",
    "id": 11,
    "in_line": 1,
    "members": [],
    "players": 1,
    "position": 1,
    "service": "Doubles: looking for a partner",
    "service_id": 3,
    "status": "waiting"
}
```

**Error: 409** when the email already has an active ticket

```json
{
    "status": 409,
    "title": "This email already has ticket #11"
}
```

**Error: 422** when fields are invalid. Every wrong field is listed.

```json
{
    "errors": {
        "email": "Enter a valid email address.",
        "name": "Enter a name (1 to 80 characters).",
        "partner": "partner must be a list of names.",
        "service_id": "Choose an active service."
    },
    "status": 422,
    "title": "Validation failed"
}
```

A body that is not a JSON object returns 400.

## PATCH /tickets/{id}

Changes a ticket's status. Only these changes are allowed:

| From | To |
| --- | --- |
| `waiting` | `left`, `no-show` |
| `called` | `served`, `no-show`, `left` |

Setting `called` is not allowed here. Use `POST /courts/call-next`. Serving a called ticket serves every ticket on that court, and the ids are listed in `served_tickets`.

**Body** (JSON): `{"status": "served"}`

**Success: 200** for `PATCH /tickets/6` with `{"status": "served"}`

```json
{
    "called_at": "2026-12-03T02:13:48.387607+00:00",
    "court": null,
    "created_at": "2026-12-03T02:13:46.323314+00:00",
    "id": 6,
    "in_line": null,
    "members": [],
    "players": 1,
    "position": null,
    "service": "Doubles: looking for a partner",
    "service_id": 3,
    "served_tickets": [6, 7, 8, 9],
    "status": "served"
}
```

**Error: 409** for a change that is not allowed, such as `left` to `left`

```json
{
    "status": 409,
    "title": "Cannot change a left ticket to left"
}
```

A missing or unknown `status` returns 422. A body that is not a JSON object returns 400.

## DELETE /tickets/{id}

Permanently deletes a ticket, for example one created by mistake. Its listed members are deleted with it. To keep a record, use `PATCH` with `left` instead.

**Success: 204** with no body.

**Error: 404** when the ticket does not exist, including a second delete of the same ticket

```json
{
    "status": 404,
    "title": "Not Found"
}
```

## GET /courts

Lists the three courts. `needs` is how many more players a court needs to reach 4, and is `null` for a free court.

**Success: 200** while court 1 has a game

```json
{
    "items": [
        {
            "court": 1,
            "in_use": true,
            "needs": 0,
            "players": 4,
            "tickets": [6, 7, 8, 9]
        },
        {
            "court": 2,
            "in_use": false,
            "needs": null,
            "players": 0,
            "tickets": []
        },
        {
            "court": 3,
            "in_use": false,
            "needs": null,
            "players": 0,
            "tickets": []
        }
    ]
}
```

## POST /courts/call-next

Takes the earliest waiting tickets that add up to exactly 4 players, never splitting a ticket, and puts them on the first short or free court. No body.

**Success: 200**

```json
{
    "court": 1,
    "filled_short_court": false,
    "players": 4,
    "tickets": [
        {
            "called_at": "2026-12-03T02:13:48.387607+00:00",
            "court": 1,
            "created_at": "2026-12-03T02:13:46.323314+00:00",
            "id": 6,
            "in_line": null,
            "members": [],
            "players": 1,
            "position": null,
            "service": "Doubles: looking for a partner",
            "service_id": 3,
            "status": "called"
        },
        {
            "called_at": "2026-12-03T02:13:48.387607+00:00",
            "court": 1,
            "created_at": "2026-12-03T02:13:46.731810+00:00",
            "id": 7,
            "in_line": null,
            "members": [],
            "players": 1,
            "position": null,
            "service": "Doubles: looking for a partner",
            "service_id": 3,
            "status": "called"
        },
        {
            "called_at": "2026-12-03T02:13:48.387607+00:00",
            "court": 1,
            "created_at": "2026-12-03T02:13:46.904091+00:00",
            "id": 8,
            "in_line": null,
            "members": [],
            "players": 1,
            "position": null,
            "service": "Doubles: looking for a partner",
            "service_id": 3,
            "status": "called"
        },
        {
            "called_at": "2026-12-03T02:13:48.387607+00:00",
            "court": 1,
            "created_at": "2026-12-03T02:13:47.045295+00:00",
            "id": 9,
            "in_line": null,
            "members": [],
            "players": 1,
            "position": null,
            "service": "Doubles: looking for a partner",
            "service_id": 3,
            "status": "called"
        }
    ]
}
```

**Error: 409** when nothing can be called. The title says why: "All courts are in use", "Not enough waiting players to fill a game of 4", or "Court N needs M more player(s), but no waiting ticket fits".

```json
{
    "status": 409,
    "title": "Not enough waiting players to fill a game of 4"
}
```
