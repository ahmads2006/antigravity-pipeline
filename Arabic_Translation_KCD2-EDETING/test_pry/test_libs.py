import lxml
import arabic_reshaper
from bidi.algorithm import get_display

text = "مرحبا بك"
reshaped = arabic_reshaper.reshape(text)
bidi_text = get_display(reshaped)

print(bidi_text)
print("✅ كل المكتبات شغالة تمام")
print("lxml version:", lxml.__version__)
print("arabic-reshaper version:", arabic_reshaper.__version__)
print("python-bidi version:", get_display.__module__)
# Note: deep-translator does not have a __version__ attribute
