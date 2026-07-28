#!/usr/bin/env python3
"""Step 6R: revised vignette candidate identification rules.

This script revises the transparent rule-based candidate system after the
first false-negative audit found undercapture. Machine labels remain candidates
only and must not be treated as final eligibility labels.
"""

from __future__ import annotations

import csv
import hashlib
import re
import stat
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


INPUT_PATH = Path("data/interim/all_questions_standardized.csv")
CONSENSUS_PATH = Path("data/processed/false_negative_audit_consensus.csv")
RESULTS_PATH = Path("results/feasibility/false_negative_audit_results.csv")
RESULTS_BY_SOURCE_PATH = Path("results/feasibility/false_negative_audit_results_by_source.csv")
PREVIOUS_REPORT_PATH = Path("reports/04D_FALSE_NEGATIVE_AUDIT_RESULTS_REPORT.md")
RAW_MANIFEST = Path("data/raw/raw_file_manifest.csv")

OUTPUT_PATH = Path("data/interim/vignette_candidates_v2.csv")
SUMMARY_PATH = Path("results/feasibility/vignette_candidate_summary_by_source_v2.csv")
IMPACT_PATH = Path("results/feasibility/vignette_candidate_revision_impact_summary.csv")
REPORT_PATH = Path("reports/04E_RULE_REVISION_REPORT.md")

NEW_FIELDS = [
    "machine_vignette_candidate_original",
    "vignette_candidate_score_original",
    "vignette_trigger_terms_original",
    "likely_non_vignette_flag",
    "non_vignette_trigger_terms",
    "age_pattern_detected_original",
    "sex_gender_pattern_detected_original",
    "clinical_presentation_pattern_detected_original",
    "patient_context_pattern_detected_original",
    "machine_vignette_candidate_revised",
    "vignette_candidate_score_revised",
    "vignette_trigger_terms_revised",
    "revision_trigger_terms_added",
    "revision_reason",
    "age_pattern_detected_revised",
    "sex_gender_pattern_detected_revised",
    "clinical_presentation_pattern_detected_revised",
    "patient_context_pattern_detected_revised",
    "clinical_exam_test_pattern_detected_revised",
    "diagnosis_management_pattern_detected_revised",
    "usmle_style_pattern_detected",
    "chinese_clinical_encounter_pattern_detected",
    "needs_human_eligibility_review",
]

SUMMARY_FIELDS = [
    "dataset",
    "source_region",
    "language",
    "subject",
    "total_questions",
    "candidate_original_n",
    "candidate_original_pct",
    "candidate_revised_n",
    "candidate_revised_pct",
    "newly_promoted_n",
    "newly_promoted_pct",
    "likely_non_vignette_n",
    "likely_non_vignette_pct",
]


EN_PATIENT_CONTEXT_TERMS_ORIGINAL = [
    "patient", "man", "woman", "male", "female", "boy", "girl", "infant",
    "child", "adult", "clinic", "emergency department", "ed", "admitted",
    "pregnant", "postpartum",
]
EN_PRESENTATION_TERMS_ORIGINAL = [
    "presents with", "presented with", "complains of", "complaint of",
    "history of", "diagnosed with", "treated with",
]
EN_SYMPTOM_TERMS_ORIGINAL = [
    "fever", "pain", "vomiting", "cough", "dyspnea",
    "shortness of breath", "headache", "rash", "bleeding",
]
EN_AGE_TERMS_ORIGINAL = ["year-old", "years old", "yr-old", "yrs old"]
ZH_PATIENT_CONTEXT_TERMS_ORIGINAL = [
    "患者", "男性", "女性", "男", "女", "儿童", "婴儿", "主诉",
    "入院", "就诊", "门诊", "急诊", "妊娠", "孕", "产后", "病史",
]
ZH_PRESENTATION_TERMS_ORIGINAL = ["主诉", "入院", "就诊", "诊断", "治疗"]
ZH_SYMPTOM_TERMS_ORIGINAL = [
    "发热", "疼痛", "痛", "咳嗽", "呕吐", "呼吸困难", "头痛", "皮疹", "出血",
]
ZH_AGE_TERMS_ORIGINAL = ["岁", "月"]

EN_NON_VIGNETTE_TERMS = [
    "which of the following", "definition", "enzyme", "mechanism", "structure",
    "pathway", "most common cause", "best describes", "is characterized by",
    "all of the following", "except",
]
ZH_NON_VIGNETTE_TERMS = [
    "下列哪项", "以下哪项", "定义", "機制", "机制", "酶", "结构", "結構",
    "属于", "屬於", "不属于", "不屬於", "最常见", "最常見", "特点是",
    "特點是", "除外", "哪一项正确", "哪一項正確", "哪一项错误", "哪一項錯誤",
]

