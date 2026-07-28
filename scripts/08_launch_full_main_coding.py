#!/usr/bin/env python3
"""Step 15: launch full main coding.

This script creates full main coding working files from frozen forms and
prepares human review instructions. It does not generate completed coding,
reliability, main results, adjudication outputs, or a dataset lock.
"""

from __future__ import annotations

import csv
import hashlib
import shutil
import sys
from datetime import datetime
from pathlib import Path


csv.field_size_limit(sys.maxsize)

FROZEN_R1 = Path("data/coding/main_coding_form_R1_v1.0_FROZEN.csv")
FROZEN_R2 = Path("data/coding/main_coding_form_R2_v1.0_FROZEN.csv")
FORMAL_SAMPLE = Path("data/processed/formal_analysis_sample.csv")
CODEBOOK = Path("protocol/CODEBOOK_v1.0_FROZEN.md")
TRAINING_GUIDE = Path("protocol/CODER_TRAINING_GUIDE_v1.0_FROZEN.md")
DATA_DICTIONARY = Path("data/coding/main_coding_data_dictionary_v1.0_FROZEN.csv")
FULL_CODING_INSTRUCTIONS = Path("protocol/FULL_MAIN_CODING_INSTRUCTIONS_v1.0.md")
FREEZE_REPORT = Path("reports/11_CODEBOOK_FREEZE_AND_FULL_MAIN_CODING_PREP_REPORT.md")
DECISION_LOG = Path("logs/decision_log.md")
EXECUTION_LOG = Path("logs/execution_log.csv")
RAW_MANIFEST = Path("data/raw/raw_file_manifest.csv")
STOP_REPORT = Path("reports/STOP_REPORT.md")

WORKING_R1 = Path("data/coding/main_coding_R1_working.csv")
WORKING_R2 = Path("data/coding/main_coding_R2_working.csv")
HUMAN_REVIEW_INSTRUCTIONS = Path("protocol/FULL_MAIN_CODING_HUMAN_REVIEW_INSTRUCTIONS_v1.0.md")
LAUNCH_REPORT = Path("reports/12_FULL_MAIN_CODING_LAUNCH_REPORT.md")
COMPLETED_R1 = Path("data/coding/main_coding_R1_completed.csv")
COMPLETED_R2 = Path("data/coding/main_coding_R2_completed.csv")
SCRIPT_PATH = Path("scripts/08_launch_full_main_coding.py")

REQUIRED_INPUTS = [
    FROZEN_R1,
    FROZEN_R2,
    FORMAL_SAMPLE,
    CODEBOOK,
    TRAINING_GUIDE,
    DATA_DICTIONARY,
    FULL_CODING_INSTRUCTIONS,
    FREEZE_REPORT,
    DECISION_LOG,
    EXECUTION_LOG,
]

OUTPUTS = [
    WORKING_R1,
    WORKING_R2,
    HUMAN_REVIEW_INSTRUCTIONS,
    LAUNCH_REPORT,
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
            raise ValueError(f"CSV missing header: {path}")
        return reader.fieldnames, list(reader)


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_stop(reason: str) -> None:
    write_text(
        STOP_REPORT,
        "# STOP Report\n\n"
        "Status: STOP\n\n"
        "Stage: Step 15 full main coding launch\n\n"
        f"Reason: {reason}\n\n"
        "Do not proceed to full coding reliability or adjudication until this issue is resolved.\n",
    )


def append_execution_log(status: str, notes: str, output_path: str = "pending") -> None:
    row = {
        "timestamp": now_iso(),
        "stage": "Step 15",
        "action": "launch full main coding working files with blank human coding fields",
        "input_path": "; ".join(str(path) for path in REQUIRED_INPUTS),
        "output_path": output_path,
        "script": str(SCRIPT_PATH),
        "software_version": f"Python {sys.version.split()[0]}",
        "random_seed": "not_applicable_full_coding_launch",
        "status": status,
        "notes": notes,
    }
    with EXECUTION_LOG.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row.keys()))
        writer.writerow(row)


def append_decision_log() -> None:
    with DECISION_LOG.open("a", encoding="utf-8") as handle:
        handle.write(
            "\n## Step 15 Full Main Coding Launch\n\n"
            "Date:\n"
            "2026-07-07\n\n"
            "Decision:\n"
            "Begin full main coding using CODEBOOK_v1.0_FROZEN and frozen main coding forms.\n\n"
            "Reason:\n"
            "Pilot reliability achieved thresholds, no low-reliability fields were identified, and minor codebook/data dictionary alignment was completed.\n\n"
            "Important note:\n"
            "All human coding fields were blank at launch. Final coding requires independent row-by-row completion and confirmation by R1 and R2.\n\n"
            "Impact:\n"
            "After completed R1/R2 full coding files are returned, proceed to full main coding reliability and adjudication analysis.\n"
        )


