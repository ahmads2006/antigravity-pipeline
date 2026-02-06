import requests
import time
from typing import List, Optional
from config import API_URL

class TranslationClient:
    def __init__(self):
        self.session = requests.Session()

    def translate_batch(self, texts: List[str]) -> List[Optional[str]]:
        """
        Send batch to API.
        Returns List where item is str (translated) or None (failed/skipped).
        """
        try:
            payload = {"texts": texts}
            resp = self.session.post(f"{API_URL}/translate", json=payload, timeout=60) 
            resp.raise_for_status()
            data = resp.json()
            return data.get("results", [None]*len(texts))
        except Exception as e:
            print(f"⚠️ [Client] Request Error: {e}")
            return [None] * len(texts)

    def trigger_maintenance(self):
        """
        Trigger remote GC/Cache Clear on the server.
        """
        try:
            resp = self.session.post(f"{API_URL}/maintenance", timeout=10)
            return resp.status_code == 200
        except:
            return False

client = TranslationClient()