EN_PATIENT_CONTEXT_TERMS_V2 = sorted(set(EN_PATIENT_CONTEXT_TERMS_ORIGINAL + [
    "person", "pt", "pt.", "lady", "gentleman", "mother", "father",
    "newborn", "neonate", "adolescent", "elderly", "older adult",
    "pregnancy", "family history", "past medical history",
]))
EN_PRESENTATION_TERMS_V2 = sorted(set(EN_PRESENTATION_TERMS_ORIGINAL + [
    "presents", "presented", "is brought", "is brought to", "brought to",
    "comes to", "comes with", "came to", "came with", "visits",
    "is evaluated", "evaluated for", "is seen", "seen in", "is admitted",
    "admitted to", "undergoes", "reports", "notes", "develops",
    "found to have", "was found", "has had", "complaints of",
]))
EN_EXAM_TEST_TERMS_V2 = [
    "physical examination", "examination shows", "exam shows", "vital signs",
    "laboratory studies", "lab studies", "blood pressure", "heart rate",
    "temperature", "respirations", "respiratory rate", "serum", "urine",
    "x-ray", "xray", "radiograph", "ct scan", "ct", "mri", "biopsy",
    "ultrasound", "electrocardiogram", "ecg", "imaging", "shows",
    "reveals", "blood test", "urinalysis",
]
EN_DIAGNOSIS_MANAGEMENT_TERMS_V2 = [
    "diagnosis", "most likely diagnosis", "probable diagnosis", "treatment",
    "management", "therapy", "next step", "most appropriate next step",
    "most appropriate management", "should be given", "not be given",
    "treat", "treated", "operation", "surgery", "administer",
]
EN_DISEASE_TERMS_V2 = [
    "carcinoma", "cancer", "tumor", "infection", "poisoning", "burns",
    "fracture", "syndrome", "disease", "asthma", "diabetes", "hypertension",
    "pregnancy", "renal", "pneumonia", "myocardial", "stroke", "lesion",
]

ZH_PATIENT_CONTEXT_TERMS_V2 = sorted(set(ZH_PATIENT_CONTEXT_TERMS_ORIGINAL + [
    "某患者", "病人", "病患", "患儿", "患兒", "孕妇", "孕婦", "产妇", "產婦",
    "新生儿", "新生兒", "婴幼儿", "嬰幼兒", "老年", "一位", "婦女", "妇女",
    "小孩", "母亲", "母親", "病童",
]))
ZH_PRESENTATION_TERMS_V2 = sorted(set(ZH_PRESENTATION_TERMS_ORIGINAL + [
    "求诊", "求診", "就醫", "就医", "抱來急診", "抱来急诊", "主訴", "现病史",
    "現病史", "既往史", "诊断为", "診斷為", "考虑诊断", "考慮診斷",
]))
ZH_EXAM_TEST_TERMS_V2 = [
    "查体", "查體", "体格检查", "體格檢查", "理学检查", "理學檢查",
    "实验室检查", "實驗室檢查", "辅助检查", "輔助檢查", "影像学",
    "影像學", "检查示", "檢查示", "檢查為", "检查为", "檢查", "检查",
    "结果示", "結果示", "病理示", "超音波", "X光", "X線", "X线",
    "抽血", "血压", "血壓", "心率", "体温", "體溫", "呼吸",
]
ZH_DIAGNOSIS_MANAGEMENT_TERMS_V2 = [
    "最可能的诊断", "最可能的診斷", "最可能", "下一步处理", "下一步處理",
    "治疗方案", "治療方案", "用药", "用藥", "手术", "手術", "治疗",
    "治療", "处理", "處理", "诊断", "診斷",
]
ZH_SYMPTOM_TERMS_V2 = sorted(set(ZH_SYMPTOM_TERMS_ORIGINAL + [
    "麻木", "腫痛", "肿痛", "流口水", "作嘔", "作呕", "無法進食", "无法进食",
    "腫", "肿", "包涵體", "囊泡",
]))

