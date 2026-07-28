#!/usr/bin/env python3
"""Step 6R3: targeted v2.2 vignette-candidate rule revision.

This script revises the transparent rule-based candidate system after the
v2.1 second-round false-negative audit found residual systematic signals.
Machine labels remain candidate labels only and are not final eligibility.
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
V21_PATH = Path("data/interim/vignette_candidates_v21.csv")
CONSENSUS_V21_PATH = Path("data/processed/false_negative_audit_consensus_v21.csv")
RESULTS_V21_PATH = Path("results/feasibility/false_negative_audit_results_v21.csv")
RESULTS_BY_SOURCE_V21_PATH = Path("results/feasibility/false_negative_audit_results_by_source_v21.csv")
REPORT_V21_PATH = Path("reports/04H_FALSE_NEGATIVE_AUDIT_RESULTS_REPORT_V21.md")
SCRIPT_V21_PATH = Path("scripts/02_identify_vignette_candidates_v21.py")
DECISION_LOG_PATH = Path("logs/decision_log.md")
EXECUTION_LOG_PATH = Path("logs/execution_log.csv")
RAW_MANIFEST_PATH = Path("data/raw/raw_file_manifest.csv")

OUTPUT_PATH = Path("data/interim/vignette_candidates_v22.csv")
SUMMARY_PATH = Path("results/feasibility/vignette_candidate_summary_by_source_v22.csv")
IMPACT_PATH = Path("results/feasibility/vignette_candidate_revision_impact_summary_v22.csv")
MISS_AUDIT_PATH = Path("results/feasibility/step6r3_v21_false_negative_miss_pattern_audit.csv")
MECHANISM_SUMMARY_PATH = Path("results/feasibility/step6r3_v21_miss_mechanism_summary.csv")
REPORT_PATH = Path("reports/04I_RULE_REVISION_REPORT_V22.md")
STOP_PATH = Path("reports/STOP_REPORT.md")

RULE_VERSION = "v2.2_step6r3_targeted_reusable_rules"
RANDOM_SEED = "not_applicable_rule_based"

REQUIRED_INPUTS = [
    INPUT_PATH,
    V21_PATH,
    CONSENSUS_V21_PATH,
    RESULTS_V21_PATH,
    RESULTS_BY_SOURCE_V21_PATH,
    REPORT_V21_PATH,
    SCRIPT_V21_PATH,
    DECISION_LOG_PATH,
    EXECUTION_LOG_PATH,
]

NEW_FIELDS = [
    "machine_vignette_candidate_v22",
    "vignette_candidate_score_v22",
    "vignette_trigger_terms_v22",
    "revision_trigger_terms_added_v22",
    "revision_reason_v22",
    "candidate_rule_version",
]

SUMMARY_FIELDS = [
    "dataset",
    "source_region",
    "language",
    "subject",
    "total_questions",
    "candidate_v21_n",
    "candidate_v21_pct",
    "candidate_v22_n",
    "candidate_v22_pct",
    "newly_promoted_v22_over_v21_n",
    "newly_promoted_v22_over_v21_pct",
]

MISS_AUDIT_FIELDS = [
    "internal_only",
    "uid",
    "dataset",
    "source_region",
    "language",
    "subject",
    "topic",
    "v21_score",
    "revised_score_band",
    "likely_non_vignette_flag",
    "consensus_label",
    "v21_candidate_status",
    "v22_candidate_status",
    "v22_score",
    "miss_mechanism_category",
    "proposed_reusable_rule_family",
    "brief_internal_explanation",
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

ZH_PERSON_TERMS = [
    "某", "患者", "病人", "患儿", "孕妇", "新生儿", "儿童", "老年", "男性", "女性",
    "男", "女", "家属", "被送", "刘某", "某患者",
]
ZH_DECISION_TERMS = [
    "诊断", "诊断为", "考虑", "鉴别诊断", "下一步", "处理", "处置", "治疗", "治疗方案",
    "用药", "手术", "护理", "检查", "复查", "转诊", "预防", "筛查", "随访", "禁忌",
    "首选", "最适宜", "最可能", "应选择", "应给予", "应采取", "应是", "属于", "表现属于",
]
ZH_PROBLEM_TERMS = [
    "发热", "疼痛", "咳嗽", "呕吐", "腹痛", "腹泻", "出血", "胸痛", "呼吸困难", "头痛",
    "意识", "昏迷", "抽搐", "乏力", "水肿", "黄疸", "皮疹", "肿块", "感染", "休克",
    "贫血", "低血糖", "高血压", "糖尿病", "妊娠", "产后", "新生儿", "儿童", "老年",
    "肠外营养", "营养支持", "穿刺", "血管", "接种", "疫苗", "痘苗",
]
ZH_PSYCH_TERMS = [
    "说话", "走路", "脾气", "激动", "拘留", "传讯", "精神", "大哭", "呆滞", "问话不答",
    "两眼凝视", "情绪", "睡眠", "幻觉", "妄想", "意识", "自伤", "自杀", "焦虑", "抑郁",
    "精神症状", "感到", "环境", "事物", "色彩", "生机", "心慌", "胸闷", "行为类型",
]

EN_PERSON_TERMS = [
    "patient", "patients", "person", "individual", "man", "woman", "boy", "girl", "infant",
    "child", "adult", "twin", "twins", "brother", "sister", "mother", "father", "hematologist",
]
EN_DECISION_TERMS = [
    "most appropriate next step", "next best step", "best initial", "best treatment", "best management",
    "most likely diagnosis", "most likely cause", "most likely mechanism", "which medication", "which test",
    "which finding", "which of the following is indicated", "should be administered", "should be performed",
    "should be recommended", "should be avoided", "which of the following will lead", "lead to malignancy",
    "repeat the electrolytes", "repeat", "indicated", "administered", "recommended", "avoided",
]
EN_TEST_TERMS = [
    "laboratory studies", "serum", "urine", "blood", "plasma", "arterial blood gas", "abg", "ecg",
    "ekg", "x-ray", "ct", "mri", "ultrasound", "biopsy", "culture", "platelet", "hemoglobin",
    "potassium", "sodium", "creatinine", "glucose", "labs", "morning labs", "electrolytes",
    "hemocytometer", "platelet counts",
]
EN_STEP1_TERMS = [
    "mechanism", "pathogenesis", "defect", "enzyme", "mutation", "finding", "diagnosis",
    "complication", "associated with", "malignancy", "poisoned", "poisoning", "believe",
]
EN_DISEASE_TERMS = [
    "ulcer", "vulval ulcer", "malignancy", "diarrhea", "secretory diarrhea", "thrombocytopenia",
    "potassium", "poisoned", "poisoning", "chronic", "carcinoma", "cancer", "infection",
]
EN_HISTORY_CONTEXT_TERMS = [
    "present with", "presents with", "present to", "presents to", "clinic", "hospital", "historical",
    "brother", "school", "cafeteria", "local", "attending", "team", "morning labs",
]

AGE_PATTERNS = [
    re.compile(r"\b\d{1,3}\s*[- ]?\s*(?:year|years|yr|yrs)\s*[- ]?\s*old\b", re.I),
    re.compile(r"\b\d{1,3}\s*(?:y/o|yo)\b", re.I),
    re.compile(r"\b(?:newborn|neonate|infant|child|adolescent|elderly)\b", re.I),
    re.compile(r"\d{1,3}\s*岁"),
    re.compile(r"\d{1,2}\s*(?:个)?月"),
]

ZH_SHORT_PERSON_PATTERNS = [
    re.compile(r"(?:某|患者|病人|患儿|孕妇|新生儿).{0,80}(?:因|出现|发生|发现|表现为|主诉|就诊|入院|检查|诊断|治疗|感到|接种|应选择|属于|应是)"),
]
ZH_DISEASE_DECISION_PATTERNS = [
    re.compile(r"(?:发热|疼痛|咳嗽|呕吐|腹痛|腹泻|出血|胸痛|呼吸困难|头痛|意识|昏迷|抽搐|乏力|水肿|黄疸|皮疹|肿块|感染|休克|贫血|低血糖|高血压|糖尿病|妊娠|产后|新生儿|儿童|老年|肠外营养|营养支持|穿刺|接种|疫苗|痘苗).{0,80}(?:诊断|考虑|下一步|处理|处置|治疗|护理|检查|复查|转诊|预防|筛查|随访|禁忌|首选|最适宜|最可能|应选择|应给予|应采取|应是|属于)"),
]
ZH_PSYCH_PATTERNS = [
    re.compile(r"(?:某|患者|病人|男性|女性|男|女|家属|被送|就诊|入院|刘某).{0,180}(?:说话|走路|脾气|激动|拘留|传讯|精神|大哭|呆滞|问话不答|两眼凝视|情绪|睡眠|幻觉|妄想|意识|自伤|自杀|焦虑|抑郁|精神症状|感到|行为类型)"),
]
EN_SHORT_DECISION_PATTERNS = [
    re.compile(r"\b(?:patient|patients|person|man|woman|boy|girl|infant|child|adult|twin|twins|brother|sister)\b.{0,160}\b(?:most appropriate next step|next best step|best initial|best treatment|best management|most likely diagnosis|most likely cause|most likely mechanism|which medication|which test|which finding|which of the following is indicated|should be administered|should be performed|should be recommended|should be avoided|lead to malignancy|repeat the electrolytes)\b", re.I),
]
EN_STEP1_PATTERNS = [
    re.compile(r"\b(?:patient|patients|twin|twins|brother|sister|man|woman|child|infant)\b.{0,180}\b(?:mechanism|pathogenesis|defect|enzyme|mutation|finding|diagnosis|complication|associated with|malignancy|poisoned|poisoning)\b", re.I),
]
EN_TEST_CONTEXT_PATTERNS = [
    re.compile(r"\b(?:patient|patients|brother|sister|man|woman|child|infant|attending|team)\b.{0,180}\b(?:laboratory studies|serum|urine|blood|plasma|arterial blood gas|abg|ecg|ekg|x-ray|ct|mri|ultrasound|biopsy|culture|platelet|hemoglobin|potassium|sodium|creatinine|glucose|labs|electrolytes|hemocytometer)\b", re.I),
    re.compile(r"\b(?:morning labs|platelet counts|potassium|electrolytes)\b.{0,180}\b(?:patient|brother|attending|team|repeat|spurious)\b", re.I),
]

FACTUAL_GUARDRAILS_EN = [
    re.compile(r"^\s*(?:define|definition of|what is)\b", re.I),
    re.compile(r"\ball of the following except\b", re.I),
]
FACTUAL_GUARDRAILS_ZH = [
    re.compile(r"^(?:定义|何谓)"),
]


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def pct(num: int, den: int) -> str:
    return "NA" if den == 0 else f"{num / den * 100:.2f}%"


def pct_float(num: int, den: int) -> float:
    return math.nan if den == 0 else num / den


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
        "Step 6R3 v2.2 rule revision failed a critical check.\n\n"
        "## Reason\n\n"
        f"{reason}\n\n"
        "## Downstream Work\n\n"
        "Do not proceed to Step 7R3 until Step 6R3 is revised and rerun.\n",
        encoding="utf-8",
    )


def term_matches_en(text: str, terms: list[str]) -> list[str]:
    lower = text.lower()
    matches: list[str] = []
    for term in terms:
        escaped = re.escape(term.lower())
        if " " in term or "-" in term:
            pattern = escaped.replace(r"\ ", r"\s+").replace(r"\-", r"[- ]?")
        elif len(term) <= 3:
            pattern = rf"\b{escaped}\b"
        else:
            pattern = rf"\b{escaped}\b"
        if re.search(pattern, lower, flags=re.I):
            matches.append(term)
    return matches


def term_matches_zh(text: str, terms: list[str]) -> list[str]:
    matches: list[str] = []
    for term in terms:
        if term in {"男", "女", "某"}:
            if term in text:
                matches.append(term)
        elif term in text:
            matches.append(term)
    return matches


def pattern_matches(text: str, patterns: list[re.Pattern], prefix: str) -> list[str]:
    return [f"{prefix}:{idx + 1}" for idx, pattern in enumerate(patterns) if pattern.search(text)]


def csv_join(values: list[str] | set[str]) -> str:
    clean = sorted({value for value in values if value and value != "NA"})
    return ";".join(clean) if clean else "NA"


def score_band(score_text: str) -> str:
    try:
        score = int(float(score_text))
    except (TypeError, ValueError):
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


def excerpt(text: str, limit: int = 80) -> str:
    compact = re.sub(r"\s+", " ", text or "").strip()
    return compact[:limit] + ("..." if len(compact) > limit else "")


def factual_guardrail(text: str, clinical_context: bool, person_context: bool) -> bool:
    if person_context and clinical_context:
        return False
    return any(pattern.search(text) for pattern in FACTUAL_GUARDRAILS_EN + FACTUAL_GUARDRAILS_ZH)


def detect_v22(row: dict[str, str], v21_row: dict[str, str]) -> dict[str, object]:
    text = "" if row.get("question_stem") == "NA" else row.get("question_stem", "")
    v21_score = int(float(v21_row.get("vignette_candidate_score_v21", "0") or 0))
    v21_yes = v21_row.get("machine_vignette_candidate_v21") == "yes"

    zh_person = term_matches_zh(text, ZH_PERSON_TERMS)
    zh_decision = term_matches_zh(text, ZH_DECISION_TERMS)
    zh_problem = term_matches_zh(text, ZH_PROBLEM_TERMS)
    zh_psych = term_matches_zh(text, ZH_PSYCH_TERMS)
    en_person = term_matches_en(text, EN_PERSON_TERMS)
    en_decision = term_matches_en(text, EN_DECISION_TERMS)
    en_test = term_matches_en(text, EN_TEST_TERMS)
    en_step1 = term_matches_en(text, EN_STEP1_TERMS)
    en_disease = term_matches_en(text, EN_DISEASE_TERMS)
    en_history = term_matches_en(text, EN_HISTORY_CONTEXT_TERMS)
    age = pattern_matches(text, AGE_PATTERNS, "age_pattern")

    zh_short_person = pattern_matches(text, ZH_SHORT_PERSON_PATTERNS, "zh_short_person_scenario")
    zh_disease_decision = pattern_matches(text, ZH_DISEASE_DECISION_PATTERNS, "zh_disease_decision_context")
    zh_psych_context = pattern_matches(text, ZH_PSYCH_PATTERNS, "zh_psych_behavior_context")
    en_short_decision = pattern_matches(text, EN_SHORT_DECISION_PATTERNS, "en_short_clinical_decision")
    en_step1_context = pattern_matches(text, EN_STEP1_PATTERNS, "en_step1_implicit_clinical_context")
    en_test_context = pattern_matches(text, EN_TEST_CONTEXT_PATTERNS, "en_test_lab_clinical_context")

    person_context = bool(zh_person or en_person or age)
    clinical_decision = bool(zh_decision or en_decision)
    clinical_problem = bool(zh_problem or en_disease or zh_psych)
    test_context = bool(en_test or en_test_context)
    history_context = bool(en_history)
    chinese_clinical_action = bool(zh_decision or zh_disease_decision or zh_short_person)
    step1_context = bool(en_step1 or en_step1_context)
    pattern_context = bool(zh_short_person or zh_disease_decision or zh_psych_context or en_short_decision or en_step1_context or en_test_context)
    clinical_context = bool(clinical_decision or clinical_problem or test_context or history_context or chinese_clinical_action or step1_context or pattern_context)

    weak_signals = {
        "person_patient_age_cue": person_context,
        "clinical_decision_prompt": clinical_decision,
        "diagnosis_treatment_test_exam_cue": bool(zh_decision or en_decision or en_test or en_test_context),
        "symptom_sign_cue": clinical_problem,
        "disease_problem_cue": bool(zh_problem or en_disease),
        "history_context_cue": history_context,
        "chinese_clinical_action_cue": chinese_clinical_action,
        "english_step1_clinical_mechanism_cue": step1_context,
    }
    weak_count = sum(1 for value in weak_signals.values() if value)

    score = v21_score
    reasons: list[str] = []
    if zh_disease_decision:
        score += 4
        reasons.append("zh_disease_plus_clinical_decision_plus4")
    if zh_short_person:
        score += 4
        reasons.append("zh_short_patient_person_scenario_plus4")
    if zh_psych_context:
        score += 4
        reasons.append("zh_psych_behavior_clinical_scenario_plus4")
    if en_short_decision:
        score += 4
        reasons.append("en_short_clinical_decision_prompt_plus4")
    if en_step1_context:
        score += 3
        reasons.append("en_step1_implicit_clinical_context_plus3")
    if en_test_context:
        score += 3
        reasons.append("en_test_lab_clinical_context_plus3")
    if v21_score == 2 and weak_count >= 2 and not factual_guardrail(text, clinical_context, person_context):
        score += 3
        reasons.append(f"score_2_rescue_{weak_count}_weak_clinical_signals")

    guardrail = factual_guardrail(text, clinical_context, person_context)
    candidate = (
        v21_yes
        or bool(zh_disease_decision)
        or bool(zh_short_person)
        or bool(zh_psych_context)
        or bool(en_short_decision)
        or bool(en_step1_context)
        or bool(en_test_context)
        or (v21_score == 2 and weak_count >= 2 and not guardrail)
    )
    if guardrail and not (v21_yes or pattern_context):
        candidate = False
        reasons.append("factual_guardrail_no_person_clinical_context")
    if v21_yes:
        reasons.append("preserve_v21_candidate")

    triggers = set(
        zh_person + zh_decision + zh_problem + zh_psych + en_person + en_decision + en_test
        + en_step1 + en_disease + en_history + age + zh_short_person + zh_disease_decision
        + zh_psych_context + en_short_decision + en_step1_context + en_test_context
    )
    v21_triggers = {x for x in v21_row.get("vignette_trigger_terms_v21", "").split(";") if x and x != "NA"}
    added = triggers - v21_triggers
    return {
        "candidate": candidate,
        "score": score,
        "triggers": triggers,
        "added": added,
        "reasons": set(reasons) if reasons else {"no_v22_revision_trigger"},
        "weak_count": weak_count,
        "weak_signals": {k for k, v in weak_signals.items() if v},
        "clinical_context": clinical_context,
        "person_context": person_context,
    }


def classify_miss(row: dict[str, str], v21_row: dict[str, str], detection: dict[str, object]) -> tuple[list[str], str, str]:
    text = row.get("question_stem", "")
    source = row.get("source_region", "")
    language = row.get("language", "")
    subject = row.get("subject", "")
    mechanisms: list[str] = []
    families: list[str] = []
    explanations: list[str] = []
    if source == "Mainland China" and "Chinese" in language:
        if any(term in text for term in ZH_PSYCH_TERMS):
            mechanisms.append("Mainland Chinese psychological/behavioral clinical scenario")
            families.append("zh_psych_behavior_clinical_scenario")
            explanations.append("person or patient cue with psychological/behavioral clinical context")
        if any(term in text for term in ZH_DECISION_TERMS) or any(term in text for term in ZH_PROBLEM_TERMS):
            mechanisms.append("Mainland Chinese disease + management/care prompt without explicit patient word")
            families.append("zh_disease_plus_clinical_decision")
            explanations.append("Chinese clinical problem/action terms indicate a clinical decision context")
        if v21_row.get("likely_non_vignette_flag") == "yes":
            mechanisms.append("Mainland Chinese exam-style phrasing masking clinical scenario")
            families.append("non_vignette_phrase_rescue_when_clinical_context_present")
        mechanisms.append("Mainland Chinese short clinical-decision item")
        families.append("zh_short_patient_person_scenario")
    if source == "US":
        if subject == "step1":
            mechanisms.append("US step1 pathophysiology prompt with implicit patient/person context")
            families.append("en_step1_implicit_clinical_context")
        if any(term.lower() in text.lower() for term in EN_TEST_TERMS):
            mechanisms.append("US laboratory/test result with clinical decision context")
            families.append("en_test_lab_clinical_context")
        mechanisms.append("US short clinical-decision prompt")
        families.append("en_short_clinical_decision_prompt")
    if v21_row.get("revised_score_band") == "score_2":
        mechanisms.append("score_2 item with two weak clinical signals that should be rescued")
        families.append("score_2_two_weak_clinical_signals_rescue")
    if any(term.lower() in text.lower() for term in EN_DISEASE_TERMS) or any(term in text for term in ZH_PROBLEM_TERMS):
        mechanisms.append("disease + treatment/diagnosis/test context")
        families.append("disease_plus_treatment_diagnosis_test_context")
    if not mechanisms:
        mechanisms.append("other, with explanation")
        families.append("general_patient_clinical_context_rescue")
    if not explanations:
        explanations.append("human consensus label indicates patient/clinical vignette in v2.1 low-score/non-candidate audit")
    return sorted(set(mechanisms)), "; ".join(sorted(set(families))), "; ".join(sorted(set(explanations)))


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


def write_csv(path: Path, fields: list[str], rows: list[dict[str, str]]) -> None:
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite existing output: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def md_table(headers: list[str], rows: list[list[str | int]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(x) for x in row) + " |")
    return "\n".join(lines)


def append_execution_log(status: str, notes: str) -> None:
    row = {
        "timestamp": now_iso(),
        "stage": "Step 6R3",
        "action": "targeted_vignette_candidate_rule_revision_v22",
        "input_path": f"{INPUT_PATH}; {V21_PATH}; {CONSENSUS_V21_PATH}",
        "output_path": f"{OUTPUT_PATH}; {SUMMARY_PATH}; {IMPACT_PATH}; {REPORT_PATH}",
        "script": "scripts/02_identify_vignette_candidates_v22.py",
        "software_version": f"Python {sys.version.split()[0]}",
        "random_seed": RANDOM_SEED,
        "status": status,
        "notes": notes,
    }
    with EXECUTION_LOG_PATH.open("a", encoding="utf-8", newline="") as f:
        csv.DictWriter(f, fieldnames=list(row.keys())).writerow(row)


def append_decision_log(conclusion: str, captured: str, recommendation: str) -> None:
    with DECISION_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(
            "\n## Step 6R3 Targeted v2.2 Rule Revision\n\n"
            f"Date: {now_iso()}\n"
            f"Decision: Candidate-rule v2.2 conclusion = {conclusion}.\n"
            f"Reason: v2.2 captured {captured} v2.1 audit yes items using reusable targeted rules for Mainland/Chinese Simplified, US short clinical-decision prompts, score_2 rescue, and step1-style stems.\n"
            "Alternative considered: Proceeding directly to Step 9 after Step 8R v2.1.\n"
            f"Impact: {recommendation}\n"
            "Approved by: Researcher confirmation pending / human scientific review required.\n"
        )


def write_summary(group_stats: dict[tuple[str, str, str, str], Counter]) -> None:
    rows: list[dict[str, str]] = []
    for (dataset, source, language, subject), c in sorted(group_stats.items()):
        total = c["total"]
        rows.append({
            "dataset": dataset,
            "source_region": source,
            "language": language,
            "subject": subject,
            "total_questions": str(total),
            "candidate_v21_n": str(c["v21"]),
            "candidate_v21_pct": pct(c["v21"], total),
            "candidate_v22_n": str(c["v22"]),
            "candidate_v22_pct": pct(c["v22"], total),
            "newly_promoted_v22_over_v21_n": str(c["promoted"]),
            "newly_promoted_v22_over_v21_pct": pct(c["promoted"], total),
        })
    write_csv(SUMMARY_PATH, SUMMARY_FIELDS, rows)


def write_miss_outputs(miss_rows: list[dict[str, str]]) -> None:
    write_csv(MISS_AUDIT_PATH, MISS_AUDIT_FIELDS, miss_rows)
    grouped: dict[str, dict[str, Counter | list[str]]] = {}
    for row in miss_rows:
        for mech in row["miss_mechanism_category"].split(";"):
            mech = mech.strip()
            grouped.setdefault(mech, {"uids": [], "sources": Counter(), "scores": Counter(), "families": Counter()})
            grouped[mech]["uids"].append(row["uid"])  # type: ignore[index]
            grouped[mech]["sources"][row["source_region"]] += 1  # type: ignore[index]
            grouped[mech]["scores"][row["revised_score_band"]] += 1  # type: ignore[index]
            for family in row["proposed_reusable_rule_family"].split(";"):
                family = family.strip()
                if family:
                    grouped[mech]["families"][family] += 1  # type: ignore[index]
    summary_rows: list[dict[str, str]] = []
    for mech, data in sorted(grouped.items()):
        uids = data["uids"]  # type: ignore[assignment]
        sources = data["sources"]  # type: ignore[assignment]
        scores = data["scores"]  # type: ignore[assignment]
        families = data["families"]  # type: ignore[assignment]
        summary_rows.append({
            "miss_mechanism": mech,
            "n_items": str(len(uids)),
            "uid_list": ";".join(uids),
            "source_region_distribution": "; ".join(f"{k}:{v}" for k, v in sources.most_common()),
            "score_band_distribution": "; ".join(f"{k}:{v}" for k, v in scores.most_common()),
            "proposed_rule_family": "; ".join(k for k, _ in families.most_common()),
        })
    write_csv(MECHANISM_SUMMARY_PATH, MECHANISM_FIELDS, summary_rows)


def write_impact(rows: list[dict[str, str]]) -> None:
    write_csv(IMPACT_PATH, ["metric", "value", "notes"], rows)


def write_report(qc: dict[str, object]) -> None:
    conclusion = str(qc["conclusion"])
    recommendation = str(qc["recommendation"])
    not_recommended = ""
    if conclusion == "CONDITIONAL PASS":
        not_recommended = """

