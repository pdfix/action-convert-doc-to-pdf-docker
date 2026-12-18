# Convert Office to PDF

A Docker image that converts Word (DOCX), Excel (XLSX) and PowerPoint (PPTX) documents to accessible PDF (PDF/UA) using headless LibreOffice, then adds what LibreOffice leaves out using **PDFix SDK**. A **PDFix SDK** license is required.

## Table of Contents

- [Convert Office to PDF](#convert-office-to-pdf)
  - [Getting started](#getting-started)
  - [Usage](#usage)
  - [Commands](#commands)
  - [Arguments](#arguments)
    - [Params JSON](#params-json)
  - [How it works](#how-it-works)
  - [Exit codes](#exit-codes)
  - [Examples](#examples)
  - [Notes](#notes)
  - [Help \& support](#help--support)
  - [Licenses](#licenses)

## Getting started

You need Docker installed. The first run downloads the image and may take longer than later runs.

## Usage

Mount a folder into the container and run a subcommand:

```bash
docker run --rm -v "$(pwd)":/data -w /data pdfix/convert-doc-to-pdf:latest <command> [options]
```

## Commands

- `doc-to-pdf`: Convert a Word, Excel or PowerPoint document to PDF/UA

## Arguments

### `doc-to-pdf`

| Option | Required | Type / expected value | Description |
|---|:---:|---|---|
| `--name` | no | String (PDFix account license name) | PDFix license name |
| `--key` | no | String (PDFix account license key) | PDFix license key |
| `--input`, `-i` | yes | Path to an existing `.docx`, `.xlsx` or `.pptx` file | Input document, its extension selects the conversion |
| `--output`, `-o` | yes | Path for the output `.pdf` file in an existing directory | Output PDF |
| `--params` | yes | Path to a `.json` file | Parameters, see [Params JSON](#params-json) |

### Params JSON

`--params` is a JSON array of parameter objects with at least `name` and `value`, as PDFix Desktop writes it (see `examples/params.json`):

| Name | Required | Value | Description |
|---|:---:|---|---|
| `standard` | yes | One of: `ua1` (PDF/UA-1), `ua2` (PDF/UA-2), `ua1-a2b` (PDF/UA-1 and PDF/A-2b), `ua2-a4` (PDF/UA-2 and PDF/A-4) (Desktop default: `ua1`) | Standard of the output PDF |

```json
[
    {"name": "standard", "value": "ua1-a2b"}
]
```

## How it works

- Headless LibreOffice (Writer for DOCX, Calc for XLSX, Impress for PPTX) converts the document into a tagged PDF with PDF/UA (`ua1`, `ua2`) or PDF/A + PDF/UA, depending on `standard`.
- Tags come from the document: heading styles, lists, tables, image alternative text, hyperlinks and the document title.
- PDFix SDK then adds only what is missing and saves it as an incremental update, so the LibreOffice output is kept:
  - **Title:** a document without title gets the input file name (without extension).
  - **Subject:** the document description (Office "Comments") when the document has no subject.
  - **Link descriptions:** a link gets its ScreenTip (LibreOffice keeps it only in Word documents); a link without ScreenTip gets its text, or its address when the link is not tagged.
  - **Document language (Word):** when most of the text is in another language than the document language, the document language is changed; text in the old document language keeps it.
  - **Document language (PowerPoint):** the language of most of the text on the slides.
  - **List numbering:** lists with labels get `ListNumbering` instead of `None` or none at all, required by PDF/UA-2: `Disc` / `Unordered` (PDF 2.0) for bullets, `Decimal` / `Ordered` (PDF 2.0) for labels with a letter or digit.
  - Values already in the document are kept; running it again changes nothing.
- Microsoft fonts are not in the image; metric-compatible replacements (Carlito, Caladea, Liberation) keep the layout.
- **Checks before processing:** params file and `standard` value (14), output extension (11) and folder (12), input (13), the PDFix license (21, 22), then the conversion.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | Unexpected error (`Failed to run the program:` + traceback) |
| 10 | Failed to parse arguments. Please check the usage and try again |
| 11 | Output file must be PDF document |
| 12 | Output folder does not exist |
| 13 | Input file does not exist |
| 14 | Missing or invalid parameters |
| 20 | Failed to initialize PDFix SDK |
| 21 | Failed to activate PDFix SDK account |
| 22 | Failed to authorize PDFix SDK account |
| 23 | Failed to open converted PDF document |
| 30 | Failed to convert document to PDF |
| 31 | Failed to open input document. The document is damaged, password protected or in unsupported format |
| 32 | Failed to save PDF document |

## Examples

Convert a DOCX file to PDF/UA-1 (`params.json` with `"value": "ua1"`):

```bash
docker run --rm -v "$(pwd)":/data -w /data pdfix/convert-doc-to-pdf:latest doc-to-pdf --name "${LICENSE_NAME}" --key "${LICENSE_KEY}" -i /data/report.docx -o /data/report.pdf --params /data/params.json
```

Convert an XLSX file to PDF/UA-1 and PDF/A-2b (`params.json` as in [Params JSON](#params-json)):

```bash
docker run --rm -v "$(pwd)":/data -w /data pdfix/convert-doc-to-pdf:latest doc-to-pdf --name "${LICENSE_NAME}" --key "${LICENSE_KEY}" -i /data/report.xlsx -o /data/report.pdf --params /data/params.json
```

## Notes

- The PDF is tagged from the document structure. Set the document title, use heading styles, add alternative text to images and a ScreenTip to hyperlinks to get a valid PDF/UA.
- Older and OpenDocument formats (DOC, ODT, RTF, XLS, ODS, PPT, ODP) are converted too, but ScreenTips, the description and the language of slides are read only from DOCX, XLSX and PPTX.
- Excel: pages follow the print area and scaling of each sheet, so a wide sheet is split to several pages. Header rows are not tagged as headers. The document language is always `en-US`, because workbooks do not store the language of their text.
- PowerPoint: tags from LibreOffice are less complete than those of Word documents, so PDF/UA validation can still fail.
- DOC files lose image alternative text and link ScreenTips in LibreOffice; they cannot be added back. Save the document as DOCX for the best result.
- Layout and font fidelity is given by LibreOffice; PDFix SDK changes only metadata and tags.
- PDF/UA-2 export in LibreOffice is new and some PDF/UA-2 rules may still fail validation. Use `ua1` for the most reliable result.
- Microsoft fonts are not included. Calibri, Cambria, Arial, Times New Roman and Courier New are replaced by metric-compatible fonts (Carlito, Caladea, Liberation), so the page layout is kept.
- Error codes are listed in `config.json` `errors` (print it with the `config` command).

## Help & support

To report an issue, contact `support@pdfix.net`.

## Licenses

- [PDFix Terms](https://pdfix.net/terms)
- [LibreOffice](https://www.libreoffice.org/) (MPL-2.0)
- [Carlito](https://github.com/googlefonts/carlito), [Caladea](https://github.com/huertatipografica/Caladea) and [Liberation](https://github.com/liberationfonts) fonts (OFL-1.1)
- [DejaVu](https://dejavu-fonts.github.io/) fonts (Bitstream Vera Fonts License)

Trial versions of the PDFix SDK may apply watermarks and redact random content in the output PDF.
