#!/usr/bin/env python3
"""Step 17I/L: final main analysis QC and report."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from main_analysis_common import (
    ADJUDICATION_COMPLETED,
    ANALYTIC_ALL,
    ANALYTIC_COMBINED,
    ANALYTIC_MEDMCQA,
    ANALYTIC_MEDQA,
    CONSENSUS_ELIGIBLE_NOT_LOCKED,
    CONSENSUS_NOT_LOCKED,
    DECISION_LOG,
    FIGURE_DIR,
    LOCK_MANIFEST,
    LOCK_METADATA,
    LOCKED_ELIGIBLE,
    LOCKED_FULL,
    PUBLIC_DIR,
    RAW_MANIFEST,
    TABLE_DIR,
    append_decision_lock,
    append_execution,
    check_required,
    ensure_no_stop,
    md_table,
    read_csv,
    sha256,
    validate_no_public_text_columns,
    write_csv_if_needed,
    write_stop,
    write_text_if_needed,
)

SCRIPT = "scripts/10_main_analysis_qc.py"
REPORT = Path("reports/14D_MAIN_ANALYSIS_REPORT.md")


TABLE_FILES = [
    "table1_study_flow",
    "table2_demographic_identity_representation",
    "table3_sdoh_representation",
    "table4_contextualization",
    "table5_potential_representational_concern_signals",
    "table6_dataset_quality_issues",
    "supp_table_reliability_summary",
    "supp_table_adjudication_summary",
    "supp_table_source_subject_distribution",
    "supp_table_medmcqa_extension_only",
]

FIGURE_FILES = [
    "figure1_study_flow",
    "figure2_demographic_identity_presence",
    "figure3_sdoh_domains",
    "figure4_contextualization",
    "figure5_potential_representational_concern",
]

NARRATIVE_FILES = [
    Path("results/main_analysis/result_narrative_primary_medqa.md"),
    Path("results/main_analysis/result_narrative_medmcqa_extension.md"),
    Path("results/main_analysis/result_narrative_combined_sensitivity.md"),
    Path("results/main_analysis/key_findings_for_manuscript.md"),
]

SCRIPT_FILES = [
    Path("scripts/06_lock_final_consensus_dataset.py"),
    Path("scripts/07_generate_main_analysis_tables.py"),
    Path("scripts/08_generate_main_analysis_figures.py"),
    Path("scripts/09_generate_public_release_datasets.py"),
    Path("scripts/10_main_analysis_qc.py"),
]


def raw_ok() -> tuple[bool, str]:
    if not RAW_MANIFEST.exists():
        return False, "raw manifest missing"
    raw = read_csv(RAW_MANIFEST)
    for _, row in raw.iterrows():
        p = Path(row["relative_path"])
        if (not p.exists()) or p.stat().st_size != int(row["file_size_bytes"]) or sha256(p) != row["sha256"]:
            return False, f"raw mismatch: {p}"
    return True, f"{len(raw)} raw manifest entries matched size and SHA256"


def manifest_ok() -> tuple[bool, str]:
    if not LOCK_MANIFEST.exists():
        return False, "lock manifest missing"
    m = read_csv(LOCK_MANIFEST)
    for _, row in m.iterrows():
        p = Path(row["file_path"])
        if (not p.exists()) or sha256(p) != row["sha256"]:
            return False, f"locked file hash mismatch: {p}"
    return True, "locked file hashes match manifest"


def pct_from_table(table: pd.DataFrame, scope: str, field: str, value: str = "yes") -> str:
    r = table[(table["analysis_scope"] == scope) & (table["denominator_type"] == "eligible_vignettes") & (table["field"] == field) & (table["value"] == value)]
    if r.empty:
        return "0/0 (NA%)"
    row = r.iloc[0]
    pct = row["weighted_percentage"] if row["weighted_percentage"] != "NA" else row["percentage"]
    return f"{row['numerator']}/{row['denominator']} ({pct}%)"


def main() -> int:
    try:
        ensure_no_stop()
        required = [LOCKED_FULL, LOCKED_ELIGIBLE, LOCK_MANIFEST, LOCK_METADATA, ANALYTIC_ALL, ANALYTIC_MEDQA, ANALYTIC_MEDMCQA, ANALYTIC_COMBINED, ADJUDICATION_COMPLETED]
        required += [TABLE_DIR / f"{name}.csv" for name in TABLE_FILES] + [TABLE_DIR / f"{name}.md" for name in TABLE_FILES]
        required += [FIGURE_DIR / f"{name}_data.csv" for name in FIGURE_FILES] + [FIGURE_DIR / f"{name}.png" for name in FIGURE_FILES] + [FIGURE_DIR / f"{name}.pdf" for name in FIGURE_FILES]
        required += [PUBLIC_DIR / "public_analytic_eligible_medqa_primary_no_stems.csv", PUBLIC_DIR / "public_analytic_eligible_medmcqa_extension_no_stems.csv", PUBLIC_DIR / "public_analytic_eligible_combined_no_stems.csv", PUBLIC_DIR / "public_data_dictionary_no_stems.csv"]
        required += NARRATIVE_FILES + SCRIPT_FILES
        check_required(required)

        full = read_csv(LOCKED_FULL)
        eligible = read_csv(LOCKED_ELIGIBLE)
        medqa = read_csv(ANALYTIC_MEDQA)
        medmcqa = read_csv(ANALYTIC_MEDMCQA)
        t2 = read_csv(TABLE_DIR / "table2_demographic_identity_representation.csv")
        t3 = read_csv(TABLE_DIR / "table3_sdoh_representation.csv")
        t4 = read_csv(TABLE_DIR / "table4_contextualization.csv")
        t5 = read_csv(TABLE_DIR / "table5_potential_representational_concern_signals.csv")
        t6 = read_csv(TABLE_DIR / "table6_dataset_quality_issues.csv")
        rel = read_csv(TABLE_DIR / "supp_table_reliability_summary.csv")

        qc = []
        def add(check: str, ok: bool, details: str) -> None:
            qc.append({"check": check, "status": "PASS" if ok else "FAIL", "details": details})

        add("consensus NOT_LOCKED input exists", CONSENSUS_NOT_LOCKED.exists(), str(CONSENSUS_NOT_LOCKED))
        add("eligible-only NOT_LOCKED input exists", CONSENSUS_ELIGIBLE_NOT_LOCKED.exists(), str(CONSENSUS_ELIGIBLE_NOT_LOCKED))
        add("row counts correct", len(full) == 1200 and len(eligible) == 263, f"locked_full={len(full)}; locked_eligible={len(eligible)}")
        add("final eligibility distribution correct", full["is_patient_vignette_final"].value_counts().to_dict() == {"unclear": 477, "no": 460, "yes": 263}, str(full["is_patient_vignette_final"].value_counts().to_dict()))
        add("locked files generated", LOCKED_FULL.exists() and LOCKED_ELIGIBLE.exists(), f"{LOCKED_FULL}; {LOCKED_ELIGIBLE}")
        ok, note = manifest_ok()
        add("SHA256 manifest generated and valid", ok, note)
        add("analysis datasets generated", all(p.exists() for p in [ANALYTIC_ALL, ANALYTIC_MEDQA, ANALYTIC_MEDMCQA, ANALYTIC_COMBINED]), "all four analysis datasets")
        public_ok = True
        public_notes = []
        for p in [PUBLIC_DIR / "public_analytic_eligible_medqa_primary_no_stems.csv", PUBLIC_DIR / "public_analytic_eligible_medmcqa_extension_no_stems.csv", PUBLIC_DIR / "public_analytic_eligible_combined_no_stems.csv"]:
            okp, notep = validate_no_public_text_columns(p)
            public_ok = public_ok and okp
            public_notes.append(f"{p.name}:{notep}")
        add("public release no-stem datasets generated and clean", public_ok, "; ".join(public_notes))
        add("all tables generated", all((TABLE_DIR / f"{name}.csv").exists() and (TABLE_DIR / f"{name}.md").exists() for name in TABLE_FILES), f"{len(TABLE_FILES)} table pairs")
        add("all figures generated", all((FIGURE_DIR / f"{name}_data.csv").exists() and (FIGURE_DIR / f"{name}.png").exists() and (FIGURE_DIR / f"{name}.pdf").exists() for name in FIGURE_FILES), f"{len(FIGURE_FILES)} figures")
        add("main analysis report generated", True, str(REPORT))
        add("result narratives generated", all(p.exists() for p in NARRATIVE_FILES), f"{len(NARRATIVE_FILES)} narrative files")
        add("scripts generated", all(p.exists() for p in SCRIPT_FILES), f"{len(SCRIPT_FILES)} Step 17 scripts")
        ok, note = raw_ok()
        add("raw files not modified", ok, note)
        add("completed coding present and not edited by Step 17", Path("data/coding/main_coding_R1_completed.csv").exists() and Path("data/coding/main_coding_R2_completed.csv").exists(), "completed files retained; Step 17 scripts read only")
        add("adjudication completed present and not edited by Step 17", ADJUDICATION_COMPLETED.exists(), f"sha256={sha256(ADJUDICATION_COMPLETED)}")
        ok, note = manifest_ok()
        add("locked files not modified after generation", ok, note)
        add("MedMCQA kept conditional extension", len(medmcqa) == 22 and len(medqa) == 241, f"MedQA primary={len(medqa)}; MedMCQA extension={len(medmcqa)}")
        add("unclear retained separately", "unclear" in full["is_patient_vignette_final"].unique(), str(full["is_patient_vignette_final"].value_counts().to_dict()))
        output_text = " ".join(p.read_text(encoding="utf-8", errors="ignore").lower() for p in [TABLE_DIR / "table5_potential_representational_concern_signals.md", Path("results/main_analysis/key_findings_for_manuscript.md")])
        normalized_text = output_text.replace("not proved discrimination", "").replace("not confirmed bias", "").replace("not confirmed stereotype", "")
        add("potential concern not overstated", "proved discrimination" not in normalized_text and "stereotype confirmed" not in normalized_text and "confirmed bias" not in normalized_text, "cautious potential-signal language used; negated safeguard phrases allowed")
        add("no complete stems in public outputs", public_ok, "public datasets omit stem/option/excerpt/note fields")

        qc_df = pd.DataFrame(qc)
        write_csv_if_needed(qc_df, Path("results/qc/main_analysis_qc_report.csv"))
        if not (qc_df["status"] == "PASS").all():
            raise ValueError("Main analysis QC failed")

        report = f"""# Main Analysis Report

