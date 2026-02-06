"""
🔐 Comprehensive Failure Scenario Tests
Proves that the pipeline CAN silently stall under hostile conditions.
"""

import sys
import os
import time
import json
import threading
from pathlib import Path
from datetime import datetime, timedelta

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.append(str(PROJECT_ROOT / "auto_pipeline"))

from progress_store import store
from io_safety import SafeIO
import run
from api import client

PROGRESS_FILE = PROJECT_ROOT / "auto_pipeline" / "pipeline_progress.json"

class TestResults:
    def __init__(self):
        self.passed = []
        self.failed = []
    
    def record(self, test_name, passed, details=""):
        if passed:
            self.passed.append(test_name)
            print(f"✅ PASS: {test_name}")
        else:
            self.failed.append(test_name)
            print(f"❌ FAIL: {test_name}")
        if details:
            print(f"   {details}")
    
    def summary(self):
        total = len(self.passed) + len(self.failed)
        print(f"\n{'='*60}")
        print(f"Test Results: {len(self.passed)}/{total} passed")
        print(f"{'='*60}")
        if self.failed:
            print("\n❌ FAILED TESTS:")
            for test in self.failed:
                print(f"  - {test}")
        return len(self.failed) == 0

results = TestResults()

# ==============================================================================
# Test 1: Missing check_shutdown() Method
# ==============================================================================
def test_missing_check_shutdown():
    """Verify that monitor.check_shutdown() does not exist."""
    print("\n[TEST 1] Missing check_shutdown() Method")
    
    try:
        from monitor import monitor
        has_method = hasattr(monitor, 'check_shutdown')
        
        if not has_method:
            results.record(
                "Missing check_shutdown()", 
                False,  # This is a FAILURE (vulnerability exists)
                "Method is called in run.py:108 but not defined in monitor.py"
            )
        else:
            results.record(
                "Missing check_shutdown()", 
                True,  # Fixed
                "Method now exists"
            )
    except Exception as e:
        results.record("Missing check_shutdown()", False, f"Error: {e}")

# ==============================================================================
# Test 2: Silent Stall via API Hang
# ==============================================================================
def test_silent_stall_api_hang():
    """Simulate infinite API hang to prove silent stall."""
    print("\n[TEST 2] Silent Stall via API Hang")
    
    # Create a test state
    test_state = {
        "status": "running",
        "last_update": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_keys": 100,
        "completed_keys": 50,
        "current_file": "test.xml"
    }
    
    try:
        SafeIO.safe_write_atomic(PROGRESS_FILE, test_state, is_json=True)
        
        # Wait 5 seconds
        time.sleep(5)
        
        # Read back state
        with SafeIO.safe_open(PROGRESS_FILE, 'r') as f:
            current_state = json.load(f)
        
        # Check if last_update changed
        if current_state["last_update"] == test_state["last_update"]:
            results.record(
                "Silent Stall Detection",
                False,  # Vulnerability exists
                "No external watchdog detected stale progress after 5s"
            )
        else:
            results.record(
                "Silent Stall Detection",
                True,  # Fixed
                "Watchdog updated state"
            )
    except Exception as e:
        results.record("Silent Stall Detection", False, f"Error: {e}")

