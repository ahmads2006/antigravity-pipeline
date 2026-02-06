from deep_translator import GoogleTranslator
import sys

try:
    print("Testing deep-translator...")
    translated = GoogleTranslator(source='en', target='ar').translate("Hello world")
    if translated:
        print(f"Success: {translated}")
    else:
        print("Failed: No result")
except Exception as e:
    print(f"Error: {e}")
    sys.exit(1)
   