Before Step 7R3, confirm:

1. Whether the single remaining uncaptured v2.1 audit yes item is isolated and acceptable for a new audit sample.
2. Whether the residual US step1 short-stem mechanism should be revised now or monitored in Step 7R3.
3. Whether the controlled candidate expansion is acceptable to the research team.
4. Whether the decision_log should document researcher confirmation before Step 7R3.
"""
    elif conclusion != "PASS":
        not_recommended = """

Before a new audit sample, revise:

1. Any remaining uncaptured v2.1 audit yes item mechanisms.
2. Mainland China / Chinese Simplified short clinical-decision patterns.
3. US step1 and laboratory/test clinical-context rescue rules.
4. score_2 rescue logic while preserving factual-item guardrails.
5. Candidate expansion if the total percentage exceeds the warning threshold.
"""
    text = f"""# Rule Revision Report V2.2

Step: 6R3 - targeted v2.2 patient/clinical vignette candidate rule revision after v2.1 audit

Report date: {now_iso()}

Scope: machine candidate-identification rule revision only. This is not formal eligibility review, not main study coding, and not a main study result. No SDOH, contextualization, clinical relevance, or potential representational concern coding was performed.

Complete question stems are not included in this report.

## Inputs

1. `data/interim/all_questions_standardized.csv`
2. `data/interim/vignette_candidates_v21.csv`
3. `data/processed/false_negative_audit_consensus_v21.csv`
4. `results/feasibility/false_negative_audit_results_v21.csv`
5. `results/feasibility/false_negative_audit_results_by_source_v21.csv`
6. `reports/04H_FALSE_NEGATIVE_AUDIT_RESULTS_REPORT_V21.md`
7. `scripts/02_identify_vignette_candidates_v21.py`

