"""Deterministic candidate generation. Results are suggestions, never confirmed causes."""
from datetime import datetime
from itertools import combinations
import os
from rapidfuzz import fuzz
from .geo import haversine_m

RULES = (
    ("R1_ROAD_WATERLOG_SEWAGE", ("roads", "waterlogging"), ("drainage_sewage", "sewage_overflow"), "Possible drainage blockage"),
    ("R2_ROAD_WATER_LEAK", ("roads", "road_damage"), ("water", "water_leakage"), "Possible pipeline leakage"),
    ("R3_GARBAGE_BLOCKED_DRAIN", ("sanitation", "garbage"), ("drainage_sewage", "blocked_drain"), "Possible drain obstruction"),
)

def distance(a, b):
    return haversine_m(a["lat"], a["lng"], b["lat"], b["lng"])

def similarity(a, b):
    # No English summary means no reliable multilingual text comparison.
    left, right = a.get("normalized_text"), b.get("normalized_text")
    return fuzz.token_set_ratio(left, right) if left and right else 0.0

def timestamp(value):
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("Timestamp must include a timezone")
    return parsed

def duplicate_candidates(report, others):
    radius = float(os.getenv("DUPLICATE_RADIUS_M", "100"))
    threshold = float(os.getenv("DUPLICATE_SIMILARITY", "75"))
    result = []
    for other in others:
        if report["id"] == other["id"] or not report.get("category") or report["category"] != other.get("category"):
            continue
        metres, score = distance(report, other), similarity(report, other)
        if metres <= radius and score >= threshold:
            result.append({"other_complaint_id": other["id"], "distance_m": round(metres, 1), "similarity": round(score, 1)})
    return sorted(result, key=lambda item: (-item["similarity"], item["distance_m"]))


def suggested_report_groups(reports):
    """Greedy, non-overlapping groups anchored on an actual duplicate match.

    A group is a suggestion, not a confirmed incident. Every member must match
    its anchor, avoiding long chains of unrelated reports across the city.
    """
    groups, used = [], set()
    for anchor in reports:
        if anchor["id"] in used:
            continue
        available = [item for item in reports if item["id"] not in used and item["id"] != anchor["id"]]
        matches = duplicate_candidates(anchor, available)[:49]
        if not matches:
            continue
        ids = [anchor["id"], *(item["other_complaint_id"] for item in matches)]
        groups.append({"category": anchor["category"], "report_ids": ids, "matches": matches})
        used.update(ids)
    return groups

def dependency_candidates(reports):
    """Compare reports in separate confirmed incidents; keep actual report IDs as evidence."""
    radius = float(os.getenv("DEPENDENCY_RADIUS_M", "200"))
    hours = float(os.getenv("DEPENDENCY_WINDOW_HOURS", "48"))
    result = []
    for a, b in combinations(reports, 2):
        if not a.get("incident_id") or not b.get("incident_id") or a["incident_id"] == b["incident_id"] or a.get("category") == b.get("category"):
            continue
        metres = distance(a, b)
        delta = abs((timestamp(a["created_at"]) - timestamp(b["created_at"])).total_seconds()) / 3600
        if metres > radius or delta > hours:
            continue
        kinds = {(a.get("category"), a.get("issue_type")), (b.get("category"), b.get("issue_type"))}
        for rule_id, first, second, cause in RULES:
            if first in kinds and second in kinds:
                result.append({"incident_a": a["incident_id"], "incident_b": b["incident_id"], "rule_id": rule_id,
                               "distance_m": round(metres, 1), "time_delta_hours": round(delta, 2),
                               "evidence_report_ids": [a["id"], b["id"]], "possible_cause": cause,
                               "verification_required": True})
    return result

def recurrence_candidates(report, prior_reports):
    result = []
    for prior in prior_reports:
        if prior.get("status") != "resolved" or not prior.get("resolved_at") or prior.get("category") != report.get("category") or not report.get("category"):
            continue
        if timestamp(report["created_at"]) <= timestamp(prior["resolved_at"]):
            continue
        metres, score = distance(report, prior), similarity(report, prior)
        if metres <= float(os.getenv("RECURRENCE_RADIUS_M", "100")) and score >= float(os.getenv("RECURRENCE_SIMILARITY", "75")):
            result.append({"prior_incident_id": prior["incident_id"], "prior_resolved_at": prior["resolved_at"],
                           "new_report_at": report["created_at"], "distance_m": round(metres, 1),
                           "similarity": round(score, 1), "wording": "suspected recurrence"})
    return result

def incident_recurrences(reports, incidents):
    """Return the strongest report-pair evidence per later/previous incident."""
    by_id = {item["id"]: item for item in incidents}
    historical = []
    current = []
    for report in reports:
        incident = by_id.get(report.get("incident_id"))
        if not incident:
            continue
        if incident.get("status") == "resolved" and incident.get("resolved_at"):
            historical.append({**report, "status": "resolved", "resolved_at": incident["resolved_at"]})
        current.append(report)
    best = {}
    for report in current:
        for prior in historical:
            if report["incident_id"] == prior["incident_id"]:
                continue
            matches = recurrence_candidates(report, [prior])
            if not matches:
                continue
            evidence = {**matches[0], "new_incident_id": report["incident_id"],
                        "new_report_id": report["id"], "prior_report_id": prior["id"],
                        "new_report_code": report["code"], "prior_report_code": prior["code"]}
            key = (evidence["new_incident_id"], evidence["prior_incident_id"])
            if key not in best or (evidence["similarity"], -evidence["distance_m"]) > (best[key]["similarity"], -best[key]["distance_m"]):
                best[key] = evidence
    return list(best.values())
