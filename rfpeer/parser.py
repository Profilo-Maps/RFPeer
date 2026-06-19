"""PDF text extraction module for RFPeer."""

import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)


def extract_text(pdf_path: str) -> str:
    """
    Extract text from a PDF file.

    Tries pdfplumber first, falls back to PyMuPDF if pdfplumber fails or returns nothing.
    Joins pages with "\n\n".

    Args:
        pdf_path: Path to the PDF file

    Returns:
        Extracted text as string, or empty string if file doesn't exist or extraction fails
    """
    # Check if file exists
    if not os.path.exists(pdf_path):
        logger.debug(f"PDF file not found: {pdf_path}")
        return ""

    # Try pdfplumber first
    text = _try_pdfplumber(pdf_path)
    if text:
        return text

    # Fall back to PyMuPDF
    text = _try_pymupdf(pdf_path)
    return text


def _try_pdfplumber(pdf_path: str) -> str:
    """
    Extract text from PDF using pdfplumber.

    Args:
        pdf_path: Path to the PDF file

    Returns:
        Extracted text or empty string on failure
    """
    try:
        import pdfplumber

        text_parts = []
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)

        return "\n\n".join(text_parts)
    except Exception as e:
        logger.debug(f"pdfplumber extraction failed for {pdf_path}: {e}")
        return ""


def _try_pymupdf(pdf_path: str) -> str:
    """
    Extract text from PDF using PyMuPDF (fitz).

    Args:
        pdf_path: Path to the PDF file

    Returns:
        Extracted text or empty string on failure
    """
    try:
        import fitz

        text_parts = []
        doc = fitz.open(pdf_path)
        for page in doc:
            page_text = page.get_text()
            if page_text:
                text_parts.append(page_text)
        doc.close()

        return "\n\n".join(text_parts)
    except Exception as e:
        logger.debug(f"PyMuPDF extraction failed for {pdf_path}: {e}")
        return ""
