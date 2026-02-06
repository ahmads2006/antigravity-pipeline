# hybrid_api/

> **Legacy translation API - Deprecated in favor of auto_pipeline**

## ⚠️ Deprecation Notice

This folder contains the original hybrid translation API implementation. It has been **superseded by the `auto_pipeline/` system** which provides:

- Better orchestration
- Comprehensive health checks
- Stall detection
- Dashboard integration
- Atomic progress tracking

**Recommendation**: Use `auto_pipeline/` for all new work. This folder is kept for backward compatibility only.

## 📖 Purpose

Originally provided a hybrid translation approach:
- **Local GPU inference** using NLLB-200 models (primary)
- **External API fallback** for redundancy (optional)

## 🏗️ Components

| File | Purpose |
|------|---------|
| `run.py` | Legacy pipeline execution |
| `local_model.py` | GPU-based translation |
| `external_api.py` | External API client |
| `hybrid_router.py` | Routing logic between local/external |
| `cache.py` | Translation cache management |
| `resume.py` | Resume state management |
| `type_corrector.py` | Unicode normalization |
| `config.py` | Configuration |

## 🔄 Migration Path

If you're using `hybrid_api/`, migrate to `auto_pipeline/`:

### Old Way (hybrid_api)

```powershell
cd hybrid_api
python run.py
```

### New Way (auto_pipeline)

```powershell
cd autopipeline
python dashboard.py
# Press 'S' to start
```

## 📝 Key Differences

| Feature | hybrid_api | auto_pipeline |
|---------|-----------|---------------|
| **Dashboard** | ❌ No | ✅ Yes (Rich UI) |
| **Health Checks** | ❌ Basic | ✅ Comprehensive |
| **Stall Detection** | ❌ No | ✅ Watchdog |
| **Orchestration** | ❌ Manual | ✅ Automated |
| **Resume Support** | ✅ Yes | ✅ Yes (improved) |
| **Progress Tracking** | ✅ Basic | ✅ Atomic + Real-time |

## 🚨 Known Issues

- No stall detection
- No health validation
- No dashboard integration
- Manual startup only
- Limited error reporting

## 📚 Documentation

For current system documentation, see:
- [Root README](../README.md)
- [auto_pipeline/README.md](../auto_pipeline/README.md)
- [autopipeline/README.md](../autopipeline/README.md)

---

**This folder is maintained for backward compatibility only. Please use `auto_pipeline/` for new work.**
