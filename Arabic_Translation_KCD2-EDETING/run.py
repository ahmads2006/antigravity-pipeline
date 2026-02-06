import os
import sys
import json
import time
import shutil
from lxml import etree

# Add current dir to path to ensure imports work
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

try:
    from type_corrector import (
        normalize_text, 
        is_arabic_valid, 
        preserve_placeholders_translate, 
        save_standardized_xml,
        get_file_workload,
        process_pipeline,
        INPUT_ENGLISH_DIR,
        OUTPUT_ARABIC_DIR,
        OUTPUT_FINAL_DIR,
        REPORT_FILE,
        RESUME_FILE,
        load_cache,
        save_cache,
        batcher
    )
except ImportError as e:
    print(f"❌ Error importing components: {e}")
    sys.exit(1)

def format_time(seconds):
    if seconds is None or seconds < 0: return "00:00"
    hours = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    if hours > 0:
        return f"{hours:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"

class PerformanceTracker:
    def __init__(self, total_keys):
        self.total_keys = total_keys
        self.processed_keys = 0
        self.start_time = time.time()
        self.history = [] # (timestamp, keys_count)
        self.last_update_time = 0
        self.api_calls = 0
        self.api_saved = 0
        self.eta_stable = False
        self.min_keys_for_stable = 100
        
    def update(self, keys_added):
        self.processed_keys += keys_added
        now = time.time()
        self.history.append((now, self.processed_keys))
        
        # Keep only last 5 minutes of history for rolling average
        while len(self.history) > 1 and now - self.history[0][0] > 300:
            self.history.pop(0)
            
        if self.processed_keys >= self.min_keys_for_stable:
            self.eta_stable = True
            
    def get_throughput(self):
        """Returns keys per minute (rolling average)"""
        if len(self.history) < 2:
            return 0
        
        time_diff = self.history[-1][0] - self.history[0][0]
        keys_diff = self.history[-1][1] - self.history[0][1]
        
        if time_diff <= 0: return 0
        return (keys_diff / time_diff) * 60

    def get_eta(self):
        throughput = self.get_throughput()
        if throughput <= 0: return None
        
        remaining_keys = self.total_keys - self.processed_keys
        return (remaining_keys / (throughput / 60))

    def get_status_line(self, file_info):
        elapsed = time.time() - self.start_time
        throughput = self.get_throughput()
        eta = self.get_eta()
        
        eta_str = format_time(eta) if eta is not None else "--:--"
        if not self.eta_stable:
            eta_str += " (calibrating)"
            
        return f"{file_info} | Keys {self.processed_keys}/{self.total_keys} | {int(throughput)} keys/min | Elapsed: {format_time(elapsed)} | ETA: {eta_str}"

