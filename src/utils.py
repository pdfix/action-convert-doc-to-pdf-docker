import re
import zipfile
from pathlib import Path
from typing import Optional
from xml.etree import ElementTree

from pdfixsdk import PdsDictionary

from constants import DOCX_CORE_PROPERTIES_PATH, DOCX_DESCRIPTION_TAG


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


def read_docx_description(source_path: Path) -> str:
    """
    Description (Word "Comments") from the core properties of a DOCX document.

    The format is detected from the content: Desktop renames every input to .docx, so a DOC file can
    have the .docx extension too.

    Args:
        source_path (Path): Source document.

    Returns:
        Description, empty for other formats or when the document has none.
    """
    if not zipfile.is_zipfile(source_path):
        return ""
    with zipfile.ZipFile(source_path) as archive:
        if DOCX_CORE_PROPERTIES_PATH not in archive.namelist():
            return ""
        root: ElementTree.Element = ElementTree.fromstring(archive.read(DOCX_CORE_PROPERTIES_PATH))
    description: Optional[ElementTree.Element] = root.find(DOCX_DESCRIPTION_TAG)
    if (description is None) or (description.text is None):
        return ""
    return re.sub(r"\s+", " ", description.text).strip()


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
