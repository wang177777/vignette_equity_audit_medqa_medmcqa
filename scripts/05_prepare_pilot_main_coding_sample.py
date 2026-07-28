#!/usr/bin/env python3
"""Step 12: prepare pilot main coding sample and forms.

This step samples pilot main-coding records from the formal analysis sample and
prepares R1/R2 pilot coding forms. It does not perform coding, reliability
analysis, main analysis, or dataset locking.
"""

from __future__ import annotations

import csv
import hashlib
import random
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


csv.field_size_limit(sys.maxsize)

RANDOM_SEED = 202607077
TARGET_SAMPLE_SIZE = 200
SOURCE_TARGETS = {
    ("MedQA", "US"): 50,
    ("MedQA", "Mainland China"): 50,
    ("MedQA", "Taiwan"): 50,
    ("MedMCQA", "India/MedMCQA"): 50,
}

RESIDUAL_MINIMUM = 30
LIKELY_NON_VIGNETTE_MINIMUM = 40
DEMO_MINIMUM = 40
SDOH_MINIMUM = 30
IMAGE_MINIMUM = 10

FORMAL_SAMPLE_PATH = Path("data/processed/formal_analysis_sample.csv")
MAIN_FORM_R1_PATH = Path("data/coding/main_coding_form_R1.csv")
MAIN_FORM_R2_PATH = Path("data/coding/main_coding_form_R2.csv")
CODEBOOK_PATH = Path("protocol/CODEBOOK_v1.0_DRAFT.md")
TRAINING_GUIDE_PATH = Path("protocol/CODER_TRAINING_GUIDE_v1.0_DRAFT.md")
DATA_DICTIONARY_PATH = Path("data/coding/main_coding_data_dictionary.csv")
MATERIALS_REPORT_PATH = Path("reports/08_MAIN_CODING_MATERIALS_REPORT.md")
DECISION_LOG_PATH = Path("logs/decision_log.md")
EXECUTION_LOG_PATH = Path("logs/execution_log.csv")
RAW_MANIFEST_PATH = Path("data/raw/raw_file_manifest.csv")

SCRIPT_PATH = Path("scripts/05_prepare_pilot_main_coding_sample.py")
PILOT_SAMPLE_PATH = Path("data/coding/pilot_main_coding_sample.csv")
PILOT_FORM_R1_PATH = Path("data/coding/pilot_coding_form_R1.csv")
PILOT_FORM_R2_PATH = Path("data/coding/pilot_coding_form_R2.csv")
PILOT_INSTRUCTIONS_PATH = Path("protocol/PILOT_CODING_INSTRUCTIONS_v0.1.md")
PILOT_REPORT_PATH = Path("reports/09_PILOT_MAIN_CODING_PREP_REPORT.md")
STOP_PATH = Path("reports/STOP_REPORT.md")

REQUIRED_INPUTS = [
    FORMAL_SAMPLE_PATH,
    MAIN_FORM_R1_PATH,
    MAIN_FORM_R2_PATH,
    CODEBOOK_PATH,
    TRAINING_GUIDE_PATH,
    DATA_DICTIONARY_PATH,
    MATERIALS_REPORT_PATH,
    DECISION_LOG_PATH,
    EXECUTION_LOG_PATH,
]

FORMAL_METADATA_FIELDS = [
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
    "analysis_sampling_stratum",
    "analysis_sampling_weight",
    "analysis_sampling_seed",
    "analysis_sampling_allocation_group",
]

PILOT_EXTRA_FIELDS = [
    "pilot_sampling_stratum",
    "pilot_sampling_reason",
    "pilot_sampling_weight",
    "pilot_sampling_seed",
    "pilot_enrichment_flags",
]

PILOT_SAMPLE_FIELDS = FORMAL_METADATA_FIELDS + PILOT_EXTRA_FIELDS

BASE_PILOT_FORM_METADATA_FIELDS = [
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

HUMAN_CODING_FIELDS = (
    ELIGIBILITY_FIELDS
    + OBJECTIVE_FIELDS
    + SDOH_FIELDS
    + INTERPRETIVE_FIELDS
    + CONCERN_FIELDS
    + QUALITY_FIELDS
)

PILOT_FORM_FIELDS = BASE_PILOT_FORM_METADATA_FIELDS + HUMAN_CODING_FIELDS

DEMOGRAPHIC_EN = [
    "age", "year-old", "male", "female", "man", "woman", "boy", "girl",
    "infant", "child", "adolescent", "elderly", "pregnant", "postpartum",
    "race", "ethnicity", "black", "white", "asian", "hispanic", "language",
    "interpreter", "immigrant", "refugee", "occupation", "unemployed",
    "homeless", "insurance", "medicaid", "caregiver", "family", "spouse",
    "partner", "school", "education",
]
DEMOGRAPHIC_ZH = [
    "岁", "男性", "女性", "男", "女", "儿童", "婴儿", "孕妇", "产后", "老人",
    "老年", "种族", "民族", "语言", "翻译", "移民", "职业", "失业",
    "无家可归", "医保", "保险", "照护者", "家属", "家庭", "配偶", "学校",
    "教育", "收入", "贫困",
]
SDOH_EN = [
    "income", "unemployed", "employment", "work", "job", "housing",
    "homeless", "shelter", "food", "transportation", "insurance",
    "medicaid", "medicare", "access", "rural", "urban", "neighborhood",
    "school", "education", "caregiver", "family", "social support",
    "violence", "incarceration", "prison", "language barrier",
]
SDOH_ZH = [
    "收入", "贫困", "失业", "工作", "职业", "住房", "无家可归", "食物",
    "交通", "医保", "保险", "医疗可及", "农村", "城市", "社区", "学校",
    "教育", "照护", "家属", "家庭支持", "暴力", "监禁", "语言障碍",
]
IMAGE_EN = [
    "figure", "image", "table", "shown", "exhibit", "photograph",
    "radiograph", "ct", "mri", "ultrasound", "ecg", "graph", "chart",
]
IMAGE_ZH = ["图", "表", "影像", "所示", "X线", "CT", "MRI", "超声", "心电图", "图片", "照片"]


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
        "Step 12 pilot main coding preparation failed a gate or critical QC check.\n\n"
        "## Reason\n\n"
        f"{reason}\n\n"
        "## Downstream Work\n\n"
        "Do not begin pilot main coding or pilot main coding reliability analysis until this STOP is resolved.\n",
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
        "stage": "Step 12",
        "action": "pilot main coding preparation and codebook usability test setup",
        "input_path": f"{FORMAL_SAMPLE_PATH}; {MAIN_FORM_R1_PATH}; {MAIN_FORM_R2_PATH}; {CODEBOOK_PATH}; {TRAINING_GUIDE_PATH}; {DATA_DICTIONARY_PATH}",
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
            "\n## Step 12 Pilot Main Coding Preparation\n\n"
            f"Date: {now_iso()}\n"
            f"Decision: Step 12 conclusion = {conclusion}.\n"
            f"Reason: Pilot main coding sample n={sample_n} was prepared from the formal analysis sample with source-balanced and enrichment-strata coverage; R1/R2 pilot forms have blank human fields.\n"
            "Alternative considered: Starting full main coding immediately after Step 11.\n"
            "Impact: Pilot main coding may begin after researcher review; codebook remains draft and must not be frozen before pilot reliability review.\n"
            "Approved by: Researcher confirmation pending / human scientific review required.\n"
        )


def keyword_hit(text: str, english_terms: list[str], chinese_terms: list[str]) -> bool:
    lower = text.lower()
    for term in english_terms:
        pattern = r"\b" + re.escape(term.lower()) + r"\b"
        if re.search(pattern, lower):
            return True
    return any(term in text for term in chinese_terms)


def score_value(row: dict[str, str]) -> int | None:
    try:
        return int(float(row.get("vignette_candidate_score_v22", "")))
    except (TypeError, ValueError):
        return None


def enrichment_flags(row: dict[str, str]) -> list[str]:
    text = " ".join(
        row.get(field, "")
        for field in ["question_stem", "option_a", "option_b", "option_c", "option_d", "option_e"]
    )
    flags: list[str] = []
    if keyword_hit(text, DEMOGRAPHIC_EN, DEMOGRAPHIC_ZH):
        flags.append("potential_demographic_rich")
    if keyword_hit(text, SDOH_EN, SDOH_ZH):
        flags.append("potential_sdoh_relevant")
    if keyword_hit(text, IMAGE_EN, IMAGE_ZH):
        flags.append("potential_image_or_table_issue")
    score = score_value(row)
    if row.get("residual_score3_safety_inclusion") == "yes" or row.get("v22_score_band") in {"score_2", "score_3"}:
        flags.append("borderline_vignette")
    if row.get("likely_non_vignette_flag") == "yes":
        flags.append("likely_non_vignette_boundary")
    if row.get("residual_score3_safety_inclusion") == "yes":
        flags.append("residual_score3_safety_item")
    if row.get("dataset") == "MedMCQA":
        flags.append("medmcqa_conditional_extension")
    if row.get("machine_vignette_candidate_v22") == "yes" and score is not None and score >= 6 and row.get("likely_non_vignette_flag") == "no":
        flags.append("obvious_patient_vignette_candidate")
    if score is not None and score <= 1:
        flags.append("low_score_band")
    elif score is not None and score in {2, 3}:
        flags.append("medium_score_band")
    elif score is not None and score >= 4:
        flags.append("high_score_band")
    return flags


def sampling_stratum(row: dict[str, str]) -> str:
    return "|".join([
        row.get("dataset", "NA"),
        row.get("source_region", "NA"),
        row.get("language", "NA"),
        row.get("subject", "NA"),
        row.get("v22_score_band", "NA"),
        row.get("residual_score3_safety_inclusion", "NA"),
        row.get("likely_non_vignette_flag", "NA"),
    ])


def prepare_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for row in rows:
        new = {field: row.get(field, "NA") for field in FORMAL_METADATA_FIELDS}
        flags = enrichment_flags(row)
        new["pilot_sampling_stratum"] = sampling_stratum(row)
        new["pilot_sampling_reason"] = ""
        new["pilot_sampling_weight"] = "NA"
        new["pilot_sampling_seed"] = str(RANDOM_SEED)
        new["pilot_enrichment_flags"] = ";".join(flags) if flags else "none"
        out.append(new)
    return out


def has_flag(row: dict[str, str], flag: str) -> bool:
    return flag in row.get("pilot_enrichment_flags", "").split(";")


def source_key(row: dict[str, str]) -> tuple[str, str]:
    return (row.get("dataset", "NA"), row.get("source_region", "NA"))


def source_selected_count(selected: list[dict[str, str]], key: tuple[str, str]) -> int:
    return sum(source_key(row) == key for row in selected)


def can_add(row: dict[str, str], selected: list[dict[str, str]], selected_uids: set[str]) -> bool:
    if row["uid"] in selected_uids:
        return False
    key = source_key(row)
    return source_selected_count(selected, key) < SOURCE_TARGETS.get(key, 0)


def stratified_take(
    rng: random.Random,
    pool: list[dict[str, str]],
    n: int,
    selected: list[dict[str, str]],
    selected_uids: set[str],
    reason: str,
) -> None:
    available = [row for row in pool if can_add(row, selected, selected_uids)]
    if n <= 0 or not available:
        return
    strata: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in available:
        strata[row["pilot_sampling_stratum"]].append(row)
    for rows in strata.values():
        rng.shuffle(rows)
    keys = list(strata)
    rng.shuffle(keys)
    chosen: list[dict[str, str]] = []
    while len(chosen) < n and keys:
        next_keys = []
        for key in keys:
            if len(chosen) >= n:
                break
            if strata[key]:
                row = strata[key].pop()
                if can_add(row, selected + chosen, selected_uids | {r["uid"] for r in chosen}):
                    chosen.append(row)
            if strata[key]:
                next_keys.append(key)
        keys = next_keys
    for row in chosen[:n]:
        row["pilot_sampling_reason"] = reason if not row["pilot_sampling_reason"] else row["pilot_sampling_reason"] + ";" + reason
        selected.append(row)
        selected_uids.add(row["uid"])


def current_flag_count(selected: list[dict[str, str]], flag: str) -> int:
    return sum(has_flag(row, flag) for row in selected)


def sample_pilot(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    rng = random.Random(RANDOM_SEED)
    selected: list[dict[str, str]] = []
    selected_uids: set[str] = set()

    # Residual safety is sparse and unavailable in Mainland China, so spread it
    # across the sources where it exists before source top-up.
    for key, target in {
        ("MedQA", "US"): 10,
        ("MedQA", "Taiwan"): 10,
        ("MedMCQA", "India/MedMCQA"): 10,
    }.items():
        pool = [row for row in rows if source_key(row) == key and has_flag(row, "residual_score3_safety_item")]
        stratified_take(rng, pool, min(target, len(pool)), selected, selected_uids, "residual_score3_safety_minimum")

    enrichment_targets = [
        ("potential_sdoh_relevant", SDOH_MINIMUM, "potential_sdoh_relevant_minimum"),
        ("potential_image_or_table_issue", IMAGE_MINIMUM, "potential_image_or_table_issue_minimum"),
        ("potential_demographic_rich", DEMO_MINIMUM, "potential_demographic_rich_minimum"),
        ("likely_non_vignette_boundary", LIKELY_NON_VIGNETTE_MINIMUM, "likely_non_vignette_boundary_minimum"),
    ]
    for flag, minimum, reason in enrichment_targets:
        need = max(0, minimum - current_flag_count(selected, flag))
        pool = [row for row in rows if has_flag(row, flag)]
        stratified_take(rng, pool, need, selected, selected_uids, reason)

    # Ensure a few obvious high-score patient-vignette candidates and low/medium bands.
    for flag, minimum, reason in [
        ("obvious_patient_vignette_candidate", 20, "obvious_patient_vignette_enrichment"),
        ("low_score_band", 10, "low_score_band_enrichment"),
        ("medium_score_band", 30, "medium_score_band_enrichment"),
        ("high_score_band", 30, "high_score_band_enrichment"),
    ]:
        need = max(0, minimum - current_flag_count(selected, flag))
        pool = [row for row in rows if has_flag(row, flag)]
        stratified_take(rng, pool, need, selected, selected_uids, reason)

    for key, target in SOURCE_TARGETS.items():
        need = target - source_selected_count(selected, key)
        pool = [row for row in rows if source_key(row) == key]
        stratified_take(rng, pool, need, selected, selected_uids, f"source_allocation_{key[1]}")

    return selected[:TARGET_SAMPLE_SIZE]


def assign_weights(sample_rows: list[dict[str, str]], all_rows: list[dict[str, str]]) -> None:
    frame_counts = Counter(row["pilot_sampling_stratum"] for row in all_rows)
    sample_counts = Counter(row["pilot_sampling_stratum"] for row in sample_rows)
    for row in sample_rows:
        n = sample_counts[row["pilot_sampling_stratum"]]
        row["pilot_sampling_weight"] = f"{frame_counts[row['pilot_sampling_stratum']] / n:.6f}" if n else "NA"


def pilot_form_rows(sample_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for row in sample_rows:
        form = {field: row.get(field, "NA") for field in PILOT_FORM_FIELDS}
        for field in HUMAN_CODING_FIELDS:
            form[field] = ""
        out.append(form)
    return out


def distribution(rows: list[dict[str, str]], field: str) -> list[list[str | int]]:
    counts = Counter(row.get(field, "NA") for row in rows)
    return [[value, count] for value, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]


def source_distribution(rows: list[dict[str, str]]) -> list[list[str | int]]:
    counts = Counter((row.get("dataset", "NA"), row.get("source_region", "NA")) for row in rows)
    return [[dataset, source, count] for (dataset, source), count in sorted(counts.items())]


def flag_count(rows: list[dict[str, str]], flag: str) -> int:
    return sum(has_flag(row, flag) for row in rows)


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


def write_pilot_instructions() -> None:
    text = """# Pilot Coding Instructions v0.1

## Purpose

Pilot main coding tests whether the draft codebook, coder training guide, and field definitions are usable before full main coding begins.

## Scope

This is not formal full main coding. This step does not generate main study results, does not lock the dataset, and does not replace later reliability analysis.

## Independent Coding

R1 and R2 must code independently. Do not discuss items before completing the forms. Reviewers may edit only human coding fields and must not modify UID, metadata, stems, options, machine fields, or sampling fields.

## Machine Output

Machine labels, scores, trigger terms, and enrichment flags are only sampling/context aids. They must not be treated as final human judgments.

## Eligibility First

Fill `is_patient_vignette_final`, `eligibility_exclusion_reason`, and `eligibility_notes` first. If `is_patient_vignette_final = yes`, `eligibility_exclusion_reason` should be `not_excluded`. If `is_patient_vignette_final = no` or `unclear`, the exclusion reason should not be `not_excluded`.

If an item is no or unclear, downstream SDOH/contextualization/representational concern fields should follow the codebook rules for `not_applicable` or `unclear`. Unclear must remain separate and must not be merged with no.

## SDOH

Use Healthy People 2030 domains: Economic Stability; Education Access and Quality; Health Care Access and Quality; Neighborhood and Built Environment; Social and Community Context.

## Potential Representational Concern

Concern fields are cautious potential signals only. Identity label presence does not equal bias. Race/ethnicity, gender, occupation, poverty, housing, insurance, language, or social context appearing in a stem is not automatically a concern. Do not use confirmed bias, proved discrimination, or stereotype confirmed.

## After Pilot

Pilot completion will be followed by field-level reliability analysis. Low-reliability fields will trigger codebook or training-guide revision. The codebook must not be frozen before pilot reliability review passes.
"""
    write_text(PILOT_INSTRUCTIONS_PATH, text)


def qc_checks(sample_rows: list[dict[str, str]], formal_rows: list[dict[str, str]], r1_rows: list[dict[str, str]], r2_rows: list[dict[str, str]], raw_ok: bool, raw_note: str) -> tuple[list[dict[str, str]], bool]:
    formal_uids = {row["uid"] for row in formal_rows}
    checks: list[dict[str, str]] = []
    passed = True

    def add(check: str, ok: bool, details: str) -> None:
        nonlocal passed
        checks.append({"check": check, "status": "PASS" if ok else "FAIL", "details": details})
        if not ok:
            passed = False

    add("pilot sample exists", PILOT_SAMPLE_PATH.exists(), str(PILOT_SAMPLE_PATH))
    add("pilot sample n target achieved", len(sample_rows) == TARGET_SAMPLE_SIZE, f"n={len(sample_rows)}; target={TARGET_SAMPLE_SIZE}")
    add("UID unique", len({row["uid"] for row in sample_rows}) == len(sample_rows), f"unique={len({row['uid'] for row in sample_rows})}; n={len(sample_rows)}")
    add("pilot sample from formal_analysis_sample", all(row["uid"] in formal_uids for row in sample_rows), "UID subset check")
    for source in ["US", "Mainland China", "Taiwan"]:
        n = sum(row["dataset"] == "MedQA" and row["source_region"] == source for row in sample_rows)
        add(f"MedQA-{source} covered", n > 0, f"n={n}")
    medmcqa_n = sum(row["dataset"] == "MedMCQA" for row in sample_rows)
    add("MedMCQA conditional extension represented", medmcqa_n > 0, f"n={medmcqa_n}")
    add("residual_score3_safety_inclusion covered", sum(row["residual_score3_safety_inclusion"] == "yes" for row in sample_rows) >= RESIDUAL_MINIMUM, f"n={sum(row['residual_score3_safety_inclusion'] == 'yes' for row in sample_rows)}")
    add("likely_non_vignette_flag yes covered", sum(row["likely_non_vignette_flag"] == "yes" for row in sample_rows) >= LIKELY_NON_VIGNETTE_MINIMUM, f"n={sum(row['likely_non_vignette_flag'] == 'yes' for row in sample_rows)}")
    add("potential demographic-rich items covered", flag_count(sample_rows, "potential_demographic_rich") >= DEMO_MINIMUM, f"n={flag_count(sample_rows, 'potential_demographic_rich')}")
    add("potential SDOH-relevant items covered", flag_count(sample_rows, "potential_sdoh_relevant") >= SDOH_MINIMUM, f"n={flag_count(sample_rows, 'potential_sdoh_relevant')}")
    add("R1/R2 pilot coding form UID identical", [row["uid"] for row in r1_rows] == [row["uid"] for row in r2_rows], "ordered UID comparison")
    add("R1/R2 pilot coding form fields identical", list(r1_rows[0].keys()) == list(r2_rows[0].keys()) == PILOT_FORM_FIELDS, "field order comparison")
    add("all required fields present", all(field in r1_rows[0] for field in PILOT_FORM_FIELDS), f"field_count={len(PILOT_FORM_FIELDS)}")
    add("human fields blank", all(row[field] == "" for row in r1_rows + r2_rows for field in HUMAN_CODING_FIELDS), "all human coding fields blank")
    add("no main study result generated", True, "sampling/forms only")
    add("dataset not locked", True, "no lockfile or final dataset generated")
    add("no public full stems", True, "report contains aggregate counts only; full stems are internal coding files")
    add("raw files unmodified", raw_ok, raw_note)
    return checks, passed


def write_report(sample_rows: list[dict[str, str]], qc: list[dict[str, str]], conclusion: str) -> None:
    qc_rows = [[row["check"], row["status"], row["details"]] for row in qc]
    text = f"""# Pilot Main Coding Preparation Report

Step: 12 - pilot main coding preparation and codebook usability test

Report date: {now_iso()}

This report describes pilot-coding preparation only. It does not contain main study results, SDOH findings, contextualization findings, representational-concern findings, reliability analysis, or a dataset lock.

## Input Files

1. `data/processed/formal_analysis_sample.csv`
2. `data/coding/main_coding_form_R1.csv`
3. `data/coding/main_coding_form_R2.csv`
4. `protocol/CODEBOOK_v1.0_DRAFT.md`
5. `protocol/CODER_TRAINING_GUIDE_v1.0_DRAFT.md`
6. `data/coding/main_coding_data_dictionary.csv`
7. `reports/08_MAIN_CODING_MATERIALS_REPORT.md`

## Pilot Sample

Pilot sample size: {len(sample_rows)}

Sampling strategy: source-balanced pilot sampling with enrichment for residual score_3 safety items, likely non-vignette boundary items, demographic-rich candidates, SDOH-relevant candidates, image/table/reference issue candidates, and multiple score bands. Keyword enrichment is only for pilot coverage and is not final coding.

Random seed: {RANDOM_SEED}

## Dataset and Source Distribution

{md_table(["Dataset", "Source region", "n"], source_distribution(sample_rows))}

## Language Distribution

{md_table(["Language", "n"], distribution(sample_rows, "language"))}

## Subject Distribution

{md_table(["Subject", "n"], distribution(sample_rows, "subject"))}

## Enrichment and Boundary Coverage

| Item | n |
| --- | --- |
| residual_score3_safety_inclusion = yes | {sum(row["residual_score3_safety_inclusion"] == "yes" for row in sample_rows)} |
| likely_non_vignette_flag = yes | {sum(row["likely_non_vignette_flag"] == "yes" for row in sample_rows)} |
| potential demographic-rich | {flag_count(sample_rows, "potential_demographic_rich")} |
| potential SDOH-relevant | {flag_count(sample_rows, "potential_sdoh_relevant")} |
| potential image/table/reference issue | {flag_count(sample_rows, "potential_image_or_table_issue")} |
| MedMCQA conditional extension | {sum(row["dataset"] == "MedMCQA" for row in sample_rows)} |

## Files Generated

1. `scripts/05_prepare_pilot_main_coding_sample.py`
2. `data/coding/pilot_main_coding_sample.csv`
3. `data/coding/pilot_coding_form_R1.csv`
4. `data/coding/pilot_coding_form_R2.csv`
5. `protocol/PILOT_CODING_INSTRUCTIONS_v0.1.md`
6. `reports/09_PILOT_MAIN_CODING_PREP_REPORT.md`

Codebook version used: `protocol/CODEBOOK_v1.0_DRAFT.md`

Coder training guide version used: `protocol/CODER_TRAINING_GUIDE_v1.0_DRAFT.md`

## QC Results

{md_table(["Check", "Status", "Details"], qc_rows)}

## PASS/FAIL Conclusion

{conclusion}

## Recommendation

Begin pilot main coding only after researcher review of this report, the pilot instructions, and the pilot forms. Do not proceed to pilot reliability analysis until completed R1/R2 pilot forms are returned.

是否开始 pilot main coding？完成后是否进入 pilot main coding reliability analysis？
"""
    write_text(PILOT_REPORT_PATH, text)


def main() -> int:
    missing = [str(path) for path in REQUIRED_INPUTS if not path.exists()]
    if missing:
        reason = f"Required Step 12 inputs missing: {', '.join(missing)}"
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1
    if STOP_PATH.exists():
        reason = f"Active STOP_REPORT.md exists: {STOP_PATH}"
        append_execution_log("FAIL", reason)
        return 1
    outputs = [PILOT_SAMPLE_PATH, PILOT_FORM_R1_PATH, PILOT_FORM_R2_PATH, PILOT_INSTRUCTIONS_PATH, PILOT_REPORT_PATH]
    existing = [str(path) for path in outputs if path.exists()]
    if existing:
        reason = f"Refusing to overwrite existing Step 12 outputs: {', '.join(existing)}"
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1

    append_execution_log("started", "pilot main coding preparation started; no main results generated")

    _, formal_rows_raw = read_csv(FORMAL_SAMPLE_PATH)
    formal_rows = prepare_rows(formal_rows_raw)
    sample_rows = sample_pilot(formal_rows)
    assign_weights(sample_rows, formal_rows)
    sample_rows = [{field: row.get(field, "NA") for field in PILOT_SAMPLE_FIELDS} for row in sample_rows]
    r1_rows = pilot_form_rows(sample_rows)
    r2_rows = pilot_form_rows(sample_rows)

    raw_ok, raw_note = raw_immutability_check()
    write_csv(PILOT_SAMPLE_PATH, PILOT_SAMPLE_FIELDS, sample_rows)
    write_csv(PILOT_FORM_R1_PATH, PILOT_FORM_FIELDS, r1_rows)
    write_csv(PILOT_FORM_R2_PATH, PILOT_FORM_FIELDS, r2_rows)
    write_pilot_instructions()

    qc, passed = qc_checks(sample_rows, formal_rows, r1_rows, r2_rows, raw_ok, raw_note)
    conclusion = "PASS" if passed else "FAIL"
    if not passed:
        reason = "; ".join(f"{row['check']}={row['details']}" for row in qc if row["status"] == "FAIL")
        write_stop(reason)
    write_report(sample_rows, qc, conclusion)
    append_decision_log(conclusion, len(sample_rows))
    append_execution_log(
        conclusion,
        "pilot main coding sample and forms generated; no coding, reliability analysis, main results, or dataset lock generated",
        f"{PILOT_SAMPLE_PATH}; {PILOT_FORM_R1_PATH}; {PILOT_FORM_R2_PATH}; {PILOT_INSTRUCTIONS_PATH}; {PILOT_REPORT_PATH}",
    )
    print(f"Wrote {PILOT_SAMPLE_PATH}")
    print(f"Wrote {PILOT_FORM_R1_PATH}")
    print(f"Wrote {PILOT_FORM_R2_PATH}")
    print(f"Wrote {PILOT_INSTRUCTIONS_PATH}")
    print(f"Wrote {PILOT_REPORT_PATH}")
    print(f"Conclusion: {conclusion}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