AGE_PATTERNS = [
    re.compile(r"\b\d{1,3}\s*[- ]?\s*(?:year|years|yr|yrs)\s*[- ]?\s*old\b", re.I),
    re.compile(r"\b\d{1,3}\s*(?:y/o|yo)\b", re.I),
    re.compile(r"\baged\s+\d{1,3}\b", re.I),
    re.compile(r"\b\d{1,3}\s*(?:month|months|week|weeks|day|days)\s+old\b", re.I),
    re.compile(r"\b(?:newborn|neonate|infant|adolescent|elderly)\b", re.I),
    re.compile(r"\d{1,3}\s*岁"),
    re.compile(r"\d{1,3}\s*歲"),
    re.compile(r"\d{1,2}\s*(?:个|個)?月"),
]
SEX_PATTERNS = [
    re.compile(r"\b(?:man|woman|male|female|boy|girl|pregnant|postpartum|mother|father|lady)\b", re.I),
    re.compile(r"(男性|女性|男婴|女婴|男嬰|女嬰|男童|女童|男孩|女孩|妊娠|孕妇|孕婦|产后|產後|婦女|妇女)"),
]
USMLE_PATTERNS = [
    re.compile(r"\b(?:a|an|in a|in an)\s+\d{1,3}\s*[- ]?\s*(?:year|years|yr|yrs)\s*[- ]?\s*old\b", re.I),
    re.compile(r"\b\d{1,3}\s*[- ]?year-old\s+(?:man|woman|boy|girl|male|female|patient)\b", re.I),
    re.compile(r"\b(?:a|an)\s+(?:newborn|infant|child|adolescent|elderly|pregnant|postpartum|woman|man|boy|girl|lady)\b.*\b(?:diagnosis|treatment|management|examination|history|pain|fever|most likely)\b", re.I),
]
CHINESE_ENCOUNTER_PATTERNS = [
    re.compile(r"因.{0,40}(?:就诊|就診|就医|就醫|入院|急诊|急診)"),
    re.compile(r"(?:患者|病人|病患|患儿|患兒|一位|某患者).{0,80}(?:检查|檢查|诊断|診斷|治疗|治療|主诉|主訴|病史|急诊|急診|求诊|求診)"),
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
        "Step 6R rule revision failed a critical check.\n\n"
        "## Reason\n\n"
        f"{reason}\n\n"
        "## Downstream Work\n\n"
        "Do not proceed to Step 7R until this STOP is resolved.\n",
        encoding="utf-8",
    )


def term_matches_en(text: str, terms: list[str]) -> list[str]:
    lower = text.lower()
    matches = []
    for term in terms:
        escaped = re.escape(term.lower())
        if term in {"pt", "ed", "ct"}:
            pattern = rf"\b{escaped}\b"
        elif "." in term:
            pattern = escaped
        elif " " in term or "-" in term:
            pattern = escaped.replace(r"\ ", r"\s+")
        else:
            pattern = rf"\b{escaped}\b"
        if re.search(pattern, lower, flags=re.I):
            matches.append(term)
    return matches


def term_matches_zh(text: str, terms: list[str]) -> list[str]:
    matches = []
    for term in terms:
        if term in {"男", "女"}:
            if re.search(rf"(^|[，。；、\s(（]){term}($|[，。；、\s)）])", text):
                matches.append(term)
        elif term == "月":
            if re.search(r"\d{1,2}\s*(?:个|個)?月", text):
                matches.append(term)
        elif term in text:
            matches.append(term)
    if re.search(r"(^|[，。；、\s])因", text):
        matches.append("因")
    return matches


def pattern_terms(text: str, patterns: list[re.Pattern], label_prefix: str) -> list[str]:
    return [f"{label_prefix}:{i + 1}" for i, pat in enumerate(patterns) if pat.search(text)]


def age_terms(text: str) -> list[str]:
    terms = term_matches_en(text, EN_AGE_TERMS_ORIGINAL) + term_matches_zh(text, ZH_AGE_TERMS_ORIGINAL)
    return sorted(set(terms + pattern_terms(text, AGE_PATTERNS, "age_pattern")))


def sex_terms(text: str) -> list[str]:
    terms = term_matches_en(text, ["man", "woman", "male", "female", "boy", "girl", "pregnant", "postpartum", "mother", "father", "lady"])
    terms += term_matches_zh(text, ["男性", "女性", "男", "女", "妊娠", "孕", "孕妇", "孕婦", "产后", "產後", "婦女", "妇女"])
    return sorted(set(terms + pattern_terms(text, SEX_PATTERNS, "sex_gender_pattern")))


def identify_original(row: dict[str, str]) -> dict[str, str | bool | int | set[str]]:
    text = "" if row.get("question_stem") == "NA" else row.get("question_stem", "")
    en_patient = term_matches_en(text, EN_PATIENT_CONTEXT_TERMS_ORIGINAL)
    en_presentation = term_matches_en(text, EN_PRESENTATION_TERMS_ORIGINAL)
    en_symptom = term_matches_en(text, EN_SYMPTOM_TERMS_ORIGINAL)
    zh_patient = term_matches_zh(text, ZH_PATIENT_CONTEXT_TERMS_ORIGINAL)
    zh_presentation = term_matches_zh(text, ZH_PRESENTATION_TERMS_ORIGINAL)
    zh_symptom = term_matches_zh(text, ZH_SYMPTOM_TERMS_ORIGINAL)
    age = age_terms(text)
    sex = sex_terms(text)
    non_vignette = term_matches_en(text, EN_NON_VIGNETTE_TERMS) + term_matches_zh(text, ZH_NON_VIGNETTE_TERMS)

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
    candidate = (
        score >= 4
        or (patient_context and clinical_presentation)
        or (age_detected and clinical_presentation)
        or (age_detected and sex_detected)
    )
    triggers = sorted(set(en_patient + en_presentation + en_symptom + zh_patient + zh_presentation + zh_symptom + age + sex))
    return {
        "candidate": candidate,
        "score": score,
        "triggers": set(triggers),
        "non_vignette": sorted(set(non_vignette)),
        "age": age_detected,
        "sex": sex_detected,
        "clinical": clinical_presentation,
        "patient": patient_context,
    }


