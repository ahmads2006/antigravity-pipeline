# autopipeline/

> **Interactive operator dashboard with real-time monitoring and single-key controls**

## 📖 Purpose

This folder contains the operator-facing dashboard - a Rich-based terminal UI that provides real-time visibility into pipeline status, hardware health, and system control. It's the primary interface for starting, monitoring, and controlling the translation pipeline.

## 🎛️ The Dashboard

### File

- **`dashboard.py`** - Complete terminal UI implementation using Rich library

### Features

| Feature | Description |
|---------|-------------|
| **Live Progress** | Real-time display of files processed, keys completed, % complete |
| **Hardware Monitoring** | GPU temp/usage, CPU usage, VRAM consumption |
| **Throughput Metrics** | Keys/s, 60-second rolling average, ETA calculation |
| **Health Status** | System state (IDLE/RUNNING/PAUSED/ERROR), component liveness |
| **Quality Preview** | Translation quality score, identity leak detection |
| **Single-Key Controls** | No typing required - press one key to control system |
| **Error Feed** | Recent errors with timestamps and severity |
| **Session Reports** | Export summaries via 'E' key |

## ⌨️ Keyboard Controls

### IDLE State

| Key | Action |
|-----|--------|
| **S** | Start pipeline with enhanced health checks |
| **D** | Start in diagnostic/dry-run mode |
| **H** | Run comprehensive health diagnostics |
| **Q** | Quit dashboard |

### RESUME_PROMPT State

| Key | Action |
|-----|--------|
| **Y** | Resume previous session (spawns `run.py --resume`) |
| **N** | Start fresh (clears progress, spawns `run.py --fresh`) |

### RUNNING State

| Key | Action |
|-----|--------|
| **P** | Pause pipeline |
| **R** | Resume pipeline |
| **T** | Throttle mode (reduce GPU usage) |
| **B** | Boost mode (max performance) |
| **N** | Normal mode (balanced) |
| **H** | Toggle health panel + run diagnostics |
| **E** | Export session report |
| **Q** | Quit (requests shutdown) |

## 🚀 How to Run

```powershell
cd autopipeline
python dashboard.py
```

**Requirements**:
- Python 3.8+
- Rich library: `pip install rich`
- pynput library: `pip install pynput`
- psutil library: `pip install psutil`
- pynvml library: `pip install nvidia-ml-py` (for GPU monitoring)

## 🏗️ Architecture

### Dashboard States

```
IDLE
  ↓ Press 'S'
STARTING (Preflight Checks)
  ↓ Health Checks Pass
RESUME_PROMPT (if previous session exists)
  ↓ Press 'Y' or 'N'
INITIALIZING (Engine Starting)
  ↓ Engine Emits Heartbeat
RUNNING (Pipeline Active)
  ↓ Press 'P'
PAUSED (Pipeline Suspended)
  ↓ Press 'R'
RUNNING
  ↓ Pipeline Completes
FINISHED
```

### Integration with Startup Orchestrator

When you press **S**, the dashboard:

1. Calls `startup_orchestrator.HealthValidators` for each stage:
   - File System Validation
   - Progress Store Validation
   - Monitor Validation
   - Language Resources Validation
   - Engine Ready Check

2. Displays results in real-time:
   ```
   → Validating file system...
   ✅ File System: File system validated
   → Validating progress store...
   ✅ Progress Store: Progress store validated
   ...
   ```

3. If all checks pass:
   - Shows resume prompt (if previous session exists)
   - Or starts engine directly

### Integration with Engine

When you press **Y** or **N**, the dashboard:

1. Calls `startup_orchestrator.resume_previous_session()` or `reset_and_start_fresh()`
2. Orchestrator spawns `run.py` as subprocess with `--resume` or `--fresh` flag
3. Orchestrator updates `pipeline_progress.json` to `status="running"` immediately
4. Dashboard stores subprocess reference in `self.pipeline_thread`
5. Dashboard transitions to INITIALIZING state
6. Dashboard reads `pipeline_progress.json` every 1 second
7. When JSON shows `status="running"`, dashboard transitions to RUNNING state

**Critical**: Dashboard **never exits** when Y/N is pressed. It stays alive and monitors the subprocess.

## 📊 UI Layout

