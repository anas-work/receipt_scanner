import re
from difflib import SequenceMatcher


def _split_lines(text):
    return [
        line.strip()
        for line in text.splitlines()
        if line.strip()
    ]


def _extract_labeled_value(lines, label_patterns, value_pattern, lookahead=2):
    for index, line in enumerate(lines):
        if not any(
            re.search(pattern, line, re.IGNORECASE)
            for pattern in label_patterns
        ):
            continue

        same_line = re.search(
            value_pattern,
            line,
            re.IGNORECASE
        )

        if same_line:
            return same_line.group(1)

        for offset in range(1, lookahead + 1):
            if index + offset >= len(lines):
                break

            candidate = re.search(
                value_pattern,
                lines[index + offset],
                re.IGNORECASE
            )

            if candidate:
                return candidate.group(1)

    return None


def _normalize_plate(candidate):
    plate = re.sub(
        r"[^A-Z0-9]",
        "",
        candidate.upper()
    )

    if len(plate) != 7:
        return candidate.upper().strip()

    letter_map = str.maketrans({
        "0": "O",
        "1": "I",
        "5": "S",
        "8": "B"
    })

    digit_map = str.maketrans({
        "O": "0",
        "Q": "0",
        "D": "0",
        "I": "1",
        "L": "1",
        "S": "5",
        "B": "8"
    })

    normalized = list(plate)

    for index in (0, 1, 2):
        normalized[index] = normalized[index].translate(letter_map)

    # Mercosul: ABC1D23. Older Brazilian plates: ABC1234.
    normalized[3] = normalized[3].translate(digit_map)

    if normalized[4].isalpha():
        normalized[4] = normalized[4].translate(letter_map)
    else:
        normalized[4] = normalized[4].translate(digit_map)

    for index in (5, 6):
        normalized[index] = normalized[index].translate(digit_map)

    plate = "".join(normalized)

    if len(plate) == 7:
        return plate[:3] + "-" + plate[3:]

    if len(plate) == 8 and "-" not in candidate:
        return plate[:3] + "-" + plate[3:]

    return candidate.upper().strip()


def _parse_numeric(value):
    value = re.sub(r"[^\d,.-]", "", str(value))

    if "," in value and "." in value:
        if value.rfind(",") > value.rfind("."):
            normalized = value.replace(".", "").replace(",", ".")
        else:
            normalized = value.replace(",", "")
    elif "," in value:
        left, right = value.rsplit(",", 1)
        normalized = left.replace(".", "") + "." + right
    elif "." in value:
        parts = value.split(".")
        if len(parts[-1]) == 3 or len(parts) > 2:
            normalized = "".join(parts)
        else:
            normalized = value
    else:
        normalized = value

    try:
        return float(normalized)
    except ValueError:
        return None


def _numeric_candidates(text):
    candidates = []

    for match in re.finditer(
        r"(?<!\d)(\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{2,3})?|\d{4,6})(?!\d)",
        text
    ):
        value = _parse_numeric(match.group(1))

        if value is not None:
            candidates.append((match.group(1), value, match.start()))

    return candidates


def _similarity(left, right):
    return SequenceMatcher(
        None,
        left.upper(),
        right.upper()
    ).ratio()


def _normalize_product_token(token):
    translation = str.maketrans({
        "0": "O",
        "1": "I",
        "2": "Z",
        "4": "A",
        "5": "S",
        "6": "G",
        "7": "T",
        "8": "B",
    })

    return token.upper().translate(translation)


def extract_product(text):

    upper_text = text.upper()

    if "SORGO" in upper_text:
        return "sorgo"

    if "SOJA" in upper_text:
        return "soja"

    if "MILHO" in upper_text:
        return "milho"

    product_like_lines = [
        line
        for line in _split_lines(upper_text)
        if re.search(r"PRODUT|ITEM|CLASSIF|CULTURA", line)
    ]

    search_space = product_like_lines or _split_lines(upper_text)

    for target, normalized in (
        ("MILHO", "milho"),
        ("SOJA", "soja"),
        ("SORGO", "sorgo")
    ):
        for line in search_space:
            for token in re.findall(r"[A-Z0-9]{3,8}", line):
                normalized_token = _normalize_product_token(token)

                if _similarity(normalized_token, target) >= 0.72:
                    return normalized

    return None