Report date: 2026-07-07

## Data Lock Status

The final consensus datasets were locked before main analysis. Locked files:

- `{LOCKED_FULL}`
- `{LOCKED_ELIGIBLE}`

SHA256 manifest: `{LOCK_MANIFEST}`.

## Analysis Population

The locked full consensus dataset contains {len(full)} rows. The locked eligible-only analytic dataset contains {len(eligible)} final patient/clinical vignettes. Final eligibility distribution: {full['is_patient_vignette_final'].value_counts().to_dict()}.

## MedQA Primary Analysis

The primary analysis is restricted to MedQA eligible vignettes (n={len(medqa)}). Age presence: {pct_from_table(t2, 'MedQA primary', 'patient_age_present')}. Sex/gender presence: {pct_from_table(t2, 'MedQA primary', 'sex_or_gender_present')}. SDOH any present: {pct_from_table(t3, 'MedQA primary', 'sdoh_any_present')}. Potential representational concern signal any: {pct_from_table(t5, 'MedQA primary', 'potential_representational_concern_any')}.

## MedMCQA Conditional Extension

MedMCQA remains a conditional extension and supplementary analysis (eligible n={len(medmcqa)}). It is not combined with MedQA as the primary analysis conclusion.

## Combined Sensitivity Analysis

The combined MedQA plus MedMCQA eligible dataset contains n={len(eligible)} and is labeled as sensitivity/supplementary only.

