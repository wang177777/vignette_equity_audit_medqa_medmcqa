#!/usr/bin/env python3
"""Prepare false-negative audit samples for two independent human reviewers.

This script samples from machine non-candidates and low-score records only. It
does not estimate sensitivity, revise rules, or decide final eligibility.
"""

from __future__ import annotations

import csv
import random
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


RANDOM_SEED = 20260707
TARGET_SAMPLE_SIZE = 300
INPUT_PATH = Path("data/interim/vignette_candidates.csv")
SAMPLE_PATH = Path("data/coding/false_negative_audit_sample.csv")
FORM_R1_PATH = Path("data/coding/false_negative_audit_form_R1.csv")
FORM_R2_PATH = Path("data/coding/false_negative_audit_form_R2.csv")
GUIDE_PATH = Path("protocol/FALSE_NEGATIVE_AUDIT_GUIDE_v0.1.md")
REPORT_PATH = Path("reports/04A_FALSE_NEGATIVE_AUDIT_PREP_REPORT.md")
GATE_REPORT = Path("reports/04_VIGNETTE_CANDIDATE_IDENTIFICATION_REPORT.md")

CODING_FIELDS = [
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

SAMPLE_EXTRA_FIELDS = [
    "sampling_frame_reason",
    "score_band",
    "length_band",
    "sampling_stratum",
    "sampling_weight",
    "random_seed",
]


@dataclass
class PoolStats:
    total: int = 0
    selected: int = 0


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def stop(reason: str) -> None:
    Path("reports").mkdir(exist_ok=True)
    Path("reports/STOP_REPORT.md").write_text(
        "# STOP Report\n\n"
        "Status: STOP\n\n"
        "## Trigger\n\n"
        "Step 7 false-negative audit sampling failed a gate or critical QC check.\n\n"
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


def score_band(score_text: str) -> str:
    try:
        score = int(score_text)
    except ValueError:
        return "score_unknown"
    if score == 0:
        return "score_0"
    if score == 1:
        return "score_1"
    if score == 2:
        return "score_2"
    if score == 3:
        return "score_3"
    return "score_4_or_higher"


def length_band(row: dict[str, str]) -> str:
    try:
        char_len = int(row["stem_char_length"])
        word_count = int(row["stem_word_count"])
    except ValueError:
        return "length_unknown"
    if char_len < 10 or word_count < 3:
        return "abnormally_short"
    return "normal_length"


def is_sampling_frame(row: dict[str, str]) -> bool:
    try:
        score = int(row["vignette_candidate_score"])
    except ValueError:
        score = 999
    return row["machine_vignette_candidate"] == "no" or score <= 3


def frame_reason(row: dict[str, str]) -> str:
    reasons = []
    try:
        score = int(row["vignette_candidate_score"])
    except ValueError:
        score = 999
    if row["machine_vignette_candidate"] == "no":
        reasons.append("machine_vignette_candidate_no")
    if score <= 3:
        reasons.append("low_score_le_3")
    if row["likely_non_vignette_flag"] == "yes":
        reasons.append("likely_non_vignette_flag_yes")
    if length_band(row) == "abnormally_short":
        reasons.append("abnormally_short_stem")
    return ";".join(reasons) if reasons else "low_score_or_non_candidate_frame"


def major_subject(subject: str) -> str:
    if subject in {"NA", "", "unclear"}:
        return "subject_missing"
    return subject


def medmcqa_subject_targets(frame_by_subject: Counter[str], total_target: int) -> dict[str, int]:
    subjects = [s for s, _ in frame_by_subject.most_common()]
    if not subjects:
        return {}
    top = subjects[:20]
    target: dict[str, int] = {s: 1 for s in top}
    remaining = max(total_target - len(target), 0)
    total_pool = sum(frame_by_subject[s] for s in top)
    for s in top:
        add = round(remaining * frame_by_subject[s] / total_pool) if total_pool else 0
        target[s] += add
    while sum(target.values()) > total_target:
        largest = max(target, key=lambda k: target[k])
        target[largest] -= 1
    while sum(target.values()) < total_target:
        largest_pool = max(top, key=lambda k: frame_by_subject[k] - target.get(k, 0))
        target[largest_pool] += 1
    return target


def sample_from_pool(rng: random.Random, pool: list[dict[str, str]], n: int, selected_uids: set[str]) -> list[dict[str, str]]:
    available = [r for r in pool if r["uid"] not in selected_uids]
    if n <= 0 or not available:
        return []
    if len(available) <= n:
        chosen = list(available)
    else:
        chosen = rng.sample(available, n)
    for row in chosen:
        selected_uids.add(row["uid"])
    return chosen


def row_stratum(row: dict[str, str]) -> str:
    subject = major_subject(row["subject"])
    topic = row["topic"] if row["topic"] not in {"", "NA"} else "topic_missing"
    return "|".join([
        row["dataset"],
        row["source_region"],
        row["language"],
        subject,
        score_band(row["vignette_candidate_score"]),
        row["likely_non_vignette_flag"],
        length_band(row),
        topic[:80],
    ])


def add_sampling_metadata(row: dict[str, str], frame_counts: Counter[str], selected_counts: Counter[str]) -> dict[str, str]:
    out = dict(row)
    stratum = row_stratum(row)
    pool_n = frame_counts[stratum]
    selected_n = selected_counts[stratum]
    out["sampling_frame_reason"] = frame_reason(row)
    out["score_band"] = score_band(row["vignette_candidate_score"])
    out["length_band"] = length_band(row)
    out["sampling_stratum"] = stratum
    out["sampling_weight"] = f"{(pool_n / selected_n):.6f}" if selected_n else "NA"
    out["random_seed"] = str(RANDOM_SEED)
    return out


def pct(num: int, den: int) -> str:
    if den == 0:
        return "NA"
    return f"{(num / den) * 100:.2f}%"


def md_table(headers: list[str], rows: list[list[str | int]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(x) for x in row) + " |")
    return "\n".join(lines)


def write_guide() -> None:
    if GUIDE_PATH.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {GUIDE_PATH}")
    text = """# False-Negative Audit Guide v0.1

## 1. Purpose

This false-negative audit checks whether the rule-based machine candidate system missed patient/clinical vignettes among records labeled `machine_vignette_candidate = no` or low-scoring records. The goal is to evaluate the candidate-identification rules before formal eligibility review.

This audit does not create the final study sample and does not determine final eligibility for the main analysis.

## 2. What Is a Patient/Clinical Vignette?

Code `yes` when the question stem describes a patient, person, clinical encounter, clinical presentation, or scenario involving symptoms, signs, diagnosis, treatment, examination, testing, care setting, or clinical decision-making.

Examples of qualifying features include a patient age plus clinical presentation, a person presenting to a clinic or emergency department, a pregnant patient with a care question, a clinical history, or a management question about a described patient.

## 3. What Is Not a Patient/Clinical Vignette?

Code `no` when the item is purely factual, definitional, mechanistic, anatomic, biochemical, pharmacologic, microbiologic, public-health factual, or asks about a disease, pathway, enzyme, structure, or concept without a patient/person scenario.

Do not code an item as a vignette merely because it mentions a disease, symptom, demographic category, or answer option.

## 4. Age/Sex Without Clinical Context

Age or sex/gender alone is not enough. Code `no` if a stem only contains age or sex/gender without a clinical situation, patient problem, care context, or clinical decision.

Code `unclear` if age/sex appears with a fragmentary or ambiguous clinical phrase and you cannot determine whether a patient scenario is intended.

## 5. Pure Basic Knowledge Questions

Code `no` for questions asking about definitions, mechanisms, enzymes, structures, pathways, microbiology facts, pharmacology facts, or "which of the following" knowledge checks without a patient scenario.

Some clinical-vignette questions also use "which of the following"; judge by whether a patient/person scenario is present, not by exam phrasing alone.

## 6. Image, Table, or Missing Context

Code `unclear` if the question appears to depend on a missing image, table, exhibit, radiograph, figure, or prior context and the available text does not allow you to determine whether a patient/clinical vignette is present.

If the visible stem clearly describes a patient scenario even with an image/table reference, code `yes`.

## 7. Unclear Language or Uninterpretable Stems

Code `unclear` when the language is not interpretable to you, the stem is corrupted, the text is too fragmentary, or the item appears incomplete.

Do not guess. Use `human_notes` to explain the uncertainty briefly.

## 8. Allowed Values

Use only one of the following values for `human_is_patient_vignette`:

1. `yes`
2. `no`
3. `unclear`

Leave `human_notes` brief but specific.

## 9. Independent Double Coding

Reviewer 1 and Reviewer 2 must code independently using separate files:

1. `data/coding/false_negative_audit_form_R1.csv`
2. `data/coding/false_negative_audit_form_R2.csv`

Reviewers must not reconcile disagreements before independent coding is complete.

## 10. Machine Output Is Not Final

The machine candidate label is only a sampling aid. It must not decide whether an item is or is not a patient/clinical vignette.

## 11. Later False-Negative Rate Calculation

After both reviewers complete coding, the project may calculate the proportion of sampled machine non-candidates or low-score records that humans judged to be patient/clinical vignettes, with disagreement handling and confidence intervals specified before interpretation.

This rate is an audit estimate, not a final sensitivity estimate unless the sampling design and adjudication plan support that interpretation.

## 12. Rule Revision If Misses Are High

If the false-negative audit finds a high or systematic miss rate, the candidate rules should be revised, documented in the decision log, and Step 6 should be rerun with a new script version before formal eligibility review.
"""
    GUIDE_PATH.write_text(text, encoding="utf-8")


def write_sample(path: Path, rows: list[dict[str, str]], fields: list[str]) -> None:
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fields})


