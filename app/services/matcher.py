from __future__ import annotations

import logging
from collections.abc import Iterable
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from time import perf_counter
from typing import TypeVar
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import MemoryEntry
from app.schemas import MatchResult, TMMatchCandidate
from app.services.tm_batch_search import batch_search_snapshot
from app.services.normalizer import (
    build_source_hash,
    compact_match_core,
    has_searchable_content,
    is_short_structural_fragment,
    normalize_match_text,
    normalize_text,
)
from app.services.tm_vector import (
    TM_EMBEDDING_VERSION,
    build_tm_embedding_literal,
    get_tm_vector_dimensions,
    is_tm_vector_ready,
    mark_tm_vector_unavailable,
)


EXACT_MATCH_BATCH_SIZE = 1000
DEFAULT_FUZZY_MATCH_BATCH_SIZE = 50
FUZZY_CANDIDATE_LIMIT = 3
TM_CANDIDATES_LIMIT = 5
FUZZY_MISMATCH_SCORE_CEILING = 0.99
SHORT_STRUCTURAL_MISMATCH_SCORE_CEILING = 0.79
FUZZY_LENGTH_MIN_RATIO = 0.4
FUZZY_LENGTH_MAX_RATIO = 2.2
FUZZY_LENGTH_MIN_MARGIN = 4
FUZZY_LENGTH_MAX_MARGIN = 12
TM_SEARCH_PROJECTION_TABLE = "memory_entry_search"
TM_SEARCH_PROJECTION_MISSING_SQLSTATES = {"42P01", "42703", "42809"}
_TM_SEARCH_PROJECTION_AVAILABILITY_CACHE: dict[str, bool] = {}
T = TypeVar("T")
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PreparedSentence:
    source_sentence: str
    normalized_sentence: str
    match_text: str
    source_hash: str
    auxiliary_sentence: str = ""
    auxiliary_normalized: str = ""
    auxiliary_match_text: str = ""
    auxiliary_hash: str = ""


@dataclass
class ResolvedMatch:
    status: str
    score: float
    matched_source_text: str | None
    matched_collection_name: str | None = None
    matched_creator_name: str | None = None
    matched_created_at: str | None = None
    matched_updated_at: str | None = None
    target_text: str | None = None
    # 多个TM匹配候选
    tm_candidates: list[TMMatchCandidate] = field(default_factory=list)


@dataclass(frozen=True)
class MatchStats:
    total_input_sentences: int
    prepared_sentences: int
    unique_sentences: int
    exact_hits: int
    fuzzy_hits: int
    none_hits: int
    exact_phase_ms: float
    fuzzy_phase_ms: float
    total_match_ms: float
    fuzzy_candidates_evaluated: int


def match_sentences(
    db: Session,
    sentences: list[str],
    similarity_threshold: float,
    auxiliary_sentences: list[str] | None = None,
    collection_ids: list[UUID] | None = None,
    source_language: str | None = None,
    target_language: str | None = None,
    include_fuzzy: bool = True,
) -> list[MatchResult]:
    results, _ = match_sentences_with_stats(
        db,
        sentences,
        similarity_threshold,
        auxiliary_sentences=auxiliary_sentences,
        collection_ids=collection_ids,
        source_language=source_language,
        target_language=target_language,
        include_fuzzy=include_fuzzy,
    )
    return results


@dataclass(frozen=True)
class TMCandidate:
    source_text: str
    target_text: str
    score: float
    diff_html: str


def get_tm_candidates(
    db: Session,
    source_text: str,
    similarity_threshold: float,
    max_candidates: int = 5,
    collection_ids: list[UUID] | None = None,
    source_language: str | None = None,
    target_language: str | None = None,
) -> list[TMCandidate]:
    """获取单个句子的 TM 匹配候选项，返回满足阈值的前 N 条记录"""
    if collection_ids is not None and len(collection_ids) == 0:
        return []

    normalized = normalize_text(source_text)
    if not normalized:
        return []

    match_text = normalize_match_text(source_text) or normalized
    source_hash = build_source_hash(source_text)

    # 先检查精确匹配（hash 完全相同）
    normalized_collection_ids = _normalize_collection_ids(collection_ids)
    normalized_source_language, normalized_target_language = _normalize_language_pair(
        source_language,
        target_language,
    )
    exact_stmt = select(MemoryEntry).where(MemoryEntry.source_hash == source_hash)
    exact_stmt = _apply_tm_scope_filter(
        exact_stmt,
        normalized_collection_ids,
        normalized_source_language,
        normalized_target_language,
    )
    exact_match = db.execute(exact_stmt).scalars().first()

    candidates: list[TMCandidate] = []
    seen_sources: set[str] = set()

    if exact_match:
        # 计算实际相似度，而不是直接返回 1.0
        actual_score = SequenceMatcher(None, source_text, exact_match.source_text).ratio()
        seen_sources.add(exact_match.source_text)
        candidates.append(TMCandidate(
            source_text=exact_match.source_text,
            target_text=exact_match.target_text,
            score=round(actual_score, 4),
            diff_html=_build_diff_html(source_text, exact_match.source_text),
        ))

    if not _allow_fuzzy_text(match_text):
        candidates.sort(key=lambda c: c.score, reverse=True)
        return candidates[:max_candidates]

    # 模糊匹配
    trigram_threshold = _get_trigram_prefilter_threshold(similarity_threshold)
    min_length, max_length = _build_fuzzy_length_bounds(match_text)
    params = {
        "query_text": match_text,
        "min_length": min_length,
        "max_length": max_length,
        "candidate_limit": max_candidates * 2,
        "trigram_limit": trigram_threshold,
    }
    use_projection = _should_use_tm_search_projection(db)
    stmt = _build_single_fuzzy_candidate_statement(
        params,
        use_projection=use_projection,
        collection_ids=normalized_collection_ids,
        source_language=normalized_source_language,
        target_language=normalized_target_language,
    )

    db.execute(
        text("SELECT set_config('pg_trgm.similarity_threshold', CAST(:trigram_limit AS text), true)"),
        {"trigram_limit": trigram_threshold},
    )
    try:
        rows = db.execute(stmt, params).mappings().all()
    except SQLAlchemyError as exc:
        if (
            use_projection
            and _allow_tm_search_projection_fallback()
            and _is_tm_search_projection_missing_error(exc)
        ):
            logger.warning(
                "tm search projection is enabled but unavailable; falling back to memory_entries: %s",
                exc,
            )
            params = {
                key: value
                for key, value in params.items()
                if not key.startswith("candidate_projection_")
            }
            stmt = _build_single_fuzzy_candidate_statement(
                params,
                use_projection=False,
                collection_ids=normalized_collection_ids,
                source_language=normalized_source_language,
                target_language=normalized_target_language,
            )
            rows = db.execute(stmt, params).mappings().all()
        else:
            raise

    for row in rows:
        if row["source_text"] in seen_sources:
            continue

        compare_text = normalize_match_text(row["source_normalized"]) or row["source_normalized"]
        sequence_score = SequenceMatcher(None, match_text, compare_text).ratio()
        final_score = max(float(row["trigram_score"]), sequence_score)
        final_score = _cap_fuzzy_mismatch_score(final_score, match_text, compare_text)

        if final_score >= similarity_threshold:
            seen_sources.add(row["source_text"])
            candidates.append(TMCandidate(
                source_text=row["source_text"],
                target_text=row["target_text"],
                score=round(final_score, 4),
                diff_html=_build_diff_html(source_text, row["source_text"]),
            ))

    # 按分数排序，取前 N 条
    candidates.sort(key=lambda c: c.score, reverse=True)
    return candidates[:max_candidates]


def _tokenize_for_diff(text: str) -> list[str]:
    """将文本分割为单词和空白符的 token 列表，用于单词级别的差异比较"""
    import re
    # 英文单词（包括带连字符的复合词）作为整体
    # 中文每个字符作为独立 token
    # 标点符号和空白符单独处理
    tokens = re.findall(r'[a-zA-Z0-9]+(?:[-\'][a-zA-Z0-9]+)*|[\u4e00-\u9fff]|\s+|[^\s\w\u4e00-\u9fff]+', text)
    return tokens


def _build_diff_html(source: str, matched: str) -> str:
    """生成修订格式的 HTML，标记原文和匹配文本的差异（单词级别）"""
    source_tokens = _tokenize_for_diff(source)
    matched_tokens = _tokenize_for_diff(matched)
    
    matcher = SequenceMatcher(None, source_tokens, matched_tokens)
    result_parts: list[str] = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            result_parts.append(_escape_html("".join(matched_tokens[j1:j2])))
        elif tag == "replace":
            result_parts.append(f'<del>{_escape_html("".join(source_tokens[i1:i2]))}</del>')
            result_parts.append(f'<ins>{_escape_html("".join(matched_tokens[j1:j2]))}</ins>')
        elif tag == "delete":
            result_parts.append(f'<del>{_escape_html("".join(source_tokens[i1:i2]))}</del>')
        elif tag == "insert":
            result_parts.append(f'<ins>{_escape_html("".join(matched_tokens[j1:j2]))}</ins>')
        elif tag == "delete":
            # matched 中有但 source 中没有的 -> 删除线
            result_parts.append(f'<del>{_escape_html("".join(matched_tokens[i1:i2]))}</del>')
        elif tag == "insert":
            # source 中有但 matched 中没有的 -> 插入标记
            result_parts.append(f'<ins>{_escape_html("".join(source_tokens[j1:j2]))}</ins>')

    return "".join(result_parts)


def _escape_html(text: str) -> str:
    """转义 HTML 特殊字符"""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _cap_fuzzy_mismatch_score(score: float, query_match_text: str, compare_text: str) -> float:
    safe_score = min(max(float(score or 0.0), 0.0), 1.0)
    normalized_query = normalize_match_text(query_match_text) or query_match_text
    normalized_compare = normalize_match_text(compare_text) or compare_text
    if normalized_query and normalized_query == normalized_compare:
        return safe_score
    if _is_short_structural_core_match(normalized_query, normalized_compare):
        sequence_score = SequenceMatcher(None, normalized_query, normalized_compare).ratio()
        return min(safe_score, sequence_score, SHORT_STRUCTURAL_MISMATCH_SCORE_CEILING)
    return min(safe_score, FUZZY_MISMATCH_SCORE_CEILING)


def _is_short_structural_core_match(query_text: str, compare_text: str) -> bool:
    query_core = compact_match_core(query_text)
    compare_core = compact_match_core(compare_text)
    if not query_core or query_core != compare_core:
        return False
    return is_short_structural_fragment(query_text) or is_short_structural_fragment(compare_text)


def _allow_fuzzy_lookup(sentence: PreparedSentence) -> bool:
    if _allow_fuzzy_text(sentence.match_text):
        return True
    return (
        bool(sentence.auxiliary_match_text)
        and sentence.auxiliary_match_text != sentence.match_text
        and _allow_fuzzy_text(sentence.auxiliary_match_text)
    )


def _allow_fuzzy_text(match_text: str | None) -> bool:
    normalized = normalize_match_text(match_text or "") or (match_text or "").strip()
    if not normalized:
        return False
    # 纯标点/符号占位符（如 [?]、---、✅）没有可用的词元，pg_trgm 无法有效
    # 使用 GIN 索引，容易退化为大分区顺序扫描。它们仍会参与前置的哈希精确匹配。
    if not has_searchable_content(normalized):
        return False
    return not is_short_structural_fragment(normalized)


def _build_fuzzy_length_bounds(match_text: str) -> tuple[int, int]:
    normalized = normalize_match_text(match_text) or (match_text or "").strip()
    length = len(normalized)
    if length <= 0:
        return 1, 1
    min_length = max(1, int(length * FUZZY_LENGTH_MIN_RATIO) - FUZZY_LENGTH_MIN_MARGIN)
    max_length = max(length + FUZZY_LENGTH_MAX_MARGIN, int(length * FUZZY_LENGTH_MAX_RATIO) + FUZZY_LENGTH_MAX_MARGIN)
    return min_length, max_length


def match_sentences_with_stats(
    db: Session,
    sentences: list[str],
    similarity_threshold: float,
    auxiliary_sentences: list[str] | None = None,
    collection_ids: list[UUID] | None = None,
    source_language: str | None = None,
    target_language: str | None = None,
    include_fuzzy: bool = True,
) -> tuple[list[MatchResult], MatchStats]:
    total_started_at = perf_counter()
    prepared_sentences = _prepare_sentences(sentences, auxiliary_sentences=auxiliary_sentences)
    if not prepared_sentences:
        return [], MatchStats(
            total_input_sentences=len(sentences),
            prepared_sentences=0,
            unique_sentences=0,
            exact_hits=0,
            fuzzy_hits=0,
            none_hits=0,
            exact_phase_ms=0.0,
            fuzzy_phase_ms=0.0,
            total_match_ms=0.0,
            fuzzy_candidates_evaluated=0,
        )

    if collection_ids is not None and len(collection_ids) == 0:
        results = [
            MatchResult(
                source_sentence=sentence.source_sentence,
                status="none",
                score=0.0,
                matched_source_text=None,
                target_text=None,
                tm_candidates=[],
            )
            for sentence in prepared_sentences
        ]
        total_match_ms = (perf_counter() - total_started_at) * 1000
        return results, MatchStats(
            total_input_sentences=len(sentences),
            prepared_sentences=len(prepared_sentences),
            unique_sentences=len({sentence.match_text for sentence in prepared_sentences if sentence.match_text}),
            exact_hits=0,
            fuzzy_hits=0,
            none_hits=len(prepared_sentences),
            exact_phase_ms=0.0,
            fuzzy_phase_ms=0.0,
            total_match_ms=round(total_match_ms, 2),
            fuzzy_candidates_evaluated=0,
        )

    resolved_matches, stats = _resolve_matches(
        db=db,
        prepared_sentences=prepared_sentences,
        similarity_threshold=similarity_threshold,
        total_input_sentences=len(sentences),
        collection_ids=collection_ids,
        source_language=source_language,
        target_language=target_language,
        include_fuzzy=include_fuzzy,
    )

    results = [
        MatchResult(
            source_sentence=sentence.source_sentence,
            status=match.status,
            score=match.score,
            matched_source_text=match.matched_source_text,
            matched_collection_name=match.matched_collection_name,
            matched_creator_name=match.matched_creator_name,
            matched_created_at=match.matched_created_at,
            matched_updated_at=match.matched_updated_at,
            target_text=match.target_text,
            tm_candidates=match.tm_candidates,
        )
        for sentence, match in zip(prepared_sentences, resolved_matches, strict=False)
    ]

    total_match_ms = (perf_counter() - total_started_at) * 1000
    return results, MatchStats(
        total_input_sentences=stats.total_input_sentences,
        prepared_sentences=stats.prepared_sentences,
        unique_sentences=stats.unique_sentences,
        exact_hits=stats.exact_hits,
        fuzzy_hits=stats.fuzzy_hits,
        none_hits=stats.none_hits,
        exact_phase_ms=stats.exact_phase_ms,
        fuzzy_phase_ms=stats.fuzzy_phase_ms,
        total_match_ms=round(total_match_ms, 2),
        fuzzy_candidates_evaluated=stats.fuzzy_candidates_evaluated,
    )


def _prepare_sentences(
    sentences: list[str],
    auxiliary_sentences: list[str] | None = None,
) -> list[PreparedSentence]:
    prepared_sentences: list[PreparedSentence] = []
    normalized_auxiliary_sentences = list(auxiliary_sentences or [])
    if len(normalized_auxiliary_sentences) < len(sentences):
        normalized_auxiliary_sentences.extend([""] * (len(sentences) - len(normalized_auxiliary_sentences)))

    for index, sentence in enumerate(sentences):
        normalized_sentence = normalize_text(sentence)
        auxiliary_sentence = normalized_auxiliary_sentences[index]
        auxiliary_normalized = normalize_text(auxiliary_sentence)
        auxiliary_match_text = normalize_match_text(auxiliary_sentence) or auxiliary_normalized
        prepared_sentences.append(
            PreparedSentence(
                source_sentence=sentence,
                normalized_sentence=normalized_sentence,
                match_text=normalize_match_text(sentence) or normalized_sentence,
                source_hash=build_source_hash(sentence) if normalized_sentence else "",
                auxiliary_sentence=auxiliary_sentence,
                auxiliary_normalized=auxiliary_normalized,
                auxiliary_match_text=auxiliary_match_text,
                auxiliary_hash=build_source_hash(auxiliary_sentence) if auxiliary_normalized else "",
            )
        )

    return prepared_sentences


def _resolve_matches(
    db: Session,
    prepared_sentences: list[PreparedSentence],
    similarity_threshold: float,
    total_input_sentences: int,
    collection_ids: list[UUID] | None = None,
    source_language: str | None = None,
    target_language: str | None = None,
    include_fuzzy: bool = True,
) -> tuple[list[ResolvedMatch], MatchStats]:
    resolved_matches: list[ResolvedMatch | None] = [None] * len(prepared_sentences)
    matchable_items = [
        (index, sentence)
        for index, sentence in enumerate(prepared_sentences)
        if sentence.normalized_sentence
    ]

    exact_started_at = perf_counter()
    exact_matches_by_hash = _find_exact_matches(
        db,
        [sentence for _, sentence in matchable_items],
        collection_ids=collection_ids,
        source_language=source_language,
        target_language=target_language,
    )
    if isinstance(exact_matches_by_hash, tuple):
        exact_matches_by_hash = exact_matches_by_hash[0]
    exact_phase_ms = (perf_counter() - exact_started_at) * 1000

    unresolved_items: list[tuple[int, PreparedSentence]] = []
    exact_hits = 0
    none_hits = 0
    for index, sentence in enumerate(prepared_sentences):
        if not sentence.normalized_sentence:
            resolved_matches[index] = ResolvedMatch(
                status="none",
                score=0.0,
                matched_source_text=None,
                target_text=None,
                tm_candidates=[],
            )
            none_hits += 1
            continue

        # 带编号的辅助文本可优先匹配标题正文，但短编号片段不能因此被提升为精确匹配。
        exact_match = None
        if _allow_auxiliary_exact_match(sentence):
            exact_match = exact_matches_by_hash.get(sentence.auxiliary_hash)
        if exact_match is None:
            exact_match = exact_matches_by_hash.get(sentence.source_hash)

        if exact_match:
            collection_name = None
            if exact_match.collection:
                collection_name = exact_match.collection.name
            creator_name = None
            if exact_match.creator:
                creator_name = exact_match.creator.nickname or exact_match.creator.username
            # 构建单个精确匹配候选
            exact_candidate = TMMatchCandidate(
                entry_id=str(exact_match.id),
                collection_id=str(exact_match.collection_id) if exact_match.collection_id else None,
                source_text=exact_match.source_text,
                target_text=exact_match.target_text,
                score=1.0,
                diff_html=_build_diff_html(sentence.source_sentence, exact_match.source_text),
                collection_name=collection_name,
                creator_id=str(exact_match.creator_id) if exact_match.creator_id else None,
                creator_name=creator_name,
                last_modified_by_id=(
                    str(exact_match.last_modified_by_id)
                    if exact_match.last_modified_by_id
                    else None
                ),
                last_modified_by_name=(
                    exact_match.last_modified_by.nickname or exact_match.last_modified_by.username
                    if exact_match.last_modified_by
                    else None
                ),
                created_at=exact_match.created_at.isoformat() if exact_match.created_at else None,
                updated_at=exact_match.updated_at.isoformat() if exact_match.updated_at else None,
            )
            resolved_matches[index] = ResolvedMatch(
                status="exact",
                score=1.0,
                matched_source_text=exact_match.source_text,
                matched_collection_name=collection_name,
                matched_creator_name=creator_name,
                matched_created_at=exact_match.created_at.isoformat() if exact_match.created_at else None,
                matched_updated_at=exact_match.updated_at.isoformat() if exact_match.updated_at else None,
                target_text=exact_match.target_text,
                tm_candidates=[exact_candidate],
            )
            exact_hits += 1
            continue

        unresolved_items.append((index, sentence))

    if not include_fuzzy:
        for index, _ in unresolved_items:
            resolved_matches[index] = ResolvedMatch(
                status="none",
                score=0.0,
                matched_source_text=None,
                target_text=None,
                tm_candidates=[],
            )
            none_hits += 1
        return [match for match in resolved_matches if match is not None], MatchStats(
            total_input_sentences=total_input_sentences,
            prepared_sentences=len(prepared_sentences),
            unique_sentences=len({sentence.match_text for sentence in prepared_sentences if sentence.match_text}),
            exact_hits=exact_hits,
            fuzzy_hits=0,
            none_hits=none_hits,
            exact_phase_ms=round(exact_phase_ms, 2),
            fuzzy_phase_ms=0.0,
            total_match_ms=0.0,
            fuzzy_candidates_evaluated=0,
        )

    fuzzy_started_at = perf_counter()
    fuzzy_matches, fuzzy_candidates_evaluated = _find_fuzzy_matches(
        db=db,
        prepared_sentences=[sentence for _, sentence in unresolved_items],
        similarity_threshold=similarity_threshold,
        collection_ids=collection_ids,
        source_language=source_language,
        target_language=target_language,
    )
    fuzzy_phase_ms = (perf_counter() - fuzzy_started_at) * 1000

    fuzzy_hits = 0
    for offset, (index, _) in enumerate(unresolved_items):
        fuzzy_match = fuzzy_matches[offset]
        if fuzzy_match is not None:
            resolved_matches[index] = fuzzy_match
            fuzzy_hits += 1
            continue

        resolved_matches[index] = ResolvedMatch(
            status="none",
            score=0.0,
            matched_source_text=None,
            target_text=None,
            tm_candidates=[],
        )
        none_hits += 1

    return [match for match in resolved_matches if match is not None], MatchStats(
        total_input_sentences=total_input_sentences,
        prepared_sentences=len(prepared_sentences),
        unique_sentences=len({sentence.match_text for sentence in prepared_sentences if sentence.match_text}),
        exact_hits=exact_hits,
        fuzzy_hits=fuzzy_hits,
        none_hits=none_hits,
        exact_phase_ms=round(exact_phase_ms, 2),
        fuzzy_phase_ms=round(fuzzy_phase_ms, 2),
        total_match_ms=0.0,
        fuzzy_candidates_evaluated=fuzzy_candidates_evaluated,
    )


