import os
import re
import json
import unicodedata
import shutil
import time
import threading
from concurrent.futures import ThreadPoolExecutor
from scripts.execution_utils import Heartbeat, status_scope, silent_import

# Heavy imports with heartbeat
etree = silent_import("lxml.etree", "lxml Library")
from scripts.arabic_fix import fix_arabic_text
from auto_pipeline.io_safety import SafeIO

# Config
INPUT_ENGLISH_DIR = "input/english"
OUTPUT_ARABIC_DIR = "output/Arabic"
OUTPUT_FINAL_DIR = "output/Final"
REPORT_FILE = "missing_report.json"
CACHE_FILE = "translation_cache.json"
RESUME_FILE = "resume_state.json"

translator = GoogleTranslator(source='en', target='ar')

FIRST_RUN = not os.path.exists(CACHE_FILE)

# Fast Mode Optimization Config
FAST_MODE = True
LOG_EVERY_N_KEYS = 50
SEPARATOR = " ||| "
SKIP_PREFIXES = ('bff_', 'npc_', 'ai_', 'debug_')
MIN_TEXT_LENGTH = 3
ELLIPSIS = "..."

# Performance & Parallelism Config
MAX_WORKERS = 3
INITIAL_BATCH_SIZE = 10
MAX_BATCH_SIZE = 40
MIN_BATCH_SIZE = 5

