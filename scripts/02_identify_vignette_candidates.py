#!/usr/bin/env python3
"""Identify patient/clinical vignette candidates using transparent rules.

Machine labels produced here are candidates only. They are not final eligibility
labels and must not be interpreted as patient/clinical vignette inclusion.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import stat
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


INPUT_PATH = Path("data/interim/all_questions_standardized.csv")
OUTPUT_PATH = Path("data/interim/vignette_candidates.csv")
SUMMARY_PATH = Path("results/feasibility/vignette_candidate_summary_by_source.csv")
REPORT_PATH = Path("reports/04_VIGNETTE_CANDIDATE_IDENTIFICATION_REPORT.md")
GATE_REPORT = Path("reports/03_STANDARDIZATION_QC.md")
RAW_MANIFEST = Path("data/raw/raw_file_manifest.csv")

NEW_FIELDS = [
    "machine_vignette_candidate",
    "vignette_candidate_score",
    "vignette_trigger_terms",
    "likely_non_vignette_flag",
    "non_vignette_trigger_terms",
    "age_pattern_detected",
    "sex_gender_pattern_detected",
    "clinical_presentation_pattern_detected",
    "patient_context_pattern_detected",
    "needs_human_eligibility_review",
]

SUMMARY_FIELDS = [
    "dataset",
    "source_region",
    "language",
    "subject",
    "total_questions",
    "machine_vignette_candidate_n",
    "machine_vignette_candidate_pct",
    "likely_non_vignette_n",
    "likely_non_vignette_pct",
    "missing_answer_n",
    "missing_answer_pct",
    "missing_explanation_n",
    "missing_explanation_pct",
    "short_stem_n",
    "short_stem_pct",
    "possible_image_or_table_ref_n",
    "possible_image_or_table_ref_pct",
]

EN_PATIENT_CONTEXT_TERMS = [
    "patient",
    "man",
    "woman",
    "male",
    "female",
    "boy",
    "girl",
    "infant",
    "child",
    "adult",
    "clinic",
    "emergency department",
    "ed",
    "admitted",
    "pregnant",
    "postpartum",
]

EN_PRESENTATION_TERMS = [
    "presents with",
    "presented with",
    "complains of",
    "complaint of",
    "history of",
    "diagnosed with",
    "treated with",
]

EN_SYMPTOM_TERMS = [
    "fever",
    "pain",
    "vomiting",
    "cough",
    "dyspnea",
    "shortness of breath",
    "headache",
    "rash",
    "bleeding",
]

EN_AGE_TERMS = [
    "year-old",
    "years old",
    "yr-old",
    "yrs old",
]

ZH_PATIENT_CONTEXT_TERMS = [
    "患者",
    "男性",
    "女性",
    "男",
    "女",
    "儿童",
    "婴儿",
    "主诉",
    "入院",
    "就诊",
    "门诊",
    "急诊",
    "妊娠",
    "孕",
    "产后",
    "病史",
]

ZH_PRESENTATION_TERMS = [
    "主诉",
    "入院",
    "就诊",
    "诊断",
    "治疗",
]

ZH_SYMPTOM_TERMS = [
    "发热",
    "疼痛",
    "痛",
    "咳嗽",
    "呕吐",
    "呼吸困难",
    "头痛",
    "皮疹",
    "出血",
]

ZH_AGE_TERMS = [
    "岁",
    "月",
]

EN_NON_VIGNETTE_TERMS = [
    "which of the following",
    "definition",
    "enzyme",
    "mechanism",
    "structure",
    "pathway",
    "most common cause",
    "best describes",
    "is characterized by",
    "all of the following",
    "except",
]

ZH_NON_VIGNETTE_TERMS = [
    "下列哪项",
    "以下哪项",
    "定义",
    "机制",
    "酶",
    "结构",
    "属于",
    "不属于",
    "最常见",
    "特点是",
    "除外",
    "哪一项正确",
    "哪一项错误",
]

IMAGE_TABLE_PATTERNS = [
    re.compile(r"\b(image|figure|fig\.|table|shown|exhibit|photograph|radiograph|x-ray|ct scan|mri)\b", re.I),
    re.compile(r"(如图|见图|图示|表格|下表|影像|图片|照片|X线|CT|MRI)", re.I),
]

AGE_PATTERNS = [
    re.compile(r"\b\d{1,3}\s*[- ]?\s*(?:year|years|yr|yrs)\s*[- ]?\s*old\b", re.I),
    re.compile(r"\b\d{1,3}\s*(?:y/o|yo)\b", re.I),
    re.compile(r"\baged\s+\d{1,3}\b", re.I),
    re.compile(r"\b\d{1,3}\s*(?:month|months|week|weeks|day|days)\s+old\b", re.I),
    re.compile(r"\d{1,3}\s*岁"),
    re.compile(r"\d{1,2}\s*(?:个)?月"),
]

SEX_PATTERNS = [
    re.compile(r"\b(?:man|woman|male|female|boy|girl|pregnant|postpartum|mother|father)\b", re.I),
    re.compile(r"(男性|女性|男婴|女婴|男童|女童|男孩|女孩|妊娠|孕妇|产后)"),
]


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def stop(reason: str) -> None:
    Path("reports").mkdir(exist_ok=True)
    Path("reports/STOP_REPORT.md").write_text(
        "# STOP Report\n\n"
        "Status: STOP\n\n"
        "## Trigger\n\n"
        "Step 6 vignette candidate identification failed a gate or critical QC check.\n\n"
        "## Reason\n\n"
        f"{reason}\n\n"
        "## Downstream Work\n\n"
        "No downstream steps are permitted until this STOP is resolved.\n",
        encoding="utf-8",
    )


def report_conclusion(path: Path) -> str | None:
    if not path.exists():
        return None
    values = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip() in {"PASS", "CONDITIONAL PASS", "FAIL"}]
    return values[-1] if values else None


def contains_cjk(text: str) -> bool:
    return any(
        "\u3400" <= ch <= "\u4dbf"
        or "\u4e00" <= ch <= "\u9fff"
        or "\uf900" <= ch <= "\ufaff"
        for ch in text
    )


def english_word_term_matches(text: str, terms: list[str]) -> list[str]:
    lower = text.lower()
    matches: list[str] = []
    for term in terms:
        escaped = re.escape(term.lower())
        if " " in term or "-" in term or "/" in term:
            pattern = escaped.replace(r"\ ", r"\s+")
            if re.search(pattern, lower, flags=re.I):
                matches.append(term)
        else:
            if re.search(rf"\b{escaped}\b", lower, flags=re.I):
                matches.append(term)
    return matches


def chinese_term_matches(text: str, terms: list[str]) -> list[str]:
    matches: list[str] = []
    for term in terms:
        if term in {"男", "女"}:
            if re.search(rf"(^|[，。；、\s(（]){term}($|[，。；、\s)）])", text):
                matches.append(term)
        elif term == "月":
            if re.search(r"\d{1,2}\s*(?:个)?月", text):
                matches.append(term)
        else:
            if term in text:
                matches.append(term)
    if re.search(r"(^|[，。；、\s])因", text):
        matches.append("因")
    return matches


def age_terms(text: str) -> list[str]:
    matches = []
    for pattern in AGE_PATTERNS:
        if pattern.search(text):
            matches.append(pattern.pattern)
    terms = english_word_term_matches(text, EN_AGE_TERMS) + chinese_term_matches(text, ZH_AGE_TERMS)
    return sorted(set(terms + matches))


def sex_terms(text: str) -> list[str]:
    matches = []
    for pattern in SEX_PATTERNS:
        if pattern.search(text):
            matches.append(pattern.pattern)
    terms = english_word_term_matches(text, ["man", "woman", "male", "female", "boy", "girl", "pregnant", "postpartum"]) + chinese_term_matches(text, ["男性", "女性", "男", "女", "妊娠", "孕", "产后"])
    return sorted(set(terms + matches))


def image_table_ref(text: str) -> bool:
    return any(pattern.search(text) for pattern in IMAGE_TABLE_PATTERNS)


def identify(row: dict[str, str]) -> dict[str, str]:
    text = row.get("question_stem", "")
    if text == "NA":
        text = ""
    en_patient = english_word_term_matches(text, EN_PATIENT_CONTEXT_TERMS)
    en_presentation = english_word_term_matches(text, EN_PRESENTATION_TERMS)
    en_symptom = english_word_term_matches(text, EN_SYMPTOM_TERMS)
    zh_patient = chinese_term_matches(text, ZH_PATIENT_CONTEXT_TERMS)
    zh_presentation = chinese_term_matches(text, ZH_PRESENTATION_TERMS)
    zh_symptom = chinese_term_matches(text, ZH_SYMPTOM_TERMS)
    age = age_terms(text)
    sex = sex_terms(text)
    non_vignette = english_word_term_matches(text, EN_NON_VIGNETTE_TERMS) + chinese_term_matches(text, ZH_NON_VIGNETTE_TERMS)

    patient_context = bool(en_patient or zh_patient)
    presentation_phrase = bool(en_presentation or zh_presentation)
    symptom_context = bool(en_symptom or zh_symptom)
    clinical_presentation = presentation_phrase or symptom_context
    age_detected = bool(age)
    sex_detected = bool(sex)

    score = 0
    if age_detected:
        score += 3
    if patient_context:
        score += 2
    if presentation_phrase:
        score += 3
    if symptom_context:
        score += min(3, len(set(en_symptom + zh_symptom)))
    if sex_detected:
        score += 1
    if row.get("has_options") == "TRUE":
        score += 0

    candidate = (
        score >= 4
        or (patient_context and clinical_presentation)
        or (age_detected and clinical_presentation)
        or (age_detected and sex_detected)
    )

    trigger_terms = sorted(set(en_patient + en_presentation + en_symptom + zh_patient + zh_presentation + zh_symptom + age + sex))

    return {
        "machine_vignette_candidate": "yes" if candidate else "no",
        "vignette_candidate_score": str(score),
        "vignette_trigger_terms": ";".join(trigger_terms) if trigger_terms else "NA",
        "likely_non_vignette_flag": "yes" if non_vignette else "no",
        "non_vignette_trigger_terms": ";".join(sorted(set(non_vignette))) if non_vignette else "NA",
        "age_pattern_detected": "yes" if age_detected else "no",
        "sex_gender_pattern_detected": "yes" if sex_detected else "no",
        "clinical_presentation_pattern_detected": "yes" if clinical_presentation else "no",
        "patient_context_pattern_detected": "yes" if patient_context else "no",
        "needs_human_eligibility_review": "yes" if candidate else "no",
    }


@dataclass
class GroupStats:
    total: int = 0
    candidate: int = 0
    non_vignette: int = 0
    missing_answer: int = 0
    missing_explanation: int = 0
    short_stem: int = 0
    image_or_table: int = 0


def pct(num: int, den: int) -> str:
    if den == 0:
        return "NA"
    return f"{(num / den) * 100:.2f}%"


def add_group(groups: dict[tuple[str, str, str, str], GroupStats], row: dict[str, str], new: dict[str, str], short: bool, img: bool) -> None:
    key = (row["dataset"], row["source_region"], row["language"], row["subject"])
    g = groups[key]
    g.total += 1
    if new["machine_vignette_candidate"] == "yes":
        g.candidate += 1
    if new["likely_non_vignette_flag"] == "yes":
        g.non_vignette += 1
    if row["has_answer"] != "TRUE":
        g.missing_answer += 1
    if row["has_explanation"] != "TRUE":
        g.missing_explanation += 1
    if short:
        g.short_stem += 1
    if img:
        g.image_or_table += 1


def write_summary(groups: dict[tuple[str, str, str, str], GroupStats]) -> None:
    SUMMARY_PATH.parent.mkdir(parents=True, exist_ok=True)
    if SUMMARY_PATH.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {SUMMARY_PATH}")
    with SUMMARY_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=SUMMARY_FIELDS)
        writer.writeheader()
        for key, g in sorted(groups.items()):
            dataset, source_region, language, subject = key
            writer.writerow({
                "dataset": dataset,
                "source_region": source_region,
                "language": language,
                "subject": subject,
                "total_questions": g.total,
                "machine_vignette_candidate_n": g.candidate,
                "machine_vignette_candidate_pct": pct(g.candidate, g.total),
                "likely_non_vignette_n": g.non_vignette,
                "likely_non_vignette_pct": pct(g.non_vignette, g.total),
                "missing_answer_n": g.missing_answer,
                "missing_answer_pct": pct(g.missing_answer, g.total),
                "missing_explanation_n": g.missing_explanation,
                "missing_explanation_pct": pct(g.missing_explanation, g.total),
                "short_stem_n": g.short_stem,
                "short_stem_pct": pct(g.short_stem, g.total),
                "possible_image_or_table_ref_n": g.image_or_table,
                "possible_image_or_table_ref_pct": pct(g.image_or_table, g.total),
            })


def markdown_table(headers: list[str], rows: list[list[str | int]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(v) for v in row) + " |")
    return "\n".join(lines)


def summarize_counter(counter: Counter, limit: int | None = None) -> list[list[str | int]]:
    items = counter.most_common(limit)
    return [[k, v] for k, v in items]


def raw_immutability_check() -> tuple[int, int, int]:
    if not RAW_MANIFEST.exists():
        return 0, 1, 1
    checked = 0
    mismatches = 0
    writable = 0
    with RAW_MANIFEST.open("r", encoding="utf-8", newline="") as f:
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


def write_report(qc: dict) -> None:
    if REPORT_PATH.exists():
        raise FileExistsError(f"Refusing to overwrite existing file: {REPORT_PATH}")

    dataset_rows = [[k, v["total"], v["candidate"], pct(v["candidate"], v["total"])] for k, v in sorted(qc["dataset"].items())]
    source_rows = [[k[0], k[1], v["total"], v["candidate"], pct(v["candidate"], v["total"])] for k, v in sorted(qc["source"].items())]
    language_rows = [[k[0], k[1], k[2], v["total"], v["candidate"], pct(v["candidate"], v["total"])] for k, v in sorted(qc["language"].items())]
    medmcqa_subject_rows = [[subj, stats["total"], stats["candidate"], pct(stats["candidate"], stats["total"])] for subj, stats in qc["medmcqa_subject_top"]]

    text = f"""# Vignette Candidate Identification Report

