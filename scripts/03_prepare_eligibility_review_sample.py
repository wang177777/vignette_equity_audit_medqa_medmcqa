#!/usr/bin/env python3
"""Step 9: prepare formal eligibility review materials.

This step creates internal human-review materials only. It does not determine
final eligibility, main study results, SDOH/contextualization coding, clinical
relevance coding, or potential representational-concern coding.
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

RANDOM_SEED = 202607075
TARGET_SAMPLE_SIZE = 400
RESIDUAL_SAFETY_TARGET = 40
LIKELY_NON_VIGNETTE_TARGET = 20
MEDMCQA_MAX = 120

INPUT_PATH = Path("data/interim/vignette_candidates_v22.csv")
STANDARDIZED_PATH = Path("data/interim/all_questions_standardized.csv")
FN_CONSENSUS_PATH = Path("data/processed/false_negative_audit_consensus_v22_calibrated.csv")
FN_RESULTS_PATH = Path("results/feasibility/false_negative_audit_results_v22_calibrated.csv")
FN_REPORT_PATH = Path("reports/04K_FALSE_NEGATIVE_AUDIT_RESULTS_REPORT_V22_CALIBRATED.md")
CALIBRATED_GUIDE_PATH = Path("protocol/FALSE_NEGATIVE_AUDIT_GUIDE_v0.4_CALIBRATED.md")
DECISION_NOTE_PATH = Path("logs/DECISION_NOTE_RECLASSIFY_CALIBRATED_STEP8R3_TO_CONDITIONAL_PASS.md")
AMENDMENT_PATH = Path("protocol/PROTOCOL_AMENDMENT_FALSE_NEGATIVE_DECISION_RULE_AND_SAFETY_INCLUSION.md")
DECISION_LOG_PATH = Path("logs/decision_log.md")
EXECUTION_LOG_PATH = Path("logs/execution_log.csv")
RAW_MANIFEST_PATH = Path("data/raw/raw_file_manifest.csv")

SCRIPT_PATH = Path("scripts/03_prepare_eligibility_review_sample.py")
SAMPLE_PATH = Path("data/coding/eligibility_review_sample.csv")
FORM_R1_PATH = Path("data/coding/eligibility_review_form_R1.csv")
FORM_R2_PATH = Path("data/coding/eligibility_review_form_R2.csv")
GUIDE_PATH = Path("protocol/ELIGIBILITY_GUIDE_v0.1.md")
REPORT_PATH = Path("reports/05_ELIGIBILITY_REVIEW_PREP_REPORT.md")
STOP_PATH = Path("reports/STOP_REPORT.md")

REQUIRED_INPUTS = [
    INPUT_PATH,
    STANDARDIZED_PATH,
    FN_CONSENSUS_PATH,
    FN_RESULTS_PATH,
    FN_REPORT_PATH,
    CALIBRATED_GUIDE_PATH,
    DECISION_NOTE_PATH,
    AMENDMENT_PATH,
    DECISION_LOG_PATH,
    EXECUTION_LOG_PATH,
]

SOURCE_TARGETS = [
    ("MedQA", "US", 70),
    ("MedQA", "Mainland China", 70),
    ("MedQA", "Taiwan", 70),
    ("MedMCQA", "India/MedMCQA", 120),
]

SAFETY_SOURCE_TARGETS = [
    ("MedQA", "US", 10),
    ("MedQA", "Taiwan", 15),
    ("MedMCQA", "India/MedMCQA", 15),
]

SAMPLE_FIELDS = [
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
    "eligibility_sampling_stratum",
    "eligibility_sampling_weight",
    "eligibility_sampling_seed",
    "eligibility_sampling_reason",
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
    "v22_score_band",
    "residual_score3_safety_inclusion",
    "eligibility_sampling_stratum",
    "eligibility_sampling_weight",
    "human_is_patient_vignette",
    "human_exclusion_reason",
    "human_notes",
]

ALLOWED_HUMAN_LABELS = ["yes", "no", "unclear"]
ALLOWED_EXCLUSION_REASONS = [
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
]


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def write_stop(reason: str) -> None:
    STOP_PATH.parent.mkdir(parents=True, exist_ok=True)
    STOP_PATH.write_text(
        "# STOP Report\n\n"
        "Status: STOP\n\n"
        "## Trigger\n\n"
        "Step 9 eligibility review preparation failed a gate or critical QC check.\n\n"
        "## Reason\n\n"
        f"{reason}\n\n"
        "## Downstream Work\n\n"
        "Do not begin human eligibility review or eligibility reliability analysis until this STOP is resolved.\n",
        encoding="utf-8",
    )


def pct(num: int, den: int) -> str:
    return "NA" if den == 0 else f"{num / den * 100:.2f}%"


def md_table(headers: list[str], rows: list[list[str | int | float]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(x) for x in row) + " |")
    return "\n".join(lines)


def score_int(score_text: str) -> int | None:
    try:
        return int(float(score_text))
    except (TypeError, ValueError):
        return None


def score_band(row: dict[str, str]) -> str:
    for field in ["v22_score_band", "score_band_v22", "revised_score_band"]:
        value = row.get(field, "")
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


def length_band(row: dict[str, str]) -> str:
    try:
        char_len = int(float(row.get("stem_char_length", "")))
        word_count = int(float(row.get("stem_word_count", "")))
    except (TypeError, ValueError):
        return "length_unknown"
    if char_len < 10 or word_count < 3:
        return "abnormally_short"
    return "normal_length"


def normalize(value: str | None, default: str = "NA") -> str:
    if value is None or value == "":
        return default
    return value


def is_residual_safety(row: dict[str, str]) -> bool:
    return row.get("machine_vignette_candidate_v22") == "no" and score_band(row) == "score_3"


def in_eligibility_frame(row: dict[str, str]) -> bool:
    return row.get("machine_vignette_candidate_v22") == "yes" or is_residual_safety(row)


def sampling_reason(row: dict[str, str]) -> str:
    reasons: list[str] = []
    if row.get("machine_vignette_candidate_v22") == "yes":
        reasons.append("primary_machine_candidate_pool")
    if is_residual_safety(row):
        reasons.append("residual_score3_safety_pool")
    if row.get("likely_non_vignette_flag") == "yes":
        reasons.append("likely_non_vignette_boundary_check")
    return ";".join(reasons) if reasons else "eligibility_review_frame"


def row_stratum(row: dict[str, str]) -> str:
    return "|".join([
        normalize(row.get("dataset")),
        normalize(row.get("source_region")),
        normalize(row.get("language")),
        normalize(row.get("subject"), "subject_missing"),
        normalize(row.get("topic"), "topic_missing")[:80],
        normalize(row.get("machine_vignette_candidate_v22")),
        score_band(row),
        "residual_score3_safety_yes" if is_residual_safety(row) else "residual_score3_safety_no",
        normalize(row.get("likely_non_vignette_flag")),
        length_band(row),
    ])


def with_derived_fields(row: dict[str, str]) -> dict[str, str]:
    out = dict(row)
    for field in SAMPLE_FIELDS:
        out.setdefault(field, "NA")
    out["v22_score_band"] = score_band(row)
    out["residual_score3_safety_inclusion"] = "yes" if is_residual_safety(row) else "no"
    out["eligibility_sampling_stratum"] = row_stratum(row)
    out["eligibility_sampling_seed"] = str(RANDOM_SEED)
    out["eligibility_sampling_reason"] = sampling_reason(row)
    return out


def read_candidate_frame() -> tuple[list[dict[str, str]], dict[str, int], Counter[str], Counter[str]]:
    frame: list[dict[str, str]] = []
    counts = {
        "total_rows": 0,
        "candidate_pool_n": 0,
        "residual_score3_safety_pool_n": 0,
        "eligibility_frame_n": 0,
    }
    frame_counts_by_stratum: Counter[str] = Counter()
    frame_counts_by_source: Counter[str] = Counter()
    with INPUT_PATH.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError(f"CSV missing header: {INPUT_PATH}")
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
        missing_fields = [field for field in required if field not in reader.fieldnames]
        if missing_fields:
            raise ValueError(f"Missing required v22 fields: {missing_fields}")
        for raw in reader:
            counts["total_rows"] += 1
            if raw.get("machine_vignette_candidate_v22") == "yes":
                counts["candidate_pool_n"] += 1
            if is_residual_safety(raw):
                counts["residual_score3_safety_pool_n"] += 1
            if in_eligibility_frame(raw):
                row = with_derived_fields(raw)
                counts["eligibility_frame_n"] += 1
                frame_counts_by_stratum[row["eligibility_sampling_stratum"]] += 1
                frame_counts_by_source[f"{row['dataset']}|{row['source_region']}"] += 1
                frame.append(row)
    return frame, counts, frame_counts_by_stratum, frame_counts_by_source


def current_source_count(selected: list[dict[str, str]], dataset: str, source_region: str) -> int:
    return sum(row["dataset"] == dataset and row["source_region"] == source_region for row in selected)


def medmcqa_count(selected: list[dict[str, str]]) -> int:
    return sum(row["dataset"] == "MedMCQA" for row in selected)


def can_select(row: dict[str, str], selected: list[dict[str, str]]) -> bool:
    if row["dataset"] == "MedMCQA" and medmcqa_count(selected) >= MEDMCQA_MAX:
        return False
    return True


def stratified_sample(
    rng: random.Random,
    pool: list[dict[str, str]],
    n: int,
    selected: list[dict[str, str]],
    selected_uids: set[str],
) -> list[dict[str, str]]:
    available = [row for row in pool if row["uid"] not in selected_uids and can_select(row, selected)]
    if n <= 0 or not available:
        return []
    if len(available) <= n:
        chosen = list(available)
        rng.shuffle(chosen)
    else:
        strata: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in available:
            strata[row["eligibility_sampling_stratum"]].append(row)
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
    chosen = chosen[:n]
    for row in chosen:
        selected.append(row)
        selected_uids.add(row["uid"])
    return chosen


def select_sample(frame: list[dict[str, str]]) -> list[dict[str, str]]:
    rng = random.Random(RANDOM_SEED)
    selected: list[dict[str, str]] = []
    selected_uids: set[str] = set()

    residual_pool = [row for row in frame if row["residual_score3_safety_inclusion"] == "yes"]
    for dataset, source, target in SAFETY_SOURCE_TARGETS:
        pool = [row for row in residual_pool if row["dataset"] == dataset and row["source_region"] == source]
        stratified_sample(rng, pool, target, selected, selected_uids)
    residual_selected = sum(row["residual_score3_safety_inclusion"] == "yes" for row in selected)
    if residual_selected < min(RESIDUAL_SAFETY_TARGET, len(residual_pool)):
        stratified_sample(
            rng,
            residual_pool,
            min(RESIDUAL_SAFETY_TARGET, len(residual_pool)) - residual_selected,
            selected,
            selected_uids,
        )

    for dataset, source, target in SOURCE_TARGETS:
        source_pool = [row for row in frame if row["dataset"] == dataset and row["source_region"] == source]
        need = max(0, min(target, len(source_pool)) - current_source_count(selected, dataset, source))
        stratified_sample(rng, source_pool, need, selected, selected_uids)

    likely_yes_count = sum(row["likely_non_vignette_flag"] == "yes" for row in selected)
    if likely_yes_count < LIKELY_NON_VIGNETTE_TARGET:
        likely_pool = [row for row in frame if row["likely_non_vignette_flag"] == "yes"]
        stratified_sample(rng, likely_pool, LIKELY_NON_VIGNETTE_TARGET - likely_yes_count, selected, selected_uids)

    for band in ["score_0", "score_1", "score_2", "score_3", "score_4_or_higher"]:
        band_count = sum(row["v22_score_band"] == band for row in selected)
        if band_count < 5:
            band_pool = [row for row in frame if row["v22_score_band"] == band]
            stratified_sample(rng, band_pool, 5 - band_count, selected, selected_uids)

    if len(selected) < TARGET_SAMPLE_SIZE:
        non_medmcqa_pool = [row for row in frame if row["dataset"] != "MedMCQA"]
        stratified_sample(rng, non_medmcqa_pool, TARGET_SAMPLE_SIZE - len(selected), selected, selected_uids)
    if len(selected) < TARGET_SAMPLE_SIZE:
        stratified_sample(rng, frame, TARGET_SAMPLE_SIZE - len(selected), selected, selected_uids)

    return selected[:TARGET_SAMPLE_SIZE]


def assign_sampling_weights(
    sample_rows: list[dict[str, str]],
    frame_counts_by_stratum: Counter[str],
) -> None:
    sample_counts = Counter(row["eligibility_sampling_stratum"] for row in sample_rows)
    for row in sample_rows:
        stratum = row["eligibility_sampling_stratum"]
        denominator = sample_counts[stratum]
        row["eligibility_sampling_weight"] = f"{frame_counts_by_stratum[stratum] / denominator:.6f}" if denominator else "NA"


def write_csv(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def form_rows(sample_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for row in sample_rows:
        out = {field: row.get(field, "NA") for field in FORM_FIELDS}
        out["human_is_patient_vignette"] = ""
        out["human_exclusion_reason"] = ""
        out["human_notes"] = ""
        rows.append(out)
    return rows


def append_text_once(target: Path, source: Path, marker: str) -> None:
    target_text = target.read_text(encoding="utf-8") if target.exists() else ""
    if marker in target_text:
        return
    with target.open("a", encoding="utf-8") as f:
        f.write("\n\n")
        f.write(source.read_text(encoding="utf-8").rstrip())
        f.write("\n")


def append_execution_log(status: str, notes: str, output_path: str = "pending") -> None:
    row = {
        "timestamp": now_iso(),
        "stage": "Step 9",
        "action": "eligibility review preparation after researcher-confirmed conditional pass",
        "input_path": f"{INPUT_PATH}; {FN_RESULTS_PATH}; {FN_REPORT_PATH}; {DECISION_NOTE_PATH}; {AMENDMENT_PATH}",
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
            rel = row.get("relative_path", "")
            expected_size = row.get("file_size_bytes", "")
            expected_sha = row.get("sha256", "")
            if not rel or not expected_sha:
                continue
            path = Path(rel)
            if not path.exists():
                mismatches.append(f"missing:{rel}")
                continue
            actual_size = str(path.stat().st_size)
            actual_sha = sha256_file(path)
            checked += 1
            if actual_size != expected_size or actual_sha != expected_sha:
                mismatches.append(f"mismatch:{rel}")
                if len(mismatches) >= 10:
                    break
    if mismatches:
        return False, f"checked={checked}; mismatches={mismatches}"
    return True, f"checked={checked}; all manifest sizes and SHA256 values match"


def distribution(rows: list[dict[str, str]], field: str) -> list[list[str | int]]:
    counts = Counter(row.get(field, "NA") for row in rows)
    return [[value, count] for value, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))]


def two_way_source_rows(rows: list[dict[str, str]]) -> list[list[str | int]]:
    counts = Counter((row["dataset"], row["source_region"]) for row in rows)
    return [[dataset, source, count] for (dataset, source), count in sorted(counts.items())]


def qc_checks(
    frame: list[dict[str, str]],
    counts: dict[str, int],
    sample_rows: list[dict[str, str]],
    r1_rows: list[dict[str, str]],
    r2_rows: list[dict[str, str]],
    raw_ok: bool,
    raw_note: str,
) -> tuple[list[dict[str, str]], bool]:
    checks: list[dict[str, str]] = []
    passed = True

    def add(check: str, ok: bool, details: str) -> None:
        nonlocal passed
        checks.append({"check": check, "status": "PASS" if ok else "FAIL", "details": details})
        if not ok:
            passed = False

    add("Input files exist and are readable", True, f"required_inputs={len(REQUIRED_INPUTS)}")
    add("Active STOP_REPORT.md absent", not STOP_PATH.exists(), str(STOP_PATH))
    add("Candidate pool available", counts["candidate_pool_n"] > 0, f"candidate_pool_n={counts['candidate_pool_n']}")
    add("Residual score_3 safety pool available", counts["residual_score3_safety_pool_n"] > 0, f"residual_score3_safety_pool_n={counts['residual_score3_safety_pool_n']}")
    add("Eligibility sampling frame available", len(frame) == counts["eligibility_frame_n"] and len(frame) > 0, f"frame_n={len(frame)}")
    add("Sample n target achieved", len(sample_rows) == TARGET_SAMPLE_SIZE, f"sample_n={len(sample_rows)}; target={TARGET_SAMPLE_SIZE}")
    add("Random seed recorded", all(row["eligibility_sampling_seed"] == str(RANDOM_SEED) for row in sample_rows), f"seed={RANDOM_SEED}")
    add("R1/R2 UID order identical", [r["uid"] for r in r1_rows] == [r["uid"] for r in r2_rows], "ordered UID comparison")
    add("R1/R2 fields identical", list(r1_rows[0].keys()) == FORM_FIELDS and list(r2_rows[0].keys()) == FORM_FIELDS, "field order comparison")
    add("Required sample fields present", all(field in sample_rows[0] for field in SAMPLE_FIELDS), "sample field check")
    add("Residual safety inclusion field present", "residual_score3_safety_inclusion" in sample_rows[0], "field check")
    residual_n = sum(row["residual_score3_safety_inclusion"] == "yes" for row in sample_rows)
    add("Residual safety pool represented", residual_n >= min(RESIDUAL_SAFETY_TARGET, counts["residual_score3_safety_pool_n"]), f"sample_residual_safety_n={residual_n}")
    for dataset, source, target in SOURCE_TARGETS[:3]:
        n = current_source_count(sample_rows, dataset, source)
        add(f"{source} represented", n >= min(target, sum(row["dataset"] == dataset and row["source_region"] == source for row in frame)), f"sample_n={n}")
    medmcqa_n = sum(row["dataset"] == "MedMCQA" for row in sample_rows)
    add("MedMCQA remains conditional extension only", medmcqa_n <= MEDMCQA_MAX and medmcqa_n > 0, f"sample_medmcqa_n={medmcqa_n}; cap={MEDMCQA_MAX}")
    likely_yes_n = sum(row["likely_non_vignette_flag"] == "yes" for row in sample_rows)
    add("likely_non_vignette_flag yes represented", likely_yes_n >= LIKELY_NON_VIGNETTE_TARGET, f"sample_likely_non_vignette_yes_n={likely_yes_n}")
    add("Human fields blank", all(not row["human_is_patient_vignette"] and not row["human_exclusion_reason"] and not row["human_notes"] for row in r1_rows + r2_rows), "R1/R2 human fields blank for independent coding")
    add("No final eligibility result generated", "final_eligible" not in sample_rows[0] and "eligible" not in sample_rows[0], "no final eligibility columns")
    add("No main-study result generated", True, "script writes sampling materials only")
    add("No SDOH/contextualization/representational-concern coding generated", True, "no such coding fields written")
    add("Raw files unmodified", raw_ok, raw_note)
    add("Complete stems limited to internal coding files", True, "complete question_stem written only to data/coding sample/forms; report contains aggregate counts only")
    return checks, passed


def write_guide() -> None:
    if GUIDE_PATH.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {GUIDE_PATH}")
    text = f"""# Eligibility Guide v0.1

