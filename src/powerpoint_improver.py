import logging
from typing import Callable

from constants import PPTX_SLIDES_PATH
from logger import get_logger
from pdf_improver import PdfImprover
from utils import read_pptx_language, read_pptx_link_texts, read_screentips

logger: logging.Logger = get_logger("app_logger")


class PowerPointImprover(PdfImprover):
    """
    Improvements of a PDF created from a presentation (LibreOffice Impress).
    """

    def get_improvements(self) -> list[Callable[[], None]]:
        # ScreenTips go first, other links get their text
        return [
            self.add_link_screentips,
            self.add_link_texts,
            *super().get_improvements(),
            self.set_language_from_slides,
        ]

    def add_link_screentips(self) -> None:
        """
        Sets /Contents of link annotations to the hyperlink ScreenTips of the PPTX document.

        LibreOffice Impress drops ScreenTips, unlike LibreOffice Writer.
        """
        self._add_source_link_descriptions(read_screentips(self.source_path, PPTX_SLIDES_PATH))

    def add_link_texts(self) -> None:
        """
        Sets /Contents of link annotations without ScreenTip to the hyperlink texts of the PPTX document.

        LibreOffice Impress does not connect link annotations to their Link tags, so the text cannot be read
        from the PDF.
        """
        self._add_source_link_descriptions(read_pptx_link_texts(self.source_path))

    def set_language_from_slides(self) -> None:
        """
        Sets the document language to the language of most of the text on the slides of the PPTX document.

        PPTX has a language on each piece of text and none for the presentation. LibreOffice Impress writes
        its own default language (en-US) to the PDF and does not tag the languages of the text.
        """
        language: str = read_pptx_language(self.source_path)
        document_language: str = self.doc.GetLang()
        if (not language) or (language == document_language):
            return
        if self.doc.SetLang(language):
            logger.info(f"Changed document language from '{document_language}' to '{language}'")