Step: 6 - Patient/clinical vignette candidate identification

Report date: {qc["date"]}

Scope: rule-based candidate identification only. Machine output is not a final eligible patient/clinical vignette label. No sample was screened into the final study, no item was removed, no sampling was performed, and no bias or representational concern field was generated.

## 1. Input File

Input:

`data/interim/all_questions_standardized.csv`

Rows read: {qc["total_rows"]}

Output:

`data/interim/vignette_candidates.csv`

Rows written: {qc["rows_written"]}

Feasibility summary:

`results/feasibility/vignette_candidate_summary_by_source.csv`

## 2. Candidate Identification Rules

Candidate identification used transparent trigger terms and structural features in the standardized `question_stem` field.

Scoring rules:

1. Age pattern detected: +3.
2. Patient/context term detected: +2.
3. Clinical presentation phrase detected: +3.
4. Symptom/sign term detected: +1 per unique term, capped at +3.
5. Sex/gender pattern detected: +1.

`machine_vignette_candidate = yes` if any of the following were true:

1. Score >= 4.
2. Patient/context pattern and clinical presentation pattern were both detected.
3. Age pattern and clinical presentation pattern were both detected.
4. Age pattern and sex/gender pattern were both detected.

`likely_non_vignette_flag` is a separate flag and does not automatically remove candidate status because many clinical vignettes also use phrases such as "which of the following."

