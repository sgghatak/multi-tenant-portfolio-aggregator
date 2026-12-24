import pypdf
import sys

pdf_path = sys.argv[1] if len(sys.argv) > 1 else '/tmp/test_upstox.pdf'
reader = pypdf.PdfReader(pdf_path)
print("Encrypted:", reader.is_encrypted)
if reader.is_encrypted:
    res = reader.decrypt('afypg9800p')
    if not res:
        res = reader.decrypt('AFYPG9800P')
    print("Decryption success:", res)

print("Pages count:", len(reader.pages))
full_text = ""
for i, page in enumerate(reader.pages):
    full_text += f"\n--- Page {i+1} ---\n" + page.extract_text()

print("=== Extracted Full Text ===")
print(full_text)

