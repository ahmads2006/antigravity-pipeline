"""
Startup Orchestrator - One-Key Auto-Start System
Manages dependency-ordered initialization with comprehensive health checks.
"""

import os
import sys
import time
import json
import subprocess
import requests
from pathlib import Path
from typing import Tuple, Optional, Dict, Any
from datetime import datetime

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.append(str(PROJECT_ROOT / "auto_pipeline"))

from io_safety import SafeIO
from progress_store import store
from config import API_URL, PROJECT_ROOT as CONFIG_ROOT

# ==============================================================================
# CONFIGURATION
# ==============================================================================
STARTUP_TIMEOUT_TOTAL = 30  # Total startup timeout (seconds)
STARTUP_TIMEOUTS = {
    "filesystem": 5,
    "progress_store": 2,
    "api_server": 20,
    "monitors": 3,
    "watchdog": 3,
    "language_resources": 5,
    "engine_preflight": 5,
    "final_health": 5
}

# ==============================================================================
# STARTUP STATE
# ==============================================================================
class StartupState:
    """Tracks startup progress and results."""
    def __init__(self):
        self.stage = "idle"
        self.stages_completed = []
        self.stages_failed = []
        self.start_time = None
        self.end_time = None
        self.error_message = None
        self.api_process = None
        self.watchdog_process = None
        
    def mark_stage_start(self, stage: str):
        """Mark a stage as started."""
        self.stage = stage
        
    def mark_stage_complete(self, stage: str, duration: float):
        """Mark a stage as completed."""
        self.stages_completed.append({
            "stage": stage,
            "duration": duration,
            "timestamp": datetime.now().isoformat()
        })
        
    def mark_stage_failed(self, stage: str, error: str):
        """Mark a stage as failed."""
        self.stages_failed.append({
            "stage": stage,
            "error": error,
            "timestamp": datetime.now().isoformat()
        })
        self.error_message = f"{stage}: {error}"
        
    def is_success(self) -> bool:
        """Check if startup was successful."""
        return len(self.stages_failed) == 0 and self.stage == "complete"

