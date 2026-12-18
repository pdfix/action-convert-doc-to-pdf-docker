import re
import zipfile
from collections import Counter
from itertools import groupby
from pathlib import Path, PurePosixPath
from typing import Iterator, Optional
from xml.etree import ElementTree

from pdfixsdk import PdsDictionary

from constants import (
    OOXML_CORE_PROPERTIES_PATH,
    OOXML_DESCRIPTION_TAG,
    OOXML_RELATIONSHIP_ID_ATTRIBUTE,
    PPTX_LINK_TAG,
    PPTX_PARAGRAPH_TAG,
    PPTX_RUN_PROPERTIES_TAG,
    PPTX_RUN_TAG,
    PPTX_SLIDES_PATH,
    PPTX_TEXT_TAG,
)


def get_link_uri(annot_dictionary: PdsDictionary) -> str:
    """
    URI of a link annotation with a URI action.

    Args:
        annot_dictionary (PdsDictionary): Link annotation dictionary.

    Returns:
        URI, empty when the link has no URI action.
    """
    action: Optional[PdsDictionary] = annot_dictionary.GetDictionary("A")
    if action is None:
        return ""
    return action.GetText("URI").strip()


def read_ooxml_description(source_path: Path) -> str:
    """
    Description (Office "Comments") from the core properties of a DOCX, XLSX or PPTX document.

    The format is detected from the content: Desktop renames every input to the extension of the
    action, so a DOC file can have the .docx extension too.

    Args:
        source_path (Path): Source document.

    Returns:
        Description, empty for other formats or when the document has none.
    """
    if not zipfile.is_zipfile(source_path):
        return ""
    with zipfile.ZipFile(source_path) as archive:
        if OOXML_CORE_PROPERTIES_PATH not in archive.namelist():
            return ""
        root: ElementTree.Element = ElementTree.fromstring(archive.read(OOXML_CORE_PROPERTIES_PATH))
    description: Optional[ElementTree.Element] = root.find(OOXML_DESCRIPTION_TAG)
    if (description is None) or (description.text is None):
        return ""
    return re.sub(r"\s+", " ", description.text).strip()


def normalize_uri(uri: str) -> str:
    """
    URI for comparing links of the source document and the PDF.

    Args:
        uri (str): URI. LibreOffice adds "/" to an address without path.

    Returns:
        URI without trailing "/".
    """
    return uri.strip().rstrip("/")


def read_screentips(source_path: Path, parts_path: str) -> dict[str, str]:
    """
    Hyperlink ScreenTips of an XLSX or PPTX document.

    Args:
        source_path (Path): Source document.
        parts_path (str): Folder in the document with the sheets or slides.

    Returns:
        ScreenTip by URI (see normalize_uri), empty for other formats. A URI with different ScreenTips is left
        out, because its links cannot be told apart.
    """
    screentips: dict[str, set[str]] = {}
    for root, targets in _read_parts(source_path, parts_path):
        for element in root.iter():
            uri: str = targets.get(element.get(OOXML_RELATIONSHIP_ID_ATTRIBUTE, ""), "")
            screentip: str = element.get("tooltip", "").strip()
            if uri and screentip:
                screentips.setdefault(uri, set()).add(screentip)
    return _get_unambiguous(screentips)


def read_pptx_link_texts(source_path: Path) -> dict[str, str]:
    """
    Texts of the hyperlinks on the slides of a PPTX document.

    Args:
        source_path (Path): Source document.

    Returns:
        Text by URI (see normalize_uri), empty for other formats. A URI with different texts is left out,
        because its links cannot be told apart.
    """
    texts: dict[str, set[str]] = {}
    for root, targets in _read_parts(source_path, PPTX_SLIDES_PATH):
        for paragraph in root.iter(PPTX_PARAGRAPH_TAG):
            # Text of one link can be split to more runs, for example by formatting
            for uri, runs in groupby(paragraph.iter(PPTX_RUN_TAG), lambda run: _get_run_uri(run, targets)):
                text: str = " ".join("".join(run.findtext(PPTX_TEXT_TAG, "") for run in runs).split())
                if uri and text:
                    texts.setdefault(uri, set()).add(text)
    return _get_unambiguous(texts)


