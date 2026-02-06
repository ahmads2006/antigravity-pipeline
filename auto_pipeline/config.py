import os

# ==============================================================================
# 📂 PATHS & DIRECTORIES
# ==============================================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(BASE_DIR)

LOGS_DIR = os.path.join(BASE_DIR, "logs")
CACHE_FILE = os.path.join(BASE_DIR, "translation_cache.json")
RESUME_FILE = os.path.join(BASE_DIR, "resume_state.json")

# ==============================================================================
# 🔌 API CONFIG
# ==============================================================================
API_HOST = "127.0.0.1"
API_PORT = 8000
API_URL = f"http://{API_HOST}:{API_PORT}"

# ==============================================================================
# ⚙️ MODEL & HYBRID CONFIG
# ==============================================================================
MODEL_NAME = "facebook/nllb-200-distilled-600M"
BATCH_SIZE = 16
MAX_LENGTH = 128

ENABLE_API_FALLBACK = False  # Master switch for hybrid logic
API_RETRIES = 3
API_TIMEOUT = 10  # Seconds

# ==============================================================================
# 🧩 VALIDATION
# ==============================================================================
ARABIC_REGEX_PATTERN = r"[\u0600-\u06FF]"
PLACEHOLDER_REGEX = r"(\{\d+\}|%[sd]|<[^>]+>)"

def setup_directories():
    os.makedirs(LOGS_DIR, exist_ok=True)

# --- Security Transport Warning ---
if not API_URL.startswith("https"):
    print("!!! [SECURITY WARNING] Using insecure transport (HTTP). Local API data is not encrypted.")

setup_directories()
