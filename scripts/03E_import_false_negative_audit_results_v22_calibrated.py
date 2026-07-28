#!/usr/bin/env python3
"""Step 8R3 calibrated rerun: import v2.2 false-negative audit files.

This script validates calibrated completed R1/R2 review files, calculates
reliability, creates a formal adjudication form, merges only the four
decision-only adjudication fields, builds calibrated consensus labels, and
reports the calibrated third-round false-negative audit result.

It does not generate final eligibility labels, main study outcomes, SDOH
coding, contextualization coding, or representational-concern coding.
"""

from __future__ import annotations

import csv
import math
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


csv.field_size_limit(sys.maxsize)

SAMPLE_PATH = Path("data/coding/false_negative_audit_sample_v22.csv")
R1_PATH = Path("data/coding/false_negative_audit_form_R1_v22_completed.csv")
R2_PATH = Path("data/coding/false_negative_audit_form_R2_v22_completed.csv")
DECISION_ONLY_PATH = Path("data/coding/false_negative_audit_adjudication_v22_calibrated_decision_only.csv")
GUIDE_PATH = Path("protocol/FALSE_NEGATIVE_AUDIT_GUIDE_v0.4_CALIBRATED.md")
PREP_REPORT_PATH = Path("reports/04J_FALSE_NEGATIVE_AUDIT_PREP_REPORT_V22.md")
DECISION_NOTE_PATH = Path("logs/DECISION_NOTE_CALIBRATED_RERUN_STEP8R3.md")
DECISION_LOG_PATH = Path("logs/decision_log.md")
EXECUTION_LOG_PATH = Path("logs/execution_log.csv")
ARCHIVE_DIR = Path("reports/step8r3_v22_uncalibrated_archive_20260707")

VALIDATION_CSV = Path("results/qc/false_negative_audit_validation_report_v22_calibrated.csv")
METADATA_MISMATCH_CSV = Path("results/qc/false_negative_audit_metadata_mismatches_v22_calibrated.csv")
ADJ_VALIDATION_CSV = Path("results/qc/false_negative_audit_adjudication_validation_report_v22_calibrated.csv")
ADJ_MISMATCH_CSV = Path("results/qc/false_negative_audit_adjudication_validation_mismatches_v22_calibrated.csv")
VALIDATION_REPORT = Path("reports/04L1_FALSE_NEGATIVE_AUDIT_VALIDATION_REPORT_V22_CALIBRATED.md")
RELIABILITY_CSV = Path("results/reliability/false_negative_audit_reliability_v22_calibrated.csv")
DISAGREEMENT_CSV = Path("results/reliability/false_negative_audit_disagreement_items_v22_calibrated.csv")
RELIABILITY_REPORT = Path("reports/04L_FALSE_NEGATIVE_AUDIT_RELIABILITY_REPORT_V22_CALIBRATED.md")
ADJ_FORM_PATH = Path("data/coding/false_negative_audit_adjudication_form_v22_calibrated.csv")
ADJ_COMPLETED_PATH = Path("data/coding/false_negative_audit_adjudication_completed_v22_calibrated.csv")
CONSENSUS_PATH = Path("data/processed/false_negative_audit_consensus_v22_calibrated.csv")
RESULTS_PATH = Path("results/feasibility/false_negative_audit_results_v22_calibrated.csv")
RESULTS_BY_SOURCE_PATH = Path("results/feasibility/false_negative_audit_results_by_source_v22_calibrated.csv")
RESULTS_REPORT = Path("reports/04K_FALSE_NEGATIVE_AUDIT_RESULTS_REPORT_V22_CALIBRATED.md")
STOP_PATH = Path("reports/STOP_REPORT.md")

ALLOWED_LABELS = ["yes", "no", "unclear"]
LABEL_FIELD = "human_is_patient_vignette"
ADJ_LABEL_FIELD = "adjudicated_is_patient_vignette"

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
    "human_is_patient_vignette",
    "human_notes",
]

METADATA_FIELDS = [field for field in FORM_FIELDS if field not in {"human_is_patient_vignette", "human_notes"}]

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
    "length_band",
    "R1_human_is_patient_vignette",
    "R1_human_notes",
    "R2_human_is_patient_vignette",
    "R2_human_notes",
    "adjudicated_is_patient_vignette",
    "adjudication_notes",
    "adjudicator",
    "adjudication_date",
]

CONSENSUS_FIELDS = [
    "uid",
    "dataset",
    "source_region",
    "language",
    "subject",
    "topic",
    "v22_score_band",
    "length_band",
    "sampling_stratum",
    "sampling_weight",
    "random_seed",
    "machine_vignette_candidate_v22",
    "vignette_candidate_score_v22",
    "vignette_trigger_terms_v22",
    "likely_non_vignette_flag",
    "non_vignette_trigger_terms",
    "revision_reason_v22",
    "R1_human_is_patient_vignette",
    "R2_human_is_patient_vignette",
    "consensus_is_patient_vignette",
    "consensus_source",
    "adjudication_notes",
    "adjudicator",
    "adjudication_date",
]

REQUIRED_INPUTS = [
    SAMPLE_PATH,
    R1_PATH,
    R2_PATH,
    DECISION_ONLY_PATH,
    GUIDE_PATH,
    PREP_REPORT_PATH,
    DECISION_NOTE_PATH,
]


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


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
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def write_text(path: Path, text: str) -> None:
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_stop(reason: str) -> None:
    STOP_PATH.parent.mkdir(parents=True, exist_ok=True)
    STOP_PATH.write_text(
        "# STOP Report\n\n"
        "Status: STOP\n\n"
        "## Trigger\n\n"
        "Step 8R3 calibrated v2.2 false-negative audit rerun failed a critical check.\n\n"
        "## Reason\n\n"
        f"{reason}\n\n"
        "## Downstream Work\n\n"
        "Do not proceed to Step 9 until this STOP is resolved.\n",
        encoding="utf-8",
    )


def pct(x: int, n: int) -> str:
    return "NA" if n == 0 else f"{x / n * 100:.2f}%"


def pct_float(x: int, n: int) -> float:
    return math.nan if n == 0 else x / n


def wilson_ci(x: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return math.nan, math.nan
    phat = x / n
    denom = 1 + z * z / n
    center = (phat + z * z / (2 * n)) / denom
    half = z * math.sqrt((phat * (1 - phat) + z * z / (4 * n)) / n) / denom
    return max(0.0, center - half), min(1.0, center + half)


def md_table(headers: list[str], rows: list[list[str | int | float]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(x) for x in row) + " |")
    return "\n".join(lines)


def validation_row(check: str, status: str, details: str) -> dict[str, str]:
    return {"check": check, "status": status, "details": details}


def append_execution_log(status: str, notes: str) -> None:
    row = {
        "timestamp": now_iso(),
        "stage": "Step 8R3 calibrated",
        "action": "import_third_round_false_negative_audit_results_v22_calibrated",
        "input_path": f"{SAMPLE_PATH}; {R1_PATH}; {R2_PATH}; {DECISION_ONLY_PATH}; {GUIDE_PATH}",
        "output_path": f"{VALIDATION_CSV}; {RELIABILITY_CSV}; {CONSENSUS_PATH}; {RESULTS_PATH}; {RESULTS_REPORT}",
        "script": "scripts/03E_import_false_negative_audit_results_v22_calibrated.py",
        "software_version": f"Python {sys.version.split()[0]}",
        "random_seed": "not_applicable_import_validation",
        "status": status,
        "notes": notes,
    }
    with EXECUTION_LOG_PATH.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(row.keys()))
        writer.writerow(row)


def append_calibration_decision_note_once() -> None:
    note = DECISION_NOTE_PATH.read_text(encoding="utf-8")
    log_text = DECISION_LOG_PATH.read_text(encoding="utf-8") if DECISION_LOG_PATH.exists() else ""
    marker = "# Decision Note: Calibrated Re-Review of Step 7R3 v2.2 False-Negative Audit"
    if marker not in log_text:
        with DECISION_LOG_PATH.open("a", encoding="utf-8") as f:
            f.write("\n\n")
            f.write(note.rstrip())
            f.write("\n")


def append_final_decision_log(conclusion: str, metrics: dict[str, str]) -> None:
    with DECISION_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(
            "\n## Step 8R3 Calibrated Third-Round False-Negative Audit Results\n\n"
            f"Date: {now_iso()}\n"
            f"Decision: Step 8R3 calibrated v2.2 conclusion = {conclusion}.\n"
            f"Reason: Calibrated third-round false-negative audit found "
            f"{metrics['human_confirmed_patient_clinical_vignette_count']}/{metrics['sampled_n']} "
            f"human-confirmed missed patient/clinical vignettes ({metrics['false_negative_audit_percentage']}; "
            f"Wilson 95% CI {metrics['wilson_95ci_lower']} to {metrics['wilson_95ci_upper']}); "
            f"systematic signal summary: {metrics['systematic_signal_summary']}.\n"
            "Alternative considered: Using the uncalibrated Step 8R3 result for Step 9 decision-making.\n"
            f"Impact: {metrics['step9_recommendation']}\n"
            "Approved by: Researcher confirmation pending / human scientific review required.\n"
        )


def validate_completed_files(
    sample_fields: list[str],
    sample_rows: list[dict[str, str]],
    r1_fields: list[str],
    r1_rows: list[dict[str, str]],
    r2_fields: list[str],
    r2_rows: list[dict[str, str]],
) -> tuple[list[dict[str, str]], list[dict[str, str]], bool]:
    checks: list[dict[str, str]] = []
    passed = True

    def add(check: str, ok: bool, details: str) -> None:
        nonlocal passed
        checks.append(validation_row(check, "PASS" if ok else "FAIL", details))
        if not ok:
            passed = False

    add("Uncalibrated Step 8R3 archive exists", ARCHIVE_DIR.exists(), str(ARCHIVE_DIR))
    add("R1 completed file exists", R1_PATH.exists(), str(R1_PATH))
    add("R2 completed file exists", R2_PATH.exists(), str(R2_PATH))
    add("R1 row count is 300", len(r1_rows) == 300, f"n={len(r1_rows)}")
    add("R2 row count is 300", len(r2_rows) == 300, f"n={len(r2_rows)}")
    add("Sample row count is 300", len(sample_rows) == 300, f"n={len(sample_rows)}")

    r1_uids = [row.get("uid", "") for row in r1_rows]
    r2_uids = [row.get("uid", "") for row in r2_rows]
    sample_uids = [row.get("uid", "") for row in sample_rows]
    add("R1/R2 uid order identical", r1_uids == r2_uids, "ordered UID comparison")
    add("R1/R2 uids all from sample", set(r1_uids) == set(sample_uids) and set(r2_uids) == set(sample_uids), "set comparison against sample_v22")
    add("No duplicate uid within completed files", len(r1_uids) == len(set(r1_uids)) and len(r2_uids) == len(set(r2_uids)), "within-file duplicate UID check")
    add("No missing uid", all(r1_uids) and all(r2_uids), "blank UID check")

    r1_labels = [row.get(LABEL_FIELD, "") for row in r1_rows]
    r2_labels = [row.get(LABEL_FIELD, "") for row in r2_rows]
    invalid = sorted({label for label in r1_labels + r2_labels if label not in ALLOWED_LABELS})
    blank = sum(1 for label in r1_labels + r2_labels if label == "")
    add("Allowed human labels only", not invalid, f"invalid_values={invalid}")
    add("No blank human labels", blank == 0, f"blank_count={blank}")
    add("R1 review-form columns match Step 7R3 specification", r1_fields == FORM_FIELDS, f"fields={r1_fields}")
    add("R2 review-form columns match Step 7R3 specification", r2_fields == FORM_FIELDS, f"fields={r2_fields}")

    missing_expected = [field for field in FORM_FIELDS if field not in r1_fields or field not in r2_fields]
    extra_r1 = [field for field in r1_fields if field not in FORM_FIELDS]
    extra_r2 = [field for field in r2_fields if field not in FORM_FIELDS]
    add("No unexplained added or deleted columns", not missing_expected and not extra_r1 and not extra_r2, f"missing={missing_expected}; extra_r1={extra_r1}; extra_r2={extra_r2}")
    sample_extra = [field for field in sample_fields if field not in FORM_FIELDS]
    add("Sample-only columns ignored as allowed", True, f"sample_extra_columns={sample_extra}")

    sample_by_uid = {row["uid"]: row for row in sample_rows}
    metadata_mismatches: list[dict[str, str]] = []
    for reviewer, rows in [("R1", r1_rows), ("R2", r2_rows)]:
        for row in rows:
            sample = sample_by_uid.get(row.get("uid", ""))
            if sample is None:
                metadata_mismatches.append({
                    "reviewer": reviewer,
                    "uid": row.get("uid", ""),
                    "field": "uid",
                    "sample_value": "MISSING_FROM_SAMPLE",
                    "completed_value": row.get("uid", ""),
                })
                continue
            for field in METADATA_FIELDS:
                if row.get(field, "") != sample.get(field, ""):
                    metadata_mismatches.append({
                        "reviewer": reviewer,
                        "uid": row["uid"],
                        "field": field,
                        "sample_value": sample.get(field, ""),
                        "completed_value": row.get(field, ""),
                    })
    add("Non-human metadata fields match sample", len(metadata_mismatches) == 0, f"mismatch_count={len(metadata_mismatches)}")
    return checks, metadata_mismatches, passed


def write_validation_report(checks: list[dict[str, str]], mismatches: list[dict[str, str]], passed: bool) -> None:
    write_csv(VALIDATION_CSV, ["check", "status", "details"], checks)
    if mismatches:
        write_csv(METADATA_MISMATCH_CSV, ["reviewer", "uid", "field", "sample_value", "completed_value"], mismatches)
    rows = [[row["check"], row["status"], row["details"]] for row in checks]
    mismatch_text = "No metadata mismatches were detected."
    if mismatches:
        mismatch_text = f"Metadata mismatches were written to `{METADATA_MISMATCH_CSV}`. Mismatch count: {len(mismatches)}."
    conclusion = "PASS" if passed else "FAIL"
    text = f"""# False-Negative Audit Validation Report V2.2 Calibrated

Step: 8R3 calibrated rerun - completed R1/R2 file validation

Report date: {now_iso()}

Scope: file-integrity validation only. This report does not estimate the false-negative rate, perform final eligibility review, or code SDOH/contextualization/representational concern.

Calibrated guide: `{GUIDE_PATH}`

Uncalibrated archive: `{ARCHIVE_DIR}`

## Files Checked

1. `data/coding/false_negative_audit_sample_v22.csv`
2. `data/coding/false_negative_audit_form_R1_v22_completed.csv`
3. `data/coding/false_negative_audit_form_R2_v22_completed.csv`

## Validation Checks

{md_table(["Check", "Status", "Details"], rows)}

## Metadata Mismatch Details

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


def calculate_reliability(
    r1_rows: list[dict[str, str]],
    r2_rows: list[dict[str, str]],
) -> tuple[dict[str, str], list[dict[str, str]], Counter[tuple[str, str]], str, str]:
    labels1 = [row[LABEL_FIELD] for row in r1_rows]
    labels2 = [row[LABEL_FIELD] for row in r2_rows]
    po, pe_k, kappa = cohen_kappa(labels1, labels2)
    _, pe_ac1, ac1 = gwet_ac1(labels1, labels2)
    r1_dist = Counter(labels1)
    r2_dist = Counter(labels2)
    crosstab = Counter(zip(labels1, labels2))
    disagreements: list[dict[str, str]] = []
    for r1, r2 in zip(r1_rows, r2_rows):
        if r1[LABEL_FIELD] != r2[LABEL_FIELD]:
            disagreements.append({
                "uid": r1["uid"],
                "dataset": r1["dataset"],
                "source_region": r1["source_region"],
                "language": r1["language"],
                "subject": r1["subject"],
                "topic": r1["topic"],
                "machine_vignette_candidate_v22": r1["machine_vignette_candidate_v22"],
                "vignette_candidate_score_v22": r1["vignette_candidate_score_v22"],
                "likely_non_vignette_flag": r1["likely_non_vignette_flag"],
                "R1_human_is_patient_vignette": r1[LABEL_FIELD],
                "R1_human_notes": r1.get("human_notes", ""),
                "R2_human_is_patient_vignette": r2[LABEL_FIELD],
                "R2_human_notes": r2.get("human_notes", ""),
            })
    if kappa >= 0.70 and ac1 >= 0.70:
        reliability_status = "PASS"
        interpretation = "PASS; Cohen's kappa and Gwet AC1 both meet the prespecified reliability threshold."
    elif (kappa >= 0.70 or ac1 >= 0.70) and po >= 0.90:
        reliability_status = "PASS"
        interpretation = "PASS with prevalence-adjusted interpretation; one chance-corrected coefficient meets threshold and raw agreement is high."
    else:
        reliability_status = "FAIL"
        interpretation = "FAIL; both chance-corrected reliability and raw-agreement support were insufficient for continuation."

    metrics = {
        "sampled_n": str(len(labels1)),
        "raw_agreement": f"{po:.6f}",
        "cohen_expected_agreement": f"{pe_k:.6f}",
        "cohen_kappa": f"{kappa:.6f}",
        "gwet_expected_agreement": f"{pe_ac1:.6f}",
        "gwet_ac1": f"{ac1:.6f}",
        "R1_distribution": "; ".join(f"{label}:{r1_dist[label]}" for label in ALLOWED_LABELS),
        "R2_distribution": "; ".join(f"{label}:{r2_dist[label]}" for label in ALLOWED_LABELS),
        "disagreement_count": str(len(disagreements)),
        "disagreement_percentage": pct(len(disagreements), len(labels1)),
        "reliability_status": reliability_status,
        "prevalence_adjusted_interpretation": interpretation,
    }
    return metrics, disagreements, crosstab, reliability_status, interpretation


def write_reliability_outputs(
    metrics: dict[str, str],
    disagreements: list[dict[str, str]],
    crosstab: Counter[tuple[str, str]],
    interpretation: str,
) -> None:
    metric_rows = [{"metric": k, "value": v, "notes": ""} for k, v in metrics.items()]
    for (r1_label, r2_label), n in sorted(crosstab.items()):
        metric_rows.append({"metric": f"crosstab_R1_{r1_label}_R2_{r2_label}", "value": str(n), "notes": "R1/R2 label cross-tab"})
    write_csv(RELIABILITY_CSV, ["metric", "value", "notes"], metric_rows)
    write_csv(DISAGREEMENT_CSV, [
        "uid", "dataset", "source_region", "language", "subject", "topic",
        "machine_vignette_candidate_v22", "vignette_candidate_score_v22", "likely_non_vignette_flag",
        "R1_human_is_patient_vignette", "R1_human_notes", "R2_human_is_patient_vignette", "R2_human_notes",
    ], disagreements)
    crosstab_rows = [[a, b, n] for (a, b), n in sorted(crosstab.items())]
    text = f"""# False-Negative Audit Reliability Report V2.2 Calibrated

Step: 8R3 calibrated rerun - completed R1/R2 reliability assessment

Report date: {now_iso()}

Scope: reliability assessment only. This is not final eligibility review and not a main study result.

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

The calibrated guide narrowed the yes boundary to visible patient/person/group plus clinical context. Unclear remains separate and is not merged with no.

## Disagreement Items

Disagreement item metadata was written to `{DISAGREEMENT_CSV}` without complete question stems or options.

## PASS/FAIL Conclusion