def read_pptx_language(source_path: Path) -> str:
    """
    Language of most of the text on the slides of a PPTX document.

    Args:
        source_path (Path): Source document.

    Returns:
        Language, for example "sk-SK", empty for other formats or when the text has no language.
    """
    # Number of characters per language
    languages: Counter[str] = Counter()
    for root, _ in _read_parts(source_path, PPTX_SLIDES_PATH):
        for run in root.iter(PPTX_RUN_TAG):
            properties: Optional[ElementTree.Element] = run.find(PPTX_RUN_PROPERTIES_TAG)
            language: str = properties.get("lang", "") if properties is not None else ""
            text: str = run.findtext(PPTX_TEXT_TAG, "").strip()
            if language and text:
                languages[language] += len(text)
    return languages.most_common(1)[0][0] if languages else ""


def _read_parts(source_path: Path, parts_path: str) -> Iterator[tuple[ElementTree.Element, dict[str, str]]]:
    """
    Sheets of an XLSX or slides of a PPTX document.

    Args:
        source_path (Path): Source document, nothing is read from other formats.
        parts_path (str): Folder in the document with the sheets or slides.

    Yields:
        XML of the sheet or slide and its link targets (see normalize_uri) by relationship id.
    """
    if not zipfile.is_zipfile(source_path):
        return
    with zipfile.ZipFile(source_path) as archive:
        names: list[str] = archive.namelist()
        for part in [PurePosixPath(name) for name in names]:
            if (part.parent.as_posix() != parts_path) or (part.suffix != ".xml"):
                continue
            targets: dict[str, str] = {}
            relationships_name: str = f"{parts_path}/_rels/{part.name}.rels"
            if relationships_name in names:
                for item in ElementTree.fromstring(archive.read(relationships_name)):
                    targets[item.get("Id", "")] = normalize_uri(item.get("Target", ""))
            yield ElementTree.fromstring(archive.read(part.as_posix())), targets


def _get_run_uri(run: ElementTree.Element, targets: dict[str, str]) -> str:
    """
    URI of the hyperlink of a text run in a PPTX document.

    Args:
        run (ElementTree.Element): Text run.
        targets (dict[str, str]): Link targets by relationship id.

    Returns:
        URI, empty when the run is not a hyperlink.
    """
    link: Optional[ElementTree.Element] = run.find(f"{PPTX_RUN_PROPERTIES_TAG}/{PPTX_LINK_TAG}")
    return targets.get(link.get(OOXML_RELATIONSHIP_ID_ATTRIBUTE, ""), "") if link is not None else ""


def _get_unambiguous(values: dict[str, set[str]]) -> dict[str, str]:
    """
    Keeps only keys with one value.

    Args:
        values (dict[str, set[str]]): Values by key.

    Returns:
        Value by key.
    """
    return {key: items.copy().pop() for key, items in values.items() if len(items) == 1}


def get_list_numbering(label: str, pdf_2: bool) -> str:
    """
    ListNumbering value of a list from the label of its first item.

    Args:
        label (str): Text of the first Lbl tag, for example "1.", "a)", "i.", "•".
        pdf_2 (bool): Whether the document is PDF 2.0 (has the Unordered value).

    Returns:
        Decimal for digits, LowerRoman or UpperRoman for a first label i or I, LowerAlpha or UpperAlpha for
        letters, otherwise Unordered (PDF 2.0) or Disc.
    """
    text: str = "".join(character for character in label if character.isalnum())
    if not text:
        return "Unordered" if pdf_2 else "Disc"
    if text.isdigit():
        return "Decimal"
    # The first label of a letter list is "a", so "i" starts a roman list
    if text in ("i", "I"):
        return "LowerRoman" if text.islower() else "UpperRoman"
    if text.isalpha():
        return "LowerAlpha" if text.islower() else "UpperAlpha"
    return "Decimal"
