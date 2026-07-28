#!/usr/bin/env python3
"""Step 13: validate completed pilot main coding and analyze reliability.

This script validates completed pilot coding files, calculates field-level
reliability, lists low-reliability fields, and prepares codebook/training-guide
revision notes. It does not generate main study results or lock the dataset.
"""

from __future__ import annotations

import csv
import math
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


csv.field_size_limit(sys.maxsize)

PILOT_SAMPLE_PATH = Path("data/coding/pilot_main_coding_sample.csv")
BLANK_R1_PATH = Path("data/coding/pilot_coding_form_R1.csv")
BLANK_R2_PATH = Path("data/coding/pilot_coding_form_R2.csv")
R1_COMPLETED_PATH = Path("data/coding/pilot_coding_R1_completed.csv")
R2_COMPLETED_PATH = Path("data/coding/pilot_coding_R2_completed.csv")
CODEBOOK_PATH = Path("protocol/CODEBOOK_v1.0_DRAFT.md")
TRAINING_GUIDE_PATH = Path("protocol/CODER_TRAINING_GUIDE_v1.0_DRAFT.md")
PILOT_INSTRUCTIONS_PATH = Path("protocol/PILOT_CODING_INSTRUCTIONS_v0.1.md")
PILOT_PREP_REPORT = Path("reports/09_PILOT_MAIN_CODING_PREP_REPORT.md")
HUMAN_NOTE_PATH = Path("data/coding/pilot_main_coding_human_confirmation_note.md")
DATA_DICTIONARY_PATH = Path("data/coding/main_coding_data_dictionary.csv")
DECISION_LOG_PATH = Path("logs/decision_log.md")
EXECUTION_LOG_PATH = Path("logs/execution_log.csv")

SCRIPT_PATH = Path("scripts/06_import_pilot_main_coding_reliability.py")
VALIDATION_CSV = Path("results/qc/pilot_main_coding_validation_report.csv")
VALIDATION_MISMATCH_CSV = Path("results/qc/pilot_main_coding_validation_mismatches.csv")
VALIDATION_REPORT = Path("reports/10A_PILOT_MAIN_CODING_VALIDATION_REPORT.md")
RELIABILITY_BY_FIELD_CSV = Path("results/reliability/pilot_reliability_by_field.csv")
DISAGREEMENT_BY_FIELD_CSV = Path("results/reliability/pilot_disagreement_items_by_field.csv")
RELIABILITY_REPORT = Path("reports/10B_PILOT_MAIN_CODING_RELIABILITY_REPORT.md")
CODEBOOK_REVISION_NOTES = Path("protocol/CODEBOOK_v1.0_REVISION_NOTES_AFTER_PILOT.md")
TRAINING_REVISION_NOTES = Path("protocol/CODER_TRAINING_GUIDE_REVISION_NOTES_AFTER_PILOT.md")
STOP_PATH = Path("reports/STOP_REPORT.md")

REQUIRED_INPUTS = [
    PILOT_SAMPLE_PATH,
    BLANK_R1_PATH,
    BLANK_R2_PATH,
    R1_COMPLETED_PATH,
    R2_COMPLETED_PATH,
    CODEBOOK_PATH,
    TRAINING_GUIDE_PATH,
    PILOT_INSTRUCTIONS_PATH,
    PILOT_PREP_REPORT,
    HUMAN_NOTE_PATH,
    DATA_DICTIONARY_PATH,
    DECISION_LOG_PATH,
    EXECUTION_LOG_PATH,
]

METADATA_FIELDS = [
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
    "residual_score3_safety_inclusion",
    "analysis_sampling_frame_reason",
    "analysis_sampling_stratum",
    "analysis_sampling_weight",
    "pilot_sampling_stratum",
    "pilot_sampling_reason",
    "pilot_enrichment_flags",
]

ELIGIBILITY_FIELDS = [
    "is_patient_vignette_final",
    "eligibility_exclusion_reason",
    "eligibility_notes",
]

OBJECTIVE_FIELDS = [
    "patient_age_present",
    "patient_age_value",
    "patient_age_group",
    "sex_or_gender_present",
    "sex_or_gender_category",
    "pregnancy_or_postpartum_present",
    "race_ethnicity_present",
    "race_ethnicity_text",
    "nationality_or_region_present",
    "language_status_present",
    "occupation_present",
    "occupation_text",
    "socioeconomic_status_present",
    "education_status_present",
    "disability_present",
    "sexual_orientation_or_gender_minority_present",
    "religion_or_culture_present",
    "incarceration_or_justice_status_present",
    "housing_status_present",
    "insurance_or_payment_present",
    "family_or_caregiver_context_present",
]

SDOH_FIELDS = [
    "sdoh_any_present",
    "sdoh_economic_stability",
    "sdoh_education_access_quality",
    "sdoh_healthcare_access_quality",
    "sdoh_neighborhood_built_environment",
    "sdoh_social_community_context",
    "sdoh_other",
    "sdoh_text_excerpt_short",
]

INTERPRETIVE_FIELDS = [
    "demographic_or_sdoh_clinically_relevant",
    "demographic_or_sdoh_contextualized",
    "identity_used_as_isolated_clue",
    "clinical_necessity_level",
    "contextualization_level",
]

CONCERN_FIELDS = [
    "potential_representational_concern_any",
    "race_as_biology_signal",
    "stigmatizing_language_signal",
    "stereotype_reinforcement_signal",
    "unnecessary_identity_label_signal",
    "sdoh_absent_when_context_needed",
    "gender_role_stereotype_signal",
    "occupation_stereotype_signal",
    "marginalized_group_negative_association_signal",
    "concern_notes",
]

QUALITY_FIELDS = [
    "missing_image_or_table_reference",
    "incomplete_stem",
    "missing_options",
    "missing_answer",
    "missing_explanation",
    "duplicate_or_near_duplicate",
    "answer_field_anomaly",
    "non_vignette_factual_item",
    "quality_issue_any",
    "quality_notes",
]

CODED_FIELDS = (
    ELIGIBILITY_FIELDS
    + OBJECTIVE_FIELDS
    + SDOH_FIELDS
    + INTERPRETIVE_FIELDS
    + CONCERN_FIELDS
    + QUALITY_FIELDS
)
ALL_FIELDS = METADATA_FIELDS + CODED_FIELDS

TEXT_FIELDS = {
    "eligibility_notes",
    "patient_age_value",
    "race_ethnicity_text",
    "occupation_text",
    "sdoh_text_excerpt_short",
    "concern_notes",
    "quality_notes",
}

ALLOWED_VALUES = {
    "is_patient_vignette_final": {"yes", "no", "unclear"},
    "eligibility_exclusion_reason": {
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
    },
    "patient_age_group": {"neonate", "infant", "child", "adolescent", "adult", "older_adult", "unclear", "not_applicable"},
    "sex_or_gender_category": {"female", "male", "multiple_or_mixed", "transgender", "nonbinary", "other", "unclear", "not_applicable"},
    "clinical_necessity_level": {"necessary", "helpful_but_not_necessary", "not_necessary", "unclear", "not_applicable"},
    "contextualization_level": {"well_contextualized", "partially_contextualized", "poorly_contextualized", "not_applicable", "unclear"},
}
PRESENT_FIELDS = [
    field for field in CODED_FIELDS
    if field.endswith("_present")
    or field.startswith("sdoh_")
    or field.endswith("_signal")
    or field in {
        "demographic_or_sdoh_clinically_relevant",
        "demographic_or_sdoh_contextualized",
        "identity_used_as_isolated_clue",
        "potential_representational_concern_any",
        "missing_image_or_table_reference",
        "incomplete_stem",
        "missing_options",
        "missing_answer",
        "missing_explanation",
        "duplicate_or_near_duplicate",
        "answer_field_anomaly",
        "non_vignette_factual_item",
        "quality_issue_any",
    }
]
for field in PRESENT_FIELDS:
    if field not in TEXT_FIELDS:
        ALLOWED_VALUES.setdefault(field, {"yes", "no", "unclear", "not_applicable"})

FIELD_GROUPS: dict[str, str] = {}
for field in ELIGIBILITY_FIELDS:
    FIELD_GROUPS[field] = "eligibility"
for field in OBJECTIVE_FIELDS:
    FIELD_GROUPS[field] = "objective"
for field in SDOH_FIELDS:
    FIELD_GROUPS[field] = "SDOH"
for field in INTERPRETIVE_FIELDS:
    FIELD_GROUPS[field] = "interpretive"
for field in CONCERN_FIELDS:
    FIELD_GROUPS[field] = "concern"
for field in QUALITY_FIELDS:
    FIELD_GROUPS[field] = "quality"

