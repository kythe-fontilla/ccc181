# Week 6 plan: queries and API

## 1a. Questions the app asks

| Question | Who asks | Requirement | Kind of query |
| --- | --- | --- | --- |
| Who is waiting or called, with their name and service? | Caretaker (Swishy) | FR-03 | JOIN of three tables |
| What number am I in my line, out of how many? | Player (Jerald) | FR-02 | Window function |
| How many tickets joined, were served, no-show or left each day? | Caretaker (Swishy) | FR-03 | Aggregate with FILTER, in a CTE |
| Which services had tickets today, including ones with none? | Caretaker (Swishy) | FR-09 | LEFT JOIN with GROUP BY |
| Who has waited longer than average? | Caretaker (Swishy) | FR-06 | Scalar subquery |
| Which players have played the most games, and which waited longest, per day? | Caretaker (Swishy) | FR-06 | GROUP BY with HAVING |

## 1b. API endpoints

| Method and path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| `GET /api/v1/services` | List active services | 200 | | FR-01 |
| `GET /api/v1/tickets?status=waiting` | List tickets, filtered and paged | 200 | 400 | FR-03, FR-08 |
| `POST /api/v1/tickets` | Join the queue (name, email, service, partner names) | 201 | 400, 409, 422 | FR-01, FR-12 |
| `GET /api/v1/tickets/{id}` | One ticket with its position and court | 200 | 404 | FR-02 |
| `PATCH /api/v1/tickets/{id}` | Change status (serve, no-show, leave) | 200 | 404, 409, 422 | FR-03, FR-04 |
| `DELETE /api/v1/tickets/{id}` | Remove a mistaken ticket | 204 | 404 | FR-10 |
| `GET /api/v1/courts` | Courts, which are in use, tickets and players on each | 200 | | FR-05 |
| `POST /api/v1/courts/call-next` | Fill the next free or short court with a game of 4 | 200 | 409 | FR-07, NFR-06 |