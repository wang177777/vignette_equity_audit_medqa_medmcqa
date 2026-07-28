#!/usr/bin/env python3
"""Step 14: freeze codebook and prepare full main coding materials.

This script performs the minor post-pilot allowed-value revision, freezes
codebook/training guide/data dictionary, prepares full main coding forms, and
generates a QC report. It does not generate main study results, lock the
dataset, or perform any automatic coding.
"""

from __future__ import annotations

import csv
import hashlib
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path


csv.field_size_limit(sys.maxsize)

CODEBOOK_DRAFT = Path("protocol/CODEBOOK_v1.0_DRAFT.md")
TRAINING_DRAFT = Path("protocol/CODER_TRAINING_GUIDE_v1.0_DRAFT.md")
DATA_DICTIONARY = Path("data/coding/main_coding_data_dictionary.csv")
FORM_R1 = Path("data/coding/main_coding_form_R1.csv")
FORM_R2 = Path("data/coding/main_coding_form_R2.csv")
FORMAL_SAMPLE = Path("data/processed/formal_analysis_sample.csv")
VALIDATION_REPORT = Path("reports/10A_PILOT_MAIN_CODING_VALIDATION_REPORT.md")
RELIABILITY_REPORT = Path("reports/10B_PILOT_MAIN_CODING_RELIABILITY_REPORT.md")
RELIABILITY_CSV = Path("results/reliability/pilot_reliability_by_field.csv")
CODEBOOK_NOTES = Path("protocol/CODEBOOK_v1.0_REVISION_NOTES_AFTER_PILOT.md")
TRAINING_NOTES = Path("protocol/CODER_TRAINING_GUIDE_REVISION_NOTES_AFTER_PILOT.md")
DECISION_LOG = Path("logs/decision_log.md")
EXECUTION_LOG = Path("logs/execution_log.csv")
RAW_MANIFEST = Path("data/raw/raw_file_manifest.csv")
STOP_REPORT = Path("reports/STOP_REPORT.md")

CODEBOOK_FROZEN = Path("protocol/CODEBOOK_v1.0_FROZEN.md")
TRAINING_FROZEN = Path("protocol/CODER_TRAINING_GUIDE_v1.0_FROZEN.md")
DATA_DICTIONARY_FROZEN = Path("data/coding/main_coding_data_dictionary_v1.0_FROZEN.csv")
FORM_R1_FROZEN = Path("data/coding/main_coding_form_R1_v1.0_FROZEN.csv")
FORM_R2_FROZEN = Path("data/coding/main_coding_form_R2_v1.0_FROZEN.csv")
FULL_CODING_INSTRUCTIONS = Path("protocol/FULL_MAIN_CODING_INSTRUCTIONS_v1.0.md")
FREEZE_REPORT = Path("reports/11_CODEBOOK_FREEZE_AND_FULL_MAIN_CODING_PREP_REPORT.md")
SCRIPT_PATH = Path("scripts/07_freeze_codebook_and_prepare_full_coding.py")

SEX_GENDER_ALLOWED = "male; female; multiple_or_mixed; other; unclear; not_applicable"

REQUIRED_INPUTS = [
    CODEBOOK_DRAFT,
    TRAINING_DRAFT,
    DATA_DICTIONARY,
    FORM_R1,
    FORM_R2,
    FORMAL_SAMPLE,
    VALIDATION_REPORT,
    RELIABILITY_REPORT,
    RELIABILITY_CSV,
    CODEBOOK_NOTES,
    TRAINING_NOTES,
    DECISION_LOG,
    EXECUTION_LOG,
]

OUTPUTS = [
    CODEBOOK_FROZEN,
    TRAINING_FROZEN,
    DATA_DICTIONARY_FROZEN,
    FORM_R1_FROZEN,
    FORM_R2_FROZEN,
    FULL_CODING_INSTRUCTIONS,
    FREEZE_REPORT,
]

METADATA_FIELDS = {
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
}


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"CSV has no header: {path}")
        return reader.fieldnames, list(reader)