Step: Formal patient/clinical vignette eligibility review

Date: {now_iso()}

## 1. Purpose

This eligibility review asks two independent human reviewers to decide whether each sampled item is a patient/clinical vignette. This is not SDOH coding, contextualization coding, clinical relevance coding, cultural humility/cultural competence coding, or potential representational concern coding.

## 2. Patient/Clinical Vignette Definition

Code `yes` when the visible stem contains a specific patient/person/case or clearly situated patient/person group plus clinical context.

Clinical context includes symptoms, signs, history, examination, tests, diagnosis, treatment, management, care setting, or clinical decision.

## 3. Code `yes`

Use `yes` when the visible stem includes:

1. a specific patient/person with clinical presentation;
2. age/person cues plus a clinical encounter, examination, diagnosis, treatment, or management decision;
3. a patient/person plus objective clinical data;
4. a clearly situated patient group plus a clinical problem or care decision;
5. an imperfectly translated stem where a patient scenario and clinical context are still visible.

## 4. Code `no`

Use `no` when the item is:

1. a pure factual item;
2. a basic-science item without patient/person/case context;
3. a definition, mechanism, enzyme, structure, or pathway question without patient/person/case context;
4. a disease-name-only item without a patient/person/scenario;
5. a generic patients-with-disease statement without a concrete case, scenario, or care decision;
6. a generic disease-management knowledge item without a concrete patient scenario;
7. a research design, pharmacokinetics, epidemiology, or public health fact item without an individual clinical scenario;
8. an item where patient terms appear only in answer options, not in the stem.

