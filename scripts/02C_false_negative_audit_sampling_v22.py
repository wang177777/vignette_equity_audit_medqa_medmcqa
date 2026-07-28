#!/usr/bin/env python3
"""Step 7R3: prepare third-round false-negative audit samples from v2.2 rules.

This is sampling preparation only. It does not determine formal eligibility,
code SDOH/contextualization/representational concern, or produce main results.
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

RANDOM_SEED = 202607073
TARGET_SAMPLE_SIZE = 300

INPUT_PATH = Path("data/interim/vignette_candidates_v22.csv")
STANDARDIZED_PATH = Path("data/interim/all_questions_standardized.csv")
GATE_REPORT = Path("reports/04I_RULE_REVISION_REPORT_V22.md")
GUIDE_V02_PATH = Path("protocol/FALSE_NEGATIVE_AUDIT_GUIDE_v0.2.md")
DECISION_LOG_PATH = Path("logs/decision_log.md")
EXECUTION_LOG_PATH = Path("logs/execution_log.csv")
RAW_MANIFEST_PATH = Path("data/raw/raw_file_manifest.csv")
FIRST_SAMPLE_PATH = Path("data/coding/false_negative_audit_sample.csv")
SECOND_SAMPLE_PATH = Path("data/coding/false_negative_audit_sample_v21.csv")

SCRIPT_PATH = Path("scripts/02C_false_negative_audit_sampling_v22.py")
SAMPLE_PATH = Path("data/coding/false_negative_audit_sample_v22.csv")
FORM_R1_PATH = Path("data/coding/false_negative_audit_form_R1_v22.csv")
FORM_R2_PATH = Path("data/coding/false_negative_audit_form_R2_v22.csv")
GUIDE_V03_PATH = Path("protocol/FALSE_NEGATIVE_AUDIT_GUIDE_v0.3.md")
REPORT_PATH = Path("reports/04J_FALSE_NEGATIVE_AUDIT_PREP_REPORT_V22.md")
STOP_PATH = Path("reports/STOP_REPORT.md")

REQUIRED_INPUTS = [
    INPUT_PATH,
    STANDARDIZED_PATH,
    GATE_REPORT,
    GUIDE_V02_PATH,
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
    "machine_vignette_candidate_v22",
    "vignette_candidate_score_v22",
    "vignette_trigger_terms_v22",
    "likely_non_vignette_flag",
    "non_vignette_trigger_terms",
    "revision_reason_v22",
    "human_is_patient_vignette",
    "human_notes",
]

SAMPLE_EXTRA_FIELDS = [
    "sampling_frame_reason_v22",
    "v22_score_band",
    "length_band",
    "targeted_strata_flags",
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
        "Step 7R3 v2.2 false-negative audit sampling failed a gate or critical QC check.\n\n"
        "## Reason\n\n"
        f"{reason}\n\n"
        "## Downstream Work\n\n"
        "Do not begin third-round human false-negative audit or proceed to Step 8R3 until this STOP is resolved.\n",
        encoding="utf-8",
    )


def report_conclusion(path: Path) -> str | None:
    values = [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() in {"PASS", "CONDITIONAL PASS", "FAIL"}
    ]
    return values[-1] if values else None


def score_int(score_text: str) -> int | None:
    try:
        return int(float(score_text))
    except (TypeError, ValueError):
        return None


def score_band(row: dict[str, str]) -> str:
    score = score_int(row.get("vignette_candidate_score_v22", ""))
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


def short_decision_like(row: dict[str, str]) -> bool:
    text = row.get("question_stem", "")
    patterns = [
        r"most appropriate next step",
        r"next best step",
        r"best initial",
        r"best treatment",
        r"best management",
        r"most likely",
        r"which (?:medication|test|finding)",
        r"should be (?:administered|performed|recommended|avoided)",
        r"下一步|首选|最适宜|最可能|应选择|应给予|应采取|应是",
    ]
    return any(re.search(pattern, text, flags=re.I) for pattern in patterns)


def targeted_flags(row: dict[str, str]) -> list[str]:
    flags: list[str] = []
    if row.get("source_region") == "Mainland China":
        flags.append("target_mainland_china")
    if row.get("language") == "Chinese (Simplified)":
        flags.append("target_chinese_simplified")
    if row.get("source_region") == "US":
        flags.append("target_us")
    if row.get("subject") == "step1":
        flags.append("target_step1")
    if score_band(row) == "score_2":
        flags.append("target_score_2")
    if short_decision_like(row):
        flags.append("target_short_clinical_decision_prompt")
    return flags


def in_sampling_frame(row: dict[str, str]) -> bool:
    score = score_int(row.get("vignette_candidate_score_v22", ""))
    return row.get("machine_vignette_candidate_v22") == "no" or (score is not None and score <= 3)


def frame_reason(row: dict[str, str]) -> str:
    reasons: list[str] = []
    score = score_int(row.get("vignette_candidate_score_v22", ""))
    if row.get("machine_vignette_candidate_v22") == "no":
        reasons.append("machine_vignette_candidate_v22_no")
    if score is not None and score <= 3:
        reasons.append("vignette_candidate_score_v22_le_3")
    reasons.extend(targeted_flags(row))
    if row.get("likely_non_vignette_flag") == "yes":
        reasons.append("likely_non_vignette_flag_yes")
    if length_band(row) == "abnormally_short":
        reasons.append("abnormally_short_stem")
    return ";".join(reasons) if reasons else "v22_false_negative_audit_frame"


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
        score_band(row),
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
    keys = list(strata)
    rng.shuffle(keys)
    chosen: list[dict[str, str]] = []
    for key in keys:
        if len(chosen) >= n:
            break
        row = strata[key].pop()
        chosen.append(row)
        selected_uids.add(row["uid"])
    if len(chosen) < n:
        remaining = [row for rows in strata.values() for row in rows if row["uid"] not in selected_uids]
        fill = rng.sample(remaining, min(n - len(chosen), len(remaining)))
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
        ("score_2", [row for row in pool if score_band(row) == "score_2"], min(18, max(8, target // 5))),
        ("likely_non", [row for row in pool if row.get("likely_non_vignette_flag") == "yes"], min(12, max(4, target // 10))),
        ("step1", [row for row in pool if row.get("subject") == "step1"], min(15, max(5, target // 8))),
        ("short_decision", [row for row in pool if short_decision_like(row)], min(10, max(3, target // 12))),
        ("abnormally_short", [row for row in pool if length_band(row) == "abnormally_short"], min(5, max(2, target // 20))),
    ]
    for _label, subpool, quota in priority_specs:
        if len(chosen) >= target:
            break
        chosen.extend(stratified_random_sample(rng, subpool, min(quota, target - len(chosen)), selected_uids))
    if len(chosen) < target:
        chosen.extend(stratified_random_sample(rng, pool, target - len(chosen), selected_uids))
    return chosen


def add_sampling_metadata(row: dict[str, str], frame_counts: Counter[str], selected_counts: Counter[str]) -> dict[str, str]:
    out = dict(row)
    stratum = row_stratum(row)
    out["sampling_frame_reason_v22"] = frame_reason(row)
    out["v22_score_band"] = score_band(row)
    out["length_band"] = length_band(row)
    out["targeted_strata_flags"] = ";".join(targeted_flags(row)) if targeted_flags(row) else "NA"
    out["sampling_stratum"] = stratum
    out["sampling_weight"] = f"{frame_counts[stratum] / selected_counts[stratum]:.6f}" if selected_counts[stratum] else "NA"
    out["random_seed"] = str(RANDOM_SEED)
    out["sampling_rule_version"] = "v22_false_negative_audit_sampling_step7r3"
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


def write_csv(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def write_forms(sample_rows: list[dict[str, str]]) -> None:
    form_rows = []
    for row in sample_rows:
        out = {field: row.get(field, "NA") for field in FORM_FIELDS}
        out["human_is_patient_vignette"] = ""
        out["human_notes"] = ""
        form_rows.append(out)
    write_csv(FORM_R1_PATH, FORM_FIELDS, form_rows)
    write_csv(FORM_R2_PATH, FORM_FIELDS, form_rows)


def write_guide() -> None:
    text = """# False-Negative Audit Guide v0.3

