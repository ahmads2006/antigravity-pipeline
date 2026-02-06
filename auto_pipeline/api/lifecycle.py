import subprocess
import time
import sys
import os
import requests
import atexit
from config import API_HOST, API_PORT, API_URL

class APIManager:
    def __init__(self):
        self.process = None

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.stop()

    def is_running(self):
        try:
            resp = requests.get(f"{API_URL}/health", timeout=1)
            return resp.status_code == 200
        except:
            return False

    def start(self):
        if self.is_running():
            print("✅ [Client] API is already running.")
            return

        print("🚀 [Client] Launching API Server...")
        # Use sys.executable to ensure we use the same python environment
        cmd = [sys.executable, "-m", "uvicorn", "api.server:app", "--host", API_HOST, "--port", str(API_PORT), "--log-level", "error"]
        
        # Start detached? Or piped?
        # We want it to be a child process we can kill.
        env = os.environ.copy()
        # PYTHONPATH needs to include current dir so `api.server` is found
        env["PYTHONPATH"] = os.getcwd()
        
        self.process = subprocess.Popen(cmd, env=env, cwd=os.getcwd())
        
        # Wait for health check
        print("⏳ [Client] Waiting for API to become healthy...")
        for _ in range(30): # Wait up to 30s (model load takes time)
            if self.is_running():
                print("✅ [Client] API connected!")
                return
            time.sleep(1)
            
        print("❌ [Client] API failed to start in time.")
        self.stop()
        raise RuntimeError("API Start Failed")

    def stop(self):
        if self.process:
            print("🛑 [Client] Stopping API Server...")
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
            print("✅ [Client] API Stopped.")
        else:
            # Maybe it was already running externally? We don't kill it if we didn't start it?
            # Requirement: "Auto-Shutdown API... No background process should remain"
            # We should probably try to kill port 8000 process if we want to be strict,
            # but standard practice is closing what we opened.
            pass

# Ensure cleanup on abnormal exit too
_global_manager = None
def register_cleanup(manager):
    global _global_manager
    _global_manager = manager
    atexit.register(cleanup)

def cleanup():
    if _global_manager:
        _global_manager.stop()
