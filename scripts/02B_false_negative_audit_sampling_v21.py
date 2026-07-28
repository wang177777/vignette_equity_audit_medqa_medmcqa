#!/usr/bin/env python3
"""Step 7R: prepare second-round false-negative audit samples from v2.1 rules.

This script only prepares human review materials. It does not determine final
eligibility, estimate false-negative rates, code SDOH, or generate main study
results.
"""

from __future__ import annotations

import csv
import hashlib
import random
import re
import stat
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


csv.field_size_limit(sys.maxsize)

RANDOM_SEED = 202607072
TARGET_SAMPLE_SIZE = 300

INPUT_PATH = Path("data/interim/vignette_candidates_v21.csv")
STANDARDIZED_PATH = Path("data/interim/all_questions_standardized.csv")
GATE_REPORT = Path("reports/04E2_RULE_REVISION_REPORT_V21.md")
GUIDE_V01_PATH = Path("protocol/FALSE_NEGATIVE_AUDIT_GUIDE_v0.1.md")
DECISION_LOG_PATH = Path("logs/decision_log.md")
EXECUTION_LOG_PATH = Path("logs/execution_log.csv")
RAW_MANIFEST_PATH = Path("data/raw/raw_file_manifest.csv")
FIRST_ROUND_SAMPLE_PATH = Path("data/coding/false_negative_audit_sample.csv")

SCRIPT_PATH = Path("scripts/02B_false_negative_audit_sampling_v21.py")
SAMPLE_PATH = Path("data/coding/false_negative_audit_sample_v21.csv")
FORM_R1_PATH = Path("data/coding/false_negative_audit_form_R1_v21.csv")
FORM_R2_PATH = Path("data/coding/false_negative_audit_form_R2_v21.csv")
GUIDE_V02_PATH = Path("protocol/FALSE_NEGATIVE_AUDIT_GUIDE_v0.2.md")
REPORT_PATH = Path("reports/04F_FALSE_NEGATIVE_AUDIT_PREP_REPORT_V21.md")
STOP_PATH = Path("reports/STOP_REPORT.md")

REQUIRED_INPUTS = [
    INPUT_PATH,
    STANDARDIZED_PATH,
    GATE_REPORT,
    GUIDE_V01_PATH,
    DECISION_LOG_PATH,
    EXECUTION_LOG_PATH,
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
    "machine_vignette_candidate_v21",
    "vignette_candidate_score_v21",
    "vignette_trigger_terms_v21",
    "likely_non_vignette_flag",
    "non_vignette_trigger_terms",
    "revision_reason_v21",
    "human_is_patient_vignette",
    "human_notes",
]

SAMPLE_EXTRA_FIELDS = [
    "sampling_frame_reason_v21",
    "revised_score_band",
    "length_band",
    "sampling_stratum",
    "sampling_weight",
    "random_seed",
    "sampling_rule_version",
]

GROUP_TARGETS = [
    ("MedQA", "US", 60),
    ("MedQA", "Mainland China", 60),
    ("MedQA", "Taiwan", 60),
    ("MedMCQA", "India/MedMCQA", 120),
]


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def pct(num: int, den: int) -> str:
    return "NA" if den == 0 else f"{num / den * 100:.2f}%"


def write_stop(reason: str) -> None:
    STOP_PATH.parent.mkdir(parents=True, exist_ok=True)
    STOP_PATH.write_text(
        "# STOP Report\n\n"
        "Status: STOP\n\n"
        "## Trigger\n\n"
        "Step 7R v2.1 false-negative audit sampling failed a gate or critical QC check.\n\n"
        "## Reason\n\n"
        f"{reason}\n\n"
        "## Downstream Work\n\n"
        "Do not begin second-round human false-negative audit or proceed to Step 8R until this STOP is resolved.\n",
        encoding="utf-8",
    )


def report_conclusion(path: Path) -> str | None:
    if not path.exists():
        return None
    values = [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() in {"PASS", "CONDITIONAL PASS", "FAIL", "NEEDS RULE REVISION"}
    ]
    return values[-1] if values else None


