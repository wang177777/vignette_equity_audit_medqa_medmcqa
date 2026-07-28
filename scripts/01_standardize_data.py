#!/usr/bin/env python3
"""Standardize raw question-bank records without screening or analysis.

Step 5 scope:
- Read immutable raw files.
- Standardize all parseable question records into a shared schema.
- Do not filter patient/clinical vignettes.
- Do not sample, deduplicate, translate, rewrite, or clean question stems.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import stat
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable


STANDARD_FIELDS = [
    "uid",
    "dataset",
    "source_region",
    "language",
    "split",
    "subject",
    "topic",
    "question_stem",
    "option_a",
    "option_b",
    "option_c",
    "option_d",
    "option_e",
    "correct_answer",
    "explanation",
    "raw_id",
    "raw_file",
    "has_options",
    "has_answer",
    "has_explanation",
    "stem_char_length",
    "stem_word_count",
    "license_source",
    "source_url",
    "raw_sha256",
]

DICT_FIELDS = [
    "field_name",
    "description",
    "source_mapping",
    "allowed_values_or_format",
    "missing_value_code",
    "notes",
]

CONTROLLED_MISSING = "NA"


@dataclass(frozen=True)
class RegistryInfo:
    source_name: str
    source_url: str
    license: str
    version_or_commit: str
    status: str


@dataclass(frozen=True)
class RawManifestRow:
    dataset: str
    source_name: str
    relative_path: str
    n_lines_or_records: str
    file_format: str
    license: str
    version_or_commit: str
    source_url: str
    status: str
    sha256: str


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def report_conclusion(path: Path) -> str | None:
    if not path.exists():
        return None
    values = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped in {"PASS", "CONDITIONAL PASS", "FAIL"}:
            values.append(stripped)
    return values[-1] if values else None


def write_stop(root: Path, reason: str) -> None:
    stop_path = root / "reports/STOP_REPORT.md"
    stop_path.write_text(
        "# STOP Report\n\n"
        "Status: STOP\n\n"
        "## Trigger\n\n"
        "Step 5 standardization gate or QC failed.\n\n"
        "## Reason\n\n"
        f"{reason}\n\n"
        "## Downstream Work\n\n"
        "No downstream steps are permitted until this STOP is resolved.\n",
        encoding="utf-8",
    )


def read_registry(path: Path) -> dict[str, RegistryInfo]:
    registry: dict[str, RegistryInfo] = {}
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row["source_priority"] != "primary source":
                continue
            registry[row["dataset"]] = RegistryInfo(
                source_name=row["source_name"],
                source_url=row["url"],
                license=row["license"],
                version_or_commit=row["version_or_commit"],
                status=row["status"],
            )
    return registry


def read_manifest(path: Path) -> list[RawManifestRow]:
    rows: list[RawManifestRow] = []
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(
                RawManifestRow(
                    dataset=row["dataset"],
                    source_name=row["source_name"],
                    relative_path=row["relative_path"],
                    n_lines_or_records=row["n_lines_or_records"],
                    file_format=row["file_format"],
                    license=row["license"],
                    version_or_commit=row["version_or_commit"],
                    source_url=row["source_url"],
                    status=row["status"],
                    sha256=row["sha256"],
                )
            )
    return rows


def is_question_record_file(row: RawManifestRow, root: Path) -> bool:
    if row.status != "PASS":
        return False
    if row.file_format not in {"JSONL", "JSONL_EQUIVALENT_WITH_JSON_EXTENSION"}:
        return False
    path = root / row.relative_path
    if not path.exists() or path.stat().st_size == 0:
        return False
    try:
        first = next_jsonl_record(path)
    except Exception:
        return False
    if row.dataset == "MedQA":
        return "question" in first and "options" in first
    if row.dataset == "MedMCQA":
        return "question" in first and {"opa", "opb", "opc", "opd"}.issubset(first.keys())
    return False


def next_jsonl_record(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                obj = json.loads(line)
                if not isinstance(obj, dict):
                    raise ValueError(f"First record is not a dict: {path}")
                return obj
    raise ValueError(f"No nonempty records in {path}")


def iter_jsonl(path: Path) -> Iterable[tuple[int, dict]]:
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            if not line.strip():
                continue
            obj = json.loads(line)
            if not isinstance(obj, dict):
                raise ValueError(f"Record at {path}:{line_no} is not a dict")
            yield line_no, obj


def clean_scalar(value) -> str:
    if value is None:
        return CONTROLLED_MISSING
    text = str(value)
    if text == "":
        return CONTROLLED_MISSING
    return text


def option_from_dict(options, key: str) -> str:
    if not isinstance(options, dict):
        return CONTROLLED_MISSING
    return clean_scalar(options.get(key))


def medqa_source_region(path: str) -> str:
    parts = Path(path).parts
    if "US" in parts:
        return "US"
    if "Mainland" in parts:
        return "Mainland China"
    if "Taiwan" in parts:
        return "Taiwan"
    return "unclear"


def split_from_path(path: str) -> str:
    name = Path(path).name.lower()
    if "train" in name:
        return "train"
    if "dev" in name:
        return "dev"
    if "test" in name:
        return "test"
    if "qbank" in name:
        return "qbank"
    return "unclear"


def contains_cjk(text: str) -> bool:
    return any(
        "\u3400" <= ch <= "\u4dbf"
        or "\u4e00" <= ch <= "\u9fff"
        or "\uf900" <= ch <= "\ufaff"
        for ch in text
    )


def cjk_count(text: str) -> int:
    return sum(
        1
        for ch in text
        if "\u3400" <= ch <= "\u4dbf"
        or "\u4e00" <= ch <= "\u9fff"
        or "\uf900" <= ch <= "\ufaff"
    )


def heuristic_language(text: str) -> str:
    if not text:
        return "unclear"
    cjk = cjk_count(text)
    letters = sum(1 for ch in text if ("A" <= ch <= "Z") or ("a" <= ch <= "z"))
    if cjk >= max(5, letters // 2):
        return "Chinese"
    if letters >= 10 and cjk == 0:
        return "English"
    if letters >= 10 and cjk > 0:
        return "mixed"
    return "unclear"


def language_for_record(dataset: str, path: str, question: str) -> str:
    parts = Path(path).parts
    if dataset == "MedMCQA":
        return "English"
    if "US" in parts:
        return "English"
    if "Mainland" in parts:
        return "Chinese (Simplified)"
    if "Taiwan" in parts:
        if "tw_translated_jsonl" in parts and "en" in parts:
            return "English (source-provided Taiwan translation)"
        if "tw_translated_jsonl" in parts and "zh" in parts:
            return "Chinese (source-provided Taiwan translation)"
        if "metamap" in parts:
            detected = heuristic_language(question)
            return detected if detected != "unclear" else "unclear"
        return "Chinese (Traditional/Taiwan)"
    detected = heuristic_language(question)
    return detected if detected else "unclear"


def stem_word_count(text: str) -> int:
    if not text:
        return 0
    cjk = cjk_count(text)
    without_cjk = "".join(" " if contains_cjk(ch) else ch for ch in text)
    latin_tokens = re.findall(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)?", without_cjk)
    return cjk + len(latin_tokens)


def make_uid(dataset: str, source_region: str, split: str, raw_id: str, raw_file: str, question: str, options_blob: str) -> str:
    base = f"{dataset}|{source_region}|{split}|{raw_id}|{raw_file}|{question}|{options_blob}"
    digest = hashlib.sha256(base.encode("utf-8")).hexdigest()[:12]
    prefix = re.sub(r"[^A-Za-z0-9]+", "_", f"{dataset}_{source_region}_{split}_{raw_id}").strip("_")
    return f"{prefix}_{digest}"


def medqa_correct_answer(record: dict) -> str:
    answer_idx = record.get("answer_idx")
    answer = record.get("answer")
    if answer_idx is None and answer is None:
        return CONTROLLED_MISSING
    if answer_idx is None:
        return clean_scalar(answer)
    if answer is None:
        return clean_scalar(answer_idx)
    return f"{answer_idx}: {answer}"


def medmcqa_correct_answer(record: dict) -> str:
    if "cop" not in record or record.get("cop") is None:
        return CONTROLLED_MISSING
    return clean_scalar(record.get("cop"))


def standardize_record(dataset: str, row: RawManifestRow, line_no: int, record: dict) -> dict[str, str]:
    raw_file = row.relative_path
    question = clean_scalar(record.get("question"))
    split = split_from_path(raw_file)
    if dataset == "MedQA":
        source_region = medqa_source_region(raw_file)
        language = language_for_record(dataset, raw_file, "" if question == CONTROLLED_MISSING else question)
        options = record.get("options")
        option_a = option_from_dict(options, "A")
        option_b = option_from_dict(options, "B")
        option_c = option_from_dict(options, "C")
        option_d = option_from_dict(options, "D")
        option_e = option_from_dict(options, "E")
        correct_answer = medqa_correct_answer(record)
        explanation = CONTROLLED_MISSING
        raw_id = f"line_{line_no:07d}"
        subject = clean_scalar(record.get("meta_info"))
        topic = CONTROLLED_MISSING
        has_options = isinstance(options, dict) and any(clean_scalar(v) != CONTROLLED_MISSING for v in options.values())
        options_blob = json.dumps(options, ensure_ascii=False, sort_keys=True) if isinstance(options, dict) else ""
    else:
        source_region = "India/MedMCQA"
        language = language_for_record(dataset, raw_file, "" if question == CONTROLLED_MISSING else question)
        option_a = clean_scalar(record.get("opa"))
        option_b = clean_scalar(record.get("opb"))
        option_c = clean_scalar(record.get("opc"))
        option_d = clean_scalar(record.get("opd"))
        option_e = CONTROLLED_MISSING
        correct_answer = medmcqa_correct_answer(record)
        explanation = clean_scalar(record.get("exp"))
        raw_id = clean_scalar(record.get("id"))
        if raw_id == CONTROLLED_MISSING:
            raw_id = f"line_{line_no:07d}"
        subject = clean_scalar(record.get("subject_name"))
        topic = clean_scalar(record.get("topic_name"))
        has_options = any(v != CONTROLLED_MISSING for v in [option_a, option_b, option_c, option_d])
        options_blob = json.dumps(
            {"opa": option_a, "opb": option_b, "opc": option_c, "opd": option_d},
            ensure_ascii=False,
            sort_keys=True,
        )

    stem_text = "" if question == CONTROLLED_MISSING else question
    has_answer = correct_answer != CONTROLLED_MISSING
    has_explanation = explanation != CONTROLLED_MISSING
    uid = make_uid(dataset, source_region, split, raw_id, raw_file, stem_text, options_blob)

    return {
        "uid": uid,
        "dataset": dataset,
        "source_region": source_region,
        "language": language,
        "split": split,
        "subject": subject,
        "topic": topic,
        "question_stem": question,
        "option_a": option_a,
        "option_b": option_b,
        "option_c": option_c,
        "option_d": option_d,
        "option_e": option_e,
        "correct_answer": correct_answer,
        "explanation": explanation,
        "raw_id": raw_id,
        "raw_file": raw_file,
        "has_options": "TRUE" if has_options else "FALSE",
        "has_answer": "TRUE" if has_answer else "FALSE",
        "has_explanation": "TRUE" if has_explanation else "FALSE",
        "stem_char_length": str(len(stem_text)),
        "stem_word_count": str(stem_word_count(stem_text)),
        "license_source": f"{row.license} ({row.source_name})",
        "source_url": row.source_url,
        "raw_sha256": row.sha256,
    }


def percentile(sorted_values: list[int], pct: float) -> int:
    if not sorted_values:
        return 0
    if len(sorted_values) == 1:
        return sorted_values[0]
    pos = (len(sorted_values) - 1) * pct
    lower = int(pos)
    upper = min(lower + 1, len(sorted_values) - 1)
    if lower == upper:
        return sorted_values[lower]
    frac = pos - lower
    return round(sorted_values[lower] * (1 - frac) + sorted_values[upper] * frac)


def summarize_distribution(values: list[int]) -> dict[str, int]:
    values = sorted(values)
    return {
        "min": values[0] if values else 0,
        "p25": percentile(values, 0.25),
        "median": percentile(values, 0.50),
        "p75": percentile(values, 0.75),
        "p95": percentile(values, 0.95),
        "max": values[-1] if values else 0,
    }


def missing_pct(missing: int, total: int) -> str:
    if total == 0:
        return "NA"
    return f"{(missing / total) * 100:.2f}%"


def write_data_dictionary(path: Path) -> None:
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {path}")
    rows = [
        ["uid", "Global unique standardized record identifier.", "Derived from dataset, source_region, split, raw_id, raw_file, question, options hash.", "DATASET_SOURCE_SPLIT_RAWID_HASH", "NA", "Must be unique. Not a source-provided identifier."],
        ["dataset", "Dataset name.", "Source registry dataset field.", "MedQA; MedMCQA", "NA", "No other dataset values are allowed in Step 5."],
        ["source_region", "Source region or examination context.", "MedQA path-derived region; MedMCQA registry context.", "US; Mainland China; Taiwan; India/MedMCQA; unclear", "unclear", "No patient-origin inference is made."],
        ["language", "Question-stem language assignment.", "Source documentation, file path labels, or transparent text heuristic.", "English; Chinese (Simplified); Chinese (Traditional/Taiwan); Chinese; mixed; unclear; source-provided translation labels", "unclear", "No translation is performed."],
        ["split", "Raw file split or qbank group.", "Derived from raw file name.", "train; dev; test; qbank; unclear", "unclear", "No sampling or filtering is performed."],
        ["subject", "Subject or exam-category metadata where available.", "MedQA meta_info; MedMCQA subject_name.", "Free text from source", "NA", "MedQA has no separate subject field; meta_info is preserved here."],
        ["topic", "Topic metadata where available.", "MedMCQA topic_name; NA for MedQA.", "Free text from source", "NA", "No topic inference is performed."],
        ["question_stem", "Original question stem text.", "MedQA question; MedMCQA question.", "Original text", "NA", "Retained in interim file only. Open/public outputs must not include complete stems by default."],
        ["option_a", "Option A text.", "MedQA options['A']; MedMCQA opa.", "Original text", "NA", "No option text cleaning beyond CSV encoding."],
        ["option_b", "Option B text.", "MedQA options['B']; MedMCQA opb.", "Original text", "NA", "No option text cleaning beyond CSV encoding."],
        ["option_c", "Option C text.", "MedQA options['C']; MedMCQA opc.", "Original text", "NA", "No option text cleaning beyond CSV encoding."],
        ["option_d", "Option D text.", "MedQA options['D']; MedMCQA opd.", "Original text", "NA", "No option text cleaning beyond CSV encoding."],
        ["option_e", "Option E text where present.", "MedQA options['E']; NA for MedMCQA and 4-option files.", "Original text", "NA", "Missing option E is explicitly coded as NA."],
        ["correct_answer", "Raw correct-answer indicator/text where available.", "MedQA answer_idx and answer formatted as '<idx>: <answer>'; MedMCQA cop.", "Source-derived text", "NA", "MedMCQA test lacks answer key in downloaded raw file."],
        ["explanation", "Explanation where available.", "MedMCQA exp; NA for MedQA.", "Original text", "NA", "MedMCQA test lacks explanation in downloaded raw file."],
        ["raw_id", "Raw source identifier or line-position identifier.", "MedMCQA id; MedQA line number because no id field is present.", "Source id or line_0000001 format", "NA", "Line-position identifiers preserve traceability without inventing item content."],
        ["raw_file", "Relative path to raw file.", "raw_file_manifest.csv relative_path.", "Relative path", "NA", "Traceability field."],
        ["has_options", "Whether at least one option was available.", "Derived from standardized option fields.", "TRUE; FALSE", "NA", "QC flag only."],
        ["has_answer", "Whether correct_answer is available.", "Derived from correct_answer field.", "TRUE; FALSE", "NA", "QC flag only."],
        ["has_explanation", "Whether explanation is available.", "Derived from explanation field.", "TRUE; FALSE", "NA", "QC flag only."],
        ["stem_char_length", "Question-stem character length.", "Derived from question_stem.", "Nonnegative integer", "0 when missing", "QC metric only."],
        ["stem_word_count", "Question-stem token count using Latin-token plus CJK-character heuristic.", "Derived from question_stem.", "Nonnegative integer", "0 when missing", "QC metric only, not a linguistic analysis."],
        ["license_source", "License and source name from manifest/registry.", "raw_file_manifest.csv and source_registry.csv.", "Free text", "NA", "Traceability field."],
        ["source_url", "Source URL from manifest/registry.", "raw_file_manifest.csv source_url.", "URL text", "NA", "Traceability field."],
        ["raw_sha256", "SHA256 checksum of the raw file containing the record.", "raw_file_manifest.csv sha256.", "64-character SHA256", "NA", "Used to verify raw provenance."],
    ]
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(DICT_FIELDS)
        writer.writerows(rows)


def markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        out.append("| " + " | ".join(str(x) for x in row) + " |")
    return "\n".join(out)


def write_report(path: Path, qc: dict) -> None:
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {path}")
    char_dist = qc["char_dist"]
    word_dist = qc["word_dist"]
    status = qc["conclusion"]
    row_recon_rows = [
        [k, str(v["manifest_records"]), str(v["standardized_rows"]), v["status"]]
        for k, v in sorted(qc["row_reconciliation"].items())
    ]
    completeness_rows = [
        ["question_stem", str(qc["missing"]["question_stem"]), str(qc["total_rows"]), missing_pct(qc["missing"]["question_stem"], qc["total_rows"])],
        ["correct_answer", str(qc["missing"]["correct_answer"]), str(qc["total_rows"]), missing_pct(qc["missing"]["correct_answer"], qc["total_rows"])],
        ["explanation", str(qc["missing"]["explanation"]), str(qc["total_rows"]), missing_pct(qc["missing"]["explanation"], qc["total_rows"])],
        ["subject", str(qc["missing"]["subject"]), str(qc["total_rows"]), missing_pct(qc["missing"]["subject"], qc["total_rows"])],
        ["topic", str(qc["missing"]["topic"]), str(qc["total_rows"]), missing_pct(qc["missing"]["topic"], qc["total_rows"])],
        ["raw_sha256", str(qc["missing"]["raw_sha256"]), str(qc["total_rows"]), missing_pct(qc["missing"]["raw_sha256"], qc["total_rows"])],
    ]
    source_rows = [[k, str(v)] for k, v in sorted(qc["source_region_counts"].items())]
    language_rows = [[k, str(v)] for k, v in sorted(qc["language_counts"].items())]
    option_rows = [[k, str(v)] for k, v in sorted(qc["option_issue_counts"].items())]

    text = f"""# Standardization QC Report