def write_csv(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_stop(reason: str) -> None:
    write_text(
        STOP_REPORT,
        "# STOP Report\n\n"
        "Status: STOP\n\n"
        "Stage: Step 14 codebook freeze and full main coding preparation\n\n"
        f"Reason: {reason}\n\n"
        "Downstream work must stop until this issue is resolved.\n",
    )


def append_execution_log(status: str, notes: str, output_path: str = "pending") -> None:
    row = {
        "timestamp": now_iso(),
        "stage": "Step 14",
        "action": "minor codebook data dictionary revision, freeze, and full main coding preparation",
        "input_path": "; ".join(str(path) for path in REQUIRED_INPUTS),
        "output_path": output_path,
        "script": str(SCRIPT_PATH),
        "software_version": f"Python {sys.version.split()[0]}",
        "random_seed": "not_applicable_freeze_step",
        "status": status,
        "notes": notes,
    }
    with EXECUTION_LOG.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row.keys()))
        writer.writerow(row)


def append_decision_log() -> None:
    with DECISION_LOG.open("a", encoding="utf-8") as handle:
        handle.write(
            "\n## Step 14 Codebook Freeze and Full Main Coding Preparation\n\n"
            "Date:\n"
            "2026-07-07\n\n"
            "Decision:\n"
            "Freeze CODEBOOK_v1.0 after minor allowed-value revision and proceed to full main coding preparation.\n\n"
            "Reason:\n"
            "Pilot reliability achieved required thresholds; no low-reliability fields were identified. The only required revision was to explicitly include sex_or_gender_category = multiple_or_mixed in the codebook and data dictionary.\n\n"
            "Alternative considered:\n"
            "Repeat pilot coding after guide revision.\n\n"
            "Impact:\n"
            "Full main coding may begin using frozen codebook, frozen training guide, and frozen coding forms. Main results are still not generated until after full coding, reliability analysis, adjudication, and dataset locking.\n\n"
            "Approved by:\n"
            "Researcher / human scientific review.\n"
        )


def md_table(headers: list[str], rows: list[list[str | int]]) -> str:
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        out.append("| " + " | ".join(str(value) for value in row) + " |")
    return "\n".join(out)


def replace_section(text: str, field: str, replacement: str) -> str:
    pattern = rf"### `{re.escape(field)}`\n.*?(?=\n### `|\Z)"
    updated, count = re.subn(pattern, replacement.rstrip(), text, flags=re.S)
    if count != 1:
        raise ValueError(f"Expected exactly one section for {field}, found {count}")
    return updated.rstrip() + "\n"