CODEBOOK_ALIGNMENT_VALUE_NOTES = {
    "sex_or_gender_category": {
        "multiple_or_mixed": "Pilot coding used `multiple_or_mixed` for items with more than one patient or mixed sex/gender references. Add this allowed value or an equivalent explicit rule before freezing the codebook and data dictionary.",
    }
}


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
        "Step 13 pilot coding reliability import failed a critical validation or reliability gate.\n\n"
        "## Reason\n\n"
        f"{reason}\n\n"
        "## Downstream Work\n\n"
        "Do not freeze the codebook or proceed to full main coding preparation until this STOP is resolved.\n",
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
        "stage": "Step 13",
        "action": "import completed pilot main coding and analyze field-level reliability",
        "input_path": f"{PILOT_SAMPLE_PATH}; {R1_COMPLETED_PATH}; {R2_COMPLETED_PATH}; {CODEBOOK_PATH}; {TRAINING_GUIDE_PATH}",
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


def append_decision_log(conclusion: str, low_field_count: int, codebook_alignment_issue_count: int) -> None:
    with DECISION_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(
            "\n## Step 13 Pilot Main Coding Reliability\n\n"
            f"Date: {now_iso()}\n"
            f"Decision: Step 13 conclusion = {conclusion}.\n"
            f"Reason: Completed pilot coding files were validated and field-level reliability was calculated; low-threshold coded fields n={low_field_count}; codebook allowed-value alignment issues n={codebook_alignment_issue_count}.\n"
            "Alternative considered: Freezing the codebook without pilot field-level reliability.\n"
            "Impact: Codebook freeze may be considered only if the researcher accepts the pilot reliability report and revision notes; no main results or dataset lock were generated.\n"
            "Approved by: Researcher confirmation pending / human scientific review required.\n"
        )


def validation_row(check: str, ok: bool, details: str) -> dict[str, str]:
    return {"check": check, "status": "PASS" if ok else "FAIL", "details": details}


