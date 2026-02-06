import re
import arabic_reshaper
from bidi.algorithm import get_display

arabic_re = re.compile(r"[\u0600-\u06FF]")

def fix_arabic_text(text: str) -> str:
    if not text:
        return text

    # 🔹 لو ما فيه عربي → لا تلمسه
    if not arabic_re.search(text):
        return text

    # 🔹 لو النص طويل جدًا → تجاهله (حماية من التعليق)
    if len(text) > 300:
        return text

    try:
        reshaped = arabic_reshaper.reshape(text)
        return get_display(reshaped)
    except Exception:
        return text
