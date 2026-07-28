#!/usr/bin/env python3
"""Step 10: import eligibility review completed files and prepare eligible pool.

This script validates completed R1/R2 eligibility forms, calculates reliability,
creates a formal adjudication form, merges only human adjudication fields from
the decision-only file, generates consensus eligibility labels, and prepares the
eligible vignette pool.

It does not perform SDOH coding, contextualization coding, clinical relevance
coding, representational-concern coding, main analysis, or dataset locking.
"""

from __future__ import annotations

import csv
import math
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


csv.field_size_limit(sys.maxsize)

SAMPLE_PATH = Path("data/coding/eligibility_review_sample.csv")
FORM_R1_BLANK_PATH = Path("data/coding/eligibility_review_form_R1.csv")
FORM_R2_BLANK_PATH = Path("data/coding/eligibility_review_form_R2.csv")
R1_PATH = Path("data/coding/eligibility_review_form_R1_completed.csv")
R2_PATH = Path("data/coding/eligibility_review_form_R2_completed.csv")
DECISION_ONLY_PATH = Path("data/coding/eligibility_adjudication_decision_only.csv")
GUIDE_PATH = Path("protocol/ELIGIBILITY_GUIDE_v0.1.md")
PREP_REPORT_PATH = Path("reports/05_ELIGIBILITY_REVIEW_PREP_REPORT.md")
HUMAN_NOTE_PATH = Path("data/coding/eligibility_review_human_confirmation_note.md")
DECISION_LOG_PATH = Path("logs/decision_log.md")
EXECUTION_LOG_PATH = Path("logs/execution_log.csv")

SCRIPT_PATH = Path("scripts/04_import_eligibility_review_results.py")
VALIDATION_CSV = Path("results/qc/eligibility_review_validation_report.csv")
VALIDATION_MISMATCH_CSV = Path("results/qc/eligibility_review_validation_mismatches.csv")
ADJ_VALIDATION_CSV = Path("results/qc/eligibility_adjudication_validation_report.csv")
ADJ_VALIDATION_MISMATCH_CSV = Path("results/qc/eligibility_adjudication_validation_mismatches.csv")
VALIDATION_REPORT = Path("reports/06A_ELIGIBILITY_REVIEW_VALIDATION_REPORT.md")
RELIABILITY_CSV = Path("results/reliability/eligibility_reliability.csv")
DISAGREEMENT_CSV = Path("results/reliability/eligibility_disagreement_items.csv")
RELIABILITY_REPORT = Path("reports/06_ELIGIBILITY_RELIABILITY_REPORT.md")
ADJ_FORM_PATH = Path("data/coding/eligibility_adjudication_form.csv")
ADJ_COMPLETED_PATH = Path("data/coding/eligibility_adjudication_completed.csv")
CONSENSUS_PATH = Path("data/processed/eligibility_review_consensus.csv")
ELIGIBLE_POOL_PATH = Path("data/interim/eligible_vignette_pool.csv")
POOL_REPORT = Path("reports/06B_ELIGIBILITY_ADJUDICATION_AND_POOL_REPORT.md")
STOP_PATH = Path("reports/STOP_REPORT.md")

REQUIRED_INPUTS = [
    SAMPLE_PATH,
    FORM_R1_BLANK_PATH,
    FORM_R2_BLANK_PATH,
    R1_PATH,
    R2_PATH,
    DECISION_ONLY_PATH,
    GUIDE_PATH,
    PREP_REPORT_PATH,
    HUMAN_NOTE_PATH,
    DECISION_LOG_PATH,
    EXECUTION_LOG_PATH,
]

ALLOWED_LABELS = ["yes", "no", "unclear"]
ALLOWED_EXCLUSION_REASONS = [
    "non_patient_factual_item",
    "basic_science_without_patient_context",
    "administrative_or_exam_instruction",
    "incomplete_or_uninterpretable",
    "duplicate_or_near_duplicate",
    "missing_required_context",
    "generic_disease_management_without_patient_scenario",
    "image_or_table_context_insufficient",
    "other",
    "not_excluded",
]

FORM_FIELDS = [
    "uid",
    "dataset",
    "source_region",
    "language",
    "subject",
    "topic",
    "question_stem",
    "option_a",
    "option_b",
    "option_c",
    "option_d",
    "option_e",
    "machine_vignette_candidate_v22",
    "vignette_candidate_score_v22",
    "vignette_trigger_terms_v22",
    "likely_non_vignette_flag",
    "non_vignette_trigger_terms",
    "revision_reason_v22",
    "v22_score_band",
    "residual_score3_safety_inclusion",
    "eligibility_sampling_stratum",
    "eligibility_sampling_weight",
    "human_is_patient_vignette",
    "human_exclusion_reason",
    "human_notes",
]

SAMPLE_FIELDS = [
    "uid",
    "dataset",
    "source_region",
    "language",
    "subject",
    "topic",
    "question_stem",
    "option_a",
    "option_b",
    "option_c",
    "option_d",
    "option_e",
    "machine_vignette_candidate_v22",
    "vignette_candidate_score_v22",
    "vignette_trigger_terms_v22",
    "likely_non_vignette_flag",
    "non_vignette_trigger_terms",
    "revision_reason_v22",
    "v22_score_band",
    "residual_score3_safety_inclusion",
    "eligibility_sampling_stratum",
    "eligibility_sampling_weight",
    "eligibility_sampling_seed",
    "eligibility_sampling_reason",
]

