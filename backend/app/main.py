"""JANASETU API. All database writes use the server-only Supabase service key."""
from __future__ import annotations

import os
import json
import math
import secrets
import string
import time
from collections import deque
from threading import Lock
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote
from uuid import UUID, uuid4

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from schemas import Category, ComplaintCreate, ComplaintCreated, PublicTracking, StatusUpdate, IncidentConfirm, DepartmentAssignment, DependencyCandidateReview, HypothesisRequest, HypothesisLLMOutput, HypothesisReview, RecurrenceReview
from .intelligence import duplicate_candidates, dependency_candidates, incident_recurrences, suggested_report_groups, RULES
from .departments import DEPARTMENTS, department_for_category

load_dotenv()

app = FastAPI(title="JANASETU API", version="1.0.0", openapi_url="/api/v1/openapi.json")

# A bounded per-process protection for the public endpoints. It deliberately uses
# the direct peer address, never untrusted X-Forwarded-For headers.
_rate_events: dict[tuple[str, str], deque[float]] = {}
_rate_lock = Lock()

@app.middleware("http")
async def limit_public_requests(request: Request, call_next):
    path = request.url.path
    bucket = ("tracking" if request.method == "GET" and path.startswith("/api/v1/complaints/code/")
              else "submission" if request.method == "POST" and path == "/api/v1/complaints" else None)
    if bucket:
        now = time.monotonic()
        peer = request.client.host if request.client else "unknown"
        maximum = 60 if bucket == "tracking" else 15
        with _rate_lock:
            expired = [key for key, values in _rate_events.items() if not values or values[-1] <= now - 60]
            for key in expired:
                del _rate_events[key]
            key = (bucket, peer)
            if key not in _rate_events and len(_rate_events) >= 10000:
                return JSONResponse({"detail": "Too many requests"}, status_code=429, headers={"Retry-After": "60"})
            events = _rate_events.setdefault(key, deque())
            while events and events[0] <= now - 60:
                events.popleft()
            if len(events) >= maximum:
                return JSONResponse({"detail": "Too many requests"}, status_code=429, headers={"Retry-After": str(max(1, int(60 - (now - events[0])) + 1))})
            events.append(now)
    return await call_next(request)

app.add_middleware(CORSMiddleware, allow_origins=[x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if x.strip()], allow_credentials=True, allow_methods=["GET", "POST", "PATCH"], allow_headers=["Authorization", "Content-Type"])

