import os
import time
import glob
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed

from config import MAX_WORKERS, LOGS_DIR, BASE_DIR
from type_corrector import XMLProcessor
from resume import resume_manager
from local_model import init_model

def find_xml_files(root_dir):
    # Search recursively for XML files
    # adjust path as needed. The user prompt mentioned "Scan all XML files".
    # Assuming they are in a specific Source directory or just root.
    # We'll scan the project root for now.
    patterns = [os.path.join(root_dir, "**", "*.xml")]
    files = []
    for p in patterns:
        files.extend(glob.glob(p, recursive=True))
    
    # Filter out output files to avoid reprocessing
    files = [f for f in files if "output" not in f and "hybrid_api" not in f]
    return files

def format_time(seconds):
    return str(timedelta(seconds=int(seconds)))

def main():
    print("🚀 Starting Hybrid Arabic Translation Pipeline...")
    
    # Pre-load model (Thread Safety)
    init_model()
    
    start_time = time.time()
    
    # 1. Scan Files
    # Assuming user runs this from hybrid_api folder, we might need to go up one level
    # or look in specific data folder. 
    # Let's assume the user runs it from f:\Games-Mood\BIGG_BROGECT\hybrid_api
    # and data is in project root.
    project_root = os.path.dirname(BASE_DIR) 
    all_files = find_xml_files(project_root)
    
    print(f"📂 Found {len(all_files)} XML files.")
    
    # 2. Resume Check
    files_to_process = []
    for f in all_files:
        if not resume_manager.is_file_completed(f):
            files_to_process.append(f)
    
    skipped_count = len(all_files) - len(files_to_process)
    print(f"⏭️ Skipping {skipped_count} already completed files.")
    print(f"📋 Processing {len(files_to_process)} files...")
    
    if not files_to_process:
        print("✅ All files completed! Exiting.")
        return

    # 3. Processing Loop
    total_stats = {"fixed": 0, "skipped": 0, "valid": 0, "total": 0}
    processed_files_count = 0
    
    # We process files in parallel? The prompt said "File 5/120".
    # It also said "Thread-safe access to Cache".
    # "Max workers: 3"
    
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        future_to_file = {executor.submit(run_file_processing, f): f for f in files_to_process}
        
        for future in as_completed(future_to_file):
            file_path = future_to_file[future]
            try:
                stats = future.result()
                
                # Aggregating stats
                for k in total_stats:
                    total_stats[k] += stats.get(k, 0)
                
                processed_files_count += 1
                
                # Progress Update
                elapsed = time.time() - start_time
                avg_speed = total_stats["fixed"] / (elapsed / 60) if elapsed > 0 else 0
                
                # Simple ETA (based on files)
                files_left = len(files_to_process) - processed_files_count
                avg_time_per_file = elapsed / processed_files_count if processed_files_count > 0 else 0
                eta_seconds = files_left * avg_time_per_file
                
                # Live Status Line
                status_line = f"\rFile {processed_files_count}/{len(files_to_process)} | Keys {total_stats['fixed']}/{total_stats['total']} | {int(avg_speed)} keys/min | Elapsed {format_time(elapsed)} | ETA {format_time(eta_seconds)}   "
                print(status_line, end="", flush=True)
                
            except Exception as e:
                print(f"\n❌ Error processing {file_path}: {e}")

    print("\n\n🏁 Pipeline Complete!")
    print(f"Total files: {len(all_files)}")
    print(f"Translated: {total_stats['fixed']}")
    print(f"Skipped: {total_stats['skipped']}")
    print(f"Total time: {format_time(time.time() - start_time)}")
    
    # Cleanup resume if 100% success? 
    # Maybe better to leave it manual or only if really ALL files done.
    if skipped_count + processed_files_count == len(all_files):
         resume_manager.clear()

def run_file_processing(file_path):
    processor = XMLProcessor(file_path)
    processor.load()
    stats = processor.process_file()
    processor.save()
    return stats

if __name__ == "__main__":
    main()
