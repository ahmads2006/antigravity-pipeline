import os
import json
import time
import threading
from progress_store import store
from io_safety import SafeIO

try:
    import psutil
except ImportError:
    psutil = None

try:
    import pynvml
except ImportError:
    pynvml = None

try:
    from pynput import keyboard
except ImportError:
    keyboard = None

# ==============================================================================
# [CONFIG] STRICT CONFIG & LIMITS
# ==============================================================================
# 1. Thermal Safety (Requirement 1)
TEMP_PAUSE_C = 80.0
TEMP_RESUME_C = 70.0

# 2. GPU Load Guard (Requirement 2)
GPU_UTIL_PAUSE_PERCENT = 95.0
GPU_UTIL_BUFFER_SEC = 10
VRAM_MARGIN_MB = 200 # Pause if less than 200MB free

# 3. Status Strings
STATUS_OK = "RUNNING"
PAUSED_THERMAL = "HIGH_TEMPERATURE"
PAUSED_OVERLOAD = "GPU_OVERLOAD"
PAUSED_MANUAL = "MANUAL"
CONTROL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "control.json")

class ResourceMonitor:
    def __init__(self):
        self._gpu_handle = None
        self._is_paused = False
        self._pause_reason = None
        self._last_log_time = 0
        self._shutdown_requested = False
        
        # High utilization tracking (Requirement 2)
        self._high_util_start = None
        
        # Dashboard Control State
        self._throttle_factor = 1.0 # 1.0 = Normal, 0.5 = Throttle, 1.5 = Boost
        
        self._init_gpu()
        self._start_keyboard_listener()
        self._start_control_watcher()

    def _start_control_watcher(self):
        """Watcher thread for control.json commands."""
        def watch():
            last_processed_ts = 0
            while True:
                if os.path.exists(CONTROL_FILE):
                    try:
                        with SafeIO.safe_open(CONTROL_FILE, 'r') as f:
                            data = json.load(f)
                            ts = data.get("timestamp", 0)
                            # 1. Timestamp Sanity Check (Max 60s in future to allow for minor clock drift)
                            if ts > time.time() + 60:
                                store.record_error("Control Error: Future-dated timestamp detected.", error_type="SECURITY_AUDIT")
                                continue

                            if ts > last_processed_ts:
                                action = data.get("action")
                                
                                # 2. Strict Schema Validation (Requirement 4)
                                ALLOWED_ACTIONS = ["pause", "resume", "throttle", "boost", "normal"]
                                if not isinstance(action, str) or action not in ALLOWED_ACTIONS:
                                    msg = f"[SEC] SECURITY ALERT: Malformed or unauthorized command rejected: {action}"
                                    store.record_error(msg, error_type="SECURITY_AUDIT", fatal=False)
                                    last_processed_ts = ts # Mark as processed to ignore this specific malicious entry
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
                        time.sleep(2) # Backoff on error
                time.sleep(1)

        t = threading.Thread(target=watch, daemon=True)
        t.start()

    def request_shutdown(self):
        self._shutdown_requested = True

    def check_shutdown(self):
        """Check if shutdown was requested and raise if so."""
        if self._shutdown_requested:
            raise KeyboardInterrupt("Shutdown requested")

    def _init_gpu(self):
        if self._shutdown_requested:
            raise KeyboardInterrupt("Dashboard Shutdown")
        if not pynvml:
            print("[WARN] [Monitor] pynvml not found. GPU monitoring disabled.")
            return
        try:
            pynvml.nvmlInit()
            self._gpu_handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            print("[OK] [Monitor] NVIDIA GPU Monitoring Active.")
        except Exception as e:
            print(f"[WARN] [Monitor] GPU Monitoring Init Failed: {e}")
            self._gpu_handle = None

    def _start_keyboard_listener(self):
        """Starts a background listener for P/R keys (Requirement 3)."""
        if not keyboard:
            print("[WARN] [Monitor] pynput not found. Keyboard control disabled.")
            return

        def on_press(key):
            try:
                if hasattr(key, 'char'):
                    if key.char.lower() == 'p' and not self._is_paused:
                        self.trigger_pause(PAUSED_MANUAL)
                    elif key.char.lower() == 'r' and self._is_paused:
                        self.trigger_resume()
            except Exception:
                pass

        listener = keyboard.Listener(on_press=on_press)
        listener.daemon = True
        listener.start()
        print("[OK] [Monitor] Keyboard Controller Active (P=Pause, R=Resume).")

    def trigger_pause(self, reason):
        """Triggers a pause, saves progress, and logs the reason."""
        if not self._is_paused:
            self._is_paused = True
            self._pause_reason = reason
            print(f"\n[PAUSE] [Monitor] PIPELINE PAUSED: {reason}")
            # Requirement 1 & 2: Persist progress to progress_store.json
            store.update(status="paused", pause_reason=reason)
            store.save()

    def trigger_resume(self):
        """Resumes the pipeline."""
        if self._is_paused:
            print(f"\n[RUN] [Monitor] PIPELINE RESUMING...")
            self._is_paused = False
            self._pause_reason = None
            self._high_util_start = None
            store.update(status="running", pause_reason=None)
            store.save()

    def get_system_metrics(self):
        """Returns a snapshot of current system metrics for adaptive scaling."""
        metrics = {
            "gpu_temp": 0.0,
            "gpu_util": 0.0,
            "vram_free_mb": 0.0,
            "status": STATUS_OK
        }
        
        if self._gpu_handle:
            try:
                metrics["gpu_temp"] = float(pynvml.nvmlDeviceGetTemperature(self._gpu_handle, pynvml.NVML_TEMPERATURE_GPU))
                metrics["gpu_util"] = float(pynvml.nvmlDeviceGetUtilizationRates(self._gpu_handle).gpu)
                mem = pynvml.nvmlDeviceGetMemoryInfo(self._gpu_handle)
                metrics["vram_free_mb"] = mem.free / (1024 * 1024)
            except:
                pass
        
        metrics["status"] = self._check_hardware_health()
        return metrics

    def _check_hardware_health(self):
        """Assess system thresholds and return required status."""
        
        # 1. GPU Thermal & Load (Requirement 1 & 2)
        if self._gpu_handle:
            try:
                # Temperature Check
                temp = pynvml.nvmlDeviceGetTemperature(self._gpu_handle, pynvml.NVML_TEMPERATURE_GPU)
                if temp >= TEMP_PAUSE_C:
                    return PAUSED_THERMAL
                
                # GPU Utilization Check (>95% for 10s)
                util = pynvml.nvmlDeviceGetUtilizationRates(self._gpu_handle).gpu
                if util > GPU_UTIL_PAUSE_PERCENT:
                    if self._high_util_start is None:
                        self._high_util_start = time.time()
                    elif time.time() - self._high_util_start > GPU_UTIL_BUFFER_SEC:
                        return PAUSED_OVERLOAD
                else:
                    self._high_util_start = None

                # VRAM Check
                mem = pynvml.nvmlDeviceGetMemoryInfo(self._gpu_handle)
                free_vram_mb = mem.free / (1024 * 1024)
                if free_vram_mb < VRAM_MARGIN_MB:
                    return PAUSED_OVERLOAD

            except Exception as e:
                pass

        # 2. CPU Thermal (approx via psutil if sensors available)
        if psutil:
            try:
                temps = psutil.sensors_temperatures()
                if 'coretemp' in temps:
                    cpu_temp = max(t.current for t in temps['coretemp'])
                    if cpu_temp >= TEMP_PAUSE_C:
                        return PAUSED_THERMAL
            except:
                pass

        return STATUS_OK

    def wait_if_paused(self):
        """Main control loop. Blocks the pipeline execution if a pause condition is met."""
        while True:
            hw_status = self._check_hardware_health()
            
            # Auto-Pause logic
            if hw_status != STATUS_OK and not self._is_paused:
                self.trigger_pause(hw_status)
            
            # Auto-Resume logic (Requirement 1: Resume when dropped below 70°C)
            if self._is_paused:
                # If paused by hardware, check if we can resume
                if self._pause_reason in [PAUSED_THERMAL, PAUSED_OVERLOAD]:
                    if hw_status == STATUS_OK:
                        # For thermal, we need it to be below 70C specifically
                        if self._pause_reason == PAUSED_THERMAL:
                            can_resume = False
                            if self._gpu_handle:
                                try:
                                    t = pynvml.nvmlDeviceGetTemperature(self._gpu_handle, pynvml.NVML_TEMPERATURE_GPU)
                                    if t < TEMP_RESUME_C:
                                        can_resume = True
                                except: can_resume = True # Failsafe
                            else: can_resume = True
                            
                            if can_resume:
                                self.trigger_resume()
                        else:
                            # Resume if GPU Load is back to safe levels
                            self.trigger_resume()
            
            # If not blocked, return control to pipeline
            if not self._is_paused:
                return

            # Silent wait in background
            time.sleep(1)
            
            # Watchdog Heartbeat (Keep Dashboard Happy during long hardware waits)
            if self._is_paused:
                # Update every 30s to satisfy the 60s/120s watchdog
                if int(time.time()) % 30 == 0:
                    store.save()

    def close(self):
        if pynvml:
            try:
                pynvml.nvmlShutdown()
            except:
                pass

# Singleton instance for the project
monitor = ResourceMonitor()
