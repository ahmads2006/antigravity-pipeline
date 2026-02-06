import json
import os
import threading
from typing import Set

from config import RESUME_FILE

class ResumeManager:
    def __init__(self):
        self._lock = threading.Lock()
        self.completed_files: Set[str] = set()
        self.partial_files: dict = {} # file_path -> set of completed keys (or count)
        
        self._load()

    def _load(self):
        """Load resume state from disk."""
        if os.path.exists(RESUME_FILE):
            try:
                with open(RESUME_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.completed_files = set(data.get("completed_files", []))
                    # partial_files might need more logic if we want per-key granularity
                    # For now, let's assume we track fully completed files. 
                    # If we need partial file support, we can add it.
            except (json.JSONDecodeError, IOError):
                 print(f"⚠️ Warning: corrupt resume file found at {RESUME_FILE}. Starting fresh.")

    def mark_file_completed(self, file_path: str):
        """Mark a file as fully completed."""
        with self._lock:
            self.completed_files.add(file_path)
            self._save()

    def is_file_completed(self, file_path: str) -> bool:
        """Check if file is already done."""
        with self._lock:
            return file_path in self.completed_files

    def _save(self):
        """Persist state to disk."""
        data = {
            "completed_files": list(self.completed_files)
        }
        try:
            with open(RESUME_FILE, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except IOError as e:
             print(f"❌ Error saving resume state: {e}")
    
    def clear(self):
        """Clear resume state (on full completion)."""
        if os.path.exists(RESUME_FILE):
            os.remove(RESUME_FILE)

# Global instance
resume_manager = ResumeManager()
