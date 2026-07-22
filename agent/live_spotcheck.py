"""Live spot-check: fetch evidence URLs and compare against pass1/pass2 records.

This script uses ONLY native Python (urllib.request for HTTP, re for text
extraction, json/pathlib for file I/O).  Zero shell commands, zero heredocs,
zero bash/PowerShell-specific syntax.  Runs identically on any OS.
"""
from __future__ import annotations

import json
import re
import ssl
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"

# ── 5 apps chosen from the audit's verification sample ──────────────────────
SPOT_APPS = ["GitHub", "Stripe", "Slack", "Notion", "HubSpot"]


# ── HTML-to-text (in-process, no shell pipes) ───────────────────────────────
def html_to_text(raw: str) -> str:
    """Strip HTML tags and decode entities — pure Python, no external tools."""
    import html as html_mod
    raw = re.sub(r"(?is)<(script|style|noscript).*?</\1>", " ", raw)
    raw = re.sub(r"(?is)<br\s*/?>", "\n", raw)
    raw = re.sub(r"(?is)</(p|li|h[1-6]|tr|div)>", "\n", raw)
    raw = re.sub(r"(?is)<[^>]+>", " ", raw)
    return html_mod.unescape(raw)


def clean_text(text: str) -> str:
    text = re.sub(r"\s+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


# ── Native HTTP fetch — no subprocess, no shell, no heredoc ─────────────────
def live_fetch(url: str, *, timeout: int = 30) -> Dict[str, Any]:
    """Fetch a URL using urllib.request. Returns {ok, status, text, error}."""
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; AI Product Ops live-spotcheck)",
        "Accept": "text/html,application/json,text/plain,*/*",
    }
    # Allow self-signed / expired certs on reader proxies (best-effort)
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
            status = resp.status
            content_type = resp.headers.get("content-type", "")
            raw = resp.read(1_500_000)
        text = raw.decode("utf-8", errors="replace")
        if "html" in content_type.lower():
            text = html_to_text(text)
        text = clean_text(text)[:120_000]
        return {"ok": True, "status": status, "text": text, "error": None}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "status": exc.code, "text": "", "error": f"HTTP {exc.code}: {exc.reason}"}
    except Exception as exc:
        return {"ok": False, "status": None, "text": "", "error": repr(exc)}


# ── Signal extraction — in-process regex, no shell grep/awk ─────────────────
AUTH_SIGNALS = {
    "oauth2":       r"(?i)\boauth\s*2?\.?0?\b",
    "api_key":      r"(?i)\bapi[\s_-]?key\b",
    "bearer_token": r"(?i)\bbearer[\s_-]?token\b",
    "basic_auth":   r"(?i)\bbasic[\s_-]?auth(?:entication)?\b",
    "jwt":          r"(?i)\bjwt\b|\bjson[\s_-]?web[\s_-]?token\b",
    "pat":          r"(?i)\bpersonal[\s_-]?access[\s_-]?token\b",
}

SELF_SERVE_SIGNALS = re.compile(
    r"(?i)(sign[\s_-]?up|create[\s_-]?(?:a(?:n)?[\s_-]?)?account|get[\s_-]?started[\s_-]?free|free[\s_-]?tier|register)",
)

API_TYPE_SIGNALS = {
    "rest":    r"(?i)\bREST(?:ful)?\s+API\b",
    "graphql": r"(?i)\bgraphql\b",
    "webhook": r"(?i)\bwebhook\b",
    "sdk":     r"(?i)\bSDK\b",
}


def extract_signals(text: str) -> Dict[str, Any]:
    """Extract auth, self-serve, and API-surface signals from page text."""
    found_auth: List[str] = []
    for method, pattern in AUTH_SIGNALS.items():
        if re.search(pattern, text):
            found_auth.append(method)

    self_serve_match = bool(SELF_SERVE_SIGNALS.search(text))

    found_api_types: List[str] = []
    for api_type, pattern in API_TYPE_SIGNALS.items():
        if re.search(pattern, text):
            found_api_types.append(api_type)

    return {
        "auth_methods_found": sorted(found_auth),
        "self_serve_signals": self_serve_match,
        "api_types_found": sorted(found_api_types),
    }


# ── Comparison logic ────────────────────────────────────────────────────────
def _normalize_url(url: str) -> str:
    """Strip Jina reader proxy prefix if present, for fair comparison."""
    for prefix in ["https://r.jina.ai/http://r.jina.ai/http://", "https://r.jina.ai/"]:
        if url.startswith(prefix):
            url = url[len(prefix):]
    return url.rstrip("/")


def find_record(records: List[Dict], app_name: str) -> Optional[Dict]:
    key = app_name.lower().strip()
    for r in records:
        if isinstance(r, dict) and r.get("name", "").lower().strip() == key:
            return r
    return None