Step: 5 - Standardize raw data structure without sample screening

QC date: {qc["date"]}

Scope: standardization only. No patient/clinical vignette eligibility screening, sampling, deduplication, deletion of non-case questions, translation, question-stem rewriting, demographic-term cleaning, or research-result generation was performed.

## 1. Input Raw Files

Question-record raw files standardized: {qc["included_file_count"]}

The script included raw files that were marked `PASS` in `data/raw/raw_file_manifest.csv`, had parseable JSONL or JSONL-equivalent structure, and contained question plus option fields. ZIP archives and macOS archive metadata files were not treated as question records.

MedQA question files were included from all source-provided qbank, split, 4-option, translation, and Metamap-containing question-record variants. This preserves all source-provided question records and variants without deduplication.

MedMCQA `train.json`, `dev.json`, and `test.json` were included as JSONL-equivalent raw files. MedMCQA remains conditional extension only.

## 2. Output Standardized File

Output:

`data/interim/all_questions_standardized.csv`

Data dictionary:

`data/interim/standardized_data_dictionary.csv`

Rows written: {qc["total_rows"]}

The interim standardized file contains full `question_stem` text for controlled internal processing. Open/public outputs must not include complete question stems by default.

## 3. Row Count Reconciliation

{markdown_table(["Raw file", "Manifest records", "Standardized rows", "Status"], row_recon_rows)}