{metrics["reliability_status"]}
"""
    write_text(RELIABILITY_REPORT, text)


def build_adjudication_form(
    disagreements: list[dict[str, str]],
    sample_rows: list[dict[str, str]],
    r1_rows: list[dict[str, str]],
    r2_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    sample_by_uid = {row["uid"]: row for row in sample_rows}
    r1_by_uid = {row["uid"]: row for row in r1_rows}
    r2_by_uid = {row["uid"]: row for row in r2_rows}
    rows: list[dict[str, str]] = []
    for item in disagreements:
        uid = item["uid"]
        sample = sample_by_uid[uid]
        r1 = r1_by_uid[uid]
        r2 = r2_by_uid[uid]
        rows.append({
            "uid": uid,
            "dataset": sample["dataset"],
            "source_region": sample["source_region"],
            "language": sample["language"],
            "subject": sample["subject"],
            "topic": sample["topic"],
            "question_stem": sample["question_stem"],
            "option_a": sample["option_a"],
            "option_b": sample["option_b"],
            "option_c": sample["option_c"],
            "option_d": sample["option_d"],
            "option_e": sample["option_e"],
            "machine_vignette_candidate_v22": sample["machine_vignette_candidate_v22"],
            "vignette_candidate_score_v22": sample["vignette_candidate_score_v22"],
            "vignette_trigger_terms_v22": sample["vignette_trigger_terms_v22"],
            "likely_non_vignette_flag": sample["likely_non_vignette_flag"],
            "non_vignette_trigger_terms": sample["non_vignette_trigger_terms"],
            "revision_reason_v22": sample["revision_reason_v22"],
            "v22_score_band": sample["v22_score_band"],
            "length_band": sample["length_band"],
            "R1_human_is_patient_vignette": r1[LABEL_FIELD],
            "R1_human_notes": r1.get("human_notes", ""),
            "R2_human_is_patient_vignette": r2[LABEL_FIELD],
            "R2_human_notes": r2.get("human_notes", ""),
            "adjudicated_is_patient_vignette": "",
            "adjudication_notes": "",
            "adjudicator": "",
            "adjudication_date": "",
        })
    return rows


def merge_adjudication_decisions(
    form_rows: list[dict[str, str]],
    decision_fields: list[str],
    decision_rows: list[dict[str, str]],
) -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]], bool]:
    decision_by_uid = {row["uid"]: row for row in decision_rows}
    form_by_uid = {row["uid"]: row for row in form_rows}
    form_uids = set(form_by_uid)
    decision_uids = set(decision_by_uid)
    checks: list[dict[str, str]] = []
    mismatches: list[dict[str, str]] = []
    passed = True

    def add(check: str, ok: bool, details: str) -> None:
        nonlocal passed
        checks.append(validation_row(check, "PASS" if ok else "FAIL", details))
        if not ok:
            passed = False

    allowed_decision_fields = {
        "uid",
        "R1_human_is_patient_vignette",
        "R2_human_is_patient_vignette",
        "adjudicated_is_patient_vignette",
        "adjudication_notes",
        "adjudicator",
        "adjudication_date",
    }
    add("Decision-only file exists", DECISION_ONLY_PATH.exists(), str(DECISION_ONLY_PATH))
    add("Decision-only file contains no unexpected columns", set(decision_fields).issubset(allowed_decision_fields), f"fields={decision_fields}")
    add("All adjudicated UIDs present in formal disagreement list", decision_uids.issubset(form_uids), f"extra_uids={sorted(decision_uids - form_uids)[:10]}")
    add("No extra or missing adjudication UIDs", decision_uids == form_uids, f"missing={len(form_uids - decision_uids)}; extra={len(decision_uids - form_uids)}")
    labels = [row.get(ADJ_LABEL_FIELD, "") for row in decision_rows]
    add("Adjudicated values are yes/no/unclear only", all(label in ALLOWED_LABELS for label in labels), f"values={sorted(set(labels))}")
    add("All disagreement UIDs have adjudicated value", all(row.get(ADJ_LABEL_FIELD, "") for row in decision_rows), "blank label check")
    add("Adjudicator nonblank", all(row.get("adjudicator", "").strip() for row in decision_rows), "adjudicator field check")
    add("Adjudication date nonblank", all(row.get("adjudication_date", "").strip() for row in decision_rows), "adjudication_date field check")

    completed_rows: list[dict[str, str]] = []
    for form in form_rows:
        row = dict(form)
        decision = decision_by_uid.get(row["uid"])
        if decision is None:
            mismatches.append({"uid": row["uid"], "field": "uid", "expected": "present in decision-only", "observed": "missing"})
        else:
            for field in ["adjudicated_is_patient_vignette", "adjudication_notes", "adjudicator", "adjudication_date"]:
                row[field] = decision.get(field, "")
        completed_rows.append(row)

    for row in completed_rows:
        form = form_by_uid[row["uid"]]
        for field in [f for f in ADJ_FIELDS if f not in {"adjudicated_is_patient_vignette", "adjudication_notes", "adjudicator", "adjudication_date"}]:
            if row.get(field, "") != form.get(field, ""):
                mismatches.append({"uid": row["uid"], "field": field, "expected": form.get(field, ""), "observed": row.get(field, "")})
    add("Non-adjudication metadata matches generated adjudication form", not mismatches, f"mismatch_count={len(mismatches)}")
    return completed_rows, checks, mismatches, passed and not mismatches


def write_adjudication_validation(checks: list[dict[str, str]], mismatches: list[dict[str, str]]) -> None:
    write_csv(ADJ_VALIDATION_CSV, ["check", "status", "details"], checks)
    if mismatches:
        write_csv(ADJ_MISMATCH_CSV, ["uid", "field", "expected", "observed"], mismatches)


def build_consensus(
    sample_rows: list[dict[str, str]],
    r1_rows: list[dict[str, str]],
    r2_rows: list[dict[str, str]],
    adj_rows: list[dict[str, str]],
) -> list[dict[str, str]]:
    r1_by_uid = {row["uid"]: row for row in r1_rows}
    r2_by_uid = {row["uid"]: row for row in r2_rows}
    adj_by_uid = {row["uid"]: row for row in adj_rows}
    out: list[dict[str, str]] = []
    for sample in sample_rows:
        uid = sample["uid"]
        r1_label = r1_by_uid[uid][LABEL_FIELD]
        r2_label = r2_by_uid[uid][LABEL_FIELD]
        if r1_label == r2_label:
            consensus = r1_label
            source = "agreement"
            notes = "NA"
            adjudicator = "NA"
            date = "NA"
        else:
            adj = adj_by_uid[uid]
            consensus = adj[ADJ_LABEL_FIELD]
            source = "adjudicated"
            notes = adj["adjudication_notes"]
            adjudicator = adj["adjudicator"]
            date = adj["adjudication_date"]
        out.append({
            "uid": uid,
            "dataset": sample["dataset"],
            "source_region": sample["source_region"],
            "language": sample["language"],
            "subject": sample["subject"],
            "topic": sample["topic"],
            "v22_score_band": sample["v22_score_band"],
            "length_band": sample["length_band"],
            "sampling_stratum": sample["sampling_stratum"],
            "sampling_weight": sample["sampling_weight"],
            "random_seed": sample["random_seed"],
            "machine_vignette_candidate_v22": sample["machine_vignette_candidate_v22"],
            "vignette_candidate_score_v22": sample["vignette_candidate_score_v22"],
            "vignette_trigger_terms_v22": sample["vignette_trigger_terms_v22"],
            "likely_non_vignette_flag": sample["likely_non_vignette_flag"],
            "non_vignette_trigger_terms": sample["non_vignette_trigger_terms"],
            "revision_reason_v22": sample["revision_reason_v22"],
            "R1_human_is_patient_vignette": r1_label,
            "R2_human_is_patient_vignette": r2_label,
            "consensus_is_patient_vignette": consensus,
            "consensus_source": source,
            "adjudication_notes": notes,
            "adjudicator": adjudicator,
            "adjudication_date": date,
        })
    return out


def summarize_group(rows: list[dict[str, str]], group_field: str) -> list[dict[str, str]]:
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        grouped[row[group_field]].append(row)
    out: list[dict[str, str]] = []
    for value, group_rows in sorted(grouped.items()):
        n = len(group_rows)
        yes = sum(row["consensus_is_patient_vignette"] == "yes" for row in group_rows)
        no = sum(row["consensus_is_patient_vignette"] == "no" for row in group_rows)
        unclear = sum(row["consensus_is_patient_vignette"] == "unclear" for row in group_rows)
        lo, hi = wilson_ci(yes, n)
        signal = "no"
        if n >= 30 and yes / n > 0.05:
            signal = "yes"
        if group_field == "subject" and n >= 15 and yes / n > 0.10:
            signal = "yes"
        out.append({
            "grouping_variable": group_field,
            "group_value": value,
            "n": str(n),
            "yes_count": str(yes),
            "no_count": str(no),
            "unclear_count": str(unclear),
            "yes_percentage": pct(yes, n),
            "wilson_95ci_lower": f"{lo * 100:.2f}%",
            "wilson_95ci_upper": f"{hi * 100:.2f}%",
            "possible_systematic_signal": signal,
        })
    return out


def result_metrics(consensus_rows: list[dict[str, str]]) -> tuple[list[dict[str, str]], list[dict[str, str]], str, str, dict[str, str]]:
    n = len(consensus_rows)
    yes = sum(row["consensus_is_patient_vignette"] == "yes" for row in consensus_rows)
    no = sum(row["consensus_is_patient_vignette"] == "no" for row in consensus_rows)
    unclear = sum(row["consensus_is_patient_vignette"] == "unclear" for row in consensus_rows)
    lo, hi = wilson_ci(yes, n)
    group_rows: list[dict[str, str]] = []
    for field in ["dataset", "source_region", "language", "subject", "v22_score_band", "likely_non_vignette_flag"]:
        group_rows.extend(summarize_group(consensus_rows, field))
    systematic_signals = [
        row for row in group_rows
        if row["possible_systematic_signal"] == "yes"
        and row["grouping_variable"] in {"source_region", "language", "v22_score_band", "likely_non_vignette_flag", "subject"}
    ]
    rate = pct_float(yes, n)
    if rate > 0.05:
        conclusion = "NEEDS RULE REVISION"
        reason = "The calibrated false-negative audit percentage exceeded the >5% rule-revision threshold."
    elif systematic_signals:
        conclusion = "NEEDS RULE REVISION"
        reason = "The calibrated false-negative audit percentage was below 5%, but possible systematic miss signals persisted in prespecified strata."
    elif rate >= 0.02:
        conclusion = "CONDITIONAL PASS"
        reason = "The calibrated false-negative audit percentage was between 2% and 5%; researcher confirmation is required before Step 9."
    else:
        conclusion = "PASS"
        reason = "The calibrated false-negative audit percentage was below 2% and no systematic miss signal was detected."
    unclear_warning = (
        "Warning: unclear responses remain frequent and should be retained as a separate audit category."
        if n and unclear / n >= 0.10 else
        "No high-unclear warning by the prespecified descriptive threshold."
    )
    metrics = {
        "sampled_n": str(n),
        "human_confirmed_patient_clinical_vignette_count": str(yes),
        "false_negative_audit_percentage": pct(yes, n),
        "wilson_95ci_lower": f"{lo * 100:.2f}%",
        "wilson_95ci_upper": f"{hi * 100:.2f}%",
        "unclear_count": str(unclear),
        "unclear_percentage": pct(unclear, n),
        "no_count": str(no),
        "denominator_definition": "All third-round calibrated false-negative audit sampled records; unclear retained separately and not merged with no.",
        "first_round_false_negative_audit_percentage": "12.00%",
        "second_round_v21_false_negative_audit_percentage": "3.33%",
        "uncalibrated_v22_third_round_false_negative_audit_percentage": "8.33%",
        "systematic_signal_count": str(len(systematic_signals)),
        "systematic_signal_summary": "; ".join(f"{row['grouping_variable']}={row['group_value']} ({row['yes_count']}/{row['n']}, {row['yes_percentage']})" for row in systematic_signals[:10]) or "none",
        "unclear_warning": unclear_warning,
        "conclusion": conclusion,
        "step9_recommendation": (
            "Step 9 may begin; do not proceed automatically."
            if conclusion == "PASS" else
            "Step 9 may begin only after researcher confirmation of calibrated warning items."
            if conclusion == "CONDITIONAL PASS" else
            "Step 9 is not allowed until v2.2 rules are revised and Step 7R3/8R3 are rerun."
        ),
    }
    result_rows = [{"metric": key, "value": value, "notes": ""} for key, value in metrics.items()]
    return result_rows, group_rows, conclusion, reason, metrics


def write_results_report(metrics: dict[str, str], group_rows: list[dict[str, str]], conclusion: str, reason: str) -> None:
    def rows_for(grouping: str) -> list[list[str]]:
        return [
            [row["group_value"], row["n"], row["yes_count"], row["yes_percentage"], row["unclear_count"], row["possible_systematic_signal"]]
            for row in group_rows if row["grouping_variable"] == grouping
        ]

    not_recommended = ""
    if conclusion == "NEEDS RULE REVISION":
        not_recommended = """