def _find_exact_matches(
    db: Session,
    sentences: Iterable[PreparedSentence],
    collection_ids: list[UUID] | None = None,
    source_language: str | None = None,
    target_language: str | None = None,
) -> dict[str, MemoryEntry]:
    """通过 source_hash 查找精确匹配，确保只有完全相同的文本才算精确匹配"""
    sentences = list(sentences)
    source_hashes = [
        source_hash
        for sentence in sentences
        for source_hash in (sentence.auxiliary_hash, sentence.source_hash)
        if source_hash
    ]

    if not source_hashes:
        return {}

    matches_by_hash: dict[str, MemoryEntry] = {}
    normalized_collection_ids = _normalize_collection_ids(collection_ids)
    normalized_source_language, normalized_target_language = _normalize_language_pair(
        source_language,
        target_language,
    )
    for chunk in _chunked(source_hashes, EXACT_MATCH_BATCH_SIZE):
        stmt = select(MemoryEntry).where(MemoryEntry.source_hash.in_(chunk))
        stmt = _apply_tm_scope_filter(
            stmt,
            normalized_collection_ids,
            normalized_source_language,
            normalized_target_language,
        )
        for match in db.execute(stmt).scalars():
            matches_by_hash.setdefault(match.source_hash, match)

    return matches_by_hash


def _allow_auxiliary_exact_match(sentence: PreparedSentence) -> bool:
    if not sentence.auxiliary_hash or sentence.auxiliary_hash == sentence.source_hash:
        return False
    return not is_short_structural_fragment(sentence.source_sentence)


def _find_fuzzy_matches(
    db: Session,
    prepared_sentences: list[PreparedSentence],
    similarity_threshold: float,
    collection_ids: list[UUID] | None = None,
    source_language: str | None = None,
    target_language: str | None = None,
) -> tuple[list[ResolvedMatch | None], int]:
    if not prepared_sentences:
        return [], 0

    matches: list[ResolvedMatch | None] = [None] * len(prepared_sentences)
    lookup_items = [
        (index, sentence)
        for index, sentence in enumerate(prepared_sentences)
        if _allow_fuzzy_lookup(sentence)
    ]
    if not lookup_items:
        return matches, 0

    total_candidates = 0
    offset = 0
    # 仅合并完整输入相同的查询，保留原文与辅助文本差异，避免复用错误的差异标记。
    indexes_by_sentence: dict[PreparedSentence, list[int]] = {}
    for index, sentence in lookup_items:
        indexes_by_sentence.setdefault(sentence, []).append(index)
    lookup_sentences = list(indexes_by_sentence)
    snapshot_context = batch_search_snapshot(
        db, query_count=len(lookup_sentences) if _should_use_tm_search_projection(db) else 0,
        collection_ids=collection_ids, source_language=source_language, target_language=target_language,
    )
    with snapshot_context as search_table:
        for chunk in _chunked(lookup_sentences, _get_fuzzy_match_batch_size()):
            chunk_matches, chunk_candidates = _find_fuzzy_matches_chunk(
                db=db,
                prepared_sentences=chunk,
                similarity_threshold=similarity_threshold,
                collection_ids=collection_ids,
                source_language=source_language,
                target_language=target_language,
                search_table=search_table,
            )
            for local_index, match in enumerate(chunk_matches):
                sentence = lookup_sentences[offset + local_index]
                for duplicate_index, original_index in enumerate(indexes_by_sentence[sentence]):
                    matches[original_index] = deepcopy(match) if duplicate_index else match
            offset += len(chunk)
            total_candidates += chunk_candidates

    return matches, total_candidates


def _build_single_fuzzy_candidate_statement(
    params: dict[str, object],
    *,
    use_projection: bool,
    collection_ids: list[UUID] | None,
    source_language: str | None,
    target_language: str | None,
):
    if use_projection:
        collection_filter_sql = _build_collection_filter_sql(
            params,
            collection_ids,
            alias="ts",
            param_prefix="candidate_projection_collection_id",
        )
        language_filter_sql = _build_language_filter_sql(
            params,
            source_language,
            target_language,
            alias="ts",
            param_prefix="candidate_projection_",
        )
        return text(
            f"""
            SELECT
                tm.source_text,
                tm.target_text,
                ts.source_normalized,
                ts.trigram_score
            FROM (
                SELECT
                    ts.entry_id,
                    ts.source_normalized,
                    ts.updated_at,
                    similarity(ts.source_normalized, :query_text) AS trigram_score
                FROM memory_entry_search AS ts
                WHERE ts.source_normalized % :query_text
                  AND ts.source_length BETWEEN :min_length AND :max_length
                  {collection_filter_sql}
                  {language_filter_sql}
                ORDER BY similarity(ts.source_normalized, :query_text) DESC, ts.updated_at DESC
                LIMIT :candidate_limit
            ) AS ts
            JOIN memory_entries AS tm ON tm.id = ts.entry_id
            ORDER BY ts.trigram_score DESC, ts.updated_at DESC
            """
        )

    collection_filter_sql = _build_collection_filter_sql(
        params,
        collection_ids,
        alias="tm",
        param_prefix="candidate_collection_id",
    )
    language_filter_sql = _build_language_filter_sql(
        params,
        source_language,
        target_language,
        alias="tm",
        param_prefix="candidate_",
    )
    return text(
        f"""
        SELECT
            tm.source_text,
            tm.target_text,
            tm.source_normalized,
            similarity(tm.source_normalized, :query_text) AS trigram_score
        FROM memory_entries AS tm
        WHERE tm.source_normalized IS NOT NULL
          AND tm.source_normalized % :query_text
          AND char_length(tm.source_normalized) BETWEEN :min_length AND :max_length
          {collection_filter_sql}
          {language_filter_sql}
        ORDER BY similarity(tm.source_normalized, :query_text) DESC, tm.updated_at DESC
        LIMIT :candidate_limit
        """
    )


