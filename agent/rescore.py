from __future__ import annotations

from agent.common import DATA, load_json, save_json
from agent.verify import run_verification


def main() -> None:
    before = load_json(DATA / "verification_report.json")
    if not before:
        raise SystemExit("Run agent/verify.py first to create data/verification_report.json.")
    after = run_verification("pass2.json", "verification_report_pass2.json", sample_names=before["sample"])
    delta = {
        "sample": before["sample"],
        "pass1_accuracy": before["accuracy"],
        "pass2_accuracy": after["accuracy"],
        "overall_delta": round(after["accuracy"]["overall"] - before["accuracy"]["overall"], 4),
        "pass1_report": "data/verification_report.json",
        "pass2_report": "data/verification_report_pass2.json"
    }
    save_json(DATA / "accuracy_delta.json", delta)


if __name__ == "__main__":
    main()