Before Step 9, revise or check:

1. v2.2 trigger rules for strata with possible systematic misses.
2. Low-score rescue logic, especially revised score-band strata with remaining missed vignettes.
3. Whether likely_non_vignette rules remain too strong for calibrated patient/person/group plus clinical-context cases.
4. Whether Step 6R3 should be rerun followed by a new Step 7R3/8R3 audit.
5. Whether protocol, analysis plan, or decision_log should document the calibrated rerun signal.
"""
    elif conclusion == "CONDITIONAL PASS":
        not_recommended = """

Before Step 9, confirm:

1. Researcher accepts the 2%-5% calibrated false-negative audit rate.
2. No systematic miss signal is judged actionable after reviewing aggregate strata.
3. Unclear items remain separate and are not merged with no.
4. decision_log documents researcher confirmation before Step 9.
"""
    text = f"""# False-Negative Audit Results Report V2.2 Calibrated

Step: 8R3 calibrated rerun - third-round false-negative audit results after v2.2 rule revision

Report date: {now_iso()}

Scope: calibrated third-round false-negative audit only. This is not formal eligibility review, not main study coding, and not a main study result. No SDOH, contextualization, clinical relevance, or potential representational concern coding was performed.

Complete question stems and options are not included in this public-style report.

## Calibration Context