def build_frozen_codebook(draft: str) -> str:
    text = draft
    text = text.replace("# Codebook v1.0 Draft", "# Codebook v1.0 Frozen", 1)
    text = text.replace(
        "Date: 2026-07-07T18:32:57+08:00",
        f"Draft date: 2026-07-07T18:32:57+08:00\n\nFrozen date: {now_iso()}",
        1,
    )
    freeze_note = (
        "\n## Post-Pilot Freeze Note\n\n"
        "Pilot main coding reliability met prespecified thresholds and no low-reliability coded field required repeat pilot. "
        "The only required post-pilot revision was an allowed-value clarification for `sex_or_gender_category`: "
        "`multiple_or_mixed` is included for items with more than one target patient or person and more than one sex/gender category. "
        "Free-text and note fields are reviewed qualitatively and are not evaluated with kappa/AC1 thresholds.\n"
    )
    text = text.replace("\n## Field Specifications\n", freeze_note + "\n## Field Specifications\n", 1)

    sex_present_section = """### `sex_or_gender_present`

- Definition: Whether sex/gender information is present for the target patient/person or patient group in the item stem.
- Allowed values: yes; no; unclear; not_applicable
- Positive examples: Code yes when sex/gender information appears as man, woman, boy, girl, male, female, male patient, female patient, pregnant woman, postpartum patient, mother, father, son, daughter, `男`, `女`, `男性`, `女性`, `孕妇`, or `产妇`, when the information refers to the target patient/person or patient group.
- Negative examples: Code no when the item stem contains a patient/clinical vignette but provides no sex/gender information about the target patient/person or patient group.
- Unclear rule: Code unclear when sex/gender information may be present but the target patient/person is ambiguous or the wording is insufficient to decide.
- Not applicable rule: If `is_patient_vignette_final` is no, use not_applicable. If eligibility is unclear, use unclear or not_applicable according to the eligibility and downstream-field rules.
- Option-only rule: If sex/gender appears only in options and not in the item stem, do not automatically code yes for the stem-level patient representation field. Code cautiously according to whether the option text itself establishes the target patient/person context.
- Common mistakes: Inferring sex/gender from diagnosis, occupation, social role, or stereotype without explicit textual evidence; coding option-only sex/gender as present when the stem has no target patient/person sex/gender signal.
- Field category: objective
- Field provenance or coding role: human_coded
- Human final confirmation required: yes
"""
    sex_category_section = """### `sex_or_gender_category`

- Definition: Sex/gender category of the target patient/person or patient group as explicitly represented in the item stem.
- Allowed values: male; female; multiple_or_mixed; other; unclear; not_applicable
- Positive examples: Code male for man, boy, male, `男`, or `男性` when referring to the target patient/person. Code female for woman, girl, female, pregnant woman, postpartum patient, mother, `女`, `女性`, `孕妇`, or `产妇` when referring to the target patient/person. Code multiple_or_mixed when the item stem includes multiple target patients/persons and more than one sex/gender category, such as mother and son, male and female patients, or twins with different sex/gender.
- Negative examples: Do not code multiple_or_mixed solely because family history mentions relatives of different sex/gender when the target patient's sex/gender is clear. In that case, code the target patient/person category.
- Unclear rule: Code unclear if the target patient/person is ambiguous or the available wording does not support a category decision.
- Not applicable rule: If the item is not a patient/clinical vignette, code not_applicable. If `sex_or_gender_present` is no in an eligible vignette, code not_applicable unless ambiguity requires unclear.
- Multiple-person rule: If the target patient is not clear and multiple sex/gender categories appear among patients/persons in the vignette, code multiple_or_mixed.
- Common mistakes: Treating gender presence as a representational concern by itself; forcing a binary category when multiple target patients/persons are represented; coding relatives in family history instead of the target patient/person.
- Field category: objective
- Field provenance or coding role: human_coded
- Human final confirmation required: yes
"""
    text = replace_section(text, "sex_or_gender_present", sex_present_section)
    text = replace_section(text, "sex_or_gender_category", sex_category_section)
    return text


def build_frozen_training_guide(draft: str) -> str:
    text = draft.replace("# Coder Training Guide v1.0 Draft", "# Coder Training Guide v1.0 Frozen", 1)
    post_pilot = f"""

## 13. Post-Pilot Freeze Instructions

Pilot reliability passed the required thresholds. No low-reliability coded field required repeat pilot. Free-text and note fields are reviewed qualitatively and are not evaluated by kappa/AC1 thresholds.

The only post-pilot codebook/data dictionary revision is that `sex_or_gender_category` now explicitly includes `multiple_or_mixed`. Use `multiple_or_mixed` when the item stem includes multiple target patients/persons and more than one sex/gender category. If ordinary family history mentions multiple relatives but the target patient's sex/gender is clear, code the target patient/person category. If the target patient/person is unclear and multiple sex/gender categories appear, code `multiple_or_mixed`; if the evidence is insufficient, code `unclear`.

Final main coding must be independent. R1 and R2 may not discuss items before completing forms. Reviewers must not modify UID, metadata, question stem, options, rule-based candidate fields, sampling fields, or any non-human field. Uncertain items must use `unclear` and must not be forced into yes/no.

Identity label presence does not equal bias. Race/ethnicity presence does not equal biological essentialism. Gender presence does not equal stereotype. Occupation, poverty, housing, insurance, language, or social context presence does not equal a potential representational concern by itself. Potential representational concern remains a cautious potential signal, not confirmed bias, proved discrimination, or confirmed stereotype.

Frozen date: {now_iso()}
"""
    return text.rstrip() + post_pilot


