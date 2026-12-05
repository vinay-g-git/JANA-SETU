"""JANASETU API. All database writes use the server-only Supabase service key."""
from __future__ import annotations

import os
import secrets
import string
from datetime import datetime, timezone
from typing import Any

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from schemas import Category, ComplaintCreate, ComplaintCreated, PublicTracking
from .intelligence import duplicate_candidates, dependency_candidates

load_dotenv()

app = FastAPI(title="JANASETU API", version="1.0.0", openapi_url="/api/v1/openapi.json")
app.add_middleware(CORSMiddleware, allow_origins=[x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if x.strip()], allow_credentials=True, allow_methods=["GET", "POST", "PATCH"], allow_headers=["Authorization", "Content-Type"])

def config(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise HTTPException(503, f"Server configuration missing: {name}")
    return value

def sb_headers() -> dict[str, str]:
    key = config("SUPABASE_SERVICE_ROLE_KEY")
    return {"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json", "Prefer": "return=representation"}

async def db_request(method: str, path: str, *, params=None, json=None) -> Any:
    base = config("SUPABASE_URL").rstrip("/")
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.request(method, f"{base}/rest/v1/{path}", headers=sb_headers(), params=params, json=json)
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
    async with httpx.AsyncClient(timeout=8) as client:
        response = await client.get(f"{config('SUPABASE_URL').rstrip('/')}/auth/v1/user", headers={"apikey": config("SUPABASE_ANON_KEY"), "Authorization": f"Bearer {token}"})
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
    department_for = {"roads": "Roads", "drainage_sewage": "Drainage and sanitation", "water": "Water services", "sanitation": "Sanitation", "lighting": "Street lighting", "other": "Municipal services"}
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
        severity = int(result["severity"])
        if not 1 <= severity <= 5 or not result.get("normalized_text"):
            raise ValueError("Invalid classification")
        return {"category": category, "issue_type": issue, "severity": severity, "suggested_department": str(result.get("suggested_department", "Municipal services"))[:120], "normalized_text": str(result["normalized_text"])[:2000], "classification_source": "ai"}
    except Exception:
        # The report is still saved; the persisted source makes the fallback visible to staff.
        return fallback

def tracking_code() -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "JS-" + "".join(secrets.choice(alphabet) for _ in range(8))

@app.get("/api/v1/health")
async def health():
    return {"status": "ok"}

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

@app.get("/api/v1/complaints/code/{code}", response_model=PublicTracking)
async def public_tracking(code: str):
    rows = await db_request("GET", "complaints", params={"code": f"eq.{code}", "select": "id,code,status,category,created_at", "limit": "1"})
    if not rows:
        raise HTTPException(404, "Tracking code not found")
    item = rows[0]
    history = await db_request("GET", "status_history", params={"complaint_id": f"eq.{item['id']}", "select": "new_status,created_at,note", "order": "created_at.asc"})
    timeline = [{"status": h["new_status"], "at": h["created_at"], "note": None} for h in history]
    if not timeline:
        timeline = [{"status": item["status"], "at": item["created_at"], "note": None}]
    return {"code": item["code"], "status": item["status"], "category": item["category"], "timeline": timeline}

@app.get("/api/v1/admin/complaints")
async def admin_complaints(_: dict = Depends(require_admin), limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
    fields = "id,code,original_text,normalized_text,language,category,issue_type,severity,suggested_department,classification_source,lat,lng,incident_id,status,created_at"
    rows = await db_request("GET", "complaints", params={"select": fields, "order": "created_at.desc", "limit": str(limit), "offset": str(offset)})
    # Bounded demo scan; larger installations should use indexed spatial/text queries.
    pool = await db_request("GET", "complaints", params={"select": fields, "order": "created_at.desc", "limit": "1000"})
    for row in rows:
        row["duplicate_candidates"] = duplicate_candidates(row, pool)
    return rows

@app.get("/api/v1/admin/dependency-candidates")
async def admin_dependency_candidates(_: dict = Depends(require_admin)):
    rows = await db_request("GET", "complaints", params={"select": "id,incident_id,category,issue_type,lat,lng,created_at", "incident_id": "not.is.null", "order": "created_at.desc", "limit": "1000"})
    return {"candidates": dependency_candidates(rows), "disclaimer": "Suggestions require staff verification; proximity does not establish causation."}