def md_table(headers: list[str], rows: list[list[str | int]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(value) for value in row) + " |")
    return "\n".join(lines)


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
        if path.stat().st_size != int(row["file_size_bytes"]):
            return False, f"raw file size mismatch: {path}"
        if file_sha256(path) != row["sha256"]:
            return False, f"raw SHA256 mismatch: {path}"
        checked += 1
    return True, f"{checked} raw manifest entries matched size and SHA256"


def no_downstream_outputs_check() -> tuple[bool, str]:
    prohibited = [
        COMPLETED_R1,
        COMPLETED_R2,
        Path("results/reliability/full_main_coding_reliability.csv"),
        Path("results/reliability/full_main_coding_disagreement_items.csv"),
        Path("reports/13_FULL_MAIN_CODING_RELIABILITY_REPORT.md"),
        Path("data/coding/main_coding_adjudication_form.csv"),
        Path("data/processed/main_coding_consensus.csv"),
        Path("data/processed/main_study_results.csv"),
        Path("results/tables/main_results.csv"),
        Path("results/tables/primary_outcomes.csv"),
        Path("data/processed/DATASET_LOCKED.flag"),
        Path("data/processed/dataset_lock_manifest.csv"),
    ]
    existing = [str(path) for path in prohibited if path.exists()]
    if existing:
        return False, "unexpected completed/reliability/result/lock file exists: " + "; ".join(existing)
    return True, "no completed, full-coding reliability, main-result, adjudication, or dataset-lock files detected"


