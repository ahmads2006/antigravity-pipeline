import sys
import os
import time
import threading

# Add current dir to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from type_corrector import batcher, _translate_single_batch, translate_batch, has_placeholders

def test_dynamic_batching():
    print("Testing Dynamic Batching logic...")
    initial_size = batcher.current_size
    
    # Simulate success
    for _ in range(6):
        batcher.adjust(0.5)
    
    assert batcher.current_size > initial_size
    print(f"✅ Success: Batch size increased to {batcher.current_size}")
    
    latest_size = batcher.current_size
    # Simulate error
    batcher.adjust(0, error=True)
    assert batcher.current_size < latest_size
    print(f"✅ Success: Batch size decreased to {batcher.current_size} on error")

def test_placeholder_safety():
    print("Testing Placeholder Safety in batches...")
    texts = ["Clean text 1", "Placeholder {0}", "Clean text 2"]
    
    # We can't easily mock the translator here without complex patching,
    # but we can verify has_placeholders works as expected for the separation logic.
    assert has_placeholders("Placeholder {0}") == True
    assert has_placeholders("Clean text") == False
    print("✅ Placeholder detection works.")

if __name__ == "__main__":
    try:
        test_dynamic_batching()
        test_placeholder_safety()
        print("\n✨ All Performance and Safety logic tests passed!")
    except AssertionError as e:
        print(f"\n❌ Test failed!")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Error during testing: {e}")
        sys.exit(1)
