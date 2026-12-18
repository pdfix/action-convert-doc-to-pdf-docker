from pathlib import Path

CONFIG_FILE: str = "config.json"
DOCKER_NAMESPACE: str = "pdfix"
DOCKER_REPOSITORY: str = "convert-doc-to-pdf"
DOCKER_IMAGE: str = f"{DOCKER_NAMESPACE}/{DOCKER_REPOSITORY}"

LIBREOFFICE_EXECUTABLE_PATH: Path = Path("/usr/bin/soffice")

# PDF standard name -> LibreOffice "SelectPdfVersion" filter value.
# PDF/UA part follows PDF version: PDF 1.7 -> PDF/UA-1, PDF 2.0 -> PDF/UA-2.
PDF_STANDARD_UA1: str = "ua1"
PDF_STANDARD_UA2: str = "ua2"
PDF_STANDARD_UA1_A2B: str = "ua1-a2b"
PDF_STANDARD_UA2_A4: str = "ua2-a4"
PDF_STANDARDS: dict[str, int] = {
    PDF_STANDARD_UA1: 0,  # PDF 1.7 + PDF/UA-1
    PDF_STANDARD_UA2: 20,  # PDF 2.0 + PDF/UA-2
    PDF_STANDARD_UA1_A2B: 2,  # PDF/A-2b + PDF/UA-1
    PDF_STANDARD_UA2_A4: 4,  # PDF/A-4 + PDF/UA-2
}
DEFAULT_PDF_STANDARD: str = PDF_STANDARD_UA1

# Progress steps, the progress bar total is their sum
PROGRESS_CONVERSION_STEP: int = 70  # LibreOffice conversion
PROGRESS_IMPROVEMENT_STEP: int = 30  # PDFix SDK improvements and saving

# Longest text read from a tag (link text used as link description, list label)
TAG_TEXT_MAX_LENGTH: int = 1000

# Input extension -> LibreOffice application, every other extension is opened as a word processing document
EXCEL_EXTENSIONS: tuple[str, ...] = (".xlsx", ".xls", ".ods")
POWERPOINT_EXTENSIONS: tuple[str, ...] = (".pptx", ".ppt", ".odp")
WORD_EXPORT_FILTER: str = "writer_pdf_Export"
EXCEL_EXPORT_FILTER: str = "calc_pdf_Export"
POWERPOINT_EXPORT_FILTER: str = "impress_pdf_Export"

# Parts of DOCX, XLSX and PPTX (zip with XML files)
OOXML_CORE_PROPERTIES_PATH: str = "docProps/core.xml"
OOXML_DESCRIPTION_TAG: str = "{http://purl.org/dc/elements/1.1/}description"
OOXML_RELATIONSHIP_ID_ATTRIBUTE: str = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
XLSX_SHEETS_PATH: str = "xl/worksheets"
PPTX_SLIDES_PATH: str = "ppt/slides"
PPTX_PARAGRAPH_TAG: str = "{http://schemas.openxmlformats.org/drawingml/2006/main}p"
PPTX_LINK_TAG: str = "{http://schemas.openxmlformats.org/drawingml/2006/main}hlinkClick"
PPTX_RUN_TAG: str = "{http://schemas.openxmlformats.org/drawingml/2006/main}r"
PPTX_RUN_PROPERTIES_TAG: str = "{http://schemas.openxmlformats.org/drawingml/2006/main}rPr"
PPTX_TEXT_TAG: str = "{http://schemas.openxmlformats.org/drawingml/2006/main}t"