# ==============================================================================
# HEALTH VALIDATORS
# ==============================================================================
class HealthValidators:
    """Collection of health check methods for each component."""
    
    @staticmethod
    def validate_filesystem() -> Tuple[bool, str]:
        """Validate file system safety and permissions."""
        try:
            # Check input directories exist (flexible path detection)
            possible_input_dirs = [
                PROJECT_ROOT / "input" / "english",
                PROJECT_ROOT / "input_english",
                PROJECT_ROOT / "input",
            ]
            
            input_dir = None
            for dir_path in possible_input_dirs:
                if dir_path.exists():
                    input_dir = dir_path
                    break
            
            if not input_dir:
                # Input directory is optional for testing
                print("[WARN] No input directory found (optional for testing)")
            
            # Check write directories are writable
            write_dirs = ["output", "cache", "logs"]
            for dirname in write_dirs:
                dir_path = PROJECT_ROOT / "auto_pipeline" / dirname
                dir_path.mkdir(parents=True, exist_ok=True)
                
                # Test write
                test_file = dir_path / ".write_test"
                try:
                    test_file.write_text("test")
                    test_file.unlink()
                except Exception as e:
                    return False, f"Directory not writable: {dirname} ({e})"
            
            # Run SafeIO self-test
            try:
                test_path = PROJECT_ROOT / "auto_pipeline" / "output" / ".safeio_test.json"
                SafeIO.safe_write_atomic(test_path, {"test": True}, is_json=True)
                with SafeIO.safe_open(test_path, 'r') as f:
                    data = json.load(f)
                if data.get("test") != True:
                    return False, "SafeIO self-test failed: data mismatch"
                test_path.unlink()
            except Exception as e:
                return False, f"SafeIO self-test failed: {e}"
            
            return True, "File system validated"
            
        except Exception as e:
            return False, f"File system validation error: {e}"
    
    @staticmethod
    def validate_progress_store() -> Tuple[bool, str]:
        """Validate progress store integrity and writability."""
        try:
            # Check integrity
            valid, msg = store.validate_integrity()
            if not valid:
                return False, msg
            
            # Test write
            try:
                store.update(status="startup_test", last_update=time.strftime("%Y-%m-%d %H:%M:%S"))
                store.save()
            except Exception as e:
                return False, f"Progress store not writable: {e}"
            
            return True, "Progress store validated"
            
        except Exception as e:
            return False, f"Progress store validation error: {e}"
    
    @staticmethod
    def validate_api_server(timeout: int = 20) -> Tuple[bool, str]:
        """Validate API server is running and healthy."""
        try:
            # Check if already running
            try:
                resp = requests.get(f"{API_URL}/health", timeout=2)
                if resp.status_code == 200:
                    return True, "API server already running"
            except:
                pass
            
            # Not running, need to start it
            return False, "API server not running (will be started)"
            
        except Exception as e:
            return False, f"API validation error: {e}"
    
    @staticmethod
    def validate_api_endpoints() -> Tuple[bool, str]:
        """Validate API endpoints respond correctly."""
        try:
            # Health check
            resp = requests.get(f"{API_URL}/health", timeout=5)
            if resp.status_code != 200:
                return False, f"Health endpoint returned {resp.status_code}"
            
            # Translate endpoint (with empty batch)
            resp = requests.post(f"{API_URL}/translate", json={"texts": []}, timeout=5)
            if resp.status_code != 200:
                return False, f"Translate endpoint returned {resp.status_code}"
            
            return True, "API endpoints validated"
            
        except Exception as e:
            return False, f"API endpoint validation error: {e}"
    
    @staticmethod
    def validate_monitors() -> Tuple[bool, str]:
        """Validate monitor and watchdog services."""
        try:
            from monitor import monitor
            
            # Check if monitor is initialized
            if not hasattr(monitor, 'get_system_metrics'):
                return False, "Monitor not properly initialized"
            
            # Get metrics to verify it's working
            metrics = monitor.get_system_metrics()
            if not isinstance(metrics, dict):
                return False, "Monitor metrics invalid"
            
            # Check if control watcher is running (if it exists)
            # Note: This is a basic check, more sophisticated liveness check could be added
            
            return True, "Monitors validated"
            
        except Exception as e:
            return False, f"Monitor validation error: {e}"
    
    @staticmethod
    def validate_language_resources() -> Tuple[bool, str]:
        """Validate language resource files."""
        try:
            import glob
            import xml.etree.ElementTree as ET
            
            # Find XML files (flexible path detection)
            possible_input_dirs = [
                PROJECT_ROOT / "input" / "english",
                PROJECT_ROOT / "input_english",
                PROJECT_ROOT / "input",
            ]
            
            xml_files = []
            for input_dir in possible_input_dirs:
                if input_dir.exists():
                    xml_files = list(input_dir.rglob("*.xml"))
                    if xml_files:
                        break
            
            if len(xml_files) == 0:
                # Language files are optional for testing
                return True, "No XML files found (optional for testing)"
            
            # Sample validation (check first 5 files)
            corrupted = []
            for xml_file in xml_files[:5]:
                try:
                    with SafeIO.safe_open(xml_file, 'r') as f:
                        parser = ET.XMLParser(encoding="utf-8")
                        ET.parse(f, parser=parser)
                except Exception as e:
                    corrupted.append(xml_file.name)
            
            if corrupted:
                return False, f"Corrupted XML files: {', '.join(corrupted)}"
            
            return True, f"Language resources validated ({len(xml_files)} files)"
            
        except Exception as e:
            return False, f"Language resource validation error: {e}"
    
    @staticmethod
    def validate_engine_ready() -> Tuple[bool, str]:
        """Validate engine is ready to run."""
        try:
            # Check that run.py exists and is importable
            run_path = PROJECT_ROOT / "auto_pipeline" / "run.py"
            if not run_path.exists():
                return False, "run.py not found"
            
            # Try to import (basic syntax check)
            try:
                import run
            except Exception as e:
                return False, f"run.py import failed: {e}"
            
            return True, "Engine ready"
            
        except Exception as e:
            return False, f"Engine validation error: {e}"

