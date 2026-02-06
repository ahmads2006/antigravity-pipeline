# auto_pipeline/

> **Core translation orchestration engine with fault-tolerant execution**

## 📖 Purpose

This folder contains the heart of the translation pipeline - the orchestration layer that manages system startup, translation execution, progress tracking, and failure handling. It coordinates all components to ensure reliable, resumable, and monitored translation processing.

## 🏗️ Architecture

### Core Components

| Component | File | Responsibility |
|-----------|------|----------------|
| **Startup Orchestrator** | `startup_orchestrator.py` | Dependency-ordered system initialization with health checks |
| **Translation Engine** | `run.py` | Main pipeline execution, batch processing, progress management |
| **Monitor** | `monitor.py` | Real-time performance tracking, GPU monitoring, pause/resume |
| **Watchdog** | `watchdog.py` | Stall detection, heartbeat monitoring, auto-abort on hang |
| **Progress Store** | `progress_store.py` | Atomic progress persistence with SafeIO |
| **I/O Safety** | `io_safety.py` | File locking, atomic writes, corruption prevention |
| **Configuration** | `config.py` | Centralized configuration management |

### API Layer (`api/`)

| File | Purpose |
|------|---------|
| `server.py` | FastAPI server providing translation endpoints |
| `lifecycle.py` | API process lifecycle management (start/stop/health) |
| `client.py` | HTTP client for API communication |

### Translation Layer (`translator/`)

| File | Purpose |
|------|---------|
| `engine.py` | GPU-based NLLB-200 translation with batch processing |
| `safety.py` | Placeholder validation, Arabic character ratio checks |
| `external.py` | External API fallback (optional) |

## 🔄 Execution Flow

### 1. Startup Sequence (Orchestrator)

```
Press 'S' in Dashboard
    ↓
Startup Orchestrator Begins
    ↓
Stage 1: File System Validation
    • Check input/output directories exist
    • Verify SafeIO permissions
    • Validate disk space
    ↓
Stage 2: Progress Store Validation
    • Check JSON integrity
    • Validate required fields
    • Verify resume state
    ↓
Stage 3: Monitor Initialization
    • Start GPU monitoring
    • Initialize keyboard controller
    • Verify thread liveness
    ↓
Stage 4: Language Resources Validation
    • Check XML files exist
    • Validate file structure
    • Detect corruption
    ↓
Stage 5: API Server Startup
    • Launch uvicorn process
    • Wait for /health endpoint
    • Verify endpoints responsive
    ↓
Stage 6: Engine Pre-Flight
    • Test imports
    • Verify dependencies
    • Check GPU availability
    ↓
Stage 7: Final Health Check
    • Comprehensive system validation
    • All components healthy
    ↓
System RUNNING ✅
```

### 2. Translation Execution (run.py)

```
Load Progress State
    ↓
Scan XML Files
    ↓
For Each File:
    ↓
    Load XML → Parse Keys
    ↓
    For Each Batch (16 keys):
        ↓
        GPU Translation (NLLB-200)
        ↓
        Placeholder Validation
        ↓
        Update Progress (every 30s)
        ↓
        Check Shutdown Signal
    ↓
    Save Translated XML
    ↓
    Mark File Complete
    ↓
Next File
    ↓
Pipeline Complete ✅
```

### 3. Monitoring & Watchdog

**Monitor** (runs in parallel):
- Tracks throughput (keys/s)
- Monitors GPU temp/usage
- Handles pause/resume commands
- Updates dashboard metrics

**Watchdog** (runs in parallel):
- Checks heartbeat every 10s
- Detects stalls (no progress for 60s)
- Aborts pipeline on timeout
- Logs failure details

## 🛡️ Safety Guarantees

### Atomic Progress Commits

```python
# progress_store.py ensures atomic writes
store.update(
    status="running",
    completed_keys=1000,
    current_file="text_ui.xml"
)
store.save()  # Atomic write via SafeIO
```

**Guarantees**:
- ✅ No partial writes (temp file + atomic rename)
- ✅ No corruption on crash (lock handling)
- ✅ Resume from last commit (30s intervals)

### Stall Detection

