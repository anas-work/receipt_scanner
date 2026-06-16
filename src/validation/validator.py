import json
import re
from pathlib import Path

import pandas as pd


FIELDS = (
    "product",
    "vehicle_license_plate",
    "net_weight_kg",
)


class Validator:

    def __init__(self, ground_truth_path, json_dir, label=None):
        self.gt = pd.read_csv(ground_truth_path)
        self.json_dir = Path(json_dir)
        self.label = label or self.json_dir.name

    def validate(self, save_report=False, report_dir=None):
        field_correct = {field: 0 for field in FIELDS}
        total = len(self.gt)
        matched = 0
        fully_correct = 0
        errors = []

        for _, row in self.gt.iterrows():
            document = Path(row["document"]).stem
            json_file = self.json_dir / f"{document}.json"

            if not json_file.exists():
                continue

            matched += 1

            with open(json_file, "r") as file:
                pred = json.load(file)

            row_correct = True

            for field in FIELDS:
                gt_value = self._normalize_value(row[field], field)
                pred_value = self._normalize_value(pred.get(field), field)

                if gt_value == pred_value:
                    field_correct[field] += 1
                else:
                    row_correct = False
                    errors.append(
                        {
                            "document": document,
                            "field": field,
                            "expected": gt_value,
                            "predicted": pred_value,
                        }
                    )

            if row_correct:
                fully_correct += 1

        denominator = matched or total or 1
        report = {
            "source": self.label,
            "total_documents": total,
            "matched_documents": matched,
            "fully_correct_documents": fully_correct,
            "field_accuracy": {
                field: {
                    "correct": field_correct[field],
                    "total": denominator,
                    "accuracy_pct": round(
                        (field_correct[field] / denominator) * 100, 2
                    ),
                }
                for field in FIELDS
            },
            "errors": errors,
        }

        self._print_report(report)

        if save_report:
            self._save_report(report, report_dir)

        return report

    def _print_report(self, report):
        print("\nAccuracy Report")
        print(f"Source: {report['source']}")
        print(
            f"Matched documents: {report['matched_documents']}/"
            f"{report['total_documents']}"
        )
        print(
            f"Fully correct documents: {report['fully_correct_documents']}/"
            f"{report['matched_documents'] or report['total_documents']}"
        )

        for field, stats in report["field_accuracy"].items():
            print(
                f"{field}: {stats['accuracy_pct']:.2f}% "
                f"({stats['correct']}/{stats['total']})"
            )

    def _save_report(self, report, report_dir):
        report_dir = Path(
            report_dir or "data/processed/validation"
        )
        report_dir.mkdir(parents=True, exist_ok=True)

        report_path = report_dir / f"{self.label}_accuracy_report.json"
        with open(report_path, "w") as file:
            json.dump(report, file, indent=2)

        print(f"Saved report: {report_path}")

    @staticmethod
    def _normalize_value(value, field):
        if pd.isna(value):
            return None

        text = str(value).strip()

        if text.lower() in {"", "nan", "none", "null"}:
            return None

        if field == "product":
            return text.lower()

        if field == "vehicle_license_plate":
            return re.sub(r"[^A-Z0-9]", "", text.upper())

        if field == "net_weight_kg":
            try:
                if "," in text and "." in text:
                    normalized = text.replace(".", "").replace(",", ".")
                    return float(normalized)

                if "," in text:
                    return float(text.replace(".", "").replace(",", "."))

                if text.count(".") == 1:
                    left, right = text.split(".")
                    if len(right) == 3:
                        return float(left + right)

                return float(text)
            except ValueError:
                return text

        return text
