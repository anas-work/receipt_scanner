import logging
from pathlib import Path
import warnings


def setup_logger(log_file="outputs/logs/extraction.log"):
    Path(log_file).parent.mkdir(parents=True, exist_ok=True)

    warnings.filterwarnings(
        "ignore",
        message="urllib3 v2 only supports OpenSSL.*"
    )
    warnings.filterwarnings(
        "ignore",
        message="You are using a Python version .* past its end of life.*"
    )

    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s | %(message)s",
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler()
        ]
    )

    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("google").setLevel(logging.WARNING)

    return logging.getLogger("ReceiptScanner")
