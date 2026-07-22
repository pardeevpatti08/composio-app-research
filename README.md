# SaaS Integration Buildability Case Study

This repo researches 100 named SaaS apps, verifies a sample, applies refinement guardrails, and renders a self-contained static HTML case study from the generated JSON artifacts.

## JSON Schema And Layout

- `data/apps.json`: input list, shaped as `{"apps":[{"name":"App Name","homepage_url":"optional","docs_url":"optional","category_hint":"optional"}]}`. String entries like `"Slack"` also work. Use `docs_url` when a vendor blocks generic docs discovery or the company supplied an exact developer-docs URL.
- `data/pass1.json`: first full extraction pass.
- `data/verification_report.json`: independent verification of a stable random sample, default `n=18`.
- `data/pass2.json`: refined full extraction pass.
- `data/verification_report_pass2.json`: same sample verified against pass2.
- `data/accuracy_delta.json`: before/after accuracy.
- `data/patterns.json`: clusters, counts, and plain-English insights.
- `data/agent_log.jsonl`: every search, fetch, extraction, and research attempt logged as JSONL.
- `docs/SCHEMA.md` and `data/schema.json`: canonical field definitions and enums.
- `agent/`: research, verification, refinement, and rescoring scripts.
- `analysis/`: clustering and insight generation.
- `site/index.html`: static case study UI.

## Setup

Requires Python 3.10+ and a local Ollama installation.

```powershell
$env:LLM_PROVIDER="local"
$env:LOCAL_LLM_MODEL="llama3.2"
```

Install Ollama and pull a model first:

```powershell
ollama pull llama3.2
```

Optional search providers, in preferred order:

```powershell
$env:TAVILY_API_KEY="..."
$env:BRAVE_API_KEY="..."
```

If no search API key is set, the agent uses a DuckDuckGo HTML fallback.

## Run From Scratch

Populate `data/apps.json` with the 100 names, then run:

```powershell
python run_pipeline.py
```

**Expected Output:**
The pipeline will take approximately 1-2 hours depending on the local LLM speed and network latency. It will sequentially produce:
1. `data/pass1.json` (initial extraction)
2. `data/verification_report.json` (accuracy baseline)
3. `data/pass2.json` (refined extraction)
4. `data/verification_report_pass2.json` and `accuracy_delta.json` (final accuracy)
5. `data/patterns.json` (analysis insights)

Serve the case study:

```powershell
python -m http.server 8000
```

Open `http://localhost:8000/site/`.

## Interview Notes

The pipeline is intentionally inspectable:

- Search and fetch choices are in `data/agent_log.jsonl`.
- LLM extraction is constrained to a strict JSON schema.
- Verification forces citations from the fetched evidence text.
- The site renders only generated JSON; it does not hard-code stats or hide misses.