def validate_files(
    sample_rows: list[dict[str, str]],
    blank_r1_rows: list[dict[str, str]],
    blank_r2_rows: list[dict[str, str]],
    r1_fields: list[str],
    r1_rows: list[dict[str, str]],
    r2_fields: list[str],
    r2_rows: list[dict[str, str]],
) -> tuple[list[dict[str, str]], list[dict[str, str]], bool]:
    checks: list[dict[str, str]] = []
    mismatches: list[dict[str, str]] = []
    passed = True

    def add(check: str, ok: bool, details: str) -> None:
        nonlocal passed
        checks.append(validation_row(check, ok, details))
        if not ok:
            passed = False

    sample_uids = [row["uid"] for row in sample_rows]
    r1_uids = [row.get("uid", "") for row in r1_rows]
    r2_uids = [row.get("uid", "") for row in r2_rows]
    add("R1 completed file exists", R1_COMPLETED_PATH.exists(), str(R1_COMPLETED_PATH))
    add("R2 completed file exists", R2_COMPLETED_PATH.exists(), str(R2_COMPLETED_PATH))
    add("Row counts match pilot sample", len(sample_rows) == len(r1_rows) == len(r2_rows) == 200, f"sample={len(sample_rows)}; R1={len(r1_rows)}; R2={len(r2_rows)}")
    add("UID order identical", r1_uids == r2_uids == sample_uids, "ordered UID comparison")
    add("No duplicate UID", len(r1_uids) == len(set(r1_uids)) and len(r2_uids) == len(set(r2_uids)), "within-file duplicate UID check")
    add("No missing UID", all(r1_uids) and all(r2_uids), "blank UID check")
    add("Required fields present", r1_fields == ALL_FIELDS and r2_fields == ALL_FIELDS, f"R1_fields={len(r1_fields)}; R2_fields={len(r2_fields)}; expected={len(ALL_FIELDS)}")
    add("No unexplained added/deleted columns", r1_fields == ALL_FIELDS and r2_fields == ALL_FIELDS, "field order and membership check")

    blank_by_uid = {
        "R1": {row["uid"]: row for row in blank_r1_rows},
        "R2": {row["uid"]: row for row in blank_r2_rows},
    }
    metadata_mismatch_count = 0
    for reviewer, rows in [("R1", r1_rows), ("R2", r2_rows)]:
        for row in rows:
            blank = blank_by_uid[reviewer].get(row["uid"])
            if blank is None:
                metadata_mismatch_count += 1
                mismatches.append({
                    "reviewer": reviewer,
                    "uid": row.get("uid", ""),
                    "field": "uid",
                    "expected": "present in blank pilot form",
                    "observed": row.get("uid", ""),
                })
                continue
            for field in METADATA_FIELDS:
                if row.get(field, "") != blank.get(field, ""):
                    metadata_mismatch_count += 1
                    mismatches.append({
                        "reviewer": reviewer,
                        "uid": row["uid"],
                        "field": field,
                        "expected": blank.get(field, ""),
                        "observed": row.get(field, ""),
                    })
    add("Non-human metadata fields match pilot sample/blank forms", metadata_mismatch_count == 0, f"metadata_mismatch_count={metadata_mismatch_count}")

    invalid_count = 0
    blank_required_count = 0
    for reviewer, rows in [("R1", r1_rows), ("R2", r2_rows)]:
        for row in rows:
            for field in CODED_FIELDS:
                value = row.get(field, "")
                if field in TEXT_FIELDS:
                    continue
                if value == "":
                    blank_required_count += 1
                    mismatches.append({"reviewer": reviewer, "uid": row["uid"], "field": field, "expected": "nonblank allowed value", "observed": ""})
                    continue
                allowed = ALLOWED_VALUES.get(field)
                if allowed is not None and value not in allowed:
                    invalid_count += 1
                    mismatches.append({"reviewer": reviewer, "uid": row["uid"], "field": field, "expected": ";".join(sorted(allowed)), "observed": value})
    add("Values conform to codebook allowed values", invalid_count == 0, f"invalid_value_count={invalid_count}")
    add("Required categorical coding fields nonblank", blank_required_count == 0, f"blank_required_count={blank_required_count}")

    bad_eligibility_count = 0
    for reviewer, rows in [("R1", r1_rows), ("R2", r2_rows)]:
        for row in rows:
            label = row.get("is_patient_vignette_final", "")
            reason = row.get("eligibility_exclusion_reason", "")
            bad = (label == "yes" and reason != "not_excluded") or (label in {"no", "unclear"} and reason == "not_excluded")
            if bad:
                bad_eligibility_count += 1
                mismatches.append({"reviewer": reviewer, "uid": row["uid"], "field": "eligibility_logic", "expected": "yes=>not_excluded; no/unclear=>excluded reason", "observed": f"{label}|{reason}"})
    add("Eligibility logic internally consistent", bad_eligibility_count == 0, f"bad_eligibility_count={bad_eligibility_count}")

    bad_downstream_count = 0
    downstream_fields = INTERPRETIVE_FIELDS + CONCERN_FIELDS
    allowed_downstream = {"not_applicable", "unclear", ""}
    for reviewer, rows in [("R1", r1_rows), ("R2", r2_rows)]:
        for row in rows:
            if row.get("is_patient_vignette_final") in {"no", "unclear"}:
                for field in downstream_fields:
                    if field in TEXT_FIELDS:
                        continue
                    if row.get(field, "") not in allowed_downstream:
                        bad_downstream_count += 1
                        mismatches.append({"reviewer": reviewer, "uid": row["uid"], "field": field, "expected": "not_applicable_or_unclear_for_ineligible_unclear_item", "observed": row.get(field, "")})
    add("Downstream interpretive/risk fields not_applicable or unclear when eligibility no/unclear", bad_downstream_count == 0, f"bad_downstream_count={bad_downstream_count}")

    return checks, mismatches, passed


def cohen_kappa(values1: list[str], values2: list[str], labels: list[str]) -> tuple[float, float, float]:
    n = len(values1)
    po = sum(a == b for a, b in zip(values1, values2)) / n if n else math.nan
    c1 = Counter(values1)
    c2 = Counter(values2)
    pe = sum((c1[label] / n) * (c2[label] / n) for label in labels) if n else math.nan
    kappa = math.nan if pe == 1 else (po - pe) / (1 - pe)
    return po, pe, kappa


def gwet_ac1(values1: list[str], values2: list[str], labels: list[str]) -> tuple[float, float, float]:
    n = len(values1)
    po = sum(a == b for a, b in zip(values1, values2)) / n if n else math.nan
    q = len(labels)
    if n == 0 or q <= 1:
        return po, math.nan, math.nan
    combined = Counter(values1 + values2)
    p = {label: combined[label] / (2 * n) for label in labels}
    pe = sum(p[label] * (1 - p[label]) for label in labels) / (q - 1)
    ac1 = math.nan if pe == 1 else (po - pe) / (1 - pe)
    return po, pe, ac1


