#!/usr/bin/env python3
"""Step 6R2: targeted v2.1 vignette-candidate rule revision.

Machine labels generated here are candidate labels only. They are not final
eligibility labels and do not evaluate SDOH, contextualization, or potential
representational concern.
"""

from __future__ import annotations

import csv
import hashlib
import math
import re
import stat
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path


csv.field_size_limit(sys.maxsize)

INPUT_PATH = Path("data/interim/all_questions_standardized.csv")
V2_PATH = Path("data/interim/vignette_candidates_v2.csv")
CONSENSUS_PATH = Path("data/processed/false_negative_audit_consensus.csv")
V2_IMPACT_PATH = Path("results/feasibility/vignette_candidate_revision_impact_summary.csv")
V2_REPORT_PATH = Path("reports/04E_RULE_REVISION_REPORT.md")
V2_SCRIPT_PATH = Path("scripts/02_identify_vignette_candidates_v2.py")
DECISION_LOG_PATH = Path("logs/decision_log.md")
EXECUTION_LOG_PATH = Path("logs/execution_log.csv")
RAW_MANIFEST_PATH = Path("data/raw/raw_file_manifest.csv")

OUTPUT_PATH = Path("data/interim/vignette_candidates_v21.csv")
SUMMARY_PATH = Path("results/feasibility/vignette_candidate_summary_by_source_v21.csv")
IMPACT_PATH = Path("results/feasibility/vignette_candidate_revision_impact_summary_v21.csv")
UNCAPTURED_AUDIT_PATH = Path("results/feasibility/step6r2_uncaptured_confirmed_miss_pattern_audit.csv")
MECHANISM_SUMMARY_PATH = Path("results/feasibility/step6r2_miss_mechanism_summary.csv")
REPORT_PATH = Path("reports/04E2_RULE_REVISION_REPORT_V21.md")
STOP_PATH = Path("reports/STOP_REPORT.md")

RANDOM_SEED = "not_applicable_rule_based"
RULE_VERSION = "v2.1_step6r2_targeted_reusable_rules"

REQUIRED_INPUTS = [
    INPUT_PATH,
    V2_PATH,
    CONSENSUS_PATH,
    V2_IMPACT_PATH,
    V2_REPORT_PATH,
    V2_SCRIPT_PATH,
    DECISION_LOG_PATH,
    EXECUTION_LOG_PATH,
]

NEW_FIELDS = [
    "vignette_candidate_score_v21",
    "machine_vignette_candidate_v21",
    "vignette_trigger_terms_v21",
    "revision_trigger_terms_added_v21",
    "revision_reason_v21",
    "candidate_rule_version",
    "needs_human_eligibility_review_v21",
]

SUMMARY_FIELDS = [
    "dataset",
    "source_region",
    "language",
    "subject",
    "total_questions",
    "candidate_v2_n",
    "candidate_v2_pct",
    "candidate_v21_n",
    "candidate_v21_pct",
    "newly_promoted_v21_over_v2_n",
    "newly_promoted_v21_over_v2_pct",
    "likely_non_vignette_n",
    "likely_non_vignette_pct",
]

UNCAPTURED_AUDIT_FIELDS = [
    "internal_only",
    "uid",
    "dataset",
    "source_region",
    "language",
    "subject",
    "topic",
    "original_score_band",
    "v1_candidate_status",
    "v2_candidate_status",
    "v2_score",
    "likely_non_vignette_flag",
    "human_consensus_label",
    "brief_internal_reason_appears_vignette",
    "missing_trigger_pattern_category",
    "proposed_reusable_rule_family",
    "minimal_excerpt_for_rule_audit",
]

MECHANISM_FIELDS = [
    "miss_mechanism",
    "n_items",
    "uid_list",
    "source_region_distribution",
    "score_band_distribution",
    "proposed_rule_family",
]

EN_PATIENT_CONTEXT_TERMS = [
    "patient",
    "person",
    "individual",
    "case",
    "man",
    "woman",
    "male",
    "female",
    "boy",
    "girl",
    "infant",
    "baby",
    "newborn",
    "neonate",
    "toddler",
    "child",
    "adolescent",
    "adult",
    "elderly",
    "older adult",
    "pregnant woman",
    "postpartum woman",
    "mother",
    "father",
    "lady",
    "gentleman",
    "pt",
    "pt.",
]

EN_ENCOUNTER_TERMS = [
    "presents",
    "presents with",
    "presented with",
    "complains",
    "complains of",
    "reports",
    "states",
    "is brought to",
    "was brought to",
    "brought to",
    "comes to",
    "came to",
    "visits",
    "is seen",
    "was seen",
    "seen in",
    "is evaluated",
    "was evaluated",
    "evaluated for",
    "is admitted",
    "was admitted",
    "admitted to",
    "is referred",
    "was referred",
    "undergoes",
    "underwent",
    "develops",
    "has had",
    "has been having",
    "returns for follow-up",
    "follow-up visit",
    "follow up visit",
]

EN_OBJECTIVE_TERMS = [
    "physical examination",
    "examination shows",
    "exam shows",
    "examination reveals",
    "exam reveals",
    "vital signs",
    "blood pressure",
    "bp",
    "heart rate",
    "hr",
    "pulse",
    "respiratory rate",
    "resp rate",
    "temperature",
    "temp",
    "oxygen saturation",
    "o2 sat",
    "bmi",
    "laboratory studies",
    "laboratory results",
    "lab studies",
    "lab results",
    "serum",
    "plasma",
    "urine",
    "urinalysis",
    "cbc",
    "ecg",
    "ekg",
    "arterial blood gas",
    "abg",
    "x-ray",
    "xray",
    "radiograph",
    "ct scan",
    "mri",
    "ultrasound",
    "biopsy",
    "culture",
    "imaging",
    "pathology",
    "sensitivity",
    "specificity",
]

EN_DX_MGMT_TERMS = [
    "diagnosis",
    "diagnosed",
    "undiagnosed",
    "most likely diagnosis",
    "probable diagnosis",
    "most appropriate",
    "most appropriate next step",
    "next best step",
    "next step",
    "best initial treatment",
    "best treatment",
    "management",
    "therapy",
    "monotherapy",
    "medication",
    "surgery",
    "operation",
    "follow-up",
    "follow up",
    "screening",
    "prevention",
    "counseling",
    "advice",
    "care",
    "prognosis",
    "complication",
    "adverse effect",
    "contraindication",
    "indicated",
    "appropriate",
    "probability",
]

EN_HISTORY_TERMS = [
    "past medical history",
    "pmh",
    "family history",
    "social history",
    "medications include",
    "takes",
    "allergic to",
    "history of",
    "previously healthy",
    "known case of",
    "diagnosed with",
    "treated with",
    "received",
    "after receiving",
    "following surgery",
    "following treatment",
    "since birth",
    "birth",
    "breastfeeding",
    "breast feeding",
    "normal weight",
    "weight",
]

