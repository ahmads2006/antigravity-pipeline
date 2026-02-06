import os
import json
import shutil
import logging
from pathlib import Path

# --- Configuration ---
PROTECTED_DIRS = ["input", "input_old_ar", "input_english"]
MUTABLE_DIRS = ["output", "output_final", "temp", "cache", "logs", "release"]

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger("SafeIO")

# Static Project Root Resolution (Absolute)
PROJECT_ROOT = Path(__file__).parent.parent.resolve()

class SafeIO:
    """
    Centralized file access layer to enforce project-wide IO safety policies.
    """

    @staticmethod
    def _is_in_jail(path):
        """Ensures the path is contained within the PROJECT_ROOT (Jail)."""
        try:
            path_obj = Path(path).resolve()
            return PROJECT_ROOT in path_obj.parents or path_obj == PROJECT_ROOT
        except:
            return False

    @staticmethod
    def _is_protected(path):
        """Checks if a path belongs to an intentionally read-only directory or is outside jail."""
        path_obj = Path(path).resolve()
        
        # 1. Jail Check (Zero Trust)
        if not SafeIO._is_in_jail(path_obj):
            return True # Treat as protected if outside our sandbox
            
        # 2. Key Path Check
        for part in path_obj.parts:
            if any(protected.lower() == part.lower() for protected in PROTECTED_DIRS):
                return True
        return False

    @staticmethod
    def _is_writable(path):
        """Zero-Trust Whitelist for writes."""
        path_obj = Path(path).resolve()
        # MUST be in a whitelisted mutable dir
        for mutable in MUTABLE_DIRS:
            allowed_dir = (PROJECT_ROOT / "auto_pipeline" / mutable).resolve()
            if allowed_dir in path_obj.parents or path_obj == allowed_dir:
                return True
        
        # Whitelist the progress file explicitly
        if path_obj.name == "pipeline_progress.json" and path_obj.parent == (PROJECT_ROOT / "auto_pipeline").resolve():
            return True
            
        return False

    @staticmethod
    def _get_store():
        """Lazy loader for ProgressStore that handles module path variance."""
        try:
            from progress_store import store
            return store
        except ImportError:
            from auto_pipeline.progress_store import store
            return store

    @staticmethod
    def safe_open(path, mode='r', encoding='utf-8', **kwargs):
        """
        Safely opens a file with read-only guards for input directories.
        """
        path_obj = Path(path).resolve()
        
        # 1. Jail Check
        if not SafeIO._is_in_jail(path_obj):
             msg = f"[SEC] SECURITY VIOLATION: Access attempted OUTSIDE JAIL: {path_obj}"
             logger.critical(msg)
             # Lazy import
             SafeIO._get_store().record_error(msg, error_type="SECURITY_AUDIT", fatal=True)
             raise PermissionError(msg)

        # 2. Write Guard (Whitelist Enrollment)
        if 'w' in mode or 'a' in mode or '+' in mode:
            if not SafeIO._is_writable(path_obj):
                msg = f"[SEC] SECURITY VIOLATION: Attempted WRITE to NON-WHITELISTED path: {path_obj}"
                logger.error(msg)
                SafeIO._get_store().record_error(msg, file=str(path_obj), error_type="IO_SAFETY", fatal=True)
                raise PermissionError(msg)
            
            if SafeIO._is_protected(path_obj):
                msg = f"[WARN] IO PROTECTION VIOLATION: Attempted to open PROTECTED path for WRITING: {path_obj}"
                logger.error(msg)
                SafeIO._get_store().record_error(msg, file=str(path_obj), error_type="IO_SAFETY", fatal=True)
                raise PermissionError(msg)
            
            # Ensure parent directories exist for legal writes
            path_obj.parent.mkdir(parents=True, exist_ok=True)

        # Force UTF-8 for text modes unless specified otherwise
        if 'b' not in mode:
            return open(path_obj, mode, encoding=encoding, **kwargs)
        else:
            return open(path_obj, mode, **kwargs)

    @staticmethod
    def safe_write_atomic(path, content, is_json=False, indent=4):
        """
        Implements an atomic write pattern (write -> temp -> replace).
        """
        path_obj = Path(path).resolve()
        
        if not SafeIO._is_in_jail(path_obj):
            msg = f"[SEC] SECURITY VIOLATION: Atomic write attempted OUTSIDE JAIL: {path_obj}"
            logger.critical(msg)
            SafeIO._get_store().record_error(msg, error_type="SECURITY_AUDIT", fatal=True)
            raise PermissionError(msg)

        if not SafeIO._is_writable(path_obj):
            msg = f"[SEC] SECURITY VIOLATION: Attempted ATOMIC WRITE to NON-WHITELISTED path: {path_obj}"
            logger.error(msg)
            SafeIO._get_store().record_error(msg, file=str(path_obj), error_type="IO_SAFETY", fatal=True)
            raise PermissionError(msg)

        if SafeIO._is_protected(path_obj):
            msg = f"[WARN] IO PROTECTION VIOLATION: Attempted ATOMIC WRITE to PROTECTED path: {path_obj}"
            logger.error(msg)
            SafeIO._get_store().record_error(msg, file=str(path_obj), error_type="IO_SAFETY", fatal=True)
            raise PermissionError(msg)

        path_obj.parent.mkdir(parents=True, exist_ok=True)
        temp_file = path_obj.with_suffix(path_obj.suffix + ".tmp")

        try:
            if is_json:
                with open(temp_file, 'w', encoding='utf-8') as f:
                    json.dump(content, f, indent=indent, ensure_ascii=False)
            else:
                with open(temp_file, 'w', encoding='utf-8') as f:
                    f.write(content)
            
            # Windows-safe atomic replace
            os.replace(temp_file, path_obj)
        except Exception as e:
            if temp_file.exists():
                os.remove(temp_file)
            err_msg = f"[ERROR] ATOMIC WRITE FAILED for {path_obj}: {e}"
            logger.error(err_msg)
            try:
                SafeIO._get_store().record_error(err_msg, file=str(path_obj), error_type="IO_ERROR", fatal=True)
            except Exception as e:
                # We do NOT silently swallow errors that could corrupt state
                raise IOError(f"Failed to rotate/backup file: {e}")
            raise e

    @staticmethod
    def safe_copy(src, dst):
        """Safely copies a file, ensuring destination is mutable."""
        src_path = Path(src).resolve()
        dst_path = Path(dst).resolve()

        if not SafeIO._is_in_jail(dst_path):
            raise PermissionError(f"[SEC] SECURITY VIOLATION: Copy attempted OUTSIDE JAIL: {dst_path}")

        if not SafeIO._is_writable(dst_path):
             raise PermissionError(f"[SEC] SECURITY VIOLATION: Copy attempted to NON-WHITELISTED path: {dst_path}")

        if SafeIO._is_protected(dst_path):
            msg = f"[WARN] IO PROTECTION VIOLATION: Attempted COPY to PROTECTED path: {dst_path}"
            logger.error(msg)
            raise PermissionError(msg)

        dst_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_path, dst_path)
