"""
External Watchdog Process
Monitors pipeline_progress.json and enforces stall detection.
"""

import time
import json
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.append(str(PROJECT_ROOT / "auto_pipeline"))

from io_safety import SafeIO

PROGRESS_FILE = PROJECT_ROOT / "auto_pipeline" / "pipeline_progress.json"
STALL_TIMEOUT_SOFT = 60  # Warning threshold (seconds)
STALL_TIMEOUT_HARD = 120  # Error threshold (seconds)
CHECK_INTERVAL = 10  # Check every 10 seconds

def parse_timestamp(ts_str):
    """Parse timestamp string to datetime."""
    try:
        return datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
    except:
        return None

def watchdog_loop():
    """Main watchdog loop - monitors for stalls."""
    print("[WATCHDOG] Starting external watchdog...")
    print(f"[WATCHDOG] Soft timeout: {STALL_TIMEOUT_SOFT}s")
    print(f"[WATCHDOG] Hard timeout: {STALL_TIMEOUT_HARD}s")
    print(f"[WATCHDOG] Check interval: {CHECK_INTERVAL}s")
    
    while True:
        try:
            # Read current state
            if not PROGRESS_FILE.exists():
                print("[WATCHDOG] Progress file not found, waiting...")
                time.sleep(CHECK_INTERVAL)
                continue
            
            with SafeIO.safe_open(PROGRESS_FILE, 'r') as f:
                state = json.load(f)
            
            status = state.get("status", "unknown")
            last_update_str = state.get("last_update")
            
            # Only monitor if status is "running"
            if status == "running":
                if last_update_str:
                    last_update = parse_timestamp(last_update_str)
                    if last_update:
                        now = datetime.now()
                        age = (now - last_update).total_seconds()
                        
                        if age > STALL_TIMEOUT_HARD:
                            # HARD TIMEOUT - Set to ERROR
                            print(f"\n[WATCHDOG] ❌ STALL DETECTED: {age:.0f}s without update")
                            print(f"[WATCHDOG] Setting status to ERROR")
                            
                            state["status"] = "error"
                            state["pause_reason"] = f"STALLED: No progress for {age:.0f}s"
                            
                            try:
                                SafeIO.safe_write_atomic(PROGRESS_FILE, state, is_json=True)
                                print("[WATCHDOG] Status updated to ERROR")
                            except Exception as e:
                                print(f"[WATCHDOG] Failed to update status: {e}")
                        
                        elif age > STALL_TIMEOUT_SOFT:
                            # SOFT TIMEOUT - Warning only
                            print(f"[WATCHDOG] ⚠️  Warning: {age:.0f}s since last update")
                        else:
                            # Healthy
                            print(f"[WATCHDOG] ✓ Healthy (age: {age:.0f}s)")
                    else:
                        print("[WATCHDOG] Invalid timestamp format")
                else:
                    print("[WATCHDOG] No last_update timestamp found")
            elif status == "error":
                print("[WATCHDOG] Status is ERROR - monitoring paused")
            elif status == "paused":
                print("[WATCHDOG] Status is PAUSED - monitoring paused")
            else:
                print(f"[WATCHDOG] Status: {status}")
        
        except Exception as e:
            print(f"[WATCHDOG] Error: {e}")
        
        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    try:
        watchdog_loop()
    except KeyboardInterrupt:
        print("\n[WATCHDOG] Shutdown requested")
        sys.exit(0)
