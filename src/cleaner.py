"""Core CSV/JSON cleaning and profiling logic.

Stdlib only, no network access, no scraping. The Actor only processes
data that the user pastes into the input, which keeps it safe and
testable fully offline.
"""

from __future__ import annotations

import csv
import io
import json
import re
import statistics
from collections import OrderedDict
from datetime import date, datetime
from typing import Any

MAX_INPUT_CHARS = 2_000_000
DEFAULT_MAX_ROWS = 10_000
EMPTY_MARKERS = {"", "na", "n/a", "null", "none", "-", "--"}


def _is_empty(value: Any, treat_markers_as_empty: bool) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        stripped = value.strip()
        if stripped == "":
            return True
        if treat_markers_as_empty and stripped.lower() in EMPTY_MARKERS:
            return True
    return False


def _normalize_header(header: str) -> str:
    header = header.strip().lower()
    header = re.sub(r"[^0-9a-z]+", "_", header)
    return header.strip("_") or "column"


def _dedupe_headers(headers: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    result: list[str] = []
    for index, header in enumerate(headers, start=1):
        name = header.strip() or f"column_{index}"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 1
        result.append(name)
    return result


def _sniff_delimiter(sample: str) -> str:
    first_lines = "\n".join(sample.splitlines()[:5])
    try:
        dialect = csv.Sniffer().sniff(first_lines, delimiters=",;\t|")
        return dialect.delimiter
    except csv.Error:
        # Fall back to whichever candidate appears most in the header line.
        header = sample.splitlines()[0] if sample.splitlines() else ""
        counts = {d: header.count(d) for d in ",;\t|"}
        best = max(counts, key=counts.get)
        return best if counts[best] > 0 else ","


def parse_csv(data: str, delimiter: str = "auto") -> tuple[list[str], list[dict[str, Any]]]:
    if delimiter == "auto":
        delimiter = _sniff_delimiter(data)
    reader = csv.reader(io.StringIO(data), delimiter=delimiter)
    raw_rows = [row for row in reader]
    if not raw_rows:
        return [], []
    headers = _dedupe_headers(raw_rows[0])
    rows: list[dict[str, Any]] = []
    for raw in raw_rows[1:]:
        # Pad short rows, keep extra cells under generated names.
        if len(raw) > len(headers):
            extra = [f"column_{i}" for i in range(len(headers) + 1, len(raw) + 1)]
            headers = _dedupe_headers(headers + extra)
        padded = raw + [""] * (len(headers) - len(raw))
        rows.append(OrderedDict(zip(headers, padded)))
    # Re-key earlier rows if headers grew because of a wider later row.
    normalized = []
    for row in rows:
        normalized.append(OrderedDict((h, row.get(h, "")) for h in headers))
    return headers, normalized


def parse_json(data: str) -> tuple[list[str], list[dict[str, Any]]]:
    parsed = json.loads(data)
    if isinstance(parsed, dict):
        for key in ("rows", "data", "items", "records"):
            if isinstance(parsed.get(key), list):
                parsed = parsed[key]
                break
        else:
            parsed = [parsed]
    if not isinstance(parsed, list):
        raise ValueError("JSON input must be an array of objects or an object.")
    rows: list[dict[str, Any]] = []
    headers: list[str] = []
    for item in parsed:
        if not isinstance(item, dict):
            item = {"value": item}
        for key in item:
            if key not in headers:
                headers.append(key)
        rows.append(item)
    headers = _dedupe_headers([str(h) for h in headers])
    normalized = []
    for row in rows:
        normalized.append(
            OrderedDict((h, row.get(h, "")) for h in headers)
        )
    return headers, normalized


def parse_input(data: str, fmt: str = "auto", delimiter: str = "auto"):
    if not isinstance(data, str) or not data.strip():
        raise ValueError("Input 'data' is empty. Paste CSV or JSON text first.")
    if len(data) > MAX_INPUT_CHARS:
        raise ValueError(
            f"Input too large: {len(data)} characters (max {MAX_INPUT_CHARS})."
        )
    if fmt == "auto":
        fmt = "json" if data.lstrip()[:1] in "[{" else "csv"
    if fmt == "json":
        return parse_json(data)
    if fmt == "csv":
        return parse_csv(data, delimiter)
    raise ValueError(f"Unknown format: {fmt!r} (use auto, csv, or json).")


def _parse_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if not isinstance(value, str):
        return None
    text = value.strip().replace(" ", "")
    if not text:
        return None
    # Indonesian format: 1.000.000,50 -> 1000000.50
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", text):
        text = text.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d+,\d+", text):
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def _looks_like_date(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    text = value.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            datetime.strptime(text, fmt)
            return True
        except ValueError:
            continue
    try:
        date.fromisoformat(text)
        return True
    except ValueError:
        return False


def profile_column(values: list[Any], treat_markers_as_empty: bool) -> dict[str, Any]:
    non_empty = [v for v in values if not _is_empty(v, treat_markers_as_empty)]
    empty_count = len(values) - len(non_empty)
    unique = {json.dumps(v, sort_keys=True, default=str) for v in non_empty}

    numbers = [_parse_number(v) for v in non_empty]
    all_numbers = bool(non_empty) and all(n is not None for n in numbers)
    all_booleans = bool(non_empty) and all(
        isinstance(v, bool) or str(v).strip().lower() in ("true", "false")
        for v in non_empty
    )
    all_dates = bool(non_empty) and all(_looks_like_date(v) for v in non_empty)

    if not non_empty:
        inferred = "empty"
    elif all_booleans:
        inferred = "boolean"
    elif all_numbers:
        inferred = (
            "integer"
            if all(float(n).is_integer() for n in numbers if n is not None)
            else "number"
        )
    elif all_dates:
        inferred = "date"
    else:
        inferred = "string"

    profile: dict[str, Any] = {
        "inferredType": inferred,
        "nonEmpty": len(non_empty),
        "empty": empty_count,
        "emptyPercent": round(empty_count / len(values) * 100, 2) if values else 0,
        "uniqueValues": len(unique),
    }
    if all_numbers:
        nums = [n for n in numbers if n is not None]
        profile["min"] = min(nums)
        profile["max"] = max(nums)
        profile["mean"] = round(statistics.fmean(nums), 6)
        profile["median"] = statistics.median(nums)
        profile["sum"] = round(sum(nums), 6)
    return profile


def clean_data(actor_input: dict[str, Any]) -> dict[str, Any]:
    """Clean and profile user-supplied CSV/JSON text.

    Returns a dict with summary, column profiles, cleaned rows and a
    cleaned CSV rendering. Raises ValueError with a user-facing message
    on invalid input.
    """
    data = actor_input.get("data", "")
    fmt = actor_input.get("format", "auto")
    delimiter = actor_input.get("delimiter", "auto")
    trim = actor_input.get("trimWhitespace", True)
    remove_empty_rows = actor_input.get("removeEmptyRows", True)
    remove_duplicates = actor_input.get("removeDuplicates", True)
    normalize_headers = actor_input.get("normalizeHeaders", False)
    drop_empty_columns = actor_input.get("dropEmptyColumns", False)
    treat_markers = actor_input.get("treatMarkersAsEmpty", False)
    max_rows = int(actor_input.get("maxRows", DEFAULT_MAX_ROWS))

    headers, rows = parse_input(data, fmt, delimiter)
    input_row_count = len(rows)
    warnings: list[str] = []

    if input_row_count > max_rows:
        warnings.append(
            f"Input had {input_row_count} rows; only the first {max_rows} were processed."
        )
        rows = rows[:max_rows]

    if normalize_headers:
        new_headers = _dedupe_headers([_normalize_header(h) for h in headers])
        rows = [
            OrderedDict(zip(new_headers, row.values())) for row in rows
        ]
        headers = new_headers

    cleaned: list[dict[str, Any]] = []
    removed_empty = 0
    removed_duplicates = 0
    seen_keys: set[str] = set()

    for row in rows:
        new_row: dict[str, Any] = OrderedDict()
        for header in headers:
            value = row.get(header, "")
            if isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False)
            if trim and isinstance(value, str):
                value = value.strip()
            if treat_markers and _is_empty(value, True):
                value = ""
            new_row[header] = value

        if remove_empty_rows and all(
            _is_empty(v, treat_markers) for v in new_row.values()
        ):
            removed_empty += 1
            continue

        if remove_duplicates:
            key = json.dumps(new_row, sort_keys=True, default=str)
            if key in seen_keys:
                removed_duplicates += 1
                continue
            seen_keys.add(key)

        cleaned.append(new_row)

    dropped_columns: list[str] = []
    if drop_empty_columns and cleaned:
        keep = [
            h
            for h in headers
            if any(not _is_empty(row[h], treat_markers) for row in cleaned)
        ]
        dropped_columns = [h for h in headers if h not in keep]
        headers = keep
        cleaned = [
            OrderedDict((h, row[h]) for h in headers) for row in cleaned
        ]

    profiles = {
        header: profile_column([row[header] for row in cleaned], treat_markers)
        for header in headers
    }

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=headers)
    writer.writeheader()
    writer.writerows(cleaned)

    return {
        "summary": {
            "inputRows": input_row_count,
            "outputRows": len(cleaned),
            "removedEmptyRows": removed_empty,
            "removedDuplicateRows": removed_duplicates,
            "columns": headers,
            "columnCount": len(headers),
            "droppedEmptyColumns": dropped_columns,
            "warnings": warnings,
        },
        "columnProfiles": profiles,
        "rows": cleaned,
        "cleanedCsv": buffer.getvalue(),
    }