def _build_fuzzy_match_chunk_statement(
    params: dict[str, object],
    *,
    use_projection: bool,
    value_rows: list[str],
    collection_ids: list[UUID] | None,
    source_language: str | None,
    target_language: str | None,
    search_table: str | None = None,
):
    if use_projection:
        collection_filter_sql = _build_collection_filter_sql(
            params,
            collection_ids,
            alias="ts",
            param_prefix="projection_collection_id",
        )
        language_filter_sql = _build_language_filter_sql(
            params,
            source_language,
            target_language,
            alias="ts",
            param_prefix="projection_",
        )
        return text(
            f"""
            WITH input(query_index, query_kind, query_text, min_length, max_length) AS (
                VALUES {", ".join(value_rows)}
            )
            SELECT
                input.query_index,
                input.query_kind,
                input.query_text,
                matched.entry_id,
                matched.collection_id,
                matched.creator_id,
                matched.last_modified_by_id,
                matched.compare_text,
                matched.source_text,
                matched.target_text,
                matched.collection_name,
                matched.creator_name,
                matched.last_modified_by_name,
                matched.created_at,
                matched.updated_at,
                matched.trigram_score
            FROM input
            LEFT JOIN LATERAL (
                SELECT
                    tm.id AS entry_id,
                    ts.collection_id,
                    tm.creator_id,
                    tm.last_modified_by_id,
                    ts.source_normalized AS compare_text,
                    tm.source_text,
                    tm.target_text,
                    mb.name AS collection_name,
                    COALESCE(u.nickname, u.username) AS creator_name,
                    COALESCE(lu.nickname, lu.username) AS last_modified_by_name,
                    tm.created_at,
                    tm.updated_at,
                    ts.trigram_score
                FROM (
                    SELECT
                        ts.entry_id,
                        ts.collection_id,
                        ts.source_normalized,
                        ts.updated_at,
                        similarity(ts.source_normalized, input.query_text) AS trigram_score
                    FROM {search_table or 'memory_entry_search'} AS ts
                    WHERE ts.source_normalized % input.query_text
                      AND ts.source_length BETWEEN input.min_length AND input.max_length
                      {"AND int4range(ts.source_length, ts.source_length, '[]') <@ int4range(input.min_length, input.max_length, '[]')" if search_table else ""}
                      {collection_filter_sql}
                      {language_filter_sql}
                    ORDER BY {('ts.source_normalized <-> input.query_text, ' if search_table else '')}similarity(ts.source_normalized, input.query_text) DESC, ts.updated_at DESC, ts.entry_id ASC
                    LIMIT :candidate_limit
                ) AS ts
                JOIN memory_entries AS tm ON tm.id = ts.entry_id
                LEFT JOIN memory_bases AS mb ON mb.id = ts.collection_id
                LEFT JOIN users AS u ON u.id = tm.creator_id
                LEFT JOIN users AS lu ON lu.id = tm.last_modified_by_id
                ORDER BY ts.trigram_score DESC, ts.updated_at DESC, ts.entry_id ASC
            ) AS matched ON TRUE
            ORDER BY input.query_index ASC
            """
        )

    collection_filter_sql = _build_collection_filter_sql(
        params,
        collection_ids,
        alias="tm",
        param_prefix="collection_id",
    )
    language_filter_sql = _build_language_filter_sql(
        params,
        source_language,
        target_language,
        alias="tm",
    )
    return text(
        f"""
        WITH input(query_index, query_kind, query_text, min_length, max_length) AS (
            VALUES {", ".join(value_rows)}
        )
        SELECT
            input.query_index,
            input.query_kind,
            input.query_text,
            matched.entry_id,
            matched.collection_id,
            matched.creator_id,
            matched.last_modified_by_id,
            matched.compare_text,
            matched.source_text,
            matched.target_text,
            matched.collection_name,
            matched.creator_name,
            matched.last_modified_by_name,
            matched.created_at,
            matched.updated_at,
            matched.trigram_score
        FROM input
        LEFT JOIN LATERAL (
            SELECT
                tm.id AS entry_id,
                tm.collection_id,
                tm.creator_id,
                tm.last_modified_by_id,
                tm.source_normalized AS compare_text,
                tm.source_text,
                tm.target_text,
                mb.name AS collection_name,
                COALESCE(u.nickname, u.username) AS creator_name,
                COALESCE(lu.nickname, lu.username) AS last_modified_by_name,
                tm.created_at,
                tm.updated_at,
                similarity(tm.source_normalized, input.query_text) AS trigram_score
            FROM memory_entries AS tm
            LEFT JOIN memory_bases AS mb ON mb.id = tm.collection_id
            LEFT JOIN users AS u ON u.id = tm.creator_id
            LEFT JOIN users AS lu ON lu.id = tm.last_modified_by_id
            WHERE tm.source_normalized IS NOT NULL
              AND tm.source_normalized % input.query_text
              AND char_length(tm.source_normalized) BETWEEN input.min_length AND input.max_length
              {collection_filter_sql}
              {language_filter_sql}
            ORDER BY similarity(tm.source_normalized, input.query_text) DESC, tm.updated_at DESC, tm.id ASC
            LIMIT :candidate_limit
        ) AS matched ON TRUE
        ORDER BY input.query_index ASC
        """
    )


def _find_fuzzy_matches_chunk(
    db: Session,
    prepared_sentences: list[PreparedSentence],
    similarity_threshold: float,
    collection_ids: list[UUID] | None = None,
    source_language: str | None = None,
    target_language: str | None = None,
    search_table: str | None = None,
) -> tuple[list[ResolvedMatch | None], int]:
    trigram_prefilter_threshold = _get_trigram_prefilter_threshold(similarity_threshold)
    params = {
        "candidate_limit": FUZZY_CANDIDATE_LIMIT,
        "trigram_limit": trigram_prefilter_threshold,
    }
    value_rows: list[str] = []
    normalized_collection_ids = _normalize_collection_ids(collection_ids)
    normalized_source_language, normalized_target_language = _normalize_language_pair(
        source_language,
        target_language,
    )

    for index, sentence in enumerate(prepared_sentences):
        if _allow_fuzzy_text(sentence.match_text):
            source_param_name = f"query_source_{index}"
            source_min_length, source_max_length = _build_fuzzy_length_bounds(sentence.match_text)
            source_min_param_name = f"query_source_min_length_{index}"
            source_max_param_name = f"query_source_max_length_{index}"
            params[source_param_name] = sentence.match_text
            params[source_min_param_name] = source_min_length
            params[source_max_param_name] = source_max_length
            value_rows.append(
                f"({index}, 'source', :{source_param_name}, "
                f":{source_min_param_name}, :{source_max_param_name})"
            )
        if (
            sentence.auxiliary_match_text
            and sentence.auxiliary_match_text != sentence.match_text
            and _allow_fuzzy_text(sentence.auxiliary_match_text)
        ):
            auxiliary_param_name = f"query_aux_{index}"
            auxiliary_min_length, auxiliary_max_length = _build_fuzzy_length_bounds(sentence.auxiliary_match_text)
            auxiliary_min_param_name = f"query_aux_min_length_{index}"
            auxiliary_max_param_name = f"query_aux_max_length_{index}"
            params[auxiliary_param_name] = sentence.auxiliary_match_text
            params[auxiliary_min_param_name] = auxiliary_min_length
            params[auxiliary_max_param_name] = auxiliary_max_length
            value_rows.append(
                f"({index}, 'auxiliary', :{auxiliary_param_name}, "
                f":{auxiliary_min_param_name}, :{auxiliary_max_param_name})"
            )

    if not value_rows:
        return [None] * len(prepared_sentences), 0

    use_projection = _should_use_tm_search_projection(db)
    stmt = _build_fuzzy_match_chunk_statement(
        params,
        use_projection=use_projection,
        value_rows=value_rows,
        collection_ids=normalized_collection_ids,
        source_language=normalized_source_language,
        target_language=normalized_target_language,
        search_table=search_table,
    )

    db.execute(
        text(
            "SELECT set_config('pg_trgm.similarity_threshold', CAST(:trigram_limit AS text), true)"
        ),
        {"trigram_limit": trigram_prefilter_threshold},
    )
    _apply_match_statement_timeout(db)
    try:
        rows = db.execute(stmt, params).mappings().all()
    except SQLAlchemyError as exc:
        if (
            use_projection
            and _allow_tm_search_projection_fallback()
            and _is_tm_search_projection_missing_error(exc)
        ):
            logger.warning(
                "tm search projection is enabled but unavailable; falling back to memory_entries: %s",
                exc,
            )
            params = {
                key: value
                for key, value in params.items()
                if not key.startswith("projection_")
                and not key.startswith("projection_collection_id_")
            }
            stmt = _build_fuzzy_match_chunk_statement(
                params,
                use_projection=False,
                value_rows=value_rows,
                collection_ids=normalized_collection_ids,
                source_language=normalized_source_language,
                target_language=normalized_target_language,
            )
            rows = db.execute(stmt, params).mappings().all()
        else:
            raise

    grouped_candidates: dict[int, dict[tuple[str, str], dict]] = {}
    for row in rows:
        if row["source_text"] is None or row["target_text"] is None:
            continue
        query_index = int(row["query_index"])
        candidate_key = (row["entry_id"], row["source_text"], row["target_text"])
        candidate_entry = grouped_candidates.setdefault(query_index, {}).setdefault(
            candidate_key,
            {
                "entry_id": str(row["entry_id"]) if row["entry_id"] else None,
                "collection_id": str(row["collection_id"]) if row["collection_id"] else None,
                "creator_id": str(row["creator_id"]) if row["creator_id"] else None,
                "last_modified_by_id": (
                    str(row["last_modified_by_id"]) if row["last_modified_by_id"] else None
                ),
                "compare_text": row["compare_text"],
                "source_text": row["source_text"],
                "target_text": row["target_text"],
                "collection_name": row["collection_name"],
                "creator_name": row["creator_name"],
                "last_modified_by_name": row["last_modified_by_name"],
                "created_at": row["created_at"].isoformat() if row["created_at"] else None,
                "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
                "source_trigram_score": 0.0,
                "auxiliary_trigram_score": 0.0,
                "source_vector_score": 0.0,
                "auxiliary_vector_score": 0.0,
            },
        )
        if row["query_kind"] == "auxiliary":
            candidate_entry["auxiliary_trigram_score"] = max(
                float(row["trigram_score"]),
                float(candidate_entry["auxiliary_trigram_score"]),
            )
        else:
            candidate_entry["source_trigram_score"] = max(
                float(row["trigram_score"]),
                float(candidate_entry["source_trigram_score"]),
            )

    if _get_tm_vector_weight() > 0 and is_tm_vector_ready(db):
        _merge_vector_candidates(
            db=db,
            prepared_sentences=prepared_sentences,
            grouped_candidates=grouped_candidates,
            collection_ids=collection_ids,
            source_language=source_language,
            target_language=target_language,
        )

    matches: list[ResolvedMatch | None] = []
    for index, sentence in enumerate(prepared_sentences):
        top_candidates = _pick_best_fuzzy_candidates(
            sentence=sentence,
            candidates=list(grouped_candidates.get(index, {}).values()),
            similarity_threshold=similarity_threshold,
            top_n=5,
        )
        if not top_candidates:
            matches.append(None)
            continue

        best_candidate = top_candidates[0]
        # 构建所有候选列表
        tm_candidates = [
            TMMatchCandidate(
                entry_id=c.get("entry_id"),
                collection_id=c.get("collection_id"),
                source_text=c["source_text"],
                target_text=c["target_text"],
                score=round(float(c["score"]), 4),
                diff_html=_build_diff_html(sentence.source_sentence, c["source_text"]),
                collection_name=c.get("collection_name"),
                creator_id=c.get("creator_id"),
                creator_name=c.get("creator_name"),
                last_modified_by_id=c.get("last_modified_by_id"),
                last_modified_by_name=c.get("last_modified_by_name"),
                created_at=c.get("created_at"),
                updated_at=c.get("updated_at"),
            )
            for c in top_candidates
        ]

        matches.append(
            ResolvedMatch(
                status="fuzzy",
                score=round(float(best_candidate["score"]), 4),
                matched_source_text=best_candidate["source_text"],
                matched_collection_name=best_candidate.get("collection_name"),
                matched_creator_name=best_candidate.get("creator_name"),
                matched_created_at=best_candidate.get("created_at"),
                matched_updated_at=best_candidate.get("updated_at"),
                target_text=best_candidate["target_text"],
                tm_candidates=tm_candidates,
            )
        )

    candidate_count = sum(len(candidates) for candidates in grouped_candidates.values())
    return matches, candidate_count