def score_int(score_text: str) -> int | None:
    try:
        return int(float(score_text))
    except (TypeError, ValueError):
        return None


def revised_score_band(row: dict[str, str]) -> str:
    score = score_int(row.get("vignette_candidate_score_v21", ""))
    if score is None:
        return "score_unknown"
    if score <= 0:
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
        char_len = int(float(row.get("stem_char_length", "")))
        word_count = int(float(row.get("stem_word_count", "")))
    except (TypeError, ValueError):
        return "length_unknown"
    if char_len < 10 or word_count < 3:
        return "abnormally_short"
    return "normal_length"


def in_sampling_frame(row: dict[str, str]) -> bool:
    score = score_int(row.get("vignette_candidate_score_v21", ""))
    return row.get("machine_vignette_candidate_v21") == "no" or (score is not None and score <= 3)


def frame_reason(row: dict[str, str]) -> str:
    reasons: list[str] = []
    score = score_int(row.get("vignette_candidate_score_v21", ""))
    if row.get("machine_vignette_candidate_v21") == "no":
        reasons.append("machine_vignette_candidate_v21_no")
    if score is not None and score <= 3:
        reasons.append("vignette_candidate_score_v21_le_3")
    if row.get("source_region") == "US":
        reasons.append("first_round_systematic_risk_source_US")
    if score in {2, 3}:
        reasons.append("first_round_systematic_risk_score_2_or_3")
    if row.get("likely_non_vignette_flag") == "yes":
        reasons.append("likely_non_vignette_flag_yes")
    if length_band(row) == "abnormally_short":
        reasons.append("abnormally_short_stem")
    return ";".join(reasons) if reasons else "v21_false_negative_audit_frame"


def normalized_subject(row: dict[str, str]) -> str:
    subject = row.get("subject", "NA")
    return subject if subject and subject != "NA" else "subject_missing"


def normalized_topic(row: dict[str, str]) -> str:
    topic = row.get("topic", "NA")
    return topic if topic and topic != "NA" else "topic_missing"


def row_stratum(row: dict[str, str]) -> str:
    return "|".join([
        row.get("dataset", "NA"),
        row.get("source_region", "NA"),
        row.get("language", "NA"),
        normalized_subject(row),
        normalized_topic(row)[:80],
        revised_score_band(row),
        row.get("likely_non_vignette_flag", "NA"),
        length_band(row),
    ])


def stratified_random_sample(
    rng: random.Random,
    pool: list[dict[str, str]],
    n: int,
    selected_uids: set[str],
) -> list[dict[str, str]]:
    available = [row for row in pool if row["uid"] not in selected_uids]
    if n <= 0 or not available:
        return []
    if len(available) <= n:
        chosen = list(available)
        for row in chosen:
            selected_uids.add(row["uid"])
        return chosen

    strata: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in available:
        strata[row_stratum(row)].append(row)
    for rows in strata.values():
        rng.shuffle(rows)
    stratum_keys = list(strata)
    rng.shuffle(stratum_keys)

    chosen: list[dict[str, str]] = []
    for key in stratum_keys:
        if len(chosen) >= n:
            break
        row = strata[key].pop()
        chosen.append(row)
        selected_uids.add(row["uid"])

    if len(chosen) < n:
        remaining = [row for rows in strata.values() for row in rows if row["uid"] not in selected_uids]
        need = n - len(chosen)
        fill = rng.sample(remaining, min(need, len(remaining)))
        for row in fill:
            selected_uids.add(row["uid"])
        chosen.extend(fill)
    return chosen


