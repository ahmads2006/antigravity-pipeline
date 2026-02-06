import os
import json
import time
import datetime
import threading
import sys
from collections import deque
from pathlib import Path

import psutil
try:
    import pynvml
except ImportError:
    pynvml = None

try:
    from pynput import keyboard
except ImportError:
    keyboard = None

from rich.console import Console
from rich.layout import Layout
from rich.panel import Panel
from rich.progress import Progress, BarColumn, TextColumn
from rich.table import Table
from rich.live import Live
from rich.text import Text
from rich import box

# ==============================================================================
# ⚙️ CONFIGURATION & PATH RESOLUTION
# ==============================================================================
# Robustly find the project root relative to this script's location
SCRIPT_DIR = Path(__file__).parent.resolve()
PROJECT_ROOT = SCRIPT_DIR.parent

# Resolve targets regardless of from where the script is called
PROGRESS_FILE = PROJECT_ROOT / "auto_pipeline" / "pipeline_progress.json"
CONTROL_FILE = PROJECT_ROOT / "auto_pipeline" / "control.json"

REFRESH_RATE = 1.0  # Seconds
WINDOW_SIZE = 60    # Seconds for rolling average

# --- System States ---
STATE_IDLE = "IDLE"
STATE_INITIALIZING = "INITIALIZING"
STATE_STARTING = "STARTING"
STATE_RESUME_PROMPT = "RESUME_PROMPT"
STATE_RUNNING = "RUNNING"
STATE_PAUSED = "PAUSED"
STATE_FINISHED = "FINISHED"
STATE_ERROR = "ERROR"
STATE_SHUTDOWN = "SHUTTING_DOWN"
STATE_DRY_RUN = "DRY_RUN"

console = Console()

