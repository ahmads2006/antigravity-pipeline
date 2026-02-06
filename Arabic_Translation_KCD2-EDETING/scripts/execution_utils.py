import time
import threading
import sys
from datetime import datetime
from contextlib import contextmanager

class Heartbeat:
    """
    Background thread that prints a heartbeat message every N seconds.
    Ensures the system never appears 'hung' during long operations.
    """
    def __init__(self, message="Still working...", interval=2.0):
        self.message = message
        self.interval = interval
        self.stop_event = threading.Event()
        self.thread = None

    def _run(self):
        while not self.stop_event.wait(self.interval):
            timestamp = datetime.now().strftime("%H:%M:%S")
            # Using \r and end="" to stay on the same line if possible, or just print
            print(f"\r⏳ [{timestamp}] {self.message}", end="", flush=True)

    def start(self):
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def stop(self):
        if self.thread:
            self.stop_event.set()
            self.thread.join(timeout=1.0)
            print("\r" + " " * 80 + "\r", end="", flush=True) # Clear line

@contextmanager
def status_scope(phase_name, first_run_info=None):
    """
    Context manager to log the start, heartbeats, and completion of a phase.
    """
    start_time = time.time()
    timestamp = datetime.now().strftime("%H:%M:%S")
    
    print(f"\n🚀 [{timestamp}] START: {phase_name}")
    if first_run_info:
        print(f"💡 NOTE: {first_run_info}")
    
    heartbeat = Heartbeat(message=f"Working on {phase_name}...")
    heartbeat.start()
    
    try:
        yield
        duration = time.time() - start_time
        heartbeat.stop()
        print(f"✅ [{datetime.now().strftime('%H:%M:%S')}] SUCCESS: {phase_name} (took {duration:.2f}s)")
    except Exception as e:
        heartbeat.stop()
        print(f"❌ [{datetime.now().strftime('%H:%M:%S')}] FAILED: {phase_name} - {str(e)}")
        raise

def check_first_run(cache_path=None):
    """
    Utility to check if this is likely a first-run (missing cache).
    """
    import os
    if cache_path and not os.path.exists(cache_path):
        return True
    return False

def silent_import(module_name, display_name=None):
    """
    Wrapper for importing heavy modules with a heartbeat.
    """
    display_name = display_name or module_name
    hb = Heartbeat(message=f"Importing {display_name}...", interval=1.0)
    hb.start()
    try:
        module = __import__(module_name)
        # Handle submodules if needed (e.g. lxml.etree)
        if '.' in module_name:
            # Re-traversing to get the actual submodule reference
            parts = module_name.split('.')
            for part in parts[1:]:
                module = getattr(module, part)
        return module
    finally:
        hb.stop()
