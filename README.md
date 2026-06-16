# Receipt Scanner: Automated Data Extraction

Extract structured JSON from Brazilian grain weighing receipts (images and PDFs).

**Status:** Production-ready | **Processing:** 10–100 documents | **Output:** Clean JSON with validation reports

---

## Goal

This system extracts key fields from receipt images and PDFs:

- **Product** (corn, soy, sorghum)
- **Vehicle License Plate**
- **Net Weight (kg)**

It combines **local OCR** (PaddleOCR) with **optional AI refinement** (Google Gemini) and includes **automated accuracy validation** against ground truth.

---

## Quick Start

### 1. Install Dependencies

```bash
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

> **Note:** First OCR run initializes PaddleOCR (may take 1–2 minutes).

### 2. Add Input Files

Place your receipt images/PDFs in:
```
data/raw/input_files/
```

Supported formats: `.jpg`, `.jpeg`, `.png`, `.pdf`

### 3. Run the Pipeline

```bash
make run              # Process 10 files (default)
make run LIMIT=100    # Process 100 files
```

This executes:
1. Clean caches
2. Extract data using hybrid pipeline (OCR + optional Gemini)
3. Export JSON to `outputs/json/`
4. Validate and save report to `outputs/reports/`

**Output:**
```
outputs/
  json/                    # Extracted JSON files
  reports/
    hybrid_accuracy_report.json  # Validation metrics
```

---

## Manual Steps & Workflow

### Step-by-Step Execution

If you want to run individual steps:

```bash
# 1. Extract only (hybrid engine: OCR + Gemini caching)
make extract

# 2. Extract using OCR alone
make extract-ocr

# 3. Export extracted JSON to outputs/json/
make export

# 4. Validate and generate accuracy reports
make validate

# 5. Clean all caches and outputs
make clean
```

### Available Make Commands

| Command | Action |
|---------|--------|
| `make run` | Full pipeline: clean → extract → export → validate |
| `make run LIMIT=N` | Process N documents (default 10) |
| `make extract` | Extract with hybrid engine only |
| `make extract-ocr` | Extract with OCR only |
| `make extract-gemini` | Extract with Gemini only (requires API key) |
| `make validate` | Validate existing extracts, save reports to `outputs/reports/` |
| `make export` | Copy extracted JSON to `outputs/json/` |
| `make compare` | Compare all extraction variants with reports |
| `make clean` | Remove all outputs and caches |

---

## Extraction Engines

### Hybrid (Default)

Combines local OCR with optional Gemini refinement:

```bash
make extract              # Uses threshold preprocessing + Gemini caching
```

- **OCR:** PaddleOCR (Portuguese, threshold preprocessing)
- **Refinement:** Gemini validates/corrects via image analysis
- **Caching:** OCR results cached in `data/interim/ocr_text/`; Gemini results cached in `data/interim/gemini_cache/`
- **Cost:** Gemini is called only once per document (subsequent runs use cache)

### OCR Only

Local extraction without AI refinement:

```bash
make extract-ocr
```

- No API required
- Faster for testing
- Less accurate for handwritten/poor-quality receipts

### Gemini Only

Full multimodal extraction from images:

```bash
make extract-gemini
```

- Requires Google Gemini API key
- Highest accuracy on visual quality issues
- Higher cost per document

---

## Configuration

### Set Gemini API Key (Optional)

For hybrid or Gemini-only extraction:

```bash
export GEMINI_API_KEY="your_key_here"
make run
```

Or create a `.env` file in the project root:

```bash
GEMINI_API_KEY=your_key_here
```

### Adjust Processing Limits

Edit the Makefile or use command-line override:

```makefile
LIMIT ?= 10    # Default: process 10 files
```

Or override at runtime:

```bash
make run LIMIT=100
```

---

## Output Format

Each document produces a JSON file with 4 fields:

```json
{
  "document": "receipt_filename_without_extension",
  "product": "milho|soja|sorgo|null",
  "vehicle_license_plate": "ABC-1234|ABC-1D23|null",
  "net_weight_kg": 12345.0
}
```

**Output locations:**
- Working directory: `data/processed/json/hybrid/`
- Export directory: `outputs/json/`

---

## Validation & Accuracy Reports

Validation compares extracted JSON against ground truth CSV:

```bash
make validate
```

**Generates report:** `outputs/reports/hybrid_accuracy_report.json`

**Report includes:**
- Matched documents (count)
- Fully correct documents
- Per-field accuracy: product, vehicle_license_plate, net_weight_kg

**Example:**
```
Accuracy Report
Source: hybrid
Matched documents: 10/100
Fully correct documents: 3/10
product: 80.00% (8/10)
vehicle_license_plate: 70.00% (7/10)
net_weight_kg: 50.00% (5/10)
```

---

## Project Structure

```text
data/
  raw/
    input_files/              ← Add receipt images/PDFs here
    true_values/
      true_values.csv         ← Ground truth for validation
  interim/
    ocr_text/                 ← Cached OCR results
    gemini_cache/             ← Cached Gemini refinements
    preprocessed_images/      ← Processed images
  processed/
    json/
      hybrid/                 ← Main extraction outputs
      ocr/                    ← OCR-only outputs
      gemini/                 ← Gemini-only outputs
    validation/               ← Accuracy reports

outputs/
  json/                       ← Clean export of extracted JSON
  reports/                    ← Validation reports
  logs/                       ← Processing logs

src/
  extraction/                 ← OCR, field extraction, Gemini refinement
  validation/                 ← Accuracy scoring
  utils/                      ← Config, logging, file I/O

Makefile                      ← All commands
README.md                      ← This file
requirements.txt              ← Python dependencies
configs/config.yaml           ← System configuration
```

---

## Key Features

✅ **Caching:** OCR and Gemini results cached; only re-compute when needed  
✅ **Validation:** Automated accuracy reporting against ground truth  
✅ **Scalable:** Easy switch between 10 and 100 documents (change `LIMIT`)  
✅ **Modular:** Run extraction, export, validation independently  
✅ **Clean Outputs:** Exports to `outputs/` for easy access  
✅ **Detailed Reports:** Per-field accuracy metrics  

---

## Troubleshooting

### PaddleOCR takes a long time on first run
This is normal. The model downloads and initializes (~1–2 min). Subsequent runs use cached OCR.

### Gemini API errors (503 Unavailable)
Gemini quota exhausted or service busy. The pipeline falls back to OCR-only gracefully. Wait and retry, or switch to `make extract-ocr`.

### No outputs generated
1. Verify input files are in `data/raw/input_files/`
2. Check file formats (`.jpg`, `.png`, `.pdf`)
3. Review logs in `outputs/logs/`

### Validation shows 0% accuracy
Ensure `data/raw/true_values/true_values.csv` exists and matches document filenames.

---

## Notes

- **Extraction is independent of validation:** The extractor never reads ground truth.
- **Caching is intentional:** Delete `data/interim/gemini_cache/` only if you want to reprocess documents.
- **Clean runs:** Use `make clean` before testing to reset all outputs and caches.
- **Processing time:** Hybrid extraction (10 documents): ~2–5 minutes depending on image quality and Gemini availability.

---

## Next Steps

1. Place receipts in `data/raw/input_files/`
2. Add ground truth to `data/raw/true_values/true_values.csv` (if validating)
3. Run: `make run LIMIT=10`
4. Review JSON in `outputs/json/`
5. Check accuracy report in `outputs/reports/hybrid_accuracy_report.json`

---

For detailed technical information, see `PROJECT_EXPLANATION.md` (internal reference).