class Dashboard:
    def __init__(self):
        self.stats_history = deque(maxlen=WINDOW_SIZE)
        self.last_completed_keys = 0
        self.last_update_time = time.time()
        self.gpu_handle = None
        self._init_gpu()
        
        # System State
        self.state = STATE_IDLE
        self.pipeline_thread = None
        self.preflight_logs = []
        
        # UI State
        self.pipeline_data = {}
        self.control_msg = ""
        self.control_msg_time = 0
        self.running = True
        self.ema_speed = 0.0
        self.alpha = 0.1 # EMA Smoothing factor
        self.alerts = []
        self.session_start = time.time()
        self.peak_throughput = 0.0
        self.is_stale = False
        self.stale_threshold = 30 # Seconds
        self.thread_launch_time = 0
        
        # Adaptive UI State
        self.health_expanded = False
        self.health_auto_triggered = False

        # Keyboard setup
        self.listener = None
        self._start_keyboard_listener()

    def _init_gpu(self):
        if pynvml:
            try:
                pynvml.nvmlInit()
                self.gpu_handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            except Exception:
                self.gpu_handle = None

    def _start_keyboard_listener(self):
        if not keyboard:
            return

        def on_press(key):
            try:
                if hasattr(key, 'char') and key.char:
                    k = key.char.lower()
                    # Instant feedback
                    self.control_msg = f"Cmd: Key received [{k}]"
                    self.control_msg_time = time.time()

                    if k == 's' and self.state == STATE_IDLE:
                        self._trigger_preflight()
                    elif k == 'y' and self.state == STATE_RESUME_PROMPT:
                        # CRITICAL: Do NOT exit dashboard, call orchestrator
                        self._handle_resume_choice(resume=True)
                    elif k == 'n' and self.state == STATE_RESUME_PROMPT:
                        # CRITICAL: Do NOT exit dashboard, call orchestrator
                        self._handle_resume_choice(resume=False)
                    elif k == 'd' and self.state == STATE_IDLE:
                        self._start_pipeline_thread(dry_run=True)
                    elif k == 'p' and self.state == STATE_RUNNING:
                        self.write_control("pause")
                    elif k == 'r' and self.state == STATE_RUNNING:
                        self.write_control("resume")
                    elif k == 't':
                        self.write_control("throttle")
                    elif k == 'b':
                        self.write_control("boost")
                    elif k == 'n':
                        self.write_control("normal")
                    elif k == 'e':
                        self._export_report()
                    elif k == 'h':
                        # Enhanced health check using startup orchestrator
                        self._run_health_check()
                    elif k == 'q':
                        from auto_pipeline.monitor import monitor
                        monitor.request_shutdown()
                        self.state = STATE_SHUTDOWN
                        self.running = False
            except Exception:
                pass

        self.listener = keyboard.Listener(on_press=on_press)
        self.listener.daemon = True
        self.listener.start()

    def read_pipeline_progress(self):
        """Robustly read the JSON file, handling locks and partial writes."""
        if not PROGRESS_FILE.exists():
            return None
        try:
            # Check file size first - if 0, it's being rewritten
            if PROGRESS_FILE.stat().st_size == 0:
                return None
            with open(PROGRESS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError, OSError):
            return None

    def get_hardware_stats(self):
        stats = {
            "cpu_temp": "N/A",
            "cpu_usage": psutil.cpu_percent(),
            "gpu_temp": "N/A",
            "gpu_usage": "N/A",
            "vram_usage": "N/A"
        }
        
        # CPU Temperature
        try:
            temps = psutil.sensors_temperatures()
            if 'coretemp' in temps:
                stats["cpu_temp"] = f"{int(max(t.current for t in temps['coretemp']))}°C"
        except Exception:
            pass

        # GPU Stats
        if self.gpu_handle:
            try:
                temp = pynvml.nvmlDeviceGetTemperature(self.gpu_handle, pynvml.NVML_TEMPERATURE_GPU)
                util = pynvml.nvmlDeviceGetUtilizationRates(self.gpu_handle)
                mem = pynvml.nvmlDeviceGetMemoryInfo(self.gpu_handle)
                
                stats["gpu_temp"] = f"{temp}°C"
                stats["gpu_usage"] = f"{util.gpu}%"
                stats["vram_usage"] = f"{mem.used // 1024 // 1024}MB / {mem.total // 1024 // 1024}MB"
            except Exception:
                pass
        
        # Thread Status (Hardening Check)
        threads = threading.enumerate()
        stats["engine_alive"] = self.pipeline_thread and self.pipeline_thread.is_alive()
        stats["monitor_alive"] = any("watch" in str(t.name).lower() or "ResourceMonitor" in str(t).lower() for t in threads)
        stats["kb_alive"] = self.listener and self.listener.is_alive()
        
        return stats

    def _compute_health(self, hw_stats):
        """Computes system health (🟢 Healthy, 🟡 Degraded, 🔴 Critical)."""
        data = self.pipeline_data
        status = data.get("status", "unknown").lower()
        
        # 1. Critical Failures
        if status == "error": return "CRITICAL", "🔴", "red"
        
        gpu_temp = float(hw_stats.get("gpu_temp", "0").replace("°C", ""))
        if gpu_temp > 82: return "CRITICAL", "🔴", "red"
        
        # 2. Degraded (Warnings)
        reasons = []
        if gpu_temp > 75: reasons.append("TEMP")
        if status == "paused": reasons.append("PAUSED")
        
        avg_speed = sum(self.stats_history) / len(self.stats_history) if self.stats_history else 0
        if avg_speed < self.peak_throughput * 0.4 and self.peak_throughput > 5:
            reasons.append("T-DROP")
            
        if reasons:
            return f"DEGRADED ({'/'.join(reasons)})", "🟡", "yellow"
            
        return "HEALTHY", "🟢", "green"

    def _get_ema_eta(self, remaining_keys):
        """EMA (Exponential Moving Average) for stable ETA."""
        avg_speed = sum(self.stats_history) / len(self.stats_history) if self.stats_history else 0
        if self.ema_speed == 0:
            self.ema_speed = avg_speed
        else:
            self.ema_speed = (self.alpha * avg_speed) + ((1 - self.alpha) * self.ema_speed)
            
        if self.ema_speed > 0.1:
            eta_sec = remaining_keys / self.ema_speed
            return str(datetime.timedelta(seconds=int(eta_sec)))
        return "Calculating..."

    def _get_alerts(self, hw_stats):
        alerts = []
        gpu_temp = float(hw_stats.get("gpu_temp", "0").replace("°C", ""))
        if gpu_temp > 78: alerts.append("🔥 GPU TEMP WARNING!")
        
        data = self.pipeline_data
        if data.get("status") == "paused" and data.get("pause_reason"):
            alerts.append(f"⏸ AUTO-PAUSE: {data.get('pause_reason')}")
            
        # Quality Alert
        q_path = PROJECT_ROOT / "release" / "quality_score.json"
        if q_path.exists():
            try:
                with open(q_path, 'r') as f:
                    q = json.load(f)
                    if q.get("score", 1.0) < 0.8:
                        alerts.append("⚠ QUALITY DEGRADATION DETECTED")
            except: pass
            
        return alerts

    def write_control(self, action):
        """Atomic write of control action."""
        try:
            # Ensure directory exists
            CONTROL_FILE.parent.mkdir(parents=True, exist_ok=True)
            temp_file = CONTROL_FILE.with_suffix(".tmp")
            with open(temp_file, 'w', encoding='utf-8') as f:
                json.dump({"action": action, "timestamp": time.time()}, f)
            os.replace(temp_file, CONTROL_FILE)
            self.control_msg = f"[bold green]SENT: {action.upper()}[/bold green]"
            self.control_msg_time = time.time()
        except Exception as e:
            self.control_msg = f"[bold red]ERR: {str(e)[:15]}[/bold red]"
            self.control_msg_time = time.time()

    def _trigger_preflight(self):
        """Enhanced preflight using startup orchestrator health validators."""
        self.state = STATE_STARTING
        self.preflight_logs = ["[bold cyan]Pre-flight initiated with enhanced validation...[/bold cyan]"]
        
        # Import startup orchestrator
        try:
            sys.path.append(str(PROJECT_ROOT / "auto_pipeline"))
            from startup_orchestrator import HealthValidators
            validators = HealthValidators()
        except ImportError:
            self.preflight_logs.append("[yellow]⚠ Startup orchestrator not found, using basic checks[/yellow]")
            self._trigger_preflight_basic()
            return
        
        # Stage 1: File System Validation
        self.preflight_logs.append("[cyan]→ Validating file system...[/cyan]")
        success, msg = validators.validate_filesystem()
        if not success:
            self.state = STATE_ERROR
            self.preflight_logs.append(f"[red]❌ File System: {msg}[/red]")
            return
        self.preflight_logs.append(f"[green]✅ File System: {msg}[/green]")
        
        # Stage 2: Progress Store Validation
        self.preflight_logs.append("[cyan]→ Validating progress store...[/cyan]")
        success, msg = validators.validate_progress_store()
        if not success:
            self.state = STATE_ERROR
            self.preflight_logs.append(f"[red]❌ Progress Store: {msg}[/red]")
            return
        self.preflight_logs.append(f"[green]✅ Progress Store: {msg}[/green]")
        
        # Stage 3: Monitor Validation
        self.preflight_logs.append("[cyan]→ Validating monitors...[/cyan]")
        success, msg = validators.validate_monitors()
        if not success:
            self.preflight_logs.append(f"[yellow]⚠ Monitors: {msg}[/yellow]")
        else:
            self.preflight_logs.append(f"[green]✅ Monitors: {msg}[/green]")
        
        # Stage 4: Language Resources Validation
        self.preflight_logs.append("[cyan]→ Validating language resources...[/cyan]")
        success, msg = validators.validate_language_resources()
        if not success:
            self.preflight_logs.append(f"[yellow]⚠ Language Resources: {msg}[/yellow]")
        else:
            self.preflight_logs.append(f"[green]✅ Language Resources: {msg}[/green]")
        
        # Stage 5: Engine Ready Check
        self.preflight_logs.append("[cyan]→ Validating engine...[/cyan]")
        success, msg = validators.validate_engine_ready()
        if not success:
            self.state = STATE_ERROR
            self.preflight_logs.append(f"[red]❌ Engine: {msg}[/red]")
            return
        self.preflight_logs.append(f"[green]✅ Engine: {msg}[/green]")
        
        # Hardware detection (original check)
        stats = self.get_hardware_stats()
        if stats["gpu_temp"] == "N/A":
            self.preflight_logs.append("[yellow]⚠ GPU not detected. Using CPU if possible.[/yellow]")
        else:
            self.preflight_logs.append(f"[green]✅ GPU detected: {stats['gpu_temp']}[/green]")
        
        # Resume detection
        if PROGRESS_FILE.exists():
            self.state = STATE_RESUME_PROMPT
            self.preflight_logs.append("[bold yellow]Detected previous session. Resume? [Y/N][/bold yellow]")
        else:
            self.preflight_logs.append("[green]✅ All health checks passed[/green]")
            self._start_pipeline_thread(start_fresh=True)
    
    def _trigger_preflight_basic(self):
        """Fallback to basic preflight if orchestrator not available."""
        self.state = STATE_STARTING
        
        # Hardware detection
        stats = self.get_hardware_stats()
        if stats["gpu_temp"] == "N/A":
            self.preflight_logs.append("[yellow]⚠ GPU not detected. Using CPU if possible.[/yellow]")
        else:
            self.preflight_logs.append(f"[green]✅ GPU detected: {stats['gpu_temp']}[/green]")
            
        # Path detection
        en_dir = PROJECT_ROOT / "input/english"
        if not en_dir.exists():
            self.state = STATE_ERROR
            self.preflight_logs.append("[red]❌ CRITICAL: English inputs missing![/red]")
            return

        # Resume detection
        if PROGRESS_FILE.exists():
            self.state = STATE_RESUME_PROMPT
            self.preflight_logs.append("[bold yellow]Detected previous session. Resume? [Y/N][/bold yellow]")
        else:
            self._start_pipeline_thread(start_fresh=True)

    def _start_pipeline_thread(self, start_fresh=False, dry_run=False):
        self.state = STATE_INITIALIZING if not dry_run else STATE_DRY_RUN
        self.thread_launch_time = time.time()
        self.preflight_logs.append(f"[green]▶ Launching {'DIAGNOSTIC' if dry_run else 'PIPELINE'}...[/green]")
        
        # Fix: Add both the project root and the sub-dir to ensure consistent importing
        sys.path.append(str(PROJECT_ROOT))
        sys.path.append(str(PROJECT_ROOT / "auto_pipeline"))
        try:
            try:
                import run
            except ImportError:
                from auto_pipeline import run
            
            self.pipeline_thread = threading.Thread(target=run.main, args=(start_fresh, dry_run), daemon=True)
            self.pipeline_thread.start()
        except Exception as e:
            self.state = STATE_ERROR
            self.preflight_logs.append(f"[red]❌ Thread Launch Failed: {e}[/red]")

    def _export_report(self):
        """Generates a session summary report."""
        report_file = PROJECT_ROOT / f"session_report_{datetime.datetime.now().strftime('%H%M%S')}.json"
        summary = {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "duration": f"{int(time.time() - self.session_start)}s",
            "keys_completed": self.last_completed_keys,
            "peak_throughput": f"{self.peak_throughput:.1f} keys/s",
            "final_state": self.state
        }
        with open(report_file, 'w') as f:
            json.dump(summary, f, indent=4)
        self.control_msg = f"[bold green]EXPORTED: {report_file.name}[/bold green]"
        self.control_msg_time = time.time()
    
    def _run_health_check(self):
        """Run comprehensive health check using startup orchestrator."""
        # Toggle health panel expansion
        self.health_expanded = not self.health_expanded
        
        # Run health checks in background
        def run_checks():
            try:
                sys.path.append(str(PROJECT_ROOT / "auto_pipeline"))
                from startup_orchestrator import HealthValidators
                validators = HealthValidators()
                
                checks = [
                    ("File System", validators.validate_filesystem),
                    ("Progress Store", validators.validate_progress_store),
                    ("API Server", validators.validate_api_endpoints),
                    ("Monitors", validators.validate_monitors),
                    ("Language Resources", validators.validate_language_resources),
                    ("Engine", validators.validate_engine_ready),
                ]
                
                results = []
                for check_name, validator in checks:
                    try:
                        success, msg = validator()
                        status = "✅" if success else "❌"
                        results.append(f"{status} {check_name}: {msg[:30]}")
                    except Exception as e:
                        results.append(f"❌ {check_name}: {str(e)[:30]}")
                
                # Update control message with results
                self.control_msg = " | ".join(results[:3])  # Show first 3
                self.control_msg_time = time.time()
                
            except ImportError:
                self.control_msg = "[yellow]Health check: Orchestrator not found[/yellow]"
                self.control_msg_time = time.time()
        
        threading.Thread(target=run_checks, daemon=True).start()
    
    def _handle_resume_choice(self, resume: bool):
        """
        Handle Y/N choice for resume prompt.
        CRITICAL: This method must NOT exit the dashboard.
        
        Args:
            resume: True for Y (resume), False for N (start fresh)
        """
        try:
            # Import startup orchestrator
            sys.path.append(str(PROJECT_ROOT / "auto_pipeline"))
            from startup_orchestrator import StartupOrchestrator
            
            orchestrator = StartupOrchestrator()
            
            # Update UI state
            self.state = STATE_INITIALIZING
            self.thread_launch_time = time.time()
            
            if resume:
                self.preflight_logs.append("[green]▶ Resuming previous session...[/green]")
                success, proc = orchestrator.resume_previous_session()
            else:
                self.preflight_logs.append("[green]▶ Starting fresh session...[/green]")
                success, proc = orchestrator.reset_and_start_fresh()
            
            if not success or proc is None:
                self.state = STATE_ERROR
                self.preflight_logs.append("[bold red]❌ Failed to start engine[/bold red]")
                return
            
            # Store process reference
            self.pipeline_thread = proc  # Store Popen object
            self.preflight_logs.append("[green]✅ Engine launched successfully[/green]")
            
            # State will transition to RUNNING when pipeline_progress.json updates
            
        except Exception as e:
            self.state = STATE_ERROR
            self.preflight_logs.append(f"[bold red]❌ Startup failed: {e}[/bold red]")

    def update_metrics(self, current_completed):
        now = time.time()
        dt = now - self.last_update_time
        if dt > 0:
            diff = max(0, current_completed - self.last_completed_keys)
            speed = diff / dt
            self.stats_history.append(speed)
            if speed > self.peak_throughput: self.peak_throughput = speed
        
        self.last_completed_keys = current_completed
        self.last_update_time = now

    def generate_speed_graph(self):
        if not self.stats_history:
            return "Gathering data..."
        
        max_val = max(self.stats_history) if self.stats_history else 1
        if max_val == 0: max_val = 1
        
        chars = " ▂▃▄▅▆▇█"
        graph = ""
        points = list(self.stats_history)
        # Pad to 40 points for visual consistency
        if len(points) < 40:
            points = [0.0] * (40 - len(points)) + points
            
        for val in points[-40:]:
            idx = int((val / max_val) * (len(chars) - 1))
            graph += chars[idx]
        
        avg = sum(self.stats_history) / len(self.stats_history)
        return f"{graph} [bold]{avg:.1f} keys/s avg[/bold]"

    def make_progress_panel(self):

        if self.state == STATE_IDLE:
            return Panel(
                "\n[bold green]SYSTEM READY[/bold green]\nPress [bold cyan]S[/bold cyan] to start the translation pipeline.\n",
                title="[bold]Operator Command[/bold]",
                border_style="green",
                box=box.ROUNDED
            )

        if self.state in [STATE_STARTING, STATE_RESUME_PROMPT, STATE_INITIALIZING, STATE_DRY_RUN]:
            content = "\n".join(self.preflight_logs)
            title = "[bold yellow]System Initialization[/bold yellow]" if not self.state == STATE_DRY_RUN else "[bold magenta]Diagnostic Dry-Run[/bold magenta]"
            return Panel(content, title=title, border_style="yellow" if not self.state == STATE_DRY_RUN else "magenta")

        data = self.pipeline_data
        if not data:
            return Panel(
                "\n[bold yellow]Waiting for engine data...[/bold yellow]\n", 
                title="[bold blue]Pipeline Progression[/bold blue]", 
                border_style="blue",
                box=box.ROUNDED
            )

        total = data.get("total_keys", 0)
        done = data.get("completed_keys", 0)
        percentage = (done / total * 100) if total > 0 else 0
        remain = data.get("remaining_keys", total - done)
        
        status = data.get("status", "unknown").upper()
        status_color = "green" if status == "RUNNING" else "yellow" if status == "PAUSED" else "red"
        
        table = Table.grid(expand=True)
        table.add_column(style="bold cyan", justify="right", width=15)
        table.add_column(justify="left")
        
        current_file = data.get("current_file")

        if isinstance(current_file, str) and current_file.strip():
            current_file = os.path.basename(current_file)
        else:
            current_file = "Idle / Not started"



        table.add_row("Current File: ", f"[white]{current_file}[/white]")
        table.add_row("Status: ", f"[{status_color}]{status}[/{status_color}]" + (f" ({data.get('pause_reason')})" if data.get('pause_reason') else ""))
        
        # Stall Overlay for Status
        last_upd_str = data.get("last_update", "N/A")
        if last_upd_str != "N/A":
            try:
                lupd = datetime.datetime.strptime(last_upd_str, "%Y-%m-%d %H:%M:%S")
                stall_dt = (datetime.datetime.now() - lupd).total_seconds()
                if stall_dt > self.stale_threshold:
                    table.add_row("Watchdog: ", f"[blink][bold red]STALLED ({int(stall_dt)}s)[/bold red][/blink]")
            except: pass
        table.add_row("Keys Total: ", f"{total:,}")
        table.add_row("Keys Done: ", f"[bold green]{done:,}[/bold green]")
        table.add_row("Keys Left: ", f"[bold red]{remain:,}[/bold red]")
        table.add_row("Files: ", f"{data.get('completed_files', 0)} / {data.get('total_files', 0)}")
        
        # Speed & ETA
        avg_speed = sum(self.stats_history) / len(self.stats_history) if self.stats_history else 0
        eta_str = "Calculating..."
        if avg_speed > 0:
            eta_sec = remain / avg_speed
            eta_str = str(datetime.timedelta(seconds=int(eta_sec)))

        table.add_row("Avg Speed: ", f"{avg_speed:.1f} keys/s")
        table.add_row("Est. ETA: ", f"[bold magenta]{self._get_ema_eta(remain)}[/bold magenta]")
        
        # File Detail
        current_idx = data.get("current_key_idx", 0)
        table.add_row("Keys In File: ", f"{current_idx:,} processed")

        # Progress Bar via Custom Text
        bar_width = 30
        filled = int(percentage / 100 * bar_width)
        bar_text = f"[{'█' * filled}{'.' * (bar_width - filled)}]"
        table.add_row("Overall: ", f"[bold blue]{bar_text}[/bold blue] [bold]{percentage:.2f}%[/bold]")

        # Heartbeat / Stale Check
        last_upd_str = data.get("last_update", "N/A")
        stale_msg = ""
        if last_upd_str != "N/A":
            try:
                lupd = datetime.datetime.strptime(last_upd_str, "%Y-%m-%d %H:%M:%S")
                if (datetime.datetime.now() - lupd).total_seconds() > self.stale_threshold:
                    stale_msg = " [blink][bold red]⚠ STALE DATA[/bold red][/blink]"
            except: pass

        return Panel(
            table,
            title=f"[bold blue]Pipeline Progression[/bold blue]{stale_msg}",
            border_style="red" if stale_msg else "blue",
            box=box.ROUNDED
        )

    def make_error_panel(self):
        errors = self.pipeline_data.get("recent_errors", [])
        if not errors:
            return Panel("[dim]No recent errors.[/dim]", title="[bold yellow]Error Feed[/bold yellow]", border_style="yellow")
        
        table = Table.grid(expand=True)
        for err in errors[:3]: # Show top 3
            style = "red" if err.get("fatal") else "yellow"
            table.add_row(f"[{err['timestamp']}] [{err['type']}] {err['message'][:40]}...")
            table.add_row(f"   [dim]File: {err['file']}[/dim]")
            
        return Panel(table, title="[bold red]Error Observer[/bold red]", border_style="red", box=box.ROUNDED)

    def make_quality_panel(self):
        q_path = PROJECT_ROOT / "release" / "quality_score.json"
        content = "[dim]Quality data unavailable.[/dim]"
        if q_path.exists():
            try:
                with open(q_path, 'r') as f:
                    q = json.load(f)
                    score = q.get("score", 0.0)
                    color = "green" if score > 0.9 else "yellow" if score > 0.7 else "red"
                    content = (
                        f"Overall: [{color}]{score:.2f}[/{color}]\n"
                        f"Leaks: {q.get('identity_leaks', 0)} | Exp: {q.get('expansion_warnings', 0)}"
                    )
            except: pass
        return Panel(content, title="[bold green]Quality Preview[/bold green]", border_style="green", box=box.ROUNDED)

    def make_hardware_panel(self):
        stats = self.get_hardware_stats()
        h_status, icon, h_color = self._compute_health(stats)
        
        # Auto-expand logic based on health severity
        if h_status.startswith("CRITICAL"):
            self.health_expanded = True
        elif h_status.startswith("DEGRADED") and not self.health_auto_triggered:
            self.health_expanded = True
            self.health_auto_triggered = True

        if not self.health_expanded:
            # COLLAPSED MODE
            content = (
                f"[{h_color}]{icon} {h_status}[/{h_color}]\n"
                f"[dim]CPU:[/dim] {stats['cpu_temp']} | {stats['cpu_usage']}%\n"
                f"[dim]GPU:[/dim] {stats['gpu_temp']} | {stats['gpu_usage']}\n"
                f"[dim]RAM:[/dim] {stats['vram_usage'].split(' / ')[0]} MB"
            )
            return Panel(
                Text.from_markup(content),
                title="[bold red]Health[/bold red]",
                subtitle="[dim]\[H] Expand[/dim]",
                border_style="red" if h_color != "green" else "blue",
                box=box.ROUNDED
            )

        # EXPANDED MODE
        table = Table(box=box.SIMPLE, expand=True)
        table.add_column("Sensor", style="cyan")
        table.add_column("Value", style="white", justify="right")
        
        table.add_row("Health", f"[{h_color}]{icon} {self.state} ({h_status})[/{h_color}]")
        table.add_row("CPU Temp", stats["cpu_temp"])
        table.add_row("CPU Load", f"{stats['cpu_usage']}%")
        table.add_row("GPU Temp", stats["gpu_temp"])
        table.add_row("GPU Load", stats["gpu_usage"])
        table.add_row("VRAM", stats["vram_usage"])
        
        table.add_section()
        table.add_row("Threads", "[bold blue]Health Diagnostics[/bold blue]")
        table.add_row("Engine", "[green]ALIVE[/green]" if stats["engine_alive"] else "[red]STOPPED[/red]")
        table.add_row("Monitor", "[green]ALIVE[/green]" if stats["monitor_alive"] else "[red]DEAD[/red]")
        table.add_row("Keyboard", "[green]ALIVE[/green]" if stats["kb_alive"] else "[red]DEAD[/red]")
        
        return Panel(
            table, 
            title="[bold red]System Center[/bold red]", 
            subtitle="[dim]\[H] Collapse[/dim]",
            border_style="red", 
            box=box.ROUNDED
        )

    def make_performance_panel(self):
        graph = self.generate_speed_graph()
        return Panel(
            Text.from_markup(f"\n  {graph}\n"),
            title="[bold magenta]Throughput[/bold magenta]",
            border_style="magenta",
            subtitle="60s Rolling Window",
            box=box.ROUNDED
        )

    def make_control_panel(self):

        if time.time() - self.control_msg_time > 3:
            self.control_msg = ""
            
        if self.state == STATE_IDLE:
            ctrls = "[bold cyan]S[/bold cyan]:Start [bold cyan]D[/bold cyan]:Diag [bold cyan]H[/bold cyan]:Health [bold cyan]Q[/bold cyan]:Quit"
        elif self.state == STATE_RESUME_PROMPT:
            ctrls = "[bold yellow]Y[/bold yellow]:Resume [bold yellow]N[/bold yellow]:Start Fresh"
        else:
            ctrls = "[bold cyan]P[/bold cyan]:Pause [bold cyan]R[/bold cyan]:Res [bold cyan]T[/bold cyan]:Thr [bold cyan]B[/bold cyan]:Bst [bold cyan]H[/bold cyan]:Health [bold cyan]E[/bold cyan]:Exp [bold cyan]Q[/bold cyan]:Qt"
            
        content = (
            f"{ctrls}\n"
            f"Cmd: {self.control_msg if self.control_msg else '[dim]Ready[/dim]'}"
        )
        return Panel(content, title="[bold white]Command Bridge[/bold white]", border_style="white", box=box.ROUNDED)

    def make_alert_panel(self):
        stats = self.get_hardware_stats()
        alerts = self._get_alerts(stats)
        if not alerts:
            return Panel("[dim]No active system alerts.[/dim]", border_style="blue", box=box.ROUNDED)
        
        text = " | ".join(alerts)
        return Panel(f"[bold yellow]{text}[/bold yellow]", border_style="yellow", box=box.ROUNDED)

    def run(self):
        layout = Layout()
        layout.split(
            Layout(name="header", size=3),
            Layout(name="main", ratio=1),
            Layout(name="footer", size=5)
        )
        layout["main"].split_row(
            Layout(name="left", ratio=2),
            Layout(name="right", ratio=1)
        )
        
        title_text = Text(f"OPERATOR CONSOLE v2.0 - KCD2 TRANSLATION PIPELINE", justify="center", style="bold white on blue")
        layout["header"].update(Panel(title_text, box=box.DOUBLE, border_style="bright_blue"))
        
        with Live(layout, refresh_per_second=4, screen=True) as live:
            while self.running:
                # 1. Update Data & State Transitions
                if self.state in [STATE_RUNNING, STATE_PAUSED, STATE_INITIALIZING, STATE_DRY_RUN]:
                    new_data = self.read_pipeline_progress()
                    if new_data:
                        self.pipeline_data = new_data
                        self.update_metrics(new_data.get("completed_keys", 0))
                        
                        # Boot Contract Check: If we see data, transition from INITIALIZING to actual state
                        mon_status = new_data.get("status", "").lower()
                        if mon_status == "running": self.state = STATE_RUNNING
                        elif mon_status == "paused": self.state = STATE_PAUSED
                        elif mon_status == "error": self.state = STATE_ERROR
                        elif mon_status == "dry-run": self.state = STATE_DRY_RUN
                    
                    # Watchdog Enforcement: Check for stalls even if file is readable
                    if self.state in [STATE_RUNNING, STATE_INITIALIZING, STATE_DRY_RUN]:
                        # 1. Boot Timeout (No heartbeat at all)
                        if not new_data and (time.time() - self.thread_launch_time) > 15:
                             self.state = STATE_ERROR
                             self.preflight_logs.append("[bold red]❌ BOOT FAILURE: Engine failed to emit heartbeat within 15s.[/bold red]")
                             self.preflight_logs.append("[dim]The filesystem scan or API init is blocking the engine boot.[/dim]")
                        
                        # 2. Stall Timeout (Heartbeat is stale)
                        last_upd_str = self.pipeline_data.get("last_update", "N/A")
                        if last_upd_str != "N/A":
                            try:
                                lupd = datetime.datetime.strptime(last_upd_str, "%Y-%m-%d %H:%M:%S")
                                stall_dt = (datetime.datetime.now() - lupd).total_seconds()
                                if stall_dt > self.stale_threshold * 2: # Fail if twice the 'stale' threshold
                                    self.state = STATE_ERROR
                                    msg = f"ENGINE STALL DETECTED: No progress for {int(stall_dt)}s."
                                    self.preflight_logs.append(f"[bold red]❌ {msg}[/bold red]")
                                    self.preflight_logs.append("[dim]The engine stopped communicating. Forcing fail-fast state.[/dim]")
                                    
                                    # Write error to store to stop the thread if it's still alive
                                    from auto_pipeline.progress_store import store
                                    store.update(status="error")
                                    store.record_error(msg, error_type="STALL_WATCHDOG", fatal=True)
                            except Exception:
                                pass

                # Detect thread completion or crash
                if self.pipeline_thread:
                    # Handle both threading.Thread and subprocess.Popen
                    if hasattr(self.pipeline_thread, 'is_alive'):
                        # It's a Thread object
                        is_alive = self.pipeline_thread.is_alive()
                    elif hasattr(self.pipeline_thread, 'poll'):
                        # It's a Popen object
                        is_alive = self.pipeline_thread.poll() is None
                    else:
                        is_alive = False
                    
                    if not is_alive:
                        if self.state == STATE_RUNNING:
                            # Thread died but we didn't finish normally
                            if not PROGRESS_FILE.exists():
                                self.state = STATE_FINISHED
                            else:
                                self.state = STATE_ERROR
                                self.preflight_logs.append("[bold red]❌ ENGINE CRASHED: Thread terminated unexpectedly.[/bold red]")
                        elif self.state == STATE_SHUTDOWN:
                            pass # Normal exit
                
                # 2. Update Layout
                layout["header"].update(self.make_alert_panel())
                layout["left"].update(self.make_progress_panel())
                layout["right"].split(
                    self.make_hardware_panel(),
                    self.make_quality_panel(),
                    self.make_error_panel()
                )
                layout["footer"].split_row(
                    Layout(self.make_performance_panel()),
                    Layout(self.make_control_panel())
                )
                
                time.sleep(REFRESH_RATE)

if __name__ == "__main__":
    db = Dashboard()
    try:
        db.run()
    except KeyboardInterrupt:
        pass
    finally:
        if db.listener:
            db.listener.stop()
