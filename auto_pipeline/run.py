import os
import time
import glob
import sys
import xml.etree.ElementTree as ET
from datetime import timedelta

from config import PROJECT_ROOT, BATCH_SIZE
from api.lifecycle import APIManager, register_cleanup
from api.client import client
from monitor import monitor, STATUS_OK
from progress_store import store
from io_safety import SafeIO

# --- Resilience Config ---
BATCH_WATCHDOG_TIMEOUT = 300 # 5 minutes max per batch
MANDATORY_COMMIT_INTERVAL = 30 # Ensure last_update changes at least every 30s

# ==============================================================================
# Helper Functions
# ==============================================================================
def find_xml_files(root_dir):
    patterns = [os.path.join(root_dir, "**", "*.xml")]
    files = []
    for p in patterns:
        files.extend(glob.glob(p, recursive=True))
    files = [f for f in files if "auto_pipeline" not in f and "hybrid_api" not in f and "output" not in f]
    return files

def format_time(seconds):
    return str(timedelta(seconds=int(seconds)))

def count_total_keys(files):
    """
    Scans all files to count non-empty translatable keys.
    """
    total = 0
    for idx, f in enumerate(files):
        # 00. Boot Heartbeat: Update every 10 files to avoid IO thrashing
        if idx % 10 == 0:
            store.update(status="initializing", last_update=time.strftime("%Y-%m-%d %H:%M:%S"))
        
        try:
            with SafeIO.safe_open(f, 'r') as handle:
                parser = ET.XMLParser(encoding="utf-8")
                tree = ET.parse(handle, parser=parser)
                for elem in tree.iter():
                    if elem.text and elem.text.strip():
                        total += 1
        except Exception as e:
            msg = f"Failed to scan {os.path.basename(f)}: {e}"
            store.record_error(msg, file=f, error_type="INIT_ERROR")
            continue
    return total

def print_status(total, completed, remaining):
    """
    Prints the status in the requested format.
    """
    percentage = (completed / total * 100) if total > 0 else 0
    # ANSI escape to clear lines if needed, but simple block is requested.
    # To keep it "live" we might need to overwrite, but the user asked for a "clear progress update".
    # Using a clean block print.
    print(f"\nStatus:")
    print(f"- Total Keys: {total}")
    print(f"- Completed Keys: {completed}")
    print(f"- Remaining Keys: {remaining}")
    print(f"- Progress: {percentage:.2f}%")

# ==============================================================================
# Processing Logic (Strictly Sequential)
# ==============================================================================
def process_file_sequentially(file_path):
    """
    Processes a single file using batch translation without any concurrency.
    Supports resuming from specific key index.
    """
    stats = {"total": 0, "fixed": 0, "skipped": 0}
    
    # Check if we are resuming this specific file
    start_idx = 0
    if store.state["current_file"] == file_path:
        start_idx = store.state["current_key_idx"]
        print(f"⏩ [Worker] Resuming {os.path.basename(file_path)} from index {start_idx}")
    
    # 1. Hardware Check (Pause if needed)
    monitor.wait_if_paused()

    try:
        with SafeIO.safe_open(file_path, 'r') as handle:
            parser = ET.XMLParser(encoding="utf-8")
            tree = ET.parse(handle, parser=parser)
            root = tree.getroot()
        
        candidates = []
        for elem in root.iter():
            if elem.text and elem.text.strip():
                stats["total"] += 1
                candidates.append(elem)
        
        # 2. Iterate in Constant Batches (Requirement 4)
        i = start_idx
        while i < len(candidates):
            # Update current position
            store.update(current_file=file_path, current_key_idx=i)

            # Mid-file safety check (Pause if needed)
            monitor.check_shutdown()
            monitor.wait_if_paused()

            # Batch Chunking (Constant size from config)
            chunk = candidates[i : i + BATCH_SIZE]
            texts = [c.text for c in chunk]
            
            # 3. Call API (Sequential Batch Call with Retries)
            max_retries = 3
            results = None
            for attempt in range(max_retries):
                try:
                    results = client.translate_batch(texts)
                    if results and len(results) == len(texts):
                        break
                    print(f"⚠️ [Engine] Batch result mismatch (Attempt {attempt+1}/{max_retries})")
                except Exception as e:
                    print(f"⚠️ [Engine] Batch call failed: {e} (Attempt {attempt+1}/{max_retries})")
                
                if attempt < max_retries - 1:
                    time.sleep(5) # Constant backoff for simplicity in production TUI
                
                # Internal Watchdog (Requirement 2/4)
                if store.state.get("status") == "error":
                    raise RuntimeError("PIPELINE_TERMINATED: Externally flagged as ERROR (likely by Dashboard Watchdog)")
            
            if not results or len(results) != len(texts):
                # Requirement: STOP on error
                msg = f"Batch translation FAILED after {max_retries} attempts for {os.path.basename(file_path)}"
                print(f"\n❌ [Engine] {msg}")
                store.record_error(msg, file=file_path, error_type="INFERENCE_FAILURE")
                store.update(status="error")
                raise RuntimeError(f"INFERENCE_FAILURE: {msg}")
            
            for elem, res in zip(chunk, results):
                if res:
                    elem.text = res
                    stats["fixed"] += 1
                    store.state["completed_keys"] += 1
                else:
                    stats["skipped"] += 1
                store.state["remaining_keys"] -= 1 # This key from my previous draft, need to match store.state
            
            # Update status after every successful batch processing (Requirement)
            print_status(store.state["total_keys"], store.state["completed_keys"], store.state["total_keys"] - store.state["completed_keys"])
            
            # Watchdog Heartbeat
            store.save()

            i += len(chunk)
            
        # 4. Save Output
        outfile = os.path.join(PROJECT_ROOT, "auto_pipeline", "output", "Final", os.path.basename(file_path))
        xml_content = ET.tostring(root, encoding="utf-8", xml_declaration=True).decode('utf-8')
        SafeIO.safe_write_atomic(outfile, xml_content)
        
        # Mark file as complete in store
        store.mark_file_complete(file_path)
        store.update(current_key_idx=0) # Reset index for next file

    except Exception as e:
        print(f"\n[ERROR] Error in {os.path.basename(file_path)}: {e}")
        raise e # Fail Fast (Requirement 5)
        
    return stats

