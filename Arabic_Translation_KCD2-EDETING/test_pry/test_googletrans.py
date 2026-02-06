from googletrans import Translator
import sys

try:
    translator = Translator()
    print("Testing translation...")
    translated = translator.translate("Hello world", src='en', dest='ar')
    if translated:
        print(f"Success: {translated.text}")
    else:
        print("Failed: No result")
except Exception as e:
    print(f"Error: {e}")
    sys.exit(1)
