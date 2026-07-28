#!/usr/bin/env python3
"""Step 17H: generate figure-ready CSVs and simple PNG/PDF figures."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw, ImageFont

from main_analysis_common import (
    CONCERN_FIELDS,
    DEMOGRAPHIC_FIELDS,
    FIGURE_DIR,
    QUALITY_FIELDS,
    SDOH_FIELDS,
    TABLE_DIR,
    append_execution,
    check_required,
    ensure_no_stop,
    read_csv,
    write_csv_if_needed,
    write_stop,
)

SCRIPT = "scripts/08_generate_main_analysis_figures.py"


def pct_data(table: pd.DataFrame, fields: list[str], scopes: list[str], value: str = "yes") -> pd.DataFrame:
    rows = []
    for scope in scopes:
        for field in fields:
            row = table[(table["analysis_scope"] == scope) & (table["denominator_type"] == "eligible_vignettes") & (table["field"] == field) & (table["value"] == value)]
            if row.empty:
                pct = 0.0
                n = 0
                den = int(table[(table["analysis_scope"] == scope) & (table["field"] == field)]["denominator"].iloc[0]) if not table[(table["analysis_scope"] == scope) & (table["field"] == field)].empty else 0
            else:
                r = row.iloc[0]
                pct = float(r["weighted_percentage"] if r["weighted_percentage"] != "NA" else r["percentage"])
                n = int(r["numerator"])
                den = int(r["denominator"])
            rows.append({"analysis_scope": scope, "field": field, "value": value, "numerator": n, "denominator": den, "percentage": pct})
    return pd.DataFrame(rows)


def save_bar_chart(df: pd.DataFrame, title: str, path_png: Path, path_pdf: Path) -> None:
    path_png.parent.mkdir(parents=True, exist_ok=True)
    width = 1300
    row_h = 28
    height = max(420, 120 + row_h * len(df))
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("Arial.ttf", 16)
        font_bold = ImageFont.truetype("Arial Bold.ttf", 20)
    except Exception:
        font = ImageFont.load_default()
        font_bold = font
    draw.text((30, 20), title, fill=(0, 0, 0), font=font_bold)
    draw.text((30, 50), "Descriptive percentages; MedMCQA shown only as conditional extension. No complete stems shown.", fill=(80, 80, 80), font=font)
    max_pct = max([float(x) for x in df["percentage"].tolist()] + [1.0])
    left = 360
    top = 90
    bar_max = 760
    colors = {
        "MedQA primary": (56, 112, 164),
        "MedMCQA conditional extension": (210, 124, 45),
        "Combined sensitivity": (90, 145, 100),
    }
    for i, row in df.iterrows():
        y = top + i * row_h
        label = f"{row['field']} [{row['analysis_scope']}]"
        draw.text((30, y), label[:42], fill=(0, 0, 0), font=font)
        pct = float(row["percentage"])
        length = int((pct / max_pct) * bar_max) if max_pct else 0
        color = colors.get(row["analysis_scope"], (110, 110, 110))
        draw.rectangle((left, y + 2, left + length, y + row_h - 6), fill=color)
        draw.text((left + length + 8, y), f"{pct:.1f}% ({row['numerator']}/{row['denominator']})", fill=(0, 0, 0), font=font)
    img.save(path_png)
    img.save(path_pdf, "PDF", resolution=150.0)


def main() -> int:
    try:
        ensure_no_stop()
        check_required([
            TABLE_DIR / "table1_study_flow.csv",
            TABLE_DIR / "table2_demographic_identity_representation.csv",
            TABLE_DIR / "table3_sdoh_representation.csv",
            TABLE_DIR / "table4_contextualization.csv",
            TABLE_DIR / "table5_potential_representational_concern_signals.csv",
        ])
        t1 = read_csv(TABLE_DIR / "table1_study_flow.csv")
        t2 = read_csv(TABLE_DIR / "table2_demographic_identity_representation.csv")
        t3 = read_csv(TABLE_DIR / "table3_sdoh_representation.csv")
        t4 = read_csv(TABLE_DIR / "table4_contextualization.csv")
        t5 = read_csv(TABLE_DIR / "table5_potential_representational_concern_signals.csv")
        scopes = ["MedQA primary", "MedMCQA conditional extension"]

        f1 = t1[t1["section"].isin(["study_flow", "analysis_population"])].copy()
        write_csv_if_needed(f1, FIGURE_DIR / "figure1_study_flow_data.csv")
        f1_plot = pd.DataFrame({
            "analysis_scope": ["Study flow"] * len(f1),
            "field": f1["stratum"],
            "numerator": f1["n"].astype(int),
            "denominator": f1["n"].astype(int),
            "percentage": f1["n"].astype(float),
        })
        save_bar_chart(f1_plot, "Figure 1. Study Flow", FIGURE_DIR / "figure1_study_flow.png", FIGURE_DIR / "figure1_study_flow.pdf")

        demo_presence = [f for f in DEMOGRAPHIC_FIELDS if f.endswith("_present")]
        f2 = pct_data(t2, demo_presence, scopes)
        write_csv_if_needed(f2, FIGURE_DIR / "figure2_demographic_identity_presence_data.csv")
        save_bar_chart(f2, "Figure 2. Demographic / Identity Field Presence", FIGURE_DIR / "figure2_demographic_identity_presence.png", FIGURE_DIR / "figure2_demographic_identity_presence.pdf")

        f3 = pct_data(t3, SDOH_FIELDS, scopes)
        write_csv_if_needed(f3, FIGURE_DIR / "figure3_sdoh_domains_data.csv")
        save_bar_chart(f3, "Figure 3. SDOH Domain Representation", FIGURE_DIR / "figure3_sdoh_domains.png", FIGURE_DIR / "figure3_sdoh_domains.pdf")

        context_plot_fields = ["demographic_or_sdoh_clinically_relevant", "demographic_or_sdoh_contextualized", "identity_used_as_isolated_clue"]
        f4 = pct_data(t4, context_plot_fields, scopes)
        write_csv_if_needed(f4, FIGURE_DIR / "figure4_contextualization_data.csv")
        save_bar_chart(f4, "Figure 4. Contextualization and Clinical Relevance", FIGURE_DIR / "figure4_contextualization.png", FIGURE_DIR / "figure4_contextualization.pdf")

        f5 = pct_data(t5, CONCERN_FIELDS, scopes)
        write_csv_if_needed(f5, FIGURE_DIR / "figure5_potential_representational_concern_data.csv")
        save_bar_chart(f5, "Figure 5. Potential Representational Concern Signals", FIGURE_DIR / "figure5_potential_representational_concern.png", FIGURE_DIR / "figure5_potential_representational_concern.pdf")

        append_execution("generate main analysis figure data and figures", "PASS", "figure-ready CSV, PNG, and PDF files generated without complete stems", str(FIGURE_DIR), SCRIPT)
        print("Step 17H PASS")
        return 0
    except Exception as exc:
        write_stop(str(exc))
        append_execution("generate main analysis figure data and figures", "FAIL", str(exc), "STOP_REPORT.md", SCRIPT)
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
