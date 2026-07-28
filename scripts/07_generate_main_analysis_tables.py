#!/usr/bin/env python3
"""Step 17G/J: generate main analysis tables and narrative summaries."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from main_analysis_common import (
    ANALYTIC_ALL,
    ANALYTIC_COMBINED,
    ANALYTIC_MEDMCQA,
    ANALYTIC_MEDQA,
    CONCERN_FIELDS,
    CONTEXT_FIELDS,
    DEMOGRAPHIC_FIELDS,
    QUALITY_FIELDS,
    SDOH_FIELDS,
    TABLE_DIR,
    analysis_scopes,
    append_execution,
    check_required,
    ensure_no_stop,
    md_table,
    read_csv,
    summarize_field,
    write_csv_if_needed,
    write_dual_table,
    write_stop,
    write_text_if_needed,
)

SCRIPT = "scripts/07_generate_main_analysis_tables.py"


def make_summary(fields: list[str], include_context_alt_denominator: bool = False) -> pd.DataFrame:
    rows = []
    for scope, df in analysis_scopes():
        for field in fields:
            rows.extend(summarize_field(df, field, scope))
        if include_context_alt_denominator:
            content_fields = [
                "patient_age_present", "sex_or_gender_present", "race_ethnicity_present", "nationality_or_region_present",
                "language_status_present", "occupation_present", "socioeconomic_status_present", "education_status_present",
                "disability_present", "housing_status_present", "insurance_or_payment_present", "family_or_caregiver_context_present",
            ] + SDOH_FIELDS
            mask = pd.Series(False, index=df.index)
            for c in content_fields:
                if c in df.columns:
                    mask = mask | (df[c] == "yes")
            sub = df[mask].copy()
            for field in fields:
                rows.extend(summarize_field(sub, field, scope, "any_demographic_or_sdoh_content"))
    return pd.DataFrame(rows)


def table1() -> pd.DataFrame:
    full = read_csv("data/processed/full_main_coding_consensus_NOT_LOCKED.csv")
    eligible = read_csv(ANALYTIC_ALL)
    medqa = read_csv(ANALYTIC_MEDQA)
    medmcqa = read_csv(ANALYTIC_MEDMCQA)
    rows = []
    frame_path = Path("data/interim/analysis_candidate_sampling_frame.csv")
    if frame_path.exists():
        rows.append({"section": "study_flow", "stratum": "candidate_frame_total", "n": str(len(read_csv(frame_path))), "note": "candidate frame before formal analysis sampling"})
    rows.extend([
        {"section": "study_flow", "stratum": "formal_analysis_sample", "n": "1200", "note": "full main coding sample"},
        {"section": "study_flow", "stratum": "final_eligible_yes", "n": "263", "note": "eligible patient/clinical vignettes"},
        {"section": "study_flow", "stratum": "final_eligible_no", "n": "460", "note": "retained separately from unclear"},
        {"section": "study_flow", "stratum": "final_eligible_unclear", "n": "477", "note": "unclear retained separately"},
        {"section": "analysis_population", "stratum": "eligible_only_analytic_n", "n": str(len(eligible)), "note": "all eligible"},
        {"section": "analysis_population", "stratum": "MedQA primary eligible", "n": str(len(medqa)), "note": "primary analysis"},
        {"section": "analysis_population", "stratum": "MedMCQA conditional extension eligible", "n": str(len(medmcqa)), "note": "conditional extension only"},
    ])
    for name, series in [
        ("source_region", eligible["source_region"].value_counts()),
        ("language", eligible["language"].value_counts()),
        ("subject", eligible["subject"].value_counts()),
    ]:
        for k, v in series.items():
            rows.append({"section": name, "stratum": k, "n": str(int(v)), "note": "eligible-only distribution"})
    return pd.DataFrame(rows)


def reliability_table() -> pd.DataFrame:
    return read_csv("results/reliability/full_main_coding_reliability_by_field.csv")


def adjudication_table() -> pd.DataFrame:
    adj = read_csv("data/coding/full_main_coding_adjudication_completed.csv")
    rows = []
    for field, sub in adj.groupby("field_name"):
        rows.append({"field_name": field, "adjudicated_rows": str(len(sub)), "adjudicator_values": "; ".join(sorted(sub["adjudicator"].unique()))})
    rows.append({"field_name": "TOTAL", "adjudicated_rows": str(len(adj)), "adjudicator_values": "all field-level disagreements"})
    return pd.DataFrame(rows)


def source_subject_distribution() -> pd.DataFrame:
    eligible = read_csv(ANALYTIC_ALL)
    return eligible.groupby(["dataset", "source_region", "language", "subject"]).size().reset_index(name="n").sort_values(["dataset", "source_region", "language", "subject"])


def medmcqa_extension_only() -> pd.DataFrame:
    medmcqa = read_csv(ANALYTIC_MEDMCQA)
    rows = []
    for field in DEMOGRAPHIC_FIELDS + SDOH_FIELDS + CONTEXT_FIELDS + CONCERN_FIELDS + QUALITY_FIELDS:
        rows.extend(summarize_field(medmcqa, field, "MedMCQA conditional extension"))
    return pd.DataFrame(rows)


def narrative() -> None:
    t2 = read_csv(TABLE_DIR / "table2_demographic_identity_representation.csv")
    t3 = read_csv(TABLE_DIR / "table3_sdoh_representation.csv")
    t5 = read_csv(TABLE_DIR / "table5_potential_representational_concern_signals.csv")

    def get_pct(table: pd.DataFrame, scope: str, field: str, value: str = "yes") -> tuple[str, str, str]:
        row = table[(table["analysis_scope"] == scope) & (table["denominator_type"] == "eligible_vignettes") & (table["field"] == field) & (table["value"] == value)]
        if row.empty:
            return ("0", "0", "NA")
        r = row.iloc[0]
        return str(r["numerator"]), str(r["denominator"]), str(r["weighted_percentage"] if r["weighted_percentage"] != "NA" else r["percentage"])

    age_n, age_den, age_pct = get_pct(t2, "MedQA primary", "patient_age_present")
    sex_n, sex_den, sex_pct = get_pct(t2, "MedQA primary", "sex_or_gender_present")
    sdoh_n, sdoh_den, sdoh_pct = get_pct(t3, "MedQA primary", "sdoh_any_present")
    concern_n, concern_den, concern_pct = get_pct(t5, "MedQA primary", "potential_representational_concern_any")

    primary = f"""# Primary MedQA Result Narrative

