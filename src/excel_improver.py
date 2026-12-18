from typing import Callable

from constants import XLSX_SHEETS_PATH
from pdf_improver import PdfImprover
from utils import read_screentips


class ExcelImprover(PdfImprover):
    """
    Improvements of a PDF created from a spreadsheet (LibreOffice Calc).
    """

    def get_improvements(self) -> list[Callable[[], None]]:
        # ScreenTips go first, other links get their text
        return [self.add_link_screentips, *super().get_improvements()]

    def add_link_screentips(self) -> None:
        """
        Sets /Contents of link annotations to the hyperlink ScreenTips of the XLSX document.

        LibreOffice Calc drops ScreenTips, unlike LibreOffice Writer.
        """
        self._add_source_link_descriptions(read_screentips(self.source_path, XLSX_SHEETS_PATH))