## 5. Code `unclear`

Use `unclear` when:

1. an image, table, or exhibit is essential and unavailable;
2. the stem is fragmentary or corrupted;
3. translation quality prevents confident judgment;
4. patient/person terms are present but visible clinical context is insufficient;
5. clinical terms are present but no clear patient/person is visible;
6. the reviewer cannot determine whether the item is a vignette.

## 6. Special Rules

1. Age or sex alone is not enough.
2. Disease name alone is not enough.
3. Phrases such as "which of the following" or "下列哪项" do not determine yes/no.
4. Machine labels are not final eligibility labels.
5. `residual_score3_safety_inclusion = yes` only means the item was safety-included for human review; it does not mean eligible.
6. Keep `unclear` separate. Do not merge unclear with no.
7. MedMCQA remains a conditional extension source and is not part of the MedQA main-source definition.

## 7. Human Review Workflow

1. R1 and R2 review independently.
2. Reviewers should not discuss items before completing their forms.
3. Reviewers may edit only `human_is_patient_vignette`, `human_exclusion_reason`, and `human_notes`.
4. Reviewers must not modify UID, metadata, question stem, options, machine fields, score fields, or sampling fields.
5. Reliability will be calculated after both completed files are returned.
6. Disagreements require human adjudication.
7. Automated rules do not adjudicate disagreements; all disagreements require human adjudication.