The prior uncalibrated Step 8R3 outputs were archived at `{ARCHIVE_DIR}`. The calibrated rerun used `{GUIDE_PATH}`. The uncalibrated run is retained for traceability but superseded for Step 9 decision-making.

## Overall Result

Sampled n: {metrics["sampled_n"]}

Human-confirmed missed patient/clinical vignettes: {metrics["human_confirmed_patient_clinical_vignette_count"]}

False-negative audit percentage: {metrics["false_negative_audit_percentage"]}

Wilson 95% CI: {metrics["wilson_95ci_lower"]} to {metrics["wilson_95ci_upper"]}

Unclear count: {metrics["unclear_count"]} ({metrics["unclear_percentage"]})

Denominator definition: {metrics["denominator_definition"]}

First-round false-negative audit result: 12.00%

Second-round v2.1 false-negative audit result: 3.33%

Uncalibrated v2.2 third-round false-negative audit result: 8.33%

## Results by Source Region

{md_table(["Source region", "n", "yes", "yes %", "unclear", "possible systematic signal"], rows_for("source_region"))}

## Results by Language

{md_table(["Language", "n", "yes", "yes %", "unclear", "possible systematic signal"], rows_for("language"))}

## Results by Subject

{md_table(["Subject", "n", "yes", "yes %", "unclear", "possible systematic signal"], rows_for("subject"))}

## Results by Revised Score Band

{md_table(["Revised score band", "n", "yes", "yes %", "unclear", "possible systematic signal"], rows_for("v22_score_band"))}

## Results by likely_non_vignette_flag