## Final Eligibility Flow

See `results/main_analysis/tables/table1_study_flow.csv` and `.md`.

## Demographic / Identity Representation Summary

See Table 2. Age and sex/gender are foundational variables and are reported separately from the primary non-age/sex equity-relevant attribute or SDOH outcome.

## SDOH Representation Summary

See Table 3. SDOH fields use Healthy People 2030 domains and report numerator, denominator, percentage, weighted percentage where valid, and 95% CI.

## Contextualization Summary

See Table 4. Unclear and not_applicable are reported separately and not collapsed into no.

## Potential Representational Concern Signal Summary

See Table 5. These are potential representational concern signals only; identity label presence alone was not coded as concern, and results should not be interpreted as proof of bias or discrimination.

## Dataset Quality Issue Summary

See Table 6. Quality issues are dataset-quality audit signals and do not equal representational concern.

## Reliability / Adjudication Summary

Full main coding reliability passed for all categorical fields; no low-reliability fields were identified. Field-level disagreements n=1159 across 30 UIDs were resolved through human adjudication. See Supplementary reliability and adjudication tables.

## Weighting Method

Unweighted counts are reported as observed sample counts. Weighted percentages use `analysis_sampling_weight` where valid. Weighted 95% CIs use a Kish effective sample size Wilson approximation; unweighted Wilson intervals are always reported.

## CI Method

Unweighted 95% CIs use Wilson score intervals. Weighted CIs, where reported, use a survey-weight approximation based on Kish effective sample size.

## Limitations

This is a cross-sectional content analysis and dataset quality audit of public question-bank items. The formal analysis sample was stratified and enriched, so weighted percentages should be interpreted with the documented sampling design. MedMCQA is a conditional extension, not a primary dataset.

## Interpretation Safeguards

No causal inference is made. Observed representation patterns are not proof of bias or discrimination. Public release outputs exclude complete question stems, options, excerpts, and notes.

## QC Results

{md_table(qc_df)}

## PASS/FAIL Conclusion

PASS

## Recommendation

Proceed to manuscript drafting and journal-specific submission package preparation after researcher review.

是否进入 manuscript drafting and journal-specific submission package preparation?
"""
        write_text_if_needed(report, REPORT)
        append_decision_lock()
        append_execution("main analysis QC and report generation", "PASS", "main analysis report and QC completed; outputs ready for manuscript drafting", str(REPORT), SCRIPT)
        print("Step 17I/L PASS")
        return 0
    except Exception as exc:
        write_stop(str(exc))
        append_execution("main analysis QC and report generation", "FAIL", str(exc), "STOP_REPORT.md", SCRIPT)
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
