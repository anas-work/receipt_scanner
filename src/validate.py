from pathlib import Path
import sys
import argparse


sys.path.append(str(Path(__file__).resolve().parents[1]))

from src.validation.validator import Validator
from src.utils.config import config


def parse_args():
    parser = argparse.ArgumentParser(
        description="Validate generated JSON outputs against ground truth."
    )

    parser.add_argument(
        "--json-dir",
        default=config.get("paths.json_output_dir"),
        help="Directory containing generated JSON files or variant subdirectories.",
    )

    parser.add_argument(
        "--compare-subdirs",
        action="store_true",
        help=(
            "Validate the root directory and every immediate subdirectory "
            "that contains JSON files."
        ),
    )

    parser.add_argument(
        "--save-report",
        action="store_true",
        help="Save JSON accuracy reports.",
    )

    parser.add_argument(
        "--report-dir",
        default=None,
        help="Directory to save validation reports (defaults to data/processed/validation).",
    )

    return parser.parse_args()


def _validation_dirs(json_dir, compare_subdirs):
    root = Path(json_dir)

    if not compare_subdirs:
        return [root]

    dirs = []

    if any(root.glob("*.json")):
        dirs.append(root)

    if root.exists():
        for subdir in sorted(path for path in root.iterdir() if path.is_dir()):
            if any(subdir.rglob("*.json")):
                dirs.append(subdir)

    return dirs


def main():
    args = parse_args()
    json_dirs = _validation_dirs(args.json_dir, args.compare_subdirs)

    if not json_dirs:
        raise ValueError(f"No JSON files found under {args.json_dir}")

    report_dir = args.report_dir or config.get("paths.validation_dir")

    for json_dir in json_dirs:
        validator = Validator(
            ground_truth_path=config.get("paths.ground_truth"),
            json_dir=json_dir,
            label=json_dir.name,
        )
        validator.validate(
            save_report=args.save_report,
            report_dir=report_dir,
        )


if __name__ == "__main__":
    main()
