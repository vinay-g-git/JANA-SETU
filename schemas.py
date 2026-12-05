"""Frozen API contracts for /api/v1. FastAPI generates OpenAPI from these.
Other members code against these shapes (mock until real endpoints land)."""
from datetime import datetime
from enum import Enum
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field


class Category(str, Enum):
    roads = "roads"; sanitation = "sanitation"; water = "water"
    lighting = "lighting"; drainage_sewage = "drainage_sewage"; other = "other"

class IssueType(str, Enum):
    waterlogging = "waterlogging"; sewage_overflow = "sewage_overflow"; road_damage = "road_damage"
    water_leakage = "water_leakage"; garbage = "garbage"; blocked_drain = "blocked_drain"
    streetlight_outage = "streetlight_outage"; other = "other"

class Status(str, Enum):
    submitted = "submitted"; under_review = "under_review"; in_progress = "in_progress"
    resolved = "resolved"; rejected = "rejected"

class ReviewState(str, Enum):
    pending = "pending"; confirmed = "confirmed"; rejected = "rejected"


# ---- Citizen ----
class ComplaintCreate(BaseModel):
    text: str = Field(min_length=10, max_length=2000)
    language: Literal["en", "kn", "hi"]
    # Approximate Bengaluru pilot bounds; these do not represent an official boundary.
    lat: float = Field(ge=12.75, le=13.20)
    lng: float = Field(ge=77.40, le=77.85)
    # No role, user_id or category from client: the server decides.

class ComplaintCreated(BaseModel):
    id: UUID
    code: str
    classification_source: Literal["ai", "fallback", "pending"]
    category: Category | None
    issue_type: IssueType | None
    suggested_department: str | None
    normalized_text: str | None

class TimelineEntry(BaseModel):
    status: Status
    at: datetime
    note: str | None = None   # sanitized, no actor identity

class PublicTracking(BaseModel):
    """GET /complaints/code/{code}. No coordinates, text or user info."""
    code: str
    status: Status
    category: Category | None
    timeline: list[TimelineEntry]
    assigned_department: str | None = None


# ---- Admin ----
class DuplicateCandidate(BaseModel):
    other_complaint_id: UUID
    distance_m: float
    similarity: float   # 0-100, RapidFuzz on normalized_text

class ComplaintAdminView(BaseModel):
    id: UUID; code: str; original_text: str; normalized_text: str | None
    language: str; category: Category | None; issue_type: IssueType | None
    severity: int | None; suggested_department: str | None
    classification_source: Literal["ai", "fallback"] | None
    lat: float; lng: float; incident_id: UUID | None; status: Status; created_at: datetime
    duplicate_candidates: list[DuplicateCandidate] = []

class StatusUpdate(BaseModel):
    new_status: Status
    note: str | None = Field(default=None, max_length=500)

class IncidentConfirm(BaseModel):
    complaint_ids: list[UUID] = Field(min_length=1)

class DepartmentAssignment(BaseModel):
    department_code: Literal["municipal_drainage", "municipal_roads", "municipal_sanitation", "water_services", "street_lighting", "municipal_review"]

class DependencyEvidence(BaseModel):
    id: UUID
    incident_a: UUID; incident_b: UUID
    rule_id: Literal["R1_ROAD_WATERLOG_SEWAGE", "R2_ROAD_WATER_LEAK", "R3_GARBAGE_BLOCKED_DRAIN"]
    distance_m: float; time_delta_hours: float
    evidence_report_ids: list[UUID]
    review_state: ReviewState

class DependencyReview(BaseModel):
    review_state: Literal["confirmed", "rejected"]

class DependencyCandidateReview(DependencyReview):
    incident_a: UUID
    incident_b: UUID
    rule_id: Literal["R1_ROAD_WATERLOG_SEWAGE", "R2_ROAD_WATER_LEAK", "R3_GARBAGE_BLOCKED_DRAIN"]

class HypothesisRequest(BaseModel):
    dependency_link_ids: list[UUID] = Field(min_length=1)

class HypothesisReview(BaseModel):
    review_state: Literal["confirmed", "rejected"]

class HypothesisLLMOutput(BaseModel):
    """What Groq must return. Any cited ID not in the submitted evidence => reject."""
    possible_cause: str = Field(min_length=1, max_length=300)
    alternatives: list[str] = Field(min_length=1, max_length=4)
    suggested_departments: list[str] = Field(min_length=1, max_length=8)
    cited_report_ids: list[UUID] = Field(min_length=1, max_length=20)
    verification_required: Literal[True]

class Hypothesis(BaseModel):
    id: UUID; dependency_link_ids: list[UUID]; possible_cause: str
    alternatives: list[str]; departments: list[str]
    verification_required: Literal[True]
    source: Literal["ai", "fallback"]; review_state: ReviewState

class RecurrenceView(BaseModel):
    id: UUID; new_incident_id: UUID; prior_incident_id: UUID
    prior_resolved_at: datetime; new_report_at: datetime
    distance_m: float; similarity: float
    wording: Literal["suspected recurrence"] = "suspected recurrence"
    review_state: ReviewState

class RecurrenceReview(BaseModel):
    new_incident_id: UUID
    prior_incident_id: UUID
    review_state: Literal["confirmed", "rejected"]

class ApiError(BaseModel):
    error: str
    detail: str | None = None
