"""
Control Panel - Terminal-based UI for Pipeline Management
Single-key commands for system control with live status display.
"""

import os
import sys
import time
import json
import threading
from pathlib import Path
from datetime import datetime, timedelta

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.append(str(PROJECT_ROOT / "auto_pipeline"))

try:
    from pynput import keyboard
    HAS_PYNPUT = True
except ImportError:
    HAS_PYNPUT = False
    print("[WARN] pynput not available. Using fallback input mode.")

from startup_orchestrator import StartupOrchestrator
from progress_store import store
from io_safety import SafeIO

# ==============================================================================
# CONFIGURATION
# ==============================================================================
REFRESH_INTERVAL = 1.0  # UI refresh rate (seconds)
PROGRESS_FILE = PROJECT_ROOT / "auto_pipeline" / "pipeline_progress.json"

# ==============================================================================
# CONTROL PANEL STATE
# ==============================================================================
class ControlPanelState:
    """Tracks control panel state and events."""
    def __init__(self):
        self.running = True
        self.system_status = "IDLE"
        self.startup_events = []
        self.recent_errors = []
        self.orchestrator = StartupOrchestrator()
        self.lock = threading.Lock()
        
    def add_startup_event(self, stage: str, status: str, message: str):
        """Add a startup event to the log."""
        with self.lock:
            self.startup_events.append({
                "stage": stage,
                "status": status,
                "message": message,
                "timestamp": datetime.now()
            })
            # Keep last 20 events
            self.startup_events = self.startup_events[-20:]
    
    def get_progress_info(self):
        """Get current progress information."""
        try:
            if PROGRESS_FILE.exists():
                with SafeIO.safe_open(PROGRESS_FILE, 'r') as f:
                    data = json.load(f)
                return data
            return None
        except:
            return None

state = ControlPanelState()

# ==============================================================================
# UI RENDERING
# ==============================================================================
def clear_screen():
    """Clear the terminal screen."""
    os.system('cls' if os.name == 'nt' else 'clear')

def render_ui():
    """Render the control panel UI."""
    clear_screen()
    
    # Header
    print("╔" + "═"*62 + "╗")
    print("║  🎛️  PIPELINE CONTROL PANEL" + " "*34 + "║")
    print("╠" + "═"*62 + "╣")
    
    # Status Section
    progress = state.get_progress_info()
    
    if progress:
        status = progress.get("status", "UNKNOWN").upper()
        total_keys = progress.get("total_keys", 0)
        completed_keys = progress.get("completed_keys", 0)
        last_update = progress.get("last_update", "N/A")
        pause_reason = progress.get("pause_reason")
        
        # Calculate progress percentage
        if total_keys > 0:
            percentage = (completed_keys / total_keys) * 100
        else:
            percentage = 0
        
        # Calculate ETA (rough estimate)
        eta_str = "N/A"
        if total_keys > 0 and completed_keys > 0:
            # This is a simplified ETA calculation
            # In production, you'd track rate over time
            remaining = total_keys - completed_keys
            if remaining > 0:
                # Assume ~10 keys/second (adjust based on actual performance)
                eta_seconds = remaining / 10
                eta_str = str(timedelta(seconds=int(eta_seconds)))
        
        print(f"║  Status: {status:<50} ║")
        if pause_reason:
            print(f"║  Pause Reason: {pause_reason:<44} ║")
        print(f"║  Progress: {completed_keys}/{total_keys} keys ({percentage:.1f}%)" + " "*(62-len(f"  Progress: {completed_keys}/{total_keys} keys ({percentage:.1f}%)")) + "║")
        print(f"║  ETA: {eta_str:<54} ║")
        print(f"║  Last Update: {last_update:<47} ║")
    else:
        print(f"║  Status: IDLE" + " "*49 + "║")
        print(f"║  No active pipeline" + " "*43 + "║")
    
    print("╠" + "═"*62 + "╣")
    
    # Commands Section
    print("║  [S] Start System    [X] Stop System    [H] Health Check  ║")
    print("║  [P] Pause           [R] Resume         [Q] Quit          ║")
    print("╠" + "═"*62 + "╣")
    
    # Recent Events Section
    print("║  Recent Events:" + " "*48 + "║")
    
    if state.startup_events:
        # Show last 8 events
        for event in state.startup_events[-8:]:
            status_icon = {
                "START": "⏳",
                "OK": "✓",
                "FAIL": "✗",
                "ERROR": "❌",
                "WARN": "⚠️",
                "SUCCESS": "✅"
            }.get(event["status"], "•")
            
            # Format timestamp
            ts = event["timestamp"].strftime("%H:%M:%S")
            
            # Truncate message if too long
            msg = event["message"]
            max_len = 48
            if len(msg) > max_len:
                msg = msg[:max_len-3] + "..."
            
            line = f"  {status_icon} [{ts}] {msg}"
            # Pad to 62 chars
            line = line + " " * (62 - len(line))
            print(f"║{line}║")
    else:
        print("║  No events yet" + " "*48 + "║")
    
    # Fill remaining lines
    current_events = len(state.startup_events[-8:]) if state.startup_events else 0
    for _ in range(8 - current_events):
        print("║" + " "*62 + "║")
    
    print("╚" + "═"*62 + "╝")

