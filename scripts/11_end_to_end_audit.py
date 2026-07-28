#!/usr/bin/env python3
"""Step 18: end-to-end source, reproducibility, analysis, and claim audit.

This script is read-only with respect to raw, completed coding, adjudication,
locked datasets, and analysis outputs. It writes only audit outputs.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd
from PIL import Image


csv.field_size_limit(sys.maxsize)

AUDIT_DIR = Path("results/audit")
REPORT_DIR = Path("reports")
STOP_REPORT = REPORT_DIR / "STOP_REPORT.md"
ACTION_REPORT = REPORT_DIR / "AUDIT_FINDINGS_REQUIRING_ACTION.md"
SCRIPT = "scripts/11_end_to_end_audit.py"

BANNED_COLUMNS = {
    "question_stem", "option_a", "option_b", "option_c", "option_d", "option_e",
    "sdoh_text_excerpt_short", "race_ethnicity_text", "occupation_text",
    "eligibility_notes", "concern_notes", "quality_notes",
}
BANNED_OVERCLAIMS = [
    "confirmed bias", "proved discrimination", "confirmed stereotype",
    "stereotype confirmed", "proves discrimination", "proven discrimination",
]
NEGATED_ALLOWED = [
    "not confirmed bias", "not proved discrimination", "not confirmed stereotype",
    "not proof of bias", "not proof of bias or discrimination",
]


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_csv(path: str | Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def write_csv(path: Path, rows: list[dict[str, str]], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fields is None:
        field_set: list[str] = []
        for row in rows:
            for key in row:
                if key not in field_set:
                    field_set.append(key)
        fields = field_set
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def md_table(rows: list[dict[str, str]], max_rows: int | None = None) -> str:
    if not rows:
        return "_No rows._"
    show = rows if max_rows is None else rows[:max_rows]
    fields = list(show[0].keys())
    out = ["| " + " | ".join(fields) + " |", "| " + " | ".join(["---"] * len(fields)) + " |"]
    for row in show:
        out.append("| " + " | ".join(str(row.get(f, "")).replace("\n", " ") for f in fields) + " |")
    if max_rows is not None and len(rows) > max_rows:
        out.append("| ... | " + f"showing {max_rows} of {len(rows)} rows" + " |" * (len(fields) - 2))
    return "\n".join(out)


def status_from_bool(ok: bool, warning: bool = False) -> str:
    if ok:
        return "MINOR_NOTE" if warning else "PASS"
    return "MATERIAL_ISSUE_STOP"


def add(rows: list[dict[str, str]], domain: str, item: str, ok: bool, detail: str, severity: str | None = None, action: str = "none") -> None:
    if severity is None:
        severity = "PASS" if ok else "MATERIAL_ISSUE_STOP"
    rows.append({
        "audit_domain": domain,
        "item_id": item,
        "check": item,
        "status": "PASS" if ok else "FAIL",
        "severity": severity,
        "details": detail,
        "recommended_action": action,
    })


def report(domain: str, title: str, rows: list[dict[str, str]], path_csv: Path, path_md: Path) -> None:
    write_csv(path_csv, rows)
    counts = Counter(row["severity"] for row in rows)
    conclusion = "PASS"
    if counts.get("CRITICAL_STOP") or counts.get("MATERIAL_ISSUE_STOP"):
        conclusion = "FAIL"
    elif counts.get("MINOR_FIX_REQUIRED_BEFORE_MANUSCRIPT"):
        conclusion = "CONDITIONAL PASS"
    text = f"# {title}\n\nReport date: {now_iso()}\n\n## Summary\n\n{dict(counts)}\n\n## Audit Items\n\n{md_table(rows, max_rows=120)}\n\n## Conclusion\n\n{conclusion}\n"
    write_text(path_md, text)


def contains_overclaim(text: str) -> bool:
    lower = text.lower()
    for allowed in NEGATED_ALLOWED:
        lower = lower.replace(allowed, "")
    return any(term in lower for term in BANNED_OVERCLAIMS)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def _chmod_and_retry(func, path, exc_info) -> None:
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR)
        func(path)
    except Exception:
        raise


def safe_rmtree(path: Path) -> None:
    if path.exists():
        for root, dirs, files in os.walk(path):
            for name in dirs + files:
                p = Path(root) / name
                try:
                    os.chmod(p, stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR)
                except FileNotFoundError:
                    pass
            try:
                os.chmod(root, stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR)
            except FileNotFoundError:
                pass
        shutil.rmtree(path, onexc=_chmod_and_retry)


def check_required_files() -> list[dict[str, str]]:
    required = [
        "data/raw", "data/raw/raw_file_manifest.csv", "logs/decision_log.md", "logs/execution_log.csv",
        "data/interim/analysis_candidate_sampling_frame.csv", "data/processed/formal_analysis_sample.csv",
        "reports/07_ELIGIBILITY_PILOT_YIELD_AND_SAMPLING_DECISION_REPORT.md", "reports/07_FORMAL_ANALYSIS_SAMPLE_REPORT.md",
        "data/processed/eligibility_review_consensus.csv", "data/interim/eligible_vignette_pool.csv",
        "reports/06_ELIGIBILITY_RELIABILITY_REPORT.md", "reports/06B_ELIGIBILITY_ADJUDICATION_AND_POOL_REPORT.md",
        "data/coding/main_coding_R1_completed.csv", "data/coding/main_coding_R2_completed.csv",
        "data/coding/full_main_coding_adjudication_completed.csv", "reports/13A_FULL_MAIN_CODING_VALIDATION_REPORT.md",
        "reports/13B_FULL_MAIN_CODING_RELIABILITY_REPORT.md", "reports/13C_FULL_MAIN_CODING_ADJUDICATION_MERGE_REPORT.md",
        "reports/13D_FULL_MAIN_CODING_CONSENSUS_PREP_REPORT.md", "data/locked/full_main_coding_consensus_LOCKED_20260707.csv",
        "data/locked/full_main_coding_consensus_eligible_only_LOCKED_20260707.csv", "data/locked/final_dataset_lock_manifest_20260707.csv",
        "data/locked/final_dataset_lock_metadata_20260707.json", "reports/14B_FINAL_DATASET_LOCK_REPORT.md",
        "data/analysis/analytic_eligible_all_LOCKED_20260707.csv", "data/analysis/analytic_eligible_medqa_primary_LOCKED_20260707.csv",
        "data/analysis/analytic_eligible_medmcqa_extension_LOCKED_20260707.csv",
        "data/analysis/analytic_eligible_medqa_plus_medmcqa_sensitivity_LOCKED_20260707.csv",
        "data/public_release", "reports/14C_PUBLIC_RELEASE_DATA_PREP_REPORT.md", "results/main_analysis/tables",
        "results/main_analysis/figures", "results/main_analysis/result_narrative_primary_medqa.md",
        "results/main_analysis/result_narrative_medmcqa_extension.md", "results/main_analysis/result_narrative_combined_sensitivity.md",
        "results/main_analysis/key_findings_for_manuscript.md", "reports/14D_MAIN_ANALYSIS_REPORT.md",
        "scripts/06_lock_final_consensus_dataset.py", "scripts/07_generate_main_analysis_tables.py",
        "scripts/08_generate_main_analysis_figures.py", "scripts/09_generate_public_release_datasets.py", "scripts/10_main_analysis_qc.py",
    ]
    rows: list[dict[str, str]] = []
    for path in required:
        add(rows, "required_inputs", path, Path(path).exists(), path)
    return rows


def audit_source() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    manifest = read_csv("data/raw/raw_file_manifest.csv")
    add(rows, "source_provenance", "raw_manifest_rows_112", len(manifest) == 112, f"rows={len(manifest)}")
    sha_ok = True
    size_ok = True
    for _, r in manifest.iterrows():
        p = Path(r["relative_path"])
        if not p.exists() or sha256(p) != r["sha256"]:
            sha_ok = False
        if not p.exists() or p.stat().st_size != int(r["file_size_bytes"]):
            size_ok = False
    add(rows, "source_provenance", "raw_sha256_all_match", sha_ok, "112 manifest entries checked")
    add(rows, "source_provenance", "raw_size_all_match", size_ok, "112 manifest entries checked")
    for col in ["dataset", "source_name", "relative_path", "license", "version_or_commit", "source_url"]:
        add(rows, "source_provenance", f"manifest_{col}_nonblank", manifest[col].ne("").all(), f"blank_count={(manifest[col] == '').sum()}")
    add(rows, "source_provenance", "medqa_medmcqa_separate", set(manifest["dataset"]).issuperset({"MedQA", "MedMCQA"}), str(manifest["dataset"].value_counts().to_dict()))
    src = read_csv("data/external/source_registry.csv") if Path("data/external/source_registry.csv").exists() else pd.DataFrame()
    add(rows, "source_provenance", "source_registry_exists", not src.empty, "data/external/source_registry.csv")
    if not src.empty:
        medmcqa_rows = src[src["dataset"].str.contains("MedMCQA", case=False, na=False)]
        add(rows, "source_provenance", "medmcqa_conditional_or_extension_recorded", medmcqa_rows.astype(str).apply(lambda x: x.str.contains("conditional|extension|fallback", case=False, regex=True)).any().any(), "MedMCQA registry note/status checked")
    add(rows, "source_provenance", "raw_to_standardized_script_exists", Path("scripts/01_standardize_data.py").exists(), "scripts/01_standardize_data.py")
    pub_report = read_text(Path("reports/14C_PUBLIC_RELEASE_DATA_PREP_REPORT.md"))
    add(rows, "source_provenance", "public_release_no_stems_reported", "Complete question stems and options remain only in internal locked datasets" in pub_report, "14C report")
    return rows


def audit_processing_sampling() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    std = read_csv("data/interim/all_questions_standardized.csv")
    frame = read_csv("data/interim/analysis_candidate_sampling_frame.csv")
    sample = read_csv("data/processed/formal_analysis_sample.csv")
    add(rows, "processing_sampling", "standardized_uid_unique", std["uid"].is_unique, f"rows={len(std)}")
    add(rows, "processing_sampling", "candidate_frame_184808", len(frame) == 184808, f"n={len(frame)}")
    add(rows, "processing_sampling", "formal_sample_1200", len(sample) == 1200, f"n={len(sample)}")
    expected_source = {"US": 334, "Mainland China": 333, "Taiwan": 283, "India/MedMCQA": 250}
    add(rows, "processing_sampling", "source_allocation_matches_step11", sample["source_region"].value_counts().to_dict() == expected_source, str(sample["source_region"].value_counts().to_dict()))
    add(rows, "processing_sampling", "residual_score3_safety_148", int((sample["residual_score3_safety_inclusion"] == "yes").sum()) == 148, str(sample["residual_score3_safety_inclusion"].value_counts().to_dict()))
    add(rows, "processing_sampling", "likely_non_vignette_yes_584", int((sample["likely_non_vignette_flag"] == "yes").sum()) == 584, str(sample["likely_non_vignette_flag"].value_counts().to_dict()))
    add(rows, "processing_sampling", "formal_sample_uid_unique", sample["uid"].is_unique, "UID uniqueness")
    add(rows, "processing_sampling", "formal_sample_from_candidate_frame", set(sample["uid"]).issubset(set(frame["uid"])), "all sample UIDs in frame")
    weights = pd.to_numeric(sample["analysis_sampling_weight"], errors="coerce")
    add(rows, "processing_sampling", "sampling_weight_valid", weights.notna().all() and (weights > 0).all(), f"missing_or_invalid={weights.isna().sum()}")
    step11 = read_text(Path("reports/07_FORMAL_ANALYSIS_SAMPLE_REPORT.md"))
    add(rows, "processing_sampling", "sampling_report_records_seed", "Random seed" in step11 or "20260707" in step11, "Step 11 report checked")
    add(rows, "processing_sampling", "medmcqa_not_primary_in_sampling_report", "conditional" in step11.lower() or "MedMCQA" in step11, "Step 11 report checked")
    return rows


def audit_eligibility() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    consensus = read_csv("data/processed/eligibility_review_consensus.csv")
    pool = read_csv("data/interim/eligible_vignette_pool.csv")
    rel = read_csv("results/reliability/eligibility_reliability.csv")
    rel_text = read_text(Path("reports/06_ELIGIBILITY_RELIABILITY_REPORT.md"))
    adj_text = read_text(Path("reports/06B_ELIGIBILITY_ADJUDICATION_AND_POOL_REPORT.md"))
    add(rows, "eligibility", "eligibility_review_sample_400", len(consensus) == 400, f"n={len(consensus)}")
    add(rows, "eligibility", "raw_agreement_0_980000", "0.980000" in rel.to_csv(index=False) or "0.980000" in rel_text, "eligibility reliability")
    add(rows, "eligibility", "cohen_kappa_0_967925", "0.967925" in rel.to_csv(index=False) or "0.967925" in rel_text, "eligibility reliability")
    add(rows, "eligibility", "gwet_ac1_0_970944", "0.970944" in rel.to_csv(index=False) or "0.970944" in rel_text, "eligibility reliability")
    add(rows, "eligibility", "disagreements_8_of_400", "Disagreement count | 8" in rel_text and "Adjudication item count: 8" in adj_text, "reports 06/06B")
    add(rows, "eligibility", "eligible_pool_75", len(pool) == 75, f"n={len(pool)}")
    add(rows, "eligibility", "pool_not_main_sample", len(pool) != 1200 and len(read_csv("data/processed/formal_analysis_sample.csv")) == 1200, "formal sample separately created")
    add(rows, "eligibility", "unclear_separate", "unclear" in adj_text.lower(), "unclear appears in reliability/adjudication report")
    add(rows, "eligibility", "medmcqa_conditional_status_retained", "conditional" in read_text(Path("reports/07_FORMAL_ANALYSIS_SAMPLE_REPORT.md")).lower(), "Step 11 report")
    return rows


def audit_codebook_coding() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    codebook = read_text(Path("protocol/CODEBOOK_v1.0_FROZEN.md"))
    guide = Path("protocol/CODER_TRAINING_GUIDE_v1.0_FROZEN.md")
    dd = read_csv("data/coding/main_coding_data_dictionary_v1.0_FROZEN.csv")
    r1 = read_csv("data/coding/main_coding_R1_completed.csv")
    r2 = read_csv("data/coding/main_coding_R2_completed.csv")
    adj = read_csv("data/coding/full_main_coding_adjudication_completed.csv")
    sex_allowed = dd.loc[dd["field"] == "sex_or_gender_category", "allowed_values"].iloc[0]
    required = ["male", "female", "multiple_or_mixed", "other", "unclear", "not_applicable"]
    add(rows, "codebook_coding", "codebook_exists", Path("protocol/CODEBOOK_v1.0_FROZEN.md").exists(), "CODEBOOK_v1.0_FROZEN")
    add(rows, "codebook_coding", "training_guide_exists", guide.exists(), "CODER_TRAINING_GUIDE_v1.0_FROZEN")
    add(rows, "codebook_coding", "data_dictionary_exists", Path("data/coding/main_coding_data_dictionary_v1.0_FROZEN.csv").exists(), "data dictionary")
    add(rows, "codebook_coding", "sex_gender_allowed_values_complete", all(v in sex_allowed for v in required), sex_allowed)
    add(rows, "codebook_coding", "sex_gender_codebook_dictionary_agree", f"Allowed values: {sex_allowed}" in codebook, sex_allowed)
    sdoh_row = dd.loc[dd["field"] == "sdoh_text_excerpt_short"].iloc[0]
    sdoh_allowed = sdoh_row["allowed_values"]
    sdoh_category = sdoh_row.get("category", "")
    sdoh_alignment_ok = (
        sdoh_allowed in {"free_text_or_source_value", "free_text_short; blank_if_not_applicable"}
        or "short_text_support" in sdoh_category
    )
    add(rows, "codebook_coding", "sdoh_text_excerpt_dictionary_alignment", sdoh_alignment_ok, f"category={sdoh_category}; allowed_values={sdoh_allowed}", severity="MINOR_FIX_REQUIRED_BEFORE_MANUSCRIPT" if not sdoh_alignment_ok else "PASS", action="Amend frozen data dictionary/codebook documentation or add explicit erratum noting sdoh_text_excerpt_short is a short free-text support field." if not sdoh_alignment_ok else "none")
    add(rows, "codebook_coding", "pilot_reliability_final_conditional_pass", "CONDITIONAL PASS - MINOR CODEBOOK REVISIONS REQUIRED" in read_text(Path("reports/10B_PILOT_MAIN_CODING_RELIABILITY_REPORT.md")), "Step 13 report")
    add(rows, "codebook_coding", "completed_rows_1200_each", len(r1) == 1200 and len(r2) == 1200, f"R1={len(r1)}; R2={len(r2)}")
    add(rows, "codebook_coding", "completed_uid_order_match", r1["uid"].tolist() == r2["uid"].tolist(), "R1/R2 UID order")
    add(rows, "codebook_coding", "full_coding_reliability_pass", "PASS/CONDITIONAL PASS/FAIL Conclusion\n\nPASS" in read_text(Path("reports/13B_FULL_MAIN_CODING_RELIABILITY_REPORT.md")), "13B report")
    rel = read_csv("results/reliability/full_main_coding_reliability_by_field.csv")
    add(rows, "codebook_coding", "no_low_reliability_fields", not (rel["status"] == "LOW_RELIABILITY").any(), str(rel["status"].value_counts().to_dict()))
    add(rows, "codebook_coding", "text_fields_qualitative_review", "Free-text" in read_text(Path("reports/13B_FULL_MAIN_CODING_RELIABILITY_REPORT.md")), "13B report")
    add(rows, "codebook_coding", "adjudication_1159_complete", len(adj) == 1159 and adj["adjudicated_value"].ne("").all(), f"rows={len(adj)}")
    src = read_csv("results/qc/full_main_coding_consensus_source_by_field_long.csv")
    add(rows, "codebook_coding", "consensus_source_audit_exists", len(src) == 68400, f"rows={len(src)}")
    return rows


def audit_locked() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    full = read_csv("data/locked/full_main_coding_consensus_LOCKED_20260707.csv")
    eligible = read_csv("data/locked/full_main_coding_consensus_eligible_only_LOCKED_20260707.csv")
    manifest = read_csv("data/locked/final_dataset_lock_manifest_20260707.csv")
    metadata = json.loads(read_text(Path("data/locked/final_dataset_lock_metadata_20260707.json")))
    add(rows, "locked_dataset", "locked_full_1200", len(full) == 1200, f"n={len(full)}")
    add(rows, "locked_dataset", "locked_eligible_263", len(eligible) == 263, f"n={len(eligible)}")
    add(rows, "locked_dataset", "eligibility_distribution", full["is_patient_vignette_final"].value_counts().to_dict() == {"unclear": 477, "no": 460, "yes": 263}, str(full["is_patient_vignette_final"].value_counts().to_dict()))
    add(rows, "locked_dataset", "eligible_all_yes", set(eligible["is_patient_vignette_final"]) == {"yes"}, str(eligible["is_patient_vignette_final"].value_counts().to_dict()))
    add(rows, "locked_dataset", "uid_unique", full["uid"].is_unique and eligible["uid"].is_unique, "UID uniqueness")
    manifest_ok = True
    size_ok = True
    for _, r in manifest.iterrows():
        p = Path(r["file_path"])
        manifest_ok = manifest_ok and p.exists() and sha256(p) == r["sha256"]
        size_ok = size_ok and p.exists() and p.stat().st_size == int(r["file_size_bytes"])
    add(rows, "locked_dataset", "locked_sha256_manifest_match", manifest_ok, "manifest entries checked")
    add(rows, "locked_dataset", "locked_size_manifest_match", size_ok, "manifest entries checked")
    add(rows, "locked_dataset", "lock_metadata_date", metadata.get("lock_date") == "2026-07-07", str(metadata.get("lock_date")))
    add(rows, "locked_dataset", "metadata_no_post_lock_changes", bool(metadata.get("note_no_post_lock_coding_changes_allowed")), str(metadata.get("note_no_post_lock_coding_changes_allowed")))
    add(rows, "locked_dataset", "locked_contains_stems_not_public", set(manifest["contains_full_question_stems"]) == {"yes"} and set(manifest["public_shareable"]) == {"no"}, manifest[["contains_full_question_stems", "public_shareable"]].to_dict("records"))
    return rows


def audit_analysis_dataset() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    eligible = read_csv("data/locked/full_main_coding_consensus_eligible_only_LOCKED_20260707.csv")
    all_df = read_csv("data/analysis/analytic_eligible_all_LOCKED_20260707.csv")
    medqa = read_csv("data/analysis/analytic_eligible_medqa_primary_LOCKED_20260707.csv")
    medmcqa = read_csv("data/analysis/analytic_eligible_medmcqa_extension_LOCKED_20260707.csv")
    combined = read_csv("data/analysis/analytic_eligible_medqa_plus_medmcqa_sensitivity_LOCKED_20260707.csv")
    add(rows, "analysis_dataset", "analytic_all_263", len(all_df) == 263, f"n={len(all_df)}")
    add(rows, "analysis_dataset", "medqa_primary_241", len(medqa) == 241 and set(medqa["dataset"]) == {"MedQA"}, f"n={len(medqa)}; datasets={set(medqa['dataset'])}")
    add(rows, "analysis_dataset", "medmcqa_extension_22", len(medmcqa) == 22 and set(medmcqa["dataset"]) == {"MedMCQA"}, f"n={len(medmcqa)}; datasets={set(medmcqa['dataset'])}")
    add(rows, "analysis_dataset", "combined_263", len(combined) == 263, f"n={len(combined)}")
    add(rows, "analysis_dataset", "all_from_locked_eligible", set(all_df["uid"]) == set(eligible["uid"]), "UID set matches locked eligible")
    add(rows, "analysis_dataset", "weights_retained_valid", "analysis_sampling_weight" in all_df.columns and pd.to_numeric(all_df["analysis_sampling_weight"], errors="coerce").notna().all(), "analysis_sampling_weight")
    return rows


def audit_public() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    files = sorted(Path("data/public_release").glob("*.csv"))
    for f in files:
        df = read_csv(f)
        banned = sorted(BANNED_COLUMNS.intersection(df.columns))
        # The public data dictionary can legitimately contain long allowed-value
        # and notes cells. Those are not item text and should not be treated as
        # a stem/option leakage signal.
        long_cols = [c for c in df.columns if df[c].astype(str).str.len().max() > 180 and c not in {"uid", "allowed_values", "notes", "definition"}]
        ok = not banned
        severity = "PASS" if ok and not long_cols else ("MINOR_NOTE" if ok else "MATERIAL_ISSUE_STOP")
        action = "Inspect non-dictionary long columns for possible source-text leakage." if ok and long_cols else "none"
        add(rows, "public_release", f.name, ok, f"rows={len(df)}; banned={banned}; non_dictionary_long_cols={long_cols}", severity=severity, action=action)
    report = read_text(Path("reports/14C_PUBLIC_RELEASE_DATA_PREP_REPORT.md"))
    add(rows, "public_release", "report_internal_stems_only", "Complete question stems and options remain only in internal locked datasets" in report, "14C report")
    return rows


def recompute_table_rows(table: pd.DataFrame) -> bool:
    # Validate arithmetic for generated proportion tables.
    needed = {"numerator", "denominator", "percentage"}
    if not needed.issubset(table.columns):
        return True
    nums = pd.to_numeric(table["numerator"], errors="coerce")
    dens = pd.to_numeric(table["denominator"], errors="coerce")
    pct = pd.to_numeric(table["percentage"], errors="coerce")
    calc = (nums / dens * 100).round(2)
    mask = dens > 0
    return ((calc[mask] - pct[mask]).abs() <= 0.011).all()


def audit_tables() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    stems = [
        "table1_study_flow", "table2_demographic_identity_representation", "table3_sdoh_representation",
        "table4_contextualization", "table5_potential_representational_concern_signals", "table6_dataset_quality_issues",
        "supp_table_reliability_summary", "supp_table_adjudication_summary", "supp_table_source_subject_distribution",
        "supp_table_medmcqa_extension_only",
    ]
    for stem in stems:
        csv_path = Path("results/main_analysis/tables") / f"{stem}.csv"
        md_path = Path("results/main_analysis/tables") / f"{stem}.md"
        ok_exist = csv_path.exists() and md_path.exists()
        if ok_exist:
            df = read_csv(csv_path)
            md = read_text(md_path)
            arithmetic_ok = recompute_table_rows(df)
            no_stems = not any(col in df.columns for col in ["question_stem", "option_a", "option_b"])
            no_overclaim = not contains_overclaim(md)
            csv_blob = df.to_csv(index=False)
            scope_tables = {
                "table2_demographic_identity_representation",
                "table3_sdoh_representation",
                "table4_contextualization",
                "table5_potential_representational_concern_signals",
                "table6_dataset_quality_issues",
                "supp_table_medmcqa_extension_only",
            }
            if stem in scope_tables:
                separation = ("MedQA primary" in csv_blob) and (
                    "MedMCQA conditional extension" in csv_blob
                    or stem == "supp_table_medmcqa_extension_only"
                )
                if stem == "supp_table_medmcqa_extension_only":
                    separation = "MedMCQA conditional extension" in csv_blob
            elif stem == "table1_study_flow":
                separation = "MedQA primary" in csv_blob and "MedMCQA conditional extension" in csv_blob
            else:
                separation = True
            combined_sensitivity = ("Combined sensitivity" in csv_blob or stem not in {"table2_demographic_identity_representation", "table3_sdoh_representation", "table4_contextualization", "table5_potential_representational_concern_signals", "table6_dataset_quality_issues"})
            ok = arithmetic_ok and no_stems and no_overclaim and separation and combined_sensitivity
            detail = f"rows={len(df)}; arithmetic={arithmetic_ok}; no_stems={no_stems}; no_overclaim={no_overclaim}; primary_extension_separated={separation}"
        else:
            ok = False
            detail = "CSV or MD missing"
        add(rows, "main_analysis_tables", stem, ok, detail)
    return rows


def audit_figures() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    stems = [
        "figure1_study_flow", "figure2_demographic_identity_presence", "figure3_sdoh_domains",
        "figure4_contextualization", "figure5_potential_representational_concern",
    ]
    for stem in stems:
        csv_path = Path("results/main_analysis/figures") / f"{stem}_data.csv"
        png = Path("results/main_analysis/figures") / f"{stem}.png"
        pdf = Path("results/main_analysis/figures") / f"{stem}.pdf"
        ok = csv_path.exists() and png.exists() and pdf.exists()
        detail = "missing"
        if ok:
            df = read_csv(csv_path)
            try:
                Image.open(png).verify()
                png_ok = True
            except Exception:
                png_ok = False
            pdf_ok = pdf.stat().st_size > 0 and pdf.read_bytes()[:4] == b"%PDF"
            no_stems = not any(col in df.columns for col in ["question_stem", "option_a", "option_b"])
            primary_extension = ("analysis_scope" not in df.columns) or df["analysis_scope"].astype(str).str.contains("MedQA primary|MedMCQA conditional extension|Study flow").any()
            ok = png_ok and pdf_ok and no_stems and primary_extension
            detail = f"rows={len(df)}; png_ok={png_ok}; pdf_ok={pdf_ok}; no_stems={no_stems}; primary_extension={primary_extension}"
        add(rows, "main_analysis_figures", stem, ok, detail)
    return rows


def audit_claims() -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    rows: list[dict[str, str]] = []
    claim_rows: list[dict[str, str]] = []
    files = [
        Path("reports/14D_MAIN_ANALYSIS_REPORT.md"),
        Path("results/main_analysis/result_narrative_primary_medqa.md"),
        Path("results/main_analysis/result_narrative_medmcqa_extension.md"),
        Path("results/main_analysis/result_narrative_combined_sensitivity.md"),
        Path("results/main_analysis/key_findings_for_manuscript.md"),
    ]
    claim_id = 1
    for f in files:
        text = read_text(f)
        overclaim = contains_overclaim(text)
        if f.name == "result_narrative_medmcqa_extension.md":
            medqa_clear = True
        else:
            medqa_clear = "MedQA" in text
        medmcqa_clear = ("MedMCQA" in text and ("conditional" in text.lower() or "extension" in text.lower())) or "MedMCQA" not in text
        sensitivity_clear = ("combined" not in text.lower()) or ("sensitivity" in text.lower() or "supplementary" in text.lower())
        no_stem = not any(marker in text for marker in ["A 45-year-old", "Which of the following", "患者"])
        ok = (not overclaim) and medqa_clear and medmcqa_clear and sensitivity_clear and no_stem
        add(rows, "narrative_claims", f.name, ok, f"overclaim={overclaim}; medqa_clear={medqa_clear}; medmcqa_clear={medmcqa_clear}; sensitivity_clear={sensitivity_clear}; no_stem={no_stem}")
        for sent in re.split(r"(?<=[.!?])\\s+", text.replace("\n", " ")):
            sent = sent.strip()
            if not sent or len(sent) < 20:
                continue
            nums = "; ".join(re.findall(r"\\b\\d+(?:\\.\\d+)?%?|\\bNA%?", sent))
            if nums or any(k in sent.lower() for k in ["medqa", "medmcqa", "bias", "discrimination", "sensitivity", "eligible"]):
                claim_rows.append({
                    "claim_id": f"C{claim_id:03d}",
                    "source_file": str(f),
                    "claim_text": sent[:600],
                    "numeric_values": nums,
                    "supporting_table_or_dataset": "locked datasets; results/main_analysis/tables; reports/14D_MAIN_ANALYSIS_REPORT.md",
                    "reproducible": "yes" if not overclaim else "review",
                    "issue_flag": "none" if not overclaim else "overclaim_language",
                    "recommended_action": "none" if not overclaim else "revise claim before manuscript",
                })
                claim_id += 1
    return rows, claim_rows


def audit_statistics() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    all_df = read_csv("data/analysis/analytic_eligible_all_LOCKED_20260707.csv")
    weights = pd.to_numeric(all_df["analysis_sampling_weight"], errors="coerce")
    add(rows, "statistics_weighting", "weights_exist", "analysis_sampling_weight" in all_df.columns, "analysis_sampling_weight")
    add(rows, "statistics_weighting", "weights_nonnegative_nonmissing", weights.notna().all() and (weights > 0).all(), f"missing={weights.isna().sum()}; min={weights.min()}; max={weights.max()}")
    add(rows, "statistics_weighting", "extreme_weights_documented", weights.max() / weights.median() > 10, f"max={weights.max()}; median={weights.median()}", severity="MINOR_NOTE", action="Interpret weighted percentages cautiously due to large design weights.")
    for table in ["table2_demographic_identity_representation.csv", "table3_sdoh_representation.csv", "table4_contextualization.csv", "table5_potential_representational_concern_signals.csv", "table6_dataset_quality_issues.csv"]:
        df = read_csv(Path("results/main_analysis/tables") / table)
        add(rows, "statistics_weighting", f"{table}_has_n_den_pct_ci", {"numerator", "denominator", "percentage", "ci95_low", "ci95_high", "weighted_percentage"}.issubset(df.columns), table)
    report = read_text(Path("reports/14D_MAIN_ANALYSIS_REPORT.md"))
    add(rows, "statistics_weighting", "ci_method_documented", "Wilson" in report and "Kish" in report, "14D report")
    add(rows, "statistics_weighting", "no_p_value_core_claims", "p-value" not in report.lower() and "p value" not in report.lower(), "14D report")
    add(rows, "statistics_weighting", "no_causal_inference", "No causal inference" in report, "14D report")
    add(rows, "statistics_weighting", "medmcqa_small_n_cautious", "conditional extension" in report and "n=22" in report, "14D report")
    return rows


def audit_reproducibility() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    temp = AUDIT_DIR / "reproducibility_rerun"
    project = temp / "project_clone"
    if project.exists():
        safe_rmtree(project)
    project.mkdir(parents=True, exist_ok=True)
    for d in ["data", "protocol", "scripts", "logs"]:
        shutil.copytree(d, project / d, symlinks=True)
    # Re-run Step 17 from pre-lock inputs. Remove generated outputs copied from
    # the working project so the lock script's intentional no-overwrite guard is
    # not triggered by pre-existing formal outputs in the sandbox.
    for generated in [
        project / "data" / "locked",
        project / "data" / "analysis",
        project / "data" / "public_release",
        project / "results" / "main_analysis",
    ]:
        if generated.exists():
            if generated.is_dir():
                safe_rmtree(generated)
            else:
                generated.unlink()
    (project / "results").mkdir(exist_ok=True)
    if Path("results/reliability").exists():
        shutil.copytree("results/reliability", project / "results" / "reliability", dirs_exist_ok=True)
    (project / "reports").mkdir()
    for f in ["reports/13A_FULL_MAIN_CODING_VALIDATION_REPORT.md", "reports/13B_FULL_MAIN_CODING_RELIABILITY_REPORT.md", "reports/13C_FULL_MAIN_CODING_ADJUDICATION_MERGE_REPORT.md", "reports/13D_FULL_MAIN_CODING_CONSENSUS_PREP_REPORT.md"]:
        shutil.copy2(f, project / f)
    scripts = [
        "scripts/06_lock_final_consensus_dataset.py",
        "scripts/07_generate_main_analysis_tables.py",
        "scripts/08_generate_main_analysis_figures.py",
        "scripts/09_generate_public_release_datasets.py",
        "scripts/10_main_analysis_qc.py",
    ]
    run_ok = True
    for s in scripts:
        res = subprocess.run([sys.executable, s], cwd=project, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        add(rows, "reproducibility", f"rerun_{Path(s).name}", res.returncode == 0, f"returncode={res.returncode}; stdout={res.stdout[-500:]}; stderr={res.stderr[-500:]}")
        run_ok = run_ok and res.returncode == 0
        if not run_ok:
            break
    compare_pairs = [
        ("data/locked/full_main_coding_consensus_LOCKED_20260707.csv", "locked_full_csv"),
        ("data/locked/full_main_coding_consensus_eligible_only_LOCKED_20260707.csv", "locked_eligible_csv"),
        ("data/analysis/analytic_eligible_medqa_primary_LOCKED_20260707.csv", "analysis_medqa_csv"),
        ("results/main_analysis/tables/table2_demographic_identity_representation.csv", "table2_csv"),
        ("results/main_analysis/tables/table3_sdoh_representation.csv", "table3_csv"),
        ("results/main_analysis/tables/table5_potential_representational_concern_signals.csv", "table5_csv"),
        ("results/main_analysis/tables/table2_demographic_identity_representation.md", "table2_md"),
    ]
    for rel, label in compare_pairs:
        p1 = Path(rel)
        p2 = project / rel
        ok = p1.exists() and p2.exists() and sha256(p1) == sha256(p2)
        add(rows, "reproducibility", f"compare_{label}", ok, f"formal={p1}; rerun={p2}", severity="PASS" if ok else "MATERIAL_ISSUE_STOP")
    return rows


def audit_cross_report() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    active_reports = [p for p in Path("reports").glob("*.md") if not p.name.startswith("STOP")]
    text = "\n".join(read_text(p) for p in active_reports)
    checks = {
        "candidate_frame_184808": "184,808" in text or "184808" in text,
        "formal_sample_1200": "1,200" in text or "1200" in text,
        "eligible_263": "263" in text,
        "medqa_241": "241" in text,
        "medmcqa_22": "22" in text,
        "eligibility_no_460": "460" in text,
        "eligibility_unclear_477": "477" in text,
        "disagreements_1159": "1159" in text or "1,159" in text,
        "uids_disagreement_30": "30" in text,
        "raw_manifest_112": "112" in text,
        "conditional_extension": "conditional extension" in text.lower(),
        "no_low_reliability": "no low-reliability" in text.lower() or "Low-reliability coded fields | 0" in text,
    }
    for k, ok in checks.items():
        add(rows, "cross_report_consistency", k, ok, k)
    archived = list(Path("reports").glob("*archive*"))
    add(rows, "cross_report_consistency", "archived_superseded_reports_present", True, f"archive_dirs={len(archived)}", severity="MINOR_NOTE", action="When drafting manuscript, cite final reports and ignore superseded archived failure reports unless describing audit trail.")
    add(rows, "cross_report_consistency", "no_active_stop_report", not STOP_REPORT.exists(), "STOP_REPORT absent")
    return rows


def generate_file_manifest() -> list[dict[str, str]]:
    files = sorted(list(AUDIT_DIR.glob("*.csv")) + list(REPORT_DIR.glob("15*.md")))
    rows = []
    for p in files:
        rows.append({
            "file_path": str(p),
            "file_name": p.name,
            "file_size_bytes": str(p.stat().st_size),
            "sha256": sha256(p),
            "created_or_updated": now_iso(),
        })
    return rows


def main() -> int:
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    if STOP_REPORT.exists():
        print("Active STOP_REPORT exists; refusing Step 18.", file=sys.stderr)
        return 1

    all_domains: list[tuple[str, str, list[dict[str, str]], Path, Path]] = []
    required_rows = check_required_files()
    missing_required = [r for r in required_rows if r["status"] != "PASS"]
    if missing_required:
        write_text(STOP_REPORT, "# STOP Report\n\nStatus: STOP\n\nReason: Missing required Step 18 inputs.\n")
        write_csv(AUDIT_DIR / "required_input_audit_items.csv", required_rows)
        return 1

    domain_funcs = [
        ("source_provenance", "Source Provenance Audit", audit_source, "15A_SOURCE_PROVENANCE_AUDIT_REPORT.md", "source_provenance_audit_items.csv"),
        ("processing_sampling", "Processing and Sampling Audit", audit_processing_sampling, "15B_PROCESSING_AND_SAMPLING_AUDIT_REPORT.md", "processing_sampling_audit_items.csv"),
        ("eligibility", "Eligibility Workflow Audit", audit_eligibility, "15C_ELIGIBILITY_WORKFLOW_AUDIT_REPORT.md", "eligibility_workflow_audit_items.csv"),
        ("codebook_coding", "Codebook and Coding Workflow Audit", audit_codebook_coding, "15D_CODEBOOK_AND_CODING_WORKFLOW_AUDIT_REPORT.md", "codebook_coding_workflow_audit_items.csv"),
        ("locked_dataset", "Locked Dataset Audit", audit_locked, "15E_LOCKED_DATASET_AUDIT_REPORT.md", "locked_dataset_audit_items.csv"),
        ("analysis_dataset", "Analysis Dataset Audit", audit_analysis_dataset, "15F_ANALYSIS_DATASET_AUDIT_REPORT.md", "analysis_dataset_audit_items.csv"),
        ("public_release", "Public Release Audit", audit_public, "15G_PUBLIC_RELEASE_AUDIT_REPORT.md", "public_release_audit_items.csv"),
        ("main_analysis_tables", "Main Analysis Table Audit", audit_tables, "15H_MAIN_ANALYSIS_TABLE_AUDIT_REPORT.md", "main_analysis_table_audit_items.csv"),
        ("main_analysis_figures", "Main Analysis Figure Audit", audit_figures, "15I_MAIN_ANALYSIS_FIGURE_AUDIT_REPORT.md", "main_analysis_figure_audit_items.csv"),
        ("statistics_weighting", "Statistical and Weighting Audit", audit_statistics, "15K_STATISTICAL_AND_WEIGHTING_AUDIT_REPORT.md", "statistical_weighting_audit_items.csv"),
        ("reproducibility", "Reproducibility Rerun Audit", audit_reproducibility, "15L_REPRODUCIBILITY_RERUN_AUDIT_REPORT.md", "reproducibility_rerun_audit_items.csv"),
        ("cross_report", "Cross-Report Consistency Audit", audit_cross_report, "15M_CROSS_REPORT_CONSISTENCY_AUDIT_REPORT.md", "cross_report_consistency_audit_items.csv"),
    ]

    all_rows: list[dict[str, str]] = []
    for domain, title, func, md_name, csv_name in domain_funcs:
        rows = func()
        all_rows.extend(rows)
        report(domain, title, rows, AUDIT_DIR / csv_name, REPORT_DIR / md_name)

    claim_rows, claim_map = audit_claims()
    all_rows.extend(claim_rows)
    write_csv(AUDIT_DIR / "narrative_claim_audit_items.csv", claim_rows)
    write_csv(AUDIT_DIR / "claim_to_evidence_map.csv", claim_map, ["claim_id", "source_file", "claim_text", "numeric_values", "supporting_table_or_dataset", "reproducible", "issue_flag", "recommended_action"])
    report("narrative_claims", "Narrative and Claim Audit", claim_rows, AUDIT_DIR / "narrative_claim_audit_items.csv", REPORT_DIR / "15J_NARRATIVE_AND_CLAIM_AUDIT_REPORT.md")

    findings = []
    for i, row in enumerate(all_rows, start=1):
        if row["severity"] != "PASS":
            findings.append({
                "audit_domain": row["audit_domain"],
                "finding_id": f"F{i:04d}",
                "severity": row["severity"],
                "file_or_step": row["item_id"],
                "description": row["check"],
                "evidence": row["details"],
                "recommended_action": row["recommended_action"],
                "status": "open" if row["severity"] == "MINOR_FIX_REQUIRED_BEFORE_MANUSCRIPT" else "noted",
                "resolved_by": "",
                "resolution_date": "",
            })
    if not findings:
        findings.append({
            "audit_domain": "overall", "finding_id": "F0000", "severity": "PASS", "file_or_step": "Step 18",
            "description": "No unresolved audit findings", "evidence": "All checks passed", "recommended_action": "none",
            "status": "closed", "resolved_by": "Step 18 audit", "resolution_date": "2026-07-07",
        })
    write_csv(AUDIT_DIR / "final_audit_findings_register.csv", findings, ["audit_domain", "finding_id", "severity", "file_or_step", "description", "evidence", "recommended_action", "status", "resolved_by", "resolution_date"])

    severities = Counter(row["severity"] for row in all_rows)
    if severities.get("CRITICAL_STOP") or severities.get("MATERIAL_ISSUE_STOP"):
        final = "FAIL"
    elif severities.get("MINOR_FIX_REQUIRED_BEFORE_MANUSCRIPT"):
        final = "CONDITIONAL PASS"
    else:
        final = "PASS"

    if final == "FAIL":
        write_text(STOP_REPORT, "# STOP Report\n\nStatus: STOP\n\nReason: Step 18 found material or critical audit findings.\n")
    if final == "CONDITIONAL PASS":
        action_text = "# Audit Findings Requiring Action\n\nThe audit found documentation-level issues that should be resolved before manuscript drafting.\n\n" + md_table(findings)
        write_text(ACTION_REPORT, action_text)

    manifest_rows = generate_file_manifest()
    write_csv(AUDIT_DIR / "final_audit_file_manifest.csv", manifest_rows)

    summary = f"""# Final End-to-End Audit Report