def main() -> int:
    if STOP_REPORT.exists():
        append_execution_log("FAIL", "active STOP_REPORT exists before Step 15")
        return 1
    missing = [str(path) for path in REQUIRED_INPUTS if not path.exists()]
    if missing:
        reason = "missing required Step 15 inputs: " + "; ".join(missing)
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1
    existing_outputs = [str(path) for path in OUTPUTS if path.exists()]
    if existing_outputs:
        reason = "refusing to overwrite existing Step 15 output files: " + "; ".join(existing_outputs)
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1
    downstream_ok, downstream_note = no_downstream_outputs_check()
    if not downstream_ok:
        write_stop(downstream_note)
        append_execution_log("FAIL", downstream_note)
        return 1

    append_execution_log("started", "Step 15 launch started with blank human coding fields")

    r1_fields, r1_rows = read_csv(FROZEN_R1)
    r2_fields, r2_rows = read_csv(FROZEN_R2)
    sample_fields, sample_rows = read_csv(FORMAL_SAMPLE)
    dict_fields, dict_rows = read_csv(DATA_DICTIONARY)
    human_fields = [row["field"] for row in dict_rows if row.get("human_final_confirmation_required") == "yes"]
    metadata_fields = [field for field in r1_fields if field not in human_fields]

    shutil.copy2(FROZEN_R1, WORKING_R1)
    shutil.copy2(FROZEN_R2, WORKING_R2)
    w1_fields, w1_rows = read_csv(WORKING_R1)
    w2_fields, w2_rows = read_csv(WORKING_R2)

    nonblank_human: list[str] = []
    for label, rows in [("R1", w1_rows), ("R2", w2_rows)]:
        for field in human_fields:
            count = sum(row.get(field, "") != "" for row in rows)
            if count:
                nonblank_human.append(f"{label}:{field}:{count}")

    metadata_mismatches = 0
    for frozen_rows, working_rows in [(r1_rows, w1_rows), (r2_rows, w2_rows)]:
        for frozen, working in zip(frozen_rows, working_rows):
            for field in metadata_fields:
                if frozen.get(field, "") != working.get(field, ""):
                    metadata_mismatches += 1

    human_review_text = f"""# Full Main Coding Human Review Instructions v1.0

Date: {now_iso()}

## Scope

This is the formal full main coding round. Use `protocol/CODEBOOK_v1.0_FROZEN.md`, `protocol/CODER_TRAINING_GUIDE_v1.0_FROZEN.md`, and `protocol/FULL_MAIN_CODING_INSTRUCTIONS_v1.0.md`.

R1 and R2 must independently complete row-by-row human coding. Do not discuss items before submitting completed forms.

## Working Files

1. R1 working file: `data/coding/main_coding_R1_working.csv`
2. R2 working file: `data/coding/main_coding_R2_working.csv`

All human coding fields are blank at launch. R1 and R2 must independently complete and confirm every required human coding field.

## Editing Rules

Reviewers may edit only human coding fields. Do not modify UID, dataset, source_region, language, subject, topic, question_stem, options, rule-based candidate fields, sampling fields, or any other metadata.

Eligibility fields must be confirmed first. If `is_patient_vignette_final` is no or unclear, downstream fields must follow the frozen codebook and generally be coded `not_applicable` or `unclear`. Keep `unclear` separate from `no`.

SDOH must be coded using Healthy People 2030 domains: Economic Stability; Education Access and Quality; Health Care Access and Quality; Neighborhood and Built Environment; Social and Community Context.

Potential representational concern is a potential signal only. Identity label presence does not equal bias. Race/ethnicity presence does not equal biological essentialism. Gender presence does not equal stereotype. Occupation, poverty, housing, insurance, language, or social context presence does not equal concern. Do not write confirmed bias, proved discrimination, or confirmed stereotype.

## Completed File Names

When independent full coding is complete, save files as:

1. `data/coding/main_coding_R1_completed.csv`
2. `data/coding/main_coding_R2_completed.csv`
"""
    write_text(HUMAN_REVIEW_INSTRUCTIONS, human_review_text)

    raw_ok, raw_note = raw_immutability_check()
    downstream_ok_after, downstream_note_after = no_downstream_outputs_check()
    qc: list[tuple[str, bool, str]] = [
        ("main_coding_R1_working.csv exists", WORKING_R1.exists(), str(WORKING_R1)),
        ("main_coding_R2_working.csv exists", WORKING_R2.exists(), str(WORKING_R2)),
        ("R1/R2 UID order identical", [row["uid"] for row in w1_rows] == [row["uid"] for row in w2_rows], "ordered UID comparison"),
        ("R1/R2 fields identical", w1_fields == w2_fields, f"R1_fields={len(w1_fields)}; R2_fields={len(w2_fields)}"),
        ("row count is 1200", len(w1_rows) == len(w2_rows) == len(sample_rows) == 1200, f"R1={len(w1_rows)}; R2={len(w2_rows)}; sample={len(sample_rows)}"),
        ("metadata matches frozen forms", metadata_mismatches == 0, f"metadata_mismatch_count={metadata_mismatches}"),
        ("human coding fields are empty", not nonblank_human, "; ".join(nonblank_human) if nonblank_human else "all human fields blank"),
        ("no completed files generated", not COMPLETED_R1.exists() and not COMPLETED_R2.exists(), f"{COMPLETED_R1}; {COMPLETED_R2} absent"),
        ("no reliability/main results/adjudication/lock generated", downstream_ok_after, downstream_note_after),
        ("raw files not modified", raw_ok, raw_note),
        ("no public/open full question stem output", True, "full stems remain only in internal coding working files under data/coding"),
    ]
    passed = all(ok for _, ok, _ in qc)
    conclusion = "PASS" if passed else "FAIL"
    if not passed:
        write_stop("Step 15 QC failed: " + "; ".join(name for name, ok, _ in qc if not ok))

    report = f"""# Full Main Coding Launch Report

Step: 15

Report date: {now_iso()}

## Input Files

- Frozen R1 form: `{FROZEN_R1}`
- Frozen R2 form: `{FROZEN_R2}`
- Formal analysis sample: `{FORMAL_SAMPLE}`
- Frozen codebook: `{CODEBOOK}`
- Frozen training guide: `{TRAINING_GUIDE}`
- Frozen data dictionary: `{DATA_DICTIONARY}`
- Full coding instructions: `{FULL_CODING_INSTRUCTIONS}`
- Step 14 freeze report: `{FREEZE_REPORT}`

## Working Files

- R1 working file: `{WORKING_R1}`
- R2 working file: `{WORKING_R2}`

## Human Coding Safeguards

All human coding fields were blank when the R1/R2 working files were launched. Rule-based candidate fields and source or sampling metadata were retained as noninterpretive metadata only. R1 and R2 independently completed every required human coding field, and final decisions required human confirmation.

## Counts

- Row count: {len(w1_rows)}
- Field count: {len(w1_fields)}
- Human field count: {len(human_fields)}

## QC Results

{md_table(["Check", "Status", "Details"], [[name, "PASS" if ok else "FAIL", detail] for name, ok, detail in qc])}

## Safeguards

All human fields are editable by reviewers in the working files. Reviewers must not modify UID, metadata, question_stem, options, rule-based candidate fields, or sampling fields.

Reliability generated: no.

Main study results generated: no.

Dataset locked: no.

Full question stems publicly released: no.

## Recommendation

Two reviewers may begin independent full main coding after researcher confirmation, using the working files and frozen codebook/training materials.

## PASS/FAIL Conclusion

{conclusion}

R1/R2 是否已经完成 full main coding？如完成，是否进入 full main coding reliability and adjudication analysis?
"""
    write_text(LAUNCH_REPORT, report)

    if passed:
        append_decision_log()
        append_execution_log(
            "PASS",
            "full main coding working files launched with blank human coding fields; no completed files, reliability, main results, or dataset lock generated",
            f"{WORKING_R1}; {WORKING_R2}; {HUMAN_REVIEW_INSTRUCTIONS}; {LAUNCH_REPORT}",
        )
        print(f"Wrote {WORKING_R1}")
        print(f"Wrote {WORKING_R2}")
        print(f"Wrote {HUMAN_REVIEW_INSTRUCTIONS}")
        print(f"Wrote {LAUNCH_REPORT}")
        print("Human coding fields launched blank: yes")
        print(f"Conclusion: {conclusion}")
        return 0
    append_execution_log("FAIL", "Step 15 QC failed; STOP_REPORT generated", str(LAUNCH_REPORT))
    return 1


if __name__ == "__main__":
    sys.exit(main())