```python
# watchdog.py monitors heartbeat
if time_since_last_update > 60:
    abort_pipeline()
    set_error_state()
    log_stall_details()
```

**Guarantees**:
- ✅ No infinite hangs
- ✅ Loud failure reporting
- ✅ Operator alerted immediately

### Fail-Fast Startup

```python
# startup_orchestrator.py validates before starting
if not validate_filesystem():
    return False, "Input directory missing"
if not validate_api_health():
    return False, "API server unhealthy"
# ... all checks must pass
```

**Guarantees**:
- ✅ No partial startups
- ✅ All dependencies validated
- ✅ Clear error messages

## 📝 Important Files

### Runtime State Files

| File | Purpose | Gitignored? |
|------|---------|-------------|
| `pipeline_progress.json` | Current progress state | ✅ Yes |
| `control.json` | Pause/resume commands | ✅ Yes |
| `logs/*.log` | Execution logs | ✅ Yes |
| `cache/*` | Translation cache | ✅ Yes |
| `output/*` | Translated XMLs | ✅ Yes |

### Configuration Files

| File | Purpose | Gitignored? |
|------|---------|-------------|
| `config.py` | Configuration constants | ❌ No |
| `.env` | Environment variables | ✅ Yes |

### Test Files

All `test_*.py` and `verify_*.py` files are test suites. Safe to run independently:

```powershell
python test_startup_orchestrator.py
python test_stall_vulnerabilities.py
python verify_safety.py
```

## 🔧 Configuration

### Key Settings (config.py)

```python
# API Configuration
API_HOST = "127.0.0.1"
API_PORT = 8000

# Model Configuration
MODEL_NAME = "facebook/nllb-200-distilled-600M"
BATCH_SIZE = 16
MAX_LENGTH = 128

# Safety Thresholds
BATCH_WATCHDOG_TIMEOUT = 300  # 5 min max per batch
MANDATORY_COMMIT_INTERVAL = 30  # Progress commits every 30s
```

### Environment Variables (.env)

See `.env.example` for template. Override `config.py` values as needed.

## ⚠️ What NOT to Modify

**DO NOT manually edit**:
- `pipeline_progress.json` - Managed by progress_store.py
- `control.json` - Managed by monitor.py
- `logs/*` - Auto-generated
- `cache/*` - Auto-managed
- `output/*` - Generated by engine

**Safe to modify**:
- `config.py` - Configuration constants
- `.env` - Environment overrides
- Test files - For debugging

## 🧪 Testing

```powershell
# Startup validation
python test_startup_orchestrator.py

# Stall detection
python test_stall_vulnerabilities.py

# Safety logic
python test_safety_logic.py

# I/O safety
python verify_safety_io.py
```

## 🔗 Integration with Other Components

### Dashboard Integration

Dashboard (`autopipeline/dashboard.py`) calls:
- `startup_orchestrator.start_system()` - On 'S' key press
- `startup_orchestrator.resume_previous_session()` - On 'Y' key press
- `startup_orchestrator.reset_and_start_fresh()` - On 'N' key press

### API Integration

Engine (`run.py`) communicates with API server:
- `POST /translate` - Batch translation requests
- `GET /health` - Health checks

## 📊 Monitoring

**Progress Tracking**:
```json
{
  "status": "running",
  "total_keys": 1000000,
  "completed_keys": 250000,
  "current_file": "text_ui_dialog.xml",
  "last_update": "2026-02-07 01:30:00"
}
```

**Dashboard Reads**: `pipeline_progress.json` every 1 second

**Engine Writes**: Every 30 seconds (or on file completion)

## 🚨 Troubleshooting

### Pipeline Won't Start

1. Check dashboard preflight logs
2. Run `python test_startup_orchestrator.py`
3. Verify `config.py` settings
4. Check GPU availability

### Pipeline Stalls

1. Check `logs/` for error messages
2. Verify GPU not overheating
3. Check disk space
4. Review `pipeline_progress.json` for last update time

### API Server Issues

1. Check if port 8000 is available
2. Verify uvicorn installed: `pip install uvicorn`
3. Test manually: `python api/server.py`

---

**For dashboard documentation, see**: [../autopipeline/README.md](../autopipeline/README.md)