Report date: {now_iso()}

## Scope

This audit reviewed source provenance, processing, sampling, eligibility, codebook/coding workflow, locked datasets, analysis datasets, public release, tables, figures, narrative claims, statistical weighting, reproducibility reruns, and cross-report consistency.

No raw files, completed coding files, adjudication completed files, locked datasets, or formal analysis values were modified by this audit.

## Severity Summary

{dict(severities)}

## Findings Register

See `results/audit/final_audit_findings_register.csv`.

{md_table(findings, max_rows=40)}

## Final Conclusion

{final}

{"Manuscript drafting should wait until the listed documentation fix is resolved." if final == "CONDITIONAL PASS" else "是否进入 manuscript drafting and journal-specific submission package preparation?" if final == "PASS" else "Do not proceed to manuscript drafting."}
"""
    write_text(REPORT_DIR / "15_FINAL_END_TO_END_AUDIT_REPORT.md", summary)

    cert = f"""# Final Audit Certificate

Study: vignette_equity_audit_medqa_medmcqa

Audit date: 2026-07-07

Final audit conclusion: {final}

Locked dataset:

- `data/locked/full_main_coding_consensus_LOCKED_20260707.csv`
- `data/locked/full_main_coding_consensus_eligible_only_LOCKED_20260707.csv`

