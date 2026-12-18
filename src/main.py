import argparse
import logging
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from constants import CONFIG_FILE, PDF_STANDARDS
from doc_to_pdf import convert_to_pdf
from exceptions import (
    EC_ARG_GENERAL,
    MESSAGE_ARG_GENERAL,
    ArgumentInputNotExistsException,
    ArgumentOutputFolderNotExistsException,
    ArgumentOutputPdfException,
    ArgumentParamsException,
    ExpectedException,
)
from image_update import DockerImageContainerUpdateChecker
from logger import get_logger
from params_parser import ParamsParser

logger: logging.Logger = get_logger("app_logger")


def set_arguments(
    parser: argparse.ArgumentParser,
    names: list[str],
    required_output: bool = True,
    output_help: str = "",
) -> None:
    """
    Set arguments for the parser based on the provided names and options.

    Args:
        parser (argparse.ArgumentParser): The argument parser to set arguments for.
        names (list[str]): List of argument names to set.
        required_output (bool): Whether the output argument is required. Defaults to True.
        output_help (str): Help shown for output argument. Defaults to "".
    """
    for name in names:
        match name:
            case "input":
                parser.add_argument(
                    "--input", "-i", type=str, required=True, help="The input document (DOCX, XLSX, PPTX, ...)"
                )
            case "key":
                parser.add_argument("--key", type=str, default="", nargs="?", help="PDFix license key.")
            case "name":
                parser.add_argument("--name", type=str, default="", nargs="?", help="PDFix license name.")
            case "output":
                parser.add_argument("--output", "-o", type=str, required=required_output, help=output_help)
            case "params":
                parser.add_argument(
                    "--params",
                    type=str,
                    required=True,
                    help="Path to JSON file with parameters: standard.",
                )


def run_config_subcommand(args) -> None:
    get_pdfix_config(args.output)


def get_pdfix_config(path: str) -> None:
    """
    If Path is not provided, output content of config.
    If Path is provided, copy config to destination path.

    Args:
        path (string): Destination path for config.json file
    """
    config_path: Path = Path(__file__).parent.parent.joinpath(CONFIG_FILE).resolve()

    with open(config_path, "r", encoding="utf-8") as file:
        if path is None:
            print(file.read())
        else:
            with open(path, "w") as out:
                out.write(file.read())


def read_params(params_path: str) -> dict[str, Any]:
    """
    Read the params JSON file into a dictionary of param name and value.

    Args:
        params_path (str): Path to params JSON file.

    Returns:
        Param values by name.
    """
    params_parser = ParamsParser(params_path, [])
    params_parser.parse()
    return params_parser.params


def check_standard(params: dict[str, Any]) -> str:
    """
    PDF standard of the output from params.

    Args:
        params (dict[str, Any]): Params from the params JSON file.

    Returns:
        One of the keys of PDF_STANDARDS.
    """
    try:
        standard: str = str(params["standard"])
    except KeyError:
        raise ArgumentParamsException("Missing parameter 'standard'.")
    if standard not in PDF_STANDARDS:
        raise ArgumentParamsException(f"Parameter 'standard' must be one of: {', '.join(PDF_STANDARDS)}.")
    return standard


def run_doc_to_pdf_subcommand(args) -> None:
    params: dict[str, Any] = read_params(args.params)
    standard: str = check_standard(params)
    doc_to_pdf(args.name, args.key, args.input, args.output, standard)


