from __future__ import annotations

import os
import urllib.error

from agent.common import http_json, load_apps


def main() -> None:
    apps = load_apps()
    print(f"apps: {len(apps)}")
    if len(apps) != 100:
        raise SystemExit(f"Expected 100 apps, found {len(apps)}.")

    provider = os.getenv("LLM_PROVIDER", "").strip().lower()
    if provider in {"", "local", "ollama"}:
        model = os.getenv("LOCAL_LLM_MODEL", "").strip() or os.getenv("OLLAMA_MODEL", "").strip() or "llama3.2"
        print(f"LOCAL_LLM_MODEl: {model}")
        return

    if provider == "gemini":
        gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not gemini_key:
            raise SystemExit("Set GEMINI_API_KEY for Gemini.")
        model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
        try:
            http_json("https://generativelanguage.googleapis.com/v1beta/models", headers={"x-goog-api-key": gemini_key}, timeout=20)
        except urllib.error.HTTPError as exc:
            if exc.code in {401, 403}:
                raise SystemExit("GEMINI_API_KEY was rejected by Gemini. Create a valid AI Studio key and set it in this PowerShell session.") from exc
            raise SystemExit(f"Gemini API preflight failed with HTTP {exc.code}.") from exc
        except Exception as exc:
            raise SystemExit(f"Gemini API preflight failed: {exc!r}") from exc
        print(f"GEMINI_API_KEY: valid; model: {model}")
        return

    raise SystemExit("Unsupported LLM_PROVIDER. Use 'local' or 'ollama'.")


if __name__ == "__main__":
    main()