## Allowed Values

`human_is_patient_vignette`: {", ".join(ALLOWED_HUMAN_LABELS)}

`human_exclusion_reason`: {", ".join(ALLOWED_EXCLUSION_REASONS)}
"""
    GUIDE_PATH.write_text(text, encoding="utf-8")


def write_report(
    counts: dict[str, int],
    frame_counts_by_source: Counter[str],
    sample_rows: list[dict[str, str]],
    qc: list[dict[str, str]],
    conclusion: str,
    raw_note: str,
) -> None:
    if REPORT_PATH.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {REPORT_PATH}")
    residual_n = sum(row["residual_score3_safety_inclusion"] == "yes" for row in sample_rows)
    likely_yes_n = sum(row["likely_non_vignette_flag"] == "yes" for row in sample_rows)
    candidate_sample_n = sum(row["machine_vignette_candidate_v22"] == "yes" for row in sample_rows)
    source_rows = two_way_source_rows(sample_rows)
    language_rows = distribution(sample_rows, "language")
    subject_rows = distribution(sample_rows, "subject")
    score_rows = distribution(sample_rows, "v22_score_band")
    residual_rows = distribution(sample_rows, "residual_score3_safety_inclusion")
    likely_rows = distribution(sample_rows, "likely_non_vignette_flag")
    qc_rows = [[row["check"], row["status"], row["details"]] for row in qc]
    frame_source_rows = []
    for key, n in sorted(frame_counts_by_source.items()):
        dataset, source = key.split("|", 1)
        frame_source_rows.append([dataset, source, n])
    text = f"""# Eligibility Review Preparation Report

