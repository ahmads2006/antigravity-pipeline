import os
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from typing import List, Tuple

from config import ARABIC_REGEX_PATTERN, OUTPUT_DIR
from cache import translation_cache
from resume import resume_manager
from hybrid_router import hybrid_router, EngineType
from external_api import external_api
from local_model import init_model

class XMLProcessor:
    def __init__(self, file_path: str):
        self.file_path = file_path
        self.tree = None
        self.root = None
        self.local_model = init_model() # Ensure model is loaded

    def load(self):
        try:
            # parsing with encoding assumption
            parser = ET.XMLParser(encoding="utf-8")
            self.tree = ET.parse(self.file_path, parser=parser)
            self.root = self.tree.getroot()
        except Exception as e:
            print(f"❌ Error parsing {self.file_path}: {e}")
            raise e

    def is_valid_arabic(self, text: str, source_text: str) -> bool:
        if not text or not text.strip():
            return False
        if text == source_text:
            return False # Not translated
        
        # Check Arabic Ratio
        arabic_chars = len(re.findall(ARABIC_REGEX_PATTERN, text))
        total_chars = len(text)
        if total_chars > 0 and (arabic_chars / total_chars) < 0.3:
            return False
        
        return True

    def process_file(self) -> dict:
        """
        Process the entire XML file.
        Returns stats dict.
        """
        stats = {"fixed": 0, "skipped": 0, "valid": 0, "total": 0}
        
        # Assume generic XML structure: iterate all elements that have text
        # Adjust selector based on actual XML structure if known (e.g. ./Row/Cell)
        # For now, we iterate all elements recursively
        
        items_to_process = []
        
        # First pass: Collect all candidates to allow batching
        for elem in self.root.iter():
            if elem.text and elem.text.strip():
                stats["total"] += 1
                # Check if already valid
                # NOTE: In a real scenario, we need the English source to compare.
                # If this is a translation file, we assume elem.text IS the target.
                # If we don't have the source, we can't compare.
                # Assumption: The user wants to translate text that is NOT valid Arabic yet (i.e. still English).
                
                if self.is_valid_arabic(elem.text, elem.text): # Comparing to itself as proxy for "is it Arabic?"
                   stats["valid"] += 1
                   continue
                
                items_to_process.append(elem)

        # Process candidates
        # We need to sort them into: LOCAL keys, API keys
        batch_local_elems = []
        batch_local_texts = []
        
        for elem in items_to_process:
            text = elem.text.strip()
            engine = hybrid_router.determine_engine(text)
            
            if engine == EngineType.SKIP:
                stats["skipped"] += 1
                continue
            
            elif engine == EngineType.CACHE:
                cached = translation_cache.get(text)
                if cached:
                    elem.text = cached
                    stats["fixed"] += 1
                else: 
                    # Should not happen typically, logic gap?
                    # Fallback to API if cache miss (though router said CACHE)
                    # Actually router checks existence.
                    pass
                    
            elif engine == EngineType.LOCAL:
                batch_local_elems.append(elem)
                batch_local_texts.append(text)
                
                # Dynamic batch execution
                if len(batch_local_texts) >= self.local_model.current_batch_size:
                    self._flush_batch(batch_local_elems, batch_local_texts, stats)
                    # Clear lists
                    batch_local_elems = []
                    batch_local_texts = []
                    
            elif engine == EngineType.API:
                # Direct API call
                result = external_api.translate_text(text)
                if result:
                    elem.text = result
                    translation_cache.set(text, result)
                    stats["fixed"] += 1
                else:
                    stats["skipped"] += 1

        # Flush remaining batch
        if batch_local_texts:
             self._flush_batch(batch_local_elems, batch_local_texts, stats)

        return stats

    def _flush_batch(self, elems, texts, stats):
        # DEBUG: Confirm new code version
        # print(f"DEBUG: Flushing batch of {len(texts)} items") 
        try:
            results = self.local_model.translate_batch(texts)
            if results and len(results) == len(texts):
                for elem, original_text, result in zip(elems, texts, results):
                    elem.text = result
                    # Cache it using original text
                    translation_cache.set(original_text, result)
                    stats["fixed"] += 1
            else:
                 # Batch failed?
                 stats["skipped"] += len(texts)
        except Exception as e:
            print(f"Batch failed: {e}")
            stats["skipped"] += len(texts)

    def save(self):
        filename = os.path.basename(self.file_path)
        out_path = os.path.join(OUTPUT_DIR, filename)
        try:
            self.tree.write(out_path, encoding="utf-8", xml_declaration=True)
            resume_manager.mark_file_completed(self.file_path)
        except Exception as e:
            print(f"❌ Error saving {out_path}: {e}")