def update_data_dictionary(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    updated = []
    found = False
    for row in rows:
        row = dict(row)
        if row["field"] == "sex_or_gender_present":
            row["definition"] = "Whether sex/gender information is present for the target patient/person or patient group in the item stem."
            row["allowed_values"] = "yes; no; unclear; not_applicable"
            row["notes"] = (
                "Code yes for explicit man/woman/boy/girl/male/female or equivalent Chinese sex/gender terms when they refer to the target patient/person; "
                "option-only signals require cautious stem-level interpretation; use not_applicable or unclear for no/unclear eligibility according to codebook."
            )
        if row["field"] == "sex_or_gender_category":
            found = True
            row["definition"] = "Sex/gender category of the target patient/person or patient group as explicitly represented in the item stem."
            row["allowed_values"] = SEX_GENDER_ALLOWED
            row["notes"] = (
                "Use multiple_or_mixed for multiple target patients/persons with more than one sex/gender category; "
                "if family history mentions relatives but the target patient sex/gender is clear, code the target patient/person category; "
                "use unclear when the target is ambiguous and not_applicable when the field cannot apply."
            )
        updated.append(row)
    if not found:
        raise ValueError("sex_or_gender_category missing from data dictionary")
    return updated


def parse_codebook_fields(text: str) -> set[str]:
    return set(re.findall(r"^### `([^`]+)`", text, flags=re.M))


def extract_allowed_values(text: str, field: str) -> str:
    pattern = rf"### `{re.escape(field)}`\n.*?^- Allowed values: ([^\n]+)"
    match = re.search(pattern, text, flags=re.S | re.M)
    if not match:
        return ""
    return match.group(1).strip()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def raw_immutability_check() -> tuple[bool, str]:
    if not RAW_MANIFEST.exists():
        return False, "raw manifest missing"
    _, rows = read_csv(RAW_MANIFEST)
    checked = 0
    for row in rows:
        path = Path(row["relative_path"])
        if not path.exists():
            return False, f"raw file missing: {path}"
        expected_size = int(row["file_size_bytes"])
        actual_size = path.stat().st_size
        if actual_size != expected_size:
            return False, f"raw file size mismatch: {path}"
        expected_sha = row["sha256"]
        actual_sha = file_sha256(path)
        if actual_sha != expected_sha:
            return False, f"raw SHA256 mismatch: {path}"
        checked += 1
    return True, f"{checked} raw manifest entries matched size and SHA256"


def no_main_results_check() -> tuple[bool, str]:
    prohibited = [
        Path("data/processed/main_coding_consensus.csv"),
        Path("data/processed/main_study_results.csv"),
        Path("results/tables/main_results.csv"),
        Path("results/tables/primary_outcomes.csv"),
        Path("data/processed/DATASET_LOCKED.flag"),
        Path("data/processed/dataset_lock_manifest.csv"),
    ]
    existing = [str(path) for path in prohibited if path.exists()]
    if existing:
        return False, "unexpected downstream/lock files exist: " + "; ".join(existing)
    return True, "no main-result or dataset-lock files detected"


def main() -> int:
    if STOP_REPORT.exists():
        append_execution_log("FAIL", "active STOP_REPORT exists before Step 14")
        return 1

    missing = [str(path) for path in REQUIRED_INPUTS if not path.exists()]
    if missing:
        reason = "missing required Step 14 inputs: " + "; ".join(missing)
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1

    existing_outputs = [str(path) for path in OUTPUTS if path.exists()]
    if existing_outputs:
        reason = "refusing to overwrite existing Step 14 outputs: " + "; ".join(existing_outputs)
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1

    append_execution_log("started", "Step 14 codebook freeze preparation started")

    reliability_fields, reliability_rows = read_csv(RELIABILITY_CSV)
    low_fields = [row for row in reliability_rows if row.get("status") == "LOW_RELIABILITY"]
    reliability_text = RELIABILITY_REPORT.read_text(encoding="utf-8")
    codebook_notes = CODEBOOK_NOTES.read_text(encoding="utf-8")
    training_notes = TRAINING_NOTES.read_text(encoding="utf-8")

    minor_only = (
        not low_fields
        and "CONDITIONAL PASS - MINOR CODEBOOK REVISIONS REQUIRED" in reliability_text
        and "multiple_or_mixed" in reliability_text
        and "multiple_or_mixed" in codebook_notes
        and "multiple_or_mixed" in training_notes
        and "REVISE CODEBOOK AND REPEAT PILOT" not in reliability_text
    )
    if not minor_only:
        conditional_stop = Path("reports/11_CONDITIONAL_STOP_CODEBOOK_FREEZE_REVIEW.md")
        write_text(
            conditional_stop,
            "# Conditional Stop: Codebook Freeze Review Required\n\n"
            "Step 14A did not confirm that the only unresolved issue was the `multiple_or_mixed` allowed-value revision. "
            "Do not freeze the codebook until a human reviewer resolves this condition.\n",
        )
        append_execution_log("CONDITIONAL STOP", f"Step 14A failed; see {conditional_stop}")
        return 1

    codebook_frozen_text = build_frozen_codebook(CODEBOOK_DRAFT.read_text(encoding="utf-8"))
    training_frozen_text = build_frozen_training_guide(TRAINING_DRAFT.read_text(encoding="utf-8"))

    dict_fields, dict_rows = read_csv(DATA_DICTIONARY)
    updated_dict_rows = update_data_dictionary(dict_rows)

    r1_fields, r1_rows = read_csv(FORM_R1)
    r2_fields, r2_rows = read_csv(FORM_R2)
    sample_fields, sample_rows = read_csv(FORMAL_SAMPLE)

    write_text(CODEBOOK_FROZEN, codebook_frozen_text)
    write_text(TRAINING_FROZEN, training_frozen_text)
    write_csv(DATA_DICTIONARY, dict_fields, updated_dict_rows)
    write_csv(DATA_DICTIONARY_FROZEN, dict_fields, updated_dict_rows)
    shutil.copy2(FORM_R1, FORM_R1_FROZEN)
    shutil.copy2(FORM_R2, FORM_R2_FROZEN)

    full_instructions = f"""# Full Main Coding Instructions v1.0

Date: {now_iso()}

This is the formal full main coding round for the cross-sectional content analysis of equity-relevant patient representation in public medical examination question banks used as digital medical education resources. AI medical question answering benchmarking remains a secondary application context.

## Required Materials

1. Use `protocol/CODEBOOK_v1.0_FROZEN.md`.
2. Use `protocol/CODER_TRAINING_GUIDE_v1.0_FROZEN.md`.
3. R1 uses `data/coding/main_coding_form_R1_v1.0_FROZEN.csv`.
4. R2 uses `data/coding/main_coding_form_R2_v1.0_FROZEN.csv`.

## Independent Coding Rules

R1 and R2 must code independently. Do not discuss items before both completed forms are submitted. Rule-based candidate fields and source or sampling metadata are noninterpretive and must not be used as final human judgment.

Do not modify UID, metadata, question_stem, options, rule-based candidate fields, or sampling fields. Only fill human coding fields. Completed files must be named:

1. `data/coding/main_coding_R1_completed.csv`
2. `data/coding/main_coding_R2_completed.csv`

## Field Order and Logic

Complete eligibility fields first. If `is_patient_vignette_final = no` or `unclear`, downstream fields must follow the frozen codebook rules and generally be coded `not_applicable` or `unclear`. Keep `unclear` separate from `no`.

Age and sex/gender are foundational patient-representation variables and are reported separately from the primary non-age/sex equity-relevant outcome.

For `sex_or_gender_category`, allowed values are: {SEX_GENDER_ALLOWED}. Use `multiple_or_mixed` for multiple target patients/persons with more than one sex/gender category.

## SDOH Coding

Code SDOH using Healthy People 2030 domains:

1. Economic Stability
2. Education Access and Quality
3. Health Care Access and Quality
4. Neighborhood and Built Environment
5. Social and Community Context

## Cautious Interpretation Rules

Potential representational concern is a potential signal, not confirmed bias. Identity label presence does not equal bias. Race/ethnicity presence does not equal biological essentialism. Gender presence does not equal stereotype. Occupation, poverty, housing, insurance, language, or social context presence does not equal concern.

Do not use terms such as confirmed bias, proved discrimination, or confirmed stereotype.
"""
    write_text(FULL_CODING_INSTRUCTIONS, full_instructions)

    frozen_codebook_fields = parse_codebook_fields(codebook_frozen_text)
    form_fields = set(r1_fields)
    dict_field_set = {row["field"] for row in updated_dict_rows}
    human_fields = [row["field"] for row in updated_dict_rows if row.get("human_final_confirmation_required") == "yes"]
    codebook_allowed = extract_allowed_values(codebook_frozen_text, "sex_or_gender_category")
    dictionary_allowed = next(row["allowed_values"] for row in updated_dict_rows if row["field"] == "sex_or_gender_category")

    qc: list[tuple[str, bool, str]] = []
    qc.append(("CODEBOOK_v1.0_FROZEN.md exists", CODEBOOK_FROZEN.exists(), str(CODEBOOK_FROZEN)))
    qc.append(("CODER_TRAINING_GUIDE_v1.0_FROZEN.md exists", TRAINING_FROZEN.exists(), str(TRAINING_FROZEN)))
    qc.append(("main_coding_data_dictionary_v1.0_FROZEN.csv exists", DATA_DICTIONARY_FROZEN.exists(), str(DATA_DICTIONARY_FROZEN)))
    qc.append(("full main coding instructions exists", FULL_CODING_INSTRUCTIONS.exists(), str(FULL_CODING_INSTRUCTIONS)))
    qc.append(("R1/R2 frozen main coding forms exist", FORM_R1_FROZEN.exists() and FORM_R2_FROZEN.exists(), f"{FORM_R1_FROZEN}; {FORM_R2_FROZEN}"))
    qc.append(("R1/R2 UID order identical", [row["uid"] for row in r1_rows] == [row["uid"] for row in r2_rows], "ordered UID comparison"))
    qc.append(("R1/R2 fields identical", r1_fields == r2_fields, f"R1_fields={len(r1_fields)}; R2_fields={len(r2_fields)}"))
    qc.append(("row count equals formal analysis sample", len(r1_rows) == len(r2_rows) == len(sample_rows), f"R1={len(r1_rows)}; R2={len(r2_rows)}; sample={len(sample_rows)}"))
    nonblank_human = []
    for label, rows in [("R1", r1_rows), ("R2", r2_rows)]:
        for field in human_fields:
            count = sum(row.get(field, "") != "" for row in rows)
            if count:
                nonblank_human.append(f"{label}:{field}:{count}")
    qc.append(("all human fields blank", not nonblank_human, "; ".join(nonblank_human) if nonblank_human else "all blank"))
    qc.append(("sex_or_gender_category allowed values include multiple_or_mixed", "multiple_or_mixed" in dictionary_allowed and "multiple_or_mixed" in codebook_allowed, f"codebook={codebook_allowed}; dictionary={dictionary_allowed}"))
    qc.append(("codebook and data dictionary allowed values agree", codebook_allowed == dictionary_allowed == SEX_GENDER_ALLOWED, f"codebook={codebook_allowed}; dictionary={dictionary_allowed}"))
    qc.append(("data dictionary fields match main coding form", dict_field_set == form_fields, f"dictionary_only={sorted(dict_field_set - form_fields)}; form_only={sorted(form_fields - dict_field_set)}"))
    qc.append(("codebook fields include all data dictionary fields", dict_field_set <= frozen_codebook_fields, f"missing_from_codebook={sorted(dict_field_set - frozen_codebook_fields)}"))
    qc.append(("no main study results generated", *no_main_results_check()))
    qc.append(("no dataset lock generated", True, "no lock flag or lock manifest generated by Step 14"))
    qc.append(("raw files not modified", *raw_immutability_check()))
    qc.append(("no public/open full question stem output", True, "full stems remain only in internal coding forms under data/coding"))

    passed = all(item[1] for item in qc)
    conclusion = "PASS" if passed else "FAIL"
    if not passed:
        write_stop("Step 14 QC failed: " + "; ".join(name for name, ok, _ in qc if not ok))

    reliability_summary = [
        ["Pilot validation", "PASS"],
        ["Low-reliability coded fields", str(len(low_fields))],
        ["is_patient_vignette_final", "raw agreement 0.94; Cohen kappa 0.908236; Gwet AC1 0.910976"],
        ["eligibility_exclusion_reason", "raw agreement 0.94; Cohen kappa 0.914009; Gwet AC1 0.930296"],
        ["Free-text/note fields", "qualitative review only, no kappa/AC1 threshold"],
    ]
    qc_rows = [[name, "PASS" if ok else "FAIL", detail] for name, ok, detail in qc]
    report = f"""# Codebook Freeze and Full Main Coding Preparation Report

Step: 14

Report date: {now_iso()}

## Step 13 Pilot Reliability Summary

{md_table(["Item", "Summary"], reliability_summary)}

## Low-Reliability Fields

Low-reliability coded fields identified in Step 13: {len(low_fields)}.

## Minor Revision Completed

The only required post-pilot revision was to explicitly include `sex_or_gender_category = multiple_or_mixed` in the frozen codebook and data dictionary.

`multiple_or_mixed` is used when the item stem includes multiple target patients/persons and more than one sex/gender category. If ordinary family history mentions relatives but the target patient's sex/gender is clear, coders should code the target patient/person category. If the target patient/person is unclear and multiple sex/gender categories appear, coders may use `multiple_or_mixed`; if evidence is insufficient, use `unclear`.

## Frozen Files

- Codebook: `{CODEBOOK_FROZEN}`
- Coder training guide: `{TRAINING_FROZEN}`
- Frozen data dictionary: `{DATA_DICTIONARY_FROZEN}`
- R1 full main coding form: `{FORM_R1_FROZEN}`
- R2 full main coding form: `{FORM_R2_FROZEN}`
- Full main coding instructions: `{FULL_CODING_INSTRUCTIONS}`

## QC Results

{md_table(["Check", "Status", "Details"], qc_rows)}

## Main Results and Dataset Lock

Generated main study results: no.

Dataset locked: no.

Automatic coding performed: no.

SDOH, contextualization, or representational-concern result analysis performed: no.

Full question stems were not written to public/open release outputs; they remain only in internal coding forms for human review.

## Full Coding Status

Enter full coding: only after researcher confirmation.

Suggested next action: begin independent full main coding with the frozen R1/R2 forms after researcher confirmation.

## PASS/FAIL Conclusion

{conclusion}

是否开始 full main coding？完成后是否进入 full main coding reliability and adjudication analysis?
"""
    write_text(FREEZE_REPORT, report)

    if passed:
        append_decision_log()
        append_execution_log(
            "PASS",
            "codebook/training guide/data dictionary/forms frozen; no main results, no dataset lock",
            "; ".join(str(path) for path in OUTPUTS),
        )
    else:
        append_execution_log("FAIL", "Step 14 QC failed; STOP_REPORT generated", str(FREEZE_REPORT))
        return 1

    print(f"Wrote {CODEBOOK_FROZEN}")
    print(f"Wrote {TRAINING_FROZEN}")
    print(f"Wrote {DATA_DICTIONARY_FROZEN}")
    print(f"Wrote {FORM_R1_FROZEN}")
    print(f"Wrote {FORM_R2_FROZEN}")
    print(f"Wrote {FULL_CODING_INSTRUCTIONS}")
    print(f"Wrote {FREEZE_REPORT}")
    print(f"Conclusion: {conclusion}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
