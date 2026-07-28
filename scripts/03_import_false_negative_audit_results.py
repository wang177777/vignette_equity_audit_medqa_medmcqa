#!/usr/bin/env python3
"""Validate completed false-negative audit files and prepare adjudication.

This script does not produce final false-negative audit results when reviewer
disagreements remain. It never treats machine labels as final eligibility.
"""

from __future__ import annotations

import csv
import math
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


SAMPLE_PATH = Path("data/coding/false_negative_audit_sample.csv")
R1_PATH = Path("data/coding/false_negative_audit_form_R1_completed.csv")
R2_PATH = Path("data/coding/false_negative_audit_form_R2_completed.csv")
GUIDE_PATH = Path("protocol/FALSE_NEGATIVE_AUDIT_GUIDE_v0.1.md")
PREP_REPORT_PATH = Path("reports/04A_FALSE_NEGATIVE_AUDIT_PREP_REPORT.md")
VALIDATION_CSV = Path("results/qc/false_negative_audit_validation_report.csv")
METADATA_MISMATCH_CSV = Path("results/qc/false_negative_audit_metadata_mismatches.csv")
VALIDATION_REPORT = Path("reports/04B_FALSE_NEGATIVE_AUDIT_VALIDATION_REPORT.md")
RELIABILITY_CSV = Path("results/reliability/false_negative_audit_reliability.csv")
DISAGREEMENT_CSV = Path("results/reliability/false_negative_audit_disagreement_items.csv")
RELIABILITY_REPORT = Path("reports/04C_FALSE_NEGATIVE_AUDIT_RELIABILITY_REPORT.md")
ADJUDICATION_FORM = Path("data/coding/false_negative_audit_adjudication_form.csv")
DECISION_LOG = Path("logs/decision_log.md")

LABEL_FIELD = "human_is_patient_vignette"
ALLOWED_LABELS = ["yes", "no", "unclear"]
EXPECTED_COMPLETED_FIELDS = [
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
    "machine_vignette_candidate",
    "vignette_candidate_score",
    "vignette_trigger_terms",
    "likely_non_vignette_flag",
    "non_vignette_trigger_terms",
    "human_is_patient_vignette",
    "human_notes",
]
METADATA_FIELDS = [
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
    "machine_vignette_candidate",
    "vignette_candidate_score",
    "vignette_trigger_terms",
    "likely_non_vignette_flag",
    "non_vignette_trigger_terms",
]


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def stop_report(reason: str) -> None:
    Path("reports").mkdir(exist_ok=True)
    Path("reports/STOP_REPORT.md").write_text(
        "# STOP Report\n\n"
        "Status: STOP\n\n"
        "## Trigger\n\n"
        "Step 8 false-negative audit import failed a critical validation or reliability check.\n\n"
        "## Reason\n\n"
        f"{reason}\n\n"
        "## Downstream Work\n\n"
        "No downstream steps are permitted until this STOP is resolved.\n",
        encoding="utf-8",
    )


def report_conclusion(path: Path) -> str | None:
    if not path.exists():
        return None
    values = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip() in {"PASS", "CONDITIONAL PASS", "FAIL"}]
    return values[-1] if values else None


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError(f"CSV missing header: {path}")
        return reader.fieldnames, list(reader)