def extract_vehicle_plate(text):

    lines = _split_lines(text.upper())

    value_pattern = (
        r"\b([A-Z0-9]{3}-?(?=[A-Z0-9]{4}\b)(?=(?:[A-Z0-9]*\d){2,})[A-Z0-9]{4})\b"
    )

    label_patterns = [

        r"\bPLACA\b",

        r"\bPLACA\s+VEICULO\b",

        r"\bPLACA\s+DO\s+VEICULO\b"
    ]

    plate = _extract_labeled_value(
        lines,
        label_patterns,
        value_pattern,
        lookahead=2
    )

    if plate:
        normalized = _normalize_plate(plate)

        if not normalized.replace("-", "").endswith("KG"):
            return normalized

    fallback_pattern = re.search(
        r"\b([A-Z]{3}-?(?=[A-Z0-9]{4}\b)(?=(?:[A-Z0-9]*\d){2,})[A-Z0-9]{4})\b",
        text.upper()
    )

    if fallback_pattern:
        return _normalize_plate(
            fallback_pattern.group(0)
        )

    return None


def extract_net_weight(text):

    lines = _split_lines(text.upper())

    label_patterns = [
        r"\bPESO\s*L[IÍ]Q(?:UIDO)?\b",
        r"\bPESO\s*L[IÍ]Q\.?\b",
        r"\bPESO\s*\(?KG\)?\b",
        r"\bLIQUIDO\s+DA\s+PESAGEM\b",
        r"\bL[IÍ]QUIDO\b",
        r"\bIQUIDO\b",
        r"\bLIQUIDO\b",
        r"\bPESO\s*CORRIGIDO\b",
        r"\bPESO\s*LIQUIDO\s*FINAL\b",
    ]

    numeric_pattern = (
        r"(\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{2,3})?|\d{4,6})"
    )

    value = _extract_labeled_value(
        lines,
        label_patterns,
        numeric_pattern,
        lookahead=3
    )

    if value:
        parsed = _parse_numeric(value)

        if parsed and 10000 <= parsed <= 100000:
            return parsed

    bruto = _extract_labeled_value(
        lines,
        [r"\bBRUTO\b"],
        numeric_pattern,
        lookahead=3
    )

    tara = _extract_labeled_value(
        lines,
        [r"\bTARA\b"],
        numeric_pattern,
        lookahead=3
    )

    if bruto and tara:
        bruto_value = _parse_numeric(bruto)
        tara_value = _parse_numeric(tara)

        if bruto_value is not None and tara_value is not None:
            net_value = abs(bruto_value - tara_value)

            if 10000 <= net_value <= 100000:
                return net_value

    joined = "\n".join(lines)
    label_spans = []

    for label in label_patterns:
        label_spans.extend(
            match.start()
            for match in re.finditer(label, joined, re.IGNORECASE)
        )

    if label_spans:
        weighted_candidates = []

        for raw, value, pos in _numeric_candidates(joined):
            if 10000 <= value <= 100000:
                distance = min(abs(pos - span) for span in label_spans)
                weighted_candidates.append((distance, value, raw))

        if weighted_candidates:
            weighted_candidates.sort(key=lambda item: item[0])
            return weighted_candidates[0][1]

    all_values = [
        value
        for _, value, _ in _numeric_candidates(joined)
        if 10000 <= value <= 100000
    ]

    if len(all_values) >= 3:
        all_values = sorted(set(all_values), reverse=True)

        for high_index, high_value in enumerate(all_values):
            for low_value in all_values[high_index + 1:]:
                diff = high_value - low_value

                if 10000 <= diff <= 100000:
                    for candidate in all_values:
                        if abs(candidate - diff) < 1:
                            return candidate

    return None
