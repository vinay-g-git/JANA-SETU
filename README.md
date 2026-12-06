# JANASETU 2.0

Fictional-data civic reporting prototype with a FastAPI backend, browser client, Supabase authentication and storage, and experimental intelligence rules.

## Project map

- `0001_schema.sql` through `0006_recurrence_review.sql` — schema, row-level security, incident confirmation, status updates and intelligence review. Apply in numeric order.
- `supabase/migrations/20261205144751_department_routing.sql` — adds internal department assignment and routing history; apply after `0006_recurrence_review.sql`.
- `supabase/migrations/20261205182442_in_app_notification_reads.sql` — adds per-user read receipts for in-app status notifications; apply after the department-routing migration.
- `schemas.py` — Pydantic request and response contracts.
- `backend/app/main.py` — API, Supabase Auth token validation, database writes, Groq classification and fallback.
- `web/index.html` — landing page; `web/explore.html` — citizen navigation; `web/submit.html` and `web/track.html` — separate reporting and tracking pages. `web/admin.html` contains the role-gated admin dashboard, report list, and Bengaluru report-density map. Dashboard report counts summarize the latest 50 reports, while connection and recurrence suggestions use their existing bounded scans.
- `build_seed.py`, `seed/seed_reports.json`, `test_seed_rules.py` — fictional seed and deterministic heuristic checks.
- `.env.example` — server placeholders. `web/config.js` has separate public browser configuration placeholders.

## Local setup

For the separate Netlify, Render and Supabase demo deployment, see [DEPLOYMENT.md](DEPLOYMENT.md). Local development continues to use `web/config.js` and `.env`.

1. Create a Supabase project and apply `0001_schema.sql` through `0006_recurrence_review.sql` in numeric order, then apply the SQL files in `supabase/migrations/` in timestamp order. Create a private `report-photos` Storage bucket limited to 5 MB JPEG and PNG files.
2. Copy `.env.example` to `.env`, then fill the Supabase URL, anon key, service role key, and (optionally) a verified Groq model ID and API key. Never put the service role key or Groq key in `web/config.js`.
3. Install Python packages with `python -m pip install -r requirements.txt`.
4. Start the API from the project root: `uvicorn backend.app.main:app --reload`.
5. Set `web/config.js` to the public Supabase URL/anon key and API URL. Serve `web/` locally (for example, `python -m http.server 5173 --directory web`) and allow that origin in `CORS_ORIGINS`.
6. Supabase Auth sends a one-time email link. New users get citizen role. Assign an administrator manually in the Supabase SQL editor after confirming their Auth user ID: `update public.profiles set role = 'admin' where id = '<auth-user-uuid>';`.

## API

OpenAPI is available at `/api/v1/openapi.json` and Swagger UI at `/docs`.

- `GET /api/v1/health` — process health.
- `POST /api/v1/complaints` — authenticated citizen submission. Body: `{ "text": "...", "language": "en|kn|hi", "lat": 12.9, "lng": 77.5 }`. Classification failures use `classification_source: "fallback"`; reports still persist.
- `GET /api/v1/complaints/mine` — authenticated user's reports, newest first; accepts `limit` (1–50) and `offset` and returns `reports` plus `has_more`.
- `GET /api/v1/notifications` — the signed-in citizen's recent report status changes; accepts `limit` and `offset` and excludes initial submissions and private notes.
- `POST /api/v1/notifications/{id}/read` — mark an owned status update as read; read receipts persist across sessions.
- `GET /api/v1/map/issue-density` — admin-only approximate 0.01-degree grid counts of non-rejected reports in the Bengaluru pilot bounding box. Counts are based on the latest 1,000 reports and `truncated` signals potentially incomplete results. Locations and counts should not be interpreted as verified severity or official boundaries.
- `GET /api/v1/complaints/code/{code}` — public sanitized status and timeline. Does not return report text, user identity, or coordinates.
- `GET /api/v1/admin/complaints` — authenticated admin complaint list (50 rows by default, maximum 100).
- `POST /api/v1/admin/incidents/confirm` — admin confirms same-category submitted reports as an incident.
- `GET /api/v1/admin/report-groups` — possible groups of unlinked nearby reports based on category, distance and normalized-text similarity. Suggestions require admin review and cover at most 1,000 reports.
- `GET /api/v1/admin/departments` and `PATCH /api/v1/admin/incidents/{id}/department` — list fictional internal departments and assign a confirmed incident. Assignments and changes are recorded with the admin actor; they do not deliver reports to any external authority.
- `PATCH /api/v1/admin/complaints/{id}/status` and `PATCH /api/v1/admin/incidents/{id}/status` — admin status updates with private audit notes and per-report history.
- `GET /api/v1/admin/dependency-candidates` and `POST /api/v1/admin/dependencies/review` — evidence-backed, staff-reviewed possible links.
- `GET /api/v1/admin/hypotheses` and `POST /api/v1/admin/hypotheses` — list and generate suggestions from one confirmed link. Optional Groq generation uses rule metadata and evidence IDs; invalid output falls back to deterministic suggestions.
- `PATCH /api/v1/admin/hypotheses/{id}/review` — review a pending suggestion with `{"review_state":"confirmed"}` or `{"review_state":"rejected"}`. Confirmation is a review decision, not proof of a cause.
- `GET /api/v1/admin/graph` — staff-only incident nodes and reviewed dependency and recurrence edges. The `truncated` flag indicates the response may be incomplete.
- `GET /api/v1/admin/complaints/{id}/photo` — staff-only temporary URL for a report photo, valid for 60 seconds. Treat it as a bearer credential; do not log or cache it.
- `GET /api/v1/admin/recurrences` and `POST /api/v1/admin/recurrences/review` — suspected recurrence evidence and staff review.

## Checks and limits

The app is a prototype, not an official government service. Confirmed incidents and status updates require an admin; changes to linked incidents propagate to their reports. Public tracking omits internal notes. Matching scans at most 1,000 reports and incidents. Possible connections, suspected recurrences, and AI output require human verification; a review does not establish a cause. Hypothesis review currently records the decision but not the reviewer or a review history. The graph API returns at most 500 incidents and 1,000 links of each kind, and indicates when it may be truncated. The API includes per-process, per-direct-peer limits of 60 tracking requests and 15 report submissions per minute. These reset on restart, are not shared across workers, and cannot distinguish users behind a proxy; use a trusted shared gateway or distributed limiter for deployment. Photo upload uses a private bucket; voice input depends on browser speech support. The seed-rule tests use separate thresholds and do not validate real-world accuracy. Supabase JS is loaded from a CDN.

Department labels are illustrative prototype queues, not a verified directory of government bodies. Groq classification (when configured) or the fallback proposes the issue type; a deterministic category mapping suggests an internal queue. Similarity grouping is a rule-based suggestion, not an AI-confirmed incident. An admin must confirm each group and assignment, and must create an incident for a single report before assigning it. No department staff account, dispatch, email, or other external integration is implemented.

Status notifications appear in the header bell on the submit and tracking pages while signed in and refresh approximately every 30 seconds while the tab is visible. A blue dot indicates any unread status update, including older updates outside the displayed page; the numeric unread count covers only updates currently displayed. Notifications use the existing status history, including past updates, and have persistent per-user read receipts. They do not send email, SMS, browser push, or messages while the app is closed.
