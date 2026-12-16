import unittest

from fastapi import HTTPException

from app.docs_api import extract_text, extract_topology


class DocsIngestionTest(unittest.TestCase):
    def test_corrupt_pdf_returns_400_instead_of_500(self):
        with self.assertRaises(HTTPException) as context:
            extract_text("broken.pdf", b"this is definitely not a pdf")
        self.assertEqual(context.exception.status_code, 400)

    def test_ocr_text_extracts_topology(self):
        text = "web -> gateway, gateway -> orders, orders -> payments"
        topology = extract_topology(text)
        self.assertIn(["web", "gateway"], topology["edges"])
        self.assertIn(["orders", "payments"], topology["edges"])


if __name__ == "__main__":
    unittest.main()
