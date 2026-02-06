from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import contextlib
import gc
import torch
import sys
import os

from translator.engine import get_engine
from translator.safety import contains_unsafe_content, validate_integrity

@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Logging & Load model
    print("=" * 40)
    print("🚀 [API] Starting up...")
    print(f"🐍 Python Executable: {sys.executable}")
    print(f"📦 Torch Version: {torch.__version__}")
    print(f"🔥 CUDA Version: {torch.version.cuda}")
    print(f"🎮 CUDA Available: {torch.cuda.is_available()}")
    if torch.cuda.is_available():
        print(f"🎮 GPU Name: {torch.cuda.get_device_name(0)}")
    print("=" * 40)
    
    print("⏳ [API] Loading Engine & Model...")
    engine = get_engine()
    
    # MANDATORY PRE-FLIGHT TEST (Requirement: Test Phase)
    # If this fails, it raises RuntimeError and exits the server immediately.
    engine.local.test_preflight()
    
    yield
    # Shutdown
    print("🛑 [API] Shutting down...")
    # Clean up if needed

app = FastAPI(lifespan=lifespan)

class TranslationRequest(BaseModel):
    texts: List[str]

@app.get("/health")
def health_check():
    return {"status": "ok", "model": "loaded" if get_engine() else "loading"}

@app.post("/translate")
def translate(request: TranslationRequest):
    engine = get_engine()
    results = []
    
    # Simple logic as before
    safe_indices = []
    safe_texts = []
    final_output = [None] * len(request.texts)
    
    for idx, text in enumerate(request.texts):
        if not text or not text.strip():
            final_output[idx] = text 
            continue
            
        if contains_unsafe_content(text):
            final_output[idx] = None
            continue
            
        safe_indices.append(idx)
        safe_texts.append(text)
    
    if safe_texts:
        translated_batch = engine.translate_batch(safe_texts)
        if len(translated_batch) == len(safe_texts):
            for orig_idx, trans_text in zip(safe_indices, translated_batch):
                final_output[orig_idx] = trans_text

    return {"results": final_output}

@app.post("/maintenance")
def maintenance():
    """
    Trigger cleanup to free memory.
    """
    print("🧹 [API] Maintenance Requested: GC & Cache Clear")
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    return {"status": "cleaned"}
