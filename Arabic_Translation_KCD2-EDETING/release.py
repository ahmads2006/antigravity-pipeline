import os
import sys
import json
import shutil
import hashlib
import time
import re
from datetime import datetime
from lxml import etree

# Try to import tqdm for progress bars, fallback to heartbeat logging if not available
try:
    from tqdm import tqdm
    HAS_TQDM = True
except ImportError:
    HAS_TQDM = False

# Add project root to path to import auto_pipeline modules
# This script is in Arabic_Translation_KCD2-Copy, so project root is one level up
MODULE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT_DIR = os.path.dirname(MODULE_DIR)
sys.path.append(PROJECT_ROOT_DIR)

from auto_pipeline.io_safety import SafeIO

try:
    from type_corrector import (
        is_arabic_valid,
        should_skip_key,
        INPUT_ENGLISH_DIR,
        OUTPUT_FINAL_DIR
    )
except Exception as e:
    # Minimal fallbacks if type_corrector is missing or fails due to deep dependency issues
    print(f"[RECOVERY] type_corrector import failed: {e}. Using internal fallbacks.")
    INPUT_ENGLISH_DIR = "input/english"
    OUTPUT_FINAL_DIR = "output/Final"
    def is_arabic_valid(text, en):
        if not text: return False
        return any('\u0600' <= c <= '\u06FF' for c in str(text))
    def should_skip_key(k, t):
        if not k or not t: return True
        return k.lower().startswith(('bff_', 'npc_', 'ai_', 'debug_')) or len(str(t).strip()) < 3

# Constants
RELEASE_DIR = "release"
CACHE_FILE = ".release_cache.json"
SUMMARY_FILE = os.path.join(RELEASE_DIR, "build_summary.json")
ZIP_NAME = f"KCD2_Arabic_Mod_{datetime.now().strftime('%Y%m%d')}"

