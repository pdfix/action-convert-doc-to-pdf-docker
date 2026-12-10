# Word to PDF

A Docker image that converts Word documents (DOC, DOCX) and other word processing documents (ODT, RTF, ...) to accessible PDF (PDF/UA) using headless LibreOffice.

## Table of Contents

- [Word to PDF](#word-to-pdf)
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

- `doc-to-pdf`: Convert a word processing document to PDF/UA

## Arguments

### `doc-to-pdf`

| Option | Required | Type / expected value | Description |
|---|:---:|---|---|
| `--input`, `-i` | yes | Path to an existing `.docx`, `.doc`, `.odt`, `.rtf`, ... file | Input document |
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

- LibreOffice Writer (headless) converts DOC, DOCX, ODT or RTF into a tagged PDF with PDF/UA (`ua1`, `ua2`) or PDF/A + PDF/UA, depending on `standard`.
- Tags come from the document: heading styles, lists, tables, image alternative text, hyperlink ScreenTips and the document title.
- Microsoft fonts are not in the image; metric-compatible replacements (Carlito, Caladea, Liberation) keep the layout.
- **Checks before processing:** params file and `standard` value (14), output extension (11) and folder (12), input (13), then the conversion.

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
| 30 | Failed to convert document to PDF |
| 31 | Failed to open input document. The document is damaged, password protected or in unsupported format |
| 32 | Failed to save PDF document |

## Examples

Convert a DOCX file to PDF/UA-1 (`params.json` with `"value": "ua1"`):

```bash
docker run --rm -v "$(pwd)":/data -w /data pdfix/convert-doc-to-pdf:latest doc-to-pdf -i /data/report.docx -o /data/report.pdf --params /data/params.json
```

Convert a DOC file to PDF/UA-1 and PDF/A-2b (`params.json` as in [Params JSON](#params-json)):

```bash
docker run --rm -v "$(pwd)":/data -w /data pdfix/convert-doc-to-pdf:latest doc-to-pdf -i /data/report.doc -o /data/report.pdf --params /data/params.json
```

## Notes

- The PDF is tagged from the document structure. Set the document title, use heading styles, add alternative text to images and a ScreenTip to hyperlinks to get a valid PDF/UA.
- PDF/UA-2 export in LibreOffice is new and some PDF/UA-2 rules may still fail validation. Use `ua1` for the most reliable result.
- Microsoft fonts are not included. Calibri, Cambria, Arial, Times New Roman and Courier New are replaced by metric-compatible fonts (Carlito, Caladea, Liberation), so the page layout is kept.
- Error codes are listed in `config.json` `errors` (print it with the `config` command).

## Help & support

To report an issue, contact `support@pdfix.net`.

## Licenses

- [LibreOffice](https://www.libreoffice.org/) (MPL-2.0)
- [Carlito](https://github.com/googlefonts/carlito), [Caladea](https://github.com/huertatipografica/Caladea) and [Liberation](https://github.com/liberationfonts) fonts (OFL-1.1)
- [DejaVu](https://dejavu-fonts.github.io/) fonts (Bitstream Vera Fonts License)
