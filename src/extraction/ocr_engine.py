from contextlib import contextmanager
import logging
import os
import sys

from src.utils.config import config


logger = logging.getLogger("ReceiptScanner")


@contextmanager
def _quiet_paddle_output():
    if not config.get("ocr.quiet", True):
        yield
        return

    stdout_fd = os.dup(1)
    stderr_fd = os.dup(2)

    try:
        with open(os.devnull, "w") as devnull:
            sys.stdout.flush()
            sys.stderr.flush()
            os.dup2(devnull.fileno(), 1)
            os.dup2(devnull.fileno(), 2)
            yield
    finally:
        os.dup2(stdout_fd, 1)
        os.dup2(stderr_fd, 2)
        os.close(stdout_fd)
        os.close(stderr_fd)


class OCREngine:

    def __init__(self):

        logger.info("Starting PaddleOCR")

        with _quiet_paddle_output():
            from paddleocr import PaddleOCR

            self.ocr = PaddleOCR(
                lang=config.get("ocr.language", "pt")
            )

    def extract_text(self, image):

        with _quiet_paddle_output():
            result = self.ocr.predict(image)

        lines = []

        try:

            for page in result:

                texts = page.get(
                    "rec_texts",
                    []
                )

                lines.extend(texts)

        except Exception as error:
            logger.warning(f"OCR parse error: {error}")

        return "\n".join(lines)