class DynamicBatcher:
    def __init__(self):
        self.current_size = INITIAL_BATCH_SIZE
        self.success_streak = 0
        self.latency_history = []
        self.lock = threading.Lock()
        self.total_api_calls = 0
        self.total_keys_translated = 0
        
    def adjust(self, latency, error=False, keys_count=0):
        with self.lock:
            self.total_api_calls += 1
            if keys_count > 0:
                self.total_keys_translated += keys_count
                
            if error:
                self.current_size = max(MIN_BATCH_SIZE, self.current_size // 2)
                self.success_streak = 0
            else:
                self.latency_history.append(latency)
                if len(self.latency_history) > 10: self.latency_history.pop(0)
                
                self.success_streak += 1
                if self.success_streak >= 5: # Increase after 5 successful batches
                    self.current_size = min(MAX_BATCH_SIZE, self.current_size + 2)
                    self.success_streak = 0

    def proactive_scale(self):
        """Proactively scales down workload based on hardware sensors to avoid pauses."""
        try:
            from auto_pipeline.monitor import monitor
            metrics = monitor.get_system_metrics()
            
            with self.lock:
                # 1. Thermal Steering (Safety limit is 80C)
                temp = metrics.get("gpu_temp", 0)
                if temp > 75: # Approach threshold
                    self.current_size = max(MIN_BATCH_SIZE, self.current_size - 5)
                    print(f"🌡️ [Tuning] High TEMP ({temp}C). Scaling down batch size to {self.current_size}")
                elif temp > 70:
                    self.current_size = max(MIN_BATCH_SIZE, self.current_size - 2)

                # 2. VRAM Guard
                vram = metrics.get("vram_free_mb", 1000)
                if vram < 500: # Threshold is 200MB in monitor
                    self.current_size = max(MIN_BATCH_SIZE, self.current_size // 2)
                    print(f"📉 [Tuning] Low VRAM ({vram:.0f}MB). Halving batch size.")
        except:
            pass

batcher = DynamicBatcher()
cache_lock = threading.Lock()

# Homoglyph Map: Non-ASCII lookalikes to ASCII equivalents
HOMOGLYPH_MAP = {
    '\u0430': 'a', # Cyrillic small a
    '\u0410': 'A', # Cyrillic capital A
    '\u0435': 'e', # Cyrillic small e
    '\u0415': 'E', # Cyrillic capital E
    '\u043e': 'o', # Cyrillic small o
    '\u041e': 'O', # Cyrillic capital O
    '\u0440': 'p', # Cyrillic small p
    '\u0420': 'P', # Cyrillic capital P
    '\u0441': 'c', # Cyrillic small c
    '\u0421': 'C', # Cyrillic capital C
    '\u0445': 'x', # Cyrillic small x
    '\u0425': 'X', # Cyrillic capital X
    '\u0443': 'y', # Cyrillic small y
    '\u0423': 'Y', # Cyrillic capital U (looks like Y)
    '\u03bf': 'o', # Greek small omicron
    '\u039f': 'O', # Greek capital omicron
    '\u2013': '-', # En dash
    '\u2014': '-', # Em dash
    '\u2018': "'", # Left single quotation mark
    '\u2019': "'", # Right single quotation mark
    '\u201c': '"', # Left double quotation mark
    '\u201d': '"', # Right double quotation mark
}

# Translation cache to speed up and reduce API calls
_translation_cache = {}

def load_cache():
    global _translation_cache
    if os.path.exists(CACHE_FILE):
        try:
            with SafeIO.safe_open(CACHE_FILE, 'r') as f:
                data = json.load(f)
                # Handle legacy (string values) vs industry-grade (dict values) formats
                for k, v in data.items():
                    if isinstance(v, dict):
                        _translation_cache[k] = v
                    else:
                        # Convert legacy cache
                        _translation_cache[k] = {"text": v, "leverage": 0, "hits": 0, "date": time.strftime("%Y-%m-%d")}
        except:
            _translation_cache = {}

def update_tm(source, translated, is_hit=False):
    """Updates the Translation Memory with leverage tracking."""
    with cache_lock:
        if source not in _translation_cache:
            _translation_cache[source] = {
                "text": translated,
                "leverage": 1,
                "hits": 0,
                "date": time.strftime("%Y-%m-%d")
            }
        else:
            if is_hit:
                _translation_cache[source]["hits"] += 1
                _translation_cache[source]["leverage"] += 1
            else:
                _translation_cache[source]["text"] = translated

def get_tm(source):
    """Retrieves from TM and tracks hit."""
    with cache_lock:
        entry = _translation_cache.get(source)
        if entry:
            update_tm(source, entry["text"], is_hit=True)
            return entry["text"]
    return None

def save_cache():
    try:
        with cache_lock:
            SafeIO.safe_write_atomic(CACHE_FILE, _translation_cache, is_json=True)
    except:
        pass

def normalize_text(text):
    if not text:
        return text
    text = unicodedata.normalize('NFKC', text)
    for char, replacement in HOMOGLYPH_MAP.items():
        text = text.replace(char, replacement)
    return text

def is_arabic_valid(text, english_text):
    """
    Standard validation + Identity Guard (No-op detection).
    """
    if text is None or not str(text).strip():
        return False
    
    text_str = str(text).strip()
    en_text_str = str(english_text).strip() if english_text is not None else ""
    
    # 1. Identity Guard: Detect no-op (Arabic == English)
    if text_str == en_text_str:
        return False
        
    arabic_chars = re.findall(r'[\u0600-\u06FF]', text_str)
    if not arabic_chars:
        return False
        
    # Consistency check: Text must contain significant Arabic content
    ratio = len(arabic_chars) / len(text_str) if len(text_str) > 0 else 0
    if ratio < 0.3:
        return False
        
    return True

def should_skip_key(key, text):
    """
    Apply smart filtering: skip non-user-facing keys or trivial/short texts.
    """
    if not FAST_MODE:
        return False
        
    if not key or not isinstance(key, str):
        return False
        
    lower_key = key.lower()
    if lower_key.startswith(SKIP_PREFIXES):
        return True
        
    if not text or not isinstance(text, str):
        return True
        
    clean_text = text.strip()
    if len(clean_text) < MIN_TEXT_LENGTH:
        # Check if it's potentially meaningful, but usually 1-2 chars aren't
        return True
        
    if clean_text == ELLIPSIS:
        return True
        
    return False

def has_placeholders(text):
    if not text: return False
    placeholder_pattern = r'(\{.*?\})|(%[sdf])|(<.*?>)'
    return bool(re.search(placeholder_pattern, str(text)))

def _translate_single_batch(batch):
    """Worker function for parallel batch translation"""
    start_time = time.time()
    combined = SEPARATOR.join(batch)
    
    try:
        translated_combined = translator.translate(combined)
        latency = time.time() - start_time
        
        if not translated_combined:
            batcher.adjust(latency, error=True, keys_count=len(batch))
            return None
            
        parts = [p.strip() for p in translated_combined.split(SEPARATOR.strip())]
        if len(parts) == len(batch):
            batcher.adjust(latency, keys_count=len(batch))
            return {orig: fix_arabic_text(trans) for orig, trans in zip(batch, parts)}
        else:
            batcher.adjust(latency, error=True, keys_count=len(batch))
            return None
    except Exception:
        batcher.adjust(0, error=True, keys_count=len(batch))
        return None

def translate_batch(texts):
    if not texts: return {}
    results = {}
    
    # 1. Cache handling with lock (TM Hits)
    to_translate = []
    for t in texts:
        cached = get_tm(t)
        if cached:
            results[t] = cached
        else:
            to_translate.append(t)
            
    if not to_translate: return results
    
    # 2. Separate placeholders (always sequential/safe)
    clean_texts = []
    placeholder_texts = []
    for t in to_translate:
        if has_placeholders(t): placeholder_texts.append(t)
        else: clean_texts.append(t)
        
    for t in placeholder_texts:
        results[t] = preserve_placeholders_translate(t)
        
    if not clean_texts: return results
    
    # 3. Parallel Batch Translation for clean texts
    batches = []
    curr_idx = 0
    
    # Adaptive scale-down check before starting the work
    batcher.proactive_scale()
    
    # Dashboard Throttle/Boost respect
    from auto_pipeline.monitor import monitor
    throttle = monitor.get_throttle_factor()
    
    while curr_idx < len(clean_texts):
        # Base size from dynamic batcher * dashboard factor
        size = int(batcher.current_size * throttle)
        size = max(MIN_BATCH_SIZE, min(MAX_BATCH_SIZE, size))
        
        batches.append(clean_texts[curr_idx : curr_idx + size])
        curr_idx += size
        
    hb = Heartbeat(message=f"Translating batch of {len(batches)} groups...", interval=1.5)
    hb.start()
    try:
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            worker_results = list(executor.map(_translate_single_batch, batches))
    finally:
        hb.stop()
        
    # 4. Integrate results and handle fallbacks
    for i, res in enumerate(worker_results):
        batch = batches[i]
        if res:
            for orig, trans in res.items():
                update_tm(orig, trans)
                results[orig] = trans
        else:
            # Fallback for failed batch
            for t in batch:
                results[t] = preserve_placeholders_translate(t)
                
    return results
def preserve_placeholders_translate(text):
    if text is None or not str(text).strip():
        return text
    text_str = str(text)
    
    with cache_lock:
        cached = get_tm(text_str)
        if cached:
            return cached

    placeholder_pattern = r'(\{.*?\})|(%[sdf])|(<.*?>)'
    placeholders = re.findall(placeholder_pattern, text_str)
    placeholders = [p for tup in placeholders for p in tup if p]

    for attempt in range(3):
        try:
            result = translator.translate(text_str)
            if result is None:
                continue
            result_placeholders = re.findall(placeholder_pattern, result)
            result_placeholders = [p for tup in result_placeholders for p in tup if p]
            if len(placeholders) != len(result_placeholders):
                pass 
            fixed_result = fix_arabic_text(result)
            
            # Update TM
            update_tm(text_str, fixed_result)
            
            # Track single API call
            with batcher.lock:
                batcher.total_api_calls += 1
                batcher.total_keys_translated += 1
            return fixed_result
        except Exception:
            time.sleep(1)
            
    return text_str

def save_standardized_xml(root, output_path):
    xml_content = etree.tostring(root, encoding="utf-8", xml_declaration=True, pretty_print=True).decode('utf-8')
    SafeIO.safe_write_atomic(output_path, xml_content)

def get_file_workload(file_name):
    english_file_path = os.path.join(INPUT_ENGLISH_DIR, file_name)
    arabic_file_path = os.path.join(OUTPUT_ARABIC_DIR, file_name)
    if not os.path.exists(english_file_path): return []
    
    # Workload calculation can be slow for many files
    hb = Heartbeat(message=f"Analyzing workload for {file_name}...", interval=1.2)
    hb.start()
    try:
        with SafeIO.safe_open(english_file_path, 'r') as f:
            en_raw = f.read()
        en_root = etree.fromstring(normalize_text(en_raw).encode('utf-8'))
        en_rows = en_root.findall(".//Row")
        
        ar_map = {}
        if os.path.exists(arabic_file_path):
            with SafeIO.safe_open(arabic_file_path, 'r') as f:
                ar_raw = f.read()
            ar_root = etree.fromstring(normalize_text(ar_raw).encode('utf-8'))
            for row in ar_root.findall(".//Row"):
                cells = row.findall("Cell")
                if len(cells) >= 3:
                    ar_map[cells[0].text] = cells[2].text
        
        keys_to_translate = []
        for row in en_rows:
            cells = row.findall("Cell")
            if len(cells) < 2: continue
            key, en_text = cells[0].text, cells[1].text
            
            # Application of smart skip in workload calculation
            if should_skip_key(key, en_text):
                continue
                
            if key in ar_map:
                if not is_arabic_valid(ar_map[key], en_text):
                    keys_to_translate.append(key)
            else:
                keys_to_translate.append(key)
        return keys_to_translate
    except Exception:
        return []
    finally:
        hb.stop()

def process_pipeline(file_name, translated_keys_set=None, global_update_callback=None):
    english_file_path = os.path.join(INPUT_ENGLISH_DIR, file_name)
    arabic_file_path = os.path.join(OUTPUT_ARABIC_DIR, file_name)
    final_file_path = os.path.join(OUTPUT_FINAL_DIR, file_name)
    
    if not os.path.exists(english_file_path): return None

    try:
        with SafeIO.safe_open(english_file_path, 'r') as f:
            en_raw = f.read()
        en_root = etree.fromstring(normalize_text(en_raw).encode('utf-8'))
        en_rows = en_root.findall(".//Row")
        
        ar_map = {}
        if os.path.exists(arabic_file_path):
            try:
                with SafeIO.safe_open(arabic_file_path, 'r') as f:
                    ar_raw = f.read()
                ar_root = etree.fromstring(normalize_text(ar_raw).encode('utf-8'))
                for row in ar_root.findall(".//Row"):
                    cells = row.findall("Cell")
                    if len(cells) >= 3:
                        ar_map[cells[0].text] = cells[2].text
            except: pass

        partial_map = {}
        if os.path.exists(final_file_path):
            try:
                with SafeIO.safe_open(final_file_path, 'r') as f:
                    p_root = etree.fromstring(f.read().encode('utf-8'))
                for row in p_root.findall(".//Row"):
                    cells = row.findall("Cell")
                    if len(cells) >= 3: partial_map[cells[0].text] = cells[2].text
            except: pass

        added, fixed, skipped = [], [], []
        valid_count = 0
        new_ar_root = etree.Element("Table")

        # Collect what needs translation for batching
        batch_queue = []
        key_to_orig = {}

        for row in en_rows:
            cells = row.findall("Cell")
            if len(cells) < 2: continue
            key, en_text = cells[0].text, cells[1].text
            
            # Basic structure for all rows
            new_row = etree.SubElement(new_ar_root, "Row")
            etree.SubElement(new_row, "Cell").text = key
            etree.SubElement(new_row, "Cell").text = en_text
            ar_cell = etree.SubElement(new_row, "Cell") # Placeholder cell for now

            # 1. Check if we should skip
            if should_skip_key(key, en_text):
                ar_cell.text = en_text # Keep English
                skipped.append(key)
                continue

            # 2. Check if already translated (resume or ar_map)
            already_translated = None
            if translated_keys_set is not None and key in translated_keys_set:
                if key in partial_map:
                    already_translated = partial_map[key]
            
            if already_translated is None and key in ar_map:
                if is_arabic_valid(ar_map[key], en_text):
                    already_translated = ar_map[key]

            if already_translated:
                ar_cell.text = already_translated
                valid_count += 1
                continue

            # 3. Add to batch queue
            batch_queue.append((key, en_text, ar_cell))

        # Process Batch Queue
        if batch_queue:
            texts_only = [item[1] for item in batch_queue]
            translation_map = translate_batch(texts_only)
            
            for key, en_text, ar_cell in batch_queue:
                translated = translation_map.get(en_text, en_text)
                ar_cell.text = translated
                
                if translated == en_text:
                    skipped.append(key)
                else:
                    if key in ar_map: fixed.append(key)
                    else: added.append(key)
                    if translated_keys_set is not None: 
                        translated_keys_set.add(key)
                
                if global_update_callback:
                    global_update_callback(key)

        save_standardized_xml(new_ar_root, final_file_path)
        return {"added": added, "fixed": fixed, "skipped": skipped, "valid": valid_count}
    except Exception as e:
        print(f"Error processing {file_name}: {e}")
        return None

if __name__ == "__main__":
    # If users still run this directly, it will just do a basic loop
    load_cache()
    os.makedirs(OUTPUT_FINAL_DIR, exist_ok=True)
    for file in os.listdir(INPUT_ENGLISH_DIR):
        if file.endswith(".xml") and file != "test_homoglyph.xml":
            print(f"Processing {file}...")
            process_pipeline(file)
            save_cache()
    save_cache()