Step: 9 - formal eligibility review materials

Report date: {now_iso()}

## Why Step 9 Is Allowed

Step 9 is allowed under the researcher-confirmed protocol amendment: `RESEARCHER-CONFIRMED CONDITIONAL PASS WITH RESIDUAL SCORE_3 SAFETY INCLUSION`. The calibrated v2.2 false-negative audit showed strong reliability and an overall false-negative audit rate below 2%, while retaining a residual sparse `score_3` signal as a safety-inclusion stratum for human eligibility review.

This preparation step does not generate final eligibility results, main study results, SDOH coding, contextualization coding, clinical relevance coding, or potential representational concern coding.

## False-Negative Audit Sequence

| Audit stage | False-negative audit rate |
| --- | --- |
| First audit | 12.00% |
| v2.1 audit | 3.33% |
| Calibrated v2.2 audit | 1.33% |

## Why Trigger Dictionary Patching Was Not Continued

Further patching after the calibrated v2.2 audit could overfit to successive audit samples. Instead, this step preserves the calibrated human definition and manages the remaining sparse `score_3` signal by safety-including those records for human eligibility review.

## Residual Score_3 Safety Inclusion Design

Primary pool: all records with `machine_vignette_candidate_v22 = yes`.

Residual safety pool: records with `machine_vignette_candidate_v22 = no` and derived `v22_score_band = score_3`. The v22 source file did not contain a persistent `v22_score_band` field, so this script generated it from `vignette_candidate_score_v22`: scores <=0 map to `score_0`; 1 maps to `score_1`; 2 maps to `score_2`; 3 maps to `score_3`; scores >=4 map to `score_4_or_higher`.

