from pdfixsdk import Pdfix

EC_ARG_GENERAL: int = 10
EC_ARG_OUTPUT_PDF: int = 11
EC_ARG_OUTPUT_FOLDER_NOT_EXISTS: int = 12
EC_ARG_INPUT_NOT_EXISTS: int = 13
EC_ARG_PARAMS: int = 14

EC_PDFIX_INITIALIZE: int = 20
EC_PDFIX_ACTIVATION_FAILED: int = 21
EC_PDFIX_AUTHORIZATION_FAILED: int = 22
EC_PDFIX_FAILED_TO_OPEN: int = 23

EC_LIBREOFFICE_FAILED_TO_CONVERT: int = 30
EC_LIBREOFFICE_FAILED_TO_LOAD_INPUT: int = 31
EC_FAILED_TO_SAVE_OUTPUT: int = 32

MESSAGE_ARG_GENERAL: str = "Failed to parse arguments. Please check the usage and try again."
MESSAGE_ARG_OUTPUT_PDF: str = "Output file must be PDF document."
MESSAGE_ARG_OUTPUT_FOLDER_NOT_EXISTS: str = "Output folder does not exist."
MESSAGE_ARG_INPUT_NOT_EXISTS: str = "Input file does not exist."
MESSAGE_ARG_PARAMS: str = "Missing or invalid parameters."

MESSAGE_PDFIX_INITIALIZE: str = "Failed to initialize PDFix SDK."
MESSAGE_PDFIX_ACTIVATION_FAILED: str = "Failed to activate PDFix SDK account."
MESSAGE_PDFIX_AUTHORIZATION_FAILED: str = "Failed to authorize PDFix SDK account."
MESSAGE_PDFIX_FAILED_TO_OPEN: str = "Failed to open converted PDF document."

MESSAGE_LIBREOFFICE_FAILED_TO_CONVERT: str = "Failed to convert document to PDF."
MESSAGE_LIBREOFFICE_FAILED_TO_LOAD_INPUT: str = (
    "Failed to open input document. The document is damaged, password protected or in unsupported format."
)
MESSAGE_FAILED_TO_SAVE_OUTPUT: str = "Failed to save PDF document."


class ExpectedException(BaseException):
    """
    Base exception for expected failures surfaced to the user.

    Carries an application error code and a user-facing message printed to stderr.
    """

    def __init__(self, error_code: int) -> None:
        """
        Args:
            error_code (int): Exit code returned to the caller.
        """
        self.error_code: int = error_code
        self.message: str = ""
        # Error text from PDFix SDK, logged on its own line after the message
        self.sdk_error: str = ""

    def _add_note(self, note: str) -> None:
        """
        Set the user-facing error message.

        Args:
            note (str): Message shown to the user.
        """
        self.message = note


class ArgGeneralException(ExpectedException):
    """Raised when command-line arguments cannot be parsed."""

    def __init__(self) -> None:
        """Initialize with the argument parsing error code and message."""
        super().__init__(EC_ARG_GENERAL)
        self._add_note(MESSAGE_ARG_GENERAL)


class ArgumentOutputPdfException(ExpectedException):
    """Raised when the output file is not a PDF document."""

    def __init__(self) -> None:
        """Initialize with the output extension error code and message."""
        super().__init__(EC_ARG_OUTPUT_PDF)
        self._add_note(MESSAGE_ARG_OUTPUT_PDF)


class ArgumentOutputFolderNotExistsException(ExpectedException):
    """Raised when the folder of the output file does not exist."""

    def __init__(self, path: str) -> None:
        """
        Args:
            path (str): Missing output folder.
        """
        super().__init__(EC_ARG_OUTPUT_FOLDER_NOT_EXISTS)
        self._add_note(f"{MESSAGE_ARG_OUTPUT_FOLDER_NOT_EXISTS} {path}")


class ArgumentInputNotExistsException(ExpectedException):
    """Raised when the input document does not exist."""

    def __init__(self, path: str) -> None:
        """
        Args:
            path (str): Missing input document.
        """
        super().__init__(EC_ARG_INPUT_NOT_EXISTS)
        self._add_note(f"{MESSAGE_ARG_INPUT_NOT_EXISTS} {path}")