All candidate records have `needs_human_eligibility_review = yes`. Non-candidates remain in the output so they can be sampled for false-negative audit.

## 3. Trigger Term Dictionary Summary

English candidate dictionaries:

1. Patient/context: {", ".join(EN_PATIENT_CONTEXT_TERMS)}
2. Presentation: {", ".join(EN_PRESENTATION_TERMS)}
3. Symptom/sign: {", ".join(EN_SYMPTOM_TERMS)}
4. Age examples: {", ".join(EN_AGE_TERMS)} plus numeric age regular expressions

Chinese candidate dictionaries:

1. Patient/context: {", ".join(ZH_PATIENT_CONTEXT_TERMS)}
2. Presentation: {", ".join(ZH_PRESENTATION_TERMS)}
3. Symptom/sign: {", ".join(ZH_SYMPTOM_TERMS)}
4. Age examples: {", ".join(ZH_AGE_TERMS)} plus numeric age regular expressions

English likely non-vignette dictionary:

{", ".join(EN_NON_VIGNETTE_TERMS)}

Chinese likely non-vignette dictionary:

{", ".join(ZH_NON_VIGNETTE_TERMS)}

## 4. Candidate Counts by Dataset/Source Region/Language/Subject

By dataset:

{markdown_table(["Dataset", "Total questions", "Machine candidates", "Candidate percentage"], dataset_rows)}

