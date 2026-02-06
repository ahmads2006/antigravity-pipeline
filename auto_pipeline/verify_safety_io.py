import os
import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.append(str(PROJECT_ROOT))

# Adjust sys path if needed to find auto_pipeline
from auto_pipeline.io_safety import SafeIO

def test_io_safety():
    print("=== Pipeline IO Safety Verification System ===")
    
    # Define paths
    protected_file = PROJECT_ROOT / "input" / "english" / "safety_test_DO_NOT_WRITE.xml"
    mutable_file = PROJECT_ROOT / "auto_pipeline" / "output" / "safety_write_test.txt"
    protected_log_file = PROJECT_ROOT / "input_old_ar" / "should_fail.json"

    errors_caught = 0

    # 1. Test Illegal Write via safe_open
    print(f"\n[Test 1] Attempting illegal write to {protected_file}...")
    try:
        with SafeIO.safe_open(protected_file, 'w') as f:
            f.write("DANGEROUS DATA")
        print("❌ FAIL: Illegal write to protected directory was allowed!")
    except RuntimeError as e:
        print(f"✅ SUCCESS: Caught expected error: {e}")
        errors_caught += 1

    # 2. Test Illegal Atomic Write
    print(f"\n[Test 2] Attempting illegal atomic write to {protected_log_file}...")
    try:
        SafeIO.safe_write_atomic(protected_log_file, {"status": "violation"})
        print("❌ FAIL: Illegal atomic write allowed!")
    except RuntimeError as e:
        print(f"✅ SUCCESS: Caught expected error: {e}")
        errors_caught += 1

    # 3. Test Legal Atomic Write
    print(f"\n[Test 3] Performing legal atomic write to {mutable_file}...")
    try:
        test_content = "Atomic Verification Content: " + os.urandom(8).hex()
        SafeIO.safe_write_atomic(mutable_file, test_content)
        
        # Verify result
        with open(mutable_file, 'r', encoding='utf-8') as f:
            saved_content = f.read()
            
        if saved_content == test_content:
            print("✅ SUCCESS: Legal atomic write verified.")
        else:
            print("❌ FAIL: Saved content mismatch.")
    except Exception as e:
        print(f"❌ FAIL: Legal write failed with error: {e}")

    # 4. Test Legal Reading of Protected File
    # (Using an existing file from the project structure)
    existing_input = PROJECT_ROOT / "Arabic_Translation_KCD2-Copy" / "input" / "english" / "text_ui_menus.xml"
    if existing_input.exists():
        print(f"\n[Test 4] Verifying READ access to protected file: {existing_input.name}")
        try:
            with SafeIO.safe_open(existing_input, 'r') as f:
                content = f.read(50)
            print(f"✅ SUCCESS: Read 50 bytes from source: {content[:20]}...")
        except Exception as e:
            print(f"❌ FAIL: Reading protected file failed: {e}")
    else:
        print(f"\n[Test 4] Skipping (File not found): {existing_input}")

    print(f"\nVerification Complete. Errors Caught: {errors_caught}/2 protected write attempts.")

if __name__ == "__main__":
    test_io_safety()
