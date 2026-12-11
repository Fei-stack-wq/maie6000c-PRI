"""Internal model/rule extraction and local semantic grouping; Worker owns persistence."""

from __future__ import annotations

import logging
import time
import re
from time import perf_counter

from fastapi import FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from services.ai.app.chinese import find_keyword_complaint
from services.ai.app.english import find_issue, no_issue_verdict
from services.ai.app.grouping import EmbedderUnavailable, suggest_group_assignment
from services.ai.app.llm import LlmError, call_llm_extraction
from services.common.categories import CATEGORY_VERSION, CATEGORIES
from services.common.config import configure_logging, get_settings
from services.common.schemas import (
    ExtractedIssue,
    ExtractionRequest,
    ExtractionResult,
    GroupSuggestionRequest,
    GroupSuggestionResult,
    HealthResponse,
)


configure_logging()
logger = logging.getLogger("services.ai.main")

app = FastAPI(title="Review Management AI Service", version="0.2.0")

EXTRACTION_REQUESTS = Counter(
    "ai_extraction_requests_total", "Total extraction requests", ["has_issue"]
)
EXTRACTION_LATENCY = Histogram("ai_extraction_duration_seconds", "Extraction duration in seconds")

MODEL_VERSION = "rule-baseline-2"
PROMPT_VERSION = "v1"

# Keywords per category; the first eligible match supplies verbatim evidence.
KEYWORDS: dict[str, tuple[str, ...]] = {
    "quality": ("拉链", "开线", "掉色", "破", "坏", "卡住", "拉不上", "做工", "质量", "断裂"),
    "logistics": ("物流", "快递", "发货", "包裹", "配送", "到货", "慢"),
    "mismatch": (
        "色差",
        "不符",
        "描述",
        "尺寸",
        "大小",
        "图片",
        "实物",
        "偏大",
        "偏小",
        "太大",
        "太小",
        "太窄",
        "太宽",
        "尺码",
    ),
    "other": ("太贵", "价格过高", "不值这个价"),
    "usability": ("使用", "体验", "功能", "容量", "肩带", "舒适", "太重", "装不下"),
}

SENTENCE_BREAKS = "。！？；.!?;\n"
ENGLISH_NAMES = {
    "quality": "Quality",
    "logistics": "Logistics",
    "mismatch": "Description mismatch",
    "usability": "Usability",
    "other": "Other",
}


def _evidence_at(body: str, start: int, end: int) -> str:
    """Keep a verbatim sentence window of at most 500 characters around the match."""
    left, right = start, end
    while left > 0 and body[left - 1] not in SENTENCE_BREAKS:
        left -= 1
    while right < len(body) and body[right] not in SENTENCE_BREAKS:
        right += 1
    left = max(left, end - 500)
    return body[left : min(right, left + 500)].strip()


def _find_evidence(body: str, keyword: str) -> str | None:
    span = find_keyword_complaint(body, keyword)
    return None if span is None else _evidence_at(body, *span)


def extract_issues(payload: ExtractionRequest) -> ExtractionResult:
    body = payload.body
    issues: list[ExtractedIssue] = []
    used_categories: set[str] = set()

    for category_id, keywords in KEYWORDS.items():
        if category_id in used_categories:
            continue
        evidence = next(
            (found for keyword in keywords if (found := _find_evidence(body, keyword))), None
        )
        english = False
        if evidence is None:
            span = find_issue(body, category_id)
            if span is not None:
                evidence = _evidence_at(body, *span)
                english = True
        if evidence is None:
            continue
        description = (
            f"{ENGLISH_NAMES[category_id]} issue: {evidence[:80]}"
            if english
            else f"{CATEGORIES[category_id].name}相关问题：{evidence[:80]}"
        )
        issues.append(
            ExtractedIssue(
                category_id=category_id,
                description=description,
                evidence_text=evidence,
            )
        )
        used_categories.add(category_id)

    if issues:
        has_issue = "yes"
    elif len(body.strip()) < 4:
        has_issue = "unknown"
    elif re.search(r"[A-Za-z]", body) and not re.search(r"[\u4e00-\u9fff]", body):
        has_issue = no_issue_verdict(body)
    else:
        has_issue = "no"

    return ExtractionResult(
        comment_id=payload.comment_id,
        has_issue=has_issue,  # type: ignore[arg-type]
        issues=issues,
        model_version=MODEL_VERSION,
        prompt_version=PROMPT_VERSION,
        category_version=CATEGORY_VERSION,
    )


def run_extraction(payload: ExtractionRequest) -> ExtractionResult:
    settings = get_settings()

    if settings.llm_provider == "heuristic":
        result = extract_issues(payload)
        return result.model_copy(update={"source": "heuristic"})

    attempts = 0
    reason = None
    for attempt in range(1, 4):
        try:
            attempts = attempt
            result = call_llm_extraction(payload, settings)
            return result.model_copy(update={"llm_attempts": attempts})
        except LlmError as exc:
            reason = str(exc)
            # Missing configuration cannot improve by making repeated requests.
            if reason in {"no_api_key", "missing_model_config"}:
                attempts = 0
                break
            if attempt < 3:
                logger.warning(
                    "llm_retry",
                    extra={
                        "comment_id": payload.comment_id,
                        "attempt": attempt,
                        "reason": reason,
                    },
                )
                time.sleep(0.5 * attempt)
    logger.warning(
        "llm_fallback",
        extra={
            "comment_id": payload.comment_id,
            "fallback_reason": reason,
            "llm_attempts": attempts,
        },
    )
    return extract_issues(payload).model_copy(
        update={
            "source": "heuristic",
            "fallback_reason": reason,
            "llm_attempts": attempts,
        }
    )


@app.get("/", response_model=HealthResponse)
def root() -> HealthResponse:
    return HealthResponse(service="ai", status="ok")


@app.get("/health/live", response_model=HealthResponse)
def health_live() -> HealthResponse:
    return HealthResponse(service="ai", status="ok")


@app.get("/health/ready", response_model=HealthResponse)
def health_ready() -> HealthResponse:
    return HealthResponse(service="ai", status="ok")


@app.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/extract-issues", response_model=ExtractionResult)
def extract(payload: ExtractionRequest) -> ExtractionResult:
    start = perf_counter()
    result = run_extraction(payload)
    EXTRACTION_REQUESTS.labels(result.has_issue.value).inc()
    EXTRACTION_LATENCY.observe(perf_counter() - start)
    logger.info(
        "extraction_completed",
        extra={
            "comment_id": payload.comment_id,
            "has_issue": result.has_issue.value,
            "issue_count": len(result.issues),
        },
    )
    return result


@app.post("/suggest-groups", response_model=GroupSuggestionResult)
def suggest_groups(payload: GroupSuggestionRequest) -> GroupSuggestionResult:
    """Semantic grouping hint within one product + category; Worker applies it."""
    settings = get_settings()
    if not settings.grouping_enabled:
        raise HTTPException(status_code=503, detail="semantic_grouping_disabled")
    try:
        return suggest_group_assignment(payload, settings=settings)
    except EmbedderUnavailable as exc:
        logger.warning("grouping_embedder_unavailable", extra={"detail": str(exc)[:200]})
        raise HTTPException(status_code=503, detail="embedding_unavailable") from exc