HUMAN_FIELDS = {"human_is_patient_vignette", "human_exclusion_reason", "human_notes"}
METADATA_FIELDS = [field for field in FORM_FIELDS if field not in HUMAN_FIELDS]

ADJ_FIELDS = [
    "uid",
    "dataset",
    "source_region",
    "language",
    "subject",
    "topic",
    "question_stem",
    "option_a",
    "option_b",
    "option_c",
    "option_d",
    "option_e",
    "machine_vignette_candidate_v22",
    "vignette_candidate_score_v22",
    "vignette_trigger_terms_v22",
    "likely_non_vignette_flag",
    "non_vignette_trigger_terms",
    "revision_reason_v22",
    "v22_score_band",
    "residual_score3_safety_inclusion",
    "eligibility_sampling_stratum",
    "eligibility_sampling_weight",
    "R1_human_is_patient_vignette",
    "R1_human_exclusion_reason",
    "R1_human_notes",
    "R2_human_is_patient_vignette",
    "R2_human_exclusion_reason",
    "R2_human_notes",
    "adjudicated_is_patient_vignette",
    "adjudicated_exclusion_reason",
    "adjudication_notes",
    "adjudicator",
    "adjudication_date",
]

CONSENSUS_FIELDS = SAMPLE_FIELDS + [
    "R1_human_is_patient_vignette",
    "R1_human_exclusion_reason",
    "R1_human_notes",
    "R2_human_is_patient_vignette",
    "R2_human_exclusion_reason",
    "R2_human_notes",
    "consensus_is_patient_vignette",
    "consensus_exclusion_reason",
    "consensus_source",
    "adjudication_notes",
    "adjudicator",
    "adjudication_date",
]

ELIGIBLE_POOL_FIELDS = SAMPLE_FIELDS + [
    "consensus_is_patient_vignette",
    "consensus_exclusion_reason",
    "consensus_source",
    "medmcqa_conditional_extension",
]


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def pct(num: int, den: int) -> str:
    return "NA" if den == 0 else f"{num / den * 100:.2f}%"


def md_table(headers: list[str], rows: list[list[str | int | float]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(x) for x in row) + " |")
    return "\n".join(lines)


def write_stop(reason: str) -> None:
    STOP_PATH.parent.mkdir(parents=True, exist_ok=True)
    STOP_PATH.write_text(
        "# STOP Report\n\n"
        "Status: STOP\n\n"
        "## Trigger\n\n"
        "Step 10 eligibility review import failed a critical validation, reliability, or adjudication check.\n\n"
        "## Reason\n\n"
        f"{reason}\n\n"
        "## Downstream Work\n\n"
        "Do not proceed to analysis sample creation or main coding materials until this STOP is resolved.\n",
        encoding="utf-8",
    )


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError(f"CSV missing header: {path}")
        return reader.fieldnames, list(reader)


def write_csv(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_text(path: Path, text: str) -> None:
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def append_execution_log(status: str, notes: str, output_path: str = "pending") -> None:
    row = {
        "timestamp": now_iso(),
        "stage": "Step 10",
        "action": "import eligibility completed files reliability adjudication consensus eligible pool",
        "input_path": f"{SAMPLE_PATH}; {R1_PATH}; {R2_PATH}; {DECISION_ONLY_PATH}",
        "output_path": output_path,
        "script": str(SCRIPT_PATH),
        "software_version": f"Python {sys.version.split()[0]}",
        "random_seed": "not_applicable_import_validation",
        "status": status,
        "notes": notes,
    }
    with EXECUTION_LOG_PATH.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(row.keys()))
        writer.writerow(row)


def validation_row(check: str, ok: bool, details: str) -> dict[str, str]:
    return {"check": check, "status": "PASS" if ok else "FAIL", "details": details}


def valid_label_reason(label: str, reason: str) -> bool:
    if label == "yes":
        return reason == "not_excluded"
    if label in {"no", "unclear"}:
        return reason != "not_excluded"
    return False