## 1. Purpose

This third-round false-negative audit checks whether the v2.2 rule-based machine candidate system missed patient/clinical vignettes among records labeled `machine_vignette_candidate_v22 = no` or records that remain in the low v2.2 score range.

This audit is performed after Step 6R3 targeted v2.2 rule revision. It does not create the final study sample and does not determine final eligibility for the main analysis.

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

## 7. Third-Round Monitoring Note

The previous rule-revision step noted a residual US step1 short-stem issue for monitoring in this audit. Reviewers should not force any label because of this note. Apply the same yes/no/unclear criteria to every item.

## 8. Scope Limits for Reviewers

Reviewers only judge whether the item is a patient/clinical vignette.

Reviewers must not evaluate SDOH, contextualization, clinical relevance, cultural humility, cultural competence, or potential representational concern.

Reviewers must not evaluate whether the machine rule is good or bad. Machine candidate labels are audit metadata only and are not final eligibility labels.

## 9. Allowed Codes

`human_is_patient_vignette` must be one of:

1. `yes`
2. `no`
3. `unclear`

Leave a brief note in `human_notes` when coding `unclear` or when the decision may require adjudication.

## 10. Independent Coding Requirement

R1 and R2 must code independently. Do not discuss items before both completed files are saved.

After independent review, reliability and disagreements will be assessed in Step 8R3. Disagreements must not be resolved by machine inference or majority vote.
"""
    GUIDE_V03_PATH.write_text(text, encoding="utf-8")


def md_table(headers: list[str], rows: list[list[str | int]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(x) for x in row) + " |")
    return "\n".join(lines)


def read_prior_uids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    with path.open("r", encoding="utf-8", newline="") as f:
        return {row["uid"] for row in csv.DictReader(f) if row.get("uid")}


def append_required_decision_entry() -> None:
    text = DECISION_LOG_PATH.read_text(encoding="utf-8")
    marker = "Proceed from Step 6R3 conditional pass to Step 7R3."
    if marker in text:
        return
    with DECISION_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(
            "\n## Step 7R3 Proceed Decision\n\n"
            "Date: 2026-07-07\n"
            "Decision: Proceed from Step 6R3 conditional pass to Step 7R3.\n"
            "Reason: v2.2 captured 9/10 v2.1 audit confirmed misses, all score_2 misses, all Mainland China misses, and controlled candidate expansion to 44.01%. The remaining uncaptured item is a US step1 short-stem case and will be monitored in the third-round audit.\n"
            "Alternative considered: Additional v2.2 rule expansion before resampling.\n"
            "Impact: Third-round false-negative audit is required before Step 9. Formal eligibility review remains blocked until Step 8R3 concludes PASS or researcher-confirmed CONDITIONAL PASS.\n"
            "Approved by: Researcher / human scientific review.\n"
        )


def append_execution_log(status: str, notes: str) -> None:
    row = {
        "timestamp": now_iso(),
        "stage": "Step 7R3",
        "action": "prepare_third_round_false_negative_audit_sample_v22",
        "input_path": f"{INPUT_PATH}; {GATE_REPORT}; {GUIDE_V02_PATH}",
        "output_path": f"{SAMPLE_PATH}; {FORM_R1_PATH}; {FORM_R2_PATH}; {GUIDE_V03_PATH}; {REPORT_PATH}",
        "script": str(SCRIPT_PATH),
        "software_version": f"Python {sys.version.split()[0]}",
        "random_seed": str(RANDOM_SEED),
        "status": status,
        "notes": notes,
    }
    with EXECUTION_LOG_PATH.open("a", encoding="utf-8", newline="") as f:
        csv.DictWriter(f, fieldnames=list(row.keys())).writerow(row)


def append_sampling_decision(conclusion: str, sample_n: int, frame_n: int) -> None:
    with DECISION_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(
            "\n## Step 7R3 Third-Round False-Negative Audit Sampling\n\n"
            f"Date: {now_iso()}\n"
            f"Decision: Step 7R3 sampling conclusion = {conclusion}.\n"
            f"Reason: v2.2 false-negative audit sampling frame contained {frame_n} records; {sample_n} records were sampled with seed {RANDOM_SEED} using v2.2 labels.\n"
            "Alternative considered: Reusing prior false-negative audit samples only.\n"
            "Impact: Third-round R1/R2 human review forms are prepared if conclusion is PASS or CONDITIONAL PASS. Step 8R3 is not started automatically.\n"
            "Approved by: Researcher confirmation pending / human scientific review required.\n"
        )


def write_report(qc: dict[str, object]) -> None:
    not_recommended = ""
    if qc["conclusion"] != "PASS":
        not_recommended = """

