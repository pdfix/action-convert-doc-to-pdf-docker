import json
import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

from pdfixsdk import GetPdfix, Pdfix
from tqdm import tqdm

from constants import (
    EXCEL_EXPORT_FILTER,
    EXCEL_EXTENSIONS,
    LIBREOFFICE_EXECUTABLE_PATH,
    PDF_STANDARDS,
    POWERPOINT_EXPORT_FILTER,
    POWERPOINT_EXTENSIONS,
    PROGRESS_CONVERSION_STEP,
    PROGRESS_IMPROVEMENT_STEP,
    WORD_EXPORT_FILTER,
)
from excel_improver import ExcelImprover
from exceptions import (
    FailedToConvertException,
    FailedToLoadInputException,
    PdfixInitializeException,
)
from logger import get_logger
from pdf_improver import PdfImprover
from powerpoint_improver import PowerPointImprover
from utils_sdk import authorize_sdk
from word_improver import WordImprover

logger: logging.Logger = get_logger("app_logger")


def get_office_format(input_path: Path) -> tuple[str, type[PdfImprover]]:
    """
    Selects how a document is converted from its extension.

    Args:
        input_path (Path): Document to convert.

    Returns:
        LibreOffice PDF export filter name and the class with improvements of the converted PDF.
    """
    extension: str = input_path.suffix.lower()
    if extension in EXCEL_EXTENSIONS:
        return EXCEL_EXPORT_FILTER, ExcelImprover
    if extension in POWERPOINT_EXTENSIONS:
        return POWERPOINT_EXPORT_FILTER, PowerPointImprover
    return WORD_EXPORT_FILTER, WordImprover


def build_filter_options(standard: str) -> str:
    """
    Builds LibreOffice PDF export filter options in JSON form.

    PDF/UA compliance also forces tagged PDF. The PDF/UA part follows the PDF version
    (PDF 1.7 -> PDF/UA-1, PDF 2.0 -> PDF/UA-2).

    Args:
        standard (str): One of the keys of PDF_STANDARDS.

    Returns:
        JSON string used after "pdf:<export filter>:" in "--convert-to".
    """
    options: dict[str, dict[str, str]] = {
        "PDFUACompliance": {"type": "boolean", "value": "true"},
        "UseTaggedPDF": {"type": "boolean", "value": "true"},
        "SelectPdfVersion": {"type": "long", "value": f"{PDF_STANDARDS[standard]}"},
    }
    return json.dumps(options, separators=(",", ":"))


def build_command(input_path: Path, output_directory: Path, standard: str, export_filter: str) -> list[str]:
    """
    Builds headless LibreOffice command line that converts one document to PDF.

    Args:
        input_path (Path): Document to convert.
        output_directory (Path): Directory where LibreOffice writes "<input stem>.pdf".
        standard (str): One of the keys of PDF_STANDARDS.
        export_filter (str): LibreOffice PDF export filter name.

    Returns:
        Command line arguments.
    """
    return [
        LIBREOFFICE_EXECUTABLE_PATH.as_posix(),
        "--headless",
        "--convert-to",
        # Export filter options can be passed only together with the export filter name
        f"pdf:{export_filter}:{build_filter_options(standard)}",
        "--outdir",
        output_directory.as_posix(),
        input_path.as_posix(),
    ]


def run_libreoffice(input_path: Path, output_directory: Path, standard: str, export_filter: str) -> Path:
    """
    Converts a document to PDF with headless LibreOffice.

    Args:
        input_path (Path): Document to convert.
        output_directory (Path): Empty directory where LibreOffice writes "<input stem>.pdf".
        standard (str): One of the keys of PDF_STANDARDS.
        export_filter (str): LibreOffice PDF export filter name.

    Returns:
        Path to the PDF created by LibreOffice.

    Raises:
        FailedToLoadInputException: If LibreOffice cannot open the input document.
        FailedToConvertException: If LibreOffice fails for another reason.
    """
    command: list[str] = build_command(input_path, output_directory, standard, export_filter)
    result: subprocess.CompletedProcess[str] = subprocess.run(command, capture_output=True, text=True, check=False)
    logger.debug(f"Return code: {result.returncode}\nSTDOUT: {result.stdout}\nSTDERR: {result.stderr}")

    if result.returncode != 0:
        # Printed by LibreOffice for damaged, password protected or unsupported documents
        if "source file could not be loaded" in result.stderr:
            raise FailedToLoadInputException()
        logger.error(f"LibreOffice failed with return code {result.returncode}: {result.stderr}")
        raise FailedToConvertException()

    converted_path: Path = output_directory.joinpath(f"{input_path.stem}.pdf")
    if not converted_path.is_file():
        logger.error(f"LibreOffice finished without creating PDF: {result.stdout}\n{result.stderr}")
        raise FailedToConvertException()
    return converted_path


def convert_to_pdf(input: str, output: str, standard: str, license_name: str, license_key: str) -> None:
    """
    Converts an Office document (DOCX, XLSX, PPTX, ...) to PDF/UA using LibreOffice and adds
    what LibreOffice leaves out using PDFix SDK.

    Args:
        input (str): Path to the input document.
        output (str): Path to the output PDF document.
        standard (str): One of the keys of PDF_STANDARDS.
        license_name (str): PDFix license name (e-mail).
        license_key (str): PDFix license key.

    Raises:
        PdfixInitializeException: If PDFix SDK cannot be initialized.
        PdfixAuthorizationException, PdfixActivationException: If the license is not valid.
        FailedToLoadInputException: If LibreOffice cannot open the input document.
        FailedToConvertException: If LibreOffice fails for another reason.
        PdfixFailedToOpenException: If PDFix SDK cannot open the PDF created by LibreOffice.
        FailedToSaveOutputException: If the PDF cannot be saved to the output path.
    """
    input_path: Path = Path(input).resolve()

    output_path: Path = Path(output).resolve()

    export_filter, improver_class = get_office_format(input_path)

    pdfix: Optional[Pdfix] = GetPdfix()
    if pdfix is None:
        raise PdfixInitializeException()

    try:
        # License is checked before the conversion, so a wrong license fails fast
        authorize_sdk(pdfix, license_name, license_key)

        with tqdm(total=PROGRESS_CONVERSION_STEP + PROGRESS_IMPROVEMENT_STEP) as progress_bar:
            progress_bar.set_description("Converting")
            progress_bar.refresh()

            # LibreOffice names the output after the input, so it is written into own directory first
            with tempfile.TemporaryDirectory() as temporary_directory:
                converted_path: Path = run_libreoffice(input_path, Path(temporary_directory), standard, export_filter)

                progress_bar.update(PROGRESS_CONVERSION_STEP)
                progress_bar.set_description("Improving")
                progress_bar.refresh()

                with improver_class(pdfix, input_path, converted_path) as improver:
                    improver.improve()
                    improver.save(output_path)

            progress_bar.update(PROGRESS_IMPROVEMENT_STEP)
            progress_bar.set_description("Done")
            progress_bar.refresh()
    finally:
        pdfix.Destroy()
