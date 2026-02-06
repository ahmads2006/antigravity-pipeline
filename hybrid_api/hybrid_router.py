import re
from enum import Enum
from config import MAX_LOCAL_LENGTH, PLACEHOLDER_REGEX
from cache import translation_cache

class EngineType(Enum):
    SKIP = 0
    CACHE = 1
    LOCAL = 2
    API = 3

class HybridRouter:
    @staticmethod
    def determine_engine(text: str) -> EngineType:
        """
        Decide which engine to use for a given string.
        """
        if not text or not text.strip():
            return EngineType.SKIP
        
        # 1. Check Cache
        if translation_cache.get(text):
            return EngineType.CACHE

        # 2. Check Placeholders / Tags (Safety Critical)
        if re.search(PLACEHOLDER_REGEX, text):
            return EngineType.API
        
        # 3. Check Length
        if len(text) <= MAX_LOCAL_LENGTH:
            return EngineType.LOCAL
        
        # 4. Default to API for long/complex text
        return EngineType.API

hybrid_router = HybridRouter()
