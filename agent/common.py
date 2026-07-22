import argparse
import hashlib
import html
import json
import os
import random
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
LOG_PATH = DATA / "agent_log.jsonl"

RESEARCH_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "name",
        "category",
        "one_line_description",
        "auth_methods",
        "self_serve",
        "gate_type",
        "api_surface",
        "buildability",
        "evidence_url",
        "confidence",
    ],
    "properties": {
        "name": {"type": "string"},
        "category": {"type": "string"},
        "one_line_description": {"type": "string"},
        "auth_methods": {
            "type": "array",
            "items": {
                "type": "string",
                "enum": ["api_key", "oauth2", "basic_auth", "bearer_token", "jwt", "pat", "saml", "none_found", "unknown"],
            },
        },
        "self_serve": {"type": "boolean"},
        "gate_type": {
            "type": "string",
            "enum": ["none", "signup_required", "paid_plan", "approval_required", "partner_program", "enterprise_only", "not_public", "unknown"],
        },
        "api_surface": {
            "type": "object",
            "additionalProperties": False,
            "required": ["type", "breadth_estimate", "mcp_exists"],
            "properties": {
                "type": {"type": "string", "enum": ["none_found", "webhook_only", "api", "sdk", "graphql", "mcp", "mixed", "unknown"]},
                "breadth_estimate": {"type": "string", "enum": ["none", "narrow", "moderate", "broad", "unknown"]},
                "mcp_exists": {"type": "boolean"},
            },
        },
        "buildability": {
            "type": "object",
            "additionalProperties": False,
            "required": ["verdict", "blocker"],
            "properties": {
                "verdict": {"type": "string", "enum": ["easy", "moderate", "hard", "not_buildable", "unknown"]},
                "blocker": {"type": "string", "enum": ["none", "no_public_api_found", "partner_or_enterprise_gate", "oauth_app_review", "api_docs_unclear", "limited_api_surface", "paid_plan_required", "unknown"]},
            },
        },
        "evidence_url": {"type": "string"},
        "confidence": {"type": "number"},
    },
}

VERIFY_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["field_checks", "ground_truth", "notes"],
    "properties": {
        "field_checks": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["field", "correct", "citation", "notes"],
                "properties": {
                    "field": {"type": "string"},
                    "correct": {"type": "boolean"},
                    "citation": {"type": "string"},
                    "notes": {"type": "string"},
                },
            },
        },
        "ground_truth": RESEARCH_SCHEMA,
        "notes": {"type": "string"},
    },
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def append_log(event: Dict[str, Any]) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    payload = {"ts": now_iso(), **event}
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")


def http_json(url: str, *, method: str = "GET", headers: Optional[Dict[str, str]] = None, body: Any = None, timeout: int = 45) -> Any:
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fetch_url_once(url: str, *, timeout: int = 30) -> Dict[str, Any]:
    headers = {"User-Agent": "Mozilla/5.0 (compatible; AI Product Ops research bot)", "Accept": "text/html,application/json,text/plain,*/*"}
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            final_url = resp.geturl()
            content_type = resp.headers.get("content-type", "")
            raw = resp.read(1_500_000)
        text = raw.decode("utf-8", errors="replace")
        if "html" in content_type:
            text = html_to_text(text)
        text = clean_text(text)[:120_000]
        return {"ok": True, "url": final_url, "status": 200, "content_type": content_type, "text": text}
    except Exception as exc:
        return {"ok": False, "url": url, "error": repr(exc), "text": ""}


def reader_url(url: str) -> str:
    if url.startswith("https://r.jina.ai/http://r.jina.ai/http://"):
        return url
    return "https://r.jina.ai/http://r.jina.ai/http://" + url


def fetch_url(url: str, *, timeout: int = 30) -> Dict[str, Any]:
    started = time.time()
    result = _fetch_url_once(url, timeout=timeout)
    text = result.get("text", "")
    should_try_reader = (not result.get("ok") or len(text) < 300) and "r.jina.ai" not in url
    if should_try_reader and re.search(r"docs|developer|developers|api|reference|auth|oauth|help|github.com", url, re.I):
        fallback = _fetch_url_once(reader_url(url), timeout=timeout)
        if fallback.get("ok") and len(fallback.get("text", "")) > len(text):
            fallback["source_url"] = url
            fallback["used_reader_fallback"] = True
            result = fallback
    append_log({"tool": "fetch_url", "url": url, "final_url": result.get("url"), "elapsed_ms": round((time.time() - started) * 1000), "ok": result["ok"], "used_reader_fallback": result.get("used_reader_fallback", False)})
    return result