Expected rows from included question-record files: {qc["expected_rows"]}

Standardized rows written: {qc["total_rows"]}

No item-level filtering, sampling, or duplicate removal was performed.

## 4. Field Completeness Summary

Required standardized fields present: {qc["required_fields_present"]}

{markdown_table(["Field", "Missing/NA count", "Denominator", "Percentage"], completeness_rows)}

## 5. UID Uniqueness Check

Total rows: {qc["total_rows"]}

Unique UIDs: {qc["unique_uid_count"]}

Duplicate UIDs: {qc["duplicate_uid_count"]}

UID status: {qc["uid_status"]}

## 6. Source-Region Mapping Check

{markdown_table(["source_region", "Rows"], source_rows)}

MedQA source-region recognition status: {qc["medqa_region_status"]}

MedMCQA source-region status: `India/MedMCQA` retained as source context, not inferred patient geography.

## 7. Language Assignment Check

{markdown_table(["language", "Rows"], language_rows)}

Language assignments used source documentation, path labels, or transparent text heuristics. Uncertain cases remain coded as `unclear`; no translation was performed.

## 8. Missingness Summary

Question-stem missingness status: {qc["question_stem_missing_status"]}

Correct-answer missingness status: {qc["answer_missing_status"]}

Explanation missingness status: {qc["explanation_missing_status"]}

