from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import re
from typing import Any

from .models import ClassificationResult, ExtractionResult


@dataclass
class RuleSet:
    confidence_thresholds: dict[str, int]
    raw_material: dict[str, Any]
    outsourcing: dict[str, Any]
    other_categories: dict[str, list[str]]
    manual_review_keywords: list[str]
    vendor_rules: list[dict[str, Any]]
    vendor_item_rules: list[dict[str, Any]]


def load_rules(path: str | Path) -> RuleSet:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return RuleSet(
        confidence_thresholds=data.get("confidence_thresholds", {"high": 85, "manual_review": 60}),
        raw_material=data.get("raw_material", {}),
        outsourcing=data.get("outsourcing", {}),
        other_categories=data.get("other_categories", {}),
        manual_review_keywords=data.get("manual_review_keywords", []),
        vendor_rules=data.get("vendor_rules", []),
        vendor_item_rules=data.get("vendor_item_rules", []),
    )


def _keyword_hits(text: str, keywords: list[str]) -> tuple[int, list[str]]:
    score = 0
    reasons: list[str] = []
    for keyword in keywords:
        if keyword and keyword in text:
            score += 25
            reasons.append(keyword)
    return score, reasons


def _pattern_hits(text: str, patterns: list[str]) -> tuple[int, list[str]]:
    score = 0
    reasons: list[str] = []
    for pattern in patterns:
        if re.search(pattern, text):
            score += 15
            reasons.append(pattern)
    return score, reasons


