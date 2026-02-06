import os
import json
import time
import threading
try:
    from io_safety import SafeIO
except ImportError:
    from auto_pipeline.io_safety import SafeIO

PROGRESS_FILE = "pipeline_progress.json"

class ProgressStore:
    """
    Lightweight JSON persistence for pipeline state.
    """
    def __init__(self):
        self.lock = threading.RLock()
        self._saving_in_progress = False # Recursion guard
        self.state = {
            "total_files": 0,
            "total_keys": 0,
            "remaining_keys": 0,
            "completed_files": 0,
            "completed_keys": 0,
            "current_file": None,
            "current_key_idx": 0,
            "status": "idle",
            "pause_reason": None,
            "start_time": None,
            "last_update": None,
            "completed_file_list": [], # To skip files
            "recent_errors": [] # Contextual error tracking for dashboard
        }
        self.load()

    def record_error(self, message, file=None, error_type="General", fatal=False):
        """Records a contextual error for dashboard visibility."""
        error_entry = {
            "timestamp": time.strftime("%H:%M:%S"),
            "message": str(message),
            "file": os.path.basename(file) if file else "N/A",
            "type": error_type,
            "fatal": fatal
        }
        with self.lock:
            self.state["recent_errors"].insert(0, error_entry)
            self.state["recent_errors"] = self.state["recent_errors"][:10] # Keep last 10
        self.save()

    def load(self):
        with self.lock:
            if os.path.exists(PROGRESS_FILE):
                try:
                    with SafeIO.safe_open(PROGRESS_FILE, 'r') as f:
                        saved_state = json.load(f)
                        self.state.update(saved_state)
                        print(f"[STORE] Progress loaded. Last file: {self.state['current_file']}")
                except Exception as e:
                    print(f"[WARN] [Store] Failed to load progress file: {e}")

    def save(self):
        with self.lock:
            if self._saving_in_progress:
                return # Prevent recursion if SafeIO calls record_error
            
            self._saving_in_progress = True
            try:
                self.state["last_update"] = time.strftime("%Y-%m-%d %H:%M:%S")
                SafeIO.safe_write_atomic(PROGRESS_FILE, self.state, is_json=True)
            except Exception as e:
                # Do NOT call record_error here, as it calls save()
                print(f"[ERROR] [Store] Failed to save progress: {e}")
            finally:
                self._saving_in_progress = False

    def update(self, **kwargs):
        self.state.update(kwargs)
        self.save()

    def mark_file_complete(self, file_path):
        if file_path not in self.state["completed_file_list"]:
            self.state["completed_file_list"].append(file_path)
            self.state["completed_files"] += 1
        self.save()

    def validate_integrity(self):
        """
        Validate progress store integrity for startup checks.
        Returns: (is_valid, error_message)
        """
        try:
            # Check if file exists
            if not os.path.exists(PROGRESS_FILE):
                return True, "No existing progress (fresh start)"
            
            # Try to load and parse JSON
            with SafeIO.safe_open(PROGRESS_FILE, 'r') as f:
                data = json.load(f)
            
            # Check required fields
            required_fields = ["status", "last_update", "total_keys", "completed_keys"]
            missing = [f for f in required_fields if f not in data]
            if missing:
                return False, f"Missing required fields: {', '.join(missing)}"
            
            # Validate data types
            if not isinstance(data.get("total_keys"), int):
                return False, "total_keys must be an integer"
            if not isinstance(data.get("completed_keys"), int):
                return False, "completed_keys must be an integer"
            
            return True, "Progress store valid"
            
        except json.JSONDecodeError as e:
            return False, f"Invalid JSON: {e}"
        except Exception as e:
            return False, f"Validation error: {e}"

    def clear(self):
        """Delete progress file on successful completion."""
        with self.lock:
            if os.path.exists(PROGRESS_FILE):
                try:
                    os.remove(PROGRESS_FILE)
                    print("[OK] [Store] Progress file cleared after successful completion.")
                except:
                    pass

# Singleton
store = ProgressStore()