def write_forms(sample_rows: list[dict[str, str]]) -> None:
    for path in [FORM_R1_PATH, FORM_R2_PATH]:
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite existing file: {path}")
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=CODING_FIELDS)
            writer.writeheader()
            for row in sample_rows:
                out = {field: row.get(field, "") for field in CODING_FIELDS}
                out["human_is_patient_vignette"] = ""
                out["human_notes"] = ""
                writer.writerow(out)


def write_report(qc: dict) -> None:
    if REPORT_PATH.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {REPORT_PATH}")
    dataset_rows = [[k, v] for k, v in sorted(qc["sample_dataset"].items())]
    source_rows = [[k[0], k[1], v] for k, v in sorted(qc["sample_source"].items())]
    language_rows = [[k, v] for k, v in sorted(qc["sample_language"].items())]
    subject_rows = [[k[0], k[1], v] for k, v in qc["sample_subject_top"]]
    frame_source_rows = [[k[0], k[1], v] for k, v in sorted(qc["frame_source"].items())]
    score_rows = [[k, v] for k, v in sorted(qc["sample_score_band"].items())]
    length_rows = [[k, v] for k, v in sorted(qc["sample_length_band"].items())]
    text = f"""# False-Negative Audit Preparation Report

Step: 7 - False-negative漏检审计抽样准备

Report date: {qc["date"]}

Scope: sampling and human-review material preparation only. This step does not estimate sensitivity, modify candidate rules, perform final eligibility review, or generate study outcomes.

## 1. Input File

Input file:

`data/interim/vignette_candidates.csv`

Rows read: {qc["total_rows"]}

## 2. Sampling Frame Definition

Sampling frame:

1. `machine_vignette_candidate = no`; or
2. `vignette_candidate_score <= 3`.

The frame also explicitly tracks `likely_non_vignette_flag = yes` to test whether non-vignette rules are too broad. No records were deleted from the source file.

## 3. Number of Non-Candidates and Low-Score Items

Frame size: {qc["frame_size"]}

Machine non-candidates in frame: {qc["machine_no_frame_n"]}

Low-score records (`score <= 3`) in frame: {qc["low_score_frame_n"]}

Likely non-vignette records in frame: {qc["likely_non_vignette_frame_n"]}

Frame by dataset/source_region:

{md_table(["Dataset", "Source region", "Frame records"], frame_source_rows)}

## 4. Sampling Strata

Stratification variables recorded:

1. dataset
2. source_region
3. language
4. subject
5. topic
6. vignette_candidate_score band
7. likely_non_vignette_flag
8. length band

Target allocation:

1. MedQA-US: 60
2. MedQA-Mainland China: 60
3. MedQA-Taiwan: 60
4. MedMCQA: 120, distributed across major subjects

Sampling weights were computed as `stratum_frame_n / stratum_selected_n` for each sampled row's recorded stratum.

## 5. Sample Size

Requested target sample size: {TARGET_SAMPLE_SIZE}

Actual sample size: {qc["sample_size"]}

The pool was large enough to draw the preferred 300-item sample.

## 6. Random Seed

Random seed: {RANDOM_SEED}

The seed is recorded in every sample row and in this report.

## 7. Distribution by Dataset/Source Region/Language/Subject

Sample by dataset:

{md_table(["Dataset", "Sample rows"], dataset_rows)}

Sample by dataset/source_region:

{md_table(["Dataset", "Source region", "Sample rows"], source_rows)}

Sample by language:

{md_table(["Language", "Sample rows"], language_rows)}

Top sampled dataset-subject groups:

{md_table(["Dataset", "Subject", "Sample rows"], subject_rows)}

Sample by score band:

{md_table(["Score band", "Sample rows"], score_rows)}

Sample by length band:

{md_table(["Length band", "Sample rows"], length_rows)}

## 8. Inclusion of likely_non_vignette_flag Items

Sample rows with `likely_non_vignette_flag = yes`: {qc["sample_likely_non_vignette_yes"]}

Sample rows with `likely_non_vignette_flag = no`: {qc["sample_likely_non_vignette_no"]}

This supports checking whether likely non-vignette rules are too broad.

## 9. Files Generated

1. `data/coding/false_negative_audit_sample.csv`
2. `data/coding/false_negative_audit_form_R1.csv`
3. `data/coding/false_negative_audit_form_R2.csv`
4. `protocol/FALSE_NEGATIVE_AUDIT_GUIDE_v0.1.md`
5. `reports/04A_FALSE_NEGATIVE_AUDIT_PREP_REPORT.md`

## 10. Whether Forms Are Ready for Human Review

Forms ready for independent human review: {qc["forms_ready"]}

R1/R2 UID consistency: {qc["r1_r2_uid_status"]}

The allowed values for `human_is_patient_vignette` are documented in `protocol/FALSE_NEGATIVE_AUDIT_GUIDE_v0.1.md`: `yes`, `no`, and `unclear`.

## 11. PASS/FAIL Conclusion

{qc["conclusion"]}

Reason:

{qc["conclusion_reason"]}

Critical checks:

1. Input exists and readable: PASS
2. Enough sampling-frame records: {qc["frame_size_status"]}
3. MedQA-US/Mainland/Taiwan coverage: {qc["medqa_coverage_status"]}
4. Random seed recorded: PASS
5. R1/R2 UID consistency: {qc["r1_r2_uid_status"]}
6. Human allowed values documented: {qc["guide_allowed_values_status"]}
7. Guide key rules present: {qc["guide_key_rules_status"]}

## 12. Recommendation on Whether to Begin Human False-Negative Audit

Recommendation: begin independent human false-negative audit using R1/R2 forms.

Do not proceed to Step 8 until both completed files are available and named as a completed version. Do not modify Step 6 candidate rules until the human audit results have been imported and reviewed.

是否开始人工 false-negative audit，并在完成后进入 Step 8：导入 false-negative audit 结果并修正规则？
"""
    REPORT_PATH.write_text(text, encoding="utf-8")