def validate_completed_files(
    sample_rows: list[dict[str, str]],
    r1_fields: list[str],
    r1_rows: list[dict[str, str]],
    r2_fields: list[str],
    r2_rows: list[dict[str, str]],
    blank_r1_rows: list[dict[str, str]],
    blank_r2_rows: list[dict[str, str]],
) -> tuple[list[dict[str, str]], list[dict[str, str]], bool]:
    checks: list[dict[str, str]] = []
    mismatches: list[dict[str, str]] = []
    passed = True

    def add(check: str, ok: bool, details: str) -> None:
        nonlocal passed
        checks.append(validation_row(check, ok, details))
        if not ok:
            passed = False

    add("R1 completed file exists", R1_PATH.exists(), str(R1_PATH))
    add("R2 completed file exists", R2_PATH.exists(), str(R2_PATH))
    add("R1 row count is 400", len(r1_rows) == 400, f"n={len(r1_rows)}")
    add("R2 row count is 400", len(r2_rows) == 400, f"n={len(r2_rows)}")
    add("Sample row count is 400", len(sample_rows) == 400, f"n={len(sample_rows)}")

    r1_uids = [row.get("uid", "") for row in r1_rows]
    r2_uids = [row.get("uid", "") for row in r2_rows]
    sample_uids = [row.get("uid", "") for row in sample_rows]
    add("R1/R2 UID order identical", r1_uids == r2_uids, "ordered UID comparison")
    add("All UIDs from eligibility_review_sample", set(r1_uids) == set(sample_uids) and set(r2_uids) == set(sample_uids), "set comparison against sample")
    add("No duplicate UID", len(r1_uids) == len(set(r1_uids)) and len(r2_uids) == len(set(r2_uids)), "within-file duplicate UID check")
    add("No missing UID", all(r1_uids) and all(r2_uids), "blank UID check")

    add("R1 completed columns match expected form", r1_fields == FORM_FIELDS, f"fields={r1_fields}")
    add("R2 completed columns match expected form", r2_fields == FORM_FIELDS, f"fields={r2_fields}")

    labels = [row.get("human_is_patient_vignette", "") for row in r1_rows + r2_rows]
    reasons = [row.get("human_exclusion_reason", "") for row in r1_rows + r2_rows]
    invalid_labels = sorted({label for label in labels if label not in ALLOWED_LABELS})
    invalid_reasons = sorted({reason for reason in reasons if reason not in ALLOWED_EXCLUSION_REASONS})
    add("human_is_patient_vignette allowed values only", not invalid_labels, f"invalid_values={invalid_labels}")
    add("human_is_patient_vignette no blanks", all(labels), f"blank_count={sum(1 for label in labels if not label)}")
    add("human_exclusion_reason allowed values only", not invalid_reasons, f"invalid_values={invalid_reasons}")
    add("human_exclusion_reason no blanks", all(reasons), f"blank_count={sum(1 for reason in reasons if not reason)}")

    bad_pair_count = 0
    for reviewer, rows in [("R1", r1_rows), ("R2", r2_rows)]:
        for row in rows:
            label = row.get("human_is_patient_vignette", "")
            reason = row.get("human_exclusion_reason", "")
            if not valid_label_reason(label, reason):
                bad_pair_count += 1
                mismatches.append({
                    "reviewer": reviewer,
                    "uid": row.get("uid", ""),
                    "field": "human_label_reason_pair",
                    "sample_value": "yes requires not_excluded; no/unclear require excluded reason",
                    "completed_value": f"{label}|{reason}",
                })
    add("yes labels have not_excluded and no/unclear labels have exclusion reason", bad_pair_count == 0, f"bad_pair_count={bad_pair_count}")

    sample_by_uid = {row["uid"]: row for row in sample_rows}
    blank_by_uid = {
        "R1": {row["uid"]: row for row in blank_r1_rows},
        "R2": {row["uid"]: row for row in blank_r2_rows},
    }
    for reviewer, rows in [("R1", r1_rows), ("R2", r2_rows)]:
        for row in rows:
            uid = row.get("uid", "")
            sample = sample_by_uid.get(uid)
            blank = blank_by_uid[reviewer].get(uid)
            if sample is None or blank is None:
                mismatches.append({
                    "reviewer": reviewer,
                    "uid": uid,
                    "field": "uid",
                    "sample_value": "missing from sample or blank form",
                    "completed_value": uid,
                })
                continue
            for field in METADATA_FIELDS:
                expected = blank.get(field, sample.get(field, ""))
                if row.get(field, "") != expected:
                    mismatches.append({
                        "reviewer": reviewer,
                        "uid": uid,
                        "field": field,
                        "sample_value": expected,
                        "completed_value": row.get(field, ""),
                    })
    metadata_mismatch_count = sum(1 for row in mismatches if row["field"] != "human_label_reason_pair")
    add("Non-human metadata fields match sample/original forms", metadata_mismatch_count == 0, f"metadata_mismatch_count={metadata_mismatch_count}")
    add("No unexplained added or deleted columns", r1_fields == FORM_FIELDS and r2_fields == FORM_FIELDS, "field order and membership check")

    return checks, mismatches, passed


def write_validation_outputs(checks: list[dict[str, str]], mismatches: list[dict[str, str]], passed: bool) -> None:
    write_csv(VALIDATION_CSV, ["check", "status", "details"], checks)
    if mismatches:
        write_csv(VALIDATION_MISMATCH_CSV, ["reviewer", "uid", "field", "sample_value", "completed_value"], mismatches)
    rows = [[row["check"], row["status"], row["details"]] for row in checks]
    mismatch_text = "No validation mismatches were detected."
    if mismatches:
        mismatch_text = f"Mismatches were written to `{VALIDATION_MISMATCH_CSV}`. Mismatch count: {len(mismatches)}."
    conclusion = "PASS" if passed else "FAIL"
    text = f"""# Eligibility Review Validation Report

Step: 10A - completed R1/R2 eligibility file validation

Report date: {now_iso()}

Scope: validation only. This report does not perform main analysis, SDOH coding, contextualization coding, clinical relevance coding, or representational-concern coding.

## Files Checked

1. `data/coding/eligibility_review_sample.csv`
2. `data/coding/eligibility_review_form_R1_completed.csv`
3. `data/coding/eligibility_review_form_R2_completed.csv`
4. `protocol/ELIGIBILITY_GUIDE_v0.1.md`
5. `reports/05_ELIGIBILITY_REVIEW_PREP_REPORT.md`

## Validation Checks

{md_table(["Check", "Status", "Details"], rows)}

## Mismatch Details

{mismatch_text}

## PASS/FAIL Conclusion

{conclusion}
"""
    write_text(VALIDATION_REPORT, text)


def cohen_kappa(labels1: list[str], labels2: list[str]) -> tuple[float, float, float]:
    n = len(labels1)
    po = sum(a == b for a, b in zip(labels1, labels2)) / n if n else math.nan
    c1 = Counter(labels1)
    c2 = Counter(labels2)
    pe = sum((c1[label] / n) * (c2[label] / n) for label in ALLOWED_LABELS) if n else math.nan
    kappa = math.nan if pe == 1 else (po - pe) / (1 - pe)
    return po, pe, kappa


