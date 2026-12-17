import logging
from collections import Counter
from pathlib import Path
from typing import Callable, Iterator, Optional

from pdfixsdk import (
    PdfAnnot,
    PdfDoc,
    Pdfix,
    PdfPage,
    PdsDictionary,
    PdsObject,
    PdsStructElement,
    PdsStructTree,
    kAnnotLink,
    kPdsDictionary,
    kPdsStructChildElement,
    kPdsStructChildPageContent,
    kSaveIncremental,
)

from constants import TAG_TEXT_MAX_LENGTH
from exceptions import FailedToSaveOutputException, PdfixFailedToOpenException
from logger import get_logger
from utils import get_link_uri, get_list_numbering, read_docx_description

logger: logging.Logger = get_logger("app_logger")


class PdfImprover:
    """
    Adds to the PDF created by LibreOffice what LibreOffice leaves out, while the source document is
    still available.

    Each improvement is one method that changes the opened PDF only when the information is missing.
    The changes are saved incrementally, so the PDF written by LibreOffice stays untouched before them.
    """

    def __init__(self, pdfix: Pdfix, source_path: Path, pdf_path: Path) -> None:
        """
        Opens the PDF created by LibreOffice.

        Args:
            pdfix (Pdfix): Authorized PDFix SDK instance.
            source_path (Path): Source document (DOC, DOCX, ODT, ...) the PDF was created from.
            pdf_path (Path): PDF created by LibreOffice.

        Raises:
            PdfixFailedToOpenException: If PDFix SDK cannot open the PDF.
        """
        self.pdfix: Pdfix = pdfix
        self.source_path: Path = source_path
        self.pdf_path: Path = pdf_path
        doc: Optional[PdfDoc] = pdfix.OpenDoc(pdf_path.as_posix(), "")
        if doc is None:
            raise PdfixFailedToOpenException(pdfix)
        self.doc: PdfDoc = doc
        self.struct_tree: Optional[PdsStructTree] = doc.GetStructTree()

    def __enter__(self) -> "PdfImprover":
        return self

    def __exit__(self, *args: object) -> None:
        self.doc.Close()

    def improve(self) -> None:
        """
        Runs all improvements in a fixed order.

        Each improvement keeps what is already in the PDF and changes it only when it is missing or wrong, so
        running it on an improved PDF changes nothing. A failed improvement is logged as a warning and the
        next one runs: the PDF from LibreOffice is still a valid result.
        """
        improvements: list[Callable[[], None]] = [
            self.add_title_from_file_name,
            self.add_description_from_docx,
            self.add_link_descriptions,
            self.fix_document_language,
            self.fix_list_numbering,
        ]
        for improvement in improvements:
            try:
                improvement()
            except Exception as e:
                logger.warning(f"Improvement '{improvement.__name__}' failed: {e}")

    def save(self, output_path: Path) -> None:
        """
        Saves the PDF with the improvements appended as an incremental update.

        Args:
            output_path (Path): Where to save the PDF.

        Raises:
            FailedToSaveOutputException: If the PDF cannot be saved.
        """
        if not self.doc.Save(output_path.as_posix(), kSaveIncremental):
            logger.error(f"PDFix SDK error {self.pdfix.GetErrorType()}: {self.pdfix.GetError()}")
            raise FailedToSaveOutputException()

    def add_title_from_file_name(self) -> None:
        """
        Sets the document title to the source file name when the document has no title.

        LibreOffice writes the title only from the document properties, so a document without title
        fails PDF/UA. The file name is lost after the conversion, while a first heading stays in the PDF.
        """
        title: str = self.doc.GetInfo("Title").strip()
        if title:
            logger.debug(f"Document has title '{title}', keeping it")
            return
        new_title: str = self.source_path.stem
        if self.doc.SetInfo("Title", new_title):
            logger.info(f"Added document title from file name: '{new_title}'")

    def add_description_from_docx(self) -> None:
        """
        Sets the document subject (dc:description) to the DOCX description (Word "Comments") when the
        document has no subject.

        LibreOffice exports only the Word "Subject" as the PDF subject and drops the description.
        """
        subject: str = self.doc.GetInfo("Subject").strip()
        if subject:
            logger.debug(f"Document has subject '{subject}', keeping it")
            return
        description: str = read_docx_description(self.source_path)
        if not description:
            return
        if self.doc.SetInfo("Subject", description):
            logger.info(f"Added document subject from DOCX description: '{description}'")

    def add_link_descriptions(self) -> None:
        """
        Sets /Contents of each link annotation without one to the text of its Link tag, or to its URI.

        LibreOffice fills /Contents only from the hyperlink ScreenTip, which most documents do not have.
        PDF/UA requires an alternate description for every link annotation.
        """
        count: int = 0
        for page_index in range(self.doc.GetNumPages()):
            page: Optional[PdfPage] = self.doc.AcquirePage(page_index)
            if page is None:
                continue
            try:
                for annot_index in range(page.GetNumAnnots()):
                    annot: Optional[PdfAnnot] = page.GetAnnot(annot_index)
                    if (annot is None) or (annot.GetSubtype() != kAnnotLink):
                        continue
                    annot_dictionary: Optional[PdsDictionary] = annot.GetObject()
                    if (annot_dictionary is None) or annot_dictionary.GetText("Contents").strip():
                        continue
                    description: str = self._get_link_text(annot) or get_link_uri(annot_dictionary)
                    if description and annot_dictionary.PutString("Contents", description):
                        count += 1
            finally:
                page.Release()
        if count:
            logger.info(f"Added description to {count} link(s)")

    def fix_document_language(self) -> None:
        """
        Sets the document language to the language of most of the tagged content.

        LibreOffice writes the default language of the document as the document language and tags only
        text in another language. When most text is in another language (common in DOC files), the
        document language is wrong. Content that used the old document language gets it explicitly, so
        its language does not change.
        """
        if self.struct_tree is None:
            return
        document_language: str = self.doc.GetLang()
        # Number of marked content items per language they are in
        languages: Counter[str] = Counter()
        # Elements with own content that take the language from the document
        inheriting_elements: list[PdsStructElement] = []
        for element in self._top_level_elements():
            self._count_languages(element, document_language, True, languages, inheriting_elements)
        if not languages:
            return
        main_language: str = languages.most_common(1)[0][0]
        if (not main_language) or (main_language == document_language):
            logger.debug(f"Document language '{document_language}' matches the content")
            return
        if document_language:
            for element in inheriting_elements:
                element.SetLang(document_language)
        if self.doc.SetLang(main_language):
            logger.info(f"Changed document language from '{document_language}' to '{main_language}'")

    def fix_list_numbering(self) -> None:
        """
        Sets ListNumbering of lists with labels when it is missing or None.

        LibreOffice writes ListNumbering None on bulleted lists, but PDF/UA-2 does not allow None (or no
        ListNumbering) when list items have Lbl tags. LibreOffice writes None also for lists with letters
        (a, b, ...), so the value comes from the first label (see utils.get_list_numbering). Any other value
        is kept.
        """
        pdf_2: bool = self.doc.GetVersion() >= 20
        count: int = 0
        for element in self._all_elements():
            label: Optional[str] = self._get_first_label(element) if element.GetType(True) == "L" else None
            if label is None:
                continue
            numbering: str = get_list_numbering(label, pdf_2)
            attributes: Optional[PdsDictionary] = self._get_list_attributes(element)
            if attributes is None:
                attributes = self.doc.CreateDictObject(False)
                if attributes is None:
                    continue
                attributes.PutName("O", "List")
                if not element.AddAttrObj(attributes):
                    continue
            if attributes.GetText("ListNumbering") in ("", "None"):
                if attributes.PutName("ListNumbering", numbering):
                    count += 1
        if count:
            logger.info(f"Set ListNumbering on {count} list(s)")

    def _get_list_attributes(self, list_element: PdsStructElement) -> Optional[PdsDictionary]:
        """
        Attribute dictionary of a list with owner List.

        Args:
            list_element (PdsStructElement): L element.

        Returns:
            Attribute dictionary, None when the list has none.
        """
        for index in range(list_element.GetNumAttrObjects()):
            attribute: Optional[PdsObject] = list_element.GetAttrObject(index)
            if (attribute is None) or (attribute.GetObjectType() != kPdsDictionary):
                continue
            attributes: PdsDictionary = PdsDictionary(attribute.obj)
            if attributes.GetText("O") == "List":
                return attributes
        return None

    def _get_link_text(self, annot: PdfAnnot) -> str:
        """
        Text of the Link tag that contains the link annotation.

        Args:
            annot (PdfAnnot): Link annotation.

        Returns:
            Text with whitespace collapsed, empty when the annotation is not tagged.
        """
        if self.struct_tree is None:
            return ""
        struct_object: Optional[PdsObject] = annot.GetStructObject(False)
        if struct_object is None:
            return ""
        element: Optional[PdsStructElement] = self.struct_tree.GetStructElementFromObject(struct_object)
        if element is None:
            return ""
        return " ".join(element.GetText(TAG_TEXT_MAX_LENGTH).split())

    def _top_level_elements(self) -> Iterator[PdsStructElement]:
        """
        Children of the structure tree root.

        Yields:
            Structure elements.
        """
        if self.struct_tree is None:
            return
        for index in range(self.struct_tree.GetNumChildren()):
            child: Optional[PdsObject] = self.struct_tree.GetChildObject(index)
            element: Optional[PdsStructElement] = (
                self.struct_tree.GetStructElementFromObject(child) if child is not None else None
            )
            if element is not None:
                yield element

    def _child_elements(self, element: PdsStructElement) -> Iterator[PdsStructElement]:
        """
        Child structure elements of a structure element.

        Args:
            element (PdsStructElement): Parent element.

        Yields:
            Structure elements.
        """
        if self.struct_tree is None:
            return
        for index in range(element.GetNumChildren()):
            if element.GetChildType(index) != kPdsStructChildElement:
                continue
            child: Optional[PdsObject] = element.GetChildObject(index)
            child_element: Optional[PdsStructElement] = (
                self.struct_tree.GetStructElementFromObject(child) if child is not None else None
            )
            if child_element is not None:
                yield child_element

    def _all_elements(self) -> Iterator[PdsStructElement]:
        """
        All structure elements, depth first.

        Yields:
            Structure elements.
        """
        stack: list[PdsStructElement] = list(self._top_level_elements())[::-1]
        while stack:
            element: PdsStructElement = stack.pop()
            yield element
            stack.extend(list(self._child_elements(element))[::-1])

    def _get_first_label(self, list_element: PdsStructElement) -> Optional[str]:
        """
        Text of the first Lbl tag of the list items of a list.

        Args:
            list_element (PdsStructElement): L element.

        Returns:
            Label text, None when no list item has a Lbl tag.
        """
        for item in self._child_elements(list_element):
            if item.GetType(True) != "LI":
                continue
            for part in self._child_elements(item):
                if part.GetType(True) == "Lbl":
                    return part.GetText(TAG_TEXT_MAX_LENGTH)
        return None

    def _count_languages(
        self,
        element: PdsStructElement,
        language: str,
        inherits: bool,
        languages: Counter[str],
        inheriting_elements: list[PdsStructElement],
    ) -> None:
        """
        Counts marked content items of an element and its descendants per language.

        Args:
            element (PdsStructElement): Element to count.
            language (str): Language of the parent.
            inherits (bool): Whether the parent takes the language from the document.
            languages (Counter[str]): Number of marked content items per language, updated.
            inheriting_elements (list[PdsStructElement]): Elements with content and the language of the
                document, updated.
        """
        own_language: str = element.GetLang()
        if own_language:
            language = own_language
            inherits = False
        has_content: bool = False
        for index in range(element.GetNumChildren()):
            if element.GetChildType(index) == kPdsStructChildPageContent:
                languages[language] += 1
                has_content = True
        if has_content and inherits:
            inheriting_elements.append(element)
        for child in self._child_elements(element):
            self._count_languages(child, language, inherits, languages, inheriting_elements)
