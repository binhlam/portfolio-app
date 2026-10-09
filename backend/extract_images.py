import fitz

pdf_path = "/home/author/.gemini/antigravity/brain/888a3539-8400-4c7c-9b24-ce5044e7f457/.user_uploaded/media_1790633160998.pdf"
doc = fitz.open(pdf_path)

# Slide 9 is page 8 (0-indexed)
page9 = doc.load_page(8)
pix9 = page9.get_pixmap(dpi=150)
pix9.save("../frontend/public/images/log4j_attack.png")

# Slide 10 is page 9 (0-indexed)
page10 = doc.load_page(9)
pix10 = page10.get_pixmap(dpi=150)
pix10.save("../frontend/public/images/case_study_architecture.png")

print("Saved log4j_attack.png and case_study_architecture.png")