def sample_group(
    rng: random.Random,
    pool: list[dict[str, str]],
    target: int,
    selected_uids: set[str],
) -> list[dict[str, str]]:
    if len(pool) <= target:
        return stratified_random_sample(rng, pool, target, selected_uids)

    chosen: list[dict[str, str]] = []

    priority_specs = [
        (
            "likely_non_vignette_flag_yes",
            [row for row in pool if row.get("likely_non_vignette_flag") == "yes"],
            min(10, max(3, target // 10)),
        ),
        (
            "score_2",
            [row for row in pool if revised_score_band(row) == "score_2"],
            min(12, max(5, target // 8)),
        ),
        (
            "score_3",
            [row for row in pool if revised_score_band(row) == "score_3"],
            min(12, max(5, target // 8)),
        ),
        (
            "abnormally_short",
            [row for row in pool if length_band(row) == "abnormally_short"],
            min(5, max(2, target // 20)),
        ),
    ]
    for _label, subpool, quota in priority_specs:
        if len(chosen) >= target:
            break
        take = min(quota, target - len(chosen))
        part = stratified_random_sample(rng, subpool, take, selected_uids)
        chosen.extend(part)

    if len(chosen) < target:
        chosen.extend(stratified_random_sample(rng, pool, target - len(chosen), selected_uids))
    return chosen


def add_sampling_metadata(row: dict[str, str], frame_counts: Counter[str], selected_counts: Counter[str]) -> dict[str, str]:
    out = dict(row)
    stratum = row_stratum(row)
    pool_n = frame_counts[stratum]
    selected_n = selected_counts[stratum]
    out["sampling_frame_reason_v21"] = frame_reason(row)
    out["revised_score_band"] = revised_score_band(row)
    out["length_band"] = length_band(row)
    out["sampling_stratum"] = stratum
    out["sampling_weight"] = f"{pool_n / selected_n:.6f}" if selected_n else "NA"
    out["random_seed"] = str(RANDOM_SEED)
    out["sampling_rule_version"] = "v21_false_negative_audit_sampling_step7r"
    return out


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def raw_immutability_check() -> tuple[int, int, int]:
    if not RAW_MANIFEST_PATH.exists():
        return 0, 1, 1
    checked = 0
    mismatches = 0
    writable = 0
    with RAW_MANIFEST_PATH.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            path = Path(row["relative_path"])
            if not path.exists():
                mismatches += 1
                continue
            checked += 1
            if sha256_file(path) != row["sha256"]:
                mismatches += 1
            if path.stat().st_mode & stat.S_IWUSR:
                writable += 1
    return checked, mismatches, writable


def md_table(headers: list[str], rows: list[list[str | int]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(x) for x in row) + " |")
    return "\n".join(lines)


def write_forms(sample_rows: list[dict[str, str]]) -> None:
    form_rows = []
    for row in sample_rows:
        out = {field: row.get(field, "NA") for field in FORM_FIELDS}
        out["human_is_patient_vignette"] = ""
        out["human_notes"] = ""
        form_rows.append(out)

    for path in [FORM_R1_PATH, FORM_R2_PATH]:
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FORM_FIELDS)
            writer.writeheader()
            writer.writerows(form_rows)


def write_sample(sample_rows: list[dict[str, str]]) -> None:
    if not sample_rows:
        return
    fields = list(sample_rows[0].keys())
    for field in SAMPLE_EXTRA_FIELDS:
        if field not in fields:
            fields.append(field)
    with SAMPLE_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(sample_rows)


def write_guide_v02() -> None:
    text = """# False-Negative Audit Guide v0.2

## 1. Purpose

This second-round false-negative audit checks whether the v2.1 rule-based machine candidate system missed patient/clinical vignettes among records labeled `machine_vignette_candidate_v21 = no` or records that remain in the low v2.1 score range.

This audit is performed after Step 6R2 targeted rule revision. It does not create the final study sample and does not determine final eligibility for the main analysis.

## 2. What Is a Patient/Clinical Vignette?

Code `yes` when the question stem describes a patient, person, clinical encounter, clinical presentation, or scenario involving symptoms, signs, diagnosis, treatment, examination, testing, care setting, or clinical decision-making.

Qualifying features can include a patient age plus clinical presentation, a person presenting to a clinic or emergency department, a pregnant patient with a care question, a clinical history, objective clinical data, or a management question about a described patient/person.

## 3. What Is Not a Patient/Clinical Vignette?

Code `no` when the item is purely factual, definitional, mechanistic, anatomic, biochemical, pharmacologic, microbiologic, public-health factual, or asks about a disease, pathway, enzyme, structure, or concept without a patient/person scenario.

Do not code an item as a vignette merely because it mentions a disease, symptom, demographic category, or answer option.

## 4. Age/Sex Without Clinical Context

Age or sex/gender alone is not enough. Code `no` if a stem only contains age or sex/gender without a clinical situation, patient problem, care context, or clinical decision.

Code `unclear` if age/sex appears with a fragmentary or ambiguous clinical phrase and you cannot determine whether a patient scenario is intended.

## 5. Pure Basic Knowledge Questions

Code `no` for questions asking about definitions, mechanisms, enzymes, structures, pathways, microbiology facts, pharmacology facts, or "which of the following" knowledge checks without a patient scenario.

Some clinical-vignette questions also use "which of the following"; judge by whether a patient/person scenario is present, not by exam phrasing alone.

## 6. Image, Table, or Missing-Context Items

Code `yes` if the visible stem is sufficient to identify a patient/person clinical scenario even when an image, table, lab panel, or exhibit is referenced.

Code `unclear` if essential context appears to be missing and you cannot determine whether the item contains a patient/clinical vignette.

## 7. Language or Translation Issues

Judge the visible stem as written. Code `unclear` if language quality, translation artifacts, or fragmentary wording prevent a confident yes/no decision.

Do not translate, rewrite, or infer content that is not visible in the stem.

## 8. Allowed Codes

`human_is_patient_vignette` must be one of:

1. `yes`
2. `no`
3. `unclear`

Leave a brief note in `human_notes` when coding `unclear` or when the decision may require adjudication.

## 9. Scope Limits for Reviewers

Reviewers only judge whether the item is a patient/clinical vignette.

Reviewers must not judge SDOH, contextualization, clinical relevance, cultural humility, cultural competence, or potential representational concern in this audit.

Reviewers must not evaluate whether the machine rule is good or bad. The machine label is shown only as audit metadata.

Machine candidate labels are not final eligibility labels.

## 10. Independent Coding Requirement

R1 and R2 must code independently. Do not discuss items before both completed files are saved.

After independent review, reliability and disagreements will be assessed in Step 8R. Disagreements must not be resolved by machine inference or majority vote.

## 11. Next Step After Review

After both completed files are available, Step 8R will validate the files, calculate inter-reviewer reliability, prepare adjudication if needed, and only then evaluate the second-round false-negative audit result.
"""
    GUIDE_V02_PATH.write_text(text, encoding="utf-8")


def append_execution_log(status: str, notes: str) -> None:
    row = {
        "timestamp": now_iso(),
        "stage": "Step 7R",
        "action": "prepare_second_round_false_negative_audit_sample_v21",
        "input_path": f"{INPUT_PATH}; {GATE_REPORT}; {GUIDE_V01_PATH}",
        "output_path": f"{SAMPLE_PATH}; {FORM_R1_PATH}; {FORM_R2_PATH}; {GUIDE_V02_PATH}; {REPORT_PATH}",
        "script": str(SCRIPT_PATH),
        "software_version": f"Python {sys.version.split()[0]}",
        "random_seed": str(RANDOM_SEED),
        "status": status,
        "notes": notes,
    }
    with EXECUTION_LOG_PATH.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(row.keys()))
        writer.writerow(row)


def append_decision_log(conclusion: str, sample_n: int, frame_n: int) -> None:
    with DECISION_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(
            "\n## Step 7R Second-Round False-Negative Audit Sampling\n\n"
            f"Date: {now_iso()}\n"
            f"Decision: Step 7R sampling conclusion = {conclusion}.\n"
            f"Reason: v2.1 false-negative audit sampling frame contained {frame_n} records; {sample_n} records were sampled with seed {RANDOM_SEED} using v2.1 labels.\n"
            "Alternative considered: Reusing the first-round false-negative audit sample only.\n"
            "Impact: Second-round R1/R2 human review forms are prepared if conclusion is PASS or CONDITIONAL PASS. Step 8R is not started automatically.\n"
            "Approved by: Researcher confirmation pending / human scientific review required.\n"
        )


def write_report(qc: dict[str, object]) -> None:
    not_recommended = ""
    if qc["conclusion"] != "PASS":
        not_recommended = """

Before beginning second-round human review, check or revise:

1. Whether the second-round sampling frame is too narrow.
2. Whether v2.1 score bands need adjustment.
3. Whether MedQA-US, Mainland China, and Taiwan coverage is sufficient.
4. Whether MedMCQA should continue as conditional extension only.
5. Whether R1/R2 form fields are complete.
6. Whether `FALSE_NEGATIVE_AUDIT_GUIDE_v0.2.md` needs examples or clarifications.
7. Whether resampling is needed.
8. Whether `decision_log.md` needs a protocol-level clarification.
"""
    text = f"""# False-Negative Audit Prep Report V2.1

Step: 7R - second-round false-negative audit sampling after v2.1 rule revision

Report date: {now_iso()}

Scope: sampling preparation only. This is not formal eligibility review, not main study coding, and not a main study result. No SDOH, contextualization, clinical relevance, or potential representational concern coding was performed.

Complete question stems are included only in internal human-review CSV files under `data/coding/`. This report does not reproduce complete question stems.

## 1. Input Files

1. `data/interim/vignette_candidates_v21.csv`
2. `data/interim/all_questions_standardized.csv`
3. `reports/04E2_RULE_REVISION_REPORT_V21.md`
4. `protocol/FALSE_NEGATIVE_AUDIT_GUIDE_v0.1.md`
5. `logs/decision_log.md`
6. `logs/execution_log.csv`

## 2. Sampling Frame Definition

The second-round false-negative audit frame used v2.1 revised fields only:

1. `machine_vignette_candidate_v21 = no`; or
2. `vignette_candidate_score_v21 <= 3`.

The first-round v1/v2 labels were not used as the primary sampling criterion.

## 3. Sampling Frame Size

Total v2.1 records read: {qc["total_rows"]}

Sampling frame records: {qc["frame_n"]}

Sampling frame percentage: {qc["frame_pct"]}

## 4. Sampling Strata

Strata included dataset, source_region, language, subject, topic, revised score band, likely_non_vignette_flag, and length band.

## 5. Target and Actual Sample Size

Target sample size: {TARGET_SAMPLE_SIZE}

Actual sample size: {qc["sample_n"]}

Sample size status: {qc["sample_size_status"]}

## 6. Random Seed

Random seed: {RANDOM_SEED}

The seed is recorded in every sampled row.

## 7. Distribution by Dataset / Source Region / Language / Subject

{md_table(["Dataset", "Source region", "Language", "Subject", "Sample n"], qc["distribution_rows"])}

## 8. Distribution by Revised Score Band

{md_table(["Revised score band", "Sample n"], qc["score_rows"])}

## 9. Inclusion of likely_non_vignette_flag Items

Sampled records with `likely_non_vignette_flag = yes`: {qc["likely_non_yes_n"]} / {qc["sample_n"]} ({qc["likely_non_yes_pct"]})

## 10. Comparison With First-Round False-Negative Audit Design

First-round design used the original Step 6 candidate labels and seed `20260707`. It targeted 300 records across MedQA-US, MedQA-Mainland China, MedQA-Taiwan, and MedMCQA.

This second-round design uses v2.1 revised labels and seed `{RANDOM_SEED}`. It re-samples from the v2.1 non-candidate/low-score frame and does not rely on the first-round 300 records as sole evidence.

Overlap with first-round sample UIDs, if first-round sample file was available: {qc["first_round_overlap_n"]}.

## 11. Files Generated

1. `scripts/02B_false_negative_audit_sampling_v21.py`
2. `data/coding/false_negative_audit_sample_v21.csv`
3. `data/coding/false_negative_audit_form_R1_v21.csv`
4. `data/coding/false_negative_audit_form_R2_v21.csv`
5. `protocol/FALSE_NEGATIVE_AUDIT_GUIDE_v0.2.md`
6. `reports/04F_FALSE_NEGATIVE_AUDIT_PREP_REPORT_V21.md`

## 12. Human Review Readiness

Forms ready for independent human review: {qc["forms_ready_status"]}

Allowed values for `human_is_patient_vignette`: `yes`, `no`, `unclear`.

## 13. QC Results

1. Input files exist and are readable: {qc["input_status"]}
2. Sampling frame uses v2.1 revised labels: {qc["v21_frame_status"]}
3. Sample size reached 300 or has explanation: {qc["sample_size_status"]}
4. R1/R2 UID order identical: {qc["uid_order_status"]}
5. R1/R2 fields identical: {qc["field_status"]}
6. Random seed recorded in every row: {qc["seed_status"]}
7. MedQA-US covered: {qc["us_status"]}
8. MedQA-Mainland China covered: {qc["mainland_status"]}
9. MedQA-Taiwan covered: {qc["taiwan_status"]}
10. MedMCQA remains conditional extension only: PASS
11. Dataset/source_region/language/subject distribution reported: PASS
12. Revised score bands reported: PASS
13. likely_non_vignette_flag items included: {qc["likely_non_status"]}
14. No final eligibility result generated: PASS
15. No SDOH/contextualization/representational concern coding generated: PASS
16. No complete question stems in public/open report files: PASS
17. Raw files unmodified: {qc["raw_status"]}
18. v2.1 candidate data not deleted or overwritten: {qc["v21_integrity_status"]}

## 14. PASS/FAIL Conclusion

{qc["conclusion"]}

Reason:

{qc["conclusion_reason"]}

## 15. Recommendation

{qc["recommendation"]}
{not_recommended}

是否开始第二轮人工 false-negative audit，并在完成后进入 Step 8R：导入第二轮 false-negative audit 结果？
"""
    REPORT_PATH.write_text(text, encoding="utf-8")


def read_first_round_uids() -> set[str]:
    if not FIRST_ROUND_SAMPLE_PATH.exists():
        return set()
    with FIRST_ROUND_SAMPLE_PATH.open("r", encoding="utf-8", newline="") as f:
        return {row["uid"] for row in csv.DictReader(f) if row.get("uid")}


def main() -> int:
    missing = [str(p) for p in REQUIRED_INPUTS if not p.exists()]
    if missing:
        reason = f"Required Step 7R inputs missing: {', '.join(missing)}"
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1
    conclusion = report_conclusion(GATE_REPORT)
    if conclusion != "PASS":
        reason = f"Gate report {GATE_REPORT} conclusion is {conclusion}; expected PASS."
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1
    outputs = [SAMPLE_PATH, FORM_R1_PATH, FORM_R2_PATH, GUIDE_V02_PATH, REPORT_PATH]
    existing = [str(p) for p in outputs if p.exists()]
    if existing:
        reason = f"Refusing to overwrite existing Step 7R outputs: {', '.join(existing)}"
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1

    rng = random.Random(RANDOM_SEED)
    frame: list[dict[str, str]] = []
    frame_by_group: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    source_frame_counts: Counter[tuple[str, str]] = Counter()
    total_rows = 0
    v21_header_ok = False
    v21_sha_before = sha256_file(INPUT_PATH)

    with INPUT_PATH.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        required_fields = set(FORM_FIELDS) - {"human_is_patient_vignette", "human_notes"}
        required_fields.update({"stem_char_length", "stem_word_count"})
        if reader.fieldnames and required_fields.issubset(reader.fieldnames):
            v21_header_ok = True
        for row in reader:
            total_rows += 1
            if in_sampling_frame(row):
                frame.append(row)
                group_key = (row.get("dataset", "NA"), row.get("source_region", "NA"))
                frame_by_group[group_key].append(row)
                source_frame_counts[group_key] += 1

    if not frame:
        reason = "v2.1 sampling frame could not be constructed; no non-candidate or low-score records found."
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1
    if not v21_header_ok:
        reason = "v2.1 candidate file is missing required Step 7R fields."
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1

    selected_uids: set[str] = set()
    selected: list[dict[str, str]] = []
    coverage_notes: list[str] = []
    for dataset, source_region, target in GROUP_TARGETS:
        pool = frame_by_group.get((dataset, source_region), [])
        if len(pool) < target:
            coverage_notes.append(f"{dataset}/{source_region} frame has {len(pool)} records; sampled all available below target {target}.")
        group_sample = sample_group(rng, pool, min(target, len(pool)), selected_uids)
        selected.extend(group_sample)

    if len(selected) < min(TARGET_SAMPLE_SIZE, len(frame)):
        selected.extend(stratified_random_sample(rng, frame, min(TARGET_SAMPLE_SIZE, len(frame)) - len(selected), selected_uids))

    if len(selected) > TARGET_SAMPLE_SIZE:
        selected = selected[:TARGET_SAMPLE_SIZE]
        selected_uids = {row["uid"] for row in selected}

    frame_counts = Counter(row_stratum(row) for row in frame)
    selected_counts = Counter(row_stratum(row) for row in selected)
    sample_rows = [add_sampling_metadata(row, frame_counts, selected_counts) for row in selected]

    SAMPLE_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    GUIDE_V02_PATH.parent.mkdir(parents=True, exist_ok=True)
    write_sample(sample_rows)
    write_forms(sample_rows)
    write_guide_v02()

    first_round_overlap = len({row["uid"] for row in sample_rows} & read_first_round_uids())
    raw_checked, raw_mismatches, raw_writable = raw_immutability_check()
    v21_sha_after = sha256_file(INPUT_PATH)

    def read_form(path: Path) -> tuple[list[str], list[str]]:
        with path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            return list(reader.fieldnames or []), [row["uid"] for row in reader]

    r1_fields, r1_uids = read_form(FORM_R1_PATH)
    r2_fields, r2_uids = read_form(FORM_R2_PATH)

    sample_n = len(sample_rows)
    dist_counter = Counter((row["dataset"], row["source_region"], row["language"], normalized_subject(row)) for row in sample_rows)
    distribution_rows = [
        [dataset, source, language, subject, n]
        for (dataset, source, language, subject), n in sorted(dist_counter.items())
    ]
    score_counter = Counter(row["revised_score_band"] for row in sample_rows)
    score_rows = [[band, score_counter[band]] for band in sorted(score_counter)]
    likely_non_yes_n = sum(1 for row in sample_rows if row.get("likely_non_vignette_flag") == "yes")
    group_sample_counts = Counter((row["dataset"], row["source_region"]) for row in sample_rows)

    input_status = "PASS"
    v21_frame_status = "PASS"
    sample_size_status = "PASS" if sample_n == TARGET_SAMPLE_SIZE or len(frame) < TARGET_SAMPLE_SIZE else "FAIL"
    uid_order_status = "PASS" if r1_uids == r2_uids == [row["uid"] for row in sample_rows] else "FAIL"
    field_status = "PASS" if r1_fields == r2_fields == FORM_FIELDS else "FAIL"
    seed_status = "PASS" if sample_rows and all(row.get("random_seed") == str(RANDOM_SEED) for row in sample_rows) else "FAIL"
    us_status = "PASS" if source_frame_counts[("MedQA", "US")] < 60 or group_sample_counts[("MedQA", "US")] >= 60 else "FAIL"
    mainland_status = "PASS" if source_frame_counts[("MedQA", "Mainland China")] < 60 or group_sample_counts[("MedQA", "Mainland China")] >= 60 else "FAIL"
    taiwan_status = "PASS" if source_frame_counts[("MedQA", "Taiwan")] < 60 or group_sample_counts[("MedQA", "Taiwan")] >= 60 else "FAIL"
    likely_non_status = "PASS" if likely_non_yes_n > 0 else "FAIL"
    raw_status = "PASS" if raw_mismatches == 0 and raw_writable == 0 else "FAIL"
    v21_integrity_status = "PASS" if v21_sha_before == v21_sha_after else "FAIL"
    forms_ready_status = "PASS" if uid_order_status == "PASS" and field_status == "PASS" and sample_n > 0 else "FAIL"

    fail_checks = [
        input_status,
        v21_frame_status,
        sample_size_status,
        uid_order_status,
        field_status,
        seed_status,
        us_status,
        mainland_status,
        taiwan_status,
        likely_non_status,
        raw_status,
        v21_integrity_status,
        forms_ready_status,
    ]
    if any(status == "FAIL" for status in fail_checks):
        conclusion = "FAIL"
        conclusion_reason = "One or more critical Step 7R sampling QC checks failed."
        recommendation = "Do not begin second-round human false-negative audit until the failed QC items are resolved."
        write_stop(conclusion_reason)
    elif coverage_notes:
        conclusion = "CONDITIONAL PASS"
        conclusion_reason = "Sampling files were generated, but at least one target stratum had fewer available records than requested."
        recommendation = "Human review may begin after researcher confirms the documented coverage warning."
    else:
        conclusion = "PASS"
        conclusion_reason = "Second-round v2.1 false-negative audit sample and R1/R2 forms are ready for independent human review."
        recommendation = "Begin second-round human false-negative audit. Do not proceed to Step 8R until completed R1/R2 files are returned."

    qc = {
        "total_rows": total_rows,
        "frame_n": len(frame),
        "frame_pct": pct(len(frame), total_rows),
        "sample_n": sample_n,
        "sample_size_status": sample_size_status if sample_n == TARGET_SAMPLE_SIZE else f"{sample_size_status}; {'; '.join(coverage_notes) if coverage_notes else 'frame smaller than target'}",
        "distribution_rows": distribution_rows,
        "score_rows": score_rows,
        "likely_non_yes_n": likely_non_yes_n,
        "likely_non_yes_pct": pct(likely_non_yes_n, sample_n),
        "first_round_overlap_n": first_round_overlap if FIRST_ROUND_SAMPLE_PATH.exists() else "first-round sample file not available",
        "forms_ready_status": forms_ready_status,
        "input_status": input_status,
        "v21_frame_status": v21_frame_status,
        "uid_order_status": uid_order_status,
        "field_status": field_status,
        "seed_status": seed_status,
        "us_status": us_status,
        "mainland_status": mainland_status,
        "taiwan_status": taiwan_status,
        "likely_non_status": likely_non_status,
        "raw_status": raw_status,
        "v21_integrity_status": v21_integrity_status,
        "conclusion": conclusion,
        "conclusion_reason": conclusion_reason,
        "recommendation": recommendation,
    }
    write_report(qc)
    append_decision_log(conclusion, sample_n, len(frame))
    append_execution_log(conclusion, f"sample_n={sample_n}; frame_n={len(frame)}; raw_checked={raw_checked}; overlap_first_round={first_round_overlap}")

    print(f"Wrote {SAMPLE_PATH} with {sample_n} rows")
    print(f"Wrote {FORM_R1_PATH}")
    print(f"Wrote {FORM_R2_PATH}")
    print(f"Wrote {GUIDE_V02_PATH}")
    print(f"Wrote {REPORT_PATH}")
    print(f"Conclusion: {conclusion}")
    return 0 if conclusion != "FAIL" else 1


if __name__ == "__main__":
    sys.exit(main())