def classify(extraction: ExtractionResult, rules: RuleSet, history: list[dict[str, Any]] | None = None, questions: dict[str, str] | None = None) -> ClassificationResult:
    history = history or []
    questions = questions or {}
    # 품목을 읽었으면 품목·비고·거래처명만 보고 판단한다.
    # (서류 전체를 보면 업종 칸 '금속가공', 우리 회사 정보 같은 글자에 휘둘림)
    item_text = " ".join(item.item_name for item in extraction.items)
    if extraction.items:
        text = "\n".join([extraction.supplier_name, item_text, extraction.remarks])
    else:
        text = "\n".join([extraction.supplier_name, extraction.ocr_text])

    raw_score, raw_reasons = _keyword_hits(text, rules.raw_material.get("keywords", []))
    outsourcing_score, outsourcing_reasons = _keyword_hits(text, rules.outsourcing.get("keywords", []))
    other_scores: dict[str, int] = {}
    other_reasons: dict[str, list[str]] = {}
    for category, keywords in rules.other_categories.items():
        score, reasons = _keyword_hits(text, keywords)
        other_scores[category] = score
        other_reasons[category] = reasons

    applied_rules: list[str] = []
    reasons: list[str] = []
    warnings: list[str] = []
    priority_category: str = ""

    for rule in rules.vendor_rules:
        if rule.get("vendor") and rule["vendor"] in extraction.supplier_name:
            category = rule.get("category", "")
            applied_rules.append(f"vendor:{rule['vendor']}")
            if category and not priority_category:
                priority_category = category
            if category == "원재료":
                raw_score += 25
                reasons.append("거래처 기본 규칙이 원재료입니다.")
            elif category == "외주가공비":
                outsourcing_score += 25
                reasons.append("거래처 기본 규칙이 외주가공비입니다.")

    for rule in rules.vendor_item_rules:
        vendor = rule.get("vendor", "")
        item = rule.get("item", "")
        category = rule.get("category", "")
        if vendor and vendor in extraction.supplier_name and any(item in row.item_name for row in extraction.items):
            applied_rules.append(f"vendor_item:{vendor}/{item}")
            priority_category = category or priority_category
            if category == "원재료":
                raw_score += 30
                reasons.append("거래처·품목 규칙이 원재료입니다.")
            elif category == "외주가공비":
                outsourcing_score += 30
                reasons.append("거래처·품목 규칙이 외주가공비입니다.")

    for record in history:
        if record.get("supplier_name") == extraction.supplier_name:
            category = record.get("confirmed_category", "")
            if category == "원재료":
                raw_score += 12
                reasons.append("과거 동일 거래처 분류가 원재료입니다.")
            elif category == "외주가공비":
                outsourcing_score += 12
                reasons.append("과거 동일 거래처 분류가 외주가공비입니다.")
            break

    if questions.get("company_supplied_material") == "회사 제공":
        outsourcing_score += 20
        reasons.append("회사가 재료를 제공했다고 입력했습니다.")
    elif questions.get("supplier_procures_materials") == "공급업체 조달":
        raw_score += 20
        reasons.append("공급업체가 재료를 조달했다고 입력했습니다.")

    for keyword in rules.manual_review_keywords:
        if keyword in text:
            warnings.append(f"수동 검토 키워드 감지: {keyword}")

    for item in extraction.items:
        if any(keyword in item.item_name for keyword in rules.raw_material.get("keywords", [])):
            raw_score += 15
        if any(keyword in item.item_name for keyword in rules.outsourcing.get("keywords", [])):
            outsourcing_score += 15

    other_best_category = max(other_scores, key=other_scores.get, default="기타")
    other_score = other_scores.get(other_best_category, 0)

    best_category = other_best_category if other_score > 0 else "기타"
    best_score = other_score
    if raw_score >= best_score:
        best_category = "원재료"
        best_score = raw_score
    if outsourcing_score > best_score:
        best_category = "외주가공비"
        best_score = outsourcing_score
        other_score = max(other_score, 0)
    if other_score > best_score:
        best_category = other_best_category
        best_score = other_score

    second_best = sorted([raw_score, outsourcing_score, other_score], reverse=True)[1]
    confidence = min(99, max(0, int(40 + best_score + max(0, best_score - second_best))))

    if not extraction.supplier_name:
        warnings.append("공급자 정보가 없어 자동 분류를 약하게 판단합니다.")
    if extraction.manual_input_required:
        warnings.append("OCR 또는 문서 인식이 불완전합니다.")

    if (
        best_category in {"원재료", "외주가공비"}
        and raw_score > 0
        and outsourcing_score > 0
        and abs(raw_score - outsourcing_score) <= 10
    ):
        warnings.append("원재료와 외주가공비 점수가 비슷합니다.")

    manual_review_required = (
        extraction.manual_input_required
        or confidence < rules.confidence_thresholds.get("manual_review", 60)
        or (
            best_category in {"원재료", "외주가공비"}
            and abs(raw_score - outsourcing_score) <= 10
        )
        or best_category == "기타" and best_score == 0
        or (bool(warnings) and not priority_category)
        or (
            raw_score > 0
            and outsourcing_score > 0
            and not priority_category
            and not questions.get("company_supplied_material")
            and not questions.get("supplier_procures_materials")
            and best_category in {"원재료", "외주가공비"}
        )
    )

    if priority_category and not extraction.manual_input_required:
        recommended_category = priority_category
        confidence = max(confidence, rules.confidence_thresholds.get("high", 85))
        manual_review_required = False
    elif manual_review_required:
        recommended_category = "수동 검토 필요"
    else:
        recommended_category = best_category

    if raw_score:
        reasons.extend([f"원재료 키워드: {', '.join(raw_reasons)}"])
    if outsourcing_score:
        reasons.extend([f"외주가공비 키워드: {', '.join(outsourcing_reasons)}"])
    if other_score and other_best_category != "기타":
        reasons.append(f"{other_best_category} 키워드 점수 반영")

    if not reasons:
        reasons.append("규칙에 확실하게 맞는 키워드가 부족합니다.")

    return ClassificationResult(
        recommended_category=recommended_category,
        raw_material_score=raw_score,
        outsourcing_score=outsourcing_score,
        other_score=other_score,
        confidence=confidence,
        reasons=reasons,
        applied_rules=applied_rules,
        warnings=warnings,
        manual_review_required=manual_review_required,
    )