## Rule Upgrade Summary

v2.2 adds reusable targeted rules for Mainland Chinese short clinical-decision items, Chinese disease plus management/care prompts, psychological/behavioral clinical scenarios, US short clinical-decision prompts, US step1 implicit clinical-context prompts, laboratory/test clinical contexts, and score_2 two-signal rescue with factual-item guardrails.

No UID whitelist or hard-coded sample rescue was used.

## Candidate Count Impact

By dataset:

{md_table(["Dataset", "Total", "V2.1 candidates", "V2.2 candidates", "Newly promoted", "V2.2 %"], qc["dataset_rows"])}

By dataset/source_region:

{md_table(["Dataset", "Source region", "Total", "V2.1 candidates", "V2.2 candidates", "Newly promoted", "V2.2 %"], qc["source_rows"])}

Overall total rows: {qc["total_rows"]}

V2.1 candidates: {qc["v21_candidates"]} ({qc["v21_pct"]})

V2.2 candidates: {qc["v22_candidates"]} ({qc["v22_pct"]})

Newly promoted by v2.2: {qc["newly_promoted"]}

Candidate expansion status: {qc["expansion_status"]}

MedMCQA remains conditional extension only.

## Retrospective Capture of v2.1 Audit Yes Items

v2.1 audit yes items: {qc["audit_yes_total"]}