# ==============================================================================
# STARTUP ORCHESTRATOR
# ==============================================================================
class StartupOrchestrator:
    """Manages the complete startup sequence."""
    
    def __init__(self):
        self.state = StartupState()
        self.validators = HealthValidators()
        
    def start_system(self, event_callback=None) -> Tuple[bool, str]:
        """
        Start the entire system with dependency-ordered initialization.
        
        Args:
            event_callback: Optional callback for startup events (stage, status, message)
            
        Returns:
            (success, message)
        """
        self.state = StartupState()
        self.state.start_time = time.time()
        
        def emit_event(stage: str, status: str, message: str):
            """Emit startup event."""
            if event_callback:
                event_callback(stage, status, message)
            print(f"[{status}] {stage}: {message}")
        
        try:
            # Stage 1: File System Validation
            success, msg = self._run_stage(
                "filesystem",
                self.validators.validate_filesystem,
                emit_event
            )
            if not success:
                return False, msg
            
            # Stage 2: Progress Store Initialization
            success, msg = self._run_stage(
                "progress_store",
                self.validators.validate_progress_store,
                emit_event
            )
            if not success:
                return False, msg
            
            # Stage 3: API Server Launch
            success, msg = self._start_api_server(emit_event)
            if not success:
                return False, msg
            
            # Stage 4: Monitor & Watchdog Services
            success, msg = self._run_stage(
                "monitors",
                self.validators.validate_monitors,
                emit_event
            )
            if not success:
                return False, msg
            
            # Stage 5: Start External Watchdog
            success, msg = self._start_watchdog(emit_event)
            if not success:
                return False, msg
            
            # Stage 6: Language Resource Validation
            success, msg = self._run_stage(
                "language_resources",
                self.validators.validate_language_resources,
                emit_event
            )
            if not success:
                return False, msg
            
            # Stage 7: Engine Pre-Flight
            success, msg = self._run_stage(
                "engine_preflight",
                self.validators.validate_engine_ready,
                emit_event
            )
            if not success:
                return False, msg
            
            # Stage 8: Final Health Check
            success, msg = self._final_health_check(emit_event)
            if not success:
                return False, msg
            
            # Success!
            self.state.stage = "complete"
            self.state.end_time = time.time()
            total_time = self.state.end_time - self.state.start_time
            
            emit_event("startup", "SUCCESS", f"System RUNNING (startup took {total_time:.1f}s)")
            
            # Update progress store to RUNNING
            store.update(status="running", pause_reason=None)
            store.save()
            
            return True, f"System started successfully in {total_time:.1f}s"
            
        except Exception as e:
            self.state.mark_stage_failed(self.state.stage, str(e))
            emit_event(self.state.stage, "ERROR", str(e))
            return False, f"Startup failed: {e}"
    
    def _run_stage(self, stage_name: str, validator, emit_event) -> Tuple[bool, str]:
        """Run a startup stage with timeout and error handling."""
        self.state.mark_stage_start(stage_name)
        emit_event(stage_name, "START", "Starting...")
        
        start = time.time()
        timeout = STARTUP_TIMEOUTS.get(stage_name, 5)
        
        try:
            # Run validator
            success, msg = validator()
            duration = time.time() - start
            
            if not success:
                self.state.mark_stage_failed(stage_name, msg)
                emit_event(stage_name, "FAIL", msg)
                return False, msg
            
            if duration > timeout:
                error = f"Stage timeout ({duration:.1f}s > {timeout}s)"
                self.state.mark_stage_failed(stage_name, error)
                emit_event(stage_name, "FAIL", error)
                return False, error
            
            self.state.mark_stage_complete(stage_name, duration)
            emit_event(stage_name, "OK", f"{msg} ({duration:.1f}s)")
            return True, msg
            
        except Exception as e:
            duration = time.time() - start
            self.state.mark_stage_failed(stage_name, str(e))
            emit_event(stage_name, "ERROR", str(e))
            return False, str(e)
    
    def _start_api_server(self, emit_event) -> Tuple[bool, str]:
        """Start API server with health check."""
        stage_name = "api_server"
        self.state.mark_stage_start(stage_name)
        emit_event(stage_name, "START", "Starting API server...")
        
        start = time.time()
        timeout = STARTUP_TIMEOUTS.get(stage_name, 20)
        
        try:
            from api.lifecycle import APIManager
            
            # Check if already running
            try:
                resp = requests.get(f"{API_URL}/health", timeout=2)
                if resp.status_code == 200:
                    emit_event(stage_name, "OK", "API already running (reusing)")
                    self.state.mark_stage_complete(stage_name, time.time() - start)
                    return True, "API already running"
            except:
                pass
            
            # Start API
            api_manager = APIManager()
            api_manager.start()
            self.state.api_process = api_manager.process
            
            # Validate endpoints
            success, msg = self.validators.validate_api_endpoints()
            duration = time.time() - start
            
            if not success:
                self.state.mark_stage_failed(stage_name, msg)
                emit_event(stage_name, "FAIL", msg)
                return False, msg
            
            self.state.mark_stage_complete(stage_name, duration)
            emit_event(stage_name, "OK", f"API server started ({duration:.1f}s)")
            return True, "API server started"
            
        except Exception as e:
            self.state.mark_stage_failed(stage_name, str(e))
            emit_event(stage_name, "ERROR", str(e))
            return False, str(e)
    
    def _start_watchdog(self, emit_event) -> Tuple[bool, str]:
        """Start external watchdog process."""
        stage_name = "watchdog"
        self.state.mark_stage_start(stage_name)
        emit_event(stage_name, "START", "Starting watchdog...")
        
        start = time.time()
        
        try:
            watchdog_path = PROJECT_ROOT / "auto_pipeline" / "watchdog.py"
            if not watchdog_path.exists():
                emit_event(stage_name, "WARN", "Watchdog not found (skipping)")
                self.state.mark_stage_complete(stage_name, time.time() - start)
                return True, "Watchdog not found (optional)"
            
            # Start watchdog as background process
            cmd = [sys.executable, str(watchdog_path)]
            proc = subprocess.Popen(
                cmd,
                cwd=str(PROJECT_ROOT / "auto_pipeline"),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
            self.state.watchdog_process = proc
            
            # Give it a moment to start
            time.sleep(0.5)
            
            # Check if still running
            if proc.poll() is not None:
                return False, "Watchdog process died immediately"
            
            duration = time.time() - start
            self.state.mark_stage_complete(stage_name, duration)
            emit_event(stage_name, "OK", f"Watchdog started ({duration:.1f}s)")
            return True, "Watchdog started"
            
        except Exception as e:
            self.state.mark_stage_failed(stage_name, str(e))
            emit_event(stage_name, "ERROR", str(e))
            return False, str(e)
    
    def _final_health_check(self, emit_event) -> Tuple[bool, str]:
        """Final comprehensive health check."""
        stage_name = "final_health"
        self.state.mark_stage_start(stage_name)
        emit_event(stage_name, "START", "Running final health check...")
        
        start = time.time()
        
        try:
            # Check all critical components
            checks = [
                ("API", self.validators.validate_api_endpoints),
                ("Progress Store", self.validators.validate_progress_store),
                ("Monitors", self.validators.validate_monitors),
            ]
            
            for check_name, validator in checks:
                success, msg = validator()
                if not success:
                    error = f"{check_name} unhealthy: {msg}"
                    self.state.mark_stage_failed(stage_name, error)
                    emit_event(stage_name, "FAIL", error)
                    return False, error
            
            duration = time.time() - start
            self.state.mark_stage_complete(stage_name, duration)
            emit_event(stage_name, "OK", f"All systems healthy ({duration:.1f}s)")
            return True, "All systems healthy"
            
        except Exception as e:
            self.state.mark_stage_failed(stage_name, str(e))
            emit_event(stage_name, "ERROR", str(e))
            return False, str(e)
    
    def stop_system(self) -> Tuple[bool, str]:
        """Stop all system components."""
        try:
            # Stop API server
            if self.state.api_process:
                try:
                    self.state.api_process.terminate()
                    self.state.api_process.wait(timeout=5)
                except:
                    self.state.api_process.kill()
            
            # Stop watchdog
            if self.state.watchdog_process:
                try:
                    self.state.watchdog_process.terminate()
                    self.state.watchdog_process.wait(timeout=5)
                except:
                    self.state.watchdog_process.kill()
            
            # Update progress store
            store.update(status="idle")
            store.save()
            
            return True, "System stopped"
            
        except Exception as e:
            return False, f"Stop failed: {e}"
    
    def resume_previous_session(self, event_callback=None) -> Tuple[bool, subprocess.Popen]:
        """
        Resume previous session by spawning run.py with --resume flag.
        
        Returns:
            (success, process) - process is the Popen object for run.py
        """
        try:
            # Update progress store to RUNNING immediately
            store.update(status="running", pause_reason=None)
            store.save()
            
            if event_callback:
                event_callback("resume", "START", "Resuming previous session...")
            
            # Spawn run.py with --resume flag
            run_path = PROJECT_ROOT / "auto_pipeline" / "run.py"
            if not run_path.exists():
                if event_callback:
                    event_callback("resume", "ERROR", "run.py not found")
                return False, None
            
            cmd = [sys.executable, str(run_path), "--resume"]
            proc = subprocess.Popen(
                cmd,
                cwd=str(PROJECT_ROOT / "auto_pipeline"),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )
            
            # Give it a moment to start
            time.sleep(0.5)
            
            # Check if still running
            if proc.poll() is not None:
                if event_callback:
                    event_callback("resume", "ERROR", "Engine died immediately")
                return False, None
            
            if event_callback:
                event_callback("resume", "SUCCESS", "Engine resumed successfully")
            
            return True, proc
            
        except Exception as e:
            if event_callback:
                event_callback("resume", "ERROR", str(e))
            return False, None
    
    def reset_and_start_fresh(self, event_callback=None) -> Tuple[bool, subprocess.Popen]:
        """
        Reset progress and start fresh session by spawning run.py with --fresh flag.
        
        Returns:
            (success, process) - process is the Popen object for run.py
        """
        try:
            # Clear progress store
            store.clear()
            
            # Update progress store to RUNNING immediately
            store.update(status="running", pause_reason=None)
            store.save()
            
            if event_callback:
                event_callback("reset", "START", "Starting fresh session...")
            
            # Spawn run.py with --fresh flag
            run_path = PROJECT_ROOT / "auto_pipeline" / "run.py"
            if not run_path.exists():
                if event_callback:
                    event_callback("reset", "ERROR", "run.py not found")
                return False, None
            
            cmd = [sys.executable, str(run_path), "--fresh"]
            proc = subprocess.Popen(
                cmd,
                cwd=str(PROJECT_ROOT / "auto_pipeline"),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )
            
            # Give it a moment to start
            time.sleep(0.5)
            
            # Check if still running
            if proc.poll() is not None:
                if event_callback:
                    event_callback("reset", "ERROR", "Engine died immediately")
                return False, None
            
            if event_callback:
                event_callback("reset", "SUCCESS", "Engine started successfully")
            
            return True, proc
            
        except Exception as e:
            if event_callback:
                event_callback("reset", "ERROR", str(e))
            return False, None

# ==============================================================================
# CONVENIENCE FUNCTIONS
# ==============================================================================
def start_system(event_callback=None) -> Tuple[bool, str]:
    """Convenience function to start the system."""
    orchestrator = StartupOrchestrator()
    return orchestrator.start_system(event_callback)

def stop_system() -> Tuple[bool, str]:
    """Convenience function to stop the system."""
    orchestrator = StartupOrchestrator()
    return orchestrator.stop_system()

# ==============================================================================
# CLI INTERFACE (for testing)
# ==============================================================================
if __name__ == "__main__":
    print("="*60)
    print("🚀 STARTUP ORCHESTRATOR - TEST MODE")
    print("="*60)
    
    success, msg = start_system()
    
    if success:
        print(f"\n✅ {msg}")
        sys.exit(0)
    else:
        print(f"\n❌ {msg}")
        sys.exit(1)