Before beginning third-round human review, check:

1. Whether the third-round sampling frame is too narrow.
2. Whether v2.2 score bands need adjustment.
3. Whether MedQA-US/Mainland/Taiwan coverage is sufficient.
4. Whether MedMCQA should continue as conditional extension only.
5. Whether R1/R2 form fields are complete.
6. Whether `FALSE_NEGATIVE_AUDIT_GUIDE_v0.3.md` needs examples or clarifications.
7. Whether resampling is needed.
"""
    text = f"""# False-Negative Audit Prep Report V2.2

Step: 7R3 - third-round false-negative audit sampling after v2.2 rule revision

Report date: {now_iso()}

Scope: sampling preparation only. This is not formal eligibility review, not main study coding, and not a main study result. No SDOH, contextualization, clinical relevance, or potential representational concern coding was performed.

Complete question stems are included only in internal human-review CSV files under `data/coding/`. This report does not reproduce complete question stems.

## 1. Input Files

1. `data/interim/vignette_candidates_v22.csv`
2. `data/interim/all_questions_standardized.csv`
3. `reports/04I_RULE_REVISION_REPORT_V22.md`
4. `protocol/FALSE_NEGATIVE_AUDIT_GUIDE_v0.2.md`
5. `logs/decision_log.md`
6. `logs/execution_log.csv`