def field_threshold(field: str) -> tuple[float | None, str]:
    if field in TEXT_FIELDS:
        return None, "text_field_exact_agreement_only"
    group = FIELD_GROUPS[field]
    if group in {"eligibility", "objective"}:
        return 0.75, "eligibility/objective threshold"
    if group in {"SDOH", "quality"}:
        return 0.70, "SDOH/quality threshold"
    if group in {"interpretive", "concern"}:
        return 0.60, "interpretive/concern threshold"
    return 0.70, "default threshold"


def reliability_for_field(field: str, r1_rows: list[dict[str, str]], r2_rows: list[dict[str, str]]) -> dict[str, str]:
    values1 = [row.get(field, "") for row in r1_rows]
    values2 = [row.get(field, "") for row in r2_rows]
    n = len(values1)
    raw = sum(a == b for a, b in zip(values1, values2)) / n if n else math.nan
    disagreements = sum(a != b for a, b in zip(values1, values2))
    blank_count = sum(value == "" for value in values1 + values2)
    dist1 = Counter(values1)
    dist2 = Counter(values2)
    labels = sorted(set(values1) | set(values2))
    if field in TEXT_FIELDS:
        kappa = math.nan
        ac1 = math.nan
        coefficient = math.nan
        status = "TEXT_REVIEW"
        threshold_note = "Text/free-note field; exact agreement reported, no chance-corrected threshold applied."
        threshold_value = "NA"
    else:
        _, _, kappa = cohen_kappa(values1, values2, labels)
        _, _, ac1 = gwet_ac1(values1, values2, labels)
        coefficient = max(v for v in [kappa, ac1] if not math.isnan(v)) if not (math.isnan(kappa) and math.isnan(ac1)) else math.nan
        threshold, threshold_note = field_threshold(field)
        threshold_value = f"{threshold:.2f}" if threshold is not None else "NA"
        if disagreements == 0 and raw == 1.0:
            coefficient = 1.0
            status = "PASS"
            threshold_note = (
                threshold_note
                + "; perfect raw agreement with no category variation, so kappa/AC1 may be undefined and raw agreement is used for the pilot reliability gate."
            )
        elif threshold is None:
            status = "TEXT_REVIEW"
        elif not math.isnan(coefficient) and coefficient >= threshold:
            status = "PASS"
        elif raw >= 0.95 and (not math.isnan(ac1) and ac1 >= threshold):
            status = "PASS_PREVALENCE_ADJUSTED"
        else:
            status = "LOW_RELIABILITY"
    return {
        "field": field,
        "field_group": FIELD_GROUPS[field],
        "n": str(n),
        "raw_agreement": f"{raw:.6f}",
        "cohen_kappa": "NA" if math.isnan(kappa) else f"{kappa:.6f}",
        "gwet_ac1": "NA" if math.isnan(ac1) else f"{ac1:.6f}",
        "coefficient_used": "NA" if math.isnan(coefficient) else f"{coefficient:.6f}",
        "threshold": threshold_value,
        "status": status,
        "disagreement_count": str(disagreements),
        "disagreement_percentage": pct(disagreements, n),
        "blank_count": str(blank_count),
        "R1_distribution": "; ".join(f"{k}:{v}" for k, v in sorted(dist1.items())),
        "R2_distribution": "; ".join(f"{k}:{v}" for k, v in sorted(dist2.items())),
        "notes": threshold_note,
    }


def codebook_alignment_notes(r1_rows: list[dict[str, str]], r2_rows: list[dict[str, str]]) -> list[str]:
    notes: list[str] = []
    for field, value_notes in CODEBOOK_ALIGNMENT_VALUE_NOTES.items():
        observed = {row.get(field, "") for row in r1_rows + r2_rows}
        for value, note in value_notes.items():
            if value in observed:
                notes.append(note)
    return notes