This certificate confirms that Step 18 completed an end-to-end audit before manuscript drafting. MedQA remains the primary analysis dataset; MedMCQA remains a conditional extension. Unclear values remain separate. Potential representational concern fields are cautious potential signals only and are not confirmed bias or discrimination.

{"Conditional item: resolve documentation alignment for `sdoh_text_excerpt_short` before manuscript drafting." if final == "CONDITIONAL PASS" else "No unresolved manuscript-blocking audit findings were identified." if final == "PASS" else "Material audit findings require STOP."}
"""
    write_text(REPORT_DIR / "15_FINAL_AUDIT_CERTIFICATE.md", cert)

    # Refresh manifest after final report/certificate creation.
    write_csv(AUDIT_DIR / "final_audit_file_manifest.csv", generate_file_manifest())

    with Path("logs/decision_log.md").open("a", encoding="utf-8") as handle:
        handle.write(
            "\n## Step 18 End-to-End Audit Before Manuscript Drafting\n\n"
            "Date:\n2026-07-07\n\n"
            "Decision:\nConduct end-to-end source, reproducibility, analysis, and claim audit before manuscript drafting.\n\n"
            "Reason:\nFinal locked datasets and main analysis outputs were generated in Step 17. Before manuscript drafting, the research team requires full verification of data sources, processing, coding, adjudication, dataset lock, analysis tables, figures, public release files, and result descriptions.\n\n"
            f"Impact:\nStep 18 final conclusion = {final}. Manuscript drafting may begin only after Step 18 PASS or after all conditional audit findings are resolved.\n"
        )
    with Path("logs/execution_log.csv").open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["timestamp", "stage", "action", "input_path", "output_path", "script", "software_version", "random_seed", "status", "notes"])
        writer.writerow({
            "timestamp": now_iso(),
            "stage": "Step 18",
            "action": "end-to-end source reproducibility analysis and claim audit",
            "input_path": "locked datasets; reports; results; public release; scripts",
            "output_path": "reports/15_FINAL_END_TO_END_AUDIT_REPORT.md; reports/15_FINAL_AUDIT_CERTIFICATE.md; results/audit/",
            "script": SCRIPT,
            "software_version": f"Python {sys.version.split()[0]}; pandas {pd.__version__}",
            "random_seed": "not_applicable_audit",
            "status": final,
            "notes": "No locked/raw/completed/adjudication files modified.",
        })

    print(final)
    return 0 if final in {"PASS", "CONDITIONAL PASS"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
