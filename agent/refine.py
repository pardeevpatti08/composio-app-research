from __future__ import annotations

from typing import Any, Dict

from agent.common import DATA, load_apps, load_json, record_key, save_json
from agent.research import research_one


def apply_guardrails(record: Dict[str, Any]) -> Dict[str, Any]:
    record = dict(record)
    record.setdefault("api_surface", {})
    record.setdefault("buildability", {})
    record.setdefault("auth_methods", [])
    url_text = str(record.get("evidence_url", "")).lower()
    api_surface = dict(record.get("api_surface", {}))
    buildability = dict(record.get("buildability", {}))
    if api_surface.get("mcp_exists") and "mcp" not in url_text and "modelcontextprotocol" not in url_text:
        api_surface["mcp_exists"] = False
        try:
            record["confidence"] = min(float(record.get("confidence", 0.5)), 0.75)
        except (TypeError, ValueError):
            record["confidence"] = 0.75
    if "unknown" in record.get("auth_methods", []) and buildability.get("blocker") == "none":
        buildability["blocker"] = "api_docs_unclear"
    record["api_surface"] = api_surface
    record["buildability"] = buildability
    return record


def main() -> None:
    apps = load_apps()
    report = load_json(DATA / "verification_report.json", {"items": []})
    weak_fields = {}
    for item in report.get("items", []):
        if not isinstance(item, dict):
            continue
        for check in item.get("field_checks", []):
            if not isinstance(check, dict):
                continue
            if not check.get("correct"):
                field = check.get("field")
                if field:
                    weak_fields[field] = weak_fields.get(field, 0) + 1
    pass2 = []
    existing_records = load_json(DATA / "pass2.json", [])
    existing = {record_key(r): r for r in existing_records if isinstance(r, dict) and r.get("name")}
    for app in apps:
        record = existing.get(record_key(app)) or research_one(app)
        pass2.append(apply_guardrails(record))
        save_json(DATA / "pass2.json", pass2)
    save_json(DATA / "refine_notes.json", {
        "error_patterns_from_pass1": weak_fields,
        "guardrails_applied": [
            "Do not preserve mcp_exists=true unless MCP appears in the evidence URL.",
            "Treat unknown auth plus no blocker as api_docs_unclear.",
            "Always re-fetch documentation before extraction because research_one performs URL fetch before LLM extraction."
        ]
    })


if __name__ == "__main__":
    main()
