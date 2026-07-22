import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent.common import save_json
from agent.refine import main as refine_main


class RefineSafetyTests(unittest.TestCase):
    def test_refine_skips_malformed_records(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            data_dir = Path(tmp_dir) / "data"
            data_dir.mkdir(parents=True, exist_ok=True)
            save_json(data_dir / "pass2.json", [
                {"name": "Example", "category": "test", "one_line_description": "ok", "auth_methods": [], "self_serve": False, "gate_type": "none", "api_surface": {"type": "api", "breadth_estimate": "narrow", "mcp_exists": False}, "buildability": {"verdict": "easy", "blocker": "none"}, "evidence_url": "https://example.com", "confidence": 0.8},
                "not-a-dict",
            ])
            save_json(data_dir / "verification_report.json", {"items": [], "sample": []})

            with patch("agent.refine.DATA", data_dir), patch("agent.research.DATA", data_dir), patch("agent.common.DATA", data_dir), patch("agent.verify.DATA", data_dir), patch("agent.refine.load_apps", return_value=[{"name": "Example"}]), patch("agent.refine.research_one", return_value={"name": "Example", "category": "test", "one_line_description": "ok", "auth_methods": [], "self_serve": False, "gate_type": "none", "api_surface": {"type": "api", "breadth_estimate": "narrow", "mcp_exists": False}, "buildability": {"verdict": "easy", "blocker": "none"}, "evidence_url": "https://example.com", "confidence": 0.8}):
                refine_main()

            payload = json.loads((data_dir / "pass2.json").read_text(encoding="utf-8"))
            self.assertEqual(len(payload), 1)
            self.assertEqual(payload[0]["name"], "Example")


if __name__ == "__main__":
    unittest.main()