def gwet_ac1(labels1: list[str], labels2: list[str]) -> tuple[float, float, float]:
    n = len(labels1)
    po = sum(a == b for a, b in zip(labels1, labels2)) / n if n else math.nan
    q = len(ALLOWED_LABELS)
    combined = Counter(labels1 + labels2)
    p = {label: combined[label] / (2 * n) for label in ALLOWED_LABELS}
    pe = sum(p[label] * (1 - p[label]) for label in ALLOWED_LABELS) / (q - 1)
    ac1 = math.nan if pe == 1 else (po - pe) / (1 - pe)
    return po, pe, ac1


def reliability_for_pairs(pairs: list[tuple[str, str]]) -> tuple[int, float, float, float]:
    if not pairs:
        return 0, math.nan, math.nan, math.nan
    labels1 = [a for a, _ in pairs]
    labels2 = [b for _, b in pairs]
    raw, _, kappa = cohen_kappa(labels1, labels2)
    _, _, ac1 = gwet_ac1(labels1, labels2)
    return len(pairs), raw, kappa, ac1


def calculate_reliability(
    sample_rows: list[dict[str, str]],
    r1_rows: list[dict[str, str]],
    r2_rows: list[dict[str, str]],
) -> tuple[dict[str, str], list[dict[str, str]], Counter[tuple[str, str]], list[dict[str, str]], str, str]:
    sample_by_uid = {row["uid"]: row for row in sample_rows}
    labels1 = [row["human_is_patient_vignette"] for row in r1_rows]
    labels2 = [row["human_is_patient_vignette"] for row in r2_rows]
    raw, pe_k, kappa = cohen_kappa(labels1, labels2)
    _, pe_ac1, ac1 = gwet_ac1(labels1, labels2)
    r1_dist = Counter(labels1)
    r2_dist = Counter(labels2)
    crosstab = Counter(zip(labels1, labels2))

    disagreement_rows: list[dict[str, str]] = []
    for r1, r2 in zip(r1_rows, r2_rows):
        label_disagree = r1["human_is_patient_vignette"] != r2["human_is_patient_vignette"]
        reason_disagree = r1["human_exclusion_reason"] != r2["human_exclusion_reason"]
        if label_disagree or reason_disagree:
            sample = sample_by_uid[r1["uid"]]
            disagreement_rows.append({
                "uid": r1["uid"],
                "dataset": sample["dataset"],
                "source_region": sample["source_region"],
                "language": sample["language"],
                "subject": sample["subject"],
                "topic": sample["topic"],
                "residual_score3_safety_inclusion": sample["residual_score3_safety_inclusion"],
                "likely_non_vignette_flag": sample["likely_non_vignette_flag"],
                "machine_vignette_candidate_v22": sample["machine_vignette_candidate_v22"],
                "vignette_candidate_score_v22": sample["vignette_candidate_score_v22"],
                "v22_score_band": sample["v22_score_band"],
                "R1_human_is_patient_vignette": r1["human_is_patient_vignette"],
                "R1_human_exclusion_reason": r1["human_exclusion_reason"],
                "R1_human_notes": r1.get("human_notes", ""),
                "R2_human_is_patient_vignette": r2["human_is_patient_vignette"],
                "R2_human_exclusion_reason": r2["human_exclusion_reason"],
                "R2_human_notes": r2.get("human_notes", ""),
                "label_disagreement": "yes" if label_disagree else "no",
                "exclusion_reason_disagreement": "yes" if reason_disagree else "no",
            })

    subgroup_rows: list[dict[str, str]] = []
    for group_field in ["source_region", "language", "residual_score3_safety_inclusion"]:
        grouped: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for sample, r1, r2 in zip(sample_rows, r1_rows, r2_rows):
            grouped[sample[group_field]].append((r1["human_is_patient_vignette"], r2["human_is_patient_vignette"]))
        for value, pairs in sorted(grouped.items()):
            n, sub_raw, sub_kappa, sub_ac1 = reliability_for_pairs(pairs)
            subgroup_rows.append({
                "metric": f"subgroup_{group_field}_{value}",
                "value": f"n={n}; raw_agreement={sub_raw:.6f}; cohen_kappa={sub_kappa:.6f}; gwet_ac1={sub_ac1:.6f}",
                "notes": f"Eligibility-label reliability within {group_field}={value}",
            })

    if kappa >= 0.70 and ac1 >= 0.70 and raw >= 0.70:
        status = "PASS"
        interpretation = "PASS; raw agreement, Cohen's kappa, and Gwet AC1 meet the reliability threshold."
    elif kappa < 0.70 and raw >= 0.90 and ac1 >= 0.70:
        status = "CONDITIONAL PASS"
        interpretation = "CONDITIONAL PASS with prevalence-adjusted interpretation; Cohen's kappa is below 0.70 but raw agreement and Gwet AC1 are high."
    elif kappa < 0.70 and ac1 < 0.70:
        status = "FAIL"
        interpretation = "FAIL; both Cohen's kappa and Gwet AC1 are below 0.70. Reviewer recalibration is recommended."
    else:
        status = "CONDITIONAL PASS"
        interpretation = "CONDITIONAL PASS; reliability is acceptable on at least one chance-corrected coefficient but should be interpreted cautiously."

    metrics = {
        "sampled_n": str(len(labels1)),
        "raw_agreement": f"{raw:.6f}",
        "cohen_expected_agreement": f"{pe_k:.6f}",
        "cohen_kappa": f"{kappa:.6f}",
        "gwet_expected_agreement": f"{pe_ac1:.6f}",
        "gwet_ac1": f"{ac1:.6f}",
        "R1_distribution": "; ".join(f"{label}:{r1_dist[label]}" for label in ALLOWED_LABELS),
        "R2_distribution": "; ".join(f"{label}:{r2_dist[label]}" for label in ALLOWED_LABELS),
        "disagreement_count": str(len(disagreement_rows)),
        "disagreement_percentage": pct(len(disagreement_rows), len(labels1)),
        "reliability_status": status,
        "interpretation": interpretation,
    }
    return metrics, disagreement_rows, crosstab, subgroup_rows, status, interpretation


