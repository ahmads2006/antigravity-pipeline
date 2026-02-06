"""
Test: Startup Orchestrator - Successful Path
Validates that all components start correctly in dependency order.
"""

import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.append(str(PROJECT_ROOT / "auto_pipeline"))

from startup_orchestrator import StartupOrchestrator, HealthValidators

def test_successful_startup():
    """Test successful startup path."""
    print("="*60)
    print("TEST: Successful Startup Path")
    print("="*60)
    
    orchestrator = StartupOrchestrator()
    
    # Track events
    events = []
    def event_callback(stage, status, message):
        events.append((stage, status, message))
        print(f"[{status}] {stage}: {message}")
    
    # Start system
    start_time = time.time()
    success, msg = orchestrator.start_system(event_callback)
    duration = time.time() - start_time
    
    print("\n" + "="*60)
    print(f"Result: {'SUCCESS' if success else 'FAILED'}")
    print(f"Message: {msg}")
    print(f"Duration: {duration:.2f}s")
    print(f"Events: {len(events)}")
    print("="*60)
    
    # Validate
    if not success:
        print("\n❌ FAIL: Startup failed")
        print(f"Error: {msg}")
        return False
    
    # Check that all expected stages completed
    expected_stages = [
        "filesystem",
        "progress_store",
        "api_server",
        "monitors",
        "language_resources",
        "engine_preflight",
        "final_health"
    ]
    
    completed_stages = [e[0] for e in events if e[1] in ["OK", "WARN"]]
    
    missing_stages = set(expected_stages) - set(completed_stages)
    if missing_stages:
        print(f"\n❌ FAIL: Missing stages: {missing_stages}")
        return False
    
    # Check timeout
    if duration > 30:
        print(f"\n❌ FAIL: Startup took too long ({duration:.2f}s > 30s)")
        return False
    
    print("\n✅ PASS: All stages completed successfully")
    return True

def test_health_validators():
    """Test individual health validators."""
    print("\n" + "="*60)
    print("TEST: Health Validators")
    print("="*60)
    
    validators = HealthValidators()
    
    tests = [
        ("File System", validators.validate_filesystem),
        ("Progress Store", validators.validate_progress_store),
        ("Monitors", validators.validate_monitors),
        ("Language Resources", validators.validate_language_resources),
        ("Engine Ready", validators.validate_engine_ready),
    ]
    
    all_passed = True
    for test_name, validator in tests:
        try:
            success, msg = validator()
            status = "✓" if success else "✗"
            print(f"{status} {test_name}: {msg}")
            if not success:
                all_passed = False
        except Exception as e:
            print(f"✗ {test_name}: ERROR - {e}")
            all_passed = False
    
    if all_passed:
        print("\n✅ PASS: All validators passed")
    else:
        print("\n❌ FAIL: Some validators failed")
    
    return all_passed

if __name__ == "__main__":
    print("🧪 STARTUP ORCHESTRATOR TESTS\n")
    
    # Run tests
    test1 = test_health_validators()
    test2 = test_successful_startup()
    
    # Summary
    print("\n" + "="*60)
    print("TEST SUMMARY")
    print("="*60)
    print(f"Health Validators: {'PASS' if test1 else 'FAIL'}")
    print(f"Successful Startup: {'PASS' if test2 else 'FAIL'}")
    
    if test1 and test2:
        print("\n✅ ALL TESTS PASSED")
        sys.exit(0)
    else:
        print("\n❌ SOME TESTS FAILED")
        sys.exit(1)