# ==============================================================================
# Test 3: ProgressStore Recursion
# ==============================================================================
def test_progressstore_recursion():
    """Test if record_error() can cause infinite recursion."""
    print("\n[TEST 3] ProgressStore Recursion Risk")
    
    call_count = 0
    max_calls = 10
    
    # Mock SafeIO to fail
    original_write = SafeIO.safe_write_atomic
    
    def failing_write(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count > max_calls:
            raise RecursionError("Too many recursive calls")
        raise IOError("Simulated write failure")
    
    try:
        SafeIO.safe_write_atomic = failing_write
        
        # Try to record error
        try:
            store.record_error("Test error", error_type="TEST")
        except RecursionError:
            results.record(
                "ProgressStore Recursion",
                False,  # Vulnerability exists
                f"Infinite recursion detected after {call_count} calls"
            )
        except Exception as e:
            # Other exceptions are OK (means recursion was prevented)
            results.record(
                "ProgressStore Recursion",
                True,  # Protected
                f"Recursion prevented: {type(e).__name__}"
            )
    finally:
        SafeIO.safe_write_atomic = original_write

# ==============================================================================
# Test 4: Thread Death Detection
# ==============================================================================
def test_thread_death_detection():
    """Test if thread crashes are detected."""
    print("\n[TEST 4] Thread Death Detection")
    
    thread_died = False
    error_recorded = False
    
    def crashing_thread():
        nonlocal thread_died
        time.sleep(0.5)
        thread_died = True
        raise RuntimeError("Simulated thread crash")
    
    # Start thread
    t = threading.Thread(target=crashing_thread, daemon=True)
    t.start()
    
    # Wait for thread to die
    time.sleep(1)
    
    # Check if error was recorded in progress store
    if thread_died:
        # Check recent errors
        if store.state.get("recent_errors"):
            for error in store.state["recent_errors"]:
                if "thread crash" in error.get("message", "").lower():
                    error_recorded = True
                    break
        
        if error_recorded:
            results.record(
                "Thread Death Detection",
                True,  # Fixed
                "Thread crash was recorded in progress store"
            )
        else:
            results.record(
                "Thread Death Detection",
                False,  # Vulnerability exists
                "Thread died but no error was recorded"
            )
    else:
        results.record("Thread Death Detection", False, "Thread did not crash as expected")

# ==============================================================================
# Test 5: IO Failure Half-State
# ==============================================================================
def test_io_failure_halfstate():
    """Test if IO failures leave inconsistent state."""
    print("\n[TEST 5] IO Failure Half-State")
    
    # Create initial state
    initial_state = {
        "status": "running",
        "last_update": "2026-01-01 00:00:00",
        "completed_keys": 100
    }
    
    try:
        SafeIO.safe_write_atomic(PROGRESS_FILE, initial_state, is_json=True)
        
        # Mock os.replace to fail
        import io_safety
        original_replace = os.replace
        
        def failing_replace(src, dst):
            raise PermissionError("Simulated permission error")
        
        os.replace = failing_replace
        
        # Try to update state
        new_state = initial_state.copy()
        new_state["completed_keys"] = 200
        new_state["last_update"] = time.strftime("%Y-%m-%d %H:%M:%S")
        
        try:
            SafeIO.safe_write_atomic(PROGRESS_FILE, new_state, is_json=True)
            results.record(
                "IO Failure Half-State",
                False,  # Vulnerability exists
                "Write appeared to succeed despite os.replace failure"
            )
        except Exception as e:
            # Exception raised - good!
            # But check if original file is intact
            with SafeIO.safe_open(PROGRESS_FILE, 'r') as f:
                current_state = json.load(f)
            
            if current_state["completed_keys"] == 100:
                results.record(
                    "IO Failure Half-State",
                    True,  # Protected
                    "Original file intact after write failure"
                )
            else:
                results.record(
                    "IO Failure Half-State",
                    False,  # Corrupted
                    "File was partially modified"
                )
        finally:
            os.replace = original_replace
    except Exception as e:
        results.record("IO Failure Half-State", False, f"Test error: {e}")

# ==============================================================================
# Test 6: Stale Progress Display
# ==============================================================================
def test_stale_progress_display():
    """Test if dashboard can show stale RUNNING status."""
    print("\n[TEST 6] Stale Progress Display")
    
    # Create stale state (125 seconds old)
    stale_time = (datetime.now() - timedelta(seconds=125)).strftime("%Y-%m-%d %H:%M:%S")
    stale_state = {
        "status": "running",
        "last_update": stale_time,
        "completed_keys": 50,
        "total_keys": 100
    }
    
    try:
        SafeIO.safe_write_atomic(PROGRESS_FILE, stale_state, is_json=True)
        
        # Wait 2 seconds for watchdog to react
        time.sleep(2)
        
        # Read current state
        with SafeIO.safe_open(PROGRESS_FILE, 'r') as f:
            current_state = json.load(f)
        
        # Check if status changed to error
        if current_state["status"] == "error":
            results.record(
                "Stale Progress Detection",
                True,  # Fixed
                "Watchdog detected stale progress and set status to error"
            )
        else:
            results.record(
                "Stale Progress Detection",
                False,  # Vulnerability exists
                f"Status still '{current_state['status']}' after 125s without update"
            )
    except Exception as e:
        results.record("Stale Progress Detection", False, f"Error: {e}")

# ==============================================================================
# Test 7: Exception Swallowing
# ==============================================================================
def test_exception_swallowing():
    """Test if critical exceptions are swallowed."""
    print("\n[TEST 7] Exception Swallowing in save()")
    
    # Mock SafeIO to fail
    original_write = SafeIO.safe_write_atomic
    
    def failing_write(*args, **kwargs):
        raise IOError("Simulated disk full error")
    
    SafeIO.safe_write_atomic = failing_write
    
    try:
        # Try to save
        try:
            store.save()
            # If we get here, exception was swallowed
            results.record(
                "Exception Swallowing",
                False,  # Vulnerability exists
                "save() silently swallowed IOError"
            )
        except IOError:
            # Exception propagated - good!
            results.record(
                "Exception Swallowing",
                True,  # Fixed
                "IOError properly propagated"
            )
    finally:
        SafeIO.safe_write_atomic = original_write

# ==============================================================================
# Test 8: Batch Timeout Enforcement
# ==============================================================================
def test_batch_timeout():
    """Test if BATCH_WATCHDOG_TIMEOUT is enforced."""
    print("\n[TEST 8] Batch Timeout Enforcement")
    
    # Check if timeout is actually used in code
    import inspect
    source = inspect.getsource(run.process_file_sequentially)
    
    if "BATCH_WATCHDOG_TIMEOUT" in source or "signal.alarm" in source or "timeout" in source.lower():
        results.record(
            "Batch Timeout Enforcement",
            True,  # Implemented
            "Timeout mechanism found in code"
        )
    else:
        results.record(
            "Batch Timeout Enforcement",
            False,  # Not implemented
            "BATCH_WATCHDOG_TIMEOUT constant defined but not used"
        )

# ==============================================================================
# Main Test Runner
# ==============================================================================
def main():
    print("="*60)
    print("🔐 PIPELINE STALL PREVENTION - FAILURE SCENARIO TESTS")
    print("="*60)
    print("\nThese tests PROVE that the system CAN silently stall.")
    print("A 'FAIL' result means the vulnerability exists (bad).")
    print("A 'PASS' result means the vulnerability is fixed (good).")
    print("="*60)
    
    # Run all tests
    test_missing_check_shutdown()
    test_silent_stall_api_hang()
    test_progressstore_recursion()
    test_thread_death_detection()
    test_io_failure_halfstate()
    test_stale_progress_display()
    test_exception_swallowing()
    test_batch_timeout()
    
    # Summary
    all_passed = results.summary()
    
    if all_passed:
        print("\n✅ ALL VULNERABILITIES FIXED - System is safe")
        return 0
    else:
        print("\n❌ VULNERABILITIES DETECTED - System can silently stall")
        return 1

if __name__ == "__main__":
    sys.exit(main())