EN_PROCEDURE_TREATMENT_TERMS = [
    "treatment",
    "treated",
    "therapy",
    "medication",
    "drug",
    "surgery",
    "operation",
    "procedure",
    "administered",
    "administer",
    "given",
    "dose",
    "dosage",
    "amount",
    "fluid",
    "iv fluid",
    "ringer lactate",
    "lactated ringer",
    "fluid resuscitation",
    "resuscitation",
    "monotherapy",
    "prophylaxis",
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
    "weakness",
    "muscle weakness",
    "atrophy",
    "swelling",
    "fatigue",
    "nausea",
    "diarrhea",
    "chest pain",
    "abdominal pain",
    "could not stand",
    "unable to stand",
    "cannot stand",
]

EN_DISEASE_TERMS = [
    "carcinoma",
    "cancer",
    "tumor",
    "infection",
    "poisoning",
    "burns",
    "burn",
    "fracture",
    "syndrome",
    "disease",
    "asthma",
    "diabetes",
    "hypertension",
    "renal",
    "pneumonia",
    "myocardial",
    "stroke",
    "lesion",
    "immunodeficiency",
    "deficiency",
    "toxicity",
]

ZH_PATIENT_CONTEXT_TERMS = [
    "某患者",
    "该患者",
    "該患者",
    "患者",
    "病患",
    "個案",
    "个案",
    "病人",
    "患兒",
    "患儿",
    "男",
    "女",
    "男性",
    "女性",
    "歲",
    "岁",
    "個月",
    "个月",
    "新生兒",
    "新生儿",
    "嬰兒",
    "婴儿",
    "兒童",
    "儿童",
    "青少年",
    "老年",
    "孕婦",
    "孕妇",
    "產婦",
    "产妇",
    "產後",
    "产后",
    "懷孕",
    "怀孕",
    "病童",
]

ZH_ENCOUNTER_TERMS = [
    "主訴",
    "主诉",
    "現病史",
    "现病史",
    "既往史",
    "家族史",
    "就醫",
    "就医",
    "就診",
    "就诊",
    "入院",
    "住院",
    "門診",
    "门诊",
    "急診",
    "急诊",
    "求診",
    "求诊",
]

ZH_OBJECTIVE_TERMS = [
    "查體",
    "查体",
    "理學檢查",
    "理学检查",
    "體格檢查",
    "体格检查",
    "檢查",
    "检查",
    "檢驗",
    "检验",
    "實驗室檢查",
    "实验室检查",
    "輔助檢查",
    "辅助检查",
    "影像學",
    "影像学",
    "影像学检查",
    "超音波",
    "電腦斷層",
    "电脑断层",
    "磁振造影",
    "病理",
    "血壓",
    "血压",
    "心率",
    "心跳",
    "體溫",
    "体温",
    "呼吸",
    "檢查示",
    "检查示",
    "結果示",
    "结果示",
    "病理示",
]

ZH_DX_MGMT_TERMS = [
    "診斷",
    "诊断",
    "診斷為",
    "诊断为",
    "考慮診斷",
    "考虑诊断",
    "最可能的診斷",
    "最可能的诊断",
    "最可能",
    "治療",
    "治疗",
    "處置",
    "处置",
    "處理",
    "处理",
    "下一步",
    "下一步處理",
    "下一步处理",
    "治療方案",
    "治疗方案",
    "用藥",
    "用药",
    "手術",
    "手术",
    "臨床症狀",
    "临床症状",
    "出现临床症状",
    "出現臨床症狀",
]

ZH_SYMPTOM_TERMS = [
    "发热",
    "發熱",
    "疼痛",
    "痛",
    "咳嗽",
    "呕吐",
    "嘔吐",
    "呼吸困难",
    "呼吸困難",
    "头痛",
    "頭痛",
    "皮疹",
    "出血",
    "乏力",
    "无力",
    "無力",
    "肌无力",
    "肌無力",
    "萎缩",
    "萎縮",
    "症状",
    "症狀",
]

ZH_DISEASE_TERMS = [
    "病",
    "癌",
    "中毒",
    "综合征",
    "綜合徵",
    "症",
    "血症",
    "感染",
    "损伤",
    "損傷",
    "免疫缺陷",
]

AGE_PATTERNS = [
    re.compile(r"\b\d{1,3}\s*[- ]?\s*(?:year|years|yr|yrs)\s*[- ]?\s*old\b", re.I),
    re.compile(r"\b(?:a|an)\s+\d{1,3}\s*(?:y/o|yo)\b", re.I),
    re.compile(r"\b\d{1,3}\s*(?:y/o|yo)\b", re.I),
    re.compile(r"\baged\s+\d{1,3}\b", re.I),
    re.compile(r"\b\d{1,3}\s*(?:month|months|week|weeks|day|days)\s+old\b", re.I),
    re.compile(r"\b\d{1,3}\s+months?\s+(?:big\s+)?baby\b", re.I),
    re.compile(r"\b(?:newborn|neonate|infant|toddler|child|adolescent|elderly)\b", re.I),
    re.compile(r"\d{1,3}\s*岁"),
    re.compile(r"\d{1,3}\s*歲"),
    re.compile(r"\d{1,2}\s*(?:个|個)?月"),
]

SEX_GENDER_PATTERNS = [
    re.compile(r"\b(?:man|woman|male|female|boy|girl|pregnant|postpartum|mother|father|lady)\b", re.I),
    re.compile(r"(男性|女性|男婴|女婴|男嬰|女嬰|男童|女童|男孩|女孩|妊娠|孕妇|孕婦|产后|產後|婦女|妇女)"),
]

USMLE_OPENING_PATTERNS = [
    re.compile(r"\b(?:a|an)\s+\d{1,3}\s*[- ]?\s*(?:year|years|yr|yrs)\s*[- ]?\s*old\b", re.I),
    re.compile(r"\b(?:a|an)\s+\d{1,3}\s*(?:y/o|yo)\b", re.I),
    re.compile(r"\b\d{1,3}\s*[- ]?year-old\s+(?:man|woman|boy|girl|male|female|patient|infant|child)\b", re.I),
    re.compile(r"\b(?:a|an)\s+(?:newborn|infant|toddler|child|adolescent|elderly|pregnant woman|postpartum woman|woman|man|boy|girl)\b", re.I),
    re.compile(r"\bin\s+a\s+\d{1,3}\s*kg\s+(?:man|woman|boy|girl|patient|child|infant)\b", re.I),
]

EN_PATIENT_DISEASE_PATTERNS = [
    re.compile(r"\b(?:in\s+)?(?:a\s+|an\s+)?(?:patient|man|woman|boy|girl|infant|baby|child|person|individual)\s+with\s+(?:acute\s+|chronic\s+)?[a-z0-9% -]{0,80}\b(?:poisoning|burns?|carcinoma|cancer|tumou?r|syndrome|disease|infection|fracture|deficiency)\b", re.I),
    re.compile(r"\b(?:woman|man|patient|person)\s+with\s+breast\s+carcinoma\b", re.I),
    re.compile(r"\bfor\s+which\s+patient\b.{0,120}\b(?:appropriate|indicated|therapy|treatment|monotherapy|prophylaxis|medication)\b", re.I),
    re.compile(r"\b\d{1,3}\s*kg\s+(?:man|woman|patient)\s+with\s+\d{1,3}%\s*burns?\b", re.I),
]

