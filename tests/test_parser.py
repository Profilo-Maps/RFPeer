import os
import tempfile
import pytest
import fitz  # PyMuPDF
from rfpeer.parser import extract_text


class TestExtractTextFromPdf:
    """Test suite for PDF text extraction."""

    def test_extract_text_from_pdf(self):
        """Test extracting text from a PDF with content."""
        # Create a temporary PDF with text
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            pdf_path = tmp.name

        try:
            # Create a PDF with text using PyMuPDF
            doc = fitz.open()
            page = doc.new_page()
            page.insert_text((50, 50), "Hello, World!")
            page.insert_text((50, 100), "This is a test PDF.")
            doc.save(pdf_path)
            doc.close()

            # Extract text
            extracted = extract_text(pdf_path)

            # Verify text was extracted
            assert "Hello, World!" in extracted
            assert "This is a test PDF." in extracted
        finally:
            if os.path.exists(pdf_path):
                os.remove(pdf_path)

    def test_extract_text_missing_file(self):
        """Test that missing file returns empty string."""
        non_existent_path = "/tmp/non_existent_file_12345.pdf"
        result = extract_text(non_existent_path)
        assert result == ""

    def test_extract_text_empty_pdf(self):
        """Test that empty PDF returns empty string."""
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            pdf_path = tmp.name

        try:
            # Create an empty PDF
            doc = fitz.open()
            doc.new_page()
            doc.save(pdf_path)
            doc.close()

            # Extract text
            extracted = extract_text(pdf_path)

            # Verify empty string is returned
            assert extracted == ""
        finally:
            if os.path.exists(pdf_path):
                os.remove(pdf_path)
