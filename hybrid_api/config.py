import os
import re

# ==============================================================================
# 🖥️ HARDWARE & PERFORMANCE SETTINGS
# ==============================================================================
MAX_WORKERS = 3  # Hard limit for ThreadPoolExecutor
BATCH_SIZE_START = 8
BATCH_SIZE_MAX = 32  # GPU safe limit for RTX 3050 6GB
BATCH_RETRY_FACTOR = 0.5  # Reduce batch size by half on error

# ==============================================================================
# 📂 PATHS & DIRECTORIES
# ==============================================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE_DIR, "output", "Final")
LOGS_DIR = os.path.join(BASE_DIR, "logs")

CACHE_FILE = os.path.join(BASE_DIR, "translation_cache.json")
RESUME_FILE = os.path.join(BASE_DIR, "resume_state.json")

# ==============================================================================
# 🧩 LOGIC & VALIDATION
# ==============================================================================
MAX_LOCAL_LENGTH = 80  # Max character length for local GPU translation
ARABIC_REGEX_PATTERN = r"[\u0600-\u06FF]"
PLACEHOLDER_REGEX = r"(\{\d+\}|%[sd]|<[^>]+>)"  # {0}, %s, <tag>

# ==============================================================================
# ⚙️ API SETTINGS
# ==============================================================================
API_TIMEOUT = 10  # Seconds
API_RETRIES = 3

def setup_directories():
    """Ensure necessary directories exist."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(LOGS_DIR, exist_ok=True)

setup_directories()
