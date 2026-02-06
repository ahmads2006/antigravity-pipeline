# KCD2 Arabic Translation Pipeline

> **Enterprise-grade translation orchestration system with zero-tolerance for silent failures**

[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Status: Production](https://img.shields.io/badge/status-production-green.svg)]()

## 📖 Overview

A high-performance, fault-tolerant pipeline for translating **Kingdom Come: Deliverance II (KCD2)** game content to Arabic. Designed to handle massive XML datasets (1M+ translation keys) with comprehensive safety guarantees, real-time monitoring, and automatic recovery from failures.

### Key Features

- **🎛️ Interactive Dashboard**: Terminal-based UI with live progress, health monitoring, and single-key controls
- **🚀 One-Key Startup**: Automated dependency-ordered initialization with comprehensive health checks
- **🔍 Watchdog System**: Continuous monitoring with stall detection and automatic failure reporting
- **💾 Resume Capability**: Crash-resistant progress tracking with atomic state persistence
- **🛡️ Safety-First Design**: No silent failures - system fails loudly and safely
- **⚡ GPU Acceleration**: NVIDIA GPU-based translation with 16-batch processing
- **📊 Real-Time Metrics**: Live throughput (keys/s), ETA, hardware stats, and quality monitoring

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      OPERATOR DASHBOARD                          │
│  (autopipeline/dashboard.py - Rich TUI, Single-Key Controls)   │
└────────────┬────────────────────────────────────────────────────┘
             │ Press 'S' to Start
             ▼
┌─────────────────────────────────────────────────────────────────┐
│                   STARTUP ORCHESTRATOR                           │
│      (auto_pipeline/startup_orchestrator.py)                    │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │ Stage 1: File System Validation (SafeIO, Permissions)   │  │
│  │ Stage 2: Progress Store Integrity Check                 │  │
│  │ Stage 3: Monitor & Watchdog Initialization              │  │
│  │ Stage 4: Language Resources Validation                  │  │
│  │ Stage 5: API Server Startup (uvicorn)                   │  │
│  │ Stage 6: Engine Pre-Flight Checks                       │  │
│  │ Stage 7: Final Health Verification                      │  │
│  └──────────────────────────────────────────────────────────┘  │
└────────────┬────────────────────────────────────────────────────┘
             │ All Checks Passed
             ▼
┌─────────────────────────────────────────────────────────────────┐
│                      TRANSLATION ENGINE                          │
│              (auto_pipeline/run.py + translator/)               │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │ • Batch Processing (16 keys/batch)                      │  │
│  │ • GPU Inference (NLLB-200-600M)                         │  │
│  │ • Placeholder Safety Validation                         │  │
│  │ • Progress Commits Every 30s                            │  │
│  └──────────────────────────────────────────────────────────┘  │
└────────────┬────────────────────────────────────────────────────┘
             │
             ├──────────────┐
             ▼              ▼
┌────────────────────┐  ┌──────────────────────┐
│   MONITOR          │  │   WATCHDOG           │
│  (monitor.py)      │  │  (watchdog.py)       │
│                    │  │                      │
│ • GPU Temp/Usage   │  │ • Stall Detection    │
│ • Throughput       │  │ • Heartbeat Monitor  │
│ • Pause/Resume     │  │ • Auto-Abort on Hang │
└────────────────────┘  └──────────────────────┘
             │              │
             ▼              ▼
┌─────────────────────────────────────────────────────────────────┐
│                     PROGRESS STORE                               │
│           (auto_pipeline/pipeline_progress.json)                │
│  • Atomic Writes (SafeIO)                                       │
│  • Current File, Keys Completed, Status, Errors                 │
│  • Resume State Persistence                                     │
└─────────────────────────────────────────────────────────────────┘
```

## 🚀 Quick Start

### Prerequisites

- **OS**: Windows 10/11
- **Python**: 3.8+ (64-bit)
- **GPU**: NVIDIA GPU with 8GB+ VRAM (recommended)
- **Disk**: ~5GB for models and cache

### Installation

```powershell
# 1. Clone repository
git clone https://github.com/yourusername/kcd2-arabic-translation.git
cd kcd2-arabic-translation

# 2. Create virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r auto_pipeline/requirements.txt
pip install -r hybrid_api/requirements.txt

# 4. Configure environment (optional)
cp .env.example .env
# Edit .env with your settings
```

### Running the Pipeline

**Option 1: Interactive Dashboard (Recommended)**

```powershell
cd autopipeline
python dashboard.py
```

Then press:
- **S** - Start pipeline with health checks
- **Y** - Resume previous session
- **N** - Start fresh
- **H** - Run health diagnostics
- **P** - Pause pipeline
- **R** - Resume pipeline
- **Q** - Quit

**Option 2: Direct Execution**

```powershell
cd auto_pipeline
python run.py --fresh      # Start fresh
python run.py --resume     # Resume previous session
```

## 📁 Project Structure

```
kcd2-arabic-translation/
├── auto_pipeline/              # Core orchestration and translation engine
│   ├── startup_orchestrator.py # Dependency-ordered system initialization
│   ├── run.py                  # Main translation pipeline
│   ├── monitor.py              # Real-time performance monitoring
│   ├── watchdog.py             # Stall detection and failure handling
│   ├── progress_store.py       # Atomic progress persistence
│   ├── io_safety.py            # Safe file I/O with lock handling
│   ├── config.py               # Configuration management
│   ├── api/                    # FastAPI server for translation endpoints
│   │   ├── server.py           # API server implementation
│   │   ├── lifecycle.py        # Process lifecycle management
│   │   └── client.py           # API client
│   └── translator/             # Translation engine
│       ├── engine.py           # GPU-based NLLB translation
│       ├── safety.py           # Placeholder validation
│       └── external.py         # External API fallback
│
├── autopipeline/               # Operator dashboard
│   └── dashboard.py            # Rich-based terminal UI
│
├── hybrid_api/                 # Legacy translation API (deprecated)
│   └── ...                     # Kept for backward compatibility
│
├── tests/                      # Comprehensive test suite
│   ├── test_startup_orchestrator.py
│   ├── test_stall_vulnerabilities.py
│   └── ...
│
├── .env.example                # Environment configuration template
├── .gitignore                  # Git ignore rules
└── README.md                   # This file
```

See individual folder READMEs for detailed documentation:
- [auto_pipeline/README.md](auto_pipeline/README.md) - Core engine documentation
- [autopipeline/README.md](autopipeline/README.md) - Dashboard documentation
- [hybrid_api/README.md](hybrid_api/README.md) - Legacy API documentation

## 🛡️ Safety & Reliability Philosophy

This system is designed with **zero tolerance for silent failures**. Every component follows strict safety contracts:

### Fail-Fast Guarantees

1. **Startup Validation**: System refuses to start if any component is unhealthy
2. **Stall Detection**: Watchdog aborts pipeline if no progress for 60 seconds
3. **Loud Failures**: All errors logged, displayed in UI, and persisted to progress store
4. **Atomic State**: Progress commits are atomic - no partial writes
5. **Health Monitoring**: Continuous validation of GPU temp, memory, thread liveness

### What Happens on Failure?

| Failure Type | System Response |
|-------------|-----------------|
| **GPU Overheating** | Auto-pause, alert in dashboard, resume when cooled |
| **Stalled Processing** | Watchdog aborts after 60s, sets ERROR state, logs details |
| **API Server Crash** | Startup orchestrator detects, refuses to start engine |
| **Corrupted Progress File** | Validation fails at startup, clear error message |
| **Out of Memory** | Engine catches exception, saves progress, exits cleanly |

**No silent failures. No partial states. No data loss.**

## 📊 Monitoring & Observability

### Dashboard Metrics

- **Progress**: Current file, keys completed/remaining, % complete
- **Performance**: Throughput (keys/s), ETA, 60s rolling average
- **Hardware**: GPU temp/usage, CPU usage, VRAM consumption
- **Health**: System state (IDLE/RUNNING/PAUSED/ERROR), component liveness
- **Quality**: Translation quality score, identity leak detection

### Log Files

- `auto_pipeline/logs/` - Engine logs with timestamps
- `auto_pipeline/pipeline_progress.json` - Real-time progress state
- `session_report_*.json` - Session summaries (exported via 'E' key)

## 🔧 Configuration

### Environment Variables

Create `.env` file (see `.env.example`):

```bash
# API Configuration
API_HOST=127.0.0.1
API_PORT=8000

# Model Configuration
MODEL_NAME=facebook/nllb-200-distilled-600M
BATCH_SIZE=16
MAX_LENGTH=128

# Safety Thresholds
GPU_TEMP_THRESHOLD=82
STALL_TIMEOUT=60
```

### Runtime Configuration

Edit `auto_pipeline/config.py` for:
- Batch sizes
- Timeout thresholds
- Validation patterns
- API endpoints

## 🧪 Testing

```powershell
# Run all tests
cd auto_pipeline
python -m pytest

# Specific test suites
python test_startup_orchestrator.py    # Startup validation
python test_stall_vulnerabilities.py   # Stall detection
python test_safety_logic.py            # Safety guarantees
```

## 📈 Performance

**Typical Throughput** (NVIDIA RTX 3080):
- **Small files** (<10K keys): ~50-80 keys/s
- **Large files** (>100K keys): ~30-50 keys/s
- **Total dataset** (1M+ keys): ~8-12 hours

**Bottlenecks**:
- GPU inference time (dominant factor)
- XML parsing/serialization
- Disk I/O for progress commits

## ⚠️ Known Limitations

- **Windows Only**: Tested on Windows 10/11 (Linux/Mac untested)
- **NVIDIA GPU Required**: CPU fallback exists but 10x slower
- **Single-Threaded Engine**: Parallel processing planned for v2.0
- **English→Arabic Only**: Other language pairs require model changes

## 🤝 Contributing

Contributions welcome! Please:

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Follow existing code style and safety patterns
4. Add tests for new functionality
5. Ensure all tests pass
6. Submit a pull request

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- **Facebook AI**: NLLB-200 translation model
- **Hugging Face**: Transformers library
- **Rich**: Terminal UI framework
- **FastAPI**: API server framework

## 📞 Contact

For security-related questions:
- **Email**: [hrobahmad9@gmail.com]

**Built with ❤️ for the KCD2 Arabic community**