def _merge_vector_candidates(
    db: Session,
    prepared_sentences: list[PreparedSentence],
    grouped_candidates: dict[int, dict[tuple[str, str], dict]],
    collection_ids: list[UUID] | None = None,
    source_language: str | None = None,
    target_language: str | None = None,
) -> None:
    settings = get_settings()
    vector_candidate_limit = max(int(settings.tm_vector_candidate_limit), 1)
    vector_similarity_floor = min(max(float(settings.tm_vector_similarity_floor), 0.0), 1.0)
    vector_dimensions = get_tm_vector_dimensions()
    params = {
        "vector_candidate_limit": vector_candidate_limit,
        "embedding_version": TM_EMBEDDING_VERSION,
        "vector_similarity_floor": vector_similarity_floor,
    }
    value_rows: list[str] = []
    collection_filter_sql = ""
    normalized_collection_ids = _normalize_collection_ids(collection_ids)
    normalized_source_language, normalized_target_language = _normalize_language_pair(
        source_language,
        target_language,
    )
    if normalized_collection_ids:
        collection_param_names: list[str] = []
        for index, collection_id in enumerate(normalized_collection_ids):
            param_name = f"vector_collection_id_{index}"
            params[param_name] = collection_id
            collection_param_names.append(f":{param_name}")
        collection_filter_sql = (
            f" AND tm.collection_id IN ({', '.join(collection_param_names)})"
        )
    language_filter_sql = _build_language_filter_sql(
        params,
        normalized_source_language,
        normalized_target_language,
    )

    for index, sentence in enumerate(prepared_sentences):
        if _allow_fuzzy_text(sentence.match_text):
            source_vector_param_name = f"query_source_vector_{index}"
            params[source_vector_param_name] = build_tm_embedding_literal(
                sentence.match_text,
                dimensions=vector_dimensions,
            )
            value_rows.append(
                f"({index}, 'source', CAST(:{source_vector_param_name} AS vector({vector_dimensions})))"
            )
        if (
            sentence.auxiliary_match_text
            and sentence.auxiliary_match_text != sentence.match_text
            and _allow_fuzzy_text(sentence.auxiliary_match_text)
        ):
            auxiliary_vector_param_name = f"query_aux_vector_{index}"
            params[auxiliary_vector_param_name] = build_tm_embedding_literal(
                sentence.auxiliary_match_text,
                dimensions=vector_dimensions,
            )
            value_rows.append(
                f"({index}, 'auxiliary', "
                f"CAST(:{auxiliary_vector_param_name} AS vector({vector_dimensions})))"
            )

    if not value_rows:
        return

    stmt = text(
        f"""
        WITH input(query_index, query_kind, query_vector) AS (
            VALUES {", ".join(value_rows)}
        )
        SELECT
            input.query_index,
            input.query_kind,
            matched.entry_id,
            matched.collection_id,
            matched.creator_id,
            matched.last_modified_by_id,
            matched.compare_text,
            matched.source_text,
            matched.target_text,
            matched.collection_name,
            matched.creator_name,
            matched.last_modified_by_name,
            matched.created_at,
            matched.updated_at,
            matched.vector_score
        FROM input
        LEFT JOIN LATERAL (
            SELECT
                tm.id AS entry_id,
                tm.collection_id,
                tm.creator_id,
                tm.last_modified_by_id,
                COALESCE(tm.source_normalized, tm.source_text) AS compare_text,
                tm.source_text,
                tm.target_text,
                mb.name AS collection_name,
                COALESCE(u.nickname, u.username) AS creator_name,
                COALESCE(lu.nickname, lu.username) AS last_modified_by_name,
                tm.created_at,
                tm.updated_at,
                1 - (tm.source_embedding <=> input.query_vector) AS vector_score
FROM memory_entries AS tm
            LEFT JOIN memory_bases AS mb ON mb.id = tm.collection_id
            LEFT JOIN users AS u ON u.id = tm.creator_id
            LEFT JOIN users AS lu ON lu.id = tm.last_modified_by_id
            WHERE tm.source_embedding IS NOT NULL
              AND tm.source_embedding_version = :embedding_version
              AND 1 - (tm.source_embedding <=> input.query_vector) >= :vector_similarity_floor
              {collection_filter_sql}
              {language_filter_sql}
            ORDER BY tm.source_embedding <=> input.query_vector ASC, tm.updated_at DESC
            LIMIT :vector_candidate_limit
        ) AS matched ON TRUE
        ORDER BY input.query_index ASC
        """
    )

    try:
        _apply_match_statement_timeout(db)
        rows = db.execute(stmt, params).mappings().all()
    except SQLAlchemyError as exc:
        mark_tm_vector_unavailable(db)
        logger.warning("tm vector recall skipped because query failed: %s", exc)
        return

    for row in rows:
        if row["source_text"] is None or row["target_text"] is None:
            continue
        query_index = int(row["query_index"])
        candidate_key = (row["entry_id"], row["source_text"], row["target_text"])
        candidate_entry = grouped_candidates.setdefault(query_index, {}).setdefault(
            candidate_key,
            {
                "entry_id": str(row["entry_id"]) if row["entry_id"] else None,
                "collection_id": str(row["collection_id"]) if row["collection_id"] else None,
                "creator_id": str(row["creator_id"]) if row["creator_id"] else None,
                "last_modified_by_id": (
                    str(row["last_modified_by_id"]) if row["last_modified_by_id"] else None
                ),
                "compare_text": row["compare_text"] or row["source_text"],
                "source_text": row["source_text"],
                "target_text": row["target_text"],
                "collection_name": row["collection_name"],
                "creator_name": row["creator_name"],
                "last_modified_by_name": row["last_modified_by_name"],
                "created_at": row["created_at"].isoformat() if row["created_at"] else None,
                "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
                "source_trigram_score": 0.0,
                "auxiliary_trigram_score": 0.0,
                "source_vector_score": 0.0,
                "auxiliary_vector_score": 0.0,
            },
        )
        if row["query_kind"] == "auxiliary":
            candidate_entry["auxiliary_vector_score"] = max(
                float(row["vector_score"]),
                float(candidate_entry["auxiliary_vector_score"]),
            )
        else:
            candidate_entry["source_vector_score"] = max(
                float(row["vector_score"]),
                float(candidate_entry["source_vector_score"]),
            )