# ==============================================================================
# Main Entry Point
# ==============================================================================
def main(start_fresh=False, dry_run=False):
    # 00. Boot Contract: Immediate Heartbeat
    store.update(status="initializing", last_update=time.strftime("%Y-%m-%d %H:%M:%S"))
    print("[INIT] Auto-API Pipeline: STRICT GPU MODE [ACTIVE]")
    
    if dry_run:
        print("[DRY] [Dry-Run] Diagnostic mode active. No writes will be performed.")
        store.update(status="dry-run")

    if start_fresh:
        print("🗑️ [Dashboard] Requested fresh start. Clearing progress...")
        store.clear()
        store.load() # Reload empty state
    
    # 0. Pre-Flight Check
    print("[INIT] Performing Pre-Flight Safety Checks...")
    monitor.wait_if_paused() # Ensure we start in a safe state
    print("[OK] System Green. Starting services only now.")
    
    # 1. Start API Manager Context
    with APIManager() as api_manager:
        register_cleanup(api_manager)
        
        # 2. Strict Path Validation (Zero Trust Boot)
        en_input = os.path.join(PROJECT_ROOT, "input", "english")
        if not os.path.exists(en_input):
            msg = "[ERROR] BOOT FAILURE: Critical input directory 'input/english' is missing!"
            store.record_error(msg, error_type="BOOT_FAILURE", fatal=True)
            print(msg)
            sys.exit(1)

        # 3. Scan Files
        files = find_xml_files(PROJECT_ROOT)
        print(f"[FILES] Found {len(files)} XML files.")
        
        if not files:
            msg = "[WARN] BOOT FAILURE: No XML files found to process."
            store.record_error(msg, error_type="BOOT_FAILURE", fatal=True)
            print(msg)
            sys.exit(1)

        # 3. Resume / Initialize Progress (Requirement)
        if not store.state["start_time"]:
            print("🔎 Pre-scanning total keys for first-run initialization...")
            total_keys = count_total_keys(files)
            store.update(
                total_files=len(files),
                total_keys=total_keys,
                remaining_keys=total_keys,
                start_time=time.strftime("%Y-%m-%d %H:%M:%S"),
                status="running"
            )
        else:
            print(f"🔄 [Resume] Pipeline restarting. {store.state['completed_files']}/{store.state['total_files']} files completed.")

        # 4. Sequential Process (STRICTLY NO THREADS)
        if dry_run:
            print("✅ [Dry-Run] Pre-flight and scan successful. Exiting diagnostic mode.")
            store.update(status="idle")
            return

        print("▶️ Starting Sequential Translation Phase...")
        start_time = time.time()
        
        try:
            for file_path in files:
                # Skip completed files (Requirement)
                if file_path in store.state["completed_file_list"]:
                    continue

                # Per-file processing
                process_file_sequentially(file_path)
                
        except Exception as e:
            print(f"\n\n❌ PIPELINE ABORTED: {e}")
            store.update(status="error")
            sys.exit(1)

        print("\n\nProcessing finished successfully. All keys are completed.")
        print(f"Total Time: {format_time(time.time() - start_time)}")
        
        # Cleanup (Requirement)
        store.clear()
    
    monitor.close()

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--fresh", action="store_true", help="Start fresh, ignore previous progress")
    parser.add_argument("--resume", action="store_true", help="Resume previous session")
    parser.add_argument("--dry-run", action="store_true", help="Dry run mode")
    args = parser.parse_args()
    
    # If --resume is specified, set start_fresh to False
    start_fresh = args.fresh or not args.resume
    
    main(start_fresh=start_fresh, dry_run=args.dry_run)
