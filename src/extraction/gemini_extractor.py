import base64
import json
import mimetypes
import os
import re
from pathlib import Path

import cv2

from google import genai
from google.genai import errors, types

from src.extraction.document_loader import DocumentLoader
from src.extraction.json_builder import build_json


class GeminiQuotaExceededError(RuntimeError):
    pass


PROMPT = """
Extract structured data from this Brazilian grain receipt/weighing ticket.

Return exactly these JSON fields:
- product: one of "milho", "soja", "sorgo", or null
- vehicle_license_plate: Brazilian vehicle plate as ABC-1234 or ABC-1D23, or null
- net_weight_kg: net/liquid weight in kilograms as a number, or null

Rules:
- Use the visual document itself, not prior examples.
- Detect the product first. Prefer the visible commodity name near Produto,
  Item, Cultura, Classif, or in the document header. Map only to "milho",
  "soja", or "sorgo".
- Extract net_weight_kg from Peso Liquido/Liquido/Peso Corrigido when present.
- If both gross/bruto and tare/tara are present but liquid is not explicit,
  compute net_weight_kg as abs(gross - tare).
- Normalize vehicle_license_plate with a hyphen after the first three
  characters.
- Do not invent values. If a field is not visible or supported by evidence,
  return null.
- Return valid JSON only. No markdown, no explanation, no extra keys.
"""


REFINEMENT_PROMPT = """
Extract the final structured data from this Brazilian grain receipt/weighing
ticket.

Use the Paddle OCR text and current local extraction below as supporting
evidence, then verify/correct them against the visual document. The visual
document is the authority when OCR and image evidence disagree.

Paddle OCR text:
{ocr_text}

Current local extraction:
{ocr_result}

Return exactly these JSON fields:
- product: one of "milho", "soja", "sorgo", or null
- vehicle_license_plate: Brazilian vehicle plate as ABC-1234 or ABC-1D23, or null
- net_weight_kg: net/liquid weight in kilograms as a number, or null

Rules:
- Keep correct local values; only change values that are missing or likely
  wrong.
- Prefer visible document evidence over OCR text when they disagree.
- Product must be one of "milho", "soja", or "sorgo"; otherwise null.
- Normalize vehicle_license_plate with a hyphen after the first three
  characters.
- If both gross/bruto and tare/tara are present but liquid is not explicit,
  compute net_weight_kg as abs(gross - tare).
- Do not invent values. If a field cannot be supported by the document or OCR,
  return null.
- Return valid JSON only. No markdown, no explanation, no extra keys.
"""


SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "product": {
            "type": ["string", "null"],
            "enum": ["milho", "soja", "sorgo", None],
            "description": "Receipt commodity normalized to the supported set.",
        },
        "vehicle_license_plate": {
            "type": ["string", "null"],
            "description": "Brazilian plate normalized as ABC-1234 or ABC-1D23.",
        },
        "net_weight_kg": {
            "type": ["number", "null"],
            "description": "Net/liquid receipt weight in kilograms.",
        },
    },
    "required": [
        "product",
        "vehicle_license_plate",
        "net_weight_kg",
    ],
}


