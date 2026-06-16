PYTHON ?= ./venv/bin/python
INPUT_DIR ?= data/raw/input_files
OUTPUT_DIR ?= data/processed/json
GEMINI_MODEL ?= gemini-2.5-flash
LIMIT ?= 10

.PHONY: run extract extract-ocr extract-gemini export validate compare clean

run: clean extract export validate

extract:
	$(PYTHON) -m src.main --engine hybrid --input-dir $(INPUT_DIR) --output-dir $(OUTPUT_DIR) --limit $(LIMIT)

extract-ocr:
	$(PYTHON) -m src.main --engine ocr --preprocess-method threshold --input-dir $(INPUT_DIR) --output-dir $(OUTPUT_DIR) --limit $(LIMIT)

extract-gemini:
	$(PYTHON) -m src.main --engine gemini --gemini-model $(GEMINI_MODEL) --input-dir $(INPUT_DIR) --output-dir $(OUTPUT_DIR) --limit $(LIMIT)

export:
	mkdir -p outputs/json && cp $(OUTPUT_DIR)/hybrid/*.json outputs/json/ 2>/dev/null || true

validate:
	$(PYTHON) -m src.validate --json-dir $(OUTPUT_DIR)/hybrid --save-report --report-dir outputs/reports

compare:
	$(PYTHON) -m src.validate --json-dir $(OUTPUT_DIR) --compare-subdirs --save-report --report-dir outputs/reports

clean:
	rm -rf $(OUTPUT_DIR) data/interim/ocr_text data/interim/preprocessed_images data/interim/gemini_cache outputs/json/* outputs/reports/*
