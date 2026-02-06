import sys
import os
import threading
import time
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.append(str(PROJECT_ROOT / "auto_pipeline"))

from progress_store import store
from io_safety import SafeIO

def test_deadlock():
    print("=== Testing ProgressStore Deadlock Fix ===")
    
    # Mock SafeIO to fail once and call record_error
    original_save = SafeIO.safe_write_atomic
    
    fail_triggered = False

    def mock_save_fail(path, content, is_json=False):
        nonlocal fail_triggered
        if "pipeline_progress.json" in str(path) and not fail_triggered:
            fail_triggered = True
            print("[MOCK] Simulating SafeIO write failure...")
            # This would normally be called by SafeIO when it fails
            store.record_error("Simulated Write Failure", error_type="IO_ERROR")
            raise IOError("Simulated Write Failure")
        else:
            return original_save(path, content, is_json)

    SafeIO.safe_write_atomic = mock_save_fail
    
    try:
        print("Triggering store.save()...")
        # This will call SafeIO.safe_write_atomic
        # Which calls mock_save_fail
        # Which calls store.record_error
        # Which calls store.save() (re-entry!)
        store.save()
        print("✅ SUCCESS: store.save() completed without deadlock.")
    except IOError:
        print("✅ SUCCESS: Caught the expected IOError, but no deadlock occurred.")
    except Exception as e:
        print(f"❌ FAILURE: Unexpected exception: {type(e).__name__}: {e}")
    finally:
        SafeIO.safe_write_atomic = original_save

if __name__ == "__main__":
    test_deadlock()