def html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|noscript).*?</\1>", " ", raw)
    raw = re.sub(r"(?is)<br\s*/?>", "\n", raw)
    raw = re.sub(r"(?is)</(p|li|h[1-6]|tr|div)>", "\n", raw)
    raw = re.sub(r"(?is)<[^>]+>", " ", raw)
    return html.unescape(raw)


def clean_text(text: str) -> str:
    text = re.sub(r"\s+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def search_web(query: str, *, limit: int = 5) -> List[Dict[str, str]]:
    started = time.time()
    provider = "duckduckgo_html"
    results: List[Dict[str, str]] = []
    try:
        if os.getenv("TAVILY_API_KEY"):
            provider = "tavily"
            payload = {"api_key": os.environ["TAVILY_API_KEY"], "query": query, "max_results": limit}
            data = http_json("https://api.tavily.com/search", method="POST", headers={"content-type": "application/json"}, body=payload)
            results = [{"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("content", "")} for r in data.get("results", [])]
        elif os.getenv("BRAVE_API_KEY"):
            provider = "brave"
            url = "https://api.search.brave.com/res/v1/web/search?" + urllib.parse.urlencode({"q": query, "count": limit})
            data = http_json(url, headers={"Accept": "application/json", "X-Subscription-Token": os.environ["BRAVE_API_KEY"]})
            results = [{"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("description", "")} for r in data.get("web", {}).get("results", [])]
        else:
            url = "https://duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query})
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw_page = resp.read(800_000).decode("utf-8", errors="replace")
            for match in re.finditer(r'class="result__a" href="([^"]+)".*?>(.*?)</a>.*?class="result__snippet"[^>]*>(.*?)</a>', raw_page, re.S):
                href = html.unescape(match.group(1))
                parsed = urllib.parse.urlparse(href)
                qs = urllib.parse.parse_qs(parsed.query)
                real_url = qs.get("uddg", [href])[0]
                results.append({"title": clean_text(html_to_text(match.group(2))), "url": real_url, "snippet": clean_text(html_to_text(match.group(3)))})
                if len(results) >= limit:
                    break
    except Exception as exc:
        append_log({"tool": "search_web", "query": query, "provider": provider, "ok": False, "error": repr(exc)})
        return []
    append_log({"tool": "search_web", "query": query, "provider": provider, "ok": True, "result_count": len(results), "elapsed_ms": round((time.time() - started) * 1000)})
    return [r for r in results if r.get("url")]



def candidate_doc_urls(app_name: str, homepage_url: str = "", docs_url: str = "") -> List[str]:
    urls: List[str] = []
    if docs_url:
        urls.append(docs_url)
    if homepage_url:
        urls.append(homepage_url)
        parsed = urllib.parse.urlparse(homepage_url if "://" in homepage_url else "https://" + homepage_url)
        host = parsed.netloc or parsed.path.split("/")[0]
        path = parsed.path.strip("/")
        if any(token in host + "/" + path for token in ["docs", "developer", "api", "github.com"]):
            urls.insert(0, homepage_url)
        base_host = host[4:] if host.startswith("www.") else host
        for prefix in ["developers", "developer", "docs", "api"]:
            urls.append(f"https://{prefix}.{base_host}")
        for suffix in ["developers", "developer", "docs", "api", "docs/api", "api/docs"]:
            urls.append(f"https://{base_host}/{suffix}")
    known = {
        "salesforce": "https://developer.salesforce.com/docs/platform/connect-rest-api/guide/intro_using_oauth.html",
        "hubspot": "https://developers.hubspot.com/docs/api/overview",
        "pipedrive": "https://developers.pipedrive.com/docs/api/v1",
        "zoho crm": "https://www.zoho.com/crm/developer/docs/api/v8/",
        "slack": "https://api.slack.com/authentication",
        "stripe": "https://docs.stripe.com/api",
        "github": "https://docs.github.com/en/rest",
        "notion": "https://developers.notion.com/reference/intro",
        "airtable": "https://airtable.com/developers/web/api/introduction",
        "shopify": "https://shopify.dev/docs/api",
    }
    key = app_name.lower().strip()
    if key in known:
        urls.insert(0, known[key])
    deduped: List[str] = []
    seen = set()
    for url in urls:
        if not url:
            continue
        if not url.startswith("http"):
            url = "https://" + url
        normalized = url.rstrip("/")
        if normalized not in seen:
            seen.add(normalized)
            deduped.append(normalized)
    return deduped

def choose_doc_url(app_name: str, homepage_url: str = "", docs_url: str = "") -> Optional[str]:
    docish_url = re.compile(r"docs|developer|developers|api|reference|auth|oauth|github.com", re.I)
    for url in candidate_doc_urls(app_name, homepage_url, docs_url):
        fetched = fetch_url(url)
        text = fetched.get("text", "")
        final_url = fetched.get("url", url)
        docish = bool(docish_url.search(final_url))
        strong_text = len(re.findall(r"api|developer|docs|oauth|authentication|webhook|sdk|reference", text, re.I)) >= 3
        if fetched.get("ok") and len(text) >= 300 and docish and strong_text:
            return final_url
    queries = [
        f"{app_name} developer API authentication docs",
        f"{app_name} API reference OAuth docs",
    ]
    if homepage_url:
        domain = urllib.parse.urlparse(homepage_url).netloc
        queries.insert(0, f"site:{domain} API authentication developer docs")
    candidates: List[Dict[str, str]] = []
    for query in queries:
        candidates.extend(search_web(query, limit=5))
        time.sleep(0.5)
    preferred = [r for r in candidates if re.search(r"(docs|developer|api|reference|auth|oauth)", r["url"], re.I)]
    pool = preferred or candidates
    return pool[0]["url"] if pool else None



def gemini_schema(schema: Dict[str, Any]) -> Dict[str, Any]:
    unsupported = {"additionalProperties", "$schema", "format"}
    if isinstance(schema, dict):
        out: Dict[str, Any] = {}
        for key, value in schema.items():
            if key in unsupported:
                continue
            if key == "$ref":
                return {"type": "object"}
            out[key] = gemini_schema(value)
        return out
    if isinstance(schema, list):
        return [gemini_schema(item) for item in schema]
    return schema


def extract_gemini_text(data: Dict[str, Any]) -> str:
    candidates = data.get("candidates", [])
    if not candidates:
        raise RuntimeError(f"Gemini returned no candidates: {data}")
    parts = candidates[0].get("content", {}).get("parts", [])
    texts = [part.get("text", "") for part in parts if part.get("text")]
    if not texts:
        raise RuntimeError(f"Gemini returned no text parts: {data}")
    return "".join(texts)

def llm_json(name: str, schema: Dict[str, Any], system: str, user: str, *, temperature: float = 0.0) -> Dict[str, Any]:
    provider = os.getenv("LLM_PROVIDER", "").strip().lower()
    if provider in {"", "local", "ollama"}:
        return _llm_json_ollama(name, schema, system, user, temperature=temperature)

    if provider == "gemini":
        return _llm_json_gemini(name, schema, system, user, temperature=temperature)

    raise RuntimeError("Unsupported LLM_PROVIDER. Use 'local' or 'ollama' for local Ollama inference.")


def _llm_json_ollama(name: str, schema: Dict[str, Any], system: str, user: str, *, temperature: float = 0.0) -> Dict[str, Any]:
    started = time.time()
    try:
        import ollama
    except Exception as exc:
        raise RuntimeError("The Ollama Python package is not available. Install it with pip install ollama.") from exc

    model = os.getenv("LOCAL_LLM_MODEL", "").strip() or os.getenv("OLLAMA_MODEL", "").strip() or "llama3.2"
    try:
        client = ollama.Client()
        response = client.chat(
            model=model,
            messages=[
                {"role": "system", "content": system + "\nYou must output ONLY valid JSON. Do not include markdown, explanations, or code fences."},
                {"role": "user", "content": user + f"\n\nReturn valid JSON matching this schema exactly: {json.dumps(schema)}"},
            ],
            format="json",
            options={"temperature": temperature},
        )
    except Exception as exc:
        append_log({"tool": "ollama_generate_content", "model": model, "schema": name, "ok": False, "status": "error", "elapsed_ms": round((time.time() - started) * 1000)})
        raise RuntimeError(f"Ollama request failed: {exc}") from exc

    append_log({"tool": "ollama_generate_content", "model": model, "schema": name, "ok": True, "elapsed_ms": round((time.time() - started) * 1000)})
    content = response.get("message", {}).get("content", "")
    if not content:
        raise RuntimeError("Ollama returned no content.")

    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)

    candidates = []
    for pattern in [r"\{.*\}", r"\[.*\]"]:
        candidates.extend(re.findall(pattern, cleaned, re.S))
    if candidates:
        for candidate in reversed(candidates):
            trial = candidate.strip()
            try:
                parsed = json.loads(trial)
                if schema.get("type") == "object" and isinstance(parsed, list):
                    continue
                return parsed
            except json.JSONDecodeError:
                continue

    fenced = re.findall(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", cleaned, re.S)
    if fenced:
        for candidate in reversed(fenced):
            try:
                parsed = json.loads(candidate.strip())
                if schema.get("type") == "object" and isinstance(parsed, list):
                    continue
                return parsed
            except json.JSONDecodeError:
                continue

    # Fallback: attempt to parse a JSON object by locating the first balanced brace block.
    if schema.get("type") == "object":
        try:
            start = cleaned.index("{")
            end = cleaned.rindex("}") + 1
            parsed = json.loads(cleaned[start:end])
            if isinstance(parsed, dict):
                return parsed
        except (ValueError, json.JSONDecodeError):
            pass

    # For array schemas, allow arrays as a last resort.
    if schema.get("type") == "array":
        try:
            start = cleaned.index("[")
            end = cleaned.rindex("]") + 1
            return json.loads(cleaned[start:end])
        except (ValueError, json.JSONDecodeError):
            pass

    raise RuntimeError(f"Ollama returned non-JSON content: {content}")


def _llm_json_local(name: str, schema: Dict[str, Any], system: str, user: str, *, temperature: float = 0.0) -> Dict[str, Any]:
    started = time.time()
    base_url = os.getenv("LOCAL_LLM_BASE_URL", "").strip()
    if not base_url:
        raise RuntimeError("LOCAL_LLM_BASE_URL is not set.")
    model = os.getenv("LOCAL_LLM_MODEL", "").strip() or os.getenv("OLLAMA_MODEL", "").strip() or "local-model"
    endpoint = base_url.rstrip("/")
    if not endpoint.endswith(("/v1/chat/completions", "/api/chat")):
        endpoint = f"{endpoint}/v1/chat/completions"

    body = {
        "model": model,
        "temperature": temperature,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user + f"\n\nReturn valid JSON matching this schema: {json.dumps(schema)}"}],
    }
    headers = {"content-type": "application/json"}
    api_key = os.getenv("LOCAL_LLM_API_KEY", "").strip()
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    try:
        data = http_json(endpoint, method="POST", headers=headers, body=body, timeout=600)
    except urllib.error.HTTPError as exc:
        append_log({"tool": "local_llm_generate_content", "model": model, "schema": name, "ok": False, "status": exc.code, "elapsed_ms": round((time.time() - started) * 1000)})
        raise RuntimeError(f"Local LLM API failed with HTTP {exc.code}. Check LOCAL_LLM_BASE_URL and LOCAL_LLM_MODEL.") from exc
    except Exception as exc:
        append_log({"tool": "local_llm_generate_content", "model": model, "schema": name, "ok": False, "status": "error", "elapsed_ms": round((time.time() - started) * 1000)})
        raise RuntimeError(f"Local LLM request failed: {exc}") from exc

    append_log({"tool": "local_llm_generate_content", "model": model, "schema": name, "ok": True, "elapsed_ms": round((time.time() - started) * 1000)})
    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    if not content:
        raise RuntimeError("Local LLM returned no content.")
    return json.loads(content)


def _llm_json_gemini(name: str, schema: Dict[str, Any], system: str, user: str, *, temperature: float = 0.0) -> Dict[str, Any]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Set GEMINI_API_KEY in this PowerShell session to use the Gemini LLM backend.")

    started = time.time()
    model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def build_body(use_schema: bool) -> Dict[str, Any]:
        generation_config: Dict[str, Any] = {"temperature": temperature, "responseMimeType": "application/json"}
        if use_schema:
            generation_config["responseSchema"] = gemini_schema(schema)
        return {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": generation_config,
        }

    body = build_body(use_schema=True)
    try:
        data = http_json(
            url,
            method="POST",
            headers={"content-type": "application/json", "x-goog-api-key": api_key},
            body=body,
            timeout=300,
        )
    except urllib.error.HTTPError as exc:
        append_log({"tool": "gemini_generate_content", "model": model, "schema": name, "ok": False, "status": exc.code, "elapsed_ms": round((time.time() - started) * 1000)})
        if exc.code == 400:
            try:
                data = http_json(
                    url,
                    method="POST",
                    headers={"content-type": "application/json", "x-goog-api-key": api_key},
                    body=build_body(use_schema=False),
                    timeout=300,
                )
            except urllib.error.HTTPError as retry_exc:
                append_log({"tool": "gemini_generate_content", "model": model, "schema": name, "ok": False, "status": retry_exc.code, "elapsed_ms": round((time.time() - started) * 1000)})
                if retry_exc.code in {400, 401, 403}:
                    raise RuntimeError(f"Gemini API failed with HTTP {retry_exc.code}. Check GEMINI_API_KEY, model, billing/quota, and schema support.") from retry_exc
                raise
        elif exc.code in {401, 403}:
            raise RuntimeError(f"Gemini API failed with HTTP {exc.code}. Check GEMINI_API_KEY, model, billing/quota, and schema support.") from exc
        else:
            raise
    except TimeoutError:
        try:
            data = http_json(
                url,
                method="POST",
                headers={"content-type": "application/json", "x-goog-api-key": api_key},
                body=build_body(use_schema=False),
                timeout=300,
            )
        except Exception as retry_exc:
            append_log({"tool": "gemini_generate_content", "model": model, "schema": name, "ok": False, "status": "timeout_retry_failed", "elapsed_ms": round((time.time() - started) * 1000)})
            raise RuntimeError(f"Gemini API timed out after retries. Last error: {retry_exc}") from retry_exc
    append_log({"tool": "gemini_generate_content", "model": model, "schema": name, "ok": True, "elapsed_ms": round((time.time() - started) * 1000)})
    return json.loads(extract_gemini_text(data))


def load_apps() -> List[Dict[str, str]]:
    payload = load_json(DATA / "apps.json", {"apps": []})
    apps = payload.get("apps", payload if isinstance(payload, list) else [])
    if not isinstance(apps, list) or not apps:
        raise SystemExit("data/apps.json has no apps yet. Add {'apps': [{'name': '...'}]} with the provided 100 names.")
    normalized = []
    for item in apps:
        if isinstance(item, str):
            normalized.append({"name": item})
        elif isinstance(item, dict) and item.get("name"):
            normalized.append(item)
        else:
            raise SystemExit(f"Invalid app entry: {item!r}")
    return normalized


def stable_sample(names: Iterable[str], n: int = 18, seed: int = 20260722) -> List[str]:
    names = sorted(names)
    rng = random.Random(seed)
    return sorted(rng.sample(names, min(n, len(names))))


def record_key(record: Dict[str, Any]) -> str:
    return str(record.get("name", "")).lower().strip()


def hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def parse_args(description: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--limit", type=int, default=0, help="Only process the first N apps.")
    parser.add_argument("--batch-size", type=int, default=10)
    parser.add_argument("--sleep", type=float, default=1.0, help="Seconds between apps.")
    parser.add_argument("--sample-size", type=int, default=18)
    parser.add_argument("--seed", type=int, default=20260722)
    return parser.parse_args()
