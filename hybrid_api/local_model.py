import torch
from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
from typing import List
import time
from config import BATCH_SIZE_START, BATCH_SIZE_MAX, BATCH_RETRY_FACTOR

class LocalModel:
    def __init__(self):
        print("⏳ Loading Local GPU Model (NLLB-200)...")
        # Using a smaller distilled model for speed/VRAM safety on 6GB card
        model_name = "facebook/nllb-200-distilled-600M" 
        
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        if self.device == "cpu":
            print("⚠️ WARNING: CUDA not available. Running on CPU (slow).")

        try:
            self.tokenizer = AutoTokenizer.from_pretrained(model_name)
            self.model = AutoModelForSeq2SeqLM.from_pretrained(model_name).to(self.device)
            print("✅ Local Model Loaded Successfully.")
        except Exception as e:
            print(f"❌ Critical Error loading model: {e}")
            raise e

        self.current_batch_size = BATCH_SIZE_START

    def translate_batch(self, texts: List[str]) -> List[str]:
        """
        Translate a batch of texts using the local GPU model.
        Handles batch sizing dynamically based on success/failure.
        """
        if not texts:
            return []

        try:
            # Tokenize
            inputs = self.tokenizer(texts, return_tensors="pt", padding=True, truncation=True, max_length=128).to(self.device)

            # Generate
            with torch.no_grad():
                generated_tokens = self.model.generate(
                    **inputs,
                    forced_bos_token_id=self.tokenizer.convert_tokens_to_ids("arb_Arab"),
                    max_length=128
                )

            # Decode
            translations = self.tokenizer.batch_decode(generated_tokens, skip_special_tokens=True)
            
            # If successful, slowly increase batch size
            if self.current_batch_size < BATCH_SIZE_MAX:
                self.current_batch_size += 1
            
            return translations

        except RuntimeError as e:
            if "out of memory" in str(e).lower():
                print("⚠️ GPU OOM! Halving batch size and retrying...")
                torch.cuda.empty_cache()
                self.current_batch_size = max(1, int(self.current_batch_size * BATCH_RETRY_FACTOR))
                
                # Recursive retry with smaller chunks? 
                # For simplicity, we fail this batch and let the orchestrator handle individual retries 
                # or simple fallback. But ideally we'd re-batch here.
                # Let's return empty list to signal failure, triggering fallback logic.
                return [] 
            else:
                print(f"❌ Local Model Error: {e}")
                return []

# Global instance
# We initialize lazily or at module level? 
# Better to init explicitly in run.py to avoid import overhead globally, 
# but for simplicity we can instantiate here if careful.
# For now, let's keep it class-based and instantiate in run.py to control potential errors.
local_model = None 

def init_model():
    global local_model
    if local_model is None:
        local_model = LocalModel()
    return local_model
