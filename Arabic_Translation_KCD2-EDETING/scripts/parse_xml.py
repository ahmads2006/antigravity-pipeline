from lxml import etree
from scripts.arabic_fix import fix_arabic_text

def process_xml(input_path, output_path):
    tree = etree.parse(input_path)
    root = tree.getroot()

    for row in root.findall(".//Row"):
        cells = row.findall("Cell")

        # لازم يكون في عمود عربي
        if len(cells) < 3:
            continue

        arabic_text = cells[2].text

        # إذا الخانة العربية فاضية أو إنجليزي → لا تعمل شيء
        if not arabic_text:
            continue

        # إذا فيها أحرف عربية → رمّم فقط
        cells[2].text = fix_arabic_text(arabic_text)

    tree.write(
        output_path,
        encoding="utf-8",
        xml_declaration=True,
        pretty_print=True
    )

    print(f"✅ تم حفظ الملف: {output_path}")
