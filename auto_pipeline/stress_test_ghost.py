import os
import shutil
import time
import subprocess
import json
from pathlib import Path

PROJECT_ROOT = Path("f:/Games-Mood/BIGG_BROGECT").resolve()
INPUT_DIR = PROJECT_ROOT / "input"
GHOST_DIR = PROJECT_ROOT / "input_ghost"
PROGRESS_FILE = PROJECT_ROOT / "auto_pipeline" / "pipeline_progress.json"
CONTROL_FILE = PROJECT_ROOT / "auto_pipeline" / "control.json"

def run_ghost_test():
    print("=== [STRESS TEST] The Ghost Input (Engine Level) ===")
    
    # 0. Thorough Reset for Stress Testing
    if PROGRESS_FILE.exists():
        with open(PROGRESS_FILE, 'r') as f:
            state = json.load(f)
        state["recent_errors"] = []
        state["status"] = "running"
        state["pause_reason"] = None
        with open(PROGRESS_FILE, 'w') as f:
            json.dump(state, f)
            
    if CONTROL_FILE.exists():
        with open(CONTROL_FILE, 'w') as f:
            json.dump({"action": "resume", "timestamp": time.time()}, f)

    # 1. Hide the input directory
    if INPUT_DIR.exists():
        print(f"[GHOST] Ghosting input directory: {INPUT_DIR} -> {GHOST_DIR}")
        shutil.move(str(INPUT_DIR), str(GHOST_DIR))
    
    try:
        # 2. Launch run.py directly (Engine) - it should fail-fast
        print("[LAUNCH] Launching Engine (expecting Fail-Fast BOOT_FAILURE)...")
        cmd = [
            "python", 
            str(PROJECT_ROOT / "auto_pipeline" / "run.py")
        ]
        
        # Adding a short timeout to prevent blocking if something goes wrong
        try:
             result = subprocess.run(cmd, cwd=str(PROJECT_ROOT / "auto_pipeline"), capture_output=True, text=True, timeout=20)
             print(result.stdout)
             print(result.stderr)
        except subprocess.TimeoutExpired:
             print("[WARN] Engine timed out during boot test.")
             return False
            
        # 3. Verify Error Record in JSON
        if PROGRESS_FILE.exists():
            with open(PROGRESS_FILE, 'r') as f:
                data = json.load(f)
                errors = data.get("recent_errors", [])
                for err in errors:
                    if "BOOT FAILURE" in err.get("message", "").upper():
                        print("✅ SUCCESS: Engine recorded the BOOT_FAILURE in ProgressStore.")
                        return True
        
        print("❌ FAILURE: Engine did not record the expected BOOT_FAILURE.")
        return False

    finally:
        # 4. Restore the input directory
        if GHOST_DIR.exists():
            print(f"[RESTORE] Restoring input directory: {GHOST_DIR} -> {INPUT_DIR}")
            shutil.move(str(GHOST_DIR), str(INPUT_DIR))

if __name__ == "__main__":
    success = run_ghost_test()
    if not success:
        exit(1)
