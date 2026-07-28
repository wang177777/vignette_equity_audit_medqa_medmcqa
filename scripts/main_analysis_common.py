#!/usr/bin/env python3
"""Shared utilities for Step 17 final lock and main analysis."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
from datetime import datetime
from pathlib import Path
from typing import Iterable

import pandas as pd


csv.field_size_limit(sys.maxsize)

LOCK_DATE = "20260707"
STUDY_NAME = "vignette_equity_audit_medqa_medmcqa"
PROJECT_TITLE = "Equity-Relevant Patient Representation in Public Medical Examination Question Banks Used in Digital Medical Education and AI Benchmarking"

CONSENSUS_NOT_LOCKED = Path("data/processed/full_main_coding_consensus_NOT_LOCKED.csv")
CONSENSUS_ELIGIBLE_NOT_LOCKED = Path("data/processed/full_main_coding_consensus_eligible_only_NOT_LOCKED.csv")
ADJUDICATION_COMPLETED = Path("data/coding/full_main_coding_adjudication_completed.csv")
DATA_DICTIONARY = Path("data/coding/main_coding_data_dictionary_v1.0_FROZEN.csv")
FROZEN_R1 = Path("data/coding/main_coding_form_R1_v1.0_FROZEN.csv")
CODEBOOK = Path("protocol/CODEBOOK_v1.0_FROZEN.md")
TRAINING_GUIDE = Path("protocol/CODER_TRAINING_GUIDE_v1.0_FROZEN.md")
RAW_MANIFEST = Path("data/raw/raw_file_manifest.csv")
EXECUTION_LOG = Path("logs/execution_log.csv")
DECISION_LOG = Path("logs/decision_log.md")
STOP_REPORT = Path("reports/STOP_REPORT.md")

LOCK_DIR = Path("data/locked")
LOCKED_FULL = LOCK_DIR / f"full_main_coding_consensus_LOCKED_{LOCK_DATE}.csv"
LOCKED_ELIGIBLE = LOCK_DIR / f"full_main_coding_consensus_eligible_only_LOCKED_{LOCK_DATE}.csv"
LOCK_MANIFEST = LOCK_DIR / f"final_dataset_lock_manifest_{LOCK_DATE}.csv"
LOCK_METADATA = LOCK_DIR / f"final_dataset_lock_metadata_{LOCK_DATE}.json"

ANALYSIS_DIR = Path("data/analysis")
ANALYTIC_ALL = ANALYSIS_DIR / f"analytic_eligible_all_LOCKED_{LOCK_DATE}.csv"
ANALYTIC_MEDQA = ANALYSIS_DIR / f"analytic_eligible_medqa_primary_LOCKED_{LOCK_DATE}.csv"
ANALYTIC_MEDMCQA = ANALYSIS_DIR / f"analytic_eligible_medmcqa_extension_LOCKED_{LOCK_DATE}.csv"
ANALYTIC_COMBINED = ANALYSIS_DIR / f"analytic_eligible_medqa_plus_medmcqa_sensitivity_LOCKED_{LOCK_DATE}.csv"

TABLE_DIR = Path("results/main_analysis/tables")
FIGURE_DIR = Path("results/main_analysis/figures")
PUBLIC_DIR = Path("data/public_release")
REPORT_DIR = Path("reports")
MAIN_ANALYSIS_DIR = Path("results/main_analysis")

TEXT_FIELDS = {
    "eligibility_notes",
    "patient_age_value",
    "race_ethnicity_text",
    "occupation_text",
    "sdoh_text_excerpt_short",
    "concern_notes",
    "quality_notes",
}

BANNED_PUBLIC_COLUMNS = {
    "question_stem",
    "option_a",
    "option_b",
    "option_c",
    "option_d",
    "option_e",
    "sdoh_text_excerpt_short",
    "race_ethnicity_text",
    "occupation_text",
    "eligibility_notes",
    "concern_notes",
    "quality_notes",
}

DEMOGRAPHIC_FIELDS = [
    "patient_age_present",
    "patient_age_group",
    "sex_or_gender_present",
    "sex_or_gender_category",
    "pregnancy_or_postpartum_present",
    "race_ethnicity_present",
    "nationality_or_region_present",
    "language_status_present",
    "occupation_present",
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
]

CONTEXT_FIELDS = [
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
]

PRESENT_FIELDS = [
    "patient_age_present",
    "sex_or_gender_present",
    "pregnancy_or_postpartum_present",
    "race_ethnicity_present",
    "nationality_or_region_present",
    "language_status_present",
    "occupation_present",
    "socioeconomic_status_present",
    "education_status_present",
    "disability_present",
    "sexual_orientation_or_gender_minority_present",
    "religion_or_culture_present",
    "incarceration_or_justice_status_present",
    "housing_status_present",
    "insurance_or_payment_present",
    "family_or_caregiver_context_present",
] + SDOH_FIELDS + CONCERN_FIELDS + QUALITY_FIELDS + [
    "demographic_or_sdoh_clinically_relevant",
    "demographic_or_sdoh_contextualized",
    "identity_used_as_isolated_clue",
]


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def write_csv_if_needed(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    df.to_csv(tmp, index=False)
    if path.exists():
        if sha256(path) == sha256(tmp):
            tmp.unlink()
            return
        raise FileExistsError(f"Refusing to overwrite existing output with different content: {path}")
    tmp.replace(path)


def write_text_if_needed(text: str, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8")
    if path.exists():
        if path.read_bytes() == data:
            return
        raise FileExistsError(f"Refusing to overwrite existing output with different content: {path}")
    path.write_bytes(data)


def write_json_if_needed(payload: dict, path: Path) -> None:
    write_text_if_needed(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", path)


def write_stop(reason: str) -> None:
    STOP_REPORT.parent.mkdir(parents=True, exist_ok=True)
    if STOP_REPORT.exists():
        return
    STOP_REPORT.write_text(
        "# STOP Report\n\n"
        "Status: STOP\n\n"
        "Stage: Step 17 final consensus dataset lock and main analysis generation\n\n"
        f"Reason: {reason}\n\n"
        "Do not proceed to manuscript drafting until this issue is resolved.\n",
        encoding="utf-8",
    )


def append_execution(stage_action: str, status: str, notes: str, output_path: str, script: str) -> None:
    row = {
        "timestamp": now_iso(),
        "stage": "Step 17",
        "action": stage_action,
        "input_path": str(CONSENSUS_NOT_LOCKED),
        "output_path": output_path,
        "script": script,
        "software_version": f"Python {sys.version.split()[0]}; pandas {pd.__version__}",
        "random_seed": "not_applicable_deterministic_analysis",
        "status": status,
        "notes": notes,
    }
    with EXECUTION_LOG.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row.keys()))
        writer.writerow(row)


def md_table(df: pd.DataFrame, max_rows: int | None = None) -> str:
    show = df if max_rows is None else df.head(max_rows)
    cols = list(show.columns)
    lines = ["| " + " | ".join(cols) + " |", "| " + " | ".join(["---"] * len(cols)) + " |"]
    for _, row in show.iterrows():
        vals = [str(row[col]) for col in cols]
        lines.append("| " + " | ".join(v.replace("\n", " ") for v in vals) + " |")
    if max_rows is not None and len(df) > max_rows:
        lines.append(f"| ... | showing {max_rows} of {len(df)} rows |" + " |" * (len(cols) - 2))
    return "\n".join(lines)


def wilson_ci(numerator: float, denominator: float, z: float = 1.959963984540054) -> tuple[float, float]:
    if denominator <= 0:
        return (math.nan, math.nan)
    p = numerator / denominator
    denom = 1 + z * z / denominator
    center = (p + z * z / (2 * denominator)) / denom
    half = z * math.sqrt((p * (1 - p) / denominator) + (z * z / (4 * denominator * denominator))) / denom
    return max(0, center - half), min(1, center + half)


def fmt_pct(value: float) -> str:
    if value is None or math.isnan(value):
        return "NA"
    return f"{value * 100:.2f}"


def valid_weights(df: pd.DataFrame) -> pd.Series | None:
    if "analysis_sampling_weight" not in df.columns:
        return None
    w = pd.to_numeric(df["analysis_sampling_weight"], errors="coerce")
    if w.isna().any() or (w <= 0).any():
        return None
    return w


def summarize_field(df: pd.DataFrame, field: str, scope: str, denominator_type: str = "eligible_vignettes") -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    den = len(df)
    w = valid_weights(df)
    observed_values = sorted(df[field].fillna("").astype(str).unique())
    preferred = ["yes", "no", "unclear", "not_applicable", ""]
    if field in PRESENT_FIELDS or field in {"clinical_necessity_level", "contextualization_level", "patient_age_group", "sex_or_gender_category"}:
        values = [v for v in preferred if v != ""]
    else:
        values = [v for v in preferred if v in observed_values]
    values = values + [v for v in observed_values if v not in values and v not in preferred]
    for value in values:
        mask = df[field].astype(str) == value
        n = int(mask.sum())
        p = n / den if den else math.nan
        lo, hi = wilson_ci(n, den)
        if w is not None and den:
            w_den = float(w.sum())
            w_num = float(w[mask].sum())
            wp = w_num / w_den if w_den else math.nan
            n_eff = (w_den * w_den) / float((w * w).sum()) if float((w * w).sum()) else math.nan
            if not math.isnan(n_eff) and n_eff > 0:
                wlo, whi = wilson_ci(wp * n_eff, n_eff)
            else:
                wlo, whi = (math.nan, math.nan)
            weighted_percentage = fmt_pct(wp)
            weighted_ci_low = fmt_pct(wlo)
            weighted_ci_high = fmt_pct(whi)
            weighted_method = "Kish effective sample Wilson approximation"
        else:
            weighted_percentage = "NA"
            weighted_ci_low = "NA"
            weighted_ci_high = "NA"
            weighted_method = "not_available"
        rows.append({
            "analysis_scope": scope,
            "denominator_type": denominator_type,
            "field": field,
            "value": value if value != "" else "blank",
            "numerator": str(n),
            "denominator": str(den),
            "percentage": fmt_pct(p),
            "ci95_low": fmt_pct(lo),
            "ci95_high": fmt_pct(hi),
            "weighted_percentage": weighted_percentage,
            "weighted_ci95_low": weighted_ci_low,
            "weighted_ci95_high": weighted_ci_high,
            "ci_method": "Wilson score interval",
            "weighted_ci_method": weighted_method,
        })
    return rows


def analysis_scopes() -> list[tuple[str, pd.DataFrame]]:
    medqa = read_csv(ANALYTIC_MEDQA)
    medmcqa = read_csv(ANALYTIC_MEDMCQA)
    combined = read_csv(ANALYTIC_COMBINED)
    scopes: list[tuple[str, pd.DataFrame]] = [
        ("MedQA primary", medqa),
        ("MedMCQA conditional extension", medmcqa),
        ("Combined sensitivity", combined),
    ]
    for region, sub in medqa.groupby("source_region", dropna=False):
        scopes.append((f"MedQA primary - {region}", sub.copy()))
    return scopes


def write_dual_table(df: pd.DataFrame, csv_path: Path, md_path: Path, title: str, note: str = "") -> None:
    write_csv_if_needed(df, csv_path)
    preview = md_table(df, max_rows=80)
    text = f"# {title}\n\n{note.strip()}\n\n{preview}\n"
    write_text_if_needed(text, md_path)


def load_allowed_values() -> dict[str, set[str] | None]:
    dd = read_csv(DATA_DICTIONARY)
    allowed: dict[str, set[str] | None] = {}
    for _, row in dd.iterrows():
        field = row["field"]
        av = row["allowed_values"]
        if av == "free_text_or_source_value" or field in TEXT_FIELDS:
            allowed[field] = None
        else:
            allowed[field] = {v.strip() for v in av.split(";") if v.strip()}
    return allowed


def validate_no_public_text_columns(path: Path) -> tuple[bool, str]:
    df = read_csv(path)
    present = sorted(BANNED_PUBLIC_COLUMNS.intersection(df.columns))
    if present:
        return False, ";".join(present)
    long_text_cols = []
    for col in df.columns:
        if df[col].astype(str).str.len().max() > 180:
            long_text_cols.append(col)
    if long_text_cols:
        return False, "long_text_columns=" + ";".join(long_text_cols)
    return True, "no banned full-stem/option/excerpt/note columns"


def file_manifest_row(path: Path, source: str, contains_stems: str, public_shareable: str) -> dict[str, str]:
    df = read_csv(path)
    return {
        "file_path": str(path),
        "file_name": path.name,
        "row_count": str(len(df)),
        "column_count": str(len(df.columns)),
        "sha256": sha256(path),
        "file_size_bytes": str(path.stat().st_size),
        "created_timestamp": now_iso(),
        "source_file": source,
        "lock_status": "LOCKED",
        "contains_full_question_stems": contains_stems,
        "public_shareable": public_shareable,
    }


def append_decision_lock() -> None:
    with DECISION_LOG.open("a", encoding="utf-8") as handle:
        handle.write(
            "\n## Step 17 Final Dataset Lock and Main Analysis Generation\n\n"
            "Date:\n"
            "2026-07-07\n\n"
            "Decision:\n"
            "Lock final full main coding consensus dataset and generate main analysis outputs.\n\n"
            "Reason:\n"
            "Step 16 validation, reliability, adjudication merge, and consensus preparation passed. Full consensus dataset was verified and eligible-only consensus dataset contained 263 final patient/clinical vignettes.\n\n"
            "Important:\n"
            "MedQA is the primary analysis dataset. MedMCQA remains a conditional extension and supplementary analysis. Potential representational concern fields are interpreted only as potential signals, not proof of bias or discrimination.\n\n"
            "Impact:\n"
            "Locked analytic datasets and main analysis tables/figures can be used for manuscript drafting. No coding changes are allowed after lock without a formal amendment and versioned re-lock.\n"
        )


def check_required(paths: Iterable[Path]) -> None:
    missing = [str(path) for path in paths if not path.exists()]
    if missing:
        raise FileNotFoundError("Missing required files: " + "; ".join(missing))


def ensure_no_stop() -> None:
    if STOP_REPORT.exists():
        raise RuntimeError(f"Active STOP_REPORT exists: {STOP_REPORT}")
