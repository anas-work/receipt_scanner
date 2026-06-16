import cv2


class ImagePreprocessor:

    METHODS = (
        "threshold",
    )

    @staticmethod
    def available_methods():
        return list(ImagePreprocessor.METHODS)

    @staticmethod
    def threshold(image):
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        denoised = cv2.GaussianBlur(gray, (3, 3), 0)
        thresh = cv2.adaptiveThreshold(
            denoised,
            255,
            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY,
            11,
            5,
        )
        return cv2.cvtColor(thresh, cv2.COLOR_GRAY2BGR)

    @staticmethod
    def preprocess(image, method="threshold"):
        method = (method or "threshold").lower()

        if method in {"threshold", "adaptive_threshold"}:
            return ImagePreprocessor.threshold(image)

        raise ValueError(
            f"Unsupported preprocess method: {method}. Use 'threshold'."
        )