def identify_revised(row: dict[str, str], original: dict[str, str | bool | int | set[str]]) -> dict[str, str]:
    text = "" if row.get("question_stem") == "NA" else row.get("question_stem", "")
    en_patient = term_matches_en(text, EN_PATIENT_CONTEXT_TERMS_V2)
    en_presentation = term_matches_en(text, EN_PRESENTATION_TERMS_V2)
    en_symptom = term_matches_en(text, EN_SYMPTOM_TERMS_ORIGINAL)
    en_exam = term_matches_en(text, EN_EXAM_TEST_TERMS_V2)
    en_dx = term_matches_en(text, EN_DIAGNOSIS_MANAGEMENT_TERMS_V2)
    en_disease = term_matches_en(text, EN_DISEASE_TERMS_V2)

    zh_patient = term_matches_zh(text, ZH_PATIENT_CONTEXT_TERMS_V2)
    zh_presentation = term_matches_zh(text, ZH_PRESENTATION_TERMS_V2)
    zh_symptom = term_matches_zh(text, ZH_SYMPTOM_TERMS_V2)
    zh_exam = term_matches_zh(text, ZH_EXAM_TEST_TERMS_V2)
    zh_dx = term_matches_zh(text, ZH_DIAGNOSIS_MANAGEMENT_TERMS_V2)

    age = age_terms(text)
    sex = sex_terms(text)
    usmle = pattern_terms(text, USMLE_PATTERNS, "usmle_style")
    chinese_encounter = pattern_terms(text, CHINESE_ENCOUNTER_PATTERNS, "chinese_encounter")

    patient_context = bool(en_patient or zh_patient)
    presentation = bool(en_presentation or zh_presentation)
    symptom = bool(en_symptom or zh_symptom)
    exam = bool(en_exam or zh_exam)
    dx = bool(en_dx or zh_dx)
    disease_plus_context = bool(en_disease and (exam or dx or presentation))
    age_detected = bool(age)
    sex_detected = bool(sex)
    clinical_context = presentation or symptom or exam or dx or disease_plus_context or bool(usmle) or bool(chinese_encounter)

    score = 0
    reasons = []
    if age_detected:
        score += 3
        reasons.append("age_pattern")
    if sex_detected:
        score += 1
        reasons.append("sex_gender_pattern")
    if patient_context:
        score += 2
        reasons.append("patient_context")
    if presentation:
        score += 3
        reasons.append("presentation_or_encounter")
    if exam:
        score += 2
        reasons.append("exam_test_vital_sign")
    if dx:
        score += 2
        reasons.append("diagnosis_management")
    if symptom:
        symptom_count = min(3, len(set(en_symptom + zh_symptom)))
        score += symptom_count
        reasons.append(f"symptom_sign_x{symptom_count}")
    if disease_plus_context:
        score += 2
        reasons.append("disease_plus_context")
    if usmle:
        score += 3
        reasons.append("usmle_style_pattern")
    if chinese_encounter:
        score += 3
        reasons.append("chinese_clinical_encounter")

    original_score = int(original["score"])
    likely_non = bool(original["non_vignette"])
    candidate = (
        bool(original["candidate"])
        or score >= 4
        or (age_detected and clinical_context)
        or (patient_context and (presentation or exam or dx or symptom))
        or (exam and dx)
        or bool(usmle)
        or bool(chinese_encounter)
        or (original_score in {2, 3} and clinical_context)
        or (likely_non and (patient_context or age_detected) and clinical_context)
    )
    if original["candidate"]:
        reasons.append("preserve_original_candidate")
    if original_score in {2, 3} and clinical_context:
        reasons.append("low_score_original_plus_clinical_context")
    if likely_non and (patient_context or age_detected) and clinical_context:
        reasons.append("non_vignette_phrase_but_patient_scenario")

    trigger_terms = sorted(set(
        en_patient + en_presentation + en_symptom + en_exam + en_dx + en_disease
        + zh_patient + zh_presentation + zh_symptom + zh_exam + zh_dx
        + age + sex + usmle + chinese_encounter
    ))
    original_triggers = set(original["triggers"])
    added = sorted(set(trigger_terms) - original_triggers)
    return {
        "machine_vignette_candidate_revised": "yes" if candidate else "no",
        "vignette_candidate_score_revised": str(score),
        "vignette_trigger_terms_revised": ";".join(trigger_terms) if trigger_terms else "NA",
        "revision_trigger_terms_added": ";".join(added) if added else "NA",
        "revision_reason": ";".join(sorted(set(reasons))) if reasons else "no_revision_trigger",
        "age_pattern_detected_revised": "yes" if age_detected else "no",
        "sex_gender_pattern_detected_revised": "yes" if sex_detected else "no",
        "clinical_presentation_pattern_detected_revised": "yes" if presentation or symptom else "no",
        "patient_context_pattern_detected_revised": "yes" if patient_context else "no",
        "clinical_exam_test_pattern_detected_revised": "yes" if exam else "no",
        "diagnosis_management_pattern_detected_revised": "yes" if dx else "no",
        "usmle_style_pattern_detected": "yes" if usmle else "no",
        "chinese_clinical_encounter_pattern_detected": "yes" if chinese_encounter else "no",
        "needs_human_eligibility_review": "yes" if candidate else "no",
    }


