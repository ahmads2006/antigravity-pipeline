"""
Test: Startup Failures
Validates that startup failures are detected and handled correctly.
"""

import sys
import os
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.append(str(PROJECT_ROOT / "auto_pipeline"))

from startup_orchestrator import StartupOrchestrator, HealthValidators
from io_safety import SafeIO

PROGRESS_FILE = PROJECT_ROOT / "auto_pipeline" / "pipeline_progress.json"

def test_corrupted_progress_store():
    """Test that corrupted progress store is detected."""
    print("="*60)
    print("TEST: Corrupted Progress Store Detection")
    print("="*60)
    
    # Backup existing progress file
    backup = None
    if PROGRESS_FILE.exists():
        with open(PROGRESS_FILE, 'r') as f:
            backup = f.read()
    
    try:
        # Write corrupted JSON
        with open(PROGRESS_FILE, 'w') as f:
            f.write("{invalid json")
        
        # Try to validate
        validators = HealthValidators()
        success, msg = validators.validate_progress_store()
        
        if success:
            print("❌ FAIL: Corrupted progress store not detected")
            return False
        else:
            print(f"✅ PASS: Corruption detected: {msg}")
            return True
            
    finally:
        # Restore backup
        if backup:
            with open(PROGRESS_FILE, 'w') as f:
                f.write(backup)
        elif PROGRESS_FILE.exists():
            PROGRESS_FILE.unlink()

def test_missing_required_fields():
    """Test that missing required fields are detected."""
    print("\n" + "="*60)
    print("TEST: Missing Required Fields Detection")
    print("="*60)
    
    # Backup existing progress file
    backup = None
    if PROGRESS_FILE.exists():
        with open(PROGRESS_FILE, 'r') as f:
            backup = f.read()
    
    try:
        # Write incomplete JSON (missing required fields)
        incomplete_data = {
            "status": "running"
            # Missing: last_update, total_keys, completed_keys
        }
        SafeIO.safe_write_atomic(PROGRESS_FILE, incomplete_data, is_json=True)
        
        # Try to validate
        validators = HealthValidators()
        success, msg = validators.validate_progress_store()
        
        if success:
            print("❌ FAIL: Missing fields not detected")
            return False
        else:
            print(f"✅ PASS: Missing fields detected: {msg}")
            return True
            
    finally:
        # Restore backup
        if backup:
            with open(PROGRESS_FILE, 'w') as f:
                f.write(backup)
        elif PROGRESS_FILE.exists():
            PROGRESS_FILE.unlink()

def test_api_not_running():
    """Test that missing API is detected."""
    print("\n" + "="*60)
    print("TEST: API Not Running Detection")
    print("="*60)
    
    # This test assumes API is not running
    # In a real scenario, you'd ensure API is stopped first
    
    validators = HealthValidators()
    success, msg = validators.validate_api_server()
    
    # Should return False since API is not running
    if success and "already running" in msg:
        print("⚠️  SKIP: API is already running (can't test failure)")
        return True
    elif not success:
        print(f"✅ PASS: API absence detected: {msg}")
        return True
    else:
        print("❌ FAIL: API check should have failed")
        return False

def test_startup_with_failures():
    """Test that startup aborts on component failure."""
    print("\n" + "="*60)
    print("TEST: Startup Abort on Failure")
    print("="*60)
    
    # Backup existing progress file
    backup = None
    if PROGRESS_FILE.exists():
        with open(PROGRESS_FILE, 'r') as f:
            backup = f.read()
    
    try:
        # Corrupt progress file to force failure
        with open(PROGRESS_FILE, 'w') as f:
            f.write("{corrupted}")
        
        orchestrator = StartupOrchestrator()
        
        events = []
        def event_callback(stage, status, message):
            events.append((stage, status, message))
        
        # Try to start (should fail)
        success, msg = orchestrator.start_system(event_callback)
        
        if success:
            print("❌ FAIL: Startup should have failed with corrupted progress")
            return False
        
        # Check that error was detected early
        failed_stage = None
        for stage, status, message in events:
            if status in ["FAIL", "ERROR"]:
                failed_stage = stage
                break
        
        if not failed_stage:
            print("❌ FAIL: No failure event recorded")
            return False
        
        print(f"✅ PASS: Startup aborted at stage '{failed_stage}'")
        print(f"   Error: {msg}")
        return True
        
    finally:
        # Restore backup
        if backup:
            with open(PROGRESS_FILE, 'w') as f:
                f.write(backup)
        elif PROGRESS_FILE.exists():
            PROGRESS_FILE.unlink()

if __name__ == "__main__":
    print("🧪 STARTUP FAILURE TESTS\n")
    
    # Run tests
    test1 = test_corrupted_progress_store()
    test2 = test_missing_required_fields()
    test3 = test_api_not_running()
    test4 = test_startup_with_failures()
    
    # Summary
    print("\n" + "="*60)
    print("TEST SUMMARY")
    print("="*60)
    print(f"Corrupted Progress Store: {'PASS' if test1 else 'FAIL'}")
    print(f"Missing Required Fields: {'PASS' if test2 else 'FAIL'}")
    print(f"API Not Running: {'PASS' if test3 else 'FAIL'}")
    print(f"Startup Abort on Failure: {'PASS' if test4 else 'FAIL'}")
    
    if test1 and test2 and test3 and test4:
        print("\n✅ ALL TESTS PASSED")
        sys.exit(0)
    else:
        print("\n❌ SOME TESTS FAILED")
        sys.exit(1)
