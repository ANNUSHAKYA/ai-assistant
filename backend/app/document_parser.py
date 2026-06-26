import hashlib
import os
from pathlib import Path
from pypdf import PdfReader
from docx import Document as DocxDocument

def get_file_hash(file_path: Path) -> str:
    """Generate SHA-256 hash of a file."""
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(8192):
            sha256.update(chunk)
    return sha256.hexdigest()

def clean_text(text: str) -> str:
    """Normalize whitespace and clean text."""
    if not text:
        return ""
    # Replace multiple spaces/newlines with single ones
    lines = [line.strip() for line in text.splitlines()]
    non_empty_lines = [line for line in lines if line]
    return "\n".join(non_empty_lines)

def parse_pdf(file_path: Path) -> list[dict]:
    """Parse text and page numbers from a PDF."""
    results = []
    reader = PdfReader(file_path)
    file_hash = get_file_hash(file_path)
    source_name = file_path.name
    
    for page_idx, page in enumerate(reader.pages):
        text = page.extract_text()
        text = clean_text(text)
        if text:
            results.append({
                "text": text,
                "metadata": {
                    "source_name": source_name,
                    "page": page_idx + 1,
                    "total_pages": len(reader.pages),
                    "file_hash": file_hash,
                    "file_type": "pdf"
                }
            })
    return results

def parse_docx(file_path: Path) -> list[dict]:
    """Parse text from a DOCX file, grouping by headings or logical pages."""
    results = []
    doc = DocxDocument(file_path)
    file_hash = get_file_hash(file_path)
    source_name = file_path.name
    
    # We can group paragraphs by sections (defined by headings) or by paragraph groups
    current_section = "Introduction"
    section_text = []
    section_idx = 1
    
    for p in doc.paragraphs:
        style_name = p.style.name.lower() if p.style else ""
        if style_name.startswith("heading") and p.text.strip():
            # If we already have accumulated text, save it as a section
            accumulated = clean_text("\n".join(section_text))
            if accumulated:
                results.append({
                    "text": accumulated,
                    "metadata": {
                        "source_name": source_name,
                        "section": current_section,
                        "section_index": section_idx,
                        "file_hash": file_hash,
                        "file_type": "docx"
                    }
                })
                section_idx += 1
            current_section = p.text.strip()
            section_text = []
        else:
            if p.text.strip():
                section_text.append(p.text)
                
    # Add the last section
    accumulated = clean_text("\n".join(section_text))
    if accumulated:
        results.append({
            "text": accumulated,
            "metadata": {
                "source_name": source_name,
                "section": current_section,
                "section_index": section_idx,
                "file_hash": file_hash,
                "file_type": "docx"
            }
        })
        
    return results

def parse_txt_or_md(file_path: Path) -> list[dict]:
    """Parse text from a plain text or markdown file."""
    results = []
    file_hash = get_file_hash(file_path)
    source_name = file_path.name
    
    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        text = f.read()
        
    text = clean_text(text)
    if text:
        # For small text/markdown, we treat it as a single document initially,
        # and the chunker will divide it.
        results.append({
            "text": text,
            "metadata": {
                "source_name": source_name,
                "file_hash": file_hash,
                "file_type": "md" if file_path.suffix.lower() == ".md" else "txt"
            }
        })
    return results

def parse_document(file_path: Path) -> list[dict]:
    """Router function to parse files based on extension."""
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        return parse_pdf(file_path)
    elif suffix == ".docx":
        return parse_docx(file_path)
    elif suffix in [".txt", ".md"]:
        return parse_txt_or_md(file_path)
    else:
        raise ValueError(f"Unsupported file format: {suffix}")
