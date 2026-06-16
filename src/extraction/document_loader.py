from pathlib import Path

import cv2
import numpy as np
from pdf2image import convert_from_path


class DocumentLoader:

    @staticmethod
    def load_document(file_path):
        file_path = Path(file_path)

        suffix = file_path.suffix.lower()

        if suffix in [".jpg", ".jpeg", ".png"]:
            image = cv2.imread(str(file_path))

            if image is None:
                raise ValueError(
                    f"Failed to load image: {file_path}"
                )

            return image

        elif suffix == ".pdf":
            pages = convert_from_path(
                str(file_path)
            )

            if len(pages) == 0:
                raise ValueError(
                    f"No pages found in PDF: {file_path}"
                )

            image = np.array(
                pages[0]
            )

            image = cv2.cvtColor(
                image,
                cv2.COLOR_RGB2BGR
            )

            return image

        raise ValueError(
            f"Unsupported file type: {suffix}"
        )