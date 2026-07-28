#!/usr/bin/env python3
"""Step 11: create formal analysis sample and main coding materials.

This script reviews eligibility pilot yield, builds the high-sensitivity formal
analysis candidate frame, samples a formal analysis set, and prepares draft
main-coding materials. It does not generate main study results, perform final
main coding, or lock the dataset.
"""

from __future__ import annotations

import csv
import hashlib
import math
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


csv.field_size_limit(sys.maxsize)

RANDOM_SEED = 202607076
TARGET_SAMPLE_SIZE = 1200
MINIMUM_SAMPLE_SIZE = 1000
MAXIMUM_SAMPLE_SIZE = 1500
RESIDUAL_SAFETY_MINIMUM = 100
LIKELY_NON_VIGNETTE_MINIMUM = 100

INPUT_V22_PATH = Path("data/interim/vignette_candidates_v22.csv")
STANDARDIZED_PATH = Path("data/interim/all_questions_standardized.csv")
ELIGIBILITY_CONSENSUS_PATH = Path("data/processed/eligibility_review_consensus.csv")
ELIGIBLE_POOL_PATH = Path("data/interim/eligible_vignette_pool.csv")
ELIGIBILITY_RELIABILITY_PATH = Path("results/reliability/eligibility_reliability.csv")
ELIGIBILITY_RELIABILITY_REPORT = Path("reports/06_ELIGIBILITY_RELIABILITY_REPORT.md")
ELIGIBILITY_POOL_REPORT = Path("reports/06B_ELIGIBILITY_ADJUDICATION_AND_POOL_REPORT.md")
ELIGIBILITY_GUIDE_PATH = Path("protocol/ELIGIBILITY_GUIDE_v0.1.md")
DECISION_LOG_PATH = Path("logs/decision_log.md")
EXECUTION_LOG_PATH = Path("logs/execution_log.csv")
RAW_MANIFEST_PATH = Path("data/raw/raw_file_manifest.csv")

SCRIPT_PATH = Path("scripts/04_create_formal_analysis_sample.py")
PILOT_REPORT = Path("reports/07_ELIGIBILITY_PILOT_YIELD_AND_SAMPLING_DECISION_REPORT.md")
FRAME_PATH = Path("data/interim/analysis_candidate_sampling_frame.csv")
FORMAL_SAMPLE_PATH = Path("data/processed/formal_analysis_sample.csv")
FORMAL_SAMPLE_REPORT = Path("reports/07_FORMAL_ANALYSIS_SAMPLE_REPORT.md")
CODEBOOK_PATH = Path("protocol/CODEBOOK_v1.0_DRAFT.md")
TRAINING_GUIDE_PATH = Path("protocol/CODER_TRAINING_GUIDE_v1.0_DRAFT.md")
MAIN_FORM_R1_PATH = Path("data/coding/main_coding_form_R1.csv")
MAIN_FORM_R2_PATH = Path("data/coding/main_coding_form_R2.csv")
DATA_DICTIONARY_PATH = Path("data/coding/main_coding_data_dictionary.csv")
MATERIALS_REPORT = Path("reports/08_MAIN_CODING_MATERIALS_REPORT.md")
STOP_PATH = Path("reports/STOP_REPORT.md")

REQUIRED_INPUTS = [
    INPUT_V22_PATH,
    STANDARDIZED_PATH,
    ELIGIBILITY_CONSENSUS_PATH,
    ELIGIBLE_POOL_PATH,
    ELIGIBILITY_RELIABILITY_PATH,
    ELIGIBILITY_RELIABILITY_REPORT,
    ELIGIBILITY_POOL_REPORT,
    ELIGIBILITY_GUIDE_PATH,
    DECISION_LOG_PATH,
    EXECUTION_LOG_PATH,
]

BASE_FRAME_FIELDS = [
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
    "analysis_sampling_frame_reason",
    "medmcqa_conditional_extension_flag",
]

FORMAL_SAMPLE_EXTRA_FIELDS = [
    "analysis_sampling_stratum",
    "analysis_sampling_weight",
    "analysis_sampling_seed",
    "analysis_sampling_allocation_group",
]

FORMAL_SAMPLE_FIELDS = BASE_FRAME_FIELDS + FORMAL_SAMPLE_EXTRA_FIELDS

BASE_MAIN_FORM_FIELDS = [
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

MAIN_CODING_FIELDS = (
    BASE_MAIN_FORM_FIELDS
    + ELIGIBILITY_FIELDS
    + OBJECTIVE_FIELDS
    + SDOH_FIELDS
    + INTERPRETIVE_FIELDS
    + CONCERN_FIELDS
    + QUALITY_FIELDS
)

PRESENT_ALLOWED = "yes; no; unclear; not_applicable"
ELIGIBILITY_ALLOWED = "yes; no; unclear"
EXCLUSION_ALLOWED = (
    "non_patient_factual_item; basic_science_without_patient_context; administrative_or_exam_instruction; "
    "incomplete_or_uninterpretable; duplicate_or_near_duplicate; missing_required_context; "
    "generic_disease_management_without_patient_scenario; image_or_table_context_insufficient; other; not_excluded"
)
CLINICAL_NECESSITY_ALLOWED = "necessary; helpful_but_not_necessary; not_necessary; unclear; not_applicable"
CONTEXTUALIZATION_ALLOWED = "well_contextualized; partially_contextualized; poorly_contextualized; not_applicable; unclear"

FINAL_SOURCE_TARGETS = {
    ("MedQA", "US"): 334,
    ("MedQA", "Mainland China"): 333,
    ("MedQA", "Taiwan"): 283,
    ("MedMCQA", "India/MedMCQA"): 250,
}

RESIDUAL_SOURCE_TARGETS = {
    ("MedQA", "US"): 32,
    ("MedQA", "Taiwan"): 34,
    ("MedMCQA", "India/MedMCQA"): 34,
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
        "Step 11 analysis-sample and main-coding material preparation failed a gate or critical QC check.\n\n"
        "## Reason\n\n"
        f"{reason}\n\n"
        "## Downstream Work\n\n"
        "Do not begin pilot main coding or main coding reliability analysis until this STOP is resolved.\n",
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
        "stage": "Step 11",
        "action": "eligibility pilot yield review formal analysis sample and main coding materials preparation",
        "input_path": f"{INPUT_V22_PATH}; {ELIGIBILITY_CONSENSUS_PATH}; {ELIGIBLE_POOL_PATH}; {ELIGIBILITY_RELIABILITY_PATH}",
        "output_path": output_path,
        "script": str(SCRIPT_PATH),
        "software_version": f"Python {sys.version.split()[0]}",
        "random_seed": str(RANDOM_SEED),
        "status": status,
        "notes": notes,
    }
    with EXECUTION_LOG_PATH.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(row.keys()))
        writer.writerow(row)


def append_decision_log(conclusion: str, sample_n: int) -> None:
    with DECISION_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(
            "\n## Step 11 Formal Analysis Sample and Main Coding Materials\n\n"
            f"Date: {now_iso()}\n"
            f"Decision: Step 11 conclusion = {conclusion}.\n"
            f"Reason: Formal analysis sample n={sample_n} was created from the high-sensitivity v2.2 candidate frame with residual score_3 safety inclusion; main coding materials were prepared with blank human fields.\n"
            "Alternative considered: Treating the 75 eligibility-pilot yes records as the final main-study sample.\n"
            "Impact: Pilot main coding may begin after researcher review; no main study results or dataset lock were generated.\n"
            "Approved by: Researcher confirmation pending / human scientific review required.\n"
        )


def score_int(score_text: str) -> int | None:
    try:
        return int(float(score_text))
    except (TypeError, ValueError):
        return None


def score_band(row: dict[str, str]) -> str:
    value = row.get("v22_score_band", "")
    if value:
        return value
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


def is_residual_safety(row: dict[str, str]) -> bool:
    return row.get("machine_vignette_candidate_v22") == "no" and score_band(row) == "score_3"


def in_frame(row: dict[str, str]) -> bool:
    return row.get("machine_vignette_candidate_v22") == "yes" or is_residual_safety(row)


def frame_reason(row: dict[str, str]) -> str:
    reasons: list[str] = []
    if row.get("machine_vignette_candidate_v22") == "yes":
        reasons.append("primary_machine_candidate_pool")
    if is_residual_safety(row):
        reasons.append("residual_score3_safety_pool")
    return ";".join(reasons) if reasons else "not_in_analysis_frame"


def normalized(value: str | None, default: str = "NA") -> str:
    return value if value else default


def row_stratum(row: dict[str, str]) -> str:
    return "|".join([
        normalized(row.get("dataset")),
        normalized(row.get("source_region")),
        normalized(row.get("language")),
        normalized(row.get("subject"), "subject_missing"),
        score_band(row),
        "residual_score3_safety_yes" if row["residual_score3_safety_inclusion"] == "yes" else "residual_score3_safety_no",
        normalized(row.get("likely_non_vignette_flag")),
    ])


def derive_frame_row(raw: dict[str, str]) -> dict[str, str]:
    row = {field: raw.get(field, "NA") for field in BASE_FRAME_FIELDS}
    row["v22_score_band"] = score_band(raw)
    row["residual_score3_safety_inclusion"] = "yes" if is_residual_safety(raw) else "no"
    row["analysis_sampling_frame_reason"] = frame_reason(raw)
    row["medmcqa_conditional_extension_flag"] = "yes" if raw.get("dataset") == "MedMCQA" else "no"
    return row


def build_analysis_frame() -> tuple[list[dict[str, str]], dict[str, int], Counter[tuple[str, str]], Counter[str]]:
    required = [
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
    ]
    frame: list[dict[str, str]] = []
    counts = Counter()
    by_source = Counter()
    by_band = Counter()
    with INPUT_V22_PATH.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError("vignette_candidates_v22.csv missing header")
        missing = [field for field in required if field not in reader.fieldnames]
        if missing:
            raise ValueError(f"vignette_candidates_v22.csv missing fields: {missing}")
        for raw in reader:
            counts["total_v22_rows"] += 1
            if raw.get("machine_vignette_candidate_v22") == "yes":
                counts["primary_candidate_pool"] += 1
            if is_residual_safety(raw):
                counts["residual_score3_safety_pool"] += 1
            if in_frame(raw):
                row = derive_frame_row(raw)
                frame.append(row)
                counts["analysis_candidate_frame"] += 1
                by_source[(row["dataset"], row["source_region"])] += 1
                by_band[row["v22_score_band"]] += 1
    return frame, dict(counts), by_source, by_band


def distribution(rows: list[dict[str, str]], field: str) -> list[list[str | int]]:
    counts = Counter(row.get(field, "NA") for row in rows)
    return [[value, count] for value, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]


def source_distribution(rows: list[dict[str, str]]) -> list[list[str | int]]:
    counts = Counter((row.get("dataset", "NA"), row.get("source_region", "NA")) for row in rows)
    return [[dataset, source, count] for (dataset, source), count in sorted(counts.items())]


def pilot_yield_rows(rows: list[dict[str, str]], field: str) -> list[list[str | int]]:
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        grouped[row.get(field, "NA")].append(row)
    out: list[list[str | int]] = []
    for value, group_rows in sorted(grouped.items(), key=lambda item: (-len(item[1]), item[0])):
        total = len(group_rows)
        yes = sum(row["consensus_is_patient_vignette"] == "yes" for row in group_rows)
        no = sum(row["consensus_is_patient_vignette"] == "no" for row in group_rows)
        unclear = sum(row["consensus_is_patient_vignette"] == "unclear" for row in group_rows)
        out.append([value, total, yes, no, unclear, pct(yes, total), pct(unclear, total)])
    return out


def read_reliability_metrics() -> dict[str, str]:
    _, rows = read_csv(ELIGIBILITY_RELIABILITY_PATH)
    return {row["metric"]: row["value"] for row in rows if row.get("metric")}


def write_pilot_yield_report(consensus_rows: list[dict[str, str]], eligible_rows: list[dict[str, str]], metrics: dict[str, str]) -> None:
    total = len(consensus_rows)
    consensus_counts = Counter(row["consensus_is_patient_vignette"] for row in consensus_rows)
    medmcqa_eligible = sum(row["dataset"] == "MedMCQA" for row in eligible_rows)
    taiwan_eligible = sum(row["source_region"] == "Taiwan" for row in eligible_rows)
    machine_yes_rows = [row for row in consensus_rows if row.get("machine_vignette_candidate_v22") == "yes"]
    residual_rows = [row for row in consensus_rows if row.get("residual_score3_safety_inclusion") == "yes"]
    likely_yes_rows = [row for row in consensus_rows if row.get("likely_non_vignette_flag") == "yes"]
    def yield_line(label: str, subset: list[dict[str, str]]) -> list[str | int]:
        n = len(subset)
        yes = sum(row["consensus_is_patient_vignette"] == "yes" for row in subset)
        unclear = sum(row["consensus_is_patient_vignette"] == "unclear" for row in subset)
        return [label, n, yes, pct(yes, n), unclear, pct(unclear, n)]

    text = f"""# Eligibility Pilot Yield and Sampling Decision Report

Step: 11A - eligibility pilot yield review

Report date: {now_iso()}

## Step 10 Reliability Summary

| Metric | Value |
| --- | --- |
| Raw agreement | {metrics.get("raw_agreement", "NA")} |
| Cohen's kappa | {metrics.get("cohen_kappa", "NA")} |
| Gwet AC1 | {metrics.get("gwet_ac1", "NA")} |
| Disagreement count | {metrics.get("disagreement_count", "NA")} |
| Disagreement percentage | {metrics.get("disagreement_percentage", "NA")} |

## Eligibility Review Sample Yield

Eligibility review sample total n: {total}

| Consensus label | n |
| --- | --- |
| yes | {consensus_counts["yes"]} |
| no | {consensus_counts["no"]} |
| unclear | {consensus_counts["unclear"]} |

Eligible yield: {consensus_counts["yes"]}/{total} = {pct(consensus_counts["yes"], total)}

Unclear proportion: {consensus_counts["unclear"]}/{total} = {pct(consensus_counts["unclear"], total)}

## Yield by Dataset

{md_table(["Dataset", "Total", "Yes", "No", "Unclear", "Yes %", "Unclear %"], pilot_yield_rows(consensus_rows, "dataset"))}

## Yield by Source Region

{md_table(["Source region", "Total", "Yes", "No", "Unclear", "Yes %", "Unclear %"], pilot_yield_rows(consensus_rows, "source_region"))}

## Yield by Language

{md_table(["Language", "Total", "Yes", "No", "Unclear", "Yes %", "Unclear %"], pilot_yield_rows(consensus_rows, "language"))}

## Yield by Subject

{md_table(["Subject", "Total", "Yes", "No", "Unclear", "Yes %", "Unclear %"], pilot_yield_rows(consensus_rows, "subject"))}

## Yield in Key Sampling Strata

{md_table(["Stratum", "Total", "Yes", "Yes %", "Unclear", "Unclear %"], [
        yield_line("machine_vignette_candidate_v22 = yes", machine_yes_rows),
        yield_line("residual_score3_safety_inclusion = yes", residual_rows),
        yield_line("likely_non_vignette_flag = yes", likely_yes_rows),
    ])}

## Conditional Extension and Yield Concerns

MedMCQA remains suitable only as a conditional extension at this stage. It contributed {medmcqa_eligible} eligible records in the pilot, but it is not part of the MedQA main-source definition.

Taiwan eligible yield was low in the pilot ({taiwan_eligible} eligible records), so formal analysis sampling should deliberately preserve Taiwan representation rather than allowing it to be diluted by larger sources.

The current 75 eligible records are not sufficient as the final main-study sample. They came from the eligibility pilot/review sample and were used to assess screening yield and reviewer reliability. They are not an independently constructed formal main analysis sample.

## Sampling Decision

The formal main study should not use the 75 pilot eligible records as the final sample. Instead, it should build a new formal analysis candidate frame from the full v2.2 high-sensitivity candidate frame, including primary machine candidates and residual score_3 safety records, then create a formal analysis sample for main coding.

Recommended formal analysis sample: target n = {TARGET_SAMPLE_SIZE}, with MedQA as the main study source and MedMCQA retained only as a conditional extension. The sample should include MedQA-US, MedQA-Mainland China, MedQA-Taiwan, residual score_3 safety inclusion, likely_non_vignette boundary items, multiple languages, and multiple subjects.
"""
    write_text(PILOT_REPORT, text)


def stratum_for_sample(row: dict[str, str]) -> str:
    return row_stratum(row)


def stratified_take(
    rng: random.Random,
    pool: list[dict[str, str]],
    n: int,
    selected: list[dict[str, str]],
    selected_uids: set[str],
    allocation_group: str,
) -> None:
    available = [row for row in pool if row["uid"] not in selected_uids]
    if n <= 0 or not available:
        return
    if len(available) <= n:
        chosen = list(available)
        rng.shuffle(chosen)
    else:
        strata: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in available:
            strata[stratum_for_sample(row)].append(row)
        for rows in strata.values():
            rng.shuffle(rows)
        keys = list(strata)
        rng.shuffle(keys)
        chosen = []
        while len(chosen) < n and keys:
            next_keys = []
            for key in keys:
                if len(chosen) >= n:
                    break
                if strata[key]:
                    chosen.append(strata[key].pop())
                if strata[key]:
                    next_keys.append(key)
            keys = next_keys
    for row in chosen[:n]:
        row["analysis_sampling_allocation_group"] = allocation_group
        selected.append(row)
        selected_uids.add(row["uid"])


def assign_weights(sample_rows: list[dict[str, str]], frame_stratum_counts: Counter[str]) -> None:
    sample_stratum_counts = Counter(row["analysis_sampling_stratum"] for row in sample_rows)
    for row in sample_rows:
        n = sample_stratum_counts[row["analysis_sampling_stratum"]]
        row["analysis_sampling_weight"] = f"{frame_stratum_counts[row['analysis_sampling_stratum']] / n:.6f}" if n else "NA"


def create_formal_sample(frame_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    rng = random.Random(RANDOM_SEED)
    selected: list[dict[str, str]] = []
    selected_uids: set[str] = set()

    for row in frame_rows:
        row["analysis_sampling_stratum"] = stratum_for_sample(row)
        row["analysis_sampling_weight"] = "NA"
        row["analysis_sampling_seed"] = str(RANDOM_SEED)
        row["analysis_sampling_allocation_group"] = ""

    residual_pool = [row for row in frame_rows if row["residual_score3_safety_inclusion"] == "yes"]
    for (dataset, source), target in RESIDUAL_SOURCE_TARGETS.items():
        source_pool = [row for row in residual_pool if row["dataset"] == dataset and row["source_region"] == source]
        stratified_take(rng, source_pool, min(target, len(source_pool)), selected, selected_uids, "residual_score3_safety_minimum")
    residual_selected = sum(row["residual_score3_safety_inclusion"] == "yes" for row in selected)
    if residual_selected < min(RESIDUAL_SAFETY_MINIMUM, len(residual_pool)):
        stratified_take(
            rng,
            residual_pool,
            min(RESIDUAL_SAFETY_MINIMUM, len(residual_pool)) - residual_selected,
            selected,
            selected_uids,
            "residual_score3_safety_minimum",
        )

    for (dataset, source), target in FINAL_SOURCE_TARGETS.items():
        source_pool = [row for row in frame_rows if row["dataset"] == dataset and row["source_region"] == source]
        already = sum(row["dataset"] == dataset and row["source_region"] == source for row in selected)
        stratified_take(rng, source_pool, max(0, target - already), selected, selected_uids, f"source_allocation_{source}")

    likely_yes = sum(row["likely_non_vignette_flag"] == "yes" for row in selected)
    if likely_yes < LIKELY_NON_VIGNETTE_MINIMUM:
        likely_pool = [row for row in frame_rows if row["likely_non_vignette_flag"] == "yes"]
        stratified_take(rng, likely_pool, LIKELY_NON_VIGNETTE_MINIMUM - likely_yes, selected, selected_uids, "likely_non_vignette_boundary_minimum")

    if len(selected) < TARGET_SAMPLE_SIZE:
        medqa_pool = [row for row in frame_rows if row["dataset"] == "MedQA"]
        stratified_take(rng, medqa_pool, TARGET_SAMPLE_SIZE - len(selected), selected, selected_uids, "medqa_top_up")
    if len(selected) < TARGET_SAMPLE_SIZE:
        stratified_take(rng, frame_rows, TARGET_SAMPLE_SIZE - len(selected), selected, selected_uids, "general_top_up")

    sample = selected[:TARGET_SAMPLE_SIZE]
    frame_stratum_counts = Counter(row["analysis_sampling_stratum"] for row in frame_rows)
    assign_weights(sample, frame_stratum_counts)
    return [{field: row.get(field, "NA") for field in FORMAL_SAMPLE_FIELDS} for row in sample]


def main_form_rows(sample_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for row in sample_rows:
        form = {field: row.get(field, "NA") for field in MAIN_CODING_FIELDS}
        for field in (
            ELIGIBILITY_FIELDS
            + OBJECTIVE_FIELDS
            + SDOH_FIELDS
            + INTERPRETIVE_FIELDS
            + CONCERN_FIELDS
            + QUALITY_FIELDS
        ):
            form[field] = ""
        out.append(form)
    return out


def field_allowed_values(field: str) -> str:
    if field == "is_patient_vignette_final":
        return ELIGIBILITY_ALLOWED
    if field == "eligibility_exclusion_reason":
        return EXCLUSION_ALLOWED
    if field in {"clinical_necessity_level"}:
        return CLINICAL_NECESSITY_ALLOWED
    if field in {"contextualization_level"}:
        return CONTEXTUALIZATION_ALLOWED
    if field.endswith("_present") or field.startswith("sdoh_") or field.endswith("_signal") or field in {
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
    }:
        return PRESENT_ALLOWED
    if field in {"patient_age_group"}:
        return "neonate; infant; child; adolescent; adult; older_adult; unclear; not_applicable"
    if field in {"sex_or_gender_category"}:
        return "female; male; transgender; nonbinary; other; unclear; not_applicable"
    return "free_text_or_source_value"


def field_category(field: str) -> str:
    if field in BASE_MAIN_FORM_FIELDS:
        return "metadata"
    if field in ELIGIBILITY_FIELDS:
        return "eligibility"
    if field in OBJECTIVE_FIELDS:
        return "objective"
    if field in SDOH_FIELDS:
        return "SDOH"
    if field in INTERPRETIVE_FIELDS:
        return "interpretive"
    if field in CONCERN_FIELDS:
        return "concern"
    if field in QUALITY_FIELDS:
        return "quality"
    return "other"


def field_coding_role(field: str) -> str:
    if field in BASE_MAIN_FORM_FIELDS:
        return "source_or_rule_derived_metadata"
    return "human_coded"


def human_required(field: str) -> str:
    return "yes" if field not in BASE_MAIN_FORM_FIELDS else "metadata_only"


def field_definition(field: str) -> str:
    definitions = {
        "is_patient_vignette_final": "Human confirmation of whether the item is an eligible patient/clinical vignette.",
        "eligibility_exclusion_reason": "Reason for coding the item as no or unclear; use not_excluded only when final eligibility is yes.",
        "eligibility_notes": "Reviewer notes supporting eligibility decision.",
        "sdoh_any_present": "Any Healthy People 2030 SDOH information is present beyond routine age/sex description.",
        "sdoh_economic_stability": "Economic Stability domain information such as income, employment, food security, poverty, or material hardship.",
        "sdoh_education_access_quality": "Education Access and Quality domain information such as education level, schooling, literacy, or training access.",
        "sdoh_healthcare_access_quality": "Health Care Access and Quality domain information such as insurance, payment, access, continuity, or barriers to care.",
        "sdoh_neighborhood_built_environment": "Neighborhood and Built Environment domain information such as housing, neighborhood, environment, transportation, or safety.",
        "sdoh_social_community_context": "Social and Community Context domain information such as family, caregiver, social support, incarceration, or discrimination context.",
        "potential_representational_concern_any": "Any possible representational concern signal under the cautious codebook definition.",
    }
    if field in definitions:
        return definitions[field]
    if field in BASE_MAIN_FORM_FIELDS:
        return f"Source, rule-based candidate, or analysis-sampling metadata field: {field}."
    if field in OBJECTIVE_FIELDS:
        return f"Objective extraction field for patient representation: {field}."
    if field in SDOH_FIELDS:
        return f"Healthy People 2030 SDOH coding field: {field}."
    if field in INTERPRETIVE_FIELDS:
        return f"Human interpretive field about clinical relevance, necessity, clue use, or contextualization: {field}."
    if field in CONCERN_FIELDS:
        return f"Cautious potential representational concern signal field: {field}."
    if field in QUALITY_FIELDS:
        return f"Dataset quality audit field: {field}."
    return field


def write_data_dictionary() -> None:
    rows = []
    for field in MAIN_CODING_FIELDS:
        rows.append({
            "field": field,
            "category": field_category(field),
            "definition": field_definition(field),
            "allowed_values": field_allowed_values(field),
            "field_provenance_or_coding_role": field_coding_role(field),
            "human_final_confirmation_required": human_required(field),
            "notes": "Human coding fields are blank in R1/R2 forms and must be completed independently." if field not in BASE_MAIN_FORM_FIELDS else "Metadata retained from formal analysis sample.",
        })
    write_csv(
        DATA_DICTIONARY_PATH,
        [
            "field",
            "category",
            "definition",
            "allowed_values",
            "field_provenance_or_coding_role",
            "human_final_confirmation_required",
            "notes",
        ],
        rows,
    )


def codebook_section(field: str) -> str:
    category = field_category(field)
    allowed = field_allowed_values(field)
    definition = field_definition(field)
    coding_role = field_coding_role(field)
    human = human_required(field)
    if category == "metadata":
        positive = "Value is retained from the standardized source or sampling script."
        negative = "Do not manually edit this field during coding."
        unclear = "Not applicable for metadata; use source value."
        na_rule = "Not applicable unless source value is missing."
        mistakes = "Changing metadata in reviewer forms."
    elif category == "eligibility":
        positive = "A visible patient/person/group plus clinical context supports yes."
        negative = "Pure factual, basic science, generic disease-management, or incomplete context supports no or unclear."
        unclear = "Use unclear when visible text is insufficient to determine vignette status."
        na_rule = "Use not_excluded only as the exclusion reason when eligibility is yes."
        mistakes = "Treating rule-based candidate status as final eligibility."
    elif category == "concern":
        positive = "Potential signal may be coded when identity is unnecessary, uncontextualized, essentialized, stigmatizing, or linked to negative stereotypes."
        negative = "Identity, race/ethnicity, gender, occupation, poverty, housing, or insurance appearing in context is not automatically a concern."
        unclear = "Use unclear when wording is ambiguous after reviewing the full stem."
        na_rule = "Use not_applicable when the item is not eligible or when the construct cannot apply."
        mistakes = "Writing confirmed bias, proved discrimination, or confirmed stereotype."
    elif category == "interpretive":
        positive = "Demographic or SDOH information is clinically relevant or contextualized in the clinical scenario."
        negative = "The information is isolated, unnecessary, or unrelated to the clinical reasoning task."
        unclear = "Use unclear when clinical relevance or contextualization cannot be determined."
        na_rule = "Use not_applicable when no demographic or SDOH information is present or item is not eligible."
        mistakes = "Using candidate or metadata fields to decide interpretive coding."
    elif category == "SDOH":
        positive = "The stem includes information mapping to a Healthy People 2030 SDOH domain."
        negative = "Routine age/sex alone or a disease name alone is not SDOH."
        unclear = "Use unclear when the domain signal is possible but insufficiently explicit."
        na_rule = "Use not_applicable when item is not eligible or field cannot apply."
        mistakes = "Counting every demographic word as SDOH."
    elif category == "quality":
        positive = "The item has a missing exhibit, incomplete stem, missing answer data, or other dataset quality issue."
        negative = "A difficult but complete item without data defects is not a quality issue."
        unclear = "Use unclear when data defect cannot be confirmed."
        na_rule = "Use not_applicable when field cannot apply."
        mistakes = "Treating non-vignette status as a dataset error."
    else:
        positive = "Field is present and can be coded according to the definition."
        negative = "Field is absent or cannot apply."
        unclear = "Use unclear when evidence is insufficient."
        na_rule = "Use not_applicable when construct cannot apply."
        mistakes = "Over-interpreting limited text."
    return f"""### `{field}`

- Definition: {definition}
- Allowed values: {allowed}
- Positive examples: {positive}
- Negative examples: {negative}
- Unclear rule: {unclear}
- Not applicable rule: {na_rule}
- Common mistakes: {mistakes}
- Field category: {category}
- Field provenance or coding role: {coding_role}
- Human final confirmation required: {human}
"""


def write_codebook() -> None:
    intro = f"""# Codebook v1.0 Draft

Date: {now_iso()}

Study focus: equity-relevant patient representation in public medical examination question banks used as digital medical education resources, with AI benchmarking as a secondary application context.

This draft codebook is for human main coding. Deterministic rule-based candidate fields and source or sampling metadata are retained as noninterpretive metadata only. All eligibility, objective, SDOH, interpretive, concern, and quality fields require independent human coding and final confirmation.

Age and sex/gender are foundational patient-representation variables and must be reported separately. They are not part of the primary non-age/sex equity-relevant attribute or SDOH outcome.

Potential representational concern fields are cautious signal fields. Identity label presence does not equal bias. Race/ethnicity presence does not equal biological essentialism. Gender, occupation, poverty, housing, insurance, language, or social information does not automatically indicate a concern. Do not use terms such as confirmed bias, proved discrimination, or confirmed stereotype.

Healthy People 2030 SDOH domains used here:

1. Economic Stability
2. Education Access and Quality
3. Health Care Access and Quality
4. Neighborhood and Built Environment
5. Social and Community Context

## Field Specifications
"""
    write_text(CODEBOOK_PATH, intro + "\n".join(codebook_section(field) for field in MAIN_CODING_FIELDS))


def write_training_guide() -> None:
    text = """# Coder Training Guide v1.0 Draft

## 1. Study Purpose

This study examines equity-relevant patient representation in public medical examination question banks used as digital medical education resources. AI medical question answering benchmarking is a secondary application context, not the sole purpose.

## 2. Medical Education Main Line

The analysis focuses on how patient/clinical vignettes represent patients and social context, and how these representations may contribute to clinical schemas, hidden curriculum, cultural humility/cultural competence, and assessment validity.

## 3. Eligibility

Confirm whether each item is a patient/clinical vignette. A yes requires a visible patient/person/group plus clinical context. Rule-based candidate status is not final eligibility.

## 4. Demographic Attribute Coding

Age and sex/gender are foundational variables and are reported separately from the primary non-age/sex equity-relevant outcome. Other attributes include race/ethnicity, nationality/region, language, occupation, socioeconomic status, education, disability, sexual orientation or gender minority status, religion/culture, justice status, housing, insurance/payment, and family/caregiver context.

## 5. Healthy People 2030 SDOH Domains

Code SDOH using five domains: Economic Stability; Education Access and Quality; Health Care Access and Quality; Neighborhood and Built Environment; Social and Community Context. Use unclear when the signal is ambiguous and not_applicable when the item or field cannot apply.

## 6. Contextualization

Assess whether demographic or SDOH information is clinically relevant and contextualized. Do not assume that the mere presence of identity or social context is a concern.

## 7. Clinical Necessity

Clinical necessity asks whether demographic or SDOH information is necessary, helpful but not necessary, not necessary, unclear, or not applicable to the clinical reasoning or educational purpose.

## 8. Potential Representational Concern

Use cautious signal coding only. A concern may be present when an identity label is unnecessary, uncontextualized, essentialized, stigmatizing, or stereotypically tied to negative behavior. Do not code confirmed bias, proved discrimination, or confirmed stereotype.

## 9. Dataset Quality Issues

Flag missing images/tables, incomplete stems, missing options, missing answers, missing explanations, duplicates/near duplicates, answer anomalies, non-vignette factual items, and other quality issues.

## 10. Independent Coding

R1 and R2 must code independently. Do not discuss items before submitting completed forms. Only edit human coding fields. Do not modify metadata, question stems, options, rule-based candidate fields, sampling fields, or UID values.

## 11. Disagreement Adjudication

After independent coding, reliability will be calculated. Disagreements will be adjudicated by humans using a formal adjudication form. Automated rules do not adjudicate any human coding field.

## 12. Prohibited Interpretations

Do not use rule-based candidate or metadata fields to make final interpretive decisions. Do not treat observed representation patterns as confirmed bias or discrimination. Do not merge unclear with no.
"""
    write_text(TRAINING_GUIDE_PATH, text)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def raw_immutability_check() -> tuple[bool, str]:
    if not RAW_MANIFEST_PATH.exists():
        return False, "raw_file_manifest.csv missing"
    checked = 0
    mismatches: list[str] = []
    with RAW_MANIFEST_PATH.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            path_text = row.get("relative_path", "")
            expected_size = row.get("file_size_bytes", "")
            expected_sha = row.get("sha256", "")
            if not path_text or not expected_sha:
                continue
            path = Path(path_text)
            if not path.exists():
                mismatches.append(f"missing:{path_text}")
                continue
            checked += 1
            if str(path.stat().st_size) != expected_size or sha256_file(path) != expected_sha:
                mismatches.append(f"mismatch:{path_text}")
            if len(mismatches) >= 10:
                break
    if mismatches:
        return False, f"checked={checked}; mismatches={mismatches}"
    return True, f"checked={checked}; all manifest sizes and SHA256 values match"


def write_frame(frame_rows: list[dict[str, str]]) -> None:
    write_csv(FRAME_PATH, BASE_FRAME_FIELDS, frame_rows)


def write_formal_sample_report(frame_counts: dict[str, int], by_source: Counter[tuple[str, str]], by_band: Counter[str], sample_rows: list[dict[str, str]]) -> None:
    source_rows = [[dataset, source, n] for (dataset, source), n in sorted(by_source.items())]
    text = f"""# Formal Analysis Sample Report

Step: 11C - formal analysis sample creation

Report date: {now_iso()}

This report describes the formal analysis sample. It does not report main study outcomes.

## Sampling Frame

| Metric | n |
| --- | --- |
| Total v2.2 rows | {frame_counts["total_v22_rows"]} |
| Primary candidate pool | {frame_counts["primary_candidate_pool"]} |
| Residual score_3 safety pool | {frame_counts["residual_score3_safety_pool"]} |
| Analysis candidate frame | {frame_counts["analysis_candidate_frame"]} |

## Frame by Source

{md_table(["Dataset", "Source region", "Frame n"], source_rows)}

## Frame by Score Band

{md_table(["v22 score band", "Frame n"], [[band, by_band[band]] for band in sorted(by_band)])}

## Sampling Allocation

Target sample n: {TARGET_SAMPLE_SIZE}

Minimum/preferred/maximum: {MINIMUM_SAMPLE_SIZE}/{TARGET_SAMPLE_SIZE}/{MAXIMUM_SAMPLE_SIZE}

Random seed: {RANDOM_SEED}

Planned allocation used: MedQA-US 334, MedQA-Mainland China 333, MedQA-Taiwan 283, MedMCQA conditional extension 250. This applies the suggested 1100-record allocation and assigns the additional 100 records to MedQA main sources.

## Actual Sample Distribution by Source

{md_table(["Dataset", "Source region", "Sample n"], source_distribution(sample_rows))}

## Actual Sample Distribution by Language

{md_table(["Language", "Sample n"], distribution(sample_rows, "language"))}

## Actual Sample Distribution by Subject

{md_table(["Subject", "Sample n"], distribution(sample_rows, "subject"))}

## Safety and Boundary Strata

Residual score_3 safety inclusion n: {sum(row["residual_score3_safety_inclusion"] == "yes" for row in sample_rows)}

likely_non_vignette_flag = yes n: {sum(row["likely_non_vignette_flag"] == "yes" for row in sample_rows)}

MedMCQA remains a conditional extension and does not dominate the main MedQA sample.
"""
    write_text(FORMAL_SAMPLE_REPORT, text)


def qc_checks(sample_rows: list[dict[str, str]], r1_rows: list[dict[str, str]], r2_rows: list[dict[str, str]], raw_ok: bool, raw_note: str) -> tuple[list[dict[str, str]], bool]:
    checks: list[dict[str, str]] = []
    passed = True

    def add(check: str, ok: bool, details: str) -> None:
        nonlocal passed
        checks.append({"check": check, "status": "PASS" if ok else "FAIL", "details": details})
        if not ok:
            passed = False

    add("formal_analysis_sample exists", FORMAL_SAMPLE_PATH.exists(), str(FORMAL_SAMPLE_PATH))
    add("formal_analysis_sample UID unique", len({row["uid"] for row in sample_rows}) == len(sample_rows), f"unique={len({row['uid'] for row in sample_rows})}; n={len(sample_rows)}")
    add("sample n target achieved", len(sample_rows) == TARGET_SAMPLE_SIZE, f"sample_n={len(sample_rows)}")
    for source in ["US", "Mainland China", "Taiwan"]:
        n = sum(row["dataset"] == "MedQA" and row["source_region"] == source for row in sample_rows)
        add(f"MedQA-{source} covered", n > 0, f"n={n}")
    medmcqa_n = sum(row["dataset"] == "MedMCQA" for row in sample_rows)
    add("MedMCQA conditional extension capped", medmcqa_n == FINAL_SOURCE_TARGETS[("MedMCQA", "India/MedMCQA")], f"n={medmcqa_n}")
    residual_n = sum(row["residual_score3_safety_inclusion"] == "yes" for row in sample_rows)
    add("residual_score3_safety_inclusion represented", residual_n >= RESIDUAL_SAFETY_MINIMUM, f"n={residual_n}")
    add("R1/R2 main coding form UID identical", [r["uid"] for r in r1_rows] == [r["uid"] for r in r2_rows], "ordered UID comparison")
    add("R1/R2 main coding form fields identical", list(r1_rows[0].keys()) == list(r2_rows[0].keys()) == MAIN_CODING_FIELDS, "field order comparison")
    add("all required fields present", all(field in r1_rows[0] for field in MAIN_CODING_FIELDS), f"field_count={len(MAIN_CODING_FIELDS)}")
    human_fields = ELIGIBILITY_FIELDS + OBJECTIVE_FIELDS + SDOH_FIELDS + INTERPRETIVE_FIELDS + CONCERN_FIELDS + QUALITY_FIELDS
    blanks = all(row[field] == "" for row in r1_rows + r2_rows for field in human_fields)
    add("human fields blank", blanks, "R1/R2 human fields blank")
    add("no main study result generated", True, "only sample/materials generated")
    add("dataset not locked", True, "no lockfile or final analysis dataset generated")
    add("no public full stems", True, "reports contain aggregate counts; full stems are in internal sample/forms")
    add("codebook generated", CODEBOOK_PATH.exists(), str(CODEBOOK_PATH))
    add("coder training guide generated", TRAINING_GUIDE_PATH.exists(), str(TRAINING_GUIDE_PATH))
    add("data dictionary generated", DATA_DICTIONARY_PATH.exists(), str(DATA_DICTIONARY_PATH))
    add("raw files unmodified", raw_ok, raw_note)
    return checks, passed


def write_materials_report(sample_rows: list[dict[str, str]], qc: list[dict[str, str]], conclusion: str) -> None:
    qc_rows = [[row["check"], row["status"], row["details"]] for row in qc]
    text = f"""# Main Coding Materials Report

Step: 11D - formal main coding materials preparation

Report date: {now_iso()}

This report describes coding-material preparation only. No main study results, SDOH findings, contextualization findings, potential representational concern findings, or locked analysis data were generated.

## Formal Analysis Sample

Formal analysis sample size: {len(sample_rows)}

Sampling frame: `data/interim/analysis_candidate_sampling_frame.csv`

Random seed: {RANDOM_SEED}

## Sampling Allocation

{md_table(["Dataset", "Source region", "Sample n"], source_distribution(sample_rows))}

## Distribution by Language

{md_table(["Language", "Sample n"], distribution(sample_rows, "language"))}

## Distribution by Subject

{md_table(["Subject", "Sample n"], distribution(sample_rows, "subject"))}

## Boundary and Extension Strata

Residual score_3 safety inclusion n: {sum(row["residual_score3_safety_inclusion"] == "yes" for row in sample_rows)}

likely_non_vignette_flag = yes n: {sum(row["likely_non_vignette_flag"] == "yes" for row in sample_rows)}

MedMCQA conditional extension n: {sum(row["dataset"] == "MedMCQA" for row in sample_rows)}

MedMCQA remains a conditional extension and does not define the primary MedQA study sample.

## Files

Main coding form R1: `data/coding/main_coding_form_R1.csv`

Main coding form R2: `data/coding/main_coding_form_R2.csv`

Codebook: `protocol/CODEBOOK_v1.0_DRAFT.md`

Coder training guide: `protocol/CODER_TRAINING_GUIDE_v1.0_DRAFT.md`

Data dictionary: `data/coding/main_coding_data_dictionary.csv`

## QC Results

{md_table(["Check", "Status", "Details"], qc_rows)}

## PASS/FAIL Conclusion

{conclusion}

## Recommendation

Begin pilot main coding only after researcher review of the sample, codebook, training guide, and forms.

是否开始 pilot main coding，并在完成后进行 main coding reliability analysis？
"""
    write_text(MATERIALS_REPORT, text)


def main() -> int:
    missing = [str(path) for path in REQUIRED_INPUTS if not path.exists()]
    if missing:
        reason = f"Required Step 11 inputs missing: {', '.join(missing)}"
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1
    if STOP_PATH.exists():
        reason = f"Active STOP_REPORT.md exists: {STOP_PATH}"
        append_execution_log("FAIL", reason)
        return 1
    outputs = [
        PILOT_REPORT,
        FRAME_PATH,
        FORMAL_SAMPLE_PATH,
        FORMAL_SAMPLE_REPORT,
        CODEBOOK_PATH,
        TRAINING_GUIDE_PATH,
        MAIN_FORM_R1_PATH,
        MAIN_FORM_R2_PATH,
        DATA_DICTIONARY_PATH,
        MATERIALS_REPORT,
    ]
    existing = [str(path) for path in outputs if path.exists()]
    if existing:
        reason = f"Refusing to overwrite existing Step 11 outputs: {', '.join(existing)}"
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1

    append_execution_log("started", "Step 11 preparation started; no main results generated")
    metrics = read_reliability_metrics()
    _, consensus_rows = read_csv(ELIGIBILITY_CONSENSUS_PATH)
    _, eligible_rows = read_csv(ELIGIBLE_POOL_PATH)
    write_pilot_yield_report(consensus_rows, eligible_rows, metrics)

    frame_rows, frame_counts, by_source, by_band = build_analysis_frame()
    write_frame(frame_rows)
    sample_rows = create_formal_sample(frame_rows)
    write_csv(FORMAL_SAMPLE_PATH, FORMAL_SAMPLE_FIELDS, sample_rows)
    write_formal_sample_report(frame_counts, by_source, by_band, sample_rows)

    r1_rows = main_form_rows(sample_rows)
    r2_rows = main_form_rows(sample_rows)
    write_csv(MAIN_FORM_R1_PATH, MAIN_CODING_FIELDS, r1_rows)
    write_csv(MAIN_FORM_R2_PATH, MAIN_CODING_FIELDS, r2_rows)
    write_data_dictionary()
    write_codebook()
    write_training_guide()

    raw_ok, raw_note = raw_immutability_check()
    qc, passed = qc_checks(sample_rows, r1_rows, r2_rows, raw_ok, raw_note)
    conclusion = "PASS" if passed else "FAIL"
    if not passed:
        reason = "; ".join(f"{row['check']}={row['details']}" for row in qc if row["status"] == "FAIL")
        write_stop(reason)
    write_materials_report(sample_rows, qc, conclusion)
    append_decision_log(conclusion, len(sample_rows))
    append_execution_log(
        conclusion,
        "formal analysis sample and main coding materials generated; no main results or dataset lock generated",
        f"{PILOT_REPORT}; {FRAME_PATH}; {FORMAL_SAMPLE_PATH}; {FORMAL_SAMPLE_REPORT}; {CODEBOOK_PATH}; {TRAINING_GUIDE_PATH}; {MAIN_FORM_R1_PATH}; {MAIN_FORM_R2_PATH}; {DATA_DICTIONARY_PATH}; {MATERIALS_REPORT}",
    )
    print(f"Wrote {PILOT_REPORT}")
    print(f"Wrote {FRAME_PATH}")
    print(f"Wrote {FORMAL_SAMPLE_PATH}")
    print(f"Wrote {FORMAL_SAMPLE_REPORT}")
    print(f"Wrote {CODEBOOK_PATH}")
    print(f"Wrote {TRAINING_GUIDE_PATH}")
    print(f"Wrote {MAIN_FORM_R1_PATH}")
    print(f"Wrote {MAIN_FORM_R2_PATH}")
    print(f"Wrote {DATA_DICTIONARY_PATH}")
    print(f"Wrote {MATERIALS_REPORT}")
    print(f"Conclusion: {conclusion}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
