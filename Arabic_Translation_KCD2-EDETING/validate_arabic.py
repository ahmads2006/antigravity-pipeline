import os
import re
import json
from lxml import etree
from deep_translator import GoogleTranslator
from scripts.arabic_fix import fix_arabic_text

# Config
INPUT_ENGLISH_DIR = "input/english"
OUTPUT_ARABIC_DIR = "output/Arabic"
REPORT_FILE = "missing_report.json"

translator = GoogleTranslator(source='en', target='ar')

def is_arabic_valid(text, english_text):
    if not text or not text.strip():
        return False
    
    if text.strip() == english_text.strip():
        return False
    
    # Arabic character presence check (\u0600 - \u06FF)
    arabic_chars = re.findall(r'[\u0600-\u06FF]', text)
    if not arabic_chars:
        return False
    
    # Arabic ratio check
    ratio = len(arabic_chars) / len(text)
    if ratio < 0.3:
        return False
        
    return True

def preserve_placeholders_translate(text):
    """
    Translates text while attempting to preserve placeholders like {0}, %s, and XML tags.
    """
    if not text:
        return text

    # Pattern for placeholders: {0}, %s, %d, and XML tags <...>
    placeholder_pattern = r'(\{.*?\})|(%[sdf])|(<.*?>)'
    placeholders = re.findall(placeholder_pattern, text)
    # findall returns tuples, we want to flatten and remove empty strings
    placeholders = [p for tup in placeholders for p in tup if p]

    try:
        result = translator.translate(text)
        
        # Simple verification: count placeholders in result
        result_placeholders = re.findall(placeholder_pattern, result)
        result_placeholders = [p for tup in result_placeholders for p in tup if p]
        
        if len(placeholders) != len(result_placeholders):
            print(f"  ⚠️ Warning: Placeholder mismatch in translation of: {text[:50]}...")
            
        return fix_arabic_text(result)
    except Exception as e:
        print(f"Error translating: {e}")
        return text

def sync_and_process_file(file_name):
    english_file_path = os.path.join(INPUT_ENGLISH_DIR, file_name)
    arabic_file_path = os.path.join(OUTPUT_ARABIC_DIR, file_name)
    
    if not os.path.exists(english_file_path):
        print(f"⚠️ English source not found for: {file_name}")
        return None

    # Load English (Source of Truth)
    try:
        en_tree = etree.parse(english_file_path)
        en_root = en_tree.getroot()
        en_rows = en_root.findall(".//Row")
    except Exception as e:
        print(f"❌ Error parsing English {file_name}: {e}")
        return None

    # Load Existing Arabic (if exists)
    ar_map = {}
    if os.path.exists(arabic_file_path):
        try:
            ar_tree_orig = etree.parse(arabic_file_path)
            ar_root_orig = ar_tree_orig.getroot()
            for row in ar_root_orig.findall(".//Row"):
                cells = row.findall("Cell")
                if len(cells) >= 3:
                    ar_map[cells[0].text] = cells[2].text
        except Exception as e:
            print(f"⚠️ Error parsing existing Arabic {file_name} (will overwrite): {e}")

    # Stats for report
    added_keys = []
    fixed_keys = []
    removed_keys = []
    
    # Identify obsolete keys
    en_keys = {row.findall("Cell")[0].text for row in en_rows if len(row.findall("Cell")) > 0}
    for old_key in ar_map.keys():
        if old_key not in en_keys:
            removed_keys.append(old_key)

    # Create new Arabic XML structure based on English
    new_ar_root = etree.Element("Table")
    
    for en_row in en_rows:
        en_cells = en_row.findall("Cell")
        if len(en_cells) < 2:
            continue
            
        key = en_cells[0].text
        en_text = en_cells[1].text
        
        new_row = etree.SubElement(new_ar_root, "Row")
        etree.SubElement(new_row, "Cell").text = key
        etree.SubElement(new_row, "Cell").text = en_text
        ar_cell = etree.SubElement(new_row, "Cell")
        
        if key in ar_map:
            existing_ar = ar_map[key]
            if is_arabic_valid(existing_ar, en_text):
                ar_cell.text = existing_ar
            else:
                print(f"  - Fixing Key: {key}")
                ar_cell.text = preserve_placeholders_translate(en_text)
                fixed_keys.append(key)
        else:
            print(f"  + Adding Key: {key}")
            ar_cell.text = preserve_placeholders_translate(en_text)
            added_keys.append(key)

    # Save new Arabic file
    new_tree = etree.ElementTree(new_ar_root)
    new_tree.write(
        arabic_file_path,
        encoding="utf-8",
        xml_declaration=True,
        pretty_print=True
    )
    
    return {
        "added": added_keys,
        "fixed": fixed_keys,
        "removed": removed_keys
    }

def main():
    report = {}
    
    if not os.path.exists(INPUT_ENGLISH_DIR):
        print(f"❌ English directory not found: {INPUT_ENGLISH_DIR}")
        return

    os.makedirs(OUTPUT_ARABIC_DIR, exist_ok=True)

    for file in os.listdir(INPUT_ENGLISH_DIR):
        if file.endswith(".xml"):
            print(f"🔄 Processing: {file}")
            result = sync_and_process_file(file)
            if result and (result["added"] or result["fixed"] or result["removed"]):
                report[file] = {
                    "added_keys": result["added"],
                    "fixed_keys": result["fixed"],
                    "removed_keys": result["removed"]
                }

    with open(REPORT_FILE, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    
    print(f"\n✨ Sync and Repair complete. Report saved to {REPORT_FILE}")

if __name__ == "__main__":
    main()
