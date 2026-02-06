from lxml import etree
import os


from deep_translator import GoogleTranslator

translator = GoogleTranslator(source="en", target="ar")

def translate_fallback(text):
    try:
        return translator.translate(text)
    except Exception:
        return text
        


def load_old_translations(folder_path):
    translations = {}

    if not os.path.isdir(folder_path):
        print(f"⚠️ المجلد غير موجود: {folder_path}")
        return translations

    for filename in os.listdir(folder_path):
        if not filename.lower().endswith(".xml"):
            continue

        full_path = os.path.join(folder_path, filename)

        try:
            tree = etree.parse(full_path)
            root = tree.getroot()

            for row in root.findall(".//Row"):
                cells = row.findall("Cell")
                if len(cells) < 2:
                    continue

                key = cells[0].text
                value = cells[1].text

                if key and value:
                    translations[key] = value

            print(f"✅ تم تحميل: {filename}")

        except Exception as e:
            print(f"❌ خطأ في {filename}: {e}")

    print(f"📦 مجموع الترجمات القديمة: {len(translations)}")
    return translations