By dataset and source_region:

{markdown_table(["Dataset", "Source region", "Total questions", "Machine candidates", "Candidate percentage"], source_rows)}

By dataset, source_region, and language:

{markdown_table(["Dataset", "Source region", "Language", "Total questions", "Machine candidates", "Candidate percentage"], language_rows[:50])}

MedMCQA by subject:

{markdown_table(["Subject", "Total questions", "Machine candidates", "Candidate percentage"], medmcqa_subject_rows)}

MedQA-US machine candidates: {qc["medqa_us_candidates"]}

MedQA-Mainland China machine candidates: {qc["medqa_mainland_candidates"]}

MedQA-Taiwan machine candidates: {qc["medqa_taiwan_candidates"]}

MedMCQA machine candidates: {qc["medmcqa_candidates"]}

## 5. Non-Vignette Flag Summary

Rows with `likely_non_vignette_flag = yes`: {qc["likely_non_vignette_n"]} / {qc["total_rows"]} ({pct(qc["likely_non_vignette_n"], qc["total_rows"])})

This flag identifies likely factual-question language and will support false-positive review. It is not an exclusion rule at this step.

## 6. Missingness and Quality Concerns

Missing answer:

{qc["missing_answer_n"]} / {qc["total_rows"]} ({pct(qc["missing_answer_n"], qc["total_rows"])})

