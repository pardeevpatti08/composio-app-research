from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def run(step: str) -> None:
    print(f"\n==> {step}")
    result = subprocess.run([sys.executable, "-m", step], cwd=ROOT)
    if result.returncode != 0:
        print(f"Warning: {step} failed with exit code {result.returncode}; continuing to next step.")
        return


def main() -> None:
    run("agent.preflight")
    run("agent.research")
    run("agent.verify")
    run("agent.refine")
    run("agent.rescore")
    run("analysis.patterns")
    print("\nDone. Serve the case study with: python -m http.server 8000")
    print("Then open: http://localhost:8000/site/")


if __name__ == "__main__":
    main()