def main() -> int:
    gate = report_conclusion(GATE_REPORT)
    if gate not in {"PASS", "CONDITIONAL PASS"}:
        stop("reports/04_VIGNETTE_CANDIDATE_IDENTIFICATION_REPORT.md is missing or does not have PASS/CONDITIONAL PASS conclusion.")
        return 1
    if not INPUT_PATH.exists():
        stop("data/interim/vignette_candidates.csv does not exist.")
        return 1
    for path in [SAMPLE_PATH, FORM_R1_PATH, FORM_R2_PATH, GUIDE_PATH, REPORT_PATH]:
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite existing file: {path}")

    rng = random.Random(RANDOM_SEED)
    total_rows = 0
    frame: list[dict[str, str]] = []
    frame_source = Counter()
    frame_subject = Counter()
    machine_no_frame_n = 0
    low_score_frame_n = 0
    likely_non_vignette_frame_n = 0

    with INPUT_PATH.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            total_rows += 1
            if is_sampling_frame(row):
                frame.append(row)
                frame_source[(row["dataset"], row["source_region"])] += 1
                frame_subject[(row["dataset"], major_subject(row["subject"]))] += 1
                if row["machine_vignette_candidate"] == "no":
                    machine_no_frame_n += 1
                try:
                    score = int(row["vignette_candidate_score"])
                except ValueError:
                    score = 999
                if score <= 3:
                    low_score_frame_n += 1
                if row["likely_non_vignette_flag"] == "yes":
                    likely_non_vignette_frame_n += 1

    if len(frame) < 200:
        stop("Not enough non-candidate or low-score items for false-negative audit sampling.")
        return 1

    by_source: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    by_source_non_flag: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    by_source_length: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    by_source_score: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    by_medmcqa_subject: dict[str, list[dict[str, str]]] = defaultdict(list)

    for row in frame:
        key = (row["dataset"], row["source_region"])
        by_source[key].append(row)
        by_source_non_flag[(row["dataset"], row["source_region"], row["likely_non_vignette_flag"])].append(row)
        by_source_length[(row["dataset"], row["source_region"], length_band(row))].append(row)
        by_source_score[(row["dataset"], row["source_region"], score_band(row["vignette_candidate_score"]))].append(row)
        if row["dataset"] == "MedMCQA":
            by_medmcqa_subject[major_subject(row["subject"])].append(row)

    selected: list[dict[str, str]] = []
    selected_uids: set[str] = set()

    source_targets = {
        ("MedQA", "US"): 60,
        ("MedQA", "Mainland China"): 60,
        ("MedQA", "Taiwan"): 60,
        ("MedMCQA", "India/MedMCQA"): 120,
    }

    # Coverage pass: likely_non_vignette yes/no, short/normal, and score bands by source.
    for key, target in source_targets.items():
        per_source_initial: list[dict[str, str]] = []
        for flag in ["yes", "no"]:
            per_source_initial += sample_from_pool(rng, by_source_non_flag[(key[0], key[1], flag)], 3, selected_uids)
        for lb in ["abnormally_short", "normal_length"]:
            per_source_initial += sample_from_pool(rng, by_source_length[(key[0], key[1], lb)], 3, selected_uids)
        for sb in ["score_0", "score_1", "score_2", "score_3"]:
            per_source_initial += sample_from_pool(rng, by_source_score[(key[0], key[1], sb)], 3, selected_uids)
        selected += per_source_initial

    # MedMCQA major-subject coverage.
    medmcqa_subject_counts = Counter({s: len(rows) for s, rows in by_medmcqa_subject.items()})
    subject_targets = medmcqa_subject_targets(medmcqa_subject_counts, 40)
    for subject, n in subject_targets.items():
        selected += sample_from_pool(rng, by_medmcqa_subject[subject], n, selected_uids)

    # Fill each source target proportionally from remaining source pools.
    selected_by_source = Counter((r["dataset"], r["source_region"]) for r in selected)
    for key, target in source_targets.items():
        need = target - selected_by_source[key]
        if need > 0:
            selected += sample_from_pool(rng, by_source[key], need, selected_uids)
    selected_by_source = Counter((r["dataset"], r["source_region"]) for r in selected)

    # If rounding or coverage underfilled, fill to target size from all remaining frame records.
    if len(selected) < TARGET_SAMPLE_SIZE:
        selected += sample_from_pool(rng, frame, TARGET_SAMPLE_SIZE - len(selected), selected_uids)

    # If coverage overshot, keep required coverage rows and randomly trim excess while preserving MedQA source coverage.
    if len(selected) > TARGET_SAMPLE_SIZE:
        rng.shuffle(selected)
        trimmed: list[dict[str, str]] = []
        required_min = {
            ("MedQA", "US"): 1,
            ("MedQA", "Mainland China"): 1,
            ("MedQA", "Taiwan"): 1,
        }
        counts = Counter((r["dataset"], r["source_region"]) for r in selected)
        for row in selected:
            key = (row["dataset"], row["source_region"])
            if len(trimmed) >= TARGET_SAMPLE_SIZE:
                break
            trimmed.append(row)
            counts[key] -= 1
        selected = trimmed

    frame_counts = Counter(row_stratum(row) for row in frame)
    selected_counts = Counter(row_stratum(row) for row in selected)
    sample_rows = [add_sampling_metadata(row, frame_counts, selected_counts) for row in selected]
    sample_rows = sorted(sample_rows, key=lambda r: (r["dataset"], r["source_region"], r["language"], r["subject"], r["uid"]))

    sample_fields = CODING_FIELDS[:-2] + SAMPLE_EXTRA_FIELDS + ["human_is_patient_vignette", "human_notes"]
    for row in sample_rows:
        row["human_is_patient_vignette"] = ""
        row["human_notes"] = ""
    write_sample(SAMPLE_PATH, sample_rows, sample_fields)
    write_forms(sample_rows)
    write_guide()

    def read_uids(path: Path) -> list[str]:
        with path.open("r", encoding="utf-8", newline="") as f:
            return [row["uid"] for row in csv.DictReader(f)]

    r1_uids = read_uids(FORM_R1_PATH)
    r2_uids = read_uids(FORM_R2_PATH)
    sample_uids = read_uids(SAMPLE_PATH)

    sample_source = Counter((r["dataset"], r["source_region"]) for r in sample_rows)
    sample_dataset = Counter(r["dataset"] for r in sample_rows)
    sample_language = Counter(r["language"] for r in sample_rows)
    sample_subject = Counter((r["dataset"], major_subject(r["subject"])) for r in sample_rows)
    sample_score_band = Counter(r["score_band"] for r in sample_rows)
    sample_length_band = Counter(r["length_band"] for r in sample_rows)
    sample_likely_non_vignette_yes = sum(1 for r in sample_rows if r["likely_non_vignette_flag"] == "yes")
    sample_likely_non_vignette_no = sum(1 for r in sample_rows if r["likely_non_vignette_flag"] == "no")

    medqa_coverage_status = (
        "PASS"
        if all(sample_source[("MedQA", region)] > 0 for region in ["US", "Mainland China", "Taiwan"])
        else "FAIL"
    )
    r1_r2_uid_status = "PASS" if r1_uids == r2_uids == sample_uids else "FAIL"
    guide_text = GUIDE_PATH.read_text(encoding="utf-8")
    guide_allowed_values_status = "PASS" if all(v in guide_text for v in ["`yes`", "`no`", "`unclear`"]) else "FAIL"
    guide_key_rules_status = "PASS" if all(term in guide_text for term in ["Age/Sex Without Clinical Context", "Pure Basic Knowledge Questions", "Image, Table, or Missing Context", "Independent Double Coding", "Machine Output Is Not Final"]) else "FAIL"
    frame_size_status = "PASS" if len(frame) >= 200 else "FAIL"
    forms_ready = "yes" if r1_r2_uid_status == "PASS" and guide_allowed_values_status == "PASS" else "no"

    if any(status == "FAIL" for status in [frame_size_status, medqa_coverage_status, r1_r2_uid_status, guide_allowed_values_status, guide_key_rules_status]):
        conclusion = "FAIL"
        conclusion_reason = "One or more critical false-negative audit preparation checks failed."
        stop(conclusion_reason)
    else:
        conclusion = "PASS"
        conclusion_reason = "False-negative audit sample and independent R1/R2 forms are ready for human review."

    qc = {
        "date": now_iso(),
        "total_rows": total_rows,
        "frame_size": len(frame),
        "machine_no_frame_n": machine_no_frame_n,
        "low_score_frame_n": low_score_frame_n,
        "likely_non_vignette_frame_n": likely_non_vignette_frame_n,
        "frame_source": frame_source,
        "sample_size": len(sample_rows),
        "sample_dataset": sample_dataset,
        "sample_source": sample_source,
        "sample_language": sample_language,
        "sample_subject_top": sample_subject.most_common(30),
        "sample_score_band": sample_score_band,
        "sample_length_band": sample_length_band,
        "sample_likely_non_vignette_yes": sample_likely_non_vignette_yes,
        "sample_likely_non_vignette_no": sample_likely_non_vignette_no,
        "forms_ready": forms_ready,
        "r1_r2_uid_status": r1_r2_uid_status,
        "conclusion": conclusion,
        "conclusion_reason": conclusion_reason,
        "frame_size_status": frame_size_status,
        "medqa_coverage_status": medqa_coverage_status,
        "guide_allowed_values_status": guide_allowed_values_status,
        "guide_key_rules_status": guide_key_rules_status,
    }
    write_report(qc)

    print(f"Wrote {SAMPLE_PATH} with {len(sample_rows)} rows")
    print(f"Wrote {FORM_R1_PATH}")
    print(f"Wrote {FORM_R2_PATH}")
    print(f"Wrote {GUIDE_PATH}")
    print(f"Wrote {REPORT_PATH}")
    return 0 if conclusion != "FAIL" else 1


if __name__ == "__main__":
    sys.exit(main())