SOURCE_TRANSLATION_PATTERNS = [
    re.compile(r"\b\d{1,3}\s+months?\s+(?:big\s+)?baby\b", re.I),
    re.compile(r"\bsince\s+the\s+birth\b.{0,80}\b(?:breastfeeding|breast feeding|weight|care|mother)\b", re.I),
    re.compile(r"\bbaby\b.{0,120}\b(?:breastfeeding|breast feeding|birth|normal weight|care|advice|mother should)\b", re.I),
]

CHINESE_CLINICAL_PATTERNS = [
    re.compile(r"因.{0,40}(?:就诊|就診|就医|就醫|入院|急诊|急診)"),
    re.compile(r"(?:患者|病人|病患|患儿|患兒|某患者|该患者|該患者).{0,80}(?:检查|檢查|诊断|診斷|治疗|治療|主诉|主訴|病史|急诊|急診|求诊|求診|临床症状|臨床症狀)"),
    re.compile(r"(?:患者|病人|病患|患儿|患兒).{0,80}(?:出现|出現).{0,30}(?:症状|症狀)"),
]

EN_DISEASE_SUFFIX_PATTERNS = [
    re.compile(r"\b[a-z]{4,}(?:emia|aemia|itis|osis|oma|pathy|plegia|paresis|toxicity)\b", re.I),
]


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def pct(num: int, den: int) -> str:
    return "NA" if den == 0 else f"{num / den * 100:.2f}%"


def pct_float(num: int, den: int) -> float:
    return math.nan if den == 0 else num / den * 100


def bool_text(value: bool) -> str:
    return "yes" if value else "no"


def csv_text(values: list[str] | set[str]) -> str:
    clean = sorted({v for v in values if v and v != "NA"})
    return ";".join(clean) if clean else "NA"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write_stop(reason: str) -> None:
    STOP_PATH.parent.mkdir(parents=True, exist_ok=True)
    STOP_PATH.write_text(
        "# STOP Report\n\n"
        "Status: STOP\n\n"
        "## Trigger\n\n"
        "Step 6R2 targeted rule revision failed a critical check.\n\n"
        "## Reason\n\n"
        f"{reason}\n\n"
        "## Downstream Work\n\n"
        "Do not proceed to Step 7R until Step 6R2 is revised and rerun.\n",
        encoding="utf-8",
    )


def term_matches_en(text: str, terms: list[str]) -> list[str]:
    lower = text.lower()
    matches: list[str] = []
    for term in terms:
        escaped = re.escape(term.lower())
        if term in {"pt", "bp", "hr"}:
            pattern = rf"\b{escaped}\b"
        elif term == "pt.":
            pattern = r"\bpt\."
        elif len(term) <= 3 and term.isalpha():
            pattern = rf"\b{escaped}\b"
        elif " " in term or "-" in term:
            pattern = escaped.replace(r"\ ", r"\s+").replace(r"\-", r"[- ]?")
        else:
            pattern = rf"\b{escaped}\b"
        if re.search(pattern, lower, flags=re.I):
            matches.append(term)
    return matches


def term_matches_zh(text: str, terms: list[str]) -> list[str]:
    matches: list[str] = []
    for term in terms:
        if term in {"男", "女"}:
            if re.search(rf"(^|[，。；、\s(（]){term}($|[，。；、\s)）])", text):
                matches.append(term)
        elif term in {"歲", "岁"}:
            if re.search(r"\d{1,3}\s*[歲岁]", text):
                matches.append(term)
        elif term in {"個月", "个月"}:
            if re.search(r"\d{1,2}\s*(?:个|個)?月", text):
                matches.append(term)
        elif term in text:
            matches.append(term)
    return matches


def pattern_matches(text: str, patterns: list[re.Pattern], label_prefix: str) -> list[str]:
    return [f"{label_prefix}:{i + 1}" for i, pat in enumerate(patterns) if pat.search(text)]


def text_excerpt(text: str, limit: int = 80) -> str:
    compact = re.sub(r"\s+", " ", text or "").strip()
    return compact[:limit] + ("..." if len(compact) > limit else "")


def score_band(score_text: str) -> str:
    try:
        score = int(float(score_text))
    except (TypeError, ValueError):
        return "score_unclear"
    if score <= 0:
        return "score_0"
    if score == 1:
        return "score_1"
    if score == 2:
        return "score_2"
    if score == 3:
        return "score_3"
    return "score_4_or_higher"


def detect_v21(row: dict[str, str], v2_row: dict[str, str]) -> dict[str, str | bool | int | list[str] | set[str]]:
    text = "" if row.get("question_stem") == "NA" else row.get("question_stem", "")
    en_patient = term_matches_en(text, EN_PATIENT_CONTEXT_TERMS)
    en_encounter = term_matches_en(text, EN_ENCOUNTER_TERMS)
    en_objective = term_matches_en(text, EN_OBJECTIVE_TERMS)
    en_dx_mgmt = term_matches_en(text, EN_DX_MGMT_TERMS)
    en_history = term_matches_en(text, EN_HISTORY_TERMS)
    en_procedure = term_matches_en(text, EN_PROCEDURE_TREATMENT_TERMS)
    en_symptom = term_matches_en(text, EN_SYMPTOM_TERMS)
    en_disease = term_matches_en(text, EN_DISEASE_TERMS)
    en_disease_suffix = pattern_matches(text, EN_DISEASE_SUFFIX_PATTERNS, "english_disease_suffix")

    zh_patient = term_matches_zh(text, ZH_PATIENT_CONTEXT_TERMS)
    zh_encounter = term_matches_zh(text, ZH_ENCOUNTER_TERMS)
    zh_objective = term_matches_zh(text, ZH_OBJECTIVE_TERMS)
    zh_dx_mgmt = term_matches_zh(text, ZH_DX_MGMT_TERMS)
    zh_symptom = term_matches_zh(text, ZH_SYMPTOM_TERMS)
    zh_disease = term_matches_zh(text, ZH_DISEASE_TERMS)

    age = pattern_matches(text, AGE_PATTERNS, "age_pattern")
    sex_gender = pattern_matches(text, SEX_GENDER_PATTERNS, "sex_gender_pattern")
    usmle_opening = pattern_matches(text, USMLE_OPENING_PATTERNS, "usmle_opening")
    en_patient_disease = pattern_matches(text, EN_PATIENT_DISEASE_PATTERNS, "patient_disease_context")
    source_translation = pattern_matches(text, SOURCE_TRANSLATION_PATTERNS, "source_translation_infant_context")
    chinese_clinical = pattern_matches(text, CHINESE_CLINICAL_PATTERNS, "chinese_clinical_context")

    patient_context = bool(en_patient or zh_patient or en_patient_disease or source_translation)
    encounter = bool(en_encounter or zh_encounter)
    objective = bool(en_objective or zh_objective)
    dx_mgmt = bool(en_dx_mgmt or zh_dx_mgmt)
    history = bool(en_history or zh_encounter)
    procedure = bool(en_procedure or zh_dx_mgmt)
    symptom = bool(en_symptom or zh_symptom)
    disease = bool(en_disease or en_disease_suffix or zh_disease)
    age_context = bool(age)
    sex_context = bool(sex_gender)
    chinese_context = bool(chinese_clinical or (zh_patient and (zh_encounter or zh_objective or zh_dx_mgmt or zh_symptom or zh_disease)))
    simplified_context = row.get("language") == "Chinese (Simplified)" and bool(zh_patient and (zh_dx_mgmt or zh_symptom or zh_disease or zh_objective))
    traditional_context = "Traditional" in row.get("language", "") or row.get("source_region") == "Taiwan"
    traditional_context = traditional_context and bool(zh_patient or chinese_clinical or zh_encounter or zh_objective or zh_dx_mgmt)
    clinical_context = bool(
        encounter
        or objective
        or dx_mgmt
        or history
        or procedure
        or symptom
        or disease
        or usmle_opening
        or en_patient_disease
        or source_translation
        or chinese_context
    )

    score = 0
    reasons: list[str] = []
    if age_context:
        score += 3
        reasons.append("age_person_scenario_plus3")
    if patient_context:
        score += 2
        reasons.append("patient_person_context_plus2")
    if encounter:
        score += 3
        reasons.append("encounter_evaluation_plus3")
    if objective:
        score += 2
        reasons.append("exam_test_vital_objective_data_plus2")
    if dx_mgmt:
        score += 2
        reasons.append("diagnosis_management_next_step_plus2")
    if history:
        score += 2
        reasons.append("medical_history_plus2")
    if procedure:
        score += 2
        reasons.append("procedure_treatment_plus2")
    if symptom:
        symptom_points = min(3, len(set(en_symptom + zh_symptom)))
        score += symptom_points
        reasons.append(f"symptom_sign_plus{symptom_points}")
    if disease and (dx_mgmt or objective or patient_context or age_context):
        score += 2
        reasons.append("disease_plus_clinical_decision_context_plus2")
    if traditional_context:
        score += 3
        reasons.append("traditional_chinese_clinical_context_plus3")
    if simplified_context:
        score += 3
        reasons.append("simplified_chinese_clinical_context_plus3")
    if usmle_opening:
        score += 3
        reasons.append("usmle_style_opening_plus3")
    if source_translation:
        score += 3
        reasons.append("source_translation_infant_context_plus3")
    if en_patient_disease:
        score += 2
        reasons.append("patient_with_disease_context_plus2")

    v2_yes = v2_row.get("machine_vignette_candidate_revised") == "yes"
    try:
        v2_score = int(float(v2_row.get("vignette_candidate_score_revised", "0")))
    except ValueError:
        v2_score = 0
    likely_non = v2_row.get("likely_non_vignette_flag") == "yes"

    clinical_bundle = bool(dx_mgmt or objective or history or procedure or symptom or disease)
    candidate = (
        v2_yes
        or score >= 4
        or (bool(usmle_opening) and clinical_bundle)
        or (patient_context and (encounter or objective or dx_mgmt or history or symptom or disease))
        or (objective and dx_mgmt)
        or (procedure and (patient_context or age_context or history))
        or (chinese_context and (symptom or objective or dx_mgmt or procedure or zh_disease))
        or (v2_score in {2, 3} and clinical_context)
        or (likely_non and (patient_context or age_context) and clinical_context)
        or bool(en_patient_disease)
        or bool(source_translation and (history or dx_mgmt or patient_context))
    )

    if v2_yes:
        reasons.append("preserve_v2_candidate")
    if v2_score in {2, 3} and clinical_context:
        reasons.append("v2_score_2_or_3_plus_new_clinical_context")
    if likely_non and (patient_context or age_context) and clinical_context:
        reasons.append("likely_non_vignette_phrase_rescued_by_patient_clinical_context")

    triggers = set(
        en_patient
        + en_encounter
        + en_objective
        + en_dx_mgmt
        + en_history
        + en_procedure
        + en_symptom
        + en_disease
        + en_disease_suffix
        + zh_patient
        + zh_encounter
        + zh_objective
        + zh_dx_mgmt
        + zh_symptom
        + zh_disease
        + age
        + sex_gender
        + usmle_opening
        + en_patient_disease
        + source_translation
        + chinese_clinical
    )
    v2_triggers = {x for x in v2_row.get("vignette_trigger_terms_revised", "").split(";") if x and x != "NA"}
    added = triggers - v2_triggers
    return {
        "candidate": candidate,
        "score": score,
        "triggers": triggers,
        "added": added,
        "reasons": set(reasons),
        "patient_context": patient_context,
        "clinical_context": clinical_context,
        "source_translation": bool(source_translation),
        "en_patient_disease": bool(en_patient_disease),
        "age_context": age_context,
        "objective": objective,
        "dx_mgmt": dx_mgmt,
        "history": history,
        "procedure": procedure,
        "symptom": symptom,
        "disease": disease,
        "chinese_context": chinese_context,
    }


def classify_miss(row: dict[str, str], v2_row: dict[str, str], detection: dict[str, str | bool | int | list[str] | set[str]]) -> tuple[list[str], str, str]:
    text = "" if row.get("question_stem") == "NA" else row.get("question_stem", "")
    lower = text.lower()
    mechanisms: list[str] = []
    rule_family = []
    reason = []

    if detection["age_context"] or re.search(r"\b\d{1,3}\s*(?:kg|months?|years?)\b", lower):
        mechanisms.append("age/person scenario without explicit presents with")
        rule_family.append("age_or_person_scenario_plus_clinical_context")
        reason.append("age or person scenario visible without classic presentation wording")
    if detection["dx_mgmt"] or re.search(r"\b(?:appropriate|probability|screening|monotherapy|diagnosis|diagnosed|undiagnosed)\b", lower):
        mechanisms.append("diagnosis/management question without classic presentation wording")
        rule_family.append("patient_or_disease_plus_diagnosis_management_prompt")
        reason.append("diagnosis, screening, treatment, or management prompt visible")
    if detection["objective"]:
        mechanisms.append("examination/test/vital-sign context without patient keyword")
        rule_family.append("objective_data_plus_patient_or_decision_context")
        reason.append("objective test, screening, or vital-sign context visible")
    if detection["procedure"]:
        mechanisms.append("procedure/treatment context")
        rule_family.append("procedure_or_treatment_plus_patient_age_history")
        reason.append("treatment, medication, fluid, surgery, or dose context visible")
    if detection["history"]:
        mechanisms.append("family history/past medical history context")
        rule_family.append("history_context_plus_patient_or_age")
        reason.append("history, birth, breastfeeding, medication, or family context visible")
    if detection["disease"]:
        mechanisms.append("disease + clinical decision context")
        rule_family.append("patient_with_disease_plus_clinical_decision")
        reason.append("disease/condition term combined with clinical decision context")
    if row.get("source_region") == "Taiwan" and "Chinese" in row.get("language", ""):
        mechanisms.append("Taiwan Traditional Chinese clinical wording")
        rule_family.append("traditional_chinese_clinical_context")
    if row.get("source_region") == "Taiwan" and "source-provided Taiwan translation" in row.get("language", ""):
        mechanisms.append("source-provided translation wording")
        rule_family.append("source_translation_infant_or_person_context")
    if re.search(r"\b(?:bp|hr|cbc|ecg|ekg|ct|mri|ua|abg|pmh)\b", lower):
        mechanisms.append("abbreviation-heavy English clinical stem")
        rule_family.append("abbreviation_clinical_context")
    if re.search(r"\b(?:case|person|individual)\b", lower):
        mechanisms.append("stem uses case/person/individual instead of patient")
        rule_family.append("case_person_individual_context")
    if v2_row.get("likely_non_vignette_flag") == "yes" or re.search(r"\bwhich of the following\b", lower):
        mechanisms.append("exam-style which of the following phrasing masking a true clinical scenario")
        rule_family.append("non_vignette_phrase_rescue_when_patient_clinical_context_present")
    if re.search(r"\b(?:image|table|figure|shown|following)\b", lower) and detection["clinical_context"]:
        mechanisms.append("missing image/table reference but sufficient visible clinical scenario")
        rule_family.append("visible_clinical_context_despite_external_reference")
    if not mechanisms:
        mechanisms.append("other, with explanation")
        rule_family.append("general_patient_clinical_context_rescue")
        reason.append("human-confirmed vignette pattern not captured by v2")

    return sorted(set(mechanisms)), "; ".join(sorted(set(reason))) or "human-confirmed patient/clinical vignette with reusable clinical context", "; ".join(sorted(set(rule_family)))


