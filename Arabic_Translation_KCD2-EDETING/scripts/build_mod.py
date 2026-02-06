import os
import sys
import json
import shutil
from lxml import etree
from datetime import datetime

# Add root project dir to path to import helpers from parent directory
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(PROJECT_ROOT)

try:
    from type_corrector import (
        is_arabic_valid,
        should_skip_key,
        INPUT_ENGLISH_DIR,
        OUTPUT_FINAL_DIR
    )
except ImportError:
    # Fallback to defaults if relative import fails during isolated execution
    INPUT_ENGLISH_DIR = "input/english"
    OUTPUT_FINAL_DIR = "output/Final"
    
    # Minimal replicas of validation logic if import fails
    def is_arabic_valid(text, english_text):
        if not text or not str(text).strip(): return False
        if str(text).strip() == str(english_text).strip(): return False
        return any('\u0600' <= c <= '\u06FF' for c in str(text))

    def should_skip_key(key, text):
        if not key or not text: return True
        return False

# Build Constants
RELEASE_DIR = "release"
MOD_PATH = os.path.join(RELEASE_DIR, "Localization", "Arabic")
BUILD_REPORT_FILE = "build_summary.json"

def log(msg, level="INFO"):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{timestamp}] [{level}] {msg}")

def validate_translation_completeness():
    """
    Strictly verifies that all English keys have a corresponding valid Arabic translation,
    unless the key is marked to be skipped.
    """
    log("Starting final validation of translated content...")
    
    # Normalize paths relative to project root for robustness
    abs_en_dir = os.path.join(PROJECT_ROOT, INPUT_ENGLISH_DIR)
    abs_final_dir = os.path.join(PROJECT_ROOT, OUTPUT_FINAL_DIR)

    if not os.path.exists(abs_en_dir):
        log(f"English source directory missing: {abs_en_dir}", "ERROR")
        return False, {}

    if not os.path.exists(abs_final_dir):
        log(f"Translated output directory missing: {abs_final_dir}", "ERROR")
        return False, {}

    english_files = [f for f in os.listdir(abs_en_dir) if f.endswith(".xml") and f != "test_homoglyph.xml"]
    
    stats = {
        "total_files": len(english_files),
        "processed_files": 0,
        "total_keys_scanned": 0,
        "missing_keys": 0,
        "invalid_arabic": 0,
        "skipped_keys": 0,
        "files_report": {}
    }

    for file_name in english_files:
        en_path = os.path.join(abs_en_dir, file_name)
        ar_path = os.path.join(abs_final_dir, file_name)
        
        if not os.path.exists(ar_path):
            log(f"CRITICAL: Missing translated file in Final output: {file_name}", "ERROR")
            return False, stats

        try:
            # Parse English Source
            en_tree = etree.parse(en_path)
            en_rows = en_tree.findall(".//Row")
            
            # Parse Translated Output
            ar_tree = etree.parse(ar_path)
            ar_rows = ar_tree.findall(".//Row")
            
            # Build a map of the translated keys
            ar_map = {}
            for row in ar_rows:
                cells = row.findall("Cell")
                if len(cells) >= 3:
                    ar_map[cells[0].text] = cells[2].text

            file_missing_keys = 0
            file_invalid_ar = 0
            file_skipped = 0
            file_total = 0

            for en_row in en_rows:
                en_cells = en_row.findall("Cell")
                if len(en_cells) < 2: continue
                
                key = en_cells[0].text
                en_text = en_cells[1].text
                file_total += 1
                
                # Check if this key should be skipped based on project rules
                if should_skip_key(key, en_text):
                    file_skipped += 1
                    continue
                
                if key not in ar_map:
                    log(f"MISSING KEY in {file_name}: {key}", "ERROR")
                    file_missing_keys += 1
                else:
                    ar_text = ar_map[key]
                    if not is_arabic_valid(ar_text, en_text):
                        log(f"INVALID ARABIC in {file_name} [Key: {key}]: '{ar_text}'", "ERROR")
                        file_invalid_ar += 1

            stats["total_keys_scanned"] += file_total
            stats["missing_keys"] += file_missing_keys
            stats["invalid_arabic"] += file_invalid_ar
            stats["skipped_keys"] += file_skipped
            stats["processed_files"] += 1
            stats["files_report"][file_name] = {
                "total": file_total,
                "missing": file_missing_keys,
                "invalid": file_invalid_ar,
                "skipped": file_skipped
            }

            if file_missing_keys > 0 or file_invalid_ar > 0:
                log(f"Validation FAILED for {file_name}. Fix translations before building.", "ERROR")
                return False, stats

            log(f"Verified {file_name}: {file_total} keys (Skipped: {file_skipped})")

        except Exception as e:
            log(f"Failed to parse XML {file_name}: {e}", "ERROR")
            return False, stats

    log(f"All {stats['processed_files']} files passed validation.")
    return True, stats

def create_release_package(stats):
    """
    Copies the validated files into the final MOD structure.
    """
    log("Constructing release package...")
    
    abs_release_dir = os.path.join(PROJECT_ROOT, RELEASE_DIR)
    abs_mod_path = os.path.join(PROJECT_ROOT, MOD_PATH)
    abs_final_dir = os.path.join(PROJECT_ROOT, OUTPUT_FINAL_DIR)

    try:
        # Clean/Create release directory
        if os.path.exists(abs_release_dir):
            shutil.rmtree(abs_release_dir)
        os.makedirs(abs_mod_path, exist_ok=True)
        
        # Copy validated XML files
        for file_name in stats["files_report"].keys():
            src = os.path.join(abs_final_dir, file_name)
            dst = os.path.join(abs_mod_path, file_name)
            shutil.copy2(src, dst)
            
        # Include metadata/readme if they exist in project root
        readme_src = os.path.join(PROJECT_ROOT, "readme.txt")
        if os.path.exists(readme_src):
            shutil.copy2(readme_src, os.path.join(abs_release_dir, "installation_guide.txt"))
            
        log(f"Release structure ready at: {abs_release_dir}")
        return True
    except Exception as e:
        log(f"Packaging failed: {e}", "ERROR")
        return False

def main():
    log("=== Kingdom Come: Deliverance II - Arabic Mod Builder ===")
    
    # 1. Validation Phase
    success, stats = validate_translation_completeness()
    
    # 2. Packaging Phase (Only if validation succeeds)
    if success:
        if create_release_package(stats):
            stats["build_status"] = "SUCCESS"
            log("BUILD COMPLETED SUCCESSFULLY!", "INFO")
        else:
            stats["build_status"] = "FAILED_PACKAGING"
            success = False
    else:
        stats["build_status"] = "FAILED_VALIDATION"
        log("BUILD ABORTED: Missing or invalid translations detected.", "ERROR")

    # 3. Report Generation
    stats["build_timestamp"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    report_path = os.path.join(PROJECT_ROOT, BUILD_REPORT_FILE)
    
    try:
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(stats, f, indent=2, ensure_ascii=False)
        log(f"Build report saved to {BUILD_REPORT_FILE}")
    except Exception as e:
        log(f"Could not save build report: {e}", "WARNING")

    if not success:
        log("Build process exited with errors.", "ERROR")
        sys.exit(1)
    
    print("\n" + "="*50)
    print(f" FINAL SUMMARY: {stats['processed_files']} Files | {stats['total_keys_scanned']} Keys")
    print(f" MOD LOCATION: {RELEASE_DIR}/Localization/Arabic")
    print("="*50 + "\n")

if __name__ == "__main__":
    main()