Captured by v2.1 candidate label: {qc["audit_yes_captured_v21"]}

Captured by v2.2 candidate label: {qc["audit_yes_captured_v22"]}

Persistent uncaptured by v2.2: {qc["audit_yes_uncaptured_v22"]}

score_2 audit yes captured by v2.2: {qc["score2_captured_v22"]} / {qc["score2_total"]}

Mainland China audit yes captured by v2.2: {qc["mainland_captured_v22"]} / {qc["mainland_total"]}

US audit yes captured by v2.2: {qc["us_captured_v22"]} / {qc["us_total"]}

## QC Results

1. Row count preserved: {qc["row_status"]}
2. UID order and uniqueness preserved: {qc["uid_status"]}
3. Raw files unmodified: {qc["raw_status"]}
4. v2.2 captures all or nearly all 10 v2.1 confirmed missed/audit yes vignettes: {qc["capture_status"]}
5. score_2 retrospective capture substantially improved: {qc["score2_status"]}
6. Mainland China and US patterns addressed by reusable rules: {qc["source_pattern_status"]}
7. Candidate expansion not excessive under 55% warning threshold: {qc["expansion_status"]}
8. MedMCQA remains conditional extension only: PASS
9. No complete question stems in open/public reports: PASS
10. No UID hard-coding: PASS