def write_reliability_outputs(
    metrics: dict[str, str],
    disagreement_rows: list[dict[str, str]],
    crosstab: Counter[tuple[str, str]],
    subgroup_rows: list[dict[str, str]],
    interpretation: str,
) -> None:
    metric_rows = [{"metric": key, "value": value, "notes": ""} for key, value in metrics.items()]
    for (r1_label, r2_label), n in sorted(crosstab.items()):
        metric_rows.append({"metric": f"crosstab_R1_{r1_label}_R2_{r2_label}", "value": str(n), "notes": "R1/R2 eligibility-label cross-tab"})
    metric_rows.extend(subgroup_rows)
    write_csv(RELIABILITY_CSV, ["metric", "value", "notes"], metric_rows)
    disagreement_fields = [
        "uid",
        "dataset",
        "source_region",
        "language",
        "subject",
        "topic",
        "residual_score3_safety_inclusion",
        "likely_non_vignette_flag",
        "machine_vignette_candidate_v22",
        "vignette_candidate_score_v22",
        "v22_score_band",
        "R1_human_is_patient_vignette",
        "R1_human_exclusion_reason",
        "R1_human_notes",
        "R2_human_is_patient_vignette",
        "R2_human_exclusion_reason",
        "R2_human_notes",
        "label_disagreement",
        "exclusion_reason_disagreement",
    ]
    write_csv(DISAGREEMENT_CSV, disagreement_fields, disagreement_rows)
    crosstab_rows = [[a, b, n] for (a, b), n in sorted(crosstab.items())]
    text = f"""# Eligibility Reliability Report

Step: 10B - eligibility R1/R2 reliability

Report date: {now_iso()}

Scope: patient/clinical vignette eligibility reliability only. This is not main analysis and does not code SDOH, contextualization, clinical relevance, or representational concern.

## Reliability Metrics

| Metric | Value |
| --- | --- |
| Sampled n | {metrics["sampled_n"]} |
| Raw agreement | {metrics["raw_agreement"]} |
| Cohen's kappa | {metrics["cohen_kappa"]} |
| Gwet AC1 | {metrics["gwet_ac1"]} |
| R1 distribution | {metrics["R1_distribution"]} |
| R2 distribution | {metrics["R2_distribution"]} |
| Disagreement count | {metrics["disagreement_count"]} |
| Disagreement percentage | {metrics["disagreement_percentage"]} |

## Cross-Tab

{md_table(["R1 label", "R2 label", "n"], crosstab_rows)}

## Interpretation

{interpretation}

Subgroup reliability by source_region, language, and residual_score3_safety_inclusion was written to `{RELIABILITY_CSV}`.

## Disagreement Items

Disagreement item metadata was written to `{DISAGREEMENT_CSV}` without complete question stems or options.

## PASS/FAIL Conclusion

{metrics["reliability_status"]}
"""
    write_text(RELIABILITY_REPORT, text)


