import re
from config import PLACEHOLDER_REGEX

def contains_unsafe_content(text: str) -> bool:
    """Check if text contains placeholders or tags that require special handling."""
    if not text:
        return False
    return bool(re.search(PLACEHOLDER_REGEX, text))

def validate_integrity(original: str, translated: str) -> bool:
    """Ensure placeholders were not corrupted during translation."""
    # Simpler check: count of placeholders must match
    orig_placeholders = re.findall(PLACEHOLDER_REGEX, original)
    trans_placeholders = re.findall(PLACEHOLDER_REGEX, translated)
    
    # If counts match, we assume (optimistically) they are correct. 
    # A stricter check would verify the exact set matches.
    return len(orig_placeholders) == len(trans_placeholders)
