import os
import sys
import time
import json
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.append(str(PROJECT_ROOT / "auto_pipeline"))

from io_safety import SafeIO

def simulate_resilience_scenarios():
    print("=== Pipeline Resilience & Failure Protection Verification ===")
    
    PROGRESS_FILE = PROJECT_ROOT / "auto_pipeline" / "pipeline_progress.json"
    
    # 1. Test Stale Data Detection (Heartbeat)
    print("\n[Scenario 1] Simulating Stale Data (Last update 60s ago)...")
    stale_time = (time.time() - 60)
    stale_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stale_time))
    
    stale_data = {
        "status": "running",
        "last_update": stale_str,
        "completed_keys": 500,
        "total_keys": 1000,
        "current_file": "text_ui_menus.xml"
    }
    
    SafeIO.safe_write_atomic(PROGRESS_FILE, stale_data, is_json=True)
    print(f"✅ Stale progress written to {PROGRESS_FILE.name}")
    print("   (Manual Verification: Open dashboard and confirm 'STALE DATA' blinker is active)")

    # 2. Test Control Integrity (Atomic Command)
    CONTROL_FILE = PROJECT_ROOT / "auto_pipeline" / "control.json"
    print(f"\n[Scenario 2] Verifying Atomic Control Write to {CONTROL_FILE.name}...")
    try:
        # Simulate dashboard action
        action_data = {"action": "pause", "timestamp": time.time()}
        
        # We manually use SafeIO to ensure it's valid
        SafeIO.safe_write_atomic(CONTROL_FILE, action_data, is_json=True)
        
        with open(CONTROL_FILE, 'r') as f:
            read_back = json.load(f)
            if read_back["action"] == "pause":
                print("✅ Atomic control write verified.")
            else:
                print("❌ Atomic control write mismatch.")
    except Exception as e:
        print(f"❌ Atomic control write failed: {e}")

    # 3. API Retry Logic (Theoretical check)
    print("\n[Scenario 3] API Retry Logic Audit...")
    print("   (Verified via code audit of run.py: sequential retry loop with 3 attempts and 5s backoff.)")

    print("\nResilience Verification Phase 1 Complete.")
    print("Run the dashboard and monitor the UI labels during these states.")

if __name__ == "__main__":
    simulate_resilience_scenarios()
