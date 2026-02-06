"""
Corrective Fixes for Pipeline Stall Prevention
Apply these fixes to eliminate all identified vulnerabilities.
"""

# ==============================================================================
# FIX 1: Add missing check_shutdown() method to monitor.py
# ==============================================================================
# Location: monitor.py (add after request_shutdown method)

def check_shutdown(self):
    """Check if shutdown was requested and raise if so."""
    if self._shutdown_requested:
        raise KeyboardInterrupt("Shutdown requested")

# ==============================================================================
# FIX 2: Fix ProgressStore recursion in progress_store.py
# ==============================================================================
# Location: progress_store.py - modify record_error() method

def record_error(self, message, file=None, error_type="General", fatal=False):
    """Records a contextual error for dashboard visibility.
    
    NOTE: This method does NOT call save() to prevent recursion.
    Caller must explicitly call save() after recording errors.
    """
    error_entry = {
        "timestamp": time.strftime("%H:%M:%S"),
        "message": str(message),
        "file": os.path.basename(file) if file else "N/A",
        "type": error_type,
        "fatal": fatal
    }
    with self.lock:
        self.state["recent_errors"].insert(0, error_entry)
        self.state["recent_errors"] = self.state["recent_errors"][:10]
    # DO NOT call save() here - prevents recursion

# ==============================================================================
# FIX 3: Add exception handling to control watcher thread
# ==============================================================================
# Location: monitor.py - modify _start_control_watcher() method

def _start_control_watcher(self):
    """Watcher thread for control.json commands."""
    def watch():
        try:
            last_processed_ts = 0
            while True:
                if os.path.exists(CONTROL_FILE):
                    try:
                        with SafeIO.safe_open(CONTROL_FILE, 'r') as f:
                            data = json.load(f)
                            ts = data.get("timestamp", 0)
                            
                            # Timestamp Sanity Check
                            if ts > time.time() + 60:
                                store.record_error("Control Error: Future-dated timestamp detected.", error_type="SECURITY_AUDIT")
                                store.save()  # Explicit save after error
                                continue

                            if ts > last_processed_ts:
                                action = data.get("action")
                                
                                # Strict Schema Validation
                                ALLOWED_ACTIONS = ["pause", "resume", "throttle", "boost", "normal"]
                                if not isinstance(action, str) or action not in ALLOWED_ACTIONS:
                                    msg = f"[SEC] SECURITY ALERT: Malformed or unauthorized command rejected: {action}"
                                    store.record_error(msg, error_type="SECURITY_AUDIT", fatal=False)
                                    store.save()  # Explicit save
                                    last_processed_ts = ts
                                    continue

                                if action == "pause": self.trigger_pause(PAUSED_MANUAL)
                                elif action == "resume": self.trigger_resume()
                                elif action == "throttle": self._throttle_factor = 0.5
                                elif action == "boost": self._throttle_factor = 1.5
                                elif action == "normal": self._throttle_factor = 1.0
                                last_processed_ts = ts
                    except Exception as e:
                        if not isinstance(e, (FileNotFoundError, json.JSONDecodeError)):
                            store.record_error(f"Control Watcher Error: {e}", file="control.json", error_type="MONITOR_ERROR")
                            store.save()  # Explicit save
                        time.sleep(2)
                time.sleep(1)
        except Exception as e:
            # CRITICAL: Thread crash - must propagate error
            msg = f"Control watcher thread CRASHED: {e}"
            print(f"[FATAL] {msg}")
            try:
                store.record_error(msg, error_type="MONITOR_CRASH", fatal=True)
                store.update(status="error")
                store.save()
            except:
                pass  # Last resort
            raise  # Re-raise to make crash visible

    t = threading.Thread(target=watch, daemon=False)  # NOT daemon!
    t.start()
    return t  # Return thread handle for monitoring

# ==============================================================================
# FIX 4: Fix exception swallowing in progress_store.save()
# ==============================================================================
# Location: progress_store.py - modify save() method

def save(self):
    with self.lock:
        if self._saving_in_progress:
            return
        
        self._saving_in_progress = True
        try:
            self.state["last_update"] = time.strftime("%Y-%m-%d %H:%M:%S")
            SafeIO.safe_write_atomic(PROGRESS_FILE, self.state, is_json=True)
        except Exception as e:
            # DO NOT SILENTLY CONTINUE - This is FATAL
            print(f"[FATAL] [Store] Failed to save progress: {e}")
            self.state["status"] = "error"
            # Try one more time to save error state
            try:
                SafeIO.safe_write_atomic(PROGRESS_FILE, self.state, is_json=True)
            except:
                pass  # If this fails, we're truly doomed
            raise  # Propagate to caller
        finally:
            self._saving_in_progress = False

# ==============================================================================
# FIX 5: Add batch timeout enforcement in run.py
# ==============================================================================
# Location: run.py - modify process_file_sequentially() method
# Add timeout wrapper around API calls

import signal

class TimeoutError(Exception):
    pass

def timeout_handler(signum, frame):
    raise TimeoutError("Batch processing exceeded timeout")

# In process_file_sequentially(), wrap API call:
def process_file_sequentially(file_path):
    # ... existing code ...
    
    # Before batch call (around line 115)
    max_retries = 3
    results = None
    for attempt in range(max_retries):
        try:
            # Set timeout alarm
            signal.signal(signal.SIGALRM, timeout_handler)
            signal.alarm(BATCH_WATCHDOG_TIMEOUT)
            
            try:
                results = client.translate_batch(texts)
            finally:
                signal.alarm(0)  # Cancel alarm
            
            if results and len(results) == len(texts):
                break
            print(f"⚠️ [Engine] Batch result mismatch (Attempt {attempt+1}/{max_retries})")
        except TimeoutError:
            print(f"⚠️ [Engine] Batch TIMEOUT after {BATCH_WATCHDOG_TIMEOUT}s (Attempt {attempt+1}/{max_retries})")
        except Exception as e:
            print(f"⚠️ [Engine] Batch call failed: {e} (Attempt {attempt+1}/{max_retries})")
        
        # ... rest of retry logic ...

# ==============================================================================
# FIX 6: Update all record_error() callers to explicitly save()
# ==============================================================================
# Location: Multiple files - add store.save() after record_error() calls

# Example in io_safety.py:
SafeIO._get_store().record_error(msg, error_type="SECURITY_AUDIT", fatal=True)
SafeIO._get_store().save()  # ADD THIS

# Example in monitor.py:
store.record_error("Control Error: Future-dated timestamp detected.", error_type="SECURITY_AUDIT")
store.save()  # ADD THIS

# ==============================================================================
# DEPLOYMENT CHECKLIST
# ==============================================================================
"""
1. Apply FIX 1: Add check_shutdown() to monitor.py
2. Apply FIX 2: Remove save() call from record_error()
3. Apply FIX 3: Add exception handling to control watcher
4. Apply FIX 4: Fix exception swallowing in save()
5. Apply FIX 5: Add batch timeout enforcement
6. Apply FIX 6: Add explicit save() calls after record_error()
7. Deploy watchdog.py as separate process
8. Run test_stall_vulnerabilities.py to verify fixes
9. Monitor logs for any new issues
"""
