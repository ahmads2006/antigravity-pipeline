import time
import random
from config import API_RETRIES, API_TIMEOUT

class ExternalAPI:
    def __init__(self):
        # In a real scenario, API keys would be loaded here
        pass

    def translate_text(self, text: str) -> str | None:
        """
        Translate text using external API.
        Returns None if all retries fail.
        """
        for attempt in range(API_RETRIES):
            try:
                # Mocking network latency
                time.sleep(0.1) 
                
                # MOCK IMPLEMENTATION:
                # In real usage, this would be a request to Google/DeepL/OpenAI
                # For now, we simulate a successful translation by appending [API]
                # to show it went through this pipe.
                
                # Simulate occasional random failure
                if random.random() < 0.05: 
                    raise ConnectionError("Simulated random API failure")

                return f"[API] {text}"
            
            except Exception as e:
                # Exponential backoff
                wait_time = API_TIMEOUT * (2 ** attempt)
                print(f"⚠️ API Error (Attempt {attempt+1}/{API_RETRIES}): {e}. Retrying in {wait_time}s...")
                time.sleep(wait_time)
        
        print(f"❌ API Failed for text: {text[:50]}...")
        return None

# Global instance
external_api = ExternalAPI()
