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


if __name__ == "__main__":
    # Smoke test for PDF loading functionality
    from collections import defaultdict
    
    from ingestion.settings import RAW_UNMATCHED_DIR
    
    logging.basicConfig(level=logging.INFO)
    
    print(f"Loading PDFs from: {RAW_UNMATCHED_DIR}")
    pages = load_all_rule_pdfs(RAW_UNMATCHED_DIR)
    
    print(f"\nTotal pages loaded: {len(pages)}")
    
    # Group pages by source_name
    pages_by_source = defaultdict(list)
    for page in pages:
        pages_by_source[page["source_name"]].append(page)
    
    # Sort sources for consistent output
    sorted_sources = sorted(pages_by_source.keys())
    
    # Print details for each PDF
    for source_name in sorted_sources:
        source_pages = sorted(pages_by_source[source_name], key=lambda p: p["page_number"])
        num_pages = len(source_pages)
        
        print(f"\nPDF={source_name}, pages={num_pages}")
        
        # Show pages 1, 2, and 3 if present
        for page_num in [1, 2, 3]:
            # Find page with this page_number
            page = next((p for p in source_pages if p["page_number"] == page_num), None)
            
            if page is None:
                continue
            
            print(f"  PDF={source_name}, page={page_num}")
            
            if page["text"]:
                print(f"  {page['text'][:300]}")
            else:
                print("  [EMPTY]")
        
        # Blank line between PDFs
        print()