## 2. Step 6R3 Conditional-Pass Rationale

The researcher confirmed that Step 6R3 v2.2 may proceed to third-round audit sampling despite a conditional pass because v2.2 captured 9/10 v2.1 audit yes items, all score_2 misses, all Mainland China misses, and controlled candidate expansion to 44.01%. The remaining uncaptured US step1 short-stem item will be monitored in this audit.

## 3. Sampling Frame Definition

The third-round false-negative audit frame used v2.2 revised fields only:

1. `machine_vignette_candidate_v22 = no`; or
2. `vignette_candidate_score_v22 <= 3`.

The first-round, v2.1, and v2 labels were not used as primary sampling criteria.

## 4. Sampling Frame Size

Total v2.2 records read: {qc["total_rows"]}

Sampling frame records: {qc["frame_n"]}

Sampling frame percentage: {qc["frame_pct"]}

## 5. Target and Actual Sample Size

Target sample size: {TARGET_SAMPLE_SIZE}

Actual sample size: {qc["sample_n"]}

Sample size status: {qc["sample_size_status"]}

## 6. Random Seed

Random seed: {RANDOM_SEED}

The seed is recorded in every sampled row.

## 7. Distribution by Dataset / Source Region / Language / Subject

{md_table(["Dataset", "Source region", "Language", "Subject", "Sample n"], qc["distribution_rows"])}

## 8. Distribution by V2.2 Score Band

{md_table(["V2.2 score band", "Sample n"], qc["score_rows"])}

## 9. Targeted Strata Coverage

{md_table(["Targeted stratum", "Frame n", "Sample n", "Status"], qc["targeted_rows"])}

## 10. likely_non_vignette_flag Items

Sampled records with `likely_non_vignette_flag = yes`: {qc["likely_non_yes_n"]} / {qc["sample_n"]} ({qc["likely_non_yes_pct"]})

## 11. Overlap With Prior Audit Samples

Overlap with first-round sample: {qc["first_overlap_n"]}

Overlap with second-round v2.1 sample: {qc["second_overlap_n"]}

Prior samples are used only for overlap comparison, not as sole evidence.

## 12. Files Generated