def compare_field(field: str, recorded_value: Any, found_in_page: Any) -> Dict[str, Any]:
    """Compare a single field and decide match/no-match."""
    if field == "auth_methods":
        rec_set = set(recorded_value) if isinstance(recorded_value, list) else set()
        found_set = set(found_in_page) if isinstance(found_in_page, list) else set()
        overlap = rec_set & found_set
        match = len(overlap) > 0 if rec_set else not found_set
        notes = f"overlap={sorted(overlap)}" if overlap else "no overlap"
        return {"match": match, "notes": notes}

    if field == "self_serve":
        # recorded is bool, found_in_page is bool (presence of signup language)
        match = recorded_value == found_in_page
        return {"match": match, "notes": "signal-based comparison"}

    if field == "api_surface.type":
        rec_lower = str(recorded_value).lower()
        mapping = {"api": "rest", "mixed": None, "graphql": "graphql", "sdk": "sdk", "webhook_only": "webhook"}
        expected = mapping.get(rec_lower, rec_lower)
        if expected is None:
            # "mixed" matches if we found more than one type
            match = len(found_in_page) > 1 if isinstance(found_in_page, list) else False
            return {"match": match, "notes": "mixed -> multiple types"}
        match = expected in (found_in_page if isinstance(found_in_page, list) else [])
        return {"match": match, "notes": f"expected={expected}"}

    return {"match": False, "notes": "unsupported field comparison"}


# ── Main entry point ────────────────────────────────────────────────────────
def run_spotcheck() -> List[Dict[str, Any]]:
    # Load pass1 and pass2 using native file I/O
    pass1_path = DATA / "pass1.json"
    pass2_path = DATA / "pass2.json"

    pass1: List[Dict] = json.loads(pass1_path.read_text(encoding="utf-8")) if pass1_path.exists() else []
    pass2: List[Dict] = json.loads(pass2_path.read_text(encoding="utf-8")) if pass2_path.exists() else []

    results: List[Dict[str, Any]] = []

    for app_name in SPOT_APPS:
        p1_rec = find_record(pass1, app_name)
        p2_rec = find_record(pass2, app_name)
        record = p2_rec or p1_rec  # prefer pass2
        if not record:
            results.append({
                "app": app_name,
                "evidence_url": None,
                "fetched_ok": False,
                "checks": [],
                "notes": "App not found in pass1.json or pass2.json",
            })
            continue

        raw_url = record.get("evidence_url", "")
        clean_url = _normalize_url(raw_url)
        if not clean_url:
            results.append({
                "app": app_name,
                "evidence_url": raw_url,
                "fetched_ok": False,
                "checks": [],
                "notes": "No evidence_url recorded for this app",
            })
            continue

        print(f"  Fetching {app_name}: {clean_url}")
        fetch_result = live_fetch(clean_url)

        if not fetch_result["ok"]:
            results.append({
                "app": app_name,
                "evidence_url": clean_url,
                "fetched_ok": False,
                "checks": [],
                "notes": f"Fetch failed: {fetch_result['error']}",
            })
            continue

        page_text = fetch_result["text"]
        signals = extract_signals(page_text)
        text_length = len(page_text)

        # Build per-field checks
        checks: List[Dict[str, Any]] = []

        # Check across both passes
        for pass_label, rec in [("pass1", p1_rec), ("pass2", p2_rec)]:
            if not rec:
                continue
            # auth_methods
            auth_cmp = compare_field("auth_methods", rec.get("auth_methods", []), signals["auth_methods_found"])
            checks.append({
                "source": pass_label,
                "field": "auth_methods",
                "recorded_value": rec.get("auth_methods", []),
                "found_in_page": signals["auth_methods_found"],
                "match": auth_cmp["match"],
                "notes": auth_cmp["notes"],
            })
            # self_serve
            ss_cmp = compare_field("self_serve", rec.get("self_serve", False), signals["self_serve_signals"])
            checks.append({
                "source": pass_label,
                "field": "self_serve",
                "recorded_value": rec.get("self_serve", False),
                "found_in_page": signals["self_serve_signals"],
                "match": ss_cmp["match"],
                "notes": ss_cmp["notes"],
            })
            # api_surface.type
            api_type = rec.get("api_surface", {}).get("type", "unknown")
            at_cmp = compare_field("api_surface.type", api_type, signals["api_types_found"])
            checks.append({
                "source": pass_label,
                "field": "api_surface.type",
                "recorded_value": api_type,
                "found_in_page": signals["api_types_found"],
                "match": at_cmp["match"],
                "notes": at_cmp["notes"],
            })

        results.append({
            "app": app_name,
            "evidence_url": clean_url,
            "fetched_ok": True,
            "page_text_length": text_length,
            "signals": signals,
            "checks": checks,
            "notes": f"Live-fetched {text_length} chars of text",
        })

    return results


def main() -> None:
    print("=" * 60)
    print("Live Spot-Check — Native Python, No Shell Commands")
    print("=" * 60)
    print(f"  Timestamp : {datetime.now(timezone.utc).isoformat()}")
    print(f"  Apps      : {SPOT_APPS}")
    print()

    results = run_spotcheck()

    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "method": "native_python_urllib_no_shell",
        "apps_checked": SPOT_APPS,
        "results": results,
    }

    # Write using native file I/O (pathlib), not shell redirection
    out_path = DATA / "live_spotcheck.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"\n{'=' * 60}")
    print(f"Results written to: {out_path}")
    print(f"{'=' * 60}")

    # Summary table
    for r in results:
        status = "OK" if r.get("fetched_ok") else "FAIL"
        match_count = sum(1 for c in r.get("checks", []) if c.get("match"))
        total_count = len(r.get("checks", []))
        print(f"  {r['app']:30s} fetch={status:4s}  checks={match_count}/{total_count}  {r.get('notes', '')}")


if __name__ == "__main__":
    main()