def config(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise HTTPException(503, f"Server configuration missing: {name}")
    return value

def sb_headers() -> dict[str, str]:
    key = config("SUPABASE_SERVICE_ROLE_KEY")
    headers = {"apikey": key, "Content-Type": "application/json", "Prefer": "return=representation"}
    if not key.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {key}"
    return headers

async def db_request(method: str, path: str, *, params=None, json=None) -> Any:
    base = config("SUPABASE_URL").rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.request(method, f"{base}/rest/v1/{path}", headers=sb_headers(), params=params, json=json)
    except httpx.RequestError as exc:
        raise HTTPException(503, "Database request failed") from exc
    if response.is_error:
        raise HTTPException(503, "Database request failed")
    return response.json() if response.content else None

async def authenticated_user(authorization: str | None = Header(default=None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Sign in is required")
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(401, "Sign in is required")
    # Supabase Auth validates the token signature, issuer and expiry; never trust decoded JWT claims alone.
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.get(f"{config('SUPABASE_URL').rstrip('/')}/auth/v1/user", headers={"apikey": config("SUPABASE_ANON_KEY"), "Authorization": f"Bearer {token}"})
    except httpx.RequestError as exc:
        raise HTTPException(503, "Authentication service unavailable") from exc
    if response.status_code >= 500:
        raise HTTPException(503, "Authentication service unavailable")
    if response.status_code != 200:
        raise HTTPException(401, "Invalid or expired sign-in")
    user = response.json()
    rows = await db_request("GET", "profiles", params={"id": f"eq.{user['id']}", "select": "role"})
    if not rows:
        raise HTTPException(403, "Profile is not set up")
    return {"id": user["id"], "role": rows[0]["role"]}

async def require_admin(user: dict = Depends(authenticated_user)) -> dict:
    if user["role"] != "admin":
        raise HTTPException(403, "Admin access required")
    return user

async def classify(text: str, language: str) -> dict:
    """Return an explicitly sourced classification; deterministic fallback is always available."""
    lower = text.casefold()
    fallback_kind = "other"
    cues = [
        ("waterlogging", ("waterlogging", "flood", "standing water", "water is standing", "ಜಲಾವೃತ", "ನೀರು ನಿಂತ", "जलभराव", "पानी भरा")),
        ("sewage_overflow", ("sewage", "manhole", "ಸೇವೇಜ್", "ಒಳಚರಂಡಿ", "सीवेज", "मैनहोल")),
        ("road_damage", ("pothole", "road damage", "broken road", "ಗುಂಡಿ", "ರಸ್ತೆ ಹಾನಿ", "गड्ढा", "सड़क टूटी")),
        ("water_leakage", ("leak", "pipe burst", "pipe leaking", "ಸೋರಿಕೆ", "ನೀರು ಸೋರ", "रिसाव", "पाइप फट")),
        ("garbage", ("garbage", "rubbish", "trash", "waste", "ಕಸ", "ಕಸ ತುಂಬ", "कचरा", "कूड़ा")),
        ("blocked_drain", ("blocked drain", "drain blocked", "ಚರಂಡಿ ಕಟ್ಟ", "ಚರಂಡಿ ಮುಚ್ಚ", "नाली बंद", "नाला जाम")),
        ("streetlight_outage", ("streetlight", "street light", "lamp post", "ಬೀದಿ ದೀಪ", "ದೀಪ ಕೆಲಸ", "स्ट्रीट लाइट", "बत्ती बंद")),
    ]
    for issue, words in cues:
        if any(word in lower for word in words):
            fallback_kind = issue
            break
    category_for = {"waterlogging": "roads", "sewage_overflow": "drainage_sewage", "road_damage": "roads", "water_leakage": "water", "garbage": "sanitation", "blocked_drain": "drainage_sewage", "streetlight_outage": "lighting", "other": "other"}
    department_for = {category: DEPARTMENTS[department_for_category(category)] for category in category_for.values()}
    fallback_category = category_for[fallback_kind]
    fallback = {"category": fallback_category, "issue_type": fallback_kind, "severity": 2, "suggested_department": department_for[fallback_category], "normalized_text": text if language == "en" else None, "classification_source": "fallback"}
    try:
        key, model = config("GROQ_API_KEY"), config("GROQ_MODEL")
        timeout = float(os.getenv("GROQ_TIMEOUT_SECONDS", "10"))
        prompt = ("Classify this civic complaint. Return only JSON with category (roads,sanitation,water,lighting,drainage_sewage,other), issue_type (waterlogging,sewage_overflow,road_damage,water_leakage,garbage,blocked_drain,streetlight_outage,other), severity (1-5), suggested_department, normalized_text (English translation/paraphrase). "
                  f"Language={language}. Text={text}")
        async with httpx.AsyncClient(timeout=timeout) as client:
            res = await client.post("https://api.groq.com/openai/v1/chat/completions", headers={"Authorization": f"Bearer {key}"}, json={"model": model, "temperature": 0, "response_format": {"type": "json_object"}, "messages": [{"role": "user", "content": prompt}]})
        res.raise_for_status()
        import json
        result = json.loads(res.json()["choices"][0]["message"]["content"])
        category = Category(result["category"]).value
        allowed_types = {"waterlogging", "sewage_overflow", "road_damage", "water_leakage", "garbage", "blocked_drain", "streetlight_outage", "other"}
        issue = result["issue_type"] if result["issue_type"] in allowed_types else "other"
        if issue != "other" and category_for[issue] != category:
            raise ValueError("Inconsistent category and issue type")
        severity = int(result["severity"])
        if not 1 <= severity <= 5 or not result.get("normalized_text"):
            raise ValueError("Invalid classification")
        return {"category": category, "issue_type": issue, "severity": severity, "suggested_department": department_for[category], "normalized_text": str(result["normalized_text"])[:2000], "classification_source": "ai"}
    except Exception:
        # The report is still saved; the persisted source makes the fallback visible to staff.
        return fallback

def tracking_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "JS-" + "".join(secrets.choice(alphabet) for _ in range(8))

@app.get("/api/v1/health")
async def health():
    return {"status": "ok"}


@app.get("/api/v1/map/issue-density")
async def issue_density(_: dict = Depends(require_admin)):
    """Approximate counts for a Bangalore pilot, without individual report details."""
    rows = await db_request("GET", "complaints", params={
        "select": "lat,lng", "and": "(lat.gte.12.75,lat.lte.13.20,lng.gte.77.40,lng.lte.77.85)",
        "status": "neq.rejected", "order": "created_at.desc,id.desc", "limit": "1000",
    })
    cells = {}
    for row in rows:
        if row.get("lat") is None or row.get("lng") is None:
            continue
        cell = (math.floor(float(row["lat"]) * 100), math.floor(float(row["lng"]) * 100))
        cells[cell] = cells.get(cell, 0) + 1
    points = [{"lat": round((lat + .5) / 100, 3), "lng": round((lng + .5) / 100, 3), "count": count,
               "level": "high" if count >= 10 else "medium" if count >= 4 else "low"}
              for (lat, lng), count in sorted(cells.items())]
    return {"points": points, "truncated": len(rows) >= 1000,
            "area": "Approximate Bangalore pilot area", "grid_degrees": .01}

@app.post("/api/v1/complaints", response_model=ComplaintCreated, status_code=201)
async def create_complaint(body: ComplaintCreate, user: dict = Depends(authenticated_user)):
    classification = await classify(body.text, body.language)
    row = {"code": tracking_code(), "user_id": user["id"], "original_text": body.text, "language": body.language, "lat": body.lat, "lng": body.lng, "status": "submitted", **classification}
    saved = await db_request("POST", "complaints", json=row)
    if not saved:
        raise HTTPException(503, "Could not save complaint")
    item = saved[0]
    # Seed initial timeline entry; independent of AI availability.
    # History write is best effort because the complaint itself is already safely persisted.
    try:
        await db_request("POST", "status_history", json={"complaint_id": item["id"], "new_status": "submitted", "actor_id": user["id"]})
    except HTTPException:
        pass
    return {"id": item["id"], "code": item["code"], **{k: item.get(k) for k in ("classification_source", "category", "issue_type", "suggested_department", "normalized_text")}}

@app.get("/api/v1/complaints/mine")
async def my_complaints(user: dict = Depends(authenticated_user), limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0)):
    """List only the authenticated user's reports; never accept an owner ID from the client."""
    rows = await db_request("GET", "complaints", params={
        "user_id": f"eq.{user['id']}",
        "select": "id,code,original_text,category,status,created_at",
        "order": "created_at.desc,id.desc", "limit": str(limit + 1), "offset": str(offset),
    })
    return {"reports": rows[:limit], "has_more": len(rows) > limit}


@app.get("/api/v1/notifications")
async def list_notifications(user: dict = Depends(authenticated_user), limit: int = Query(30, ge=1, le=50), offset: int = Query(0, ge=0)):
    # Service-role requests bypass RLS: enforce ownership in the inner join.
    rows = await db_request("GET", "status_history", params={
        "select": "id,new_status,created_at,complaints!inner(code,user_id)",
        "complaints.user_id": f"eq.{user['id']}", "old_status": "not.is.null",
        "order": "created_at.desc,id.desc", "limit": str(limit + 1), "offset": str(offset),
    })
    page = rows[:limit]
    receipts = []
    if page:
        event_ids = ",".join(str(UUID(row["id"])) for row in page)
        receipts = await db_request("GET", "notification_reads", params={
            "user_id": f"eq.{user['id']}", "status_history_id": f"in.({event_ids})",
            "select": "status_history_id", "limit": str(limit),
        })
    read_ids = {row["status_history_id"] for row in receipts}
    notifications = [{"id": row["id"], "code": row["complaints"]["code"],
                      "status": row["new_status"], "at": row["created_at"], "read": row["id"] in read_ids}
                     for row in page]
    # Check all owned updates, not just the current page, for the header indicator.
    unread = await db_request("GET", "status_history", params={
        "select": "id,complaints!inner(user_id),notification_reads()",
        "complaints.user_id": f"eq.{user['id']}", "old_status": "not.is.null",
        "notification_reads.user_id": f"eq.{user['id']}", "notification_reads": "is.null", "limit": "1",
    })
    return JSONResponse({"notifications": notifications, "has_more": len(rows) > limit,
                         "has_unread": bool(unread)}, headers={"Cache-Control": "no-store"})


@app.post("/api/v1/notifications/{notification_id}/read")
async def read_notification(notification_id: UUID, user: dict = Depends(authenticated_user)):
    result = await db_request("POST", "rpc/mark_notification_read", json={"p_user": user["id"], "p_history": str(notification_id)})
    if result == "not_found":
        raise HTTPException(404, "Notification not found")
    if result != "read":
        raise HTTPException(503, "Could not mark notification as read")
    return {"read": True}


@app.get("/api/v1/complaints/code/{code}", response_model=PublicTracking)
async def public_tracking(code: str):
    rows = await db_request("GET", "complaints", params={"code": f"eq.{code}", "select": "id,code,status,category,created_at,incidents(department_code)", "limit": "1"})
    if not rows:
        raise HTTPException(404, "Tracking code not found")
    item = rows[0]
    history = await db_request("GET", "status_history", params={"complaint_id": f"eq.{item['id']}", "select": "new_status,created_at,note", "order": "created_at.asc"})
    timeline = [{"status": h["new_status"], "at": h["created_at"], "note": None} for h in history]
    if not timeline:
        timeline = [{"status": item["status"], "at": item["created_at"], "note": None}]
    incident = item.get("incidents") or {}
    return {"code": item["code"], "status": item["status"], "category": item["category"], "timeline": timeline,
            "assigned_department": DEPARTMENTS.get(incident.get("department_code"))}

@app.post("/api/v1/complaints/{complaint_id}/photo", status_code=201)
async def upload_report_photo(complaint_id: UUID, request: Request, user: dict = Depends(authenticated_user)):
    rows = await db_request("GET", "complaints", params={"id": f"eq.{complaint_id}", "user_id": f"eq.{user['id']}", "select": "id,image_path", "limit": "1"})
    if not rows:
        raise HTTPException(404, "Report not found")
    if rows[0].get("image_path"):
        raise HTTPException(409, "This report already has a photo")
    media_type = request.headers.get("content-type", "").split(";")[0].lower()
    if media_type not in ("image/jpeg", "image/png"):
        raise HTTPException(415, "Choose a JPEG or PNG image")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > 5 * 1024 * 1024:
            raise HTTPException(413, "Photo must be 5 MB or smaller")
    if not ((media_type == "image/jpeg" and data.startswith(b"\xff\xd8\xff")) or
            (media_type == "image/png" and data.startswith(b"\x89PNG\r\n\x1a\n"))):
        raise HTTPException(400, "The image file is invalid")
    key = config("SUPABASE_SERVICE_ROLE_KEY")
    headers = {"apikey": key, "Content-Type": media_type, "x-upsert": "false"}
    if not key.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {key}"
    path = f"{user['id']}/{complaint_id}/{uuid4()}.{'jpg' if media_type == 'image/jpeg' else 'png'}"
    base = config("SUPABASE_URL").rstrip("/")
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(f"{base}/storage/v1/object/report-photos/{path}", headers=headers, content=bytes(data))
        if response.is_error:
            raise HTTPException(503, "Photo upload failed; your report is still saved")
        try:
            updated = await db_request("PATCH", "complaints", params={"id": f"eq.{complaint_id}", "user_id": f"eq.{user['id']}", "image_path": "is.null"}, json={"image_path": path})
            if not updated:
                raise HTTPException(409, "A photo was already added to this report")
        except Exception:
            await client.request("DELETE", f"{base}/storage/v1/object/report-photos", headers={"apikey": key, **({"Authorization": f"Bearer {key}"} if not key.startswith("sb_secret_") else {})}, json={"prefixes": [path]})
            raise
    return {"uploaded": True}

@app.get("/api/v1/admin/complaints")
async def admin_complaints(_: dict = Depends(require_admin), limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
    fields = "id,code,original_text,normalized_text,language,category,issue_type,severity,suggested_department,classification_source,lat,lng,incident_id,status,created_at,incidents(department_code,department_routed_at)"
    rows = await db_request("GET", "complaints", params={"select": fields, "order": "created_at.desc", "limit": str(limit), "offset": str(offset)})
    # Bounded demo scan; larger installations should use indexed spatial/text queries.
    pool = await db_request("GET", "complaints", params={"select": fields, "order": "created_at.desc", "limit": "1000"})
    for row in rows:
        row["duplicate_candidates"] = duplicate_candidates(row, pool)
    return rows


@app.get("/api/v1/admin/departments")
async def admin_departments(_: dict = Depends(require_admin)):
    return [{"code": code, "name": name} for code, name in DEPARTMENTS.items()]


@app.get("/api/v1/admin/report-groups")
async def admin_report_groups(_: dict = Depends(require_admin)):
    rows = await db_request("GET", "complaints", params={"select": "id,code,category,normalized_text,lat,lng,created_at", "incident_id": "is.null", "status": "eq.submitted", "order": "created_at.desc,id.desc", "limit": "1000"})
    by_id = {row["id"]: row for row in rows}
    groups = suggested_report_groups(rows)
    for group in groups:
        group["reports"] = [{"id": report_id, "code": by_id[report_id]["code"]} for report_id in group["report_ids"]]
        group["suggested_department_code"] = department_for_category(group["category"])
    return {"groups": groups, "truncated": len(rows) >= 1000,
            "disclaimer": "Possible duplicates require admin confirmation. An internal assignment does not send reports to an external authority."}


@app.patch("/api/v1/admin/incidents/{incident_id}/department")
async def admin_assign_department(incident_id: UUID, body: DepartmentAssignment, user: dict = Depends(require_admin)):
    result = await db_request("POST", "rpc/assign_incident_department", json={"p_incident": str(incident_id), "p_department": body.department_code, "p_actor": user["id"]})
    if result == "forbidden":
        raise HTTPException(403, "Admin access required")
    if result == "not_found":
        raise HTTPException(404, "Incident not found")
    if result not in ("updated", "unchanged"):
        raise HTTPException(503, "Could not assign department")
    return {"department_code": body.department_code, "department_name": DEPARTMENTS[body.department_code],
            "changed": result == "updated", "delivery": "internal_only"}


@app.get("/api/v1/admin/complaints/{complaint_id}/photo")
async def admin_report_photo(complaint_id: UUID, _: dict = Depends(require_admin)):
    rows = await db_request("GET", "complaints", params={"id": f"eq.{complaint_id}", "select": "image_path", "limit": "1"})
    if not rows or not rows[0].get("image_path"):
        raise HTTPException(404, "Report photo not found")
    path = quote(rows[0]["image_path"], safe="/")
    base = config("SUPABASE_URL").rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(f"{base}/storage/v1/object/sign/report-photos/{path}", headers=sb_headers(), json={"expiresIn": 60})
        response.raise_for_status()
        signed = response.json()["signedURL"]
        if not isinstance(signed, str) or not signed.startswith("/object/sign/report-photos/"):
            raise ValueError("Invalid storage response")
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(503, "Photo is temporarily unavailable") from exc
    return JSONResponse({"url": f"{base}/storage/v1{signed}", "expires_in": 60}, headers={"Cache-Control": "no-store"})

@app.patch("/api/v1/admin/complaints/{complaint_id}/status")
async def admin_update_report_status(complaint_id: UUID, body: StatusUpdate, user: dict = Depends(require_admin)):
    result = await db_request("POST", "rpc/update_report_status", json={
        "p_complaint": str(complaint_id), "p_status": body.new_status.value,
        "p_actor": user["id"], "p_note": body.note,
    })
    if result == "not_found":
        raise HTTPException(404, "Report not found")
    if result == "forbidden":
        raise HTTPException(403, "Admin access required")
    if result == "linked_incident":
        raise HTTPException(409, "This report is linked to an incident and must be updated with that incident")
    if result not in ("updated", "unchanged"):
        raise HTTPException(503, "Could not update report status")
    return {"status": body.new_status.value, "changed": result == "updated"}

@app.post("/api/v1/admin/incidents/confirm", status_code=201)
async def admin_confirm_incident(body: IncidentConfirm, user: dict = Depends(require_admin)):
    result = await db_request("POST", "rpc/confirm_report_incident", json={
        "p_complaints": [str(value) for value in body.complaint_ids], "p_actor": user["id"],
    })
    code = result.get("result") if isinstance(result, dict) else None
    if code == "forbidden":
        raise HTTPException(403, "Admin access required")
    if code == "not_found":
        raise HTTPException(404, "One or more reports were not found")
    if code in ("invalid_selection", "incompatible"):
        raise HTTPException(409, "Select up to 50 distinct, submitted, unlinked reports in the same category")
    if code != "created":
        raise HTTPException(503, "Could not confirm incident")
    return {"incident_id": result["incident_id"]}

@app.patch("/api/v1/admin/incidents/{incident_id}/status")
async def admin_update_incident_status(incident_id: UUID, body: StatusUpdate, user: dict = Depends(require_admin)):
    result = await db_request("POST", "rpc/update_incident_status", json={
        "p_incident": str(incident_id), "p_status": body.new_status.value, "p_actor": user["id"], "p_note": body.note,
    })
    if result == "forbidden":
        raise HTTPException(403, "Admin access required")
    if result == "not_found":
        raise HTTPException(404, "Incident not found")
    if result != "updated":
        raise HTTPException(503, "Could not update incident status")
    return {"status": body.new_status.value}

@app.get("/api/v1/admin/dependency-candidates")
async def admin_dependency_candidates(_: dict = Depends(require_admin)):
    candidates = await load_dependency_candidates()
    reviewed = await db_request("GET", "dependency_links", params={"select":"id,incident_a,incident_b,rule_id,review_state", "limit":"1000"})
    states = {(row["incident_a"], row["incident_b"], row["rule_id"]): row for row in reviewed}
    for item in candidates:
        item["review"] = states.get((item["incident_a"], item["incident_b"], item["rule_id"]))
    return {"candidates": candidates, "disclaimer": "Suggestions require staff verification; proximity does not establish causation."}

async def load_dependency_candidates():
    rows = await db_request("GET", "complaints", params={"select": "id,code,incident_id,category,issue_type,lat,lng,created_at", "incident_id": "not.is.null", "order": "created_at.desc", "limit": "1000"})
    by_id = {row["id"]: row for row in rows}
    unique = {}
    for item in dependency_candidates(rows):
        item["incident_a"], item["incident_b"] = sorted((item["incident_a"], item["incident_b"]))
        item["evidence_codes"] = [by_id[report_id]["code"] for report_id in item["evidence_report_ids"]]
        key = (item["incident_a"], item["incident_b"], item["rule_id"])
        if key not in unique or (item["distance_m"], item["time_delta_hours"]) < (unique[key]["distance_m"], unique[key]["time_delta_hours"]):
            unique[key] = item
    return list(unique.values())

@app.post("/api/v1/admin/dependencies/review")
async def admin_review_dependency(body: DependencyCandidateReview, user: dict = Depends(require_admin)):
    pair = sorted((str(body.incident_a), str(body.incident_b)))
    candidate = next((item for item in await load_dependency_candidates()
                      if [item["incident_a"], item["incident_b"]] == pair and item["rule_id"] == body.rule_id), None)
    if not candidate:
        raise HTTPException(404, "This dependency candidate is no longer available")
    result = await db_request("POST", "rpc/review_dependency_candidate", json={
        "p_incident_a": pair[0], "p_incident_b": pair[1], "p_rule_id": body.rule_id,
        "p_distance": candidate["distance_m"], "p_hours": candidate["time_delta_hours"],
        "p_report_ids": candidate["evidence_report_ids"], "p_review": body.review_state, "p_actor": user["id"],
    })
    if not isinstance(result, dict) or result.get("result") != "saved":
        raise HTTPException(403 if isinstance(result, dict) and result.get("result") == "forbidden" else 503, "Could not save dependency review")
    return result

@app.get("/api/v1/admin/hypotheses")
async def admin_list_hypotheses(_: dict = Depends(require_admin)):
    return await db_request("GET", "hypotheses", params={"select":"id,dependency_link_ids,possible_cause,alternatives,departments,verification_required,source,review_state,created_at", "order":"created_at.desc", "limit":"100"})


async def hypothesis_from_ai(rule: tuple, link: dict) -> dict | None:
    """Generate a cautious suggestion using only rule metadata and evidence IDs."""
    key, model = os.getenv("GROQ_API_KEY", "").strip(), os.getenv("GROQ_MODEL", "").strip()
    evidence = link.get("evidence_report_ids") or []
    if not key or not model or not evidence:
        return None
    try:
        payload = {"rule_id": rule[0], "issue_types": [rule[1][1], rule[2][1]],
                   "evidence_report_ids": evidence}
        prompt = ("Provide a cautious civic-issue hypothesis based only on this metadata. "
                  "A link does not prove causation. Return JSON with possible_cause, alternatives "
                  "(1 to 4), suggested_departments, cited_report_ids (from the evidence only), "
                  "and verification_required=true. Do not claim a verified cause. Data: " + json.dumps(payload))
        async with httpx.AsyncClient(timeout=float(os.getenv("GROQ_TIMEOUT_SECONDS", "10"))) as client:
            response = await client.post("https://api.groq.com/openai/v1/chat/completions", headers={"Authorization": f"Bearer {key}"},
                json={"model": model, "temperature": 0, "response_format": {"type": "json_object"}, "messages": [{"role": "user", "content": prompt}]})
        response.raise_for_status()
        output = HypothesisLLMOutput.model_validate_json(response.json()["choices"][0]["message"]["content"])
        cited = {str(item) for item in output.cited_report_ids}
        texts = [output.possible_cause, *output.alternatives, *output.suggested_departments]
        if (not cited.issubset(set(evidence)) or any(not text.strip() or len(text) > 300 for text in texts)
                or any(term in output.possible_cause.casefold() for term in ("verified", "confirmed", "proven", "definitely"))):
            return None
        return {"possible_cause": "Possible cause: " + output.possible_cause[:284], "alternatives": output.alternatives,
                "departments": output.suggested_departments, "source": "ai"}
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError, OverflowError):
        return None

@app.post("/api/v1/admin/hypotheses", status_code=201)
async def admin_create_hypothesis(body: HypothesisRequest, _: dict = Depends(require_admin)):
    ids = list(dict.fromkeys(str(value) for value in body.dependency_link_ids))
    if len(ids) != 1:
        raise HTTPException(422, "Select one confirmed link for each hypothesis")
    rows = await db_request("GET", "dependency_links", params={"id":f"eq.{ids[0]}", "select":"id,rule_id,review_state,evidence_report_ids", "limit":"1"})
    if not rows or rows[0]["review_state"] != "confirmed":
        raise HTTPException(404, "Confirmed dependency link not found")
    rule = next((item for item in RULES if item[0] == rows[0]["rule_id"]), None)
    if not rule:
        raise HTTPException(422, "Unsupported dependency rule")
    record = {"dependency_link_ids":ids, "possible_cause":rule[3], "alternatives":["The reports may be unrelated.", "Another local condition may explain either report."], "departments":["Municipal services"], "verification_required":True, "source":"fallback", "review_state":"pending"}
    generated = await hypothesis_from_ai(rule, rows[0])
    if generated:
        record.update(generated)
    saved = await db_request("POST", "hypotheses", json=record)
    if not saved:
        raise HTTPException(503, "Could not save hypothesis")
    return saved[0]


@app.patch("/api/v1/admin/hypotheses/{hypothesis_id}/review")
async def admin_review_hypothesis(hypothesis_id: UUID, body: HypothesisReview, _: dict = Depends(require_admin)):
    updated = await db_request("PATCH", "hypotheses", params={"id": f"eq.{hypothesis_id}", "review_state": "eq.pending"},
                               json={"review_state": body.review_state})
    if not updated:
        existing = await db_request("GET", "hypotheses", params={"id": f"eq.{hypothesis_id}", "select": "id", "limit": "1"})
        if not existing:
            raise HTTPException(404, "Hypothesis not found")
        raise HTTPException(409, "Hypothesis has already been reviewed")
    return {"id": str(hypothesis_id), "review_state": body.review_state, "verification_required": True}


@app.get("/api/v1/admin/graph")
async def admin_graph(_: dict = Depends(require_admin)):
    """Bounded staff-only graph of incidents and reviewed relationships."""
    nodes = await db_request("GET", "incidents", params={"select": "id,category,issue_type,centroid_lat,centroid_lng,status,created_at,resolved_at", "order": "created_at.desc,id.desc", "limit": "501"})
    links = await db_request("GET", "dependency_links", params={"select": "id,incident_a,incident_b,rule_id,distance_m,time_delta_hours,evidence_report_ids,review_state", "review_state": "eq.confirmed", "order": "created_at.desc,id.desc", "limit": "1000"})
    recurrences = await db_request("GET", "recurrence_links", params={"select": "id,new_incident_id,prior_incident_id,evidence,review_state", "review_state": "eq.confirmed", "order": "created_at.desc,id.desc", "limit": "1000"})
    truncated = len(nodes) > 500 or len(links) >= 1000 or len(recurrences) >= 1000
    nodes = nodes[:500]
    ids = {item["id"] for item in nodes}
    edges = [{**item, "kind": "possible_dependency", "source": item["incident_a"], "target": item["incident_b"]}
             for item in links[:1000] if item["incident_a"] in ids and item["incident_b"] in ids]
    edges += [{**item, "kind": "suspected_recurrence", "source": item["prior_incident_id"], "target": item["new_incident_id"]}
              for item in recurrences[:1000] if item["prior_incident_id"] in ids and item["new_incident_id"] in ids]
    return {"nodes": nodes, "edges": edges, "truncated": truncated,
            "disclaimer": "Reviewed links are suggestions, not verified causes or proof of failed repairs."}

async def load_recurrence_candidates():
    reports = await db_request("GET", "complaints", params={
        "select": "id,code,incident_id,category,normalized_text,lat,lng,created_at",
        "incident_id": "not.is.null", "order": "created_at.desc", "limit": "1000",
    })
    incidents = await db_request("GET", "incidents", params={
        "select": "id,status,resolved_at", "order": "created_at.desc", "limit": "1000",
    })
    return incident_recurrences(reports, incidents)

@app.get("/api/v1/admin/recurrences")
async def admin_recurrences(_: dict = Depends(require_admin)):
    candidates = await load_recurrence_candidates()
    reviews = await db_request("GET", "recurrence_links", params={
        "select": "id,new_incident_id,prior_incident_id,review_state", "limit": "1000",
    })
    indexed = {(row["new_incident_id"], row["prior_incident_id"]): row for row in reviews}
    for candidate in candidates:
        candidate["review"] = indexed.get((candidate["new_incident_id"], candidate["prior_incident_id"]))
    return {"candidates": candidates, "disclaimer": "A suspected recurrence is not proof of a failed repair."}

@app.post("/api/v1/admin/recurrences/review")
async def admin_review_recurrence(body: RecurrenceReview, user: dict = Depends(require_admin)):
    candidate = next((item for item in await load_recurrence_candidates()
                      if item["new_incident_id"] == str(body.new_incident_id)
                      and item["prior_incident_id"] == str(body.prior_incident_id)), None)
    if not candidate:
        raise HTTPException(404, "This recurrence candidate is no longer available")
    result = await db_request("POST", "rpc/review_recurrence_candidate", json={
        "p_new": str(body.new_incident_id), "p_prior": str(body.prior_incident_id),
        "p_evidence": candidate, "p_review": body.review_state, "p_actor": user["id"],
    })
    if not isinstance(result, dict) or result.get("result") != "saved":
        raise HTTPException(403 if isinstance(result, dict) and result.get("result") == "forbidden" else 409, "Could not save recurrence review")
    return result
