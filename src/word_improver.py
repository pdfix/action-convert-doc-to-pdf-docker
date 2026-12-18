import logging
from collections import Counter
from typing import Callable

from pdfixsdk import PdsStructElement, kPdsStructChildPageContent

from logger import get_logger
from pdf_improver import PdfImprover

logger: logging.Logger = get_logger("app_logger")


class WordImprover(PdfImprover):
    """
    Improvements of a PDF created from a word processing document (LibreOffice Writer).
    """

    def get_improvements(self) -> list[Callable[[], None]]:
        return [*super().get_improvements(), self.fix_document_language]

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