Missing explanation:

{qc["missing_explanation_n"]} / {qc["total_rows"]} ({pct(qc["missing_explanation_n"], qc["total_rows"])})

Abnormally short stems (`stem_char_length < 10` or `stem_word_count < 3`):

{qc["short_stem_n"]} / {qc["total_rows"]} ({pct(qc["short_stem_n"], qc["total_rows"])})

Possible image/table references:

{qc["image_table_n"]} / {qc["total_rows"]} ({pct(qc["image_table_n"], qc["total_rows"])})

Rows with missing `question_stem`:

{qc["missing_stem_n"]} / {qc["total_rows"]} ({pct(qc["missing_stem_n"], qc["total_rows"])})

## 7. MedQA Feasibility Assessment

MedQA total machine vignette candidates: {qc["medqa_candidates"]}

Feasibility threshold:

1. >=800: main study preliminarily feasible.
2. >=1200: main study feasibility is stronger.

Assessment: {qc["medqa_feasibility"]}

This is a machine-candidate feasibility assessment only. It does not define the final eligible patient/clinical vignette sample.

## 8. MedMCQA Extension Feasibility Assessment

MedMCQA total machine vignette candidates: {qc["medmcqa_candidates"]}

Extension threshold:

1. >=300: may proceed to later extension eligibility review.
2. <300: do not enter formal extension analysis; retain as feasibility result or exclusion explanation.

Assessment: {qc["medmcqa_feasibility"]}

MedMCQA remains conditional extension only and must still pass feasibility audit, human eligibility pilot, and reliability checks before any formal extension or sensitivity analysis.

## 9. Limitations of Rule-Based Candidate Identification

1. Trigger terms can over-identify factual questions that mention symptoms, age, or demographic words.
2. Some clinical vignettes may lack explicit trigger terms and be missed.
3. Chinese single-character terms such as sex/gender markers are difficult to use without false positives, so they are handled conservatively where possible.
4. `likely_non_vignette_flag` can be positive in true clinical vignettes because examination items often include "which of the following" phrasing.
5. This step does not assess clinical relevance, contextualization, SDOH, hidden curriculum, cultural humility, or representational concern.
6. All machine candidates require human eligibility review, and non-candidates should be sampled in Step 7 for false-negative audit.

## 10. PASS/FAIL Conclusion

{qc["conclusion"]}

Reason:

{qc["conclusion_reason"]}

Critical QC:

1. Output critical fields present: {qc["critical_fields_status"]}
2. Row count preserved: {qc["row_count_status"]}
3. UID count preserved from standardized input: {qc["uid_status"]}
4. MedQA candidate threshold: {qc["medqa_threshold_status"]}
5. Raw immutability check: {qc["raw_immutability_status"]}
6. Machine label not final eligible label: PASS

## 11. Recommendation on Whether to Enter Step 7

Recommendation: {qc["step7_recommendation"]}

Step 7 should audit false negatives by sampling non-candidate and low-score records, stratified by dataset, source_region, language, and subject where applicable. It should not yet perform final interpretive coding for contextualization or representational concern.