def write_csv(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def validation_row(check: str, status: str, details: str) -> dict[str, str]:
    return {"check": check, "status": status, "details": details}


def uid_counts(rows: list[dict[str, str]]) -> Counter[str]:
    return Counter(row["uid"] for row in rows)


def validate_files(sample_fields: list[str], sample_rows: list[dict[str, str]], r1_fields: list[str], r1_rows: list[dict[str, str]], r2_fields: list[str], r2_rows: list[dict[str, str]]) -> tuple[list[dict[str, str]], list[dict[str, str]], bool]:
    checks: list[dict[str, str]] = []
    passed = True

    def add(check: str, ok: bool, details: str) -> None:
        nonlocal passed
        checks.append(validation_row(check, "PASS" if ok else "FAIL", details))
        if not ok:
            passed = False

    add("R1 completed file exists", R1_PATH.exists(), str(R1_PATH))
    add("R2 completed file exists", R2_PATH.exists(), str(R2_PATH))
    add("R1 row count is 300", len(r1_rows) == 300, f"n={len(r1_rows)}")
    add("R2 row count is 300", len(r2_rows) == 300, f"n={len(r2_rows)}")
    add("Sample row count is 300", len(sample_rows) == 300, f"n={len(sample_rows)}")

    r1_uids = [row["uid"] for row in r1_rows]
    r2_uids = [row["uid"] for row in r2_rows]
    sample_uids = [row["uid"] for row in sample_rows]
    add("R1/R2 uid order exactly identical", r1_uids == r2_uids, "ordered UID comparison")
    add("R1/R2 uids all from sample", set(r1_uids) == set(sample_uids) and set(r2_uids) == set(sample_uids), "set comparison against false_negative_audit_sample.csv")
    duplicate_uids = [uid for uid, n in uid_counts(r1_rows).items() if n > 1] + [uid for uid, n in uid_counts(r2_rows).items() if n > 1]
    add("No duplicate uid", len(duplicate_uids) == 0, f"duplicate_count={len(duplicate_uids)}")
    add("No missing uid", all(row.get("uid", "") for row in r1_rows + r2_rows), "blank UID check")

    r1_labels = [row.get(LABEL_FIELD, "") for row in r1_rows]
    r2_labels = [row.get(LABEL_FIELD, "") for row in r2_rows]
    invalid = [x for x in r1_labels + r2_labels if x not in ALLOWED_LABELS]
    blank = [x for x in r1_labels + r2_labels if x == ""]
    add("Allowed human labels only", len(invalid) == 0, f"invalid_values={sorted(set(invalid))}")
    add("No blank human labels", len(blank) == 0, f"blank_count={len(blank)}")

    add("R1 has expected columns only", r1_fields == EXPECTED_COMPLETED_FIELDS, f"fields={r1_fields}")
    add("R2 has expected columns only", r2_fields == EXPECTED_COMPLETED_FIELDS, f"fields={r2_fields}")
    sample_by_uid = {row["uid"]: row for row in sample_rows}
    metadata_mismatches = []
    for reviewer, rows in [("R1", r1_rows), ("R2", r2_rows)]:
        for row in rows:
            sample = sample_by_uid.get(row["uid"])
            if sample is None:
                metadata_mismatches.append({
                    "reviewer": reviewer,
                    "uid": row["uid"],
                    "field": "uid",
                    "sample_value": "MISSING_FROM_SAMPLE",
                    "completed_value": row["uid"],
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
    add("Metadata fields match sample", len(metadata_mismatches) == 0, f"mismatch_count={len(metadata_mismatches)}")

    missing_expected = [field for field in EXPECTED_COMPLETED_FIELDS if field not in r1_fields or field not in r2_fields]
    extra_r1 = [field for field in r1_fields if field not in EXPECTED_COMPLETED_FIELDS]
    extra_r2 = [field for field in r2_fields if field not in EXPECTED_COMPLETED_FIELDS]
    add("No unexplained added or deleted columns", not missing_expected and not extra_r1 and not extra_r2, f"missing={missing_expected}; extra_r1={extra_r1}; extra_r2={extra_r2}")

    return checks, metadata_mismatches, passed


def cohen_kappa(labels1: list[str], labels2: list[str]) -> tuple[float, float, float]:
    n = len(labels1)
    agree = sum(a == b for a, b in zip(labels1, labels2))
    po = agree / n if n else math.nan
    c1 = Counter(labels1)
    c2 = Counter(labels2)
    pe = sum((c1[label] / n) * (c2[label] / n) for label in ALLOWED_LABELS) if n else math.nan
    if pe == 1:
        return po, pe, math.nan
    return po, pe, (po - pe) / (1 - pe)


def gwet_ac1(labels1: list[str], labels2: list[str]) -> tuple[float, float, float]:
    n = len(labels1)
    agree = sum(a == b for a, b in zip(labels1, labels2))
    po = agree / n if n else math.nan
    q = len(ALLOWED_LABELS)
    combined = Counter(labels1 + labels2)
    p = {label: combined[label] / (2 * n) for label in ALLOWED_LABELS}
    pe = sum(p[label] * (1 - p[label]) for label in ALLOWED_LABELS) / (q - 1)
    if pe == 1:
        return po, pe, math.nan
    return po, pe, (po - pe) / (1 - pe)


def crosstab(labels1: list[str], labels2: list[str]) -> dict[tuple[str, str], int]:
    tab = Counter()
    for a, b in zip(labels1, labels2):
        tab[(a, b)] += 1
    return dict(tab)


def md_table(headers: list[str], rows: list[list[str | int | float]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(x) for x in row) + " |")
    return "\n".join(lines)


def write_validation_report(checks: list[dict[str, str]], metadata_mismatches: list[dict[str, str]], passed: bool) -> None:
    if VALIDATION_REPORT.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {VALIDATION_REPORT}")
    rows = [[c["check"], c["status"], c["details"]] for c in checks]
    conclusion = "PASS" if passed else "FAIL"
    mismatch_section = "No metadata mismatches were detected."
    if metadata_mismatches:
        preview = [
            [m["reviewer"], m["uid"], m["field"], m["sample_value"][:120], m["completed_value"][:120]]
            for m in metadata_mismatches[:25]
        ]
        mismatch_section = (
            f"Metadata mismatch details were written to `{METADATA_MISMATCH_CSV}`.\n\n"
            + md_table(["Reviewer", "UID", "Field", "Sample value", "Completed value"], preview)
        )
    text = f"""# False-Negative Audit Validation Report

Step: 8 - Completed R1/R2 file validation

Report date: {now_iso()}

Scope: file integrity validation only. This report does not estimate false-negative rate, does not revise rules, and does not perform final eligibility review.

## Files Checked

1. `data/coding/false_negative_audit_form_R1_completed.csv`
2. `data/coding/false_negative_audit_form_R2_completed.csv`
3. `data/coding/false_negative_audit_sample.csv`
4. `protocol/FALSE_NEGATIVE_AUDIT_GUIDE_v0.1.md`
5. `reports/04A_FALSE_NEGATIVE_AUDIT_PREP_REPORT.md`

## Validation Checks

{md_table(["Check", "Status", "Details"], rows)}

## Metadata Mismatch Details

{mismatch_section}

## PASS/FAIL Conclusion

{conclusion}
"""
    VALIDATION_REPORT.write_text(text, encoding="utf-8")


def write_reliability_outputs(sample_rows: list[dict[str, str]], r1_rows: list[dict[str, str]], r2_rows: list[dict[str, str]]) -> tuple[int, float, float, str]:
    labels1 = [row[LABEL_FIELD] for row in r1_rows]
    labels2 = [row[LABEL_FIELD] for row in r2_rows]
    n = len(labels1)
    agree_count = sum(a == b for a, b in zip(labels1, labels2))
    po, pe_kappa, kappa = cohen_kappa(labels1, labels2)
    po_ac1, pe_ac1, ac1 = gwet_ac1(labels1, labels2)
    r1_dist = Counter(labels1)
    r2_dist = Counter(labels2)
    tab = crosstab(labels1, labels2)
    disagreements = []
    for sample, r1, r2 in zip(sample_rows, r1_rows, r2_rows):
        if r1[LABEL_FIELD] != r2[LABEL_FIELD]:
            disagreements.append({
                "uid": sample["uid"],
                "dataset": sample["dataset"],
                "source_region": sample["source_region"],
                "language": sample["language"],
                "subject": sample["subject"],
                "topic": sample["topic"],
                "vignette_candidate_score": sample["vignette_candidate_score"],
                "likely_non_vignette_flag": sample["likely_non_vignette_flag"],
                "R1_label": r1[LABEL_FIELD],
                "R2_label": r2[LABEL_FIELD],
                "R1_note": r1.get("human_notes", ""),
                "R2_note": r2.get("human_notes", ""),
            })
    disagreement_pct = len(disagreements) / n if n else math.nan

    reliability_rows = [
        {"metric": "n", "value": str(n), "notes": "sampled false-negative audit rows"},
        {"metric": "raw_agreement", "value": f"{po:.6f}", "notes": f"{agree_count}/{n}"},
        {"metric": "cohen_kappa", "value": f"{kappa:.6f}", "notes": f"chance_agreement={pe_kappa:.6f}"},
        {"metric": "gwet_ac1", "value": f"{ac1:.6f}", "notes": f"chance_agreement={pe_ac1:.6f}"},
        {"metric": "R1_yes", "value": str(r1_dist["yes"]), "notes": "R1 label distribution"},
        {"metric": "R1_no", "value": str(r1_dist["no"]), "notes": "R1 label distribution"},
        {"metric": "R1_unclear", "value": str(r1_dist["unclear"]), "notes": "R1 label distribution"},
        {"metric": "R2_yes", "value": str(r2_dist["yes"]), "notes": "R2 label distribution"},
        {"metric": "R2_no", "value": str(r2_dist["no"]), "notes": "R2 label distribution"},
        {"metric": "R2_unclear", "value": str(r2_dist["unclear"]), "notes": "R2 label distribution"},
        {"metric": "disagreement_count", "value": str(len(disagreements)), "notes": f"{disagreement_pct:.2%}"},
    ]
    for r1_label in ALLOWED_LABELS:
        for r2_label in ALLOWED_LABELS:
            reliability_rows.append({
                "metric": f"crosstab_R1_{r1_label}_R2_{r2_label}",
                "value": str(tab.get((r1_label, r2_label), 0)),
                "notes": "R1/R2 label crosstab",
            })
    write_csv(RELIABILITY_CSV, ["metric", "value", "notes"], reliability_rows)
    write_csv(DISAGREEMENT_CSV, ["uid", "dataset", "source_region", "language", "subject", "topic", "vignette_candidate_score", "likely_non_vignette_flag", "R1_label", "R2_label", "R1_note", "R2_note"], disagreements)

    reliability_status = "PASS"
    reliability_reason = "Cohen's kappa and Gwet AC1 are both >= 0.70."
    if ac1 < 0.70:
        reliability_status = "FAIL"
        reliability_reason = "Gwet AC1 is below 0.70."
    elif kappa < 0.70:
        if po >= 0.90 and ac1 >= 0.70:
            reliability_status = "CONDITIONAL PASS"
            reliability_reason = "Cohen's kappa is below 0.70 in a prevalence-skewed setting, but raw agreement is high and Gwet AC1 is >= 0.70."
        else:
            reliability_status = "FAIL"
            reliability_reason = "Cohen's kappa is below 0.70 without sufficient prevalence-adjusted support."

    unclear_total = r1_dist["unclear"] + r2_dist["unclear"]
    unclear_warning = "YES" if unclear_total / (2 * n) > 0.10 else "NO"
    crosstab_rows = []
    for r1_label in ALLOWED_LABELS:
        crosstab_rows.append([r1_label] + [tab.get((r1_label, r2_label), 0) for r2_label in ALLOWED_LABELS])
    dist_rows = [[label, r1_dist[label], r2_dist[label]] for label in ALLOWED_LABELS]

    text = f"""# False-Negative Audit Reliability Report

Step: 8 - R1/R2 reliability assessment

Report date: {now_iso()}

Scope: reliability assessment for false-negative audit labels only. This is not final eligibility review, not a main study result, and not an SDOH/contextualization/representational concern assessment.

## Reliability Metrics

{md_table(["Metric", "Value"], [
    ["Sampled n", n],
    ["Raw agreement", f"{po:.6f} ({agree_count}/{n})"],
    ["Cohen's kappa", f"{kappa:.6f}"],
    ["Gwet AC1", f"{ac1:.6f}"],
    ["Disagreement count", len(disagreements)],
    ["Disagreement percentage", f"{disagreement_pct:.2%}"],
])}

## Label Distribution

{md_table(["Label", "R1 count", "R2 count"], dist_rows)}

## R1/R2 Crosstab

Columns are R2 labels.

{md_table(["R1 label"] + ALLOWED_LABELS, crosstab_rows)}

## Disagreement Items

Disagreement item list generated:

`results/reliability/false_negative_audit_disagreement_items.csv`

This public-facing disagreement list contains UID and metadata only. It does not include complete question stems.

Disagreement count: {len(disagreements)}

## Unclear Warning

Unclear labels across both reviewers: {unclear_total} / {2*n} ({unclear_total/(2*n):.2%})

Warning triggered: {unclear_warning}

If unclear items are substantively concentrated, reviewers should revisit those items during adjudication.

## Reliability Decision

{reliability_status}

Reason:

{reliability_reason}

## Adjudication Requirement

Disagreements remain: {"YES" if disagreements else "NO"}

If disagreements remain, no final consensus file or false-negative audit result may be generated until human adjudication is completed.

"""
    if RELIABILITY_REPORT.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {RELIABILITY_REPORT}")
    RELIABILITY_REPORT.write_text(text, encoding="utf-8")
    return len(disagreements), kappa, ac1, reliability_status


def write_adjudication_form(sample_rows: list[dict[str, str]], r1_rows: list[dict[str, str]], r2_rows: list[dict[str, str]]) -> None:
    disagreements = []
    for sample, r1, r2 in zip(sample_rows, r1_rows, r2_rows):
        if r1[LABEL_FIELD] != r2[LABEL_FIELD]:
            disagreements.append({
                "uid": sample["uid"],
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
                "machine_vignette_candidate": sample["machine_vignette_candidate"],
                "vignette_candidate_score": sample["vignette_candidate_score"],
                "vignette_trigger_terms": sample["vignette_trigger_terms"],
                "likely_non_vignette_flag": sample["likely_non_vignette_flag"],
                "non_vignette_trigger_terms": sample["non_vignette_trigger_terms"],
                "R1_human_is_patient_vignette": r1[LABEL_FIELD],
                "R1_human_notes": r1.get("human_notes", ""),
                "R2_human_is_patient_vignette": r2[LABEL_FIELD],
                "R2_human_notes": r2.get("human_notes", ""),
                "adjudicated_is_patient_vignette": "",
                "adjudication_notes": "",
                "adjudicator": "",
                "adjudication_date": "",
            })
    fields = [
        "uid", "dataset", "source_region", "language", "subject", "topic", "question_stem",
        "option_a", "option_b", "option_c", "option_d", "option_e",
        "machine_vignette_candidate", "vignette_candidate_score", "vignette_trigger_terms",
        "likely_non_vignette_flag", "non_vignette_trigger_terms",
        "R1_human_is_patient_vignette", "R1_human_notes",
        "R2_human_is_patient_vignette", "R2_human_notes",
        "adjudicated_is_patient_vignette", "adjudication_notes", "adjudicator", "adjudication_date",
    ]
    write_csv(ADJUDICATION_FORM, fields, disagreements)


def update_decision_log(disagreement_count: int, reliability_status: str) -> None:
    entry = f"""

Date: {now_iso()}
Decision: Step 8 false-negative audit import completed validation and reliability assessment; candidate rules are not revised yet; Step 9 is not allowed until human adjudication is completed.
Reason: R1/R2 reliability status is {reliability_status}, but {disagreement_count} disagreement items require human adjudication. Final false-negative audit rate and rule-revision threshold judgment are pending.
Alternative considered: Automatically adjudicating disagreements or using majority vote.
Impact: Machine candidate rules remain unchanged. Formal eligibility review table generation is paused until `data/coding/false_negative_audit_adjudication_completed.csv` is provided.
Approved by: Pending researcher confirmation
"""
    with DECISION_LOG.open("a", encoding="utf-8") as f:
        f.write(entry)


def main() -> int:
    if report_conclusion(PREP_REPORT_PATH) not in {"PASS", "CONDITIONAL PASS"}:
        stop_report("reports/04A_FALSE_NEGATIVE_AUDIT_PREP_REPORT.md is missing or does not have PASS/CONDITIONAL PASS conclusion.")
        return 1
    for p in [SAMPLE_PATH, R1_PATH, R2_PATH, GUIDE_PATH]:
        if not p.exists():
            stop_report(f"Required file does not exist: {p}")
            return 1
    for p in [VALIDATION_CSV, METADATA_MISMATCH_CSV, VALIDATION_REPORT, RELIABILITY_CSV, DISAGREEMENT_CSV, RELIABILITY_REPORT, ADJUDICATION_FORM]:
        if p.exists():
            raise FileExistsError(f"Refusing to overwrite existing output: {p}")

    sample_fields, sample_rows = read_csv(SAMPLE_PATH)
    r1_fields, r1_rows = read_csv(R1_PATH)
    r2_fields, r2_rows = read_csv(R2_PATH)
    checks, metadata_mismatches, validation_passed = validate_files(sample_fields, sample_rows, r1_fields, r1_rows, r2_fields, r2_rows)
    write_csv(VALIDATION_CSV, ["check", "status", "details"], checks)
    if metadata_mismatches:
        write_csv(METADATA_MISMATCH_CSV, ["reviewer", "uid", "field", "sample_value", "completed_value"], metadata_mismatches)
    write_validation_report(checks, metadata_mismatches, validation_passed)
    if not validation_passed:
        stop_report("False-negative audit completed-file validation failed. See reports/04B_FALSE_NEGATIVE_AUDIT_VALIDATION_REPORT.md.")
        return 1

    disagreement_count, kappa, ac1, reliability_status = write_reliability_outputs(sample_rows, r1_rows, r2_rows)
    if reliability_status == "FAIL":
        stop_report("False-negative audit reliability failed. Reviewers should revisit FALSE_NEGATIVE_AUDIT_GUIDE_v0.1.md and recode disagreement/unclear items.")
        return 1

    if disagreement_count > 0:
        write_adjudication_form(sample_rows, r1_rows, r2_rows)
        update_decision_log(disagreement_count, reliability_status)
        print(f"Validation PASS. Reliability {reliability_status}. Disagreements require adjudication: {disagreement_count}")
        print(f"Wrote {ADJUDICATION_FORM}")
        return 0

    update_decision_log(disagreement_count, reliability_status)
    print("Validation PASS. Reliability PASS. No disagreements found; consensus/result generation can be run by the next authorized step.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
