import os
import sys
import json
import time
from pathlib import Path
import xml.etree.ElementTree as ET

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.append(str(PROJECT_ROOT / "auto_pipeline"))

from io_safety import SafeIO, PROTECTED_DIRS, MUTABLE_DIRS

class DiagnosticRunner:
    def __init__(self):
        self.report = {
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "environment": "Windows" if os.name == 'nt' else "Posix",
            "checks": [],
            "status": "PASS",
            "critical_errors": 0
        }

    def add_check(self, name, status, message, details=None):
        check = {
            "name": name,
            "status": "PASS" if status else "FAIL",
            "message": message
        }
        if details: check["details"] = details
        self.report["checks"].append(check)
        if not status: 
            self.report["status"] = "FAIL"
            self.report["critical_errors"] += 1

    def run_filesystem_audit(self):
        print("[SCAN] Auditing Filesystem & Permissions...")
        
        # 1. Check Protected Directories (Permissions)
        for d in PROTECTED_DIRS:
            target = PROJECT_ROOT / d
            if not target.exists():
                self.add_check(f"Dir: {d}", False, f"Directory missing: {target}")
                continue
            
            # Verify Read-Only Policy (Logic check)
            try:
                test_file = target / ".write_test"
                with open(test_file, 'w') as f: f.write("fail")
                os.remove(test_file)
                self.add_check(f"Policy: {d}", False, f"Directory {d} is WRITEABLE (Violates safety policy!)")
            except (PermissionError, IOError, RuntimeError):
                self.add_check(f"Policy: {d}", True, f"Directory {d} is correctly restricted/protected.")

        # 2. Check Mutable Directories (Permissions)
        for d in ["output", "cache", "logs"]:
            target = PROJECT_ROOT / "auto_pipeline" / d
            target.mkdir(parents=True, exist_ok=True)
            try:
                test_file = target / "prod_boot_test.tmp"
                with open(test_file, 'w') as f: f.write("ok")
                os.remove(test_file)
                self.add_check(f"Write: {d}", True, f"Directory {d} is writeable.")
            except Exception as e:
                self.add_check(f"Write: {d}", False, f"Directory {d} is NOT writeable: {e}")

    def run_structure_validation(self):
        print("[SCAN] Validating XML Structure & Encoding...")
        en_dir = PROJECT_ROOT / "input" / "english"
        if not en_dir.exists(): return
        
        xml_files = list(en_dir.glob("*.xml"))[:5] # Sample first 5
        for f in xml_files:
            try:
                with open(f, 'rb') as handle:
                    raw = handle.read(1024)
                    # Check for UTF-8 BOM or clear encoding
                    is_utf8 = False
                    try:
                        raw.decode('utf-8')
                        is_utf8 = True
                    except: pass
                    
                parser = ET.XMLParser(encoding="utf-8")
                tree = ET.parse(f, parser=parser)
                self.add_check(f"XML: {f.name}", True, f"Structure and encoding (UTF-8) validated.")
            except Exception as e:
                self.add_check(f"XML: {f.name}", False, f"Validation failed: {e}")

    def generate_report(self):
        report_path = PROJECT_ROOT / "auto_pipeline" / "logs" / "diagnostic_report.json"
        report_path.parent.mkdir(parents=True, exist_ok=True)
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(self.report, f, indent=4)
        return report_path

def main():
    print("=== PIPELINE PRODUCTION DIAGNOSTIC ENGINE ===")
    runner = DiagnosticRunner()
    runner.run_filesystem_audit()
    runner.run_structure_validation()
    
    path = runner.generate_report()
    print(f"\n[OK] Diagnostic Complete. Status: {runner.report['status']}")
    print(f"[REPORT] Report generated: {path}")
    
    if runner.report["critical_errors"] > 0:
        sys.exit(1)

if __name__ == "__main__":
    main()
