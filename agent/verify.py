from __future__ import annotations

import time
from typing import Any, Dict, List

from agent.common import DATA, VERIFY_SCHEMA, fetch_url, llm_json, load_json, parse_args, record_key, save_json, stable_sample


SYSTEM = """You are an independent verifier. Re-read the fetched documentation text.
For each major field in the submitted record, mark correct only if the document text supports it.
Every field check must include a short exact citation from the document text. If unsupported, say why.
Then produce a corrected ground_truth record using only the fetched evidence.
CRITICAL: Output a valid JSON instance of the schema with actual data values. DO NOT echo the JSON schema definition back to me."""


def verify_record(record: Dict[str, Any]) -> Dict[str, Any]:
    fetched = fetch_url(record["evidence_url"])
    prompt = f"""Submitted record:
{record}

Fetched verification text:
{fetched.get("text", "")[:65000]}

Check fields: category, one_line_description, auth_methods, self_serve, gate_type,
api_surface.type, api_surface.breadth_estimate, api_surface.mcp_exists,
buildability.verdict, buildability.blocker, evidence_url, confidence.
Use the schema exactly."""
    checked = llm_json("verification_result", VERIFY_SCHEMA, SYSTEM, prompt)
    return {"name": record["name"], "evidence_url": record["evidence_url"], **checked}


def summarize_accuracy(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    total = 0
    correct = 0
    by_field: Dict[str, Dict[str, int]] = {}
    for item in items:
        for check in item.get("field_checks", []):
            if not isinstance(check, dict):
                continue
            field = check.get("field")
            if not field:
                continue
            by_field.setdefault(field, {"correct": 0, "total": 0})
            by_field[field]["total"] += 1
            total += 1
            if check.get("correct"):
                by_field[field]["correct"] += 1
                correct += 1
    return {
        "overall": round(correct / total, 4) if total else 0,
        "correct": correct,
        "total": total,
        "by_field": {k: {"accuracy": round(v["correct"] / v["total"], 4), **v} for k, v in sorted(by_field.items())},
    }


def run_verification(input_file: str, output_file: str, sample_names: List[str] | None = None, sample_size: int = 18, seed: int = 20260722) -> Dict[str, Any]:
    records = load_json(DATA / input_file, [])
    by_name = {record_key(r): r for r in records if isinstance(r, dict) and r.get("name")}
    names = sample_names or stable_sample([r["name"] for r in records if isinstance(r, dict) and r.get("name")], sample_size, seed)
    results = []
    for name in names:
        try:
            result = verify_record(by_name[record_key({"name": name})])
        except Exception as exc:
            result = {
                "name": name,
                "evidence_url": "",
                "field_checks": [],
                "ground_truth": {"name": name, "category": "unknown", "one_line_description": "", "auth_methods": [], "self_serve": False, "gate_type": "unknown", "api_surface": {"type": "unknown", "breadth_estimate": "unknown", "mcp_exists": False}, "buildability": {"verdict": "unknown", "blocker": "unknown"}, "evidence_url": "", "confidence": 0.0},
                "notes": repr(exc),
            }
        results.append(result)
        save_json(DATA / output_file, {"input_file": input_file, "sample": names, "accuracy": summarize_accuracy(results), "items": results})
        time.sleep(1)
    report = {"input_file": input_file, "sample": names, "accuracy": summarize_accuracy(results), "items": results}
    save_json(DATA / output_file, report)
    return report


def main() -> None:
    args = parse_args("Verify a stable sample from pass1.json.")
    run_verification("pass1.json", "verification_report.json", sample_size=args.sample_size, seed=args.seed)


if __name__ == "__main__":
    main()