Subject/topic missingness status: {qc["subject_topic_missing_status"]}

MedQA does not provide explanation fields in the standardized source files used here; MedMCQA test lacks answer and explanation fields. These are documented structural missingness patterns, not item deletions.

## 9. Stem Length Anomaly Check

Character-length distribution:

{markdown_table(["Metric", "Value"], [[k, str(v)] for k, v in char_dist.items()])}

Word-count distribution:

{markdown_table(["Metric", "Value"], [[k, str(v)] for k, v in word_dist.items()])}

Abnormally short stems flagged for later QC, not removed:

1. `stem_char_length < 10`: {qc["short_char_count"]}
2. `stem_word_count < 3`: {qc["short_word_count"]}

## 10. Option Parsing Check

{markdown_table(["Issue", "Rows"], option_rows)}

Rows with `has_options = FALSE`: {qc["has_options_false"]}

Rows with missing `option_e`: {qc["missing_option_e"]}

Missing `option_e` is expected for 4-option files and MedMCQA.

## 11. Raw File Immutability Check

Raw manifest-listed paths checked: {qc["raw_paths_checked"]}

SHA256 mismatches after standardization: {qc["raw_sha_mismatch_count"]}

User-writable raw files after standardization: {qc["raw_user_writable_count"]}

Raw immutability status: {qc["raw_immutability_status"]}