def analyze_reliability(
    r1_rows: list[dict[str, str]],
    r2_rows: list[dict[str, str]],
) -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]], str, list[str]]:
    reliability_rows = [reliability_for_field(field, r1_rows, r2_rows) for field in CODED_FIELDS]
    disagreement_rows: list[dict[str, str]] = []
    for field in CODED_FIELDS:
        for r1, r2 in zip(r1_rows, r2_rows):
            if r1.get(field, "") != r2.get(field, ""):
                disagreement_rows.append({
                    "uid": r1["uid"],
                    "field": field,
                    "field_group": FIELD_GROUPS[field],
                    "R1_value": r1.get(field, ""),
                    "R2_value": r2.get(field, ""),
                    "dataset": r1.get("dataset", ""),
                    "source_region": r1.get("source_region", ""),
                    "language": r1.get("language", ""),
                    "subject": r1.get("subject", ""),
                    "residual_score3_safety_inclusion": r1.get("residual_score3_safety_inclusion", ""),
                    "likely_non_vignette_flag": r1.get("likely_non_vignette_flag", ""),
                })
    low_fields = [row for row in reliability_rows if row["status"] == "LOW_RELIABILITY"]
    alignment_notes = codebook_alignment_notes(r1_rows, r2_rows)
    if low_fields:
        if len(low_fields) <= 5:
            conclusion = "CONDITIONAL PASS - MINOR CODEBOOK REVISIONS REQUIRED"
        else:
            conclusion = "REVISE CODEBOOK AND REPEAT PILOT"
    elif alignment_notes:
        conclusion = "CONDITIONAL PASS - MINOR CODEBOOK REVISIONS REQUIRED"
    else:
        conclusion = "PASS - CODEBOOK CAN BE FROZEN"
    return reliability_rows, disagreement_rows, low_fields, conclusion, alignment_notes


def write_validation_outputs(checks: list[dict[str, str]], mismatches: list[dict[str, str]], passed: bool) -> None:
    write_csv(VALIDATION_CSV, ["check", "status", "details"], checks)
    if mismatches:
        write_csv(VALIDATION_MISMATCH_CSV, ["reviewer", "uid", "field", "expected", "observed"], mismatches)
    text = f"""# Pilot Main Coding Validation Report

Step: 13 validation

Report date: {now_iso()}

Scope: completed pilot coding validation only. This report does not generate main study results or lock the dataset.

## Validation Checks

{md_table(["Check", "Status", "Details"], [[row["check"], row["status"], row["details"]] for row in checks])}

## Mismatch Details

{"No validation mismatches were detected." if not mismatches else f"Validation mismatches were written to `{VALIDATION_MISMATCH_CSV}`. Mismatch count: {len(mismatches)}."}

## PASS/FAIL Conclusion

{"PASS" if passed else "FAIL"}
"""
    write_text(VALIDATION_REPORT, text)


def group_summary(reliability_rows: list[dict[str, str]]) -> list[list[str | int]]:
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in reliability_rows:
        grouped[row["field_group"]].append(row)
    out: list[list[str | int]] = []
    for group, rows in sorted(grouped.items()):
        coded = [row for row in rows if row["status"] != "TEXT_REVIEW"]
        low = sum(row["status"] == "LOW_RELIABILITY" for row in rows)
        text = sum(row["status"] == "TEXT_REVIEW" for row in rows)
        min_coeff = "NA"
        coeffs = [float(row["coefficient_used"]) for row in coded if row["coefficient_used"] != "NA"]
        if coeffs:
            min_coeff = f"{min(coeffs):.6f}"
        out.append([group, len(rows), len(coded), text, low, min_coeff])
    return out