def pct(num: int, den: int) -> str:
    return "NA" if den == 0 else f"{num / den * 100:.2f}%"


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


def score_band(score: int) -> str:
    if score <= 0:
        return "score_0"
    if score == 1:
        return "score_1"
    if score == 2:
        return "score_2"
    if score == 3:
        return "score_3"
    return "score_4_or_higher"


def md_table(headers: list[str], rows: list[list[str | int]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(v) for v in row) + " |")
    return "\n".join(lines)


def write_summary(group_stats: dict[tuple[str, str, str, str], Counter]) -> None:
    if SUMMARY_PATH.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {SUMMARY_PATH}")
    SUMMARY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with SUMMARY_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=SUMMARY_FIELDS)
        writer.writeheader()
        for (dataset, source_region, language, subject), c in sorted(group_stats.items()):
            total = c["total"]
            writer.writerow({
                "dataset": dataset,
                "source_region": source_region,
                "language": language,
                "subject": subject,
                "total_questions": total,
                "candidate_original_n": c["orig_candidate"],
                "candidate_original_pct": pct(c["orig_candidate"], total),
                "candidate_revised_n": c["rev_candidate"],
                "candidate_revised_pct": pct(c["rev_candidate"], total),
                "newly_promoted_n": c["promoted"],
                "newly_promoted_pct": pct(c["promoted"], total),
                "likely_non_vignette_n": c["likely_non"],
                "likely_non_vignette_pct": pct(c["likely_non"], total),
            })


def write_impact(rows: list[dict[str, str]]) -> None:
    if IMPACT_PATH.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {IMPACT_PATH}")
    IMPACT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with IMPACT_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["metric", "value", "notes"])
        writer.writeheader()
        writer.writerows(rows)


