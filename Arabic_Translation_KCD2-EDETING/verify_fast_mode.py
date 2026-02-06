import sys
import os

# Add current dir to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from type_corrector import translate_batch, should_skip_key, has_placeholders, load_cache

def test_filtering():
    print("Testing Filtering...")
    # Skip prefixes
    assert should_skip_key("bff_dialog", "Hello") == True
    assert should_skip_key("npc_name", "John") == True
    # Length
    assert should_skip_key("key1", "A") == True
    assert should_skip_key("key1", "Hi") == True
    assert should_skip_key("key1", "Hello") == False
    # Ellipsis
    assert should_skip_key("key1", "...") == True
    print("✅ Filtering tests passed.")

def test_placeholders():
    print("Testing Placeholders...")
    assert has_placeholders("Hello {0}") == True
    assert has_placeholders("Value %d") == True
    assert has_placeholders("<b>Text</b>") == True
    assert has_placeholders("Normal text") == False
    print("✅ Placeholder detection tests passed.")

def test_batch_splitting():
    print("Testing Batch Splitting (Mock)...")
    load_cache()
    # This might actually call the API if not cached, so we'll just check logic if possible
    # For now, let's just verify the function exists and doesn't crash on empty
    res = translate_batch([])
    assert res == {}
    print("✅ Batch basic tests passed.")

if __name__ == "__main__":
    try:
        test_filtering()
        test_placeholders()
        test_batch_splitting()
        print("\n✨ All basic Fast Mode logic tests passed!")
    except AssertionError as e:
        print(f"\n❌ Test failed!")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Error during testing: {e}")
        sys.exit(1)