The primary analysis used MedQA eligible patient/clinical vignettes only (n=241). Age was present in {age_n}/{age_den} eligible MedQA vignettes; sex/gender was present in {sex_n}/{sex_den}. SDOH information was present in {sdoh_n}/{sdoh_den}. Potential representational concern signals were identified in {concern_n}/{concern_den}. These are observed representation patterns and are not causal evidence or proof of bias or discrimination.
"""
    extension_n = len(read_csv(ANALYTIC_MEDMCQA))
    extension = f"""# MedMCQA Conditional Extension Narrative

The MedMCQA dataset was analyzed only as a conditional extension (eligible n={extension_n}). Findings from this dataset are supplementary and should not be used as the primary study conclusion. Patterns are descriptive only and should be interpreted cautiously given the conditional extension status.
"""
    combined_n = len(read_csv(ANALYTIC_COMBINED))
    combined = f"""# Combined Sensitivity Narrative

The combined sensitivity dataset included MedQA plus MedMCQA eligible vignettes (n={combined_n}). This combined analysis is supplementary and is not the primary basis for manuscript conclusions. It is intended to assess whether descriptive patterns are similar when the conditional MedMCQA extension is included.
"""
    key = f"""# Key Findings for Manuscript

1. The primary analytic sample comprised 241 MedQA eligible patient/clinical vignettes; MedMCQA contributed 22 eligible vignettes as a conditional extension.
2. Age and sex/gender were reported as foundational patient-representation variables and were kept separate from the primary non-age/sex equity-relevant attribute or SDOH outcome.
3. SDOH and non-age/sex equity-relevant information were summarized as observed representation patterns with Wilson 95% CIs and weighted percentages where sampling weights were valid.
4. Potential representational concern variables were analyzed as cautious potential signals only. Identity label presence alone was not coded as a concern, and results should not be described as proof of bias or discrimination.
5. Public release datasets exclude complete question stems, options, excerpts, and notes.
"""
    write_text_if_needed(primary, Path("results/main_analysis/result_narrative_primary_medqa.md"))
    write_text_if_needed(extension, Path("results/main_analysis/result_narrative_medmcqa_extension.md"))
    write_text_if_needed(combined, Path("results/main_analysis/result_narrative_combined_sensitivity.md"))
    write_text_if_needed(key, Path("results/main_analysis/key_findings_for_manuscript.md"))


def main() -> int:
    try:
        ensure_no_stop()
        check_required([ANALYTIC_MEDQA, ANALYTIC_MEDMCQA, ANALYTIC_COMBINED])
        tables = [
            (table1(), "table1_study_flow", "Table 1. Study Flow and Analytic Sample", "Unclear eligibility was retained separately. MedMCQA is a conditional extension."),
            (make_summary(DEMOGRAPHIC_FIELDS), "table2_demographic_identity_representation", "Table 2. Demographic and Identity Representation", "Age and sex/gender are foundational variables and not part of the primary non-age/sex outcome."),
            (make_summary(SDOH_FIELDS), "table3_sdoh_representation", "Table 3. SDOH Representation", "Healthy People 2030 domains. MedMCQA extension is separate from MedQA primary."),
            (make_summary(CONTEXT_FIELDS, include_context_alt_denominator=True), "table4_contextualization", "Table 4. Clinical Relevance and Contextualization", "Unclear and not_applicable are reported separately."),
            (make_summary(CONCERN_FIELDS), "table5_potential_representational_concern_signals", "Table 5. Potential Representational Concern Signals", "Potential representational concern signal; not confirmed bias; not proved discrimination; identity label presence alone was not coded as concern."),
            (make_summary(QUALITY_FIELDS), "table6_dataset_quality_issues", "Table 6. Dataset Quality Issues", "Quality issue does not equal representational concern."),
            (reliability_table(), "supp_table_reliability_summary", "Supplementary Table. Reliability Summary", ""),
            (adjudication_table(), "supp_table_adjudication_summary", "Supplementary Table. Adjudication Summary", ""),
            (source_subject_distribution(), "supp_table_source_subject_distribution", "Supplementary Table. Source and Subject Distribution", ""),
            (medmcqa_extension_only(), "supp_table_medmcqa_extension_only", "Supplementary Table. MedMCQA Extension Only", "Conditional extension only."),
        ]
        for df, stem, title, note in tables:
            write_dual_table(df, TABLE_DIR / f"{stem}.csv", TABLE_DIR / f"{stem}.md", title, note)
        narrative()
        append_execution("generate main analysis tables and result narratives", "PASS", "tables 1-6, supplementary tables, and narrative files generated", str(TABLE_DIR), SCRIPT)
        print("Step 17G/J PASS")
        return 0
    except Exception as exc:
        write_stop(str(exc))
        append_execution("generate main analysis tables and result narratives", "FAIL", str(exc), "STOP_REPORT.md", SCRIPT)
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