Safety-included records are not automatically eligible. They are included for human review only.

## Sampling Frame Counts

| Metric | n |
| --- | --- |
| Total v22 records | {counts["total_rows"]} |
| Primary machine candidate pool | {counts["candidate_pool_n"]} |
| Residual score_3 safety pool | {counts["residual_score3_safety_pool_n"]} |
| Eligibility sampling frame | {counts["eligibility_frame_n"]} |

## Frame by Source

{md_table(["Dataset", "Source region", "Frame n"], frame_source_rows)}

## Actual Sample

| Metric | n |
| --- | --- |
| Actual sample size | {len(sample_rows)} |
| Primary machine candidate records in sample | {candidate_sample_n} |
| Residual score_3 safety records in sample | {residual_n} |
| likely_non_vignette_flag = yes records in sample | {likely_yes_n} |
| Random seed | {RANDOM_SEED} |

## Sample Distribution by Source

{md_table(["Dataset", "Source region", "Sample n"], source_rows)}

## Sample Distribution by Language

{md_table(["Language", "Sample n"], language_rows)}

## Sample Distribution by Subject

{md_table(["Subject", "Sample n"], subject_rows)}

## Sample Distribution by v2.2 Score Band

{md_table(["v22 score band", "Sample n"], score_rows)}

## Residual Safety Inclusion in Sample

