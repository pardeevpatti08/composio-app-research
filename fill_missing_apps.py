import json
import traceback
from pathlib import Path

from agent.common import DATA, load_apps, load_json, record_key, save_json
from agent.research import research_one
from agent.refine import apply_guardrails

def get_app_dict(apps_list, name):
    for a in apps_list:
        if isinstance(a, dict) and a.get("name", "").lower().strip() == name.lower().strip():
            return a
        if isinstance(a, str) and a.lower().strip() == name.lower().strip():
            return {"name": a}
    return {"name": name}

def main():
    missing_names = ["Consensus", "Devin", "Fathom", "Grain", "Mermaid CLI", "Reducto", "YouTube Transcript", "higgsfield"]
    apps_list = load_apps()
    
    pass1_path = DATA / "pass1.json"
    pass2_path = DATA / "pass2.json"
    
    pass1 = load_json(pass1_path, [])
    pass2 = load_json(pass2_path, [])
    
    p1_by_name = {record_key(r): r for r in pass1 if isinstance(r, dict) and r.get("name")}
    p2_by_name = {record_key(r): r for r in pass2 if isinstance(r, dict) and r.get("name")}
    
    for name in missing_names:
        print(f"Researching {name}...")
        app_dict = get_app_dict(apps_list, name)
        
        try:
            record = research_one(app_dict, retries=1)
            # if record is the "unknown" fallback structure, it means it failed
            if record.get("confidence") == 0.0 and record.get("category") == "unknown":
                record["status"] = "could_not_research"
                record["reason"] = "Fetch failed or no text found during research."
        except Exception as e:
            print(f"Error researching {name}: {e}")
            record = {
                "name": name,
                "category": "unknown",
                "one_line_description": "",
                "auth_methods": [],
                "self_serve": False,
                "gate_type": "unknown",
                "api_surface": {"type": "unknown", "breadth_estimate": "unknown", "mcp_exists": False},
                "buildability": {"verdict": "unknown", "blocker": "unknown"},
                "evidence_url": "",
                "confidence": 0.0,
                "status": "could_not_research",
                "reason": str(e)
            }
        
        p1_by_name[record_key(record)] = dict(record)
        
        # Apply refine guardrails for pass2
        try:
            refined = apply_guardrails(record)
        except Exception as e:
            print(f"Error refining {name}: {e}")
            refined = dict(record)
            
        p2_by_name[record_key(refined)] = refined
        
    save_json(pass1_path, list(p1_by_name.values()))
    save_json(pass2_path, list(p2_by_name.values()))
    print("Done adding missing 8 apps.")

if __name__ == "__main__":
    main()
