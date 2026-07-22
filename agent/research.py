from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List

from agent.common import DATA, RESEARCH_SCHEMA, append_log, choose_doc_url, fetch_url, llm_json, load_apps, load_json, parse_args, record_key, save_json


SYSTEM = """You extract SaaS developer-platform facts from fetched documentation.
Return only facts supported by the supplied document text. If evidence is missing, use unknown or none_found.
Do not infer MCP support unless the text or URL explicitly mentions MCP/model context protocol."""


def extract_record(app: Dict[str, str], fetched: Dict[str, Any]) -> Dict[str, Any]:
    prompt = f"""App input:
{app}

Fetched evidence URL: {fetched.get("url")}
Fetched text:
{fetched.get("text", "")[:20000]}

Extract the required research record. evidence_url must equal the fetched evidence URL."""
    record = llm_json("research_record", RESEARCH_SCHEMA, SYSTEM, prompt)
    record["evidence_url"] = fetched.get("url") or record.get("evidence_url")
    record["name"] = app["name"]
    return record


def research_one(app: Dict[str, str], retries: int = 4) -> Dict[str, Any]:
    last_error = ""
    for attempt in range(retries + 1):
        try:
            url = choose_doc_url(app["name"], app.get("homepage_url", ""), app.get("docs_url", ""))
            if not url:
                fallback = app.get("homepage_url") or app.get("docs_url") or ""
                if fallback:
                    url = fallback
                else:
                    raise RuntimeError("No search result URL found.")
            fetched = fetch_url(url)
            if not fetched["ok"] or len(fetched.get("text", "")) < 300:
                raise RuntimeError(f"Fetch failed or too little text for {url}")
            record = extract_record(app, fetched)
            append_log({"tool": "research_one", "app": app["name"], "ok": True, "evidence_url": record["evidence_url"]})
            return record
        except Exception as exc:
            last_error = repr(exc)
            append_log({"tool": "research_one", "app": app["name"], "ok": False, "attempt": attempt + 1, "error": repr(exc)})
            if attempt >= retries:
                return {
                    "name": app.get("name", ""),
                    "category": "unknown",
                    "one_line_description": "",
                    "auth_methods": [],
                    "self_serve": False,
                    "gate_type": "unknown",
                    "api_surface": {"type": "unknown", "breadth_estimate": "unknown", "mcp_exists": False},
                    "buildability": {"verdict": "unknown", "blocker": "unknown"},
                    "evidence_url": app.get("homepage_url") or app.get("docs_url") or "",
                    "confidence": 0.0,
                }
            if "429" in repr(exc) or "503" in repr(exc) or "timed out" in repr(exc).lower():
                time.sleep(5 * (attempt + 1))
            else:
                time.sleep(2 ** attempt)


def main() -> None:
    args = parse_args("Run pass1 SaaS app research.")
    apps = load_apps()
    if args.limit:
        apps = apps[: args.limit]
    out_path = DATA / "pass1.json"
    existing: List[Dict[str, Any]] = load_json(out_path, [])
    by_name = {record_key(r): r for r in existing if isinstance(r, dict) and r.get("name")}
    for idx, app in enumerate(apps, start=1):
        if record_key(app) in by_name:
            continue
        record = research_one(app)
        existing.append(record)
        by_name[record_key(record)] = record
        save_json(out_path, existing)
        if idx % args.batch_size == 0:
            time.sleep(max(args.sleep, 5))
        else:
            time.sleep(args.sleep)


if __name__ == "__main__":
    main()