class GeminiExtractor:
    def __init__(self, model, api_key=None):
        self.model = model
        self.api_key = api_key or self._load_api_key()

        if not self.api_key:
            raise ValueError(
                "GEMINI_API_KEY or GOOGLE_API_KEY is required when using the Gemini engine."
            )

        self.client = genai.Client(api_key=self.api_key)

    @staticmethod
    def _load_api_key():
        for env_key in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
            value = os.getenv(env_key)

            if value:
                return value

        env_path = Path(__file__).resolve().parents[2] / ".env"

        if not env_path.exists():
            return None

        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()

            if not line or line.startswith("#") or "=" not in line:
                continue

            key, value = line.split("=", 1)

            if key.strip() in {"GEMINI_API_KEY", "GOOGLE_API_KEY"}:
                cleaned = value.strip().strip('"').strip("'")
                return cleaned or None

        return None

    def process_file(self, file_path):
        file_path = Path(file_path)
        payload = self._call_model(file_path=file_path, prompt=PROMPT)

        return self._build_result(file_path, payload)

    def refine_with_ocr(self, file_path, ocr_text, ocr_result):
        file_path = Path(file_path)
        prompt = REFINEMENT_PROMPT.format(
            ocr_text=self._clip_text(ocr_text),
            ocr_result=json.dumps(
                ocr_result,
                ensure_ascii=False,
                indent=2
            ),
        )
        payload = self._call_model(file_path=file_path, prompt=prompt)

        return self._build_result(file_path, payload)

    def _call_model(self, file_path, prompt):
        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=[
                    prompt,
                    types.Part.from_bytes(
                        data=self._image_bytes(file_path),
                        mime_type=self._mime_type(file_path),
                    ),
                ],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_json_schema=SCHEMA,
                    temperature=0,
                    max_output_tokens=1024,
                ),
            )
        except errors.APIError as error:
            if self._is_quota_error(error):
                raise GeminiQuotaExceededError(
                    "Gemini quota exhausted for this account or project."
                ) from error

            raise
        except Exception as error:
            if self._is_quota_error(error):
                raise GeminiQuotaExceededError(
                    "Gemini quota exhausted for this account or project."
                ) from error

            raise

        return self._parse_response(response.text)

    def _build_result(self, file_path, payload):
        return build_json(
            document=file_path.stem,
            product=self._clean_product(payload.get("product")),
            vehicle_license_plate=self._clean_plate(
                payload.get("vehicle_license_plate")
            ),
            net_weight_kg=self._clean_float(payload.get("net_weight_kg")),
        )

    @staticmethod
    def _clip_text(text, max_chars=12000):
        text = str(text or "").strip()

        if len(text) <= max_chars:
            return text

        return text[:max_chars] + "\n...[truncated]"

    def _image_bytes(self, file_path):
        file_path = Path(file_path)

        if file_path.suffix.lower() == ".pdf":
            image = DocumentLoader.load_document(file_path)
            ok, encoded = cv2.imencode(".jpg", image)

            if not ok:
                raise ValueError(f"Failed to encode PDF page as image: {file_path}")

            return encoded.tobytes()

        return file_path.read_bytes()

    @staticmethod
    def _mime_type(file_path):
        suffix = file_path.suffix.lower()
        guessed, _ = mimetypes.guess_type(file_path)

        if guessed and guessed.startswith("image/"):
            return guessed

        if suffix in {".jpg", ".jpeg"}:
            return "image/jpeg"

        if suffix == ".png":
            return "image/png"

        if suffix == ".pdf":
            return "image/jpeg"

        raise ValueError(f"Unsupported file type for Gemini: {file_path}")

    @staticmethod
    def _parse_response(text):
        text = str(text or "").strip()

        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
            text = re.sub(r"\s*```$", "", text)

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", text, re.DOTALL)

            if not match:
                raise

            return json.loads(match.group(0))

    @staticmethod
    def _is_quota_error(error):
        if getattr(error, "code", None) == 429:
            return True

        if getattr(error, "status_code", None) == 429:
            return True

        if getattr(error, "reason", None) == "rateLimitExceeded":
            return True

        message = str(error).lower()
        return (
            "quota" in message
            or "rate limit" in message
            or "resource exhausted" in message
            or "429" in message
        )

    @staticmethod
    def _clean_product(value):
        if value is None:
            return None

        text = str(value).strip().lower()

        if text in {"milho", "soja", "sorgo"}:
            return text

        return None

    @staticmethod
    def _clean_plate(value):
        if value is None:
            return None

        plate = re.sub(r"[^A-Z0-9]", "", str(value).upper())

        if len(plate) != 7:
            return str(value).upper().strip() or None

        return plate[:3] + "-" + plate[3:]

    @staticmethod
    def _clean_float(value):
        if value is None:
            return None

        if isinstance(value, (int, float)):
            return float(value)

        text = str(value).strip()

        if not text:
            return None

        text = re.sub(r"[^\d,.-]", "", text)

        if "," in text and "." in text:
            text = text.replace(".", "").replace(",", ".")
        elif "," in text:
            text = text.replace(".", "").replace(",", ".")

        try:
            return float(text)
        except ValueError:
            return None

