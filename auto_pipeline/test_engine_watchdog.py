import sys
import os
import time
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.append(str(PROJECT_ROOT / "auto_pipeline"))

from progress_store import store
import run

def test_engine_watchdog():
    print("=== Testing Engine Watchdog (External Error Abort) ===")
    
    # 1. Set status to error (simulating dashboard watchdog)
    store.update(status="error")
    print("Set store status to 'error'.")
    
    # 2. Mock a file list
    files = ["test.xml"]
    
    # 3. Try processing - it should raise RuntimeError immediately
    try:
        print("Running run.main() with dry_run=False (should abort)...")
        # We need to mock find_xml_files to return something
        original_find = run.find_xml_files
        run.find_xml_files = lambda x: ["dummy.xml"]
        
        # Mock count_total_keys
        run.count_total_keys = lambda x: 10
        
        # Mock process_file_sequentially to see if it even gets called
        def mock_process(path):
            print("❌ FAILURE: process_file_sequentially was called despite error status!")
            return {}
        run.process_file_sequentially = mock_process
        
        try:
            run.main(start_fresh=False, dry_run=False)
            print("❌ FAILURE: Engine finished normally despite error status.")
        except SystemExit as e:
            if e.code == 1:
                print("✅ SUCCESS: Engine exited with code 1 as expected.")
            else:
                print(f"❌ FAILURE: Engine exited with unexpected code {e.code}")
        except Exception as e:
            print(f"✅ SUCCESS: Caught expected exception: {e}")
        finally:
            run.find_xml_files = original_find
            
    except Exception as e:
        print(f"❌ FAILURE: Unexpected error during test setup: {e}")

if __name__ == "__main__":
    test_engine_watchdog()
