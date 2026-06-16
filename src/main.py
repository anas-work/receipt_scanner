from pathlib import Path
import sys
import argparse
import json
import re


sys.path.append(str(Path(__file__).resolve().parents[1]))

from src.utils.config import config
from src.utils.logger import setup_logger

from src.utils.text_utils import load_text
from src.utils.text_utils import save_text
from src.utils.json_utils import save_json
from src.utils.file_manager import get_input_files
from src.utils.image_utils import save_image

from src.extraction.document_loader import DocumentLoader
from src.extraction.extraction_pipeline import (
    ExtractionPipeline
)
from src.extraction.ocr_engine import OCREngine
from src.extraction.preprocess import ImagePreprocessor
from src.extraction.gemini_extractor import (
    GeminiQuotaExceededError,
    GeminiExtractor
)

logger = setup_logger()

def parse_args():
    preprocess_methods = ImagePreprocessor.available_methods()

    parser = argparse.ArgumentParser(
        description="Extract structured bill data from images and PDFs."
    )

    parser.add_argument(
        "--input-dir",
        default=config.get("paths.input_dir"),
        help="Directory containing input images/PDFs."
    )

    parser.add_argument(
        "--output-dir",
        default=config.get("paths.json_output_dir"),
        help="Directory where JSON outputs will be written."
    )

    parser.add_argument(
        "--force-ocr",
        action="store_true",
        help="Regenerate OCR text even when a cached OCR file exists."
    )

    parser.add_argument(
        "--from-ocr-cache",
        action="store_true",
        help="Process only existing OCR text files and skip raw images/PDFs."
    )

    parser.add_argument(
        "--engine",
        choices=["ocr", "gemini", "hybrid"],
        default=config.get("extraction.engine", "hybrid"),
        help="Extraction engine to use. Hybrid runs threshold OCR, then one cached Gemini refinement."
    )

    parser.add_argument(
        "--preprocess-method",
        choices=preprocess_methods,
        default=config.get("extraction.preprocess_method", "threshold"),
        help="OCR preprocessing method to use. Only threshold is supported."
    )

    parser.add_argument(
        "--gemini-model",
        default=config.get("gemini.model", "gemini-2.5-flash"),
        help="Gemini model name used when --engine gemini or hybrid is selected."
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Process at most this many files from the input directory.",
    )

    parser.add_argument(
        "--no-gemini",
        action="store_true",
        help="Skip Gemini fallback when using the hybrid engine.",
    )

    return parser.parse_args()


def _variant_dir(base_dir, variant):
    return Path(base_dir) / variant


def _load_json(path):
    with Path(path).open("r", encoding="utf-8") as file:
        return json.load(file)


def _is_valid_product(value):
    return str(value).strip().lower() in {"milho", "soja", "sorgo"}


def _is_valid_plate(value):
    if value is None:
        return False

    plate = re.sub(r"[^A-Z0-9]", "", str(value).upper())
    return len(plate) == 7


def _merge_hybrid_result(ocr_result, gemini_result=None):
    merged = dict(ocr_result)

    if not gemini_result:
        return merged

    if _is_valid_product(gemini_result.get("product")):
        merged["product"] = gemini_result.get("product")

    if _is_valid_plate(
        gemini_result.get("vehicle_license_plate")
    ):
        merged["vehicle_license_plate"] = gemini_result.get(
            "vehicle_license_plate"
        )

    if gemini_result.get("net_weight_kg") is not None:
        merged["net_weight_kg"] = gemini_result.get("net_weight_kg")

    return merged


def _gemini_cache_path(file_path, model):
    model_dir = re.sub(r"[^A-Za-z0-9_.-]", "_", model)
    cache_dir = Path(
        config.get("paths.gemini_cache_dir", "data/interim/gemini_cache")
    )

    return cache_dir / model_dir / f"{file_path.stem}.json"


def get_gemini_refinement(file_path, extractor, ocr_text, ocr_result):
    cache_path = _gemini_cache_path(file_path, extractor.model)

    if cache_path.exists():
        cached = _load_json(cache_path)

        if cached.get("_status") == "failed":
            logger.info(f"Gemini cache: skipped {file_path.name}")
            return None

        logger.info(f"Gemini cache: {file_path.name}")
        return cached

    logger.info(f"Gemini refine: {file_path.name}")
    try:
        result = extractor.refine_with_ocr(
            file_path=file_path,
            ocr_text=ocr_text,
            ocr_result=ocr_result,
        )
    except Exception as error:
        save_json(
            {
                "document": file_path.stem,
                "_status": "failed",
                "_error": str(error)[:500],
            },
            cache_path
        )
        raise

    save_json(result, cache_path)
    return result


def extract_text_for_file(file_path, ocr_engine, force_ocr, preprocess_method):
    ocr_dir = _variant_dir(config.get("paths.ocr_text_dir"), preprocess_method)
    preprocessed_dir = _variant_dir(
        config.get("paths.preprocessed_dir"),
        preprocess_method
    )
    ocr_path = ocr_dir / f"{file_path.stem}.txt"

    if ocr_path.exists() and not force_ocr:
        logger.info(
            f"Using cached OCR text for {file_path.name}"
        )

        return load_text(ocr_path), ocr_engine

    if ocr_engine is None:
        ocr_engine = OCREngine()

    image = DocumentLoader.load_document(file_path)
    processed_image = ImagePreprocessor.preprocess(image, preprocess_method)

    save_image(
        processed_image,
        preprocessed_dir / f"{file_path.stem}_processed.jpg"
    )

    text = ocr_engine.extract_text(processed_image)

    save_text(
        text,
        ocr_path
    )

    return text, ocr_engine


