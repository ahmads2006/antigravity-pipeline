import json
import os
import threading
from typing import Dict, Optional

from config import CACHE_FILE

class TranslationCache:
    def __init__(self):
        self._lock = threading.Lock()
        self._cache: Dict[str, str] = {}
        self._load()

    def _load(self):
        """Load cache from disk."""
        if os.path.exists(CACHE_FILE):
            try:
                with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                    self._cache = json.load(f)
            except (json.JSONDecodeError, IOError):
                print(f"⚠️ Warning: corrupt cache file found at {CACHE_FILE}. Starting fresh.")
                self._cache = {}
        else:
            self._cache = {}

    def get(self, text: str) -> Optional[str]:
        """Retrieve translation from cache. Thread-safe."""
        with self._lock:
            return self._cache.get(text)

    def set(self, source_text: str, translated_text: str):
        """Save translation to cache. Thread-safe and persistent."""
        with self._lock:
            if source_text not in self._cache:
                self._cache[source_text] = translated_text
                self._save_async()

    def _save_async(self):
        """Helper to save to disk. In a real heavy system this might be debounced, 
           but for now we save immediately or periodically. 
           For safety in this project, we save immediately to avoid data loss on crash."""
        try:
            with open(CACHE_FILE, 'w', encoding='utf-8') as f:
                json.dump(self._cache, f, ensure_ascii=False, indent=2)
        except IOError as e:
            print(f"❌ Error saving cache: {e}")

# Global instance
translation_cache = TranslationCache()