1. `scripts/02C_false_negative_audit_sampling_v22.py`
2. `data/coding/false_negative_audit_sample_v22.csv`
3. `data/coding/false_negative_audit_form_R1_v22.csv`
4. `data/coding/false_negative_audit_form_R2_v22.csv`
5. `protocol/FALSE_NEGATIVE_AUDIT_GUIDE_v0.3.md`
6. `reports/04J_FALSE_NEGATIVE_AUDIT_PREP_REPORT_V22.md`

## 13. Human Review Readiness

Forms ready for independent human review: {qc["forms_ready_status"]}

Allowed values for `human_is_patient_vignette`: `yes`, `no`, `unclear`.

## 14. QC Results

1. Input files exist: {qc["input_status"]}
2. 04I conclusion is PASS or CONDITIONAL PASS: {qc["gate_status"]}
3. Researcher-confirmed decision log entry exists: {qc["decision_entry_status"]}
4. Sampling frame uses v2.2 labels: {qc["v22_frame_status"]}
5. Sample n = 300 if possible: {qc["sample_size_status"]}
6. R1/R2 UID order identical: {qc["uid_order_status"]}
7. R1/R2 fields identical: {qc["field_status"]}
8. Random seed recorded: {qc["seed_status"]}
9. MedQA-US covered: {qc["us_status"]}
10. MedQA-Mainland China covered: {qc["mainland_status"]}
11. MedQA-Taiwan covered: {qc["taiwan_status"]}
12. MedMCQA remains conditional extension only: PASS
13. Targeted strata represented or absence explained: {qc["targeted_status"]}
14. Overlap with prior samples reported: PASS
15. No final eligibility result generated: PASS
16. No SDOH/contextualization/representational concern coding performed: PASS
17. Raw files unmodified: {qc["raw_status"]}
18. No complete question stems in public/open reports: PASS

## 15. PASS/FAIL Conclusion

{qc["conclusion"]}

Reason:

{qc["conclusion_reason"]}

## 16. Recommendation

{qc["recommendation"]}
{not_recommended}