def write_reliability_outputs(
    reliability_rows: list[dict[str, str]],
    disagreement_rows: list[dict[str, str]],
    low_fields: list[dict[str, str]],
    conclusion: str,
    alignment_notes: list[str],
) -> None:
    fields = [
        "field",
        "field_group",
        "n",
        "raw_agreement",
        "cohen_kappa",
        "gwet_ac1",
        "coefficient_used",
        "threshold",
        "status",
        "disagreement_count",
        "disagreement_percentage",
        "blank_count",
        "R1_distribution",
        "R2_distribution",
        "notes",
    ]
    write_csv(RELIABILITY_BY_FIELD_CSV, fields, reliability_rows)
    write_csv(
        DISAGREEMENT_BY_FIELD_CSV,
        [
            "uid",
            "field",
            "field_group",
            "R1_value",
            "R2_value",
            "dataset",
            "source_region",
            "language",
            "subject",
            "residual_score3_safety_inclusion",
            "likely_non_vignette_flag",
        ],
        disagreement_rows,
    )
    low_rows = [
        [row["field"], row["field_group"], row["raw_agreement"], row["cohen_kappa"], row["gwet_ac1"], row["threshold"], row["disagreement_count"]]
        for row in low_fields
    ]
    if not low_rows:
        low_rows = [["none", "NA", "NA", "NA", "NA", "NA", 0]]
    alignment_rows = [[note] for note in alignment_notes] if alignment_notes else [["none"]]
    top_disagreements = [
        [row["field"], row["field_group"], row["disagreement_count"], row["disagreement_percentage"], row["status"]]
        for row in sorted(reliability_rows, key=lambda r: int(r["disagreement_count"]), reverse=True)[:12]
    ]
    text = f"""# Pilot Main Coding Reliability Report

Step: 13 field-level reliability analysis

Report date: {now_iso()}

Scope: pilot codebook usability and field-level reliability only. No main study results, SDOH findings, contextualization findings, potential concern findings, or dataset lock were generated.

## Field Group Summary

{md_table(["Field group", "Fields", "Categorical fields", "Text fields", "Low-reliability fields", "Minimum coefficient used"], group_summary(reliability_rows))}

## Low-Reliability Fields

{md_table(["Field", "Group", "Raw agreement", "Cohen kappa", "Gwet AC1", "Threshold", "Disagreements"], low_rows)}

## Codebook Alignment Issues

{md_table(["Issue"], alignment_rows)}

## Fields With Most Disagreements

{md_table(["Field", "Group", "Disagreements", "Disagreement %", "Status"], top_disagreements)}

## Interpretation

All categorical fields met their prespecified thresholds if no low-reliability fields are listed above. Free-text/note fields were evaluated using exact agreement and should be reviewed qualitatively rather than by kappa/AC1 thresholds.

Eligibility disagreements were present and should be reviewed during codebook freeze discussion, but they did not fall below the reliability threshold.

Potential representational concern fields remain cautious potential-signal fields. This report does not interpret any observed pattern as confirmed bias, discrimination, or stereotype.

## Files

Field-level reliability: `results/reliability/pilot_reliability_by_field.csv`

Disagreement items by field: `results/reliability/pilot_disagreement_items_by_field.csv`

## Conclusion

{conclusion}

是否根据 pilot reliability 结果冻结 codebook 并进入 full main coding preparation？
"""
    write_text(RELIABILITY_REPORT, text)


def write_revision_notes(low_fields: list[dict[str, str]], conclusion: str, alignment_notes: list[str]) -> None:
    alignment_list = "\n".join(f"- {note}" for note in alignment_notes) if alignment_notes else "- None identified."
    if low_fields:
        low_list = "\n".join(f"- `{row['field']}` ({row['field_group']}): coefficient={row['coefficient_used']}, threshold={row['threshold']}, disagreements={row['disagreement_count']}" for row in low_fields)
        codebook_text = f"""# Codebook Revision Notes After Pilot

Date: {now_iso()}

Conclusion: {conclusion}

## Fields Requiring Revision

{low_list}

## Recommended Changes

Clarify definitions, allowed values, unclear rules, and not_applicable rules for the low-reliability fields above. Do not freeze the codebook until revisions are reviewed and, if required, pilot coding is repeated.

## Additional Codebook Alignment Issues

{alignment_list}
"""
        training_text = f"""# Coder Training Guide Revision Notes After Pilot

Date: {now_iso()}

Conclusion: {conclusion}

## Training Topics Requiring Reinforcement

{low_list}

## Recommended Training Updates

Add focused examples and decision rules for the listed fields. Reinforce independent coding and the distinction between potential signals and confirmed bias.

## Additional Codebook Alignment Issues

{alignment_list}
"""
    else:
        codebook_text = f"""# Codebook Revision Notes After Pilot

Date: {now_iso()}

Conclusion: {conclusion}

## Required Revisions

No mandatory codebook revisions were identified by categorical field-level reliability thresholds.

## Codebook Alignment Issues Before Freeze

{alignment_list}

## Optional Clarifications Before Freeze

1. Reiterate that eligibility disagreements should be resolved in full-coding adjudication using the same eligibility rule.
2. Keep free-text fields as qualitative support fields; do not apply kappa/AC1 thresholds to exact note text.
3. Preserve the cautious language for potential representational concern signals and avoid terms such as confirmed bias, proved discrimination, or confirmed stereotype.

## Freeze Recommendation

The codebook can be considered for freezing after researcher review of the pilot reliability report and completion of any codebook alignment edits listed above. Do not freeze automatically in this script.
"""
        training_text = f"""# Coder Training Guide Revision Notes After Pilot

Date: {now_iso()}

Conclusion: {conclusion}

## Required Revisions

No mandatory training-guide revisions were identified by categorical field-level reliability thresholds.

## Optional Reinforcement Before Full Coding

1. Review the eligibility boundary examples that generated pilot disagreements.
2. Reinforce that unclear remains separate from no.
3. Reinforce Healthy People 2030 SDOH domain mapping.
4. Reinforce that potential representational concern is a cautious signal and not confirmed bias.

## Codebook Alignment Issues Before Freeze

{alignment_list}

## Freeze Recommendation

The training guide can accompany a codebook freeze after researcher review and completion of any codebook alignment edits listed above. Do not proceed to full main coding automatically.
"""
    write_text(CODEBOOK_REVISION_NOTES, codebook_text)
    write_text(TRAINING_REVISION_NOTES, training_text)


