import time
import random
from typing import List
from config import API_RETRIES, API_TIMEOUT

class ExternalEngine:
    def __init__(self):
        print("🌍 [Server] Initializing External API Engine (Fallback)...")

    def translate_batch(self, texts: List[str]) -> List[str]:
        """
        Translates a batch of texts using the external API.
        Since most APIs are single-request based or have different batch APIs,
        we iterate here for safety, but in a real app this would use the provider's batch endpoint.
        """
        results = []
        for text in texts:
            res = self._translate_single_with_retry(text)
            # If API fails even after retries, we return original text or a marker?
            # Requirement says "Fallback to simple-item translation... never crash".
            # We'll return the original text if API fails totally, to preserve structure.
            results.append(res if res is not None else text)
        return results

    def _translate_single_with_retry(self, text: str) -> str | None:
        for attempt in range(API_RETRIES):
            try:
                # Mocking network latency
                time.sleep(0.1) 
                
                # MOCK IMPLEMENTATION:
                # Simulate success
                if random.random() < 0.05: 
                     raise ConnectionError("Simulated random API failure")
                
                return f"[API] {text}"
            
            except Exception as e:
                wait_time = API_TIMEOUT * (0.5 ** attempt) # Faster retry for demo
                print(f"⚠️ [Server] External API Error: {e}. Retrying...")
                time.sleep(wait_time)
        
        print(f"❌ [Server] External API Failed for: {text[:20]}...")
        return None