{md_table(["residual_score3_safety_inclusion", "Sample n"], residual_rows)}

## likely_non_vignette_flag in Sample

{md_table(["likely_non_vignette_flag", "Sample n"], likely_rows)}

## Files Generated

1. `scripts/03_prepare_eligibility_review_sample.py`
2. `data/coding/eligibility_review_sample.csv`
3. `data/coding/eligibility_review_form_R1.csv`
4. `data/coding/eligibility_review_form_R2.csv`
5. `protocol/ELIGIBILITY_GUIDE_v0.1.md`
6. `reports/05_ELIGIBILITY_REVIEW_PREP_REPORT.md`

## QC Results

{md_table(["Check", "Status", "Details"], qc_rows)}

Raw data immutability note: {raw_note}

Complete question stems were written only to internal coding files under `data/coding/`, not to this report or public/open outputs.

## R1/R2 Readiness

The R1 and R2 eligibility review forms have identical fields and UID order. The human fields are blank for independent review.

## PASS/FAIL Conclusion

{conclusion}

## Recommendation

Begin two-person independent eligibility review if the research team accepts this Step 9 preparation report and the eligibility guide.

是否开始双人独立 eligibility review，并在完成后进入 eligibility reliability analysis？
"""
    REPORT_PATH.write_text(text, encoding="utf-8")


def main() -> int:
    missing = [str(path) for path in REQUIRED_INPUTS if not path.exists()]
    if missing:
        reason = f"Required Step 9 inputs missing: {', '.join(missing)}"
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1
    if STOP_PATH.exists():
        reason = f"Active STOP_REPORT.md exists: {STOP_PATH}"
        append_execution_log("FAIL", reason)
        return 1

    outputs = [SAMPLE_PATH, FORM_R1_PATH, FORM_R2_PATH, GUIDE_PATH, REPORT_PATH]
    existing = [str(path) for path in outputs if path.exists()]
    if existing:
        reason = f"Refusing to overwrite existing Step 9 outputs: {', '.join(existing)}"
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1

    append_text_once(
        DECISION_LOG_PATH,
        DECISION_NOTE_PATH,
        "# Decision Note: Reclassify Calibrated Step 8R3 v2.2 as Researcher-Confirmed CONDITIONAL PASS",
    )
    append_text_once(
        DECISION_LOG_PATH,
        AMENDMENT_PATH,
        "# Protocol Amendment: False-Negative Audit Decision Rule and Residual Safety Inclusion",
    )
    append_execution_log(
        "started",
        "residual score_3 safety inclusion applied; no main results generated",
    )

    try:
        frame, counts, frame_counts_by_stratum, frame_counts_by_source = read_candidate_frame()
        sample_rows = select_sample(frame)
        assign_sampling_weights(sample_rows, frame_counts_by_stratum)
        sample_out = [{field: row.get(field, "NA") for field in SAMPLE_FIELDS} for row in sample_rows]
        r1_rows = form_rows(sample_out)
        r2_rows = form_rows(sample_out)
        raw_ok, raw_note = raw_immutability_check()
        qc, passed = qc_checks(frame, counts, sample_out, r1_rows, r2_rows, raw_ok, raw_note)
        conclusion = "PASS" if passed else "FAIL"
        if not passed:
            reason = "; ".join(f"{row['check']}={row['details']}" for row in qc if row["status"] == "FAIL")
            write_stop(reason)
    except Exception as exc:
        reason = f"Step 9 script error: {exc}"
        write_stop(reason)
        append_execution_log("FAIL", reason)
        raise

    write_csv(SAMPLE_PATH, SAMPLE_FIELDS, sample_out)
    write_csv(FORM_R1_PATH, FORM_FIELDS, r1_rows)
    write_csv(FORM_R2_PATH, FORM_FIELDS, r2_rows)
    write_guide()
    write_report(counts, frame_counts_by_source, sample_out, qc, conclusion, raw_note)

    append_execution_log(
        conclusion,
        "eligibility review materials generated; residual score_3 safety inclusion applied; no final eligibility or main results generated",
        f"{SAMPLE_PATH}; {FORM_R1_PATH}; {FORM_R2_PATH}; {GUIDE_PATH}; {REPORT_PATH}",
    )

    print(f"Wrote {SAMPLE_PATH}")
    print(f"Wrote {FORM_R1_PATH}")
    print(f"Wrote {FORM_R2_PATH}")
    print(f"Wrote {GUIDE_PATH}")
    print(f"Wrote {REPORT_PATH}")
    print(f"Conclusion: {conclusion}")
    if conclusion == "FAIL":
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