def _pick_best_fuzzy_candidates(
    sentence: PreparedSentence,
    candidates: list[dict],
    similarity_threshold: float,
    top_n: int = 5,
) -> list[dict]:
    """返回Top N个最佳模糊匹配候选"""
    scored_candidates = []
    allow_vector_boost = not is_short_structural_fragment(sentence.match_text)

    for candidate in candidates:
        compare_text_raw = candidate.get("compare_text") or candidate["source_text"]
        compare_text = normalize_match_text(compare_text_raw) or compare_text_raw
        auxiliary_exact_signal = (
            bool(sentence.auxiliary_match_text)
            and not is_short_structural_fragment(sentence.match_text)
            and compare_text == (normalize_match_text(sentence.auxiliary_match_text) or sentence.auxiliary_match_text)
        )
        source_sequence_score = SequenceMatcher(None, sentence.match_text, compare_text).ratio()
        source_score = _blend_match_score(
            lexical_score=max(float(candidate["source_trigram_score"]), source_sequence_score),
            vector_score=float(candidate.get("source_vector_score") or 0.0) if allow_vector_boost else 0.0,
        )

        auxiliary_score = 0.0
        if sentence.auxiliary_match_text:
            auxiliary_sequence_score = SequenceMatcher(
                None,
                sentence.auxiliary_match_text,
                compare_text,
            ).ratio()
            auxiliary_score = _blend_match_score(
                lexical_score=max(
                    float(candidate["auxiliary_trigram_score"]),
                    auxiliary_sequence_score,
                ),
                vector_score=float(candidate.get("auxiliary_vector_score") or 0.0) if allow_vector_boost else 0.0,
            )

        base_score = max(source_score, auxiliary_score)
        final_score = base_score
        if auxiliary_score > source_score:
            final_score += min(auxiliary_score - source_score, 0.05)
        if auxiliary_exact_signal:
            final_score = min(max(final_score, auxiliary_score), 1.0)
        else:
            final_score = _cap_fuzzy_mismatch_score(final_score, sentence.match_text, compare_text)

        if final_score >= similarity_threshold:
            scored_candidates.append({
                "entry_id": candidate.get("entry_id"),
                "collection_id": candidate.get("collection_id"),
                "creator_id": candidate.get("creator_id"),
                "last_modified_by_id": candidate.get("last_modified_by_id"),
                "source_text": candidate["source_text"],
                "target_text": candidate["target_text"],
                "collection_name": candidate.get("collection_name"),
                "creator_name": candidate.get("creator_name"),
                "last_modified_by_name": candidate.get("last_modified_by_name"),
                "created_at": candidate.get("created_at"),
                "updated_at": candidate.get("updated_at"),
                "score": final_score,
                "base_score": base_score,
                "auxiliary_exact": 1 if auxiliary_exact_signal else 0,
            })

    # 按分数排序，取Top N
    scored_candidates.sort(key=lambda x: (x["auxiliary_exact"], x["score"], x["base_score"]), reverse=True)
    return scored_candidates[:top_n]


def _pick_best_fuzzy_candidate(
    sentence: PreparedSentence,
    candidates: list[dict],
    similarity_threshold: float,
) -> dict | None:
    """返回单个最佳模糊匹配（向后兼容）"""
    top_candidates = _pick_best_fuzzy_candidates(
        sentence, candidates, similarity_threshold, top_n=1
    )
    return top_candidates[0] if top_candidates else None


def _get_trigram_prefilter_threshold(similarity_threshold: float) -> float:
    return min(max(similarity_threshold, 0.01), 0.3)


def _get_fuzzy_match_batch_size() -> int:
    settings = get_settings()
    configured = getattr(
        settings,
        "tm_fuzzy_match_batch_size",
        DEFAULT_FUZZY_MATCH_BATCH_SIZE,
    )
    return min(max(int(configured), 1), EXACT_MATCH_BATCH_SIZE)


def _get_match_statement_timeout_ms() -> int:
    settings = get_settings()
    configured = getattr(settings, "tm_match_statement_timeout_ms", 0)
    return max(int(configured or 0), 0)


@contextmanager
def document_statistics_match_timeout(db: Session):
    """仅在当前统计会话中放宽 TM 超时，结束后恢复事务原配置。"""
    key = "document_statistics_tm_timeout_ms"
    previous_override = db.info.get(key)
    previous_timeout = db.execute(text("SHOW statement_timeout")).scalar_one()
    db.info[key] = get_settings().document_statistics_tm_timeout_ms
    try:
        yield
        # SQL 失败时事务已中止，由调用方回滚，不能再发恢复语句掩盖原异常。
        db.execute(
            text("SELECT set_config('statement_timeout', :timeout_value, true)"),
            {"timeout_value": previous_timeout},
        )
    finally:
        if previous_override is None:
            db.info.pop(key, None)
        else:
            db.info[key] = previous_override


def _apply_match_statement_timeout(db: Session) -> None:
    # 交互式请求已经在精确匹配前设置了更短的事务级限时。
    if getattr(db, "info", {}).get("workbench_match_timeout"):
        return
    timeout_ms = getattr(db, "info", {}).get("document_statistics_tm_timeout_ms")
    if timeout_ms is None:
        timeout_ms = _get_match_statement_timeout_ms()
    if timeout_ms <= 0:
        return
    db.execute(
        text("SELECT set_config('statement_timeout', :timeout_value, true)"),
        {"timeout_value": f"{timeout_ms}ms"},
    )


def _blend_match_score(lexical_score: float, vector_score: float) -> float:
    lexical = min(max(lexical_score, 0.0), 1.0)
    weight = _get_tm_vector_weight()
    if weight <= 0:
        return lexical

    vector = min(max(vector_score, 0.0), 1.0)
    if vector <= 0:
        return lexical

    return max(lexical, (lexical * (1 - weight)) + (vector * weight))