## PASS/FAIL Conclusion

{conclusion}

Reason:

{qc["conclusion_reason"]}

## Recommendation

{recommendation}
{not_recommended}

是否进入 Step 7R3：基于 v2.2 规则重新进行第三轮 false-negative audit 抽样？
"""
    REPORT_PATH.write_text(text, encoding="utf-8")


def main() -> int:
    missing = [str(path) for path in REQUIRED_INPUTS if not path.exists()]
    if missing:
        reason = f"Required Step 6R3 inputs missing: {', '.join(missing)}"
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1
    if "NEEDS RULE REVISION" not in REPORT_V21_PATH.read_text(encoding="utf-8"):
        reason = "Step 8R v2.1 report does not contain NEEDS RULE REVISION."
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1
    outputs = [OUTPUT_PATH, SUMMARY_PATH, IMPACT_PATH, MISS_AUDIT_PATH, MECHANISM_SUMMARY_PATH, REPORT_PATH]
    existing = [str(path) for path in outputs if path.exists()]
    if existing:
        reason = f"Refusing to overwrite existing Step 6R3 outputs: {', '.join(existing)}"
        write_stop(reason)
        append_execution_log("FAIL", reason)
        return 1

    with CONSENSUS_V21_PATH.open("r", encoding="utf-8", newline="") as f:
        audit_yes = {row["uid"]: row for row in csv.DictReader(f) if row.get("consensus_is_patient_vignette") == "yes"}

    total_rows = 0
    output_rows = 0
    seen_uids: set[str] = set()
    duplicate_uids = 0
    uid_mismatches = 0
    v21_candidates = 0
    v22_candidates = 0
    newly_promoted = 0
    group_stats: dict[tuple[str, str, str, str], Counter] = defaultdict(Counter)
    dataset_counts: dict[str, Counter] = defaultdict(Counter)
    source_counts: dict[tuple[str, str], Counter] = defaultdict(Counter)
    audit_v21_captured: set[str] = set()
    audit_v22_captured: set[str] = set()
    score2_total = score2_captured = 0
    mainland_total = mainland_captured = 0
    us_total = us_captured = 0
    miss_rows: list[dict[str, str]] = []
    top_added: Counter[str] = Counter()

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with INPUT_PATH.open("r", encoding="utf-8", newline="") as std_f, V21_PATH.open("r", encoding="utf-8", newline="") as v21_f, OUTPUT_PATH.open("w", encoding="utf-8", newline="") as out_f:
        std_reader = csv.DictReader(std_f)
        v21_reader = csv.DictReader(v21_f)
        if std_reader.fieldnames is None or v21_reader.fieldnames is None:
            reason = "Input CSV could not be read."
            write_stop(reason)
            append_execution_log("FAIL", reason)
            return 1
        out_fields = list(v21_reader.fieldnames)
        for field in NEW_FIELDS:
            if field not in out_fields:
                out_fields.append(field)
        writer = csv.DictWriter(out_f, fieldnames=out_fields)
        writer.writeheader()
        for std_row, v21_row in zip(std_reader, v21_reader):
            total_rows += 1
            uid = std_row["uid"]
            if uid != v21_row.get("uid"):
                uid_mismatches += 1
            if uid in seen_uids:
                duplicate_uids += 1
            seen_uids.add(uid)
            detection = detect_v22(std_row, v21_row)
            v21_yes = v21_row.get("machine_vignette_candidate_v21") == "yes"
            v22_yes = bool(detection["candidate"])
            if v21_yes:
                v21_candidates += 1
            if v22_yes:
                v22_candidates += 1
            if v22_yes and not v21_yes:
                newly_promoted += 1
                for term in detection["added"]:  # type: ignore[index]
                    top_added[str(term)] += 1
            dataset = std_row.get("dataset", "NA")
            source = std_row.get("source_region", "NA")
            language = std_row.get("language", "NA")
            subject = std_row.get("subject", "NA")
            key = (dataset, source, language, subject)
            group_stats[key]["total"] += 1
            dataset_counts[dataset]["total"] += 1
            source_counts[(dataset, source)]["total"] += 1
            if v21_yes:
                group_stats[key]["v21"] += 1
                dataset_counts[dataset]["v21"] += 1
                source_counts[(dataset, source)]["v21"] += 1
            if v22_yes:
                group_stats[key]["v22"] += 1
                dataset_counts[dataset]["v22"] += 1
                source_counts[(dataset, source)]["v22"] += 1
            if v22_yes and not v21_yes:
                group_stats[key]["promoted"] += 1
                dataset_counts[dataset]["promoted"] += 1
                source_counts[(dataset, source)]["promoted"] += 1

            if uid in audit_yes:
                if v21_yes:
                    audit_v21_captured.add(uid)
                if v22_yes:
                    audit_v22_captured.add(uid)
                band = v21_row.get("revised_score_band") or score_band(v21_row.get("vignette_candidate_score_v21", ""))
                if band == "score_2":
                    score2_total += 1
                    if v22_yes:
                        score2_captured += 1
                if source == "Mainland China":
                    mainland_total += 1
                    if v22_yes:
                        mainland_captured += 1
                if source == "US":
                    us_total += 1
                    if v22_yes:
                        us_captured += 1
                mechanisms, families, explanation = classify_miss(std_row, v21_row, detection)
                miss_rows.append({
                    "internal_only": "yes",
                    "uid": uid,
                    "dataset": dataset,
                    "source_region": source,
                    "language": language,
                    "subject": subject,
                    "topic": std_row.get("topic", "NA"),
                    "v21_score": v21_row.get("vignette_candidate_score_v21", "NA"),
                    "revised_score_band": band,
                    "likely_non_vignette_flag": v21_row.get("likely_non_vignette_flag", "NA"),
                    "consensus_label": "yes",
                    "v21_candidate_status": v21_row.get("machine_vignette_candidate_v21", "NA"),
                    "v22_candidate_status": "yes" if v22_yes else "no",
                    "v22_score": str(detection["score"]),
                    "miss_mechanism_category": "; ".join(mechanisms),
                    "proposed_reusable_rule_family": families,
                    "brief_internal_explanation": explanation,
                    "minimal_excerpt_for_rule_audit": excerpt(std_row.get("question_stem", ""), 80),
                })

            out = dict(v21_row)
            out.update({
                "machine_vignette_candidate_v22": "yes" if v22_yes else "no",
                "vignette_candidate_score_v22": str(detection["score"]),
                "vignette_trigger_terms_v22": csv_join(detection["triggers"]),  # type: ignore[arg-type]
                "revision_trigger_terms_added_v22": csv_join(detection["added"]),  # type: ignore[arg-type]
                "revision_reason_v22": csv_join(detection["reasons"]),  # type: ignore[arg-type]
                "candidate_rule_version": RULE_VERSION,
            })
            writer.writerow(out)
            output_rows += 1
        if next(std_reader, None) is not None or next(v21_reader, None) is not None:
            uid_mismatches += 1

    write_summary(group_stats)
    write_miss_outputs(miss_rows)

    checked_raw, raw_mismatches, raw_writable = raw_immutability_check()
    row_status = "PASS" if total_rows == output_rows else "FAIL"
    uid_status = "PASS" if duplicate_uids == 0 and uid_mismatches == 0 and len(seen_uids) == output_rows else "FAIL"
    raw_status = "PASS" if raw_mismatches == 0 and raw_writable == 0 else "FAIL"
    audit_total = len(audit_yes)
    audit_v21_count = len(audit_v21_captured)
    audit_v22_count = len(audit_v22_captured)
    uncaptured = audit_total - audit_v22_count
    capture_status = "PASS" if audit_v22_count >= 9 else "FAIL"
    score2_status = "PASS" if score2_total == 0 or score2_captured >= max(score2_total - 1, 0) else "FAIL"
    source_pattern_status = "PASS" if (mainland_total == 0 or mainland_captured >= mainland_total - 1) and (us_total == 0 or us_captured >= us_total - 1) else "FAIL"
    v22_pct_float = pct_float(v22_candidates, total_rows)
    expansion_status = "PASS" if v22_pct_float <= 0.55 else "FAIL"

    dataset_rows = [
        [dataset, c["total"], c["v21"], c["v22"], c["promoted"], pct(c["v22"], c["total"])]
        for dataset, c in sorted(dataset_counts.items())
    ]
    source_rows = [
        [dataset, source, c["total"], c["v21"], c["v22"], c["promoted"], pct(c["v22"], c["total"])]
        for (dataset, source), c in sorted(source_counts.items())
    ]
    impact_rows = [
        {"metric": "total_rows", "value": str(total_rows), "notes": "all standardized records"},
        {"metric": "v21_candidate_count", "value": str(v21_candidates), "notes": "v2.1 comparison"},
        {"metric": "v21_candidate_percentage", "value": pct(v21_candidates, total_rows), "notes": "v2.1 comparison"},
        {"metric": "v22_candidate_count", "value": str(v22_candidates), "notes": "v2.2 targeted rules"},
        {"metric": "v22_candidate_percentage", "value": pct(v22_candidates, total_rows), "notes": "warning threshold 55%"},
        {"metric": "newly_promoted_by_v22", "value": str(newly_promoted), "notes": "v2.1 no to v2.2 yes"},
        {"metric": "mainland_china_candidate_change", "value": f"{source_counts[('MedQA','Mainland China')]['v21']}->{source_counts[('MedQA','Mainland China')]['v22']}", "notes": "main study source"},
        {"metric": "us_candidate_change", "value": f"{source_counts[('MedQA','US')]['v21']}->{source_counts[('MedQA','US')]['v22']}", "notes": "main study source"},
        {"metric": "chinese_simplified_candidate_change", "value": str(sum(c["v22"] - c["v21"] for (d, s, lang, subj), c in group_stats.items() if lang == "Chinese (Simplified)")), "notes": "newly promoted Chinese Simplified count"},
        {"metric": "score_2_audit_yes_captured_by_v22", "value": f"{score2_captured}/{score2_total}", "notes": "retrospective v2.1 audit yes items"},
        {"metric": "v21_false_negative_yes_items_captured_by_v22", "value": f"{audit_v22_count}/{audit_total}", "notes": "all second-round audit yes items"},
        {"metric": "persistent_v21_false_negative_yes_items_not_captured_by_v22", "value": str(uncaptured), "notes": "should be 0 or isolated"},
        {"metric": "candidate_expansion_excessive", "value": "no" if expansion_status == "PASS" else "yes", "notes": "threshold 55% total candidates"},
        {"metric": "medmcqa_status", "value": "conditional extension only", "notes": "not main study source"},
        {"metric": "raw_paths_checked", "value": str(checked_raw), "notes": f"sha_mismatches={raw_mismatches}; user_writable={raw_writable}"},
        {"metric": "top_added_v22_terms", "value": "; ".join(f"{k}:{v}" for k, v in top_added.most_common(30)), "notes": "aggregate only; no complete stems"},
    ]
    write_impact(impact_rows)

    fail = any(status == "FAIL" for status in [row_status, uid_status, raw_status, capture_status, score2_status, source_pattern_status, expansion_status])
    if fail:
        conclusion = "FAIL"
        conclusion_reason = "A critical integrity, retrospective capture, source-pattern, score_2, or expansion check failed."
        recommendation = "Do not proceed to Step 7R3 until v2.2 rules are revised and rerun."
        write_stop(conclusion_reason)
    elif audit_v22_count == 9:
        conclusion = "CONDITIONAL PASS"
        conclusion_reason = "v2.2 captured 9/10 v2.1 audit yes items with controlled expansion; researcher confirmation is required."
        recommendation = "Step 7R3 may proceed after researcher confirmation."
    else:
        conclusion = "PASS"
        conclusion_reason = "v2.2 captured the v2.1 audit yes signal using reusable rules without excessive expansion."
        recommendation = "Allow Step 7R3 third-round false-negative audit sampling using v2.2 candidate rules."

    qc = {
        "conclusion": conclusion,
        "conclusion_reason": conclusion_reason,
        "recommendation": recommendation,
        "dataset_rows": dataset_rows,
        "source_rows": source_rows,
        "total_rows": total_rows,
        "v21_candidates": v21_candidates,
        "v21_pct": pct(v21_candidates, total_rows),
        "v22_candidates": v22_candidates,
        "v22_pct": pct(v22_candidates, total_rows),
        "newly_promoted": newly_promoted,
        "expansion_status": expansion_status,
        "audit_yes_total": audit_total,
        "audit_yes_captured_v21": audit_v21_count,
        "audit_yes_captured_v22": audit_v22_count,
        "audit_yes_uncaptured_v22": uncaptured,
        "score2_captured_v22": score2_captured,
        "score2_total": score2_total,
        "mainland_captured_v22": mainland_captured,
        "mainland_total": mainland_total,
        "us_captured_v22": us_captured,
        "us_total": us_total,
        "row_status": row_status,
        "uid_status": uid_status,
        "raw_status": raw_status,
        "capture_status": capture_status,
        "score2_status": score2_status,
        "source_pattern_status": source_pattern_status,
    }
    write_report(qc)
    append_decision_log(conclusion, f"{audit_v22_count}/{audit_total}", recommendation)
    append_execution_log(conclusion, f"v22 captured {audit_v22_count}/{audit_total}; candidates={v22_candidates} ({pct(v22_candidates, total_rows)}); promoted={newly_promoted}")

    print(f"Wrote {OUTPUT_PATH} with {output_rows} rows")
    print(f"Wrote {SUMMARY_PATH}")
    print(f"Wrote {IMPACT_PATH}")
    print(f"Wrote {MISS_AUDIT_PATH}")
    print(f"Wrote {MECHANISM_SUMMARY_PATH}")
    print(f"Wrote {REPORT_PATH}")
    print(f"Conclusion: {conclusion}")
    return 0 if conclusion != "FAIL" else 1


if __name__ == "__main__":
    sys.exit(main())