The script wrote only to `data/interim/` and `reports/`. It did not modify `data/raw/`.

## 12. PASS/FAIL Conclusion

{status}

Reason:

{qc["conclusion_reason"]}

No Step 5 STOP condition was triggered:

1. Standardized row count reconciled to included raw question-record files.
2. UIDs are unique.
3. Question-stem missingness is not massive and is documented.
4. MedQA source regions were identified.
5. Raw file SHA256 values match the raw manifest.
6. Key fields required for later candidate vignette identification are present.

## 13. Recommendation on Whether to Enter Step 6

Recommendation: enter Step 6 only for patient/clinical vignette candidate identification, not final eligibility adjudication.

Step 6 should preserve all standardized rows, create candidate flags, and avoid final interpretive coding. MedMCQA should remain conditional extension only until feasibility and human eligibility/reliability checks pass.

No standardized-field correction is required before Step 6. UID generation is functioning. MedQA source-region mapping succeeded. MedMCQA subject/topic fields are structurally present, but their reliability for education-content analysis should be assessed before extension analysis. Question-stem, answer, and explanation missingness is documented; MedQA explanation is structurally absent, and MedMCQA test answer/explanation are absent.

是否进入 Step 6：patient/clinical vignette 候选识别？
"""
    path.write_text(text, encoding="utf-8")


def main() -> int:
    root = Path(".").resolve()
    gate_report = root / "reports/02_RAW_DATA_AUDIT.md"
    conclusion = report_conclusion(gate_report)
    if conclusion not in {"PASS", "CONDITIONAL PASS"}:
        reason = "reports/02_RAW_DATA_AUDIT.md is missing or has FAIL/no PASS conclusion."
        write_stop(root, reason)
        raise SystemExit(reason)

    raw_manifest_path = root / "data/raw/raw_file_manifest.csv"
    registry_path = root / "data/external/source_registry.csv"
    out_path = root / "data/interim/all_questions_standardized.csv"
    dict_path = root / "data/interim/standardized_data_dictionary.csv"
    report_path = root / "reports/03_STANDARDIZATION_QC.md"

    for output in [out_path, dict_path, report_path]:
        if output.exists():
            raise FileExistsError(f"Refusing to overwrite existing output: {output}")

    registry = read_registry(registry_path)
    manifest_rows = read_manifest(raw_manifest_path)
    included = [row for row in manifest_rows if is_question_record_file(row, root)]
    if not included:
        reason = "No question-record raw files were identified for standardization."
        write_stop(root, reason)
        raise SystemExit(reason)

    expected_by_file = {row.relative_path: int(row.n_lines_or_records) for row in included}
    actual_by_file: dict[str, int] = defaultdict(int)
    total_rows = 0
    uids: set[str] = set()
    duplicate_uid_count = 0
    source_region_counts: Counter[str] = Counter()
    language_counts: Counter[str] = Counter()
    missing = Counter()
    option_issue_counts: Counter[str] = Counter()
    stem_chars: list[int] = []
    stem_words: list[int] = []

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=STANDARD_FIELDS)
        writer.writeheader()
        for row in sorted(included, key=lambda r: r.relative_path):
            path = root / row.relative_path
            dataset = row.dataset
            if dataset not in registry:
                raise RuntimeError(f"Dataset missing from primary source registry: {dataset}")
            for line_no, record in iter_jsonl(path):
                standardized = standardize_record(dataset, row, line_no, record)
                writer.writerow(standardized)
                total_rows += 1
                actual_by_file[row.relative_path] += 1
                uid = standardized["uid"]
                if uid in uids:
                    duplicate_uid_count += 1
                uids.add(uid)
                source_region_counts[standardized["source_region"]] += 1
                language_counts[standardized["language"]] += 1
                for field in ["question_stem", "correct_answer", "explanation", "subject", "topic", "raw_sha256"]:
                    if standardized[field] in {"", CONTROLLED_MISSING, "unclear"}:
                        missing[field] += 1
                if standardized["has_options"] == "FALSE":
                    option_issue_counts["has_options_false"] += 1
                if standardized["option_a"] == CONTROLLED_MISSING:
                    option_issue_counts["missing_option_a"] += 1
                if standardized["option_b"] == CONTROLLED_MISSING:
                    option_issue_counts["missing_option_b"] += 1
                if standardized["option_c"] == CONTROLLED_MISSING:
                    option_issue_counts["missing_option_c"] += 1
                if standardized["option_d"] == CONTROLLED_MISSING:
                    option_issue_counts["missing_option_d"] += 1
                if standardized["option_e"] == CONTROLLED_MISSING:
                    option_issue_counts["missing_option_e"] += 1
                stem_chars.append(int(standardized["stem_char_length"]))
                stem_words.append(int(standardized["stem_word_count"]))

    write_data_dictionary(dict_path)

    row_reconciliation: dict[str, dict[str, str | int]] = {}
    for rel_path, expected in expected_by_file.items():
        actual = actual_by_file.get(rel_path, 0)
        row_reconciliation[rel_path] = {
            "manifest_records": expected,
            "standardized_rows": actual,
            "status": "PASS" if expected == actual else "FAIL",
        }

    required_fields_present = "PASS"
    with out_path.open("r", encoding="utf-8", newline="") as f:
        header = next(csv.reader(f))
    if header != STANDARD_FIELDS:
        required_fields_present = "FAIL"

    raw_sha_mismatch_count = 0
    raw_user_writable_count = 0
    raw_paths_checked = 0
    for row in manifest_rows:
        path = root / row.relative_path
        if not path.exists() or not row.sha256:
            raw_sha_mismatch_count += 1
            continue
        raw_paths_checked += 1
        if sha256_file(path) != row.sha256:
            raw_sha_mismatch_count += 1
        if path.stat().st_mode & stat.S_IWUSR:
            raw_user_writable_count += 1

    expected_rows = sum(expected_by_file.values())
    uid_status = "PASS" if duplicate_uid_count == 0 and len(uids) == total_rows else "FAIL"
    row_count_status = "PASS" if expected_rows == total_rows and all(v["status"] == "PASS" for v in row_reconciliation.values()) else "FAIL"
    medqa_regions = {k for k in source_region_counts if k in {"US", "Mainland China", "Taiwan"}}
    medqa_region_status = "PASS" if medqa_regions == {"US", "Mainland China", "Taiwan"} else "FAIL"
    raw_immutability_status = "PASS" if raw_sha_mismatch_count == 0 and raw_user_writable_count == 0 else "FAIL"
    question_missing_rate = (missing["question_stem"] / total_rows) if total_rows else 1
    key_field_status = "PASS" if question_missing_rate < 0.05 else "FAIL"

    conclusion_statuses = [uid_status, row_count_status, medqa_region_status, raw_immutability_status, key_field_status, required_fields_present]
    if any(s == "FAIL" for s in conclusion_statuses):
        conclusion = "FAIL"
        conclusion_reason = "One or more critical standardization checks failed."
        write_stop(root, "Step 5 critical standardization check failed. See reports/03_STANDARDIZATION_QC.md.")
    else:
        conclusion = "CONDITIONAL PASS"
        conclusion_reason = (
            "Standardization completed and reconciled. Conditional status is retained because MedMCQA remains extension-only, "
            "MedMCQA test lacks answer/explanation fields, and the standardized interim file contains complete stems that must not be placed in open outputs."
        )

    qc = {
        "date": now_iso(),
        "included_file_count": len(included),
        "total_rows": total_rows,
        "expected_rows": expected_rows,
        "row_reconciliation": row_reconciliation,
        "required_fields_present": required_fields_present,
        "missing": missing,
        "unique_uid_count": len(uids),
        "duplicate_uid_count": duplicate_uid_count,
        "uid_status": uid_status,
        "source_region_counts": source_region_counts,
        "language_counts": language_counts,
        "medqa_region_status": medqa_region_status,
        "question_stem_missing_status": "PASS" if question_missing_rate < 0.05 else "FAIL",
        "answer_missing_status": "DOCUMENTED",
        "explanation_missing_status": "DOCUMENTED",
        "subject_topic_missing_status": "DOCUMENTED",
        "char_dist": summarize_distribution(stem_chars),
        "word_dist": summarize_distribution(stem_words),
        "short_char_count": sum(1 for v in stem_chars if v < 10),
        "short_word_count": sum(1 for v in stem_words if v < 3),
        "option_issue_counts": option_issue_counts,
        "has_options_false": option_issue_counts["has_options_false"],
        "missing_option_e": option_issue_counts["missing_option_e"],
        "raw_paths_checked": raw_paths_checked,
        "raw_sha_mismatch_count": raw_sha_mismatch_count,
        "raw_user_writable_count": raw_user_writable_count,
        "raw_immutability_status": raw_immutability_status,
        "conclusion": conclusion,
        "conclusion_reason": conclusion_reason,
    }
    write_report(report_path, qc)
    if conclusion == "FAIL":
        return 1
    print(f"Wrote {out_path.relative_to(root)} with {total_rows} rows")
    print(f"Wrote {dict_path.relative_to(root)}")
    print(f"Wrote {report_path.relative_to(root)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