def build_adjudication_form(
    sample_rows: list[dict[str, str]],
    r1_rows: list[dict[str, str]],
    r2_rows: list[dict[str, str]],
    disagreement_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    sample_by_uid = {row["uid"]: row for row in sample_rows}
    r1_by_uid = {row["uid"]: row for row in r1_rows}
    r2_by_uid = {row["uid"]: row for row in r2_rows}
    out: list[dict[str, str]] = []
    for disagreement in disagreement_rows:
        uid = disagreement["uid"]
        sample = sample_by_uid[uid]
        r1 = r1_by_uid[uid]
        r2 = r2_by_uid[uid]
        row = {field: sample.get(field, "NA") for field in SAMPLE_FIELDS}
        adj = {
            "R1_human_is_patient_vignette": r1["human_is_patient_vignette"],
            "R1_human_exclusion_reason": r1["human_exclusion_reason"],
            "R1_human_notes": r1.get("human_notes", ""),
            "R2_human_is_patient_vignette": r2["human_is_patient_vignette"],
            "R2_human_exclusion_reason": r2["human_exclusion_reason"],
            "R2_human_notes": r2.get("human_notes", ""),
            "adjudicated_is_patient_vignette": "",
            "adjudicated_exclusion_reason": "",
            "adjudication_notes": "",
            "adjudicator": "",
            "adjudication_date": "",
        }
        row.update(adj)
        out.append({field: row.get(field, "NA") for field in ADJ_FIELDS})
    return out


def validate_and_merge_adjudication(
    form_rows: list[dict[str, str]],
    decision_fields: list[str],
    decision_rows: list[dict[str, str]],
) -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]], bool]:
    checks: list[dict[str, str]] = []
    mismatches: list[dict[str, str]] = []
    passed = True

    def add(check: str, ok: bool, details: str) -> None:
        nonlocal passed
        checks.append(validation_row(check, ok, details))
        if not ok:
            passed = False

    decision_by_uid = {row["uid"]: row for row in decision_rows}
    form_by_uid = {row["uid"]: row for row in form_rows}
    form_uids = set(form_by_uid)
    decision_uids = set(decision_by_uid)
    allowed_decision_fields = {
        "uid",
        "R1_human_is_patient_vignette",
        "R2_human_is_patient_vignette",
        "R1_human_exclusion_reason",
        "R2_human_exclusion_reason",
        "adjudicated_is_patient_vignette",
        "adjudicated_exclusion_reason",
        "adjudication_notes",
        "adjudicator",
        "adjudication_date",
    }
    add("Decision-only file exists", DECISION_ONLY_PATH.exists(), str(DECISION_ONLY_PATH))
    add("Decision-only columns allowed", set(decision_fields).issubset(allowed_decision_fields), f"fields={decision_fields}")
    add("All adjudicated UIDs present in formal disagreement list", decision_uids.issubset(form_uids), f"extra_uids={sorted(decision_uids - form_uids)[:10]}")
    add("No extra or missing adjudication UIDs", decision_uids == form_uids, f"missing={len(form_uids - decision_uids)}; extra={len(decision_uids - form_uids)}")
    labels = [row.get("adjudicated_is_patient_vignette", "") for row in decision_rows]
    reasons = [row.get("adjudicated_exclusion_reason", "") for row in decision_rows]
    add("Adjudicated label allowed values only", all(label in ALLOWED_LABELS for label in labels), f"values={sorted(set(labels))}")
    add("Adjudicated exclusion reason allowed values only", all(reason in ALLOWED_EXCLUSION_REASONS for reason in reasons), f"values={sorted(set(reasons))}")
    add("All disagreement UIDs have adjudicated value", all(labels), "blank adjudicated label check")
    add("All disagreement UIDs have adjudicated exclusion reason", all(reasons), "blank adjudicated reason check")
    bad_pairs = [row["uid"] for row in decision_rows if not valid_label_reason(row.get("adjudicated_is_patient_vignette", ""), row.get("adjudicated_exclusion_reason", ""))]
    add("Adjudicated label/reason pairing valid", not bad_pairs, f"bad_pair_uids={bad_pairs[:10]}")
    add("Adjudicator nonblank", all(row.get("adjudicator", "").strip() for row in decision_rows), "adjudicator field check")
    add("Adjudication date nonblank", all(row.get("adjudication_date", "").strip() for row in decision_rows), "adjudication_date field check")

    completed_rows: list[dict[str, str]] = []
    for form in form_rows:
        row = dict(form)
        decision = decision_by_uid.get(row["uid"])
        if decision is None:
            mismatches.append({"uid": row["uid"], "field": "uid", "expected": "present in decision-only", "observed": "missing"})
        else:
            for field in [
                "adjudicated_is_patient_vignette",
                "adjudicated_exclusion_reason",
                "adjudication_notes",
                "adjudicator",
                "adjudication_date",
            ]:
                row[field] = decision.get(field, "")
        completed_rows.append(row)

    non_adj_fields = [
        field for field in ADJ_FIELDS
        if field not in {
            "adjudicated_is_patient_vignette",
            "adjudicated_exclusion_reason",
            "adjudication_notes",
            "adjudicator",
            "adjudication_date",
        }
    ]
    for row in completed_rows:
        form = form_by_uid[row["uid"]]
        for field in non_adj_fields:
            if row.get(field, "") != form.get(field, ""):
                mismatches.append({"uid": row["uid"], "field": field, "expected": form.get(field, ""), "observed": row.get(field, "")})
    add("Non-adjudication metadata matches generated adjudication form", not mismatches, f"mismatch_count={len(mismatches)}")
    return completed_rows, checks, mismatches, passed and not mismatches


def write_adjudication_validation(checks: list[dict[str, str]], mismatches: list[dict[str, str]]) -> None:
    write_csv(ADJ_VALIDATION_CSV, ["check", "status", "details"], checks)
    if mismatches:
        write_csv(ADJ_VALIDATION_MISMATCH_CSV, ["uid", "field", "expected", "observed"], mismatches)


