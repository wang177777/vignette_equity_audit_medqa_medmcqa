#!/usr/bin/env python3
"""Step 17D: generate public no-stem release datasets."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

from main_analysis_common import (
    ANALYTIC_COMBINED,
    ANALYTIC_MEDMCQA,
    ANALYTIC_MEDQA,
    BANNED_PUBLIC_COLUMNS,
    DATA_DICTIONARY,
    PUBLIC_DIR,
    append_execution,
    check_required,
    ensure_no_stop,
    md_table,
    now_iso,
    read_csv,
    validate_no_public_text_columns,
    write_csv_if_needed,
    write_stop,
    write_text_if_needed,
)

SCRIPT = "scripts/09_generate_public_release_datasets.py"

OUT_MEDQA = PUBLIC_DIR / "public_analytic_eligible_medqa_primary_no_stems.csv"
OUT_MEDMCQA = PUBLIC_DIR / "public_analytic_eligible_medmcqa_extension_no_stems.csv"
OUT_COMBINED = PUBLIC_DIR / "public_analytic_eligible_combined_no_stems.csv"
OUT_DICT = PUBLIC_DIR / "public_data_dictionary_no_stems.csv"
REPORT = Path("reports/14C_PUBLIC_RELEASE_DATA_PREP_REPORT.md")


def strip_public(df: pd.DataFrame) -> pd.DataFrame:
    drop_cols = [col for col in df.columns if col in BANNED_PUBLIC_COLUMNS]
    for col in df.columns:
        if df[col].astype(str).str.len().max() > 300 and col not in {"uid"}:
            drop_cols.append(col)
    return df.drop(columns=sorted(set(drop_cols)), errors="ignore")


def main() -> int:
    try:
        ensure_no_stop()
        check_required([ANALYTIC_MEDQA, ANALYTIC_MEDMCQA, ANALYTIC_COMBINED, DATA_DICTIONARY])
        outputs = []
        for inp, out in [(ANALYTIC_MEDQA, OUT_MEDQA), (ANALYTIC_MEDMCQA, OUT_MEDMCQA), (ANALYTIC_COMBINED, OUT_COMBINED)]:
            public = strip_public(read_csv(inp))
            write_csv_if_needed(public, out)
            ok, note = validate_no_public_text_columns(out)
            outputs.append({"file": str(out), "rows": str(len(public)), "columns": str(len(public.columns)), "no_stems_check": "PASS" if ok else "FAIL", "details": note})
            if not ok:
                raise ValueError(f"Public release validation failed for {out}: {note}")
        dd = read_csv(DATA_DICTIONARY)
        public_dd = dd[~dd["field"].isin(BANNED_PUBLIC_COLUMNS)].copy()
        write_csv_if_needed(public_dd, OUT_DICT)
        outputs.append({"file": str(OUT_DICT), "rows": str(len(public_dd)), "columns": str(len(public_dd.columns)), "no_stems_check": "PASS", "details": "banned stem/option/excerpt/note fields removed"})
        report_df = pd.DataFrame(outputs)
        report = f"""# Public Release Data Preparation Report

Report date: {now_iso()}

Public release datasets remove full question stems, options, SDOH text excerpts, race/ethnicity text, occupation text, eligibility notes, concern notes, quality notes, and any long text fields that could reproduce source items.

Complete question stems and options remain only in internal locked datasets and are not included in public release files.

{md_table(report_df)}

## PASS/FAIL Conclusion

PASS
"""
        write_text_if_needed(report, REPORT)
        append_execution("generate public no-stem release datasets", "PASS", "public no-stem datasets generated; no complete stems/options/excerpts/notes included", f"{OUT_MEDQA}; {OUT_MEDMCQA}; {OUT_COMBINED}; {OUT_DICT}; {REPORT}", SCRIPT)
        print("Step 17D PASS")
        return 0
    except Exception as exc:
        write_stop(str(exc))
        append_execution("generate public no-stem release datasets", "FAIL", str(exc), "STOP_REPORT.md", SCRIPT)
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