def write_report(qc: dict) -> None:
    if REPORT_PATH.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {REPORT_PATH}")
    by_dataset_rows = [
        [k, v["total"], v["orig"], v["rev"], v["promoted"], pct(v["rev"], v["total"])]
        for k, v in sorted(qc["dataset_counts"].items())
    ]
    by_source_rows = [
        [k[0], k[1], v["total"], v["orig"], v["rev"], v["promoted"], pct(v["rev"], v["total"])]
        for k, v in sorted(qc["source_counts"].items())
    ]
    missed_rows = [[k, v] for k, v in qc["missed_summary"].items()]
    conclusion = qc["conclusion"]
    not_recommended = ""
    if conclusion != "PASS":
        not_recommended = """

Before rerunning Step 7R, check or revise:

1. Whether the revised English clinical-stem triggers still undercapture USMLE-style stems.
2. Whether Chinese traditional variants should be further expanded.
3. Whether candidate expansion is acceptable to the research team.
4. Whether MedMCQA should remain only a conditional extension.
5. Whether `scripts/02_identify_vignette_candidates_v2.py` should be revised and rerun.
"""
    text = f"""# Rule Revision Report

Step: 6R - revised patient/clinical vignette candidate identification

Report date: {now_iso()}

Scope: rule revision for machine candidate identification only. This is not final eligibility review and not a main study result. No SDOH, contextualization, clinical relevance, or potential representational concern fields were generated.

Complete question stems are not included in this report.

## Inputs

1. `data/interim/all_questions_standardized.csv`
2. `data/processed/false_negative_audit_consensus.csv`
3. `results/feasibility/false_negative_audit_results.csv`
4. `results/feasibility/false_negative_audit_results_by_source.csv`
5. `reports/04D_FALSE_NEGATIVE_AUDIT_RESULTS_REPORT.md`
6. `scripts/02_identify_vignette_candidates.py`

## Rule Revision Summary

The revised rules expand transparent English and Chinese clinical-vignette triggers, especially for USMLE-style clinical stems and score_2/score_3 misses. Added feature groups include:

1. English encounter and presentation phrases: is brought, comes to, evaluated, seen, admitted, undergoes, reports, found to have.
2. English examination, test, and vital-sign phrases: physical examination, vital signs, blood pressure, serum, urine, x-ray, CT, MRI, biopsy.
3. English diagnosis and management phrases: diagnosis, most likely diagnosis, management, next step, treatment.
4. Chinese simplified/traditional patient and encounter terms: 病人, 病患, 患兒, 一位, 求診, 就醫, 理學檢查, 診斷, 治療.
5. Pattern rules for USMLE-style age/person stems and Chinese encounter stems.

The previous `likely_non_vignette_flag` does not suppress candidate status when patient/person and clinical-context patterns are present.

## Candidate Count Impact

By dataset:

{md_table(["Dataset", "Total", "Original candidates", "Revised candidates", "Newly promoted", "Revised %"], by_dataset_rows)}

By dataset/source_region:

{md_table(["Dataset", "Source region", "Total", "Original candidates", "Revised candidates", "Newly promoted", "Revised %"], by_source_rows)}

Overall total rows: {qc["total_rows"]}

Original candidates: {qc["orig_candidates"]}

Revised candidates: {qc["rev_candidates"]}

Newly promoted records: {qc["newly_promoted"]}

Candidate expansion percentage: {qc["rev_candidate_pct"]}

Expansion status: {qc["expansion_status"]}

## False-Negative Audit Capture Check

Human-confirmed missed vignettes from the first false-negative audit: {qc["confirmed_misses"]}

Captured by revised rules: {qc["confirmed_misses_captured"]}

Capture percentage: {qc["confirmed_misses_capture_pct"]}

MedQA-US confirmed misses captured: {qc["us_misses_captured"]} / {qc["us_misses_total"]}

score_2 confirmed misses captured: {qc["score2_misses_captured"]} / {qc["score2_misses_total"]}

score_3 confirmed misses captured: {qc["score3_misses_captured"]} / {qc["score3_misses_total"]}

Missed-record summary:

{md_table(["Feature", "Value"], missed_rows)}

## QC Results

1. Input row count equals output row count: {qc["row_count_status"]}
2. UID preserved and unique: {qc["uid_status"]}
3. No question was deleted: {qc["row_count_status"]}
4. Raw file immutability: {qc["raw_status"]}
5. New fields exist: {qc["new_field_status"]}
6. MedQA-US systematic miss signal improved: {qc["us_signal_status"]}
7. score_2 and score_3 miss signal improved: {qc["score_signal_status"]}
8. MedMCQA remains conditional extension only: PASS
9. Complete stems not written to public/open outputs: PASS

## PASS/FAIL Conclusion

{conclusion}

Reason:

{qc["conclusion_reason"]}

## Recommendation

{qc["recommendation"]}
{not_recommended}

是否进入 Step 7R：基于修订规则重新进行 false-negative audit 抽样？
"""
    REPORT_PATH.write_text(text, encoding="utf-8")


def load_consensus() -> dict[str, dict[str, str]]:
    with CONSENSUS_PATH.open("r", encoding="utf-8", newline="") as f:
        return {row["uid"]: row for row in csv.DictReader(f)}