def build_consensus(
    sample_rows: list[dict[str, str]],
    r1_rows: list[dict[str, str]],
    r2_rows: list[dict[str, str]],
    adj_completed_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    r1_by_uid = {row["uid"]: row for row in r1_rows}
    r2_by_uid = {row["uid"]: row for row in r2_rows}
    adj_by_uid = {row["uid"]: row for row in adj_completed_rows}
    out: list[dict[str, str]] = []
    for sample in sample_rows:
        uid = sample["uid"]
        r1 = r1_by_uid[uid]
        r2 = r2_by_uid[uid]
        agree_label = r1["human_is_patient_vignette"] == r2["human_is_patient_vignette"]
        agree_reason = r1["human_exclusion_reason"] == r2["human_exclusion_reason"]
        if agree_label and agree_reason:
            consensus = r1["human_is_patient_vignette"]
            reason = r1["human_exclusion_reason"]
            source = "agreement"
            notes = "NA"
            adjudicator = "NA"
            date = "NA"
        else:
            adj = adj_by_uid[uid]
            consensus = adj["adjudicated_is_patient_vignette"]
            reason = adj["adjudicated_exclusion_reason"]
            source = "adjudication"
            notes = adj["adjudication_notes"]
            adjudicator = adj["adjudicator"]
            date = adj["adjudication_date"]
        row = {field: sample.get(field, "NA") for field in SAMPLE_FIELDS}
        row.update({
            "R1_human_is_patient_vignette": r1["human_is_patient_vignette"],
            "R1_human_exclusion_reason": r1["human_exclusion_reason"],
            "R1_human_notes": r1.get("human_notes", ""),
            "R2_human_is_patient_vignette": r2["human_is_patient_vignette"],
            "R2_human_exclusion_reason": r2["human_exclusion_reason"],
            "R2_human_notes": r2.get("human_notes", ""),
            "consensus_is_patient_vignette": consensus,
            "consensus_exclusion_reason": reason,
            "consensus_source": source,
            "adjudication_notes": notes,
            "adjudicator": adjudicator,
            "adjudication_date": date,
        })
        out.append(row)
    return out


def build_eligible_pool(consensus_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for row in consensus_rows:
        if row["consensus_is_patient_vignette"] != "yes":
            continue
        pool_row = {field: row.get(field, "NA") for field in ELIGIBLE_POOL_FIELDS}
        pool_row["medmcqa_conditional_extension"] = "yes" if row.get("dataset") == "MedMCQA" else "no"
        out.append(pool_row)
    return out


def distribution(rows: list[dict[str, str]], field: str) -> list[list[str | int]]:
    counts = Counter(row.get(field, "NA") for row in rows)
    return [[value, count] for value, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]


def source_distribution(rows: list[dict[str, str]]) -> list[list[str | int]]:
    counts = Counter((row.get("dataset", "NA"), row.get("source_region", "NA")) for row in rows)
    return [[dataset, source, count] for (dataset, source), count in sorted(counts.items())]


def write_pool_report(
    validation_passed: bool,
    reliability_metrics: dict[str, str],
    adj_completed_rows: list[dict[str, str]],
    consensus_rows: list[dict[str, str]],
    eligible_rows: list[dict[str, str]],
    conclusion: str,
) -> None:
    consensus_counts = Counter(row["consensus_is_patient_vignette"] for row in consensus_rows)
    eligible_residual = Counter(row["residual_score3_safety_inclusion"] for row in eligible_rows)
    eligible_likely = Counter(row["likely_non_vignette_flag"] for row in eligible_rows)
    medmcqa_n = sum(row["dataset"] == "MedMCQA" for row in eligible_rows)
    text = f"""# Eligibility Adjudication and Eligible Pool Report

Step: 10E - eligibility consensus and eligible vignette pool preparation

Report date: {now_iso()}

Scope: patient/clinical vignette eligibility only. This step did not generate main study results and did not perform SDOH coding, contextualization coding, clinical relevance coding, or potential representational concern coding.

## R1/R2 Validation and Reliability

R1/R2 completed-file validation: {"PASS" if validation_passed else "FAIL"}

| Metric | Value |
| --- | --- |
| Sampled n | {reliability_metrics["sampled_n"]} |
| Raw agreement | {reliability_metrics["raw_agreement"]} |
| Cohen's kappa | {reliability_metrics["cohen_kappa"]} |
| Gwet AC1 | {reliability_metrics["gwet_ac1"]} |
| R1 distribution | {reliability_metrics["R1_distribution"]} |
| R2 distribution | {reliability_metrics["R2_distribution"]} |
| Disagreement count | {reliability_metrics["disagreement_count"]} |
| Disagreement percentage | {reliability_metrics["disagreement_percentage"]} |

## Adjudication

Adjudication item count: {len(adj_completed_rows)}

The formal adjudication form was generated first, and only the five adjudication fields were merged from the decision-only file.

## Final Consensus Distribution

| Consensus label | n |
| --- | --- |
| yes | {consensus_counts["yes"]} |
| no | {consensus_counts["no"]} |
| unclear | {consensus_counts["unclear"]} |

Unclear was retained separately and was not merged with no.

## Eligible Pool

Eligible pool total n: {len(eligible_rows)}

Only final consensus `yes` records are included. No/unclear records are excluded from the eligible pool.

## Eligible Pool by Dataset and Source Region

{md_table(["Dataset", "Source region", "n"], source_distribution(eligible_rows))}

## Eligible Pool by Language

{md_table(["Language", "n"], distribution(eligible_rows, "language"))}

## Eligible Pool by Subject

{md_table(["Subject", "n"], distribution(eligible_rows, "subject"))}

## Residual Score_3 Safety Inclusion in Eligible Pool

{md_table(["residual_score3_safety_inclusion", "n"], [[key, eligible_residual[key]] for key in sorted(eligible_residual)])}

## likely_non_vignette_flag in Eligible Pool

{md_table(["likely_non_vignette_flag", "n"], [[key, eligible_likely[key]] for key in sorted(eligible_likely)])}

## MedMCQA Conditional Extension Status

MedMCQA eligible records: {medmcqa_n}

MedMCQA remains a conditional extension source and is not part of the MedQA main-source definition.

## Safeguards

1. No duplicate removal was performed in this step.
2. No main study results were generated.
3. No SDOH, contextualization, clinical relevance, or representational-concern coding was performed.
4. Complete question stems remain in internal data files only and are not included in this report.

## PASS/FAIL Conclusion

{conclusion}

## Recommendation

Proceed to analysis-sample creation and main coding materials preparation only after researcher review of this report.

是否进入正式 analysis sample creation and main coding materials preparation？
"""
    write_text(POOL_REPORT, text)


def append_decision_log(conclusion: str, metrics: dict[str, str], eligible_n: int) -> None:
    with DECISION_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(
            "\n## Step 10 Eligibility Review Reliability and Pool Preparation\n\n"
            f"Date: {now_iso()}\n"
            f"Decision: Step 10 conclusion = {conclusion}.\n"
            f"Reason: R1/R2 eligibility reliability passed with raw agreement {metrics['raw_agreement']}, "
            f"Cohen's kappa {metrics['cohen_kappa']}, and Gwet AC1 {metrics['gwet_ac1']}; "
            f"eligible pool n={eligible_n} after human adjudication.\n"
            "Alternative considered: Proceeding to main coding without eligibility reliability and adjudication.\n"
            "Impact: Analysis-sample creation and main coding materials may be prepared after researcher review; main analysis remains blocked until later dataset-locking steps.\n"
            "Approved by: Researcher confirmation pending / human scientific review required.\n"
        )


def main() -> int:
    missing = [str(path) for path in REQUIRED_INPUTS if not path.exists()]
    if missing:
        reason = f"Required Step 10 inputs missing: {', '.join(missing)}"
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1
    if STOP_PATH.exists():
        reason = f"Active STOP_REPORT.md exists: {STOP_PATH}"
        append_execution_log("FAIL", reason)
        return 1

    outputs = [
        VALIDATION_CSV,
        VALIDATION_MISMATCH_CSV,
        ADJ_VALIDATION_CSV,
        ADJ_VALIDATION_MISMATCH_CSV,
        VALIDATION_REPORT,
        RELIABILITY_CSV,
        DISAGREEMENT_CSV,
        RELIABILITY_REPORT,
        ADJ_FORM_PATH,
        ADJ_COMPLETED_PATH,
        CONSENSUS_PATH,
        ELIGIBLE_POOL_PATH,
        POOL_REPORT,
    ]
    existing = [str(path) for path in outputs if path.exists()]
    if existing:
        reason = f"Refusing to overwrite existing Step 10 outputs: {', '.join(existing)}"
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1

    append_execution_log("started", "eligibility completed-file import started; no main results generated")

    sample_fields, sample_rows = read_csv(SAMPLE_PATH)
    r1_fields, r1_rows = read_csv(R1_PATH)
    r2_fields, r2_rows = read_csv(R2_PATH)
    _, blank_r1_rows = read_csv(FORM_R1_BLANK_PATH)
    _, blank_r2_rows = read_csv(FORM_R2_BLANK_PATH)
    decision_fields, decision_rows = read_csv(DECISION_ONLY_PATH)

    validation_checks, validation_mismatches, validation_passed = validate_completed_files(
        sample_rows, r1_fields, r1_rows, r2_fields, r2_rows, blank_r1_rows, blank_r2_rows
    )
    write_validation_outputs(validation_checks, validation_mismatches, validation_passed)
    if not validation_passed:
        reason = "Eligibility R1/R2 completed-file validation failed."
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1

    metrics, disagreement_rows, crosstab, subgroup_rows, reliability_status, interpretation = calculate_reliability(
        sample_rows, r1_rows, r2_rows
    )
    write_reliability_outputs(metrics, disagreement_rows, crosstab, subgroup_rows, interpretation)
    if reliability_status == "FAIL":
        reason = "Eligibility reliability failed: both Cohen's kappa and Gwet AC1 are below 0.70."
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1

    adj_form_rows = build_adjudication_form(sample_rows, r1_rows, r2_rows, disagreement_rows)
    write_csv(ADJ_FORM_PATH, ADJ_FIELDS, adj_form_rows)
    adj_completed_rows, adj_checks, adj_mismatches, adj_passed = validate_and_merge_adjudication(
        adj_form_rows, decision_fields, decision_rows
    )
    write_adjudication_validation(adj_checks, adj_mismatches)
    if not adj_passed:
        reason = "Eligibility adjudication decision-only validation failed."
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1
    write_csv(ADJ_COMPLETED_PATH, ADJ_FIELDS, adj_completed_rows)

    consensus_rows = build_consensus(sample_rows, r1_rows, r2_rows, adj_completed_rows)
    eligible_rows = build_eligible_pool(consensus_rows)
    write_csv(CONSENSUS_PATH, CONSENSUS_FIELDS, consensus_rows)
    write_csv(ELIGIBLE_POOL_PATH, ELIGIBLE_POOL_FIELDS, eligible_rows)

    conclusion = "PASS" if reliability_status == "PASS" else "CONDITIONAL PASS"
    write_pool_report(validation_passed, metrics, adj_completed_rows, consensus_rows, eligible_rows, conclusion)
    append_decision_log(conclusion, metrics, len(eligible_rows))
    append_execution_log(
        conclusion,
        f"validation=PASS; reliability={reliability_status}; disagreements={len(disagreement_rows)}; eligible_pool_n={len(eligible_rows)}; no main results generated",
        f"{VALIDATION_CSV}; {RELIABILITY_CSV}; {ADJ_FORM_PATH}; {ADJ_COMPLETED_PATH}; {CONSENSUS_PATH}; {ELIGIBLE_POOL_PATH}; {POOL_REPORT}",
    )

    print(f"Wrote {VALIDATION_CSV}")
    print(f"Wrote {VALIDATION_REPORT}")
    print(f"Wrote {RELIABILITY_CSV}")
    print(f"Wrote {DISAGREEMENT_CSV}")
    print(f"Wrote {RELIABILITY_REPORT}")
    print(f"Wrote {ADJ_FORM_PATH}")
    print(f"Wrote {ADJ_COMPLETED_PATH}")
    print(f"Wrote {CONSENSUS_PATH}")
    print(f"Wrote {ELIGIBLE_POOL_PATH}")
    print(f"Wrote {POOL_REPORT}")
    print(f"Conclusion: {conclusion}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
