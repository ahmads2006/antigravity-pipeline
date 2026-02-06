import sys
from pathlib import Path
import os
import time

PROJECT_ROOT = Path("f:/Games-Mood/BIGG_BROGECT").resolve()
sys.path.append(str(PROJECT_ROOT / "auto_pipeline"))

print("--- [MONITOR DIAG] Testing initialization ---")
try:
    from monitor import monitor
    print("✅ Monitor imported.")
    
    print("--- [MONITOR DIAG] Testing metrics ---")
    metrics = monitor.get_system_metrics()
    print(f"✅ Metrics: {metrics}")
    
    print("--- [MONITOR DIAG] Testing shutdown request ---")
    monitor.request_shutdown()
    print("✅ Shutdown requested.")
    
except Exception as e:
    print(f"❌ Error during monitor diag: {e}")
    sys.exit(1)

print("--- [MONITOR DIAG] PASSED ---")