def process_ocr_document(document_name, text, output_dir):
    result = ExtractionPipeline.process(
        document_name=document_name,
        text=text
    )

    save_json(
        result,
        Path(output_dir) / f"{document_name}.json"
    )


def run_from_ocr_cache(args):
    method = args.preprocess_method
    ocr_dir = _variant_dir(config.get("paths.ocr_text_dir"), method)
    files = sorted(ocr_dir.glob("*.txt"))

    logger.info(f"OCR cache files: {len(files)} ({method})")

    if args.limit is not None:
        files = files[: args.limit]

    for idx, file_path in enumerate(files, start=1):
        try:
            logger.info(f"OCR JSON {idx}/{len(files)}: {file_path.name}")

            process_ocr_document(
                document_name=file_path.stem,
                text=load_text(file_path),
                output_dir=_variant_dir(args.output_dir, method)
            )
        except Exception as error:
            logger.exception(f"Failed: {file_path.name}: {error}")


def run_ocr_from_raw_files(args):
    files = get_input_files(args.input_dir)
    method = args.preprocess_method

    logger.info(f"Input files: {len(files)}")

    if args.limit is not None:
        files = files[: args.limit]

    ocr_engine = None

    for idx, file_path in enumerate(files, start=1):
        try:
            logger.info(f"OCR {idx}/{len(files)}: {file_path.name}")

            if (
                args.force_ocr
                or not (
                    _variant_dir(config.get("paths.ocr_text_dir"), method)
                    / f"{file_path.stem}.txt"
                ).exists()
            ):
                ocr_engine = ocr_engine or OCREngine()

            text, ocr_engine = extract_text_for_file(
                file_path=file_path,
                ocr_engine=ocr_engine,
                force_ocr=args.force_ocr,
                preprocess_method=method,
            )

            process_ocr_document(
                document_name=file_path.stem,
                text=text,
                output_dir=_variant_dir(args.output_dir, method)
            )
        except Exception as error:
            logger.exception(f"Failed: {file_path.name}: {error}")


def run_gemini_from_raw_files(args):
    files = get_input_files(args.input_dir)

    logger.info(f"Input files: {len(files)}")

    if args.limit is not None:
        files = files[: args.limit]

    extractor = GeminiExtractor(
        model=args.gemini_model
    )

    output_dir = _variant_dir(args.output_dir, "gemini")

    for idx, file_path in enumerate(files, start=1):
        try:
            logger.info(
                f"Gemini {idx}/{len(files)}: {file_path.name}"
            )

            result = extractor.process_file(file_path)

            save_json(
                result,
                output_dir / f"{file_path.stem}.json"
            )
        except GeminiQuotaExceededError as error:
            logger.warning(
                f"Gemini quota exhausted; stopping batch after {file_path.name}: {error}"
            )
            break
        except Exception as error:
            logger.exception(
                f"Failed: {file_path.name}: {error}"
            )


def run_hybrid_from_raw_files(args):
    files = get_input_files(args.input_dir)
    method = args.preprocess_method

    logger.info(f"Input files: {len(files)}")

    if args.limit is not None:
        files = files[: args.limit]

    gemini_extractor = None

    if not args.no_gemini:
        try:
            gemini_extractor = GeminiExtractor(
                model=args.gemini_model
            )
        except ValueError:
            logger.warning(
                "GEMINI_API_KEY not set; running hybrid with OCR only."
            )

    output_dir = _variant_dir(args.output_dir, "hybrid")
    ocr_engine = None

    for idx, file_path in enumerate(files, start=1):
        try:
            logger.info(f"Hybrid {idx}/{len(files)}: {file_path.name}")

            ocr_text, ocr_engine = extract_text_for_file(
                file_path=file_path,
                ocr_engine=ocr_engine,
                force_ocr=args.force_ocr,
                preprocess_method=method,
            )
            ocr_result = ExtractionPipeline.process(
                document_name=file_path.stem,
                text=ocr_text
            )

            gemini_result = None

            if gemini_extractor is not None:
                try:
                    gemini_result = get_gemini_refinement(
                        file_path=file_path,
                        extractor=gemini_extractor,
                        ocr_text=ocr_text,
                        ocr_result=ocr_result,
                    )
                except GeminiQuotaExceededError as error:
                    logger.warning(
                        f"Gemini quota exhausted; continuing with OCR only: {error}"
                    )
                    gemini_extractor = None
                except Exception as error:
                    logger.warning(
                        f"Gemini skipped for {file_path.name}: {error}"
                    )

            merged_result = _merge_hybrid_result(ocr_result, gemini_result)

            save_json(
                merged_result,
                output_dir / f"{file_path.stem}.json"
            )
        except Exception as error:
            logger.exception(
                f"Failed: {file_path.name}: {error}"
            )


def main():
    args = parse_args()

    if args.engine == "gemini":
        if args.from_ocr_cache:
            raise ValueError(
                "--from-ocr-cache is only supported with --engine ocr"
            )

        run_gemini_from_raw_files(args)
    elif args.engine == "hybrid":
        if args.from_ocr_cache:
            raise ValueError(
                "--from-ocr-cache is only supported with --engine ocr"
            )

        run_hybrid_from_raw_files(args)
    elif args.from_ocr_cache:
        run_from_ocr_cache(args)
    else:
        run_ocr_from_raw_files(args)

    logger.info(
        "Done."
    )


if __name__ == "__main__":
    main()