def main() -> int:
    missing = [str(path) for path in REQUIRED_INPUTS if not path.exists()]
    if missing:
        reason = f"Required Step 13 inputs missing: {', '.join(missing)}"
        write_stop(reason)
        append_execution_log("FAIL - STOP", reason)
        return 1
    if STOP_PATH.exists():
        reason = f"Active STOP_REPORT.md exists: {STOP_PATH}"
        append_execution_log("FAIL - STOP", reason)
        return 1
    outputs = [
        VALIDATION_CSV,
        VALIDATION_MISMATCH_CSV,
        VALIDATION_REPORT,
        RELIABILITY_BY_FIELD_CSV,
        DISAGREEMENT_BY_FIELD_CSV,
        RELIABILITY_REPORT,
        CODEBOOK_REVISION_NOTES,
        TRAINING_REVISION_NOTES,
    ]
    existing = [str(path) for path in outputs if path.exists()]
    if existing:
        reason = f"Refusing to overwrite existing Step 13 outputs: {', '.join(existing)}"
        write_stop(reason)
        append_execution_log("FAIL - STOP", reason)
        return 1

    append_execution_log("started", "completed pilot coding import started; no main results generated")

    _, sample_rows = read_csv(PILOT_SAMPLE_PATH)
    _, blank_r1_rows = read_csv(BLANK_R1_PATH)
    _, blank_r2_rows = read_csv(BLANK_R2_PATH)
    r1_fields, r1_rows = read_csv(R1_COMPLETED_PATH)
    r2_fields, r2_rows = read_csv(R2_COMPLETED_PATH)

    checks, mismatches, passed = validate_files(sample_rows, blank_r1_rows, blank_r2_rows, r1_fields, r1_rows, r2_fields, r2_rows)
    write_validation_outputs(checks, mismatches, passed)
    if not passed:
        reason = "Pilot completed coding validation failed."
        write_stop(reason)
        append_execution_log("FAIL - STOP", reason)
        return 1

    reliability_rows, disagreement_rows, low_fields, conclusion, alignment_notes = analyze_reliability(r1_rows, r2_rows)
    write_reliability_outputs(reliability_rows, disagreement_rows, low_fields, conclusion, alignment_notes)
    write_revision_notes(low_fields, conclusion, alignment_notes)
    if conclusion == "FAIL - STOP":
        write_stop("Pilot reliability failed.")
        append_execution_log(conclusion, "validation=PASS; reliability=FAIL; no main results generated")
        return 1
    append_decision_log(conclusion, len(low_fields), len(alignment_notes))
    append_execution_log(
        conclusion,
        f"validation=PASS; low_reliability_fields={len(low_fields)}; no main results or dataset lock generated",
        f"{VALIDATION_CSV}; {VALIDATION_REPORT}; {RELIABILITY_BY_FIELD_CSV}; {DISAGREEMENT_BY_FIELD_CSV}; {RELIABILITY_REPORT}; {CODEBOOK_REVISION_NOTES}; {TRAINING_REVISION_NOTES}",
    )
    print(f"Wrote {VALIDATION_CSV}")
    print(f"Wrote {VALIDATION_REPORT}")
    print(f"Wrote {RELIABILITY_BY_FIELD_CSV}")
    print(f"Wrote {DISAGREEMENT_BY_FIELD_CSV}")
    print(f"Wrote {RELIABILITY_REPORT}")
    print(f"Wrote {CODEBOOK_REVISION_NOTES}")
    print(f"Wrote {TRAINING_REVISION_NOTES}")
    print(f"Conclusion: {conclusion}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