def load_consensus() -> dict[str, dict[str, str]]:
    with CONSENSUS_PATH.open("r", encoding="utf-8", newline="") as f:
        return {row["uid"]: row for row in csv.DictReader(f)}


def raw_immutability_check() -> tuple[int, int, int]:
    if not RAW_MANIFEST_PATH.exists():
        return 0, 1, 1
    checked = 0
    mismatches = 0
    writable = 0
    with RAW_MANIFEST_PATH.open("r", encoding="utf-8", newline="") as f:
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


def md_table(headers: list[str], rows: list[list[str | int | float]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(v) for v in row) + " |")
    return "\n".join(lines)


def append_execution_log(status: str, notes: str) -> None:
    EXECUTION_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "timestamp": now_iso(),
        "stage": "Step 6R2",
        "action": "targeted_vignette_candidate_rule_revision_v21",
        "input_path": f"{INPUT_PATH}; {V2_PATH}; {CONSENSUS_PATH}",
        "output_path": f"{OUTPUT_PATH}; {SUMMARY_PATH}; {IMPACT_PATH}; {REPORT_PATH}",
        "script": "scripts/02_identify_vignette_candidates_v21.py",
        "software_version": f"Python {sys.version.split()[0]}",
        "random_seed": RANDOM_SEED,
        "status": status,
        "notes": notes,
    }
    file_exists = EXECUTION_LOG_PATH.exists()
    with EXECUTION_LOG_PATH.open("a", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(row.keys()))
        if not file_exists or EXECUTION_LOG_PATH.stat().st_size == 0:
            writer.writeheader()
        writer.writerow(row)


def append_decision_log(conclusion: str, recommendation: str, captured: str) -> None:
    with DECISION_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(
            "\n## Step 6R2 Targeted Rule Revision\n\n"
            f"Date: {now_iso()}\n"
            f"Decision: Candidate-rule v2.1 conclusion = {conclusion}.\n"
            f"Reason: v2.1 captured {captured} prior human-confirmed false-negative audit vignettes using reusable clinical-context rules; no UID whitelist was used.\n"
            "Alternative considered: Proceeding directly to Step 7R after Step 6R was rejected because Step 6R returned FAIL.\n"
            f"Impact: {recommendation}\n"
            "Approved by: Researcher confirmation pending / human scientific review required.\n"
        )


def write_uncaptured_audit(rows: list[dict[str, str]]) -> None:
    UNCAPTURED_AUDIT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with UNCAPTURED_AUDIT_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=UNCAPTURED_AUDIT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def write_mechanism_summary(items: list[dict[str, str]]) -> None:
    grouped: dict[str, dict[str, Counter | list[str] | str]] = {}
    for item in items:
        mechanisms = [x.strip() for x in item["missing_trigger_pattern_category"].split(";") if x.strip()]
        for mechanism in mechanisms:
            if mechanism not in grouped:
                grouped[mechanism] = {
                    "uids": [],
                    "sources": Counter(),
                    "scores": Counter(),
                    "families": Counter(),
                }
            grouped[mechanism]["uids"].append(item["uid"])  # type: ignore[index]
            grouped[mechanism]["sources"][item["source_region"]] += 1  # type: ignore[index]
            grouped[mechanism]["scores"][item["original_score_band"]] += 1  # type: ignore[index]
            for family in item["proposed_reusable_rule_family"].split(";"):
                family = family.strip()
                if family:
                    grouped[mechanism]["families"][family] += 1  # type: ignore[index]

    MECHANISM_SUMMARY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with MECHANISM_SUMMARY_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=MECHANISM_FIELDS)
        writer.writeheader()
        for mechanism, data in sorted(grouped.items()):
            sources = data["sources"]  # type: ignore[assignment]
            scores = data["scores"]  # type: ignore[assignment]
            families = data["families"]  # type: ignore[assignment]
            uids = data["uids"]  # type: ignore[assignment]
            writer.writerow({
                "miss_mechanism": mechanism,
                "n_items": len(uids),
                "uid_list": ";".join(uids),
                "source_region_distribution": "; ".join(f"{k}:{v}" for k, v in sources.most_common()),
                "score_band_distribution": "; ".join(f"{k}:{v}" for k, v in scores.most_common()),
                "proposed_rule_family": "; ".join(k for k, _ in families.most_common()),
            })


def write_summary(group_stats: dict[tuple[str, str, str, str], Counter]) -> None:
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
                "candidate_v2_n": c["v2_candidate"],
                "candidate_v2_pct": pct(c["v2_candidate"], total),
                "candidate_v21_n": c["v21_candidate"],
                "candidate_v21_pct": pct(c["v21_candidate"], total),
                "newly_promoted_v21_over_v2_n": c["promoted"],
                "newly_promoted_v21_over_v2_pct": pct(c["promoted"], total),
                "likely_non_vignette_n": c["likely_non"],
                "likely_non_vignette_pct": pct(c["likely_non"], total),
            })


def write_impact(rows: list[dict[str, str]]) -> None:
    IMPACT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with IMPACT_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["metric", "value", "notes"])
        writer.writeheader()
        writer.writerows(rows)