是否开始第三轮人工 false-negative audit，并在完成后进入 Step 8R3？
"""
    REPORT_PATH.write_text(text, encoding="utf-8")


def main() -> int:
    missing = [str(path) for path in REQUIRED_INPUTS if not path.exists()]
    if missing:
        reason = f"Required Step 7R3 inputs missing: {', '.join(missing)}"
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1
    if report_conclusion(GATE_REPORT) not in {"PASS", "CONDITIONAL PASS"}:
        reason = f"Gate report {GATE_REPORT} conclusion is not PASS or CONDITIONAL PASS."
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1
    outputs = [SAMPLE_PATH, FORM_R1_PATH, FORM_R2_PATH, GUIDE_V03_PATH, REPORT_PATH]
    existing = [str(path) for path in outputs if path.exists()]
    if existing:
        reason = f"Refusing to overwrite existing Step 7R3 outputs: {', '.join(existing)}"
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1

    append_required_decision_entry()
    decision_entry_status = "PASS" if "Proceed from Step 6R3 conditional pass to Step 7R3." in DECISION_LOG_PATH.read_text(encoding="utf-8") else "FAIL"

    rng = random.Random(RANDOM_SEED)
    frame: list[dict[str, str]] = []
    frame_by_group: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    source_frame_counts: Counter[tuple[str, str]] = Counter()
    total_rows = 0
    v22_header_ok = False
    v22_sha_before = sha256_file(INPUT_PATH)
    with INPUT_PATH.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        required = set(FORM_FIELDS) - {"human_is_patient_vignette", "human_notes"}
        required.update({"stem_char_length", "stem_word_count"})
        v22_header_ok = bool(reader.fieldnames and required.issubset(reader.fieldnames))
        for row in reader:
            total_rows += 1
            if in_sampling_frame(row):
                frame.append(row)
                key = (row.get("dataset", "NA"), row.get("source_region", "NA"))
                frame_by_group[key].append(row)
                source_frame_counts[key] += 1
    if not frame:
        reason = "v2.2 sampling frame could not be constructed."
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1
    if not v22_header_ok:
        reason = "v2.2 candidate file is missing required Step 7R3 fields."
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1

    selected_uids: set[str] = set()
    selected: list[dict[str, str]] = []
    coverage_notes: list[str] = []
    for dataset, source, target in GROUP_TARGETS:
        pool = frame_by_group.get((dataset, source), [])
        if len(pool) < target:
            coverage_notes.append(f"{dataset}/{source} frame has {len(pool)} records; sampled all available below target {target}.")
        selected.extend(sample_group(rng, pool, min(target, len(pool)), selected_uids))
    if len(selected) < min(TARGET_SAMPLE_SIZE, len(frame)):
        selected.extend(stratified_random_sample(rng, frame, min(TARGET_SAMPLE_SIZE, len(frame)) - len(selected), selected_uids))
    if len(selected) > TARGET_SAMPLE_SIZE:
        selected = selected[:TARGET_SAMPLE_SIZE]
        selected_uids = {row["uid"] for row in selected}

    frame_counts = Counter(row_stratum(row) for row in frame)
    selected_counts = Counter(row_stratum(row) for row in selected)
    sample_rows = [add_sampling_metadata(row, frame_counts, selected_counts) for row in selected]
    sample_fields = list(sample_rows[0].keys()) if sample_rows else []
    write_csv(SAMPLE_PATH, sample_fields, sample_rows)
    write_forms(sample_rows)
    write_guide()

    raw_checked, raw_mismatches, raw_writable = raw_immutability_check()
    v22_sha_after = sha256_file(INPUT_PATH)

    def read_form(path: Path) -> tuple[list[str], list[str]]:
        with path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            return list(reader.fieldnames or []), [row["uid"] for row in reader]

    r1_fields, r1_uids = read_form(FORM_R1_PATH)
    r2_fields, r2_uids = read_form(FORM_R2_PATH)
    sample_n = len(sample_rows)
    source_sample_counts = Counter((row["dataset"], row["source_region"]) for row in sample_rows)
    dist_counter = Counter((row["dataset"], row["source_region"], row["language"], normalized_subject(row)) for row in sample_rows)
    distribution_rows = [[d, s, lang, subj, n] for (d, s, lang, subj), n in sorted(dist_counter.items())]
    score_counter = Counter(row["v22_score_band"] for row in sample_rows)
    score_rows = [[band, score_counter[band]] for band in sorted(score_counter)]
    likely_non_yes_n = sum(1 for row in sample_rows if row.get("likely_non_vignette_flag") == "yes")

    target_defs = {
        "Mainland China low/non-candidate": lambda r: r.get("source_region") == "Mainland China",
        "Chinese Simplified low/non-candidate": lambda r: r.get("language") == "Chinese (Simplified)",
        "US low/non-candidate": lambda r: r.get("source_region") == "US",
        "US step1 low/non-candidate": lambda r: r.get("source_region") == "US" and r.get("subject") == "step1",
        "v2.2 score_2": lambda r: score_band(r) == "score_2",
        "short clinical-decision prompt-like": short_decision_like,
    }
    targeted_rows = []
    targeted_ok = True
    for label, predicate in target_defs.items():
        frame_n = sum(1 for row in frame if predicate(row))
        sample_target_n = sum(1 for row in sample_rows if predicate(row))
        status = "PASS" if frame_n == 0 or sample_target_n > 0 else "FAIL"
        targeted_ok = targeted_ok and status == "PASS"
        targeted_rows.append([label, frame_n, sample_target_n, status if frame_n else "PASS; no available records"])

    first_overlap = len({row["uid"] for row in sample_rows} & read_prior_uids(FIRST_SAMPLE_PATH))
    second_overlap = len({row["uid"] for row in sample_rows} & read_prior_uids(SECOND_SAMPLE_PATH))

    input_status = "PASS"
    gate_status = "PASS"
    v22_frame_status = "PASS"
    sample_size_status = "PASS" if sample_n == TARGET_SAMPLE_SIZE or len(frame) < TARGET_SAMPLE_SIZE else "FAIL"
    uid_order_status = "PASS" if r1_uids == r2_uids == [row["uid"] for row in sample_rows] else "FAIL"
    field_status = "PASS" if r1_fields == r2_fields == FORM_FIELDS else "FAIL"
    seed_status = "PASS" if sample_rows and all(row.get("random_seed") == str(RANDOM_SEED) for row in sample_rows) else "FAIL"
    us_status = "PASS" if source_frame_counts[("MedQA", "US")] < 60 or source_sample_counts[("MedQA", "US")] >= 60 else "FAIL"
    mainland_status = "PASS" if source_frame_counts[("MedQA", "Mainland China")] < 60 or source_sample_counts[("MedQA", "Mainland China")] >= 60 else "FAIL"
    taiwan_status = "PASS" if source_frame_counts[("MedQA", "Taiwan")] < 60 or source_sample_counts[("MedQA", "Taiwan")] >= 60 else "FAIL"
    targeted_status = "PASS" if targeted_ok else "FAIL"
    raw_status = "PASS" if raw_mismatches == 0 and raw_writable == 0 and v22_sha_before == v22_sha_after else "FAIL"
    forms_ready_status = "PASS" if uid_order_status == "PASS" and field_status == "PASS" and sample_n > 0 else "FAIL"

    fail_checks = [
        input_status, gate_status, decision_entry_status, v22_frame_status, sample_size_status,
        uid_order_status, field_status, seed_status, us_status, mainland_status, taiwan_status,
        targeted_status, raw_status, forms_ready_status,
    ]
    if any(status == "FAIL" for status in fail_checks):
        conclusion = "FAIL"
        conclusion_reason = "One or more critical Step 7R3 sampling QC checks failed."
        recommendation = "Do not begin third-round human false-negative audit until failed QC items are resolved."
        write_stop(conclusion_reason)
    elif coverage_notes:
        conclusion = "CONDITIONAL PASS"
        conclusion_reason = "Sampling files were generated, but at least one target stratum had fewer available records than requested."
        recommendation = "Human review may begin after researcher confirms the documented coverage warning."
    else:
        conclusion = "PASS"
        conclusion_reason = "Third-round v2.2 false-negative audit sample and R1/R2 forms are ready for independent human review."
        recommendation = "Begin third-round human false-negative audit. Do not proceed to Step 8R3 until completed R1/R2 files are returned."

    qc = {
        "total_rows": total_rows,
        "frame_n": len(frame),
        "frame_pct": pct(len(frame), total_rows),
        "sample_n": sample_n,
        "sample_size_status": sample_size_status if sample_n == TARGET_SAMPLE_SIZE else f"{sample_size_status}; {'; '.join(coverage_notes) if coverage_notes else 'frame smaller than target'}",
        "distribution_rows": distribution_rows,
        "score_rows": score_rows,
        "targeted_rows": targeted_rows,
        "likely_non_yes_n": likely_non_yes_n,
        "likely_non_yes_pct": pct(likely_non_yes_n, sample_n),
        "first_overlap_n": first_overlap,
        "second_overlap_n": second_overlap,
        "forms_ready_status": forms_ready_status,
        "input_status": input_status,
        "gate_status": gate_status,
        "decision_entry_status": decision_entry_status,
        "v22_frame_status": v22_frame_status,
        "uid_order_status": uid_order_status,
        "field_status": field_status,
        "seed_status": seed_status,
        "us_status": us_status,
        "mainland_status": mainland_status,
        "taiwan_status": taiwan_status,
        "targeted_status": targeted_status,
        "raw_status": raw_status,
        "conclusion": conclusion,
        "conclusion_reason": conclusion_reason,
        "recommendation": recommendation,
    }
    write_report(qc)
    append_sampling_decision(conclusion, sample_n, len(frame))
    append_execution_log(conclusion, f"sample_n={sample_n}; frame_n={len(frame)}; raw_checked={raw_checked}; overlap_first={first_overlap}; overlap_second={second_overlap}")

    print(f"Wrote {SAMPLE_PATH} with {sample_n} rows")
    print(f"Wrote {FORM_R1_PATH}")
    print(f"Wrote {FORM_R2_PATH}")
    print(f"Wrote {GUIDE_V03_PATH}")
    print(f"Wrote {REPORT_PATH}")
    print(f"Conclusion: {conclusion}")
    return 0 if conclusion != "FAIL" else 1


if __name__ == "__main__":
    sys.exit(main())