```
┌─────────────────────────────────────────────────────────────────┐
│                         ALERT PANEL                              │
│  🔥 GPU TEMP WARNING! | ⏸ AUTO-PAUSE: GPU_TEMP                  │
└─────────────────────────────────────────────────────────────────┘
┌──────────────────────────────┬──────────────────────────────────┐
│                              │                                  │
│      PIPELINE PROGRESSION    │      SYSTEM HEALTH               │
│                              │                                  │
│  Current File: text_ui.xml   │  🟢 HEALTHY                      │
│  Status: RUNNING             │  CPU: 45°C | 23%                 │
│  Keys Total: 1,000,000       │  GPU: 72°C | 89%                 │
│  Keys Done: 250,000          │  RAM: 4096MB / 8192MB            │
│  Keys Left: 750,000          │                                  │
│  Files: 5 / 20               │  ──────────────────────────      │
│  Avg Speed: 42.3 keys/s      │                                  │
│  Est. ETA: 4:56:23           │      QUALITY PREVIEW             │
│  Keys In File: 12,345        │                                  │
│  Overall: [████████....] 25% │  Overall: 0.94                   │
│                              │  Leaks: 0 | Exp: 2               │
│                              │                                  │
│                              │  ──────────────────────────      │
│                              │                                  │
│                              │      ERROR OBSERVER              │
│                              │                                  │
│                              │  No recent errors.               │
│                              │                                  │
└──────────────────────────────┴──────────────────────────────────┘
┌──────────────────────────────┬──────────────────────────────────┐
│                              │                                  │
│        THROUGHPUT            │      COMMAND BRIDGE              │
│                              │                                  │
│  ▂▃▄▅▆▇█████▇▆▅▄▃▂ 42.1 avg  │  S:Start D:Diag H:Health Q:Quit  │
│  60s Rolling Window          │  Cmd: Ready                      │
│                              │                                  │
└──────────────────────────────┴──────────────────────────────────┘
```

## 🛡️ Safety Features

### No Silent Exits

- Dashboard **never exits** when Y/N is pressed
- All failures set `STATE_ERROR` and display clearly
- Operator must press 'Q' to quit

### Fail-Loud Reporting

- Startup failures shown in preflight logs
- Engine crashes detected and reported
- Stalls highlighted with blinking "STALLED" indicator

### Health Diagnostics

Press **H** to run comprehensive health check:
- File System validation
- Progress Store integrity
- API Server health
- Monitor thread liveness
- Language Resources validation
- Engine readiness

Results displayed in control message bar.

## 📝 Important Files

### Generated Files

| File | Purpose | Gitignored? |
|------|---------|-------------|
| `session_report_*.json` | Exported session summaries | ✅ Yes |
| `DASHBOARD_INTEGRATION.md` | Integration documentation | ❌ No |
| `YN_INTEGRATION_TEST.md` | Testing guide | ❌ No |

### Configuration

Dashboard reads configuration from:
- `auto_pipeline/pipeline_progress.json` - Progress state
- `auto_pipeline/control.json` - Pause/resume commands
- `release/quality_score.json` - Quality metrics (optional)

## 🔧 Customization

### Refresh Rate

```python
# dashboard.py, line 41
REFRESH_RATE = 1.0  # Seconds (default: 1.0)
```

### Stale Threshold

```python
# dashboard.py, line 82
self.stale_threshold = 30  # Seconds (default: 30)
```

### Health Panel Auto-Expand

```python
# dashboard.py, line 493-497
if h_status.startswith("CRITICAL"):
    self.health_expanded = True  # Auto-expand on critical
```

## 🧪 Testing

**Manual Test**:

```powershell
cd autopipeline
python dashboard.py
# Press S → Should show enhanced preflight checks
# Press Y/N → Dashboard should stay open, engine should start
# Press H → Should run health diagnostics
# Press Q → Should exit cleanly
```

**Integration Test**:

See `YN_INTEGRATION_TEST.md` for detailed test scenarios.

## 🔗 Integration Points

### Reads From

- `auto_pipeline/pipeline_progress.json` - Every 1 second
- `auto_pipeline/control.json` - On command write
- `release/quality_score.json` - Every refresh (optional)

### Writes To

- `auto_pipeline/control.json` - On P/R/T/B/N key press
- `session_report_*.json` - On 'E' key press

### Calls

- `auto_pipeline.startup_orchestrator.HealthValidators` - On 'S' key press
- `auto_pipeline.startup_orchestrator.StartupOrchestrator.resume_previous_session()` - On 'Y' key press
- `auto_pipeline.startup_orchestrator.StartupOrchestrator.reset_and_start_fresh()` - On 'N' key press
- `auto_pipeline.monitor.request_shutdown()` - On 'Q' key press

## 🚨 Troubleshooting

### Dashboard Won't Start

```
Error: ModuleNotFoundError: No module named 'rich'
Solution: pip install rich pynput psutil nvidia-ml-py
```

### GPU Stats Show "N/A"

```
Cause: pynvml not installed or NVIDIA drivers missing
Solution: pip install nvidia-ml-py
```

### Keyboard Not Responding

```
Cause: pynput not installed
Solution: pip install pynput
```

### Dashboard Shows "Orchestrator Not Found"

```
Cause: auto_pipeline not in Python path
Solution: Ensure running from autopipeline/ directory
```

## 📚 Related Documentation

- [Root README](../README.md) - Project overview
- [auto_pipeline/README.md](../auto_pipeline/README.md) - Engine documentation
- [DASHBOARD_INTEGRATION.md](DASHBOARD_INTEGRATION.md) - Integration details
- [YN_INTEGRATION_TEST.md](YN_INTEGRATION_TEST.md) - Testing guide

---

**The dashboard is your mission control. Press 'S' and let the system do the rest.** 🚀
