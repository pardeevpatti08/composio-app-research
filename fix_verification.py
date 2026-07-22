import json
from pathlib import Path
from agent.common import DATA, load_json
from agent.verify import run_verification

def main():
    pass2_report = load_json(DATA / "verification_report_pass2.json", {})
    sample = pass2_report.get("sample", [])
    if not sample:
        print("Error: Could not find sample in verification_report_pass2.json")
        return
        
    print(f"Re-running verification on sample: {sample}")
    
    # Run pass1 verification
    print("Running verify for pass1.json...")
    run_verification("pass1.json", "verification_report.json", sample_names=sample)
    
    # Run pass2 verification (optional, but good to be fresh)
    print("Running verify for pass2.json...")
    run_verification("pass2.json", "verification_report_pass2.json", sample_names=sample)
    
    # Rescore
    print("Rescoring delta...")
    import subprocess
    import sys
    subprocess.run([sys.executable, "-m", "agent.rescore"])
    
    print("Verification fix complete.")

if __name__ == "__main__":
    main()
