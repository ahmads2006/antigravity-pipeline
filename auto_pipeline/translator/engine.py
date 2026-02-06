import torch
import threading
from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
from typing import List
from config import MODEL_NAME, ENABLE_API_FALLBACK

# GLOBAL INFERENCE LOCK (Requirement 3)
inference_lock = threading.Lock()

class LocalEngine:
    """
    STRICT GPU ONLY Engine with Global Lock and Batch Support.
    """
    def __init__(self):
        print("⏳ [Server] Initializing Strict GPU Engine...")
        self._detect_device()
        self._load_model()

    def _detect_device(self):
        # HARD ENFORCEMENT: GPU ONLY (Requirement 1, 8)
        if torch.cuda.is_available():
            self.device = torch.device("cuda")
            print(f"✅ Using device: cuda")
            print(f"🎮 GPU: {torch.cuda.get_device_name(0)}")
            print(f"🔥 CUDA Enabled: True")
        else:
            print("❌ FATAL ERROR: CUDA GPU NOT FOUND!")
            print("💡 Strict Mode Requirement: GPU is mandatory for inference.")
            raise RuntimeError("CRITICAL_FAILURE: Missing GPU in Strict GPU Mode.")

    def _load_model(self):
        try:
            print(f"⏳ [Server] Loading model {MODEL_NAME} to GPU...")
            self.tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
            self.model = AutoModelForSeq2SeqLM.from_pretrained(MODEL_NAME).to(self.device)
            print("✅ [Server] Local Model Loaded on GPU.")
        except Exception as e:
            print(f"❌ [Server] Local Model Load Failed: {e}")
            raise e

    def generate_batch(self, texts: List[str]) -> List[str]:
        """
        Translates a batch of texts using a global lock.
        (Requirement 2, 3)
        """
        if not texts:
            return []

        # Enforce Global Lock (Requirement 3)
        with inference_lock:
            # Batch Tokenization
            inputs = self.tokenizer(
                texts, 
                return_tensors="pt", 
                padding=True, 
                truncation=True, 
                max_length=128
            ).to(self.device)
            
            with torch.no_grad():
                generated_tokens = self.model.generate(
                    **inputs,
                    forced_bos_token_id=self.tokenizer.convert_tokens_to_ids("arb_Arab"),
                    max_length=128
                )
            
            # Move to CPU for decoding
            if generated_tokens.device.type == "cuda":
                generated_tokens = generated_tokens.cpu()
                
            return self.tokenizer.batch_decode(generated_tokens, skip_special_tokens=True)

    def test_preflight(self):
        """
        Mandatory Startup Test (8 sample sentences).
        """
        print("🧪 [Server] Running Pre-flight Batch Inference Test (8 sentences)...")
        samples = [
            "Hello world", 
            "Translate this text", 
            "The system is stable", 
            "GPU acceleration active",
            "Strict mode engaged",
            "Batch processing test",
            "Unicode support verification",
            "Infrastructure check complete"
        ]
        try:
            results = self.generate_batch(samples)
            if len(results) == 8:
                print("✅ [Server] Batch Inference Test Passed.")
                return True
            else:
                raise ValueError(f"Expected 8 results, got {len(results)}")
        except Exception as e:
            print(f"❌ [Server] Pre-flight Test FAILED: {e}")
            raise RuntimeError(f"HARD_FAILURE: Pre-flight inference test failed. Aborting startup.")

class HybridEngine:
    """
    Simplified Engine: No CPU fallback, No external API fallback.
    """
    def __init__(self):
        self.local = LocalEngine()
        # Fallback is forbidden (Requirement 4)
        if ENABLE_API_FALLBACK:
            print("⚠️ WARNING: ENABLE_API_FALLBACK is True but will be ignored in Strict GPU Mode.")

    def translate_batch(self, texts: List[str]) -> List[str]:
        if not texts:
            return []
        
        try:
            # 1. GPU ONLY (Requirement 1)
            return self.local.generate_batch(texts)
            
        except torch.cuda.OutOfMemoryError as e:
            print(f"❌ [Server] FATAL: GPU OOM detected! ({e})")
            # Requirement 5: STOP and report FAILURE
            raise RuntimeError("CRITICAL_ERROR: GPU Out of Memory. Terminating for safety.")

        except Exception as e:
            print(f"❌ [Server] Inference Error: {e}")
            # Requirement 5: STOP and report FAILURE
            raise RuntimeError(f"CRITICAL_ERROR: Inference Failure: {e}")

# Singleton Entry Point
engine = None
def get_engine():
    global engine
    if engine is None:
        engine = HybridEngine()
    return engine