class ReleasePipeline:
    def __init__(self, force=False, profile="nightly", audit=False):
        self.force = force
        self.profile = profile.lower()
        self.audit = audit
        self.start_time = time.time()
        self.cache = self._load_cache()
        
        # Profile Thresholds
        self.profiles = {
            "stable": {"min_coverage": 1.0, "min_quality": 0.95},
            "beta": {"min_coverage": 0.95, "min_quality": 0.85},
            "nightly": {"min_coverage": 0.0, "min_quality": 0.0}
        }
        
        self.stats = {
            "stages": {},
            "total_files": 0,
            "total_keys": 0,
            "quality_metrics": {
                "coverage": 0.0,
                "score": 0.0,
                "identity_leaks": 0,
                "expansion_warnings": 0,
                "placeholders_fail": 0
            },
            "errors": [],
            "start_time": datetime.now().isoformat(),
            "file_list": [],
            "profile": self.profile
        }
        
        if self.audit:
            self.audit_log = []

    def _load_cache(self):
        if not self.force and os.path.exists(CACHE_FILE):
            try:
                with SafeIO.safe_open(CACHE_FILE, 'r') as f:
                    return json.load(f)
            except:
                return {}
        return {}

    def _save_cache(self):
        SafeIO.safe_write_atomic(CACHE_FILE, self.cache, is_json=True)

    def log(self, message, level="INFO"):
        timestamp = datetime.now().strftime("%H:%M:%S")
        prefix = f"[{timestamp}] [{level}]"
        print(f"{prefix} {message}")

    def get_file_hash(self, filepath):
        hasher = hashlib.md5()
        with SafeIO.safe_open(filepath, 'rb') as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hasher.update(chunk)
        return hasher.hexdigest()

    def stream_xml_rows(self, filepath):
        """Streams XML rows to avoid loading full DOM into memory."""
        context = etree.iterparse(filepath, events=('end',), tag='Row')
        for event, elem in context:
            yield elem
            elem.clear()

    def run_stage(self, stage_num, name, func):
        print(f"\n--- STAGE [{stage_num}/7]: {name} ---")
        stage_start = time.time()
        try:
            success, message = func()
            duration = time.time() - stage_start
            state = "SUCCESS" if success else "FAILED"
            self.stats["stages"][f"{stage_num}_{name}"] = {
                "duration": round(duration, 2),
                "status": state,
                "message": message
            }
            
            if self.audit:
                self.audit_log.append({
                    "timestamp": datetime.now().isoformat(),
                    "stage": name,
                    "duration": duration,
                    "status": state
                })

            if success:
                self.log(f"DONE: {message}", "SUCCESS")
                return True
            else:
                self.log(f"FAILED: {message}", "ERROR")
                # Profile Gate: Allow progression only if profile allows
                if self.profile == "nightly":
                    self.log("Profile [nightly] active: Ignoring failure and continuing...", "WARNING")
                    return True
                return False
        except Exception as e:
            self.log(f"CRITICAL ERROR: {e}", "CRITICAL")
            self.stats["errors"].append(str(e))
            return False

    # --- Stages ---

    def stage_1_preflight(self):
        """[1/7] Pre-flight checks"""
        dirs = [INPUT_ENGLISH_DIR, OUTPUT_FINAL_DIR]
        for d in dirs:
            abs_d = os.path.join(MODULE_DIR, d)
            if not os.path.exists(abs_d):
                return False, f"Missing directory: {d}"
        
        abs_en_dir = os.path.join(MODULE_DIR, INPUT_ENGLISH_DIR)
        self.stats["file_list"] = [f for f in os.listdir(abs_en_dir) if f.endswith(".xml") and f != "test_homoglyph.xml"]
        
        if not self.stats["file_list"]:
            return False, "No XML files found."
            
        return True, f"Found {len(self.stats['file_list'])} files."

    def stage_2_completeness(self):
        """[2/7] Translation completeness validation"""
        abs_final_dir = os.path.join(PROJECT_ROOT, OUTPUT_FINAL_DIR)
        for f in self.stats["file_list"]:
            if not os.path.exists(os.path.join(abs_final_dir, f)):
                return False, f"Missing translation for {f}"
        return True, "All files matched."

    def stage_3_integrity(self):
        """[3/7] XML structure & integrity validation"""
        abs_final_dir = os.path.join(MODULE_DIR, OUTPUT_FINAL_DIR)
        for f in self.stats["file_list"]:
            ar_path = os.path.join(abs_final_dir, f)
            if not os.path.exists(ar_path):
                if self.profile == "nightly": continue
                return False, f"Missing file: {f}"
            try:
                # Fast parse
                for _ in self.stream_xml_rows(ar_path): break
            except Exception as e:
                return False, f"XML Error in {f}: {e}"
        return True, "Structure verified."

    def stage_4_key_detection(self):
        """[4/7] Missing / empty key detection"""
        abs_en_dir = os.path.join(MODULE_DIR, INPUT_ENGLISH_DIR)
        abs_final_dir = os.path.join(MODULE_DIR, OUTPUT_FINAL_DIR)
        
        placeholder_pattern = r'(\{.*?\})|(%[sdf])|(<.*?>)'

        for file_name in self.stats["file_list"]:
            en_path = os.path.join(abs_en_dir, file_name)
            ar_path = os.path.join(abs_final_dir, file_name)

            if not os.path.exists(ar_path):
                if self.profile == "nightly": continue
                return False, f"Missing file: {file_name}"

            en_hash = self.get_file_hash(en_path)
            ar_hash = self.get_file_hash(ar_path)
            cache_id = f"{file_name}_v4" 
            
            if not self.force and self.cache.get(cache_id) == (en_hash + ar_hash):
                cached_keys = self.cache.get(f"{cache_id}_count", 0)
                self.stats["total_keys"] += cached_keys
                self.log(f"Cached: {file_name} ({cached_keys} keys)")
                continue

            self.log(f"Validating keys: {file_name}...")
            
            ar_map = {}
            for row in self.stream_xml_rows(ar_path):
                cells = row.findall("Cell")
                if len(cells) >= 3:
                    ar_map[cells[0].text] = cells[2].text

            file_keys = 0
            it = self.stream_xml_rows(en_path)
            if HAS_TQDM:
                it = tqdm(it, desc=f"   {file_name}", leave=False)

            for en_row in it:
                file_keys += 1
                if file_keys % 5000 == 0 and not HAS_TQDM:
                    self.log(f"   Heartbeat: {file_keys} keys processed in {file_name}...")

                cells = en_row.findall("Cell")
                if len(cells) < 2: continue
                
                key, en_text = cells[0].text, cells[1].text
                if should_skip_key(key, en_text): continue
                
                file_keys += 1
                if key not in ar_map:
                    self.stats["quality_metrics"]["coverage_gaps"] = self.stats["quality_metrics"].get("coverage_gaps", 0) + 1
                    return False, f"Missing key in {file_name}: {key}"
                
                ar_text = ar_map[key]
                
                # 1. Identity Guard (Detect no-ops)
                if str(ar_text).strip() == str(en_text).strip():
                    self.stats["quality_metrics"]["identity_leaks"] += 1
                
                # 2. Expansion Guard (Detect >200% expansion)
                if len(str(ar_text)) > len(str(en_text)) * 3 and len(str(en_text)) > 10:
                    self.stats["quality_metrics"]["expansion_warnings"] += 1

                if not is_arabic_valid(ar_text, en_text):
                    return False, f"Invalid Arabic in {file_name} [Key: {key}]"
                
                # 3. Placeholder count check
                if len(re.findall(placeholder_pattern, str(en_text))) != len(re.findall(placeholder_pattern, str(ar_text))):
                    self.stats["quality_metrics"]["placeholders_fail"] += 1
                    return False, f"Placeholder mismatch in {file_name} [Key: {key}]"

            self.stats["total_keys"] += file_keys
            self.cache[cache_id] = en_hash + ar_hash
            self.cache[f"{cache_id}_count"] = file_keys
            self._save_cache()

        # Calculate Final Quality Score
        total = self.stats["total_keys"]
        leaks = self.stats["quality_metrics"]["identity_leaks"]
        fails = self.stats["quality_metrics"]["placeholders_fail"]
        warns = self.stats["quality_metrics"]["expansion_warnings"]
        
        score = 1.0
        if total > 0:
            score -= (leaks * 0.05) / total  # Deduction for no-ops
            score -= (fails * 0.2) / total   # Heavy deduction for broken placeholders
            score -= (warns * 0.01) / total  # Minor deduction for expansion warnings
        
        self.stats["quality_metrics"]["score"] = max(0.0, round(score, 4))
        self.stats["quality_metrics"]["coverage"] = 1.0 # If we reached here without returning False
        
        # Verify Profile Gates
        thresholds = self.profiles.get(self.profile, self.profiles["nightly"])
        if score < thresholds["min_quality"]:
            return False, f"Quality Score ({score:.2f}) is below {self.profile} threshold ({thresholds['min_quality']})"

        return True, f"Verified {total} keys. Quality Score: {score:.2f}"

    def stage_5_build_structure(self):
        """[5/7] File structure build"""
        abs_release = os.path.join(MODULE_DIR, RELEASE_DIR)
        abs_mod = os.path.join(abs_release, "Localization", "Arabic")
        abs_final = os.path.join(MODULE_DIR, OUTPUT_FINAL_DIR)

        if os.path.exists(abs_release): shutil.rmtree(abs_release)
        os.makedirs(abs_mod, exist_ok=True)

        for f in self.stats["file_list"]:
            src = os.path.join(abs_final, f)
            if os.path.exists(src):
                SafeIO.safe_copy(src, os.path.join(abs_mod, f))
        
        return True, "Structure staged."

    def stage_6_packaging(self):
        """[6/7] Packaging (ZIP / Installer)"""
        abs_release = os.path.join(MODULE_DIR, RELEASE_DIR)
        zip_path = os.path.join(MODULE_DIR, ZIP_NAME)
        
        self._generate_docs()
        shutil.make_archive(zip_path, 'zip', abs_release)
        self.stats["output_zip"] = f"{ZIP_NAME}.zip"
        return True, f"Created {ZIP_NAME}.zip"

    def stage_7_reporting(self):
        """[7/7] Final integrity + report"""
        self.stats["end_time"] = datetime.now().isoformat()
        self.stats["duration"] = round(time.time() - self.start_time, 2)
        
        os.makedirs(os.path.dirname(SUMMARY_FILE), exist_ok=True)
        
        # 1. Standard Summary
        SafeIO.safe_write_atomic(SUMMARY_FILE, self.stats, is_json=True)

        # 2. Quality Score Report
        quality_file = os.path.join(RELEASE_DIR, "quality_score.json")
        SafeIO.safe_write_atomic(quality_file, self.stats["quality_metrics"], is_json=True)

        # 3. Audit Log (Optional)
        if self.audit:
            audit_file = os.path.join(RELEASE_DIR, "performance_audit.json")
            SafeIO.safe_write_atomic(audit_file, self.audit_log, is_json=True)

        return True, "Quality and Build reports generated."

    def _generate_docs(self):
        release_path = os.path.join(MODULE_DIR, RELEASE_DIR)
        readme_content = f"# KCD2 Arabic Mod\n\nBuild Date: {datetime.now().strftime('%Y-%m-%d')}\nKeys: {self.stats['total_keys']}"
        SafeIO.safe_write_atomic(os.path.join(release_path, "README.md"), readme_content)
        
        changelog_content = f"# Changelog\n\n## [{datetime.now().strftime('%Y%m%d')}]\n- New build."
        SafeIO.safe_write_atomic(os.path.join(release_path, "CHANGELOG.md"), changelog_content)

    def execute(self):
        self.log("=== KCD2 ARABIC MOD RELEASE PIPELINE ===")
        
        pipeline = [
            (1, "Pre-flight checks", self.stage_1_preflight),
            (2, "Completeness validation", self.stage_2_completeness),
            (3, "XML Integrity", self.stage_3_integrity),
            (4, "Key validation", self.stage_4_key_detection),
            (5, "File Structure Build", self.stage_5_build_structure),
            (6, "Packaging", self.stage_6_packaging),
            (7, "Final Reporting", self.stage_7_reporting)
        ]

        for num, name, func in pipeline:
            if not self.run_stage(num, name, func):
                self.log("BUILD FAILED", "CRITICAL")
                return False

        self._print_summary()
        return True

    def _print_summary(self):
        print("\n" + "="*50)
        print(f" SUCCESS: {self.stats['output_zip']}")
        print(f" Total Keys: {self.stats['total_keys']}")
        print(f" Time: {self.stats['duration']}s")
        print("="*50 + "\n")

if __name__ == "__main__":
    force_build = "--force" in sys.argv
    audit_mode = "--audit" in sys.argv
    
    selected_profile = "nightly"
    for arg in sys.argv:
        if arg.startswith("--profile="):
            selected_profile = arg.split("=")[1]

    ReleasePipeline(force=force_build, profile=selected_profile, audit=audit_mode).execute()
