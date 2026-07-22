from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Dict, List

from agent.common import DATA, load_json, save_json


def top(counter: Counter, n: int = 8) -> List[Dict[str, Any]]:
    total = sum(counter.values())
    return [{"name": key, "count": count, "share": round(count / total, 3) if total else 0} for key, count in counter.most_common(n)]


def main() -> None:
    records = load_json(DATA / "pass2.json", [])
    auth = Counter(method for r in records for method in r.get("auth_methods", []))
    blockers = Counter(r.get("buildability", {}).get("blocker", "unknown") for r in records)
    category_counts = Counter(r.get("category", "unknown") for r in records)
    category_gates = defaultdict(lambda: Counter())
    for r in records:
        category_gates[r.get("category", "unknown")]["self_serve" if r.get("self_serve") else "gated"] += 1

    insights: List[str] = []
    if records:
        most_auth, most_auth_count = auth.most_common(1)[0]
        insights.append(f"{most_auth} is the most common observed auth method, appearing in {most_auth_count} of {len(records)} researched apps.")
        
        # 1. Auth-distribution breakdown
        auth_dist = ", ".join(f"{method}: {count}" for method, count in auth.most_common(4))
        insights.append(f"Auth method distribution (top 4): {auth_dist}.")
        
        most_blocker, blocker_count = blockers.most_common(1)[0]
        insights.append(f"The most common buildability blocker is {most_blocker}, affecting {blocker_count} apps.")
        
        gated_categories = sorted(
            ((cat, counts["gated"], counts["self_serve"]) for cat, counts in category_gates.items()),
            key=lambda row: row[1],
            reverse=True,
        )
        if gated_categories:
            cat, gated, self_serve = gated_categories[0]
            insights.append(f"{cat} has the highest gated count in this dataset: {gated} gated vs {self_serve} self-serve apps.")
            
            # 2. Self-serve vs Gated by category cluster
            self_serve_dom = [c for c, g, s in gated_categories if s > g]
            gated_dom = [c for c, g, s in gated_categories if g >= s and g > 0]
            insights.append(f"Categories dominated by self-serve: {', '.join(self_serve_dom[:3])}. Categories heavily gated: {', '.join(gated_dom[:3])}.")
            
        # 3. Easy-wins vs Outreach-needed cluster
        easy_wins = sum(1 for r in records if r.get("buildability", {}).get("blocker") == "none" and r.get("buildability", {}).get("verdict") in ["easy", "moderate"])
        outreach_needed = sum(1 for r in records if r.get("buildability", {}).get("blocker") != "none" and r.get("buildability", {}).get("blocker") != "unknown")
        insights.append(f"Integration readiness: {easy_wins} apps are 'easy wins' (no blockers, easy/moderate buildability), while {outreach_needed} require outreach or unblocking.")
    else:
        insights.append("No pass2 records exist yet; run the pipeline after populating data/apps.json.")

    save_json(DATA / "patterns.json", {
        "record_count": len(records),
        "auth_methods": top(auth),
        "blockers": top(blockers),
        "categories": top(category_counts),
        "self_serve_by_category": {
            cat: {"self_serve": counts["self_serve"], "gated": counts["gated"]}
            for cat, counts in sorted(category_gates.items())
        },
        "insights": insights,
    })

if __name__ == "__main__":
    main()
