# JANASETU 2.0

Fictional-data civic reporting prototype. Priority 0 contract and seed artifacts are present; Priority 1 now has a FastAPI backend and a small browser client. Live P0 checks (Groq quota/model and Supabase access/migration) are still pending because this workspace has no project credentials.

## Project map

- `0001_schema.sql` — Supabase schema, RLS, citizen-profile trigger, and status propagation function. Apply in a Supabase SQL editor or migration workflow before running the API.
- `schemas.py` — Pydantic request and response contracts.
- `backend/app/main.py` — API, Supabase Auth token validation, database writes, Groq classification and fallback.
- `web/` — citizen submit/tracking UI and role-gated admin list.
- `build_seed.py`, `seed/seed_reports.json`, `test_seed_rules.py` — fictional seed and deterministic heuristic checks.
- `.env.example` — server placeholders. `web/config.js` has separate public browser configuration placeholders.

## Local setup

1. Create a Supabase project and apply `0001_schema.sql`.
2. Copy `.env.example` to `.env`, then fill the Supabase URL, anon key, service role key, and (optionally) a verified Groq model ID and API key. Never put the service role key or Groq key in `web/config.js`.
3. Install Python packages with `python -m pip install -r requirements.txt`.
4. Start the API from the project root: `uvicorn backend.app.main:app --reload`.
5. Set `web/config.js` to the public Supabase URL/anon key and API URL. Serve `web/` locally (for example, `python -m http.server 5173 --directory web`) and allow that origin in `CORS_ORIGINS`.
6. Supabase Auth sends a one-time email link. New users get citizen role. Assign an administrator manually in the Supabase SQL editor after confirming their Auth user ID: `update public.profiles set role = 'admin' where id = '<auth-user-uuid>';`.

## API

OpenAPI is available at `/api/v1/openapi.json` and Swagger UI at `/docs`.

- `GET /api/v1/health` — process health.
- `POST /api/v1/complaints` — authenticated citizen submission. Body: `{ "text": "...", "language": "en|kn|hi", "lat": 12.9, "lng": 77.5 }`. Classification failures use `classification_source: "fallback"`; reports still persist.
- `GET /api/v1/complaints/code/{code}` — public sanitized status and timeline. Does not return report text, user identity, or coordinates.
- `GET /api/v1/admin/complaints` — authenticated admin complaint list (50 rows by default, maximum 100).

## Checks and limits

The existing synthetic seed-rule suite currently reports **4 passed**. Its duplicate, dependency, and recurrence scores are 1.0 precision/recall on 29 hand-authored fictional reports; those figures do not validate real-world thresholds. Groq and Supabase credentials, live migration behavior, deployed CORS, and production authentication have not been checked here.

Priority 1 is a prototype foundation. It does not yet include incident confirmation, duplicate candidate output, admin status update UI/API, dependency graph, hypotheses, recurrence API/UI, rate limiting, or an upload flow. Public status notes are omitted so internal staff notes cannot leak through tracking. The client uses Supabase JS from a CDN and needs internet access in the browser.