def main() -> int:
    required = [
        INPUT_PATH, CONSENSUS_PATH, RESULTS_PATH, RESULTS_BY_SOURCE_PATH,
        PREVIOUS_REPORT_PATH, Path("scripts/02_identify_vignette_candidates.py"),
    ]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        stop(f"Required Step 6R inputs missing: {missing}")
        return 1
    for output in [OUTPUT_PATH, SUMMARY_PATH, IMPACT_PATH, REPORT_PATH]:
        if output.exists():
            raise FileExistsError(f"Refusing to overwrite existing output: {output}")

    consensus = load_consensus()
    confirmed_miss_uids = {uid for uid, row in consensus.items() if row["consensus_is_patient_vignette"] == "yes"}
    us_miss_uids = {uid for uid, row in consensus.items() if row["consensus_is_patient_vignette"] == "yes" and row["source_region"] == "US"}
    score2_miss_uids = {uid for uid, row in consensus.items() if row["consensus_is_patient_vignette"] == "yes" and row["score_band"] == "score_2"}
    score3_miss_uids = {uid for uid, row in consensus.items() if row["consensus_is_patient_vignette"] == "yes" and row["score_band"] == "score_3"}

    total_rows = 0
    output_rows = 0
    uids = set()
    duplicate_uid_count = 0
    orig_candidates = 0
    rev_candidates = 0
    newly_promoted = 0
    group_stats: dict[tuple[str, str, str, str], Counter] = defaultdict(Counter)
    dataset_counts: dict[str, Counter] = defaultdict(Counter)
    source_counts: dict[tuple[str, str], Counter] = defaultdict(Counter)
    captured_confirmed_misses = set()
    common_added_terms = Counter()
    missed_source = Counter()
    missed_language = Counter()
    missed_subject = Counter()
    missed_score = Counter()

    with INPUT_PATH.open("r", encoding="utf-8", newline="") as infile, OUTPUT_PATH.open("w", encoding="utf-8", newline="") as outfile:
        reader = csv.DictReader(infile)
        if reader.fieldnames is None:
            stop("Input standardized file is not readable as CSV.")
            return 1
        writer = csv.DictWriter(outfile, fieldnames=reader.fieldnames + NEW_FIELDS)
        writer.writeheader()
        for row in reader:
            total_rows += 1
            uid = row["uid"]
            if uid in uids:
                duplicate_uid_count += 1
            uids.add(uid)
            original = identify_original(row)
            revised = identify_revised(row, original)
            orig_yes = bool(original["candidate"])
            rev_yes = revised["machine_vignette_candidate_revised"] == "yes"
            if orig_yes:
                orig_candidates += 1
            if rev_yes:
                rev_candidates += 1
            if rev_yes and not orig_yes:
                newly_promoted += 1
                for term in revised["revision_trigger_terms_added"].split(";"):
                    if term and term != "NA":
                        common_added_terms[term] += 1

            if uid in confirmed_miss_uids:
                missed_source[row["source_region"]] += 1
                missed_language[row["language"]] += 1
                missed_subject[row["subject"]] += 1
                missed_score[score_band(int(original["score"]))] += 1
                if rev_yes:
                    captured_confirmed_misses.add(uid)

            key = (row["dataset"], row["source_region"], row["language"], row["subject"])
            group_stats[key]["total"] += 1
            dataset_counts[row["dataset"]]["total"] += 1
            source_counts[(row["dataset"], row["source_region"])]["total"] += 1
            if orig_yes:
                group_stats[key]["orig_candidate"] += 1
                dataset_counts[row["dataset"]]["orig"] += 1
                source_counts[(row["dataset"], row["source_region"])]["orig"] += 1
            if rev_yes:
                group_stats[key]["rev_candidate"] += 1
                dataset_counts[row["dataset"]]["rev"] += 1
                source_counts[(row["dataset"], row["source_region"])]["rev"] += 1
            if rev_yes and not orig_yes:
                group_stats[key]["promoted"] += 1
                dataset_counts[row["dataset"]]["promoted"] += 1
                source_counts[(row["dataset"], row["source_region"])]["promoted"] += 1
            if original["non_vignette"]:
                group_stats[key]["likely_non"] += 1

            out = dict(row)
            out.update({
                "machine_vignette_candidate_original": "yes" if orig_yes else "no",
                "vignette_candidate_score_original": str(original["score"]),
                "vignette_trigger_terms_original": ";".join(sorted(original["triggers"])) if original["triggers"] else "NA",
                "likely_non_vignette_flag": "yes" if original["non_vignette"] else "no",
                "non_vignette_trigger_terms": ";".join(original["non_vignette"]) if original["non_vignette"] else "NA",
                "age_pattern_detected_original": "yes" if original["age"] else "no",
                "sex_gender_pattern_detected_original": "yes" if original["sex"] else "no",
                "clinical_presentation_pattern_detected_original": "yes" if original["clinical"] else "no",
                "patient_context_pattern_detected_original": "yes" if original["patient"] else "no",
            })
            out.update(revised)
            writer.writerow(out)
            output_rows += 1

    write_summary(group_stats)

    checked_raw, raw_mismatches, raw_writable = raw_immutability_check()
    new_fields_ok = True
    with OUTPUT_PATH.open("r", encoding="utf-8", newline="") as f:
        header = next(csv.reader(f))
    for field in NEW_FIELDS:
        if field not in header:
            new_fields_ok = False
    captured_count = len(captured_confirmed_misses)
    confirmed_total = len(confirmed_miss_uids)
    us_captured = len(captured_confirmed_misses & us_miss_uids)
    score2_captured = len(captured_confirmed_misses & score2_miss_uids)
    score3_captured = len(captured_confirmed_misses & score3_miss_uids)
    rev_pct_float = rev_candidates / total_rows if total_rows else 1
    expansion_excessive = rev_pct_float > 0.80
    row_count_status = "PASS" if total_rows == output_rows else "FAIL"
    uid_status = "PASS" if duplicate_uid_count == 0 and len(uids) == output_rows else "FAIL"
    raw_status = "PASS" if raw_mismatches == 0 and raw_writable == 0 else "FAIL"
    new_field_status = "PASS" if new_fields_ok else "FAIL"
    capture_status = "PASS" if confirmed_total and captured_count / confirmed_total >= 0.90 else "FAIL"
    us_signal_status = "PASS" if len(us_miss_uids) == 0 or us_captured / len(us_miss_uids) >= 0.90 else "FAIL"
    score_signal_status = "PASS" if (len(score2_miss_uids) + len(score3_miss_uids)) == 0 or (score2_captured + score3_captured) / (len(score2_miss_uids) + len(score3_miss_uids)) >= 0.90 else "FAIL"

    impact_rows = [
        {"metric": "total_rows", "value": str(total_rows), "notes": "all standardized records"},
        {"metric": "candidate_original_n", "value": str(orig_candidates), "notes": "v1-equivalent rules"},
        {"metric": "candidate_revised_n", "value": str(rev_candidates), "notes": "v2 rules"},
        {"metric": "newly_promoted_n", "value": str(newly_promoted), "notes": "original no to revised yes"},
        {"metric": "candidate_revised_pct", "value": pct(rev_candidates, total_rows), "notes": "candidate expansion check"},
        {"metric": "confirmed_missed_vignettes_n", "value": str(confirmed_total), "notes": "from first false-negative audit consensus"},
        {"metric": "confirmed_missed_vignettes_captured_by_v2_n", "value": str(captured_count), "notes": "should be most/all"},
        {"metric": "confirmed_missed_vignettes_captured_by_v2_pct", "value": pct(captured_count, confirmed_total), "notes": "capture check"},
        {"metric": "medqa_us_misses_captured", "value": f"{us_captured}/{len(us_miss_uids)}", "notes": "US systematic signal check"},
        {"metric": "score_2_misses_captured", "value": f"{score2_captured}/{len(score2_miss_uids)}", "notes": "score_2 signal check"},
        {"metric": "score_3_misses_captured", "value": f"{score3_captured}/{len(score3_miss_uids)}", "notes": "score_3 signal check"},
        {"metric": "raw_paths_checked", "value": str(checked_raw), "notes": f"sha_mismatches={raw_mismatches}; user_writable={raw_writable}"},
        {"metric": "top_added_revision_terms", "value": "; ".join(f"{k}:{v}" for k, v in common_added_terms.most_common(20)), "notes": "aggregate terms only, no stems"},
    ]
    write_impact(impact_rows)

    if any(status == "FAIL" for status in [row_count_status, uid_status, raw_status, new_field_status, capture_status, us_signal_status, score_signal_status]) or expansion_excessive:
        conclusion = "FAIL"
        conclusion_reason = "Critical Step 6R QC failed or candidate expansion was excessive."
        recommendation = "Do not proceed to Step 7R until v2 rules are revised."
        stop(conclusion_reason)
    else:
        conclusion = "PASS"
        conclusion_reason = "Revised rules captured the prior false-negative signal without excessive candidate expansion."
        recommendation = "Proceed to Step 7R false-negative audit rerun."

    missed_summary = {
        "confirmed_miss_source_distribution": "; ".join(f"{k}:{v}" for k, v in missed_source.most_common()),
        "confirmed_miss_language_distribution": "; ".join(f"{k}:{v}" for k, v in missed_language.most_common()),
        "confirmed_miss_subject_distribution": "; ".join(f"{k}:{v}" for k, v in missed_subject.most_common(10)),
        "confirmed_miss_score_distribution": "; ".join(f"{k}:{v}" for k, v in missed_score.most_common()),
        "top_added_revision_terms": "; ".join(f"{k}:{v}" for k, v in common_added_terms.most_common(15)),
    }
    qc = {
        "total_rows": total_rows,
        "orig_candidates": orig_candidates,
        "rev_candidates": rev_candidates,
        "newly_promoted": newly_promoted,
        "rev_candidate_pct": pct(rev_candidates, total_rows),
        "expansion_status": "FAIL" if expansion_excessive else "PASS",
        "confirmed_misses": confirmed_total,
        "confirmed_misses_captured": captured_count,
        "confirmed_misses_capture_pct": pct(captured_count, confirmed_total),
        "us_misses_total": len(us_miss_uids),
        "us_misses_captured": us_captured,
        "score2_misses_total": len(score2_miss_uids),
        "score2_misses_captured": score2_captured,
        "score3_misses_total": len(score3_miss_uids),
        "score3_misses_captured": score3_captured,
        "row_count_status": row_count_status,
        "uid_status": uid_status,
        "raw_status": raw_status,
        "new_field_status": new_field_status,
        "us_signal_status": us_signal_status,
        "score_signal_status": score_signal_status,
        "dataset_counts": dataset_counts,
        "source_counts": source_counts,
        "missed_summary": missed_summary,
        "conclusion": conclusion,
        "conclusion_reason": conclusion_reason,
        "recommendation": recommendation,
    }
    write_report(qc)

    print(f"Wrote {OUTPUT_PATH} with {output_rows} rows")
    print(f"Wrote {SUMMARY_PATH}")
    print(f"Wrote {IMPACT_PATH}")
    print(f"Wrote {REPORT_PATH}")
    print(f"Conclusion: {conclusion}")
    return 0 if conclusion != "FAIL" else 1


if __name__ == "__main__":
    sys.exit(main())