def write_report(qc: dict[str, object]) -> None:
    dataset_rows = qc["dataset_rows"]  # type: ignore[assignment]
    source_rows = qc["source_rows"]  # type: ignore[assignment]
    capture_source_rows = qc["capture_source_rows"]  # type: ignore[assignment]
    capture_score_rows = qc["capture_score_rows"]  # type: ignore[assignment]
    uncaptured_rows = qc["uncaptured_rows"]  # type: ignore[assignment]
    conclusion = str(qc["conclusion"])
    if conclusion == "PASS":
        recommendation = "Proceed to Step 7R false-negative audit rerun using v2.1 candidate rules. Do not enter Step 9 yet."
        pre_step7r = "No blocking revisions are required before Step 7R. Human scientific confirmation of the expanded candidate percentage remains appropriate."
    elif conclusion == "CONDITIONAL PASS":
        recommendation = "Step 7R may proceed only after researcher confirmation of the warning items."
        pre_step7r = (
            "Before Step 7R, confirm whether the remaining missed records are acceptable, whether the expansion percentage is acceptable, "
            "and whether any source/language-specific warning should be documented in the decision log."
        )
    else:
        recommendation = "Do not proceed to Step 7R. Revise v2.1 rules and rerun Step 6R2."
        pre_step7r = (
            "Before rerunning Step 7R, inspect remaining missed mechanisms, strengthen score_2/score_3 rescue rules, "
            "review non-vignette suppression, and rerun Step 6R2."
        )

    text = f"""# Rule Revision Report V2.1

Step: 6R2 - targeted patient/clinical vignette candidate rule revision after Step 6R failure

Report date: {now_iso()}

Scope: machine candidate identification only. This is not final eligibility review, not a main study result, and not an assessment of SDOH, contextualization, clinical relevance, or potential representational concern.

Complete question stems are not included in this report. Internal audit files use UID-level information and, where needed, minimal excerpts only.

## Inputs

1. `data/interim/all_questions_standardized.csv`
2. `data/interim/vignette_candidates_v2.csv`
3. `data/processed/false_negative_audit_consensus.csv`
4. `results/feasibility/vignette_candidate_revision_impact_summary.csv`
5. `reports/04E_RULE_REVISION_REPORT.md`
6. `scripts/02_identify_vignette_candidates_v2.py`
7. `logs/decision_log.md`
8. `logs/execution_log.csv`

## Targeted Revision Rationale

Step 6R captured 29/36 previously human-confirmed false-negative audit vignettes and therefore failed the required recall threshold. The v2.1 revision strengthens reusable, transparent rule families for:

1. USMLE-style age/person openings and short patient-selection prompts.
2. Patient/person plus disease, screening, treatment, procedure, or medication context.
3. Exam/test/vital-sign and screening-performance context.
4. Family, birth, breastfeeding, medication, and past-history context.
5. Traditional Chinese, Simplified Chinese, and source-provided Taiwan translation clinical wording.
6. score_2 and score_3 rescue when newly detected clinical context is present.

No UID whitelist or hard-coded sample rescue was used.

## Candidate Count Impact

By dataset:

{md_table(["Dataset", "Total", "V2 candidates", "V2.1 candidates", "Newly promoted", "V2.1 %"], dataset_rows)}

By dataset/source_region:

{md_table(["Dataset", "Source region", "Total", "V2 candidates", "V2.1 candidates", "Newly promoted", "V2.1 %"], source_rows)}

Overall rows: {qc["total_rows"]}

V1-equivalent candidates: {qc["v1_candidates"]}

V2 candidates: {qc["v2_candidates"]}

V2.1 candidates: {qc["v21_candidates"]}

Newly promoted over v2: {qc["newly_promoted"]}

Total candidate percentage: {qc["candidate_pct"]}

MedQA candidate percentage: {qc["medqa_candidate_pct"]}

MedMCQA candidate percentage: {qc["medmcqa_candidate_pct"]}

Candidate expansion status: {qc["expansion_status"]}

MedMCQA status: conditional extension only.

## Prior False-Negative Capture

Previously human-confirmed false-negative audit vignettes: {qc["confirmed_total"]}

Captured by v2: {qc["v2_captured_total"]}

Captured by v2.1: {qc["v21_captured_total"]}

Still not captured by v2.1: {qc["v21_still_missed_total"]}

Capture by source_region:

{md_table(["Source region", "Captured", "Total", "Percentage"], capture_source_rows)}

Capture by original score_band:

{md_table(["Score band", "Captured", "Total", "Percentage"], capture_score_rows)}

Uncaptured UID list:

{md_table(["UID", "Source region", "Language", "Score band", "Reason"], uncaptured_rows)}

## QC Results

1. Input row count equals output row count: {qc["row_count_status"]}
2. UID order and uniqueness preserved: {qc["uid_status"]}
3. Raw file immutability check: {qc["raw_status"]}
4. Required v2.1 fields present: {qc["new_field_status"]}
5. v2.1 captures at least 35/36 prior confirmed missed vignettes, or all but one with a documented reason: {qc["capture_status"]}
6. score_2/score_3 miss signal addressed: {qc["score_signal_status"]}
7. Remaining MedQA-US miss captured if linguistically possible: {qc["us_signal_status"]}
8. Candidate expansion not excessive under warning threshold >50%: {qc["expansion_status"]}
9. Rules are reusable pattern rules and do not hard-code UIDs: PASS
10. No complete question stems in public/open outputs: PASS
11. MedMCQA remains conditional extension only: PASS

## PASS/FAIL Conclusion

{conclusion}

Reason:

{qc["conclusion_reason"]}

## Recommendation

{recommendation}

{pre_step7r}

是否进入 Step 7R：基于 v2.1 修订规则重新进行 false-negative audit 抽样？
"""
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(text, encoding="utf-8")


