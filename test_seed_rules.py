"""Runs the REAL heuristics over the seed and compares with ground truth (precision/recall).
Reference implementation of the rules; the backend should reuse the same functions."""
import json, itertools, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent / "backend"))
from app.geo import haversine_m
from rapidfuzz import fuzz

D = json.loads((pathlib.Path(__file__).parent / "seed/seed_reports.json").read_text(encoding="utf-8"))
REP = {r["id"]: r for r in D["reports"]}
T = D["ground_truth"]
DUP_R, DUP_S, DUP_H, DEP_R, DEP_H, REC_R, REC_S = 100, 55, 72, 200, 48, 100, 60
RULES = [("R1_ROAD_WATERLOG_SEWAGE",("roads","waterlogging"),("drainage_sewage","sewage_overflow")),
         ("R2_ROAD_WATER_LEAK",("roads","road_damage"),("water","water_leakage")),
         ("R3_GARBAGE_BLOCKED_DRAIN",("sanitation","garbage"),("drainage_sewage","blocked_drain"))]

def dist(a, b): return haversine_m(a["lat"],a["lng"],b["lat"],b["lng"])
def sim(a, b): return fuzz.token_set_ratio(a["normalized_text"], b["normalized_text"])
def current(): return [r for r in D["reports"] if not r["id"].startswith("h")]

def dup_pairs():
    out=set()
    for a,b in itertools.combinations(current(),2):
        if a["category"]==b["category"] and dist(a,b)<=DUP_R and sim(a,b)>=DUP_S \
                and abs(a["hours_ago"]-b["hours_ago"])<=DUP_H:
            out.add(tuple(sorted((a["id"],b["id"]))))
    return out

def incidents():
    g={}
    for r in current(): g.setdefault(r["group"],[]).append(r)
    return g

def dep_links():
    inc=incidents(); out=set()
    def cen(rs): return {"lat":sum(r["lat"] for r in rs)/len(rs),"lng":sum(r["lng"] for r in rs)/len(rs)}
    def t0(rs): return max(r["hours_ago"] for r in rs)
    for (ga,ra),(gb,rb) in itertools.combinations(inc.items(),2):
        d=dist(cen(ra),cen(rb)); dt=abs(t0(ra)-t0(rb))
        if d>DEP_R or dt>DEP_H: continue
        ka={(r["category"],r["issue_type"]) for r in ra}; kb={(r["category"],r["issue_type"]) for r in rb}
        for rid,x,y in RULES:
            if (x in ka and y in kb) or (y in ka and x in kb):
                out.add(tuple(sorted((ga,gb)))+(rid,))
    return out

def recurrences():
    out=set(); res=D["historical_resolved_hours_ago"]; hist=[r for r in D["reports"] if r["id"].startswith("h")]
    for g,rs in incidents().items():
        for h in hist:
            for r in rs:
                if (r["category"]==h["category"] and dist(r,h)<=REC_R and sim(r,h)>=REC_S
                        and r["hours_ago"] < res[h["group"]]):
                    out.add((g,h["group"]))
    return out

def prf(found, truth):
    tp=len(found&truth); p=tp/len(found) if found else 1.0; r=tp/len(truth) if truth else 1.0
    return p,r

def test_duplicates():
    truth={tuple(sorted(p)) for p in T["duplicate_pairs"]}; f=dup_pairs()
    print("DUP found",sorted(f),"precision/recall",prf(f,truth)); assert f==truth

def test_dependencies():
    truth={tuple(sorted(p[:2]))+(p[2],) for p in T["dependency_links"]}; f=dep_links()
    print("DEP",sorted(f),prf(f,truth)); assert f==truth

def test_recurrence():
    truth={tuple(p) for p in T["recurrences"]}; f=recurrences()
    print("REC",sorted(f),prf(f,truth)); assert f==truth

def test_seed_size_and_languages():
    assert 25 <= len(D["reports"]) <= 30
    assert {r["language"] for r in D["reports"]} == {"en","kn","hi"}