# ==============================================================================
# COMMAND HANDLERS
# ==============================================================================
def handle_start_system():
    """Handle 'S' - Start System command."""
    state.add_startup_event("system", "START", "Starting system...")
    render_ui()
    
    def event_callback(stage, status, message):
        state.add_startup_event(stage, status, message)
        render_ui()
    
    success, msg = state.orchestrator.start_system(event_callback)
    
    if success:
        state.system_status = "RUNNING"
        state.add_startup_event("system", "SUCCESS", msg)
    else:
        state.system_status = "ERROR"
        state.add_startup_event("system", "ERROR", msg)
    
    render_ui()

def handle_stop_system():
    """Handle 'X' - Stop System command."""
    state.add_startup_event("system", "START", "Stopping system...")
    render_ui()
    
    success, msg = state.orchestrator.stop_system()
    
    if success:
        state.system_status = "IDLE"
        state.add_startup_event("system", "OK", msg)
    else:
        state.add_startup_event("system", "ERROR", msg)
    
    render_ui()

def handle_pause():
    """Handle 'P' - Pause command."""
    try:
        control_file = PROJECT_ROOT / "auto_pipeline" / "control.json"
        control_data = {
            "action": "pause",
            "timestamp": time.time()
        }
        SafeIO.safe_write_atomic(control_file, control_data, is_json=True)
        state.add_startup_event("control", "OK", "Pause command sent")
        render_ui()
    except Exception as e:
        state.add_startup_event("control", "ERROR", f"Pause failed: {e}")
        render_ui()

def handle_resume():
    """Handle 'R' - Resume command."""
    try:
        control_file = PROJECT_ROOT / "auto_pipeline" / "control.json"
        control_data = {
            "action": "resume",
            "timestamp": time.time()
        }
        SafeIO.safe_write_atomic(control_file, control_data, is_json=True)
        state.add_startup_event("control", "OK", "Resume command sent")
        render_ui()
    except Exception as e:
        state.add_startup_event("control", "ERROR", f"Resume failed: {e}")
        render_ui()

def handle_health_check():
    """Handle 'H' - Health Check command."""
    state.add_startup_event("health", "START", "Running health check...")
    render_ui()
    
    try:
        from startup_orchestrator import HealthValidators
        validators = HealthValidators()
        
        checks = [
            ("File System", validators.validate_filesystem),
            ("Progress Store", validators.validate_progress_store),
            ("API Server", validators.validate_api_endpoints),
            ("Monitors", validators.validate_monitors),
        ]
        
        all_healthy = True
        for check_name, validator in checks:
            success, msg = validator()
            status = "OK" if success else "FAIL"
            state.add_startup_event(check_name, status, msg)
            if not success:
                all_healthy = False
            render_ui()
            time.sleep(0.2)  # Small delay for visual effect
        
        if all_healthy:
            state.add_startup_event("health", "SUCCESS", "All systems healthy")
        else:
            state.add_startup_event("health", "WARN", "Some systems unhealthy")
        
    except Exception as e:
        state.add_startup_event("health", "ERROR", f"Health check failed: {e}")
    
    render_ui()

def handle_quit():
    """Handle 'Q' - Quit command."""
    state.running = False

# ==============================================================================
# KEYBOARD LISTENER
# ==============================================================================
def start_keyboard_listener():
    """Start keyboard listener for single-key commands."""
    if not HAS_PYNPUT:
        return None
    
    def on_press(key):
        try:
            if hasattr(key, 'char') and key.char:
                char = key.char.lower()
                
                if char == 's':
                    threading.Thread(target=handle_start_system, daemon=True).start()
                elif char == 'x':
                    threading.Thread(target=handle_stop_system, daemon=True).start()
                elif char == 'p':
                    threading.Thread(target=handle_pause, daemon=True).start()
                elif char == 'r':
                    threading.Thread(target=handle_resume, daemon=True).start()
                elif char == 'h':
                    threading.Thread(target=handle_health_check, daemon=True).start()
                elif char == 'q':
                    handle_quit()
        except Exception as e:
            pass
    
    listener = keyboard.Listener(on_press=on_press)
    listener.daemon = True
    listener.start()
    return listener

# ==============================================================================
# FALLBACK INPUT MODE
# ==============================================================================
def fallback_input_mode():
    """Fallback input mode when pynput is not available."""
    while state.running:
        render_ui()
        print("\nEnter command (S/X/P/R/H/Q): ", end='', flush=True)
        
        try:
            cmd = input().strip().lower()
            
            if cmd == 's':
                handle_start_system()
            elif cmd == 'x':
                handle_stop_system()
            elif cmd == 'p':
                handle_pause()
            elif cmd == 'r':
                handle_resume()
            elif cmd == 'h':
                handle_health_check()
            elif cmd == 'q':
                handle_quit()
            else:
                state.add_startup_event("input", "WARN", f"Unknown command: {cmd}")
        except KeyboardInterrupt:
            handle_quit()
        except Exception as e:
            state.add_startup_event("input", "ERROR", f"Input error: {e}")

# ==============================================================================
# MAIN LOOP
# ==============================================================================
def main():
    """Main control panel loop."""
    print("Starting Control Panel...")
    
    # Initial render
    render_ui()
    
    if HAS_PYNPUT:
        # Start keyboard listener
        listener = start_keyboard_listener()
        
        # Main loop - just refresh UI periodically
        try:
            while state.running:
                time.sleep(REFRESH_INTERVAL)
                render_ui()
        except KeyboardInterrupt:
            state.running = False
        finally:
            if listener:
                listener.stop()
    else:
        # Fallback to input mode
        fallback_input_mode()
    
    # Cleanup
    clear_screen()
    print("Control Panel closed.")

if __name__ == "__main__":
    main()