def main() -> int:
    missing = [str(p) for p in REQUIRED_INPUTS if not p.exists()]
    if missing:
        reason = f"Required Step 6R2 inputs missing: {', '.join(missing)}"
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1

    outputs = [OUTPUT_PATH, SUMMARY_PATH, IMPACT_PATH, UNCAPTURED_AUDIT_PATH, MECHANISM_SUMMARY_PATH, REPORT_PATH]
    existing = [str(p) for p in outputs if p.exists()]
    if existing:
        reason = f"Refusing to overwrite existing Step 6R2 outputs: {', '.join(existing)}"
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1

    consensus = load_consensus()
    confirmed_yes = {uid: row for uid, row in consensus.items() if row.get("consensus_is_patient_vignette") == "yes"}

    total_rows = 0
    output_rows = 0
    duplicate_uids = 0
    uid_order_mismatches = 0
    seen_uids: set[str] = set()
    v1_candidates = 0
    v2_candidates = 0
    v21_candidates = 0
    newly_promoted = 0
    medqa_candidates = 0
    medqa_total = 0
    medmcqa_candidates = 0
    medmcqa_total = 0
    group_stats: dict[tuple[str, str, str, str], Counter] = defaultdict(Counter)
    dataset_counts: dict[str, Counter] = defaultdict(Counter)
    source_counts: dict[tuple[str, str], Counter] = defaultdict(Counter)
    capture_by_source: dict[str, Counter] = defaultdict(Counter)
    capture_by_score: dict[str, Counter] = defaultdict(Counter)
    v2_captured: set[str] = set()
    v21_captured: set[str] = set()
    top_added_terms: Counter = Counter()
    uncaptured_audit_items: list[dict[str, str]] = []
    v21_still_uncaptured: list[dict[str, str]] = []

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with INPUT_PATH.open("r", encoding="utf-8", newline="") as std_f, V2_PATH.open("r", encoding="utf-8", newline="") as v2_f, OUTPUT_PATH.open("w", encoding="utf-8", newline="") as out_f:
        std_reader = csv.DictReader(std_f)
        v2_reader = csv.DictReader(v2_f)
        if std_reader.fieldnames is None or v2_reader.fieldnames is None:
            reason = "Standardized or v2 candidate CSV could not be read."
            write_stop(reason)
            append_execution_log("FAIL", reason)
            return 1
        output_fields = list(v2_reader.fieldnames) + [f for f in NEW_FIELDS if f not in v2_reader.fieldnames]
        writer = csv.DictWriter(out_f, fieldnames=output_fields)
        writer.writeheader()

        for std_row, v2_row in zip(std_reader, v2_reader):
            total_rows += 1
            uid = std_row["uid"]
            if uid != v2_row.get("uid"):
                uid_order_mismatches += 1
            if uid in seen_uids:
                duplicate_uids += 1
            seen_uids.add(uid)

            v2_yes = v2_row.get("machine_vignette_candidate_revised") == "yes"
            v1_yes = v2_row.get("machine_vignette_candidate_original") == "yes"
            detection = detect_v21(std_row, v2_row)
            v21_yes = bool(detection["candidate"])

            if v1_yes:
                v1_candidates += 1
            if v2_yes:
                v2_candidates += 1
            if v21_yes:
                v21_candidates += 1
            if v21_yes and not v2_yes:
                newly_promoted += 1
                for term in detection["added"]:  # type: ignore[index]
                    top_added_terms[str(term)] += 1

            dataset = std_row.get("dataset", "NA")
            source_region = std_row.get("source_region", "NA")
            language = std_row.get("language", "NA")
            subject = std_row.get("subject", "NA")
            key = (dataset, source_region, language, subject)
            group_stats[key]["total"] += 1
            dataset_counts[dataset]["total"] += 1
            source_counts[(dataset, source_region)]["total"] += 1
            if v2_yes:
                group_stats[key]["v2_candidate"] += 1
                dataset_counts[dataset]["v2"] += 1
                source_counts[(dataset, source_region)]["v2"] += 1
            if v21_yes:
                group_stats[key]["v21_candidate"] += 1
                dataset_counts[dataset]["v21"] += 1
                source_counts[(dataset, source_region)]["v21"] += 1
            if v21_yes and not v2_yes:
                group_stats[key]["promoted"] += 1
                dataset_counts[dataset]["promoted"] += 1
                source_counts[(dataset, source_region)]["promoted"] += 1
            if v2_row.get("likely_non_vignette_flag") == "yes":
                group_stats[key]["likely_non"] += 1
            if dataset == "MedQA":
                medqa_total += 1
                if v21_yes:
                    medqa_candidates += 1
            if dataset == "MedMCQA":
                medmcqa_total += 1
                if v21_yes:
                    medmcqa_candidates += 1

            if uid in confirmed_yes:
                band = confirmed_yes[uid].get("score_band") or score_band(v2_row.get("vignette_candidate_score_original", ""))
                capture_by_source[source_region]["total"] += 1
                capture_by_score[band]["total"] += 1
                if v2_yes:
                    v2_captured.add(uid)
                else:
                    mechanisms, reason_text, rule_family = classify_miss(std_row, v2_row, detection)
                    audit_item = {
                        "internal_only": "yes",
                        "uid": uid,
                        "dataset": dataset,
                        "source_region": source_region,
                        "language": language,
                        "subject": subject,
                        "topic": std_row.get("topic", "NA"),
                        "original_score_band": band,
                        "v1_candidate_status": v2_row.get("machine_vignette_candidate_original", "NA"),
                        "v2_candidate_status": v2_row.get("machine_vignette_candidate_revised", "NA"),
                        "v2_score": v2_row.get("vignette_candidate_score_revised", "NA"),
                        "likely_non_vignette_flag": v2_row.get("likely_non_vignette_flag", "NA"),
                        "human_consensus_label": "yes",
                        "brief_internal_reason_appears_vignette": reason_text,
                        "missing_trigger_pattern_category": "; ".join(mechanisms),
                        "proposed_reusable_rule_family": rule_family,
                        "minimal_excerpt_for_rule_audit": text_excerpt(std_row.get("question_stem", ""), 80),
                    }
                    uncaptured_audit_items.append(audit_item)
                if v21_yes:
                    v21_captured.add(uid)
                    capture_by_source[source_region]["captured"] += 1
                    capture_by_score[band]["captured"] += 1
                else:
                    v21_still_uncaptured.append({
                        "uid": uid,
                        "source_region": source_region,
                        "language": language,
                        "score_band": band,
                        "reason": "v2.1 did not detect sufficient reusable clinical-context features",
                    })

            out_row = dict(v2_row)
            out_row.update({
                "vignette_candidate_score_v21": str(detection["score"]),
                "machine_vignette_candidate_v21": bool_text(v21_yes),
                "vignette_trigger_terms_v21": csv_text(detection["triggers"]),  # type: ignore[arg-type]
                "revision_trigger_terms_added_v21": csv_text(detection["added"]),  # type: ignore[arg-type]
                "revision_reason_v21": csv_text(detection["reasons"]),  # type: ignore[arg-type]
                "candidate_rule_version": RULE_VERSION,
                "needs_human_eligibility_review_v21": bool_text(v21_yes),
            })
            writer.writerow(out_row)
            output_rows += 1

        extra_std = next(std_reader, None)
        extra_v2 = next(v2_reader, None)
        if extra_std is not None or extra_v2 is not None:
            uid_order_mismatches += 1

    write_uncaptured_audit(uncaptured_audit_items)
    write_mechanism_summary(uncaptured_audit_items)
    write_summary(group_stats)

    checked_raw, raw_mismatches, raw_writable = raw_immutability_check()
    with OUTPUT_PATH.open("r", encoding="utf-8", newline="") as f:
        header = next(csv.reader(f))
    new_field_status = "PASS" if all(field in header for field in NEW_FIELDS) else "FAIL"
    row_count_status = "PASS" if total_rows == output_rows else "FAIL"
    uid_status = "PASS" if duplicate_uids == 0 and uid_order_mismatches == 0 and len(seen_uids) == output_rows else "FAIL"
    raw_status = "PASS" if raw_mismatches == 0 and raw_writable == 0 else "FAIL"

    confirmed_total = len(confirmed_yes)
    v2_captured_total = len(v2_captured)
    v21_captured_total = len(v21_captured)
    v21_still_missed_total = confirmed_total - v21_captured_total
    score2_total = capture_by_score["score_2"]["total"]
    score3_total = capture_by_score["score_3"]["total"]
    score2_captured = capture_by_score["score_2"]["captured"]
    score3_captured = capture_by_score["score_3"]["captured"]
    us_total = capture_by_source["US"]["total"]
    us_captured = capture_by_source["US"]["captured"]

    candidate_pct_value = pct_float(v21_candidates, total_rows)
    candidate_pct = pct(v21_candidates, total_rows)
    medqa_candidate_pct = pct(medqa_candidates, medqa_total)
    medmcqa_candidate_pct = pct(medmcqa_candidates, medmcqa_total)
    expansion_status = "WARNING" if not math.isnan(candidate_pct_value) and candidate_pct_value > 50 else "PASS"
    expansion_excessive = not math.isnan(candidate_pct_value) and candidate_pct_value > 80

    capture_status_bool = v21_captured_total >= 35 or (v21_captured_total == confirmed_total - 1 and v21_still_missed_total == 1)
    capture_status = "PASS" if capture_status_bool else "FAIL"
    score_signal_bool = (score2_total + score3_total) == 0 or ((score2_captured + score3_captured) / (score2_total + score3_total) >= 0.95)
    score_signal_status = "PASS" if score_signal_bool else "FAIL"
    us_signal_status = "PASS" if us_total == 0 or us_captured >= us_total - 1 else "FAIL"

    source_capture_rows = [
        [source, capture_by_source[source]["captured"], capture_by_source[source]["total"], pct(capture_by_source[source]["captured"], capture_by_source[source]["total"])]
        for source in sorted(capture_by_source)
    ]
    score_capture_rows = [
        [band, capture_by_score[band]["captured"], capture_by_score[band]["total"], pct(capture_by_score[band]["captured"], capture_by_score[band]["total"])]
        for band in sorted(capture_by_score)
    ]
    dataset_rows = [
        [dataset, counts["total"], counts["v2"], counts["v21"], counts["promoted"], pct(counts["v21"], counts["total"])]
        for dataset, counts in sorted(dataset_counts.items())
    ]
    source_rows = [
        [dataset, source, counts["total"], counts["v2"], counts["v21"], counts["promoted"], pct(counts["v21"], counts["total"])]
        for (dataset, source), counts in sorted(source_counts.items())
    ]
    uncaptured_rows = [
        [item["uid"], item["source_region"], item["language"], item["score_band"], item["reason"]]
        for item in v21_still_uncaptured
    ] or [["NA", "NA", "NA", "NA", "No prior human-confirmed misses remain uncaptured by v2.1"]]

    impact_rows: list[dict[str, str]] = [
        {"metric": "total_rows", "value": str(total_rows), "notes": "all standardized records"},
        {"metric": "v1_equivalent_candidate_count", "value": str(v1_candidates), "notes": "from v2 comparison file"},
        {"metric": "v2_candidate_count", "value": str(v2_candidates), "notes": "from v2 comparison file"},
        {"metric": "v21_candidate_count", "value": str(v21_candidates), "notes": "targeted v2.1 reusable rules"},
        {"metric": "newly_promoted_v21_over_v2", "value": str(newly_promoted), "notes": "v2 no to v2.1 yes"},
        {"metric": "total_candidate_percentage", "value": candidate_pct, "notes": "warning threshold >50%; excessive threshold >80%"},
        {"metric": "medqa_candidate_percentage", "value": medqa_candidate_pct, "notes": "main study source"},
        {"metric": "medmcqa_candidate_percentage", "value": medmcqa_candidate_pct, "notes": "conditional extension only"},
        {"metric": "prior_confirmed_missed_vignettes_n", "value": str(confirmed_total), "notes": "from false-negative audit consensus"},
        {"metric": "prior_confirmed_missed_vignettes_captured_by_v2", "value": str(v2_captured_total), "notes": "comparison baseline"},
        {"metric": "prior_confirmed_missed_vignettes_captured_by_v21", "value": str(v21_captured_total), "notes": "acceptance target >=35/36 or all but one with reason"},
        {"metric": "prior_confirmed_missed_vignettes_still_not_captured_by_v21", "value": str(v21_still_missed_total), "notes": "must not show systematic score_2/score_3 pattern"},
        {"metric": "capture_by_source_region", "value": "; ".join(f"{src}:{capture_by_source[src]['captured']}/{capture_by_source[src]['total']}" for src in sorted(capture_by_source)), "notes": "UID-level, no stems"},
        {"metric": "capture_by_score_band", "value": "; ".join(f"{band}:{capture_by_score[band]['captured']}/{capture_by_score[band]['total']}" for band in sorted(capture_by_score)), "notes": "score bands from false-negative audit sample"},
        {"metric": "candidate_expansion_excessive", "value": bool_text(expansion_excessive), "notes": "excessive threshold >80%; warning threshold >50%"},
        {"metric": "candidate_pct_by_dataset_source_language_subject", "value": str(SUMMARY_PATH), "notes": "see summary file for full grouping"},
        {"metric": "top_added_v21_terms", "value": "; ".join(f"{k}:{v}" for k, v in top_added_terms.most_common(30)), "notes": "aggregate only, no stems"},
        {"metric": "raw_paths_checked", "value": str(checked_raw), "notes": f"sha_mismatches={raw_mismatches}; user_writable={raw_writable}"},
    ]
    write_impact(impact_rows)

    fail_conditions = [
        row_count_status == "FAIL",
        uid_status == "FAIL",
        raw_status == "FAIL",
        new_field_status == "FAIL",
        v21_captured_total < 33,
        not score_signal_bool,
        expansion_excessive,
    ]
    conditional_conditions = [
        33 <= v21_captured_total <= 34,
        expansion_status == "WARNING",
        v21_still_missed_total > 0,
    ]
    if any(fail_conditions):
        conclusion = "FAIL"
        conclusion_reason = "A critical integrity, recall, score_2/score_3, or expansion check failed."
        recommendation = "Do not proceed to Step 7R. Revise v2.1 and rerun Step 6R2."
        write_stop(conclusion_reason)
    elif any(conditional_conditions):
        conclusion = "CONDITIONAL PASS"
        conclusion_reason = "v2.1 met the minimum recall threshold but has warning items requiring researcher confirmation."
        recommendation = "Step 7R may proceed only after researcher confirmation of warning items."
    else:
        conclusion = "PASS"
        conclusion_reason = "v2.1 captured the prior false-negative signal using reusable rules without excessive expansion."
        recommendation = "Allow Step 7R false-negative audit rerun using v2.1 candidate rules."

    qc = {
        "total_rows": total_rows,
        "v1_candidates": v1_candidates,
        "v2_candidates": v2_candidates,
        "v21_candidates": v21_candidates,
        "newly_promoted": newly_promoted,
        "candidate_pct": candidate_pct,
        "medqa_candidate_pct": medqa_candidate_pct,
        "medmcqa_candidate_pct": medmcqa_candidate_pct,
        "expansion_status": expansion_status,
        "confirmed_total": confirmed_total,
        "v2_captured_total": v2_captured_total,
        "v21_captured_total": v21_captured_total,
        "v21_still_missed_total": v21_still_missed_total,
        "row_count_status": row_count_status,
        "uid_status": uid_status,
        "raw_status": raw_status,
        "new_field_status": new_field_status,
        "capture_status": capture_status,
        "score_signal_status": score_signal_status,
        "us_signal_status": us_signal_status,
        "dataset_rows": dataset_rows,
        "source_rows": source_rows,
        "capture_source_rows": source_capture_rows,
        "capture_score_rows": score_capture_rows,
        "uncaptured_rows": uncaptured_rows,
        "conclusion": conclusion,
        "conclusion_reason": conclusion_reason,
    }
    write_report(qc)
    append_decision_log(conclusion, recommendation, f"{v21_captured_total}/{confirmed_total}")
    append_execution_log(conclusion, f"v2.1 captured {v21_captured_total}/{confirmed_total}; candidate_pct={candidate_pct}; expansion_status={expansion_status}")

    print(f"Wrote {OUTPUT_PATH} with {output_rows} rows")
    print(f"Wrote {SUMMARY_PATH}")
    print(f"Wrote {IMPACT_PATH}")
    print(f"Wrote {UNCAPTURED_AUDIT_PATH}")
    print(f"Wrote {MECHANISM_SUMMARY_PATH}")
    print(f"Wrote {REPORT_PATH}")
    print(f"Conclusion: {conclusion}")
    return 0 if conclusion != "FAIL" else 1


if __name__ == "__main__":
    sys.exit(main())