def _get_tm_vector_weight() -> float:
    settings = get_settings()
    if not getattr(settings, "tm_vector_enabled", True):
        return 0.0
    return min(max(float(getattr(settings, "tm_vector_weight", 0.0)), 0.0), 1.0)


def _normalize_collection_ids(collection_ids: list[UUID] | None) -> list[UUID] | None:
    if not collection_ids:
        return None
    return list(dict.fromkeys(collection_ids))


def _normalize_language_pair(
    source_language: str | None,
    target_language: str | None,
) -> tuple[str | None, str | None]:
    normalized_source = (source_language or "").strip() or None
    normalized_target = (target_language or "").strip() or None
    return normalized_source, normalized_target


def _apply_tm_scope_filter(
    stmt,
    collection_ids: list[UUID] | None,
    source_language: str | None,
    target_language: str | None,
):
    if not collection_ids:
        scoped_stmt = stmt
    else:
        scoped_stmt = stmt.where(MemoryEntry.collection_id.in_(collection_ids))
    if source_language:
        scoped_stmt = scoped_stmt.where(MemoryEntry.source_language == source_language)
    if target_language:
        scoped_stmt = scoped_stmt.where(MemoryEntry.target_language == target_language)
    return scoped_stmt


def _build_collection_filter_sql(
    params: dict[str, object],
    collection_ids: list[UUID] | None,
    *,
    alias: str = "tm",
    param_prefix: str = "collection_id",
) -> str:
    if not collection_ids:
        return ""

    collection_param_names: list[str] = []
    for index, collection_id in enumerate(collection_ids):
        param_name = f"{param_prefix}_{index}"
        params[param_name] = collection_id
        collection_param_names.append(f":{param_name}")
    return f" AND {alias}.collection_id IN ({', '.join(collection_param_names)})"


def _build_language_filter_sql(
    params: dict[str, object],
    source_language: str | None,
    target_language: str | None,
    *,
    alias: str = "tm",
    param_prefix: str = "",
) -> str:
    clauses: list[str] = []
    if source_language:
        param_name = f"{param_prefix}source_language"
        params[param_name] = source_language
        clauses.append(f"{alias}.source_language = :{param_name}")
    if target_language:
        param_name = f"{param_prefix}target_language"
        params[param_name] = target_language
        clauses.append(f"{alias}.target_language = :{param_name}")
    if not clauses:
        return ""
    return " AND " + " AND ".join(clauses)


def _should_use_tm_search_projection(db: Session) -> bool:
    settings = get_settings()
    if not getattr(settings, "tm_search_projection_enabled", False):
        return False
    try:
        bind = db.get_bind()
        if bind.dialect.name != "postgresql":
            return False
        cache_key = bind.url.render_as_string(hide_password=True)
        cached = _TM_SEARCH_PROJECTION_AVAILABILITY_CACHE.get(cache_key)
        if cached is not None:
            return cached
        available = bool(
            db.execute(
                text("SELECT to_regclass(:table_name) IS NOT NULL"),
                {"table_name": TM_SEARCH_PROJECTION_TABLE},
            ).scalar()
        )
        _TM_SEARCH_PROJECTION_AVAILABILITY_CACHE[cache_key] = available
        if not available:
            logger.warning(
                "tm search projection is enabled but %s is missing; using memory_entries",
                TM_SEARCH_PROJECTION_TABLE,
            )
        return available
    except SQLAlchemyError as exc:
        logger.warning("tm search projection availability probe failed: %s", exc)
        return False
    except Exception:  # noqa: BLE001
        return False


def _allow_tm_search_projection_fallback() -> bool:
    settings = get_settings()
    return bool(getattr(settings, "tm_search_projection_fallback_enabled", True))


def _is_tm_search_projection_missing_error(exc: SQLAlchemyError) -> bool:
    sqlstate = getattr(getattr(exc, "orig", None), "sqlstate", None)
    if sqlstate in TM_SEARCH_PROJECTION_MISSING_SQLSTATES:
        return True
    message = str(exc).lower()
    return TM_SEARCH_PROJECTION_TABLE in message and (
        "does not exist" in message
        or "undefined table" in message
        or "undefined column" in message
        or "not a table" in message
    )


def _chunked(items: list[T], chunk_size: int) -> list[list[T]]:
    return [items[index : index + chunk_size] for index in range(0, len(items), chunk_size)]


def get_tm_candidates_for_text(
    db: Session,
    source_text: str,
    similarity_threshold: float = 0.6,
    collection_ids: list[UUID] | None = None,
    source_language: str | None = None,
    target_language: str | None = None,
    top_n: int = TM_CANDIDATES_LIMIT,
    exact_fallback: list[TMMatchCandidate] | None = None,
) -> list[TMMatchCandidate]:
    """获取单个文本的TM匹配候选列表"""
    if collection_ids is not None and len(collection_ids) == 0:
        return []

    if not source_text or not source_text.strip():
        return []

    prepared = _prepare_sentences([source_text])
    if not prepared:
        return []

    sentence = prepared[0]

    # 先尝试精确匹配（只使用 source_hash）
    exact_matches_by_hash = _find_exact_matches(
        db,
        [sentence],
        collection_ids=collection_ids,
        source_language=source_language,
        target_language=target_language,
    )

    exact_match = exact_matches_by_hash.get(sentence.source_hash)

    candidates: list[TMMatchCandidate] = []

    # 如果有精确匹配，作为第一个候选
    if exact_match:
        collection_name = None
        if exact_match.collection:
            collection_name = exact_match.collection.name
        creator_name = None
        if exact_match.creator:
            creator_name = exact_match.creator.nickname or exact_match.creator.username
        candidates.append(TMMatchCandidate(
            entry_id=str(exact_match.id),
            collection_id=str(exact_match.collection_id) if exact_match.collection_id else None,
            source_text=exact_match.source_text,
            target_text=exact_match.target_text,
            score=1.0,
            diff_html=_build_diff_html(source_text, exact_match.source_text),
            collection_name=collection_name,
            creator_id=str(exact_match.creator_id) if exact_match.creator_id else None,
            creator_name=creator_name,
            last_modified_by_id=(
                str(exact_match.last_modified_by_id)
                if exact_match.last_modified_by_id
                else None
            ),
            last_modified_by_name=(
                exact_match.last_modified_by.nickname or exact_match.last_modified_by.username
                if exact_match.last_modified_by
                else None
            ),
            created_at=exact_match.created_at.isoformat() if exact_match.created_at else None,
            updated_at=exact_match.updated_at.isoformat() if exact_match.updated_at else None,
        ))

    if exact_fallback is not None:
        exact_fallback.extend(candidates[:top_n])
    if len(candidates) >= top_n:
        return candidates[:top_n]

    # 对于短文本，降低模糊匹配阈值以获得更多候选
    effective_threshold = similarity_threshold
    if len(sentence.match_text) <= 5:
        effective_threshold = min(similarity_threshold, 0.3)

    # 获取模糊匹配候选
    fuzzy_matches, _ = _find_fuzzy_matches(
        db=db,
        prepared_sentences=[sentence],
        similarity_threshold=effective_threshold,
        collection_ids=collection_ids,
        source_language=source_language,
        target_language=target_language,
    )

    if fuzzy_matches and fuzzy_matches[0]:
        fuzzy_match = fuzzy_matches[0]
        # 添加模糊匹配候选
        for candidate in fuzzy_match.tm_candidates:
            # 避免重复（精确匹配已经在列表中）
            if not any(c.source_text == candidate.source_text and c.target_text == candidate.target_text for c in candidates):
                candidates.append(candidate)

    return candidates[:top_n]