def load_resume_state():
    if os.path.exists(RESUME_FILE):
        try:
            with open(RESUME_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            return None
    return None

def save_resume_state(completed_files, key_progress):
    state = {
        "completed_files": list(completed_files),
        "key_progress": key_progress,
        "timestamp": time.ctime()
    }
    with open(RESUME_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)

def main():
    # Force PowerShell/UTF-8 output
    if sys.stdout.encoding.lower() != 'utf-8':
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

    print("=== Arabic Translation Pipeline Orchestrator ===\n")
    
    if not os.path.exists(INPUT_ENGLISH_DIR):
        print(f"❌ English directory not found: {INPUT_ENGLISH_DIR}")
        return

    # 1. Resume Check
    resume_state = load_resume_state()
    completed_files = set()
    key_progress = {} # file_name -> list of translated keys
    is_resuming = False

    if resume_state:
        # Avoid input blocking if possible, but user asked for prompt
        print(f"Detected previous run from {resume_state.get('timestamp')}.")
        ans = input("Resume previous run? (Y/N): ").strip().lower()
        if ans == 'y':
            is_resuming = True
            completed_files = set(resume_state.get("completed_files", []))
            key_progress = resume_state.get("key_progress", {})
            print("▶️ Resuming from previous state...")
        else:
            print("🔄 Starting fresh run...")

    if not is_resuming:
        if os.path.exists(OUTPUT_FINAL_DIR):
            shutil.rmtree(OUTPUT_FINAL_DIR)
        os.makedirs(OUTPUT_FINAL_DIR, exist_ok=True)
        if os.path.exists(RESUME_FILE):
            os.remove(RESUME_FILE)
    else:
        os.makedirs(OUTPUT_FINAL_DIR, exist_ok=True)

    load_cache()

    # 2. Pre-scan for Global Workload
    xml_files = [f for f in os.listdir(INPUT_ENGLISH_DIR) if f.endswith(".xml") and f != "test_homoglyph.xml"]
    xml_files.sort() # Consistent order
    
    print(f"Scanning {len(xml_files)} files for workload...")
    global_workload = [] 
    total_global_keys = 0
    total_files_to_process = 0
    
    for file in xml_files:
        if file in completed_files: 
            continue
        
        keys = get_file_workload(file)
        if file in key_progress:
            already_done = set(key_progress[file])
            keys = [k for k in keys if k not in already_done]
        
        if keys:
            global_workload.append((file, keys))
            total_global_keys += len(keys)
            total_files_to_process += 1
        else:
            # File might have no work but still needs to be moved to Final if not there
            # But process_pipeline handles that.
            global_workload.append((file, []))
            total_files_to_process += 1

    print(f"Total files to process: {total_files_to_process}")
    print(f"Total keys needing translation: {total_global_keys}\n")

    if total_global_keys == 0 and not is_resuming:
        # Even if 0 keys, we might need to sync XML structure for files that were added
        # But let's assume if 0 keys, it's done or mostly done.
        pass

    # 3. Execution Loop
    tracker = PerformanceTracker(total_global_keys)
    total_skipped = 0
    total_valid = 0
    total_errors = 0
    last_ui_time = 0
    
    report = {}

    for file_index, (file_name, keys_to_translate) in enumerate(global_workload):
        current_file_num = file_index + 1
        file_info = f"File {current_file_num}/{total_files_to_process}"
        
        if file_name not in key_progress:
            key_progress[file_name] = []
            
        def update_progress(key_name):
            nonlocal last_ui_time
            tracker.update(1)
            
            # Save state frequently
            key_progress[file_name].append(key_name)
            
            # Update Live Output max once per second or at the end
            now = time.time()
            if now - last_ui_time >= 1.0 or tracker.processed_keys == total_global_keys:
                last_ui_time = now
                save_resume_state(completed_files, key_progress)
                # Note: save_cache() is now called inside process_pipeline/translate_batch if needed
                
                status = tracker.get_status_line(file_info)
                sys.stdout.write('\r' + " " * 140 + '\r' + status)
                sys.stdout.flush()

        try:
            result = process_pipeline(
                file_name, 
                translated_keys_set=set(key_progress[file_name]),
                global_update_callback=update_progress
            )
            
            if result:
                completed_files.add(file_name)
                save_resume_state(completed_files, key_progress)
                total_skipped += len(result.get("skipped", []))
                total_valid += result.get("valid", 0)
                
                if result.get("added") or result.get("fixed") or result.get("removed"):
                    report[file_name] = result
            
            # Always print newline after file completion to keep the status line at the bottom
            # Actually, the requirement says "update continuously at the bottom".
            # So we only move to next line when file changes? No, let's keep status on one line.
                    
        except Exception as e:
            sys.stdout.write(f"\n❌ Error in {file_name}: {e}\n")
            total_errors += 1
            continue

    # 4. Final Summary
    save_cache()
    if os.path.exists(RESUME_FILE) and len(completed_files) >= total_files_to_process:
        os.remove(RESUME_FILE)

    print("\n\n" + "="*60)
    print("                 FINAL PERFORMANCE SUMMARY")
    print("="*60)
    print(f"Total files processed:    {total_files_to_process}")
    print(f"Total keys translated:   {tracker.processed_keys}")
    print(f"Total skipped keys:     {total_skipped}")
    print(f"Total errors:            {total_errors}")
    print(f"Total already valid:     {total_valid}")
    print(f"Average throughput:      {int(tracker.get_throughput())} keys/min")
    
    # Calculate API Savings
    api_calls = batcher.total_api_calls
    keys_trans = batcher.total_keys_translated
    savings = keys_trans - api_calls
    
    print(f"API calls made:          {api_calls}")
    print(f"API calls saved (batch): {savings}")
    print(f"Total execution time:    {format_time(time.time() - tracker.start_time)}")
    print("="*60)

    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    
    print(f"\n✨ Final Export complete. Files ready in {OUTPUT_FINAL_DIR}")

if __name__ == "__main__":
    main()