# @KA:action pdfix_convert_doc_to_pdf_libreoffice
# @KA:desc Converts a Word document to an accessible PDF (PDF/UA) using LibreOffice. The PDF is
# tagged from the structure of the document: heading styles, lists, tables, images with alternative
# text, hyperlinks and the document title. PDFix SDK then adds what LibreOffice leaves out: a title,
# link descriptions, the document language and the description. The input file is not changed, the
# PDF is saved as the output file.
# @KA:context Run when you have the source Word document and need an accessible PDF from it.
# The result is only as accessible as the document: set the document title, use heading styles,
# add alternative text to images and a ScreenTip to hyperlinks before converting. Runs locally in
# Docker, nothing leaves your computer; the first run downloads the image and takes longer.
# @KA:param input_doc
# @KA:desc Word document to convert. PDFix Desktop offers DOCX files. Only word processing
# documents are supported; for spreadsheets and presentations use the Excel and PowerPoint actions.
# Password-protected documents are not supported.
# @KA:problem "Input file does not exist." (error 13)
# @KA:solution The file shown in the message was not found. Select an existing document.
# @KA:problem "Failed to open input document." (error 31)
# @KA:solution The document is damaged, password-protected or not a word processing document.
# Open it in Word, remove the password or save it again as DOCX, and run the action again.
# @KA:param output_pdf
# @KA:desc Where the PDF is saved. It must have the `.pdf` extension and the folder must already
# exist; an existing file with the same name is overwritten.
# @KA:problem "Output file must be PDF document." (error 11)
# @KA:solution Use an output file name with the `.pdf` extension.
# @KA:problem "Output folder does not exist." (error 12)
# @KA:solution Create the folder shown in the message or select another output file.
# @KA:param standard
# @KA:desc Standard of the output PDF. **PDF/UA-1** (default) gives the most reliable result.
# **PDF/UA-2** creates PDF 2.0; LibreOffice support for it is new and some PDF/UA-2 rules may
# still fail validation. The PDF/A variants also make the PDF suitable for archiving (PDF/A-2b
# with PDF/UA-1, PDF/A-4 with PDF/UA-2).
# @KA:problem The PDF/UA-2 output fails some PDF/UA-2 validation rules.
# @KA:solution Convert with **PDF/UA-1** if PDF/UA-2 is not required, or fix the reported
# problems in the PDF with PDFix actions.
# @KA:logic Conversion
# @KA:desc LibreOffice opens the document and exports it as a tagged PDF with PDF/UA
# compliance switched on. Tags come from the document: heading styles become headings,
# lists, tables and images become list, table and figure tags, image alternative text
# and hyperlink ScreenTips are kept, and the document title is used as the PDF title.
# Problems in the document (no title, images without alternative text, text formatted to
# look like headings without heading styles) stay in the PDF.
# @KA:problem PDF/UA validation reports missing title, alternative text or link description.
# @KA:solution Fix it in the Word document and convert again, or fix the PDF with PDFix
# actions.
# @KA:logic Improvements
# @KA:desc After LibreOffice, PDFix SDK adds only what is missing and keeps everything LibreOffice
# wrote. A document without title gets the file name of the Word document as title. A link
# without ScreenTip gets its text (or its address) as description. When most of the text is in
# another language than the document language, the document language is changed and the rest
# of the text keeps its language. The Word description ("Comments") becomes the PDF subject when
# the document has no subject. Bulleted lists get a list numbering required by PDF/UA-2. DOC files
# lose image alternative text and link ScreenTips in LibreOffice and these cannot be added back.
# @KA:problem PDF/UA validation reports missing alternative text in a PDF from a DOC file.
# @KA:solution Save the document as DOCX in Word and convert it again, or add alternative text
# with PDFix actions.
# @KA:logic PDFix license
# @KA:desc The license name and key from PDFix Desktop are used to authorize PDFix SDK. Without a
# license the trial is used, which adds watermarks and may redact random content in the output PDF.
# @KA:problem "Failed to authorize PDFix SDK account." (error 22) or "Failed to activate PDFix SDK
# account." (error 21)
# @KA:solution The license name or key is not valid. Check the license in PDFix Desktop settings.
# @KA:logic Fonts
# @KA:desc Microsoft fonts are not included. Calibri, Cambria, Arial, Times New Roman and
# Courier New are replaced by fonts with the same character widths (Carlito, Caladea,
# Liberation), so the page layout is kept but the font names in the PDF differ. Other
# missing fonts are replaced by DejaVu fonts, which can change the layout.
# @KA:logic Conversion failed
# @KA:desc When LibreOffice cannot convert the document, the action stops and no PDF is
# created. The log shows the LibreOffice output.
# @KA:problem "Failed to convert document to PDF." (error 30)
# @KA:solution Open the document in Word, save it again as DOCX and run the action again.
# @KA:problem "Failed to save PDF document." (error 32)
# @KA:solution The output file cannot be written, for example it is open in another
# application or the folder is read-only. Close the file or select another output file.
# @KA:action pdfix_convert_excel_to_pdf_libreoffice
# @KA:desc Converts an Excel workbook to an accessible PDF (PDF/UA) using LibreOffice. Every sheet
# becomes a tagged table, with its images, charts and hyperlinks. PDFix SDK then adds what LibreOffice
# leaves out: a title, link descriptions and the description. The input file is not changed, the PDF
# is saved as the output file.
# @KA:context Run when you have the source Excel workbook and need an accessible PDF from it.
# The result is only as accessible as the workbook: set the document title and add alternative text to
# images and charts before converting. Runs locally in Docker, nothing leaves your computer; the first
# run downloads the image and takes longer.
# @KA:param input_doc
# @KA:desc Excel workbook (XLSX) to convert. Password-protected workbooks are not supported.
# @KA:problem "Input file does not exist." (error 13)
# @KA:solution The file shown in the message was not found. Select an existing document.
# @KA:problem "Failed to open input document." (error 31)
# @KA:solution The document is damaged, password-protected or not an Excel workbook.
# Open it in Excel, remove the password or save it again as XLSX, and run the action again.
# @KA:param output_pdf
# @KA:desc Where the PDF is saved. It must have the `.pdf` extension and the folder must already
# exist; an existing file with the same name is overwritten.
# @KA:problem "Output file must be PDF document." (error 11)
# @KA:solution Use an output file name with the `.pdf` extension.
# @KA:problem "Output folder does not exist." (error 12)
# @KA:solution Create the folder shown in the message or select another output file.
# @KA:param standard
# @KA:desc Standard of the output PDF. **PDF/UA-1** (default) gives the most reliable result.
# **PDF/UA-2** creates PDF 2.0; LibreOffice support for it is new and some PDF/UA-2 rules may
# still fail validation. The PDF/A variants also make the PDF suitable for archiving (PDF/A-2b
# with PDF/UA-1, PDF/A-4 with PDF/UA-2).
# @KA:problem The PDF/UA-2 output fails some PDF/UA-2 validation rules.
# @KA:solution Convert with **PDF/UA-1** if PDF/UA-2 is not required, or fix the reported
# problems in the PDF with PDFix actions.
# @KA:logic Conversion
# @KA:desc LibreOffice opens the workbook and exports it as a tagged PDF with PDF/UA compliance switched
# on. Pages follow the print settings of each sheet: print area, scaling, orientation and page breaks.
# All table cells are tagged as data cells, header rows are not recognized.
# @KA:problem A wide sheet is split to several pages.
# @KA:solution Set the print area and scaling (for example fit all columns on one page) in Excel and
# convert again.
# @KA:problem PDF/UA validation reports missing alternative text.
# @KA:solution Add alternative text to the images and charts in the Excel workbook and convert again, or
# fix the PDF with PDFix actions.
# @KA:logic Improvements
# @KA:desc After LibreOffice, PDFix SDK adds only what is missing and keeps everything LibreOffice
# wrote. A workbook without title gets its file name as title. A link gets its ScreenTip from the
# workbook as description, or its text (or its address) when it has none. The description ("Comments")
# becomes the PDF subject when the workbook has no subject.
# @KA:problem The document language of the PDF is wrong.
# @KA:solution Excel workbooks do not store the language of their text, so LibreOffice writes its default
# (en-US). Set the document language with PDFix actions.
# @KA:logic PDFix license
# @KA:desc The license name and key from PDFix Desktop are used to authorize PDFix SDK. Without a
# license the trial is used, which adds watermarks and may redact random content in the output PDF.
# @KA:problem "Failed to authorize PDFix SDK account." (error 22) or "Failed to activate PDFix SDK
# account." (error 21)
# @KA:solution The license name or key is not valid. Check the license in PDFix Desktop settings.
# @KA:logic Fonts
# @KA:desc Microsoft fonts are not included. Calibri, Cambria, Arial, Times New Roman and
# Courier New are replaced by fonts with the same character widths (Carlito, Caladea,
# Liberation), so the page layout is kept but the font names in the PDF differ. Other
# missing fonts are replaced by DejaVu fonts, which can change the layout.
# @KA:logic Conversion failed
# @KA:desc When LibreOffice cannot convert the document, the action stops and no PDF is
# created. The log shows the LibreOffice output.
# @KA:problem "Failed to convert document to PDF." (error 30)
# @KA:solution Open the document in Excel, save it again as XLSX and run the action again.
# @KA:problem "Failed to save PDF document." (error 32)
# @KA:solution The output file cannot be written, for example it is open in another
# application or the folder is read-only. Close the file or select another output file.
# @KA:action pdfix_convert_powerpoint_to_pdf_libreoffice
# @KA:desc Converts a PowerPoint presentation to an accessible PDF (PDF/UA) using LibreOffice. Every
# slide becomes one page, tagged from its titles, lists, tables, images and hyperlinks. PDFix SDK then
# adds what LibreOffice leaves out: a title, link descriptions, the document language, list numbering
# and the description. The input file is not changed, the PDF is saved as the output file.
# @KA:context Run when you have the source PowerPoint presentation and need an accessible PDF from it.
# The result is only as accessible as the presentation: set the document title, give every slide a
# title and add alternative text to images before converting. Runs locally in Docker, nothing leaves
# your computer; the first run downloads the image and takes longer.
# @KA:param input_doc
# @KA:desc PowerPoint presentation (PPTX) to convert. Password-protected presentations are not
# supported.
# @KA:problem "Input file does not exist." (error 13)
# @KA:solution The file shown in the message was not found. Select an existing document.
# @KA:problem "Failed to open input document." (error 31)
# @KA:solution The document is damaged, password-protected or not a PowerPoint presentation.
# Open it in PowerPoint, remove the password or save it again as PPTX, and run the action again.
# @KA:param output_pdf
# @KA:desc Where the PDF is saved. It must have the `.pdf` extension and the folder must already
# exist; an existing file with the same name is overwritten.
# @KA:problem "Output file must be PDF document." (error 11)
# @KA:solution Use an output file name with the `.pdf` extension.
# @KA:problem "Output folder does not exist." (error 12)
# @KA:solution Create the folder shown in the message or select another output file.
# @KA:param standard
# @KA:desc Standard of the output PDF. **PDF/UA-1** (default) gives the most reliable result.
# **PDF/UA-2** creates PDF 2.0; LibreOffice support for it is new and some PDF/UA-2 rules may
# still fail validation. The PDF/A variants also make the PDF suitable for archiving (PDF/A-2b
# with PDF/UA-1, PDF/A-4 with PDF/UA-2).
# @KA:problem The PDF/UA-2 output fails some PDF/UA-2 validation rules.
# @KA:solution Convert with **PDF/UA-1** if PDF/UA-2 is not required, or fix the reported
# problems in the PDF with PDFix actions.
# @KA:logic Conversion
# @KA:desc LibreOffice opens the presentation and exports it as a tagged PDF with PDF/UA compliance
# switched on. Slide titles become headings, lists, tables and images become list, table and figure
# tags and image alternative text is kept.
# @KA:problem PDF/UA validation reports problems in the converted PDF.
# @KA:solution Tags of presentations from LibreOffice are less complete than those of Word documents. Add
# missing alternative text in PowerPoint and convert again, and fix the rest with PDFix actions.
# @KA:logic Improvements
# @KA:desc After LibreOffice, PDFix SDK adds only what is missing and keeps everything LibreOffice
# wrote. A presentation without title gets its file name as title. A link gets its ScreenTip from the
# presentation as description, or its text (or its address) when it has none. The document language is
# set to the language of most of the text on the slides. Lists get the list numbering required by
# PDF/UA-2. The description ("Comments") becomes the PDF subject when the presentation has no subject.
# @KA:logic PDFix license
# @KA:desc The license name and key from PDFix Desktop are used to authorize PDFix SDK. Without a
# license the trial is used, which adds watermarks and may redact random content in the output PDF.
# @KA:problem "Failed to authorize PDFix SDK account." (error 22) or "Failed to activate PDFix SDK
# account." (error 21)
# @KA:solution The license name or key is not valid. Check the license in PDFix Desktop settings.
# @KA:logic Fonts
# @KA:desc Microsoft fonts are not included. Calibri, Cambria, Arial, Times New Roman and
# Courier New are replaced by fonts with the same character widths (Carlito, Caladea,
# Liberation), so the page layout is kept but the font names in the PDF differ. Other
# missing fonts are replaced by DejaVu fonts, which can change the layout.
# @KA:logic Conversion failed
# @KA:desc When LibreOffice cannot convert the document, the action stops and no PDF is
# created. The log shows the LibreOffice output.
# @KA:problem "Failed to convert document to PDF." (error 30)
# @KA:solution Open the document in PowerPoint, save it again as PPTX and run the action again.
# @KA:problem "Failed to save PDF document." (error 32)
# @KA:solution The output file cannot be written, for example it is open in another
# application or the folder is read-only. Close the file or select another output file.
def doc_to_pdf(license_name: str, license_key: str, input_path: str, output_path: str, standard: str) -> None:
    """
    Converts Word, Excel or PowerPoint document to PDF document.

    Args:
        license_name (str): PDFix license name (e-mail).
        license_key (str): PDFix license key.
        input_path (str): Path to input document.
        output_path (str): Path to output PDF document.
        standard (str): PDF standard of the output.
    """
    if not output_path.lower().endswith(".pdf"):
        raise ArgumentOutputPdfException()

    output_folder: Path = Path(output_path).resolve().parent
    if not output_folder.is_dir():
        raise ArgumentOutputFolderNotExistsException(output_folder.as_posix())

    input_file: Path = Path(input_path).resolve()
    if not input_file.is_file():
        raise ArgumentInputNotExistsException(input_file.as_posix())

    convert_to_pdf(input_path, output_path, standard, license_name, license_key)