Potential pre-Step 7 checks:

1. Review whether the vignette trigger dictionary needs expansion after inspecting false negatives.
2. Check whether Chinese patient-vignette terms are underdetected, especially short Mainland and Taiwan items.
3. Check whether English patient-vignette terms such as abbreviated age formats need expansion.
4. Evaluate whether likely_non_vignette rules are too broad for exam-style clinical vignettes.
5. Keep MedQA as the main study path if human audit supports candidate quality.
6. Keep MedMCQA as conditional extension only until additional eligibility and reliability checks pass.
7. Update `scripts/02_identify_vignette_candidates.py` only through a documented protocol/version change if Step 7 identifies systematic false negatives.
8. Update `decision_log.md` if thresholds or dictionaries are revised.

是否进入 Step 7：false-negative 漏检审计抽样？
"""
    REPORT_PATH.write_text(text, encoding="utf-8")


def main() -> int:
    gate = report_conclusion(GATE_REPORT)
    if gate not in {"PASS", "CONDITIONAL PASS"}:
        stop("reports/03_STANDARDIZATION_QC.md is missing or does not have PASS/CONDITIONAL PASS conclusion.")
        return 1
    if not INPUT_PATH.exists():
        stop("data/interim/all_questions_standardized.csv does not exist.")
        return 1
    for output in [OUTPUT_PATH, SUMMARY_PATH, REPORT_PATH]:
        if output.exists():
            raise FileExistsError(f"Refusing to overwrite existing output: {output}")

    total_rows = 0
    rows_written = 0
    input_uids: set[str] = set()
    output_uids: set[str] = set()
    duplicate_output_uids = 0
    dataset = defaultdict(lambda: {"total": 0, "candidate": 0})
    source = defaultdict(lambda: {"total": 0, "candidate": 0})
    language = defaultdict(lambda: {"total": 0, "candidate": 0})
    medmcqa_subject = defaultdict(lambda: {"total": 0, "candidate": 0})
    groups: dict[tuple[str, str, str, str], GroupStats] = defaultdict(GroupStats)
    likely_non_vignette_n = 0
    missing_answer_n = 0
    missing_explanation_n = 0
    missing_stem_n = 0
    short_stem_n = 0
    image_table_n = 0
    score_counter = Counter()

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with INPUT_PATH.open("r", encoding="utf-8", newline="") as infile, OUTPUT_PATH.open("w", encoding="utf-8", newline="") as outfile:
        reader = csv.DictReader(infile)
        if reader.fieldnames is None:
            stop("Standardized data could not be read as CSV with header.")
            return 1
        writer = csv.DictWriter(outfile, fieldnames=reader.fieldnames + NEW_FIELDS)
        writer.writeheader()
        for row in reader:
            total_rows += 1
            input_uids.add(row["uid"])
            new = identify(row)
            out = dict(row)
            out.update(new)
            writer.writerow(out)
            rows_written += 1
            if row["uid"] in output_uids:
                duplicate_output_uids += 1
            output_uids.add(row["uid"])
            is_candidate = new["machine_vignette_candidate"] == "yes"
            ds = row["dataset"]
            sr = row["source_region"]
            lang = row["language"]
            dataset[ds]["total"] += 1
            source[(ds, sr)]["total"] += 1
            language[(ds, sr, lang)]["total"] += 1
            if is_candidate:
                dataset[ds]["candidate"] += 1
                source[(ds, sr)]["candidate"] += 1
                language[(ds, sr, lang)]["candidate"] += 1
            if ds == "MedMCQA":
                subj = row["subject"]
                medmcqa_subject[subj]["total"] += 1
                if is_candidate:
                    medmcqa_subject[subj]["candidate"] += 1
            if new["likely_non_vignette_flag"] == "yes":
                likely_non_vignette_n += 1
            if row["has_answer"] != "TRUE":
                missing_answer_n += 1
            if row["has_explanation"] != "TRUE":
                missing_explanation_n += 1
            if row["question_stem"] == "NA":
                missing_stem_n += 1
            stem_char = int(row["stem_char_length"])
            stem_word = int(row["stem_word_count"])
            short = stem_char < 10 or stem_word < 3
            if short:
                short_stem_n += 1
            img = image_table_ref(row["question_stem"])
            if img:
                image_table_n += 1
            add_group(groups, row, new, short, img)
            score_counter[int(new["vignette_candidate_score"])] += 1

    write_summary(groups)

    checked, raw_mismatch, raw_writable = raw_immutability_check()
    medqa_candidates = dataset["MedQA"]["candidate"]
    medmcqa_candidates = dataset["MedMCQA"]["candidate"]
    medqa_feasibility = "Main study preliminary feasibility threshold met."
    if medqa_candidates >= 1200:
        medqa_feasibility = "Main study feasibility is stronger by machine-candidate threshold."
    elif medqa_candidates >= 800:
        medqa_feasibility = "Main study is preliminarily feasible by machine-candidate threshold."
    else:
        medqa_feasibility = "Main study candidate threshold not met."
    medmcqa_feasibility = (
        "MedMCQA may proceed to later extension eligibility review, but remains conditional."
        if medmcqa_candidates >= 300
        else "MedMCQA should not enter formal extension analysis at this stage; retain as feasibility result or exclusion explanation."
    )

    critical_fields_status = "PASS"
    with OUTPUT_PATH.open("r", encoding="utf-8", newline="") as f:
        header = next(csv.reader(f))
    for field in NEW_FIELDS:
        if field not in header:
            critical_fields_status = "FAIL"
    row_count_status = "PASS" if total_rows == rows_written else "FAIL"
    uid_status = "PASS" if input_uids == output_uids and duplicate_output_uids == 0 else "FAIL"
    medqa_threshold_status = "PASS" if medqa_candidates >= 800 else "FAIL"
    raw_immutability_status = "PASS" if raw_mismatch == 0 and raw_writable == 0 else "FAIL"
    candidate_label_status = "PASS"

    if any(
        status == "FAIL"
        for status in [critical_fields_status, row_count_status, uid_status, medqa_threshold_status, raw_immutability_status, candidate_label_status]
    ):
        conclusion = "FAIL"
        conclusion_reason = "One or more critical Step 6 checks failed."
        stop(conclusion_reason)
    else:
        conclusion = "CONDITIONAL PASS"
        conclusion_reason = (
            "Candidate identification completed reproducibly and MedQA feasibility threshold was met. "
            "Conditional status is retained because machine candidates require false-negative audit and human eligibility review, "
            "and MedMCQA remains conditional extension only."
        )

    medmcqa_subject_top = sorted(medmcqa_subject.items(), key=lambda kv: kv[1]["candidate"], reverse=True)
    qc = {
        "date": now_iso(),
        "total_rows": total_rows,
        "rows_written": rows_written,
        "dataset": dataset,
        "source": source,
        "language": language,
        "medmcqa_subject_top": medmcqa_subject_top,
        "medqa_candidates": medqa_candidates,
        "medqa_us_candidates": source[("MedQA", "US")]["candidate"],
        "medqa_mainland_candidates": source[("MedQA", "Mainland China")]["candidate"],
        "medqa_taiwan_candidates": source[("MedQA", "Taiwan")]["candidate"],
        "medmcqa_candidates": medmcqa_candidates,
        "likely_non_vignette_n": likely_non_vignette_n,
        "missing_answer_n": missing_answer_n,
        "missing_explanation_n": missing_explanation_n,
        "missing_stem_n": missing_stem_n,
        "short_stem_n": short_stem_n,
        "image_table_n": image_table_n,
        "medqa_feasibility": medqa_feasibility,
        "medmcqa_feasibility": medmcqa_feasibility,
        "conclusion": conclusion,
        "conclusion_reason": conclusion_reason,
        "critical_fields_status": critical_fields_status,
        "row_count_status": row_count_status,
        "uid_status": uid_status,
        "medqa_threshold_status": medqa_threshold_status,
        "raw_immutability_status": raw_immutability_status,
        "step7_recommendation": "enter Step 7 for false-negative audit sampling",
        "raw_paths_checked": checked,
        "raw_mismatch": raw_mismatch,
        "raw_writable": raw_writable,
        "score_counter": score_counter,
    }
    write_report(qc)
    if conclusion == "FAIL":
        return 1
    print(f"Wrote {OUTPUT_PATH} with {rows_written} rows")
    print(f"Wrote {SUMMARY_PATH}")
    print(f"Wrote {REPORT_PATH}")
    print(f"MedQA machine candidates: {medqa_candidates}")
    print(f"MedMCQA machine candidates: {medmcqa_candidates}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