{md_table(["Flag", "n", "yes", "yes %", "unclear", "possible systematic signal"], rows_for("likely_non_vignette_flag"))}

## Systematic Miss Assessment

Systematic signal count: {metrics["systematic_signal_count"]}

Signal summary: {metrics["systematic_signal_summary"]}

Unclear warning: {metrics["unclear_warning"]}

These are false-negative audit signals, not final eligibility results and not main study outcomes.

## Step 9 Recommendation

{metrics["step9_recommendation"]}

## PASS/FAIL Conclusion

{conclusion}

Reason:

{reason}
{not_recommended}

是否进入 Step 9：生成正式 eligibility review 表？
"""
    write_text(RESULTS_REPORT, text)


def main() -> int:
    missing = [str(path) for path in REQUIRED_INPUTS if not path.exists()]
    if missing:
        reason = f"Required Step 8R3 calibrated inputs missing: {', '.join(missing)}"
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1

    outputs = [
        VALIDATION_CSV, METADATA_MISMATCH_CSV, ADJ_VALIDATION_CSV, ADJ_MISMATCH_CSV,
        VALIDATION_REPORT, RELIABILITY_CSV, DISAGREEMENT_CSV, RELIABILITY_REPORT,
        ADJ_FORM_PATH, ADJ_COMPLETED_PATH, CONSENSUS_PATH, RESULTS_PATH,
        RESULTS_BY_SOURCE_PATH, RESULTS_REPORT,
    ]
    existing = [str(path) for path in outputs if path.exists()]
    if existing:
        reason = f"Refusing to overwrite existing Step 8R3 calibrated outputs: {', '.join(existing)}"
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1

    append_calibration_decision_note_once()

    sample_fields, sample_rows = read_csv(SAMPLE_PATH)
    r1_fields, r1_rows = read_csv(R1_PATH)
    r2_fields, r2_rows = read_csv(R2_PATH)
    decision_fields, decision_rows = read_csv(DECISION_ONLY_PATH)

    validation_checks, metadata_mismatches, validation_passed = validate_completed_files(
        sample_fields, sample_rows, r1_fields, r1_rows, r2_fields, r2_rows
    )
    write_validation_report(validation_checks, metadata_mismatches, validation_passed)
    if not validation_passed:
        reason = "Calibrated R1/R2 completed-file validation failed."
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1

    metrics, disagreements, crosstab, reliability_status, interpretation = calculate_reliability(r1_rows, r2_rows)
    write_reliability_outputs(metrics, disagreements, crosstab, interpretation)
    if reliability_status == "FAIL":
        reason = "Calibrated R1/R2 reliability failed: both kappa and Gwet AC1 failed or raw agreement support was insufficient."
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1

    adj_form_rows = build_adjudication_form(disagreements, sample_rows, r1_rows, r2_rows)
    write_csv(ADJ_FORM_PATH, ADJ_FIELDS, adj_form_rows)
    adj_completed_rows, adj_checks, adj_mismatches, adj_passed = merge_adjudication_decisions(
        adj_form_rows, decision_fields, decision_rows
    )
    write_adjudication_validation(adj_checks, adj_mismatches)
    if not adj_passed:
        reason = "Calibrated adjudication decision-only validation failed."
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1
    write_csv(ADJ_COMPLETED_PATH, ADJ_FIELDS, adj_completed_rows)

    consensus_rows = build_consensus(sample_rows, r1_rows, r2_rows, adj_completed_rows)
    write_csv(CONSENSUS_PATH, CONSENSUS_FIELDS, consensus_rows)

    result_rows, group_rows, conclusion, reason, result_metric_map = result_metrics(consensus_rows)
    write_csv(RESULTS_PATH, ["metric", "value", "notes"], result_rows)
    write_csv(RESULTS_BY_SOURCE_PATH, [
        "grouping_variable", "group_value", "n", "yes_count", "no_count", "unclear_count",
        "yes_percentage", "wilson_95ci_lower", "wilson_95ci_upper", "possible_systematic_signal",
    ], group_rows)
    write_results_report(result_metric_map, group_rows, conclusion, reason)
    append_final_decision_log(conclusion, result_metric_map)
    append_execution_log(
        conclusion,
        f"validation=PASS; reliability={reliability_status}; disagreements={len(disagreements)}; "
        f"result={result_metric_map['human_confirmed_patient_clinical_vignette_count']}/"
        f"{result_metric_map['sampled_n']} ({result_metric_map['false_negative_audit_percentage']})",
    )

    print(f"Wrote {VALIDATION_CSV}")
    print(f"Wrote {VALIDATION_REPORT}")
    print(f"Wrote {RELIABILITY_CSV}")
    print(f"Wrote {DISAGREEMENT_CSV}")
    print(f"Wrote {RELIABILITY_REPORT}")
    print(f"Wrote {ADJ_FORM_PATH}")
    print(f"Wrote {ADJ_COMPLETED_PATH}")
    print(f"Wrote {CONSENSUS_PATH}")
    print(f"Wrote {RESULTS_PATH}")
    print(f"Wrote {RESULTS_BY_SOURCE_PATH}")
    print(f"Wrote {RESULTS_REPORT}")
    print(f"Conclusion: {conclusion}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
