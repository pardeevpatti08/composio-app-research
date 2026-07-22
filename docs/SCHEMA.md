# Research Output Schema

Each app in `data/pass1.json` and `data/pass2.json` is one JSON object with these fields:

```json
{
  "name": "Slack",
  "category": "Team communication",
  "one_line_description": "A collaboration platform for team messaging, workflows, and integrations.",
  "auth_methods": ["oauth2", "bearer_token"],
  "self_serve": true,
  "gate_type": "signup_required",
  "api_surface": {
    "type": "mixed",
    "breadth_estimate": "broad",
    "mcp_exists": true
  },
  "buildability": {
    "verdict": "easy",
    "blocker": "none"
  },
  "evidence_url": "https://api.slack.com/authentication",
  "confidence": 0.86
}
```

Canonical enums are defined in `data/schema.json`.

Important interpretation rules:

- `evidence_url` must be a URL fetched by the agent during the run.
- `auth_methods` should use `none_found` only when docs were fetched and no auth method was visible.
- `self_serve` means a developer can begin integrating without sales, partner approval, or enterprise-only access.
- `gate_type` captures the main access gate even if the app has other constraints.
- `api_surface.mcp_exists` must be `true` only when an MCP server or official MCP integration URL is cited.
- `confidence` reflects evidence quality, not how well known the app is.
