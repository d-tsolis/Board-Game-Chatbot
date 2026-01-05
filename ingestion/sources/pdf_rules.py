"""PDF rule extraction for MVP ingestion."""

import logging
import re
from pathlib import Path

from pypdf import PdfReader

logger = logging.getLogger(__name__)


def normalize_text(text: str) -> str:
    """
    Normalize extracted text: strip, replace \\r\\n with \\n, collapse 3+ newlines to 2.
    
    Args:
        text: Raw text from PDF extraction
        
    Returns:
        Normalized text string
    """
    if not text:
        return ""
    
    # Strip whitespace
    text = text.strip()
    
    # Replace \r\n with \n
    text = text.replace("\r\n", "\n")
    
    # Collapse 3+ newlines to 2
    text = re.sub(r"\n{3,}", "\n\n", text)
    
    return text


def load_pdf_pages(pdf_path: Path) -> list[dict]:
    """
    Extract pages from a PDF file.
    
    Args:
        pdf_path: Path to the PDF file
        
    Returns:
        List of dicts with keys: source_name (filename only), page_number (1-based int), text (str)
    """
    pages = []
    source_name = pdf_path.name
    
    try:
        reader = PdfReader(pdf_path)
        total_pages = len(reader.pages)
        
        for page_idx in range(total_pages):
            page_number = page_idx + 1  # 1-based
            page_obj = reader.pages[page_idx]
            
            try:
                text = page_obj.extract_text()
                
                # Handle None or empty text
                if text is None or not text.strip():
                    logger.warning(
                        f"Page {page_number} in {source_name} extracted as empty or None"
                    )
                    text = ""
                else:
                    text = normalize_text(text)
                
                pages.append({
                    "source_name": source_name,
                    "page_number": page_number,
                    "text": text,
                })
                
            except Exception as e:
                logger.warning(
                    f"Error extracting text from page {page_number} in {source_name}: {e}"
                )
                pages.append({
                    "source_name": source_name,
                    "page_number": page_number,
                    "text": "",
                })
                
    except Exception as e:
        logger.error(f"Error reading PDF {pdf_path}: {e}")
        raise
    
    return pages


def load_all_rule_pdfs(input_dir: Path) -> list[dict]:
    """
    Load all PDF files from a directory and aggregate their pages.
    
    Args:
        input_dir: Directory containing PDF files
        
    Returns:
        List of all page dicts from all PDFs (aggregated)
    """
    if not input_dir.exists():
        logger.error(f"Input directory does not exist: {input_dir}")
        return []
    
    # Find all PDF files, sorted by name
    pdf_files = sorted(input_dir.glob("*.pdf"))
    
    if not pdf_files:
        logger.warning(f"No PDF files found in {input_dir}")
        return []
    
    all_pages = []
    
    for pdf_path in pdf_files:
        logger.info(f"Loading PDF: {pdf_path.name}")
        pages = load_pdf_pages(pdf_path)
        all_pages.extend(pages)
    
    logger.info(
        f"Loaded {len(pdf_files)} PDF(s) with {len(all_pages)} total page(s)"
    )
    
    return all_pages