class ArgumentParamsException(ExpectedException):
    """Raised when the params JSON file is missing, not valid or has an invalid value."""

    def __init__(self, detail: str) -> None:
        """
        Args:
            detail (str): What is wrong with the params.
        """
        super().__init__(EC_ARG_PARAMS)
        self._add_note(f"{MESSAGE_ARG_PARAMS} {detail}")


class PdfixInitializeException(ExpectedException):
    """Raised when PDFix SDK cannot be initialized."""

    def __init__(self) -> None:
        """Initialize with the SDK initialization error code and message."""
        super().__init__(EC_PDFIX_INITIALIZE)
        self._add_note(MESSAGE_PDFIX_INITIALIZE)


class PdfixException(ExpectedException):
    """Base exception for PDFix SDK failures, keeps the SDK error text."""

    def __init__(self, pdfix: Pdfix, error_code: int, message: str) -> None:
        """
        Args:
            pdfix (Pdfix): PDFix SDK instance with the last error.
            error_code (int): Exit code returned to the caller.
            message (str): Message shown to the user.
        """
        super().__init__(error_code)
        self._add_note(message.strip())
        pdfix_error_code: int = pdfix.GetErrorType()
        # PDFix SDK returns error text as bytes
        pdfix_error: bytes | str = pdfix.GetError()
        pdfix_error_text: str = (
            pdfix_error.decode("utf-8", errors="replace") if isinstance(pdfix_error, bytes) else str(pdfix_error)
        )
        self.sdk_error = f"PDFix SDK error {pdfix_error_code}: {pdfix_error_text}"


class PdfixActivationException(PdfixException):
    """Raised when the PDFix license key cannot be activated."""

    def __init__(self, pdfix: Pdfix) -> None:
        """
        Args:
            pdfix (Pdfix): PDFix SDK instance with the last error.
        """
        super().__init__(pdfix, EC_PDFIX_ACTIVATION_FAILED, MESSAGE_PDFIX_ACTIVATION_FAILED)


class PdfixAuthorizationException(PdfixException):
    """Raised when the PDFix account license name and key are not valid."""

    def __init__(self, pdfix: Pdfix) -> None:
        """
        Args:
            pdfix (Pdfix): PDFix SDK instance with the last error.
        """
        super().__init__(pdfix, EC_PDFIX_AUTHORIZATION_FAILED, MESSAGE_PDFIX_AUTHORIZATION_FAILED)


class PdfixFailedToOpenException(PdfixException):
    """Raised when PDFix SDK cannot open the PDF created by LibreOffice."""

    def __init__(self, pdfix: Pdfix) -> None:
        """
        Args:
            pdfix (Pdfix): PDFix SDK instance with the last error.
        """
        super().__init__(pdfix, EC_PDFIX_FAILED_TO_OPEN, MESSAGE_PDFIX_FAILED_TO_OPEN)


class FailedToConvertException(ExpectedException):
    """Raised when LibreOffice fails for a reason not covered by other exceptions."""

    def __init__(self) -> None:
        """Initialize with the conversion error code and message."""
        super().__init__(EC_LIBREOFFICE_FAILED_TO_CONVERT)
        self._add_note(MESSAGE_LIBREOFFICE_FAILED_TO_CONVERT)


class FailedToLoadInputException(ExpectedException):
    """Raised when LibreOffice cannot open the input document."""

    def __init__(self) -> None:
        """Initialize with the load error code and message."""
        super().__init__(EC_LIBREOFFICE_FAILED_TO_LOAD_INPUT)
        self._add_note(MESSAGE_LIBREOFFICE_FAILED_TO_LOAD_INPUT)


class FailedToSaveOutputException(ExpectedException):
    """Raised when the converted PDF cannot be saved to the output path."""

    def __init__(self) -> None:
        """Initialize with the save error code and message."""
        super().__init__(EC_FAILED_TO_SAVE_OUTPUT)
        self._add_note(MESSAGE_FAILED_TO_SAVE_OUTPUT)