def main() -> None:
    """Parse CLI arguments and run the selected subcommand."""
    parser = argparse.ArgumentParser()

    subparsers = parser.add_subparsers(title="Commands", dest="command", required=True)

    # Config subcommand
    config_parser = subparsers.add_parser("config", help="Save the default configuration file")
    set_arguments(
        config_parser,
        ["output"],
        False,
        "Output to save the config JSON file. Application output is used if not provided",
    )
    config_parser.set_defaults(func=run_config_subcommand)

    # Doc to pdf subcommand
    doc_to_pdf_parser = subparsers.add_parser(
        "doc-to-pdf",
        help="Convert Word, Excel or PowerPoint document to PDF/UA document.",
    )
    set_arguments(doc_to_pdf_parser, ["name", "key", "input", "output", "params"], True, "Output PDF file")
    doc_to_pdf_parser.set_defaults(func=run_doc_to_pdf_subcommand)

    # Parse arguments
    try:
        args = parser.parse_args()
    except ExpectedException as e:
        logger.error(e.message)
        sys.exit(e.error_code)
    except SystemExit as e:
        if e.code != 0:
            logger.error(MESSAGE_ARG_GENERAL)
            sys.exit(EC_ARG_GENERAL)
        # This happens when --help is used, exit gracefully
        sys.exit(0)
    except Exception as e:
        logger.error("Failed to run the program:")
        logger.exception(e)
        sys.exit(1)

    if hasattr(args, "func"):
        # Check for updates only when help is not checked
        update_checker = DockerImageContainerUpdateChecker()
        # Check it in separate thread not to be delayed when there is slow or no internet connection
        update_thread = threading.Thread(target=update_checker.check_for_image_updates)
        update_thread.start()

        # Measure the time it takes to make all requests
        start_time = time.time()  # Record the start time
        current_time = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        logger.info(f"Processing started at: {current_time}")

        # Run subcommand
        try:
            args.func(args)
        except ExpectedException as e:
            logger.error(e.message)
            if e.sdk_error:
                logger.error(e.sdk_error)
            sys.exit(e.error_code)
        except Exception as e:
            # not expected exception -> print stack trace and what exception happened
            logger.error("Failed to run the program:")
            logger.exception(e)
            sys.exit(1)
        finally:
            end_time = time.time()  # Record the end time
            elapsed_time = end_time - start_time  # Calculate the elapsed time
            current_time = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            logger.info(f"Processing finished at: {current_time}. Elapsed time: {elapsed_time:.2f} seconds")

            # Make sure to let update thread finish before exiting
            update_thread.join()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
