"""多语种 Excel 校对批次。

该模块只处理“表格型 XLSX”：用户显式映射原文列和一个或多个译文列，
每个目标语言仍落到现有 FileRecord/Segment，从而复用工作台、修订和项目同步。
"""
from __future__ import annotations

from app.services.proofreading_context import attach_neighbor_context, pack_readonly_context
from app.services.auto_write_protection import automatic_write_allowed, is_auto_write_protected

import asyncio
import hashlib
import json
import logging
import re
from collections import defaultdict
from copy import copy
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import UUID

from openpyxl import load_workbook
from openpyxl.styles import PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.utils.cell import range_boundaries
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from app.auth import can_access_all_projects

from app.services.workflow_capabilities import is_standalone_proofreading, proofreading_step_id
from app.services.workflow_proofreading import batch_config, eligible_workflow_segments, proofreading_fingerprint
from app.config import get_settings
from app.database import SessionLocal
from app.models import (
    FileRecord,
    Project,
    ProofreadingBatch,
    ProofreadingColumnBinding,
    ProofreadingSegmentBaseline,
    Segment,
    SegmentRevision,
    TermEntry,
    TranslationReviewReport,
    TranslationReviewReportItem,
    User,
)
from app.services.analytics_service import count_source_words, record_translation_metric_event
from app.services.document_storage import save_source_file
from app.services.file_record_service import load_file_record_source, sync_file_record_status
from app.services.glossary_matcher import build_glossary_matches_by_text
from app.services.term_matcher import find_non_overlapping_term_text_matches
from app.services.language_pairs import LANGUAGE_LABELS, normalize_language_code, require_language_pair
from app.services.llm_service import (
    LINE_BREAK_VALIDATION_ERROR_MESSAGE,
    LLMResponseValidationError,
    LLMTranslationTask,
    _decode_line_break_placeholders,
    _encode_line_break_placeholders,
    _line_break_count,
    _validate_translation_output,
    request_chat_completion,
)
from app.services.normalizer import build_source_hash, normalize_text
from app.services.matcher import match_sentences
from app.services.reference_sync_service import attach_project_reference_bases_to_file
from app.services.translation_review.llm_gate import llm_gate

logger = logging.getLogger(__name__)

PROOFREADING_BATCH_SIZE = 20
PROOFREADING_BATCH_CHAR_LIMIT = 24000
PROOFREADING_REVIEW_ATTEMPTS = 2
GENERATION_ERROR_CATEGORY = "generation_error"
GENERATION_ERROR_RESOLVED_STATUS = "resolved"
PROOFREADING_SOURCE = "llm_review"
IMPORTED_TRANSLATION_SOURCE = "imported_translation"

DATABASE_RETRY_MESSAGE = "校对时数据库连接中断，请稍后重试。已保存的校对结果会保留。"


def proofreading_error_message(error: Exception | str) -> str:
    """前端只显示可操作的提示，SQL 和连接详情保留在服务端日志。"""
    message = str(error)
    if isinstance(error, SQLAlchemyError) or any(marker in message for marker in (
        "[SQL:", "sqlalche.me/", "IdleInTransactionSessionTimeout", "idle-in-transaction timeout",
    )):
        return DATABASE_RETRY_MESSAGE
    return message[:1000]


@dataclass(frozen=True)
class _BaselineSnapshot:
    original_target_text: str
    id: UUID
    created_at: datetime


@dataclass(frozen=True)
class _SegmentSnapshot:
    id: UUID


class ProofreadingCanceled(Exception):
    """Raised when a proofreading batch cancel has been requested."""


def _load_batch_config(batch: ProofreadingBatch) -> dict[str, Any]:
    try:
        value = json.loads(batch.config_json or "{}")
    except (TypeError, ValueError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _batch_cancel_requested(db: Session, batch_id: UUID) -> bool:
    row = (
        db.query(ProofreadingBatch.cancel_requested, ProofreadingBatch.status)
        .filter(ProofreadingBatch.id == batch_id)
        .first()
    )
    if row is None:
        return True
    cancel_requested, status = row
    return bool(cancel_requested) or status in {"canceled", "canceling"}


def _refresh_batch_change_stats(db: Session, batch: ProofreadingBatch) -> None:
    current_rows = (
        db.query(ProofreadingSegmentBaseline, Segment)
        .join(Segment, Segment.id == ProofreadingSegmentBaseline.segment_id)
        .filter(ProofreadingSegmentBaseline.batch_id == batch.id)
        .all()
    )
    if batch.batch_kind == "workflow_segments":
        step_id = batch_config(batch).get("workflow_step_id")
        current_rows = [(baseline, segment) for baseline, segment in current_rows if str(segment.workflow_step_id) == step_id]
    batch.changed_segments = sum(
        1
        for baseline, segment in current_rows
        if (segment.target_text or "") != (baseline.original_target_text or "")
    )


def _finalize_canceled_batch(
    db: Session,
    batch: ProofreadingBatch,
    *,
    report: TranslationReviewReport | None = None,
    file_ids: list[UUID] | None = None,
    failed_count: int = 0,
    checked_count: int = 0,
    changed_count: int = 0,
    category_counts: dict[str, int] | None = None,
) -> None:
    for file_id in file_ids or []:
        sync_file_record_status(db, file_id)
    _refresh_batch_change_stats(db, batch)
    batch.failed_segments = max(failed_count, len(get_latest_generation_error_segment_ids(db, batch.id)))
    batch.status = "canceled"
    batch.message = "校对已取消。"
    batch.finished_at = _utcnow_naive()
    if report is not None:
        report.total_segments = checked_count
        report.checked_segments = checked_count
        report.issue_count = changed_count + failed_count
        report.active_issue_count = failed_count
        report.applied_count = changed_count
        report.category_counts = json.dumps(dict(category_counts or {}), ensure_ascii=False)
        report.enabled_categories = json.dumps(sorted(category_counts or {}), ensure_ascii=False)
        report.failed_categories = json.dumps(["generation_error"] if failed_count else [])
        report.status = "canceled"
        report.finished_at = _utcnow_naive()
    db.commit()


_HEADER_LANGUAGE_HINTS: dict[str, str] = {
    "english": "en-US", "英语": "en-US", "英文": "en-US",
    "french": "fr-FR", "法语": "fr-FR", "法文": "fr-FR",
    "german": "de-DE", "德语": "de-DE", "德文": "de-DE",
    "spanish": "es-ES", "西班牙语": "es-ES", "西语": "es-ES",
    "portuguese": "pt-BR", "葡萄牙语": "pt-BR", "葡语": "pt-BR",
    "polish": "pl-PL", "波兰语": "pl-PL",
    "japanese": "ja-JP", "日语": "ja-JP", "日文": "ja-JP",
    "korean": "ko-KR", "韩语": "ko-KR", "韩文": "ko-KR",
    "italian": "it-IT", "意大利语": "it-IT",
    "russian": "ru-RU", "俄语": "ru-RU",
    "chinese": "zh-CN", "中文": "zh-CN",
}


def _cell_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _suggest_language(header: str) -> str | None:
    normalized = normalize_text(header).lower()
    if not normalized:
        return None
    for alias, language in _HEADER_LANGUAGE_HINTS.items():
        if alias in normalized:
            return language
    for code, label in LANGUAGE_LABELS.items():
        if code.lower() in normalized or label.lower() in normalized:
            return code
    for token in re.findall(r"[a-z]{2}(?:-[a-z0-9]{2,4})?", normalized):
        try:
            language = normalize_language_code(token, field_label="语言")
        except ValueError:
            continue
        if language:
            return language
    return None


def _detect_header_row(worksheet: Any) -> int:
    best_row = 1
    best_score = -1
    max_scan = min(int(worksheet.max_row or 1), 20)
    max_col = min(int(worksheet.max_column or 1), 100)
    for row_index in range(1, max_scan + 1):
        values = [_cell_text(worksheet.cell(row=row_index, column=col).value) for col in range(1, max_col + 1)]
        nonempty = [value for value in values if value]
        language_hits = sum(1 for value in nonempty if _suggest_language(value))
        source_hits = sum(1 for value in nonempty if any(token in value.lower() for token in ("原文", "source", "描述")))
        score = len(nonempty) + language_hits * 3 + source_hits * 2
        if score > best_score:
            best_row = row_index
            best_score = score
    return best_row


def _unsafe_sheet_structure_reasons(worksheet: Any) -> list[str]:
    formula_count = sum(
        1
        for row in worksheet.iter_rows()
        for cell in row
        if cell.data_type == "f"
    )
    reasons: list[str] = []
    if formula_count:
        reasons.append(f"包含 {formula_count} 个公式单元格")
    if worksheet.tables:
        reasons.append(f"包含 {len(worksheet.tables)} 个 Excel Table")
    if getattr(getattr(worksheet, "data_validations", None), "dataValidation", None):
        reasons.append("包含数据验证区域")
    if len(getattr(worksheet, "conditional_formatting", [])):
        reasons.append("包含条件格式区域")
    if getattr(worksheet, "_pivots", None):
        reasons.append("包含数据透视表")
    return reasons


def _preserve_workbook_template(workbook: Any) -> bool:
    """有复杂布局时直接保留原始压缩包，校对结果追加到末尾。"""
    return any(
        sheet.merged_cells.ranges or getattr(sheet, "_images", None) or getattr(sheet, "_charts", None)
        for sheet in workbook.worksheets
    )


def preview_workbook(raw_bytes: bytes, filename: str) -> dict[str, Any]:
    if Path(filename).suffix.lower() != ".xlsx":
        raise ValueError("校对工作流一期仅支持 .xlsx 文件。")
    try:
        workbook = load_workbook(BytesIO(raw_bytes), read_only=False, data_only=False)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"无法读取 Excel 文件：{exc}") from exc

    sheets: list[dict[str, Any]] = []
    try:
        for sheet_index, worksheet in enumerate(workbook.worksheets):
            header_row = _detect_header_row(worksheet)
            blocked_reasons = _unsafe_sheet_structure_reasons(worksheet)

            columns: list[dict[str, Any]] = []
            max_col = min(int(worksheet.max_column or 1), 200)
            sample_end = min(int(worksheet.max_row or header_row), header_row + 5)
            for column in range(1, max_col + 1):
                header = _cell_text(worksheet.cell(row=header_row, column=column).value)
                samples = [
                    _cell_text(worksheet.cell(row=row, column=column).value)
                    for row in range(header_row + 1, sample_end + 1)
                ]
                if not header and not any(samples):
                    continue
                columns.append({
                    "index": column,
                    "letter": get_column_letter(column),
                    "header": header,
                    "samples": samples,
                    "suggested_language": _suggest_language(header),
                    "suggested_role": (
                        "source"
                        if any(token in header.lower() for token in ("原文", "source", "英语", "english"))
                        and column == 1
                        else "target" if _suggest_language(header) else "other"
                    ),
                })
            sheets.append({
                "sheet_index": sheet_index,
                "name": worksheet.title,
                "header_row": header_row,
                "max_row": int(worksheet.max_row or 0),
                "max_column": int(worksheet.max_column or 0),
                "columns": columns,
                "header_candidates": [
                    {
                        "row_index": row_index,
                        "values": [
                            _cell_text(worksheet.cell(row=row_index, column=column).value)
                            for column in range(1, max_col + 1)
                        ],
                    }
                    for row_index in range(1, min(int(worksheet.max_row or 1), 20) + 1)
                ],
                "supported": not blocked_reasons,
                "blocked_reasons": blocked_reasons,
                "capability_message": (
                    "可通过双 Excel 位置对齐校对文字并导出独立报告；当前列映射模式暂不支持在此表插入校对列。"
                    if blocked_reasons else (
                        "支持校对；图片和图表不参与处理，原模板保留，校对结果列追加到工作表末尾。"
                        if _preserve_workbook_template(workbook) else "支持同表原文列与译文列校对。"
                    )
                ),
            })
    finally:
        workbook.close()

    return {
        "filename": filename,
        "file_hash": hashlib.sha256(raw_bytes).hexdigest(),
        "sheets": sheets,
    }


def _validate_mapping(workbook: Any, mappings: list[dict[str, Any]], source_language: str) -> list[dict[str, Any]]:
    normalized_mappings: list[dict[str, Any]] = []
    seen_targets: set[tuple[int, int]] = set()
    if not mappings:
        raise ValueError("请至少配置一个工作表和一个译文列。")
    for mapping in mappings:
        sheet_index = int(mapping.get("sheet_index", -1))
        if sheet_index < 0 or sheet_index >= len(workbook.worksheets):
            raise ValueError("工作表索引无效。")
        worksheet = workbook.worksheets[sheet_index]
        header_row = int(mapping.get("header_row", 0))
        source_column = int(mapping.get("source_column", 0))
        if (
            header_row < 1
            or header_row > int(worksheet.max_row or 1)
            or source_column < 1
            or source_column > int(worksheet.max_column or 1)
        ):
            raise ValueError(f"工作表“{worksheet.title}”的表头行或原文列无效。")
        unsafe_reasons = _unsafe_sheet_structure_reasons(worksheet)
        if unsafe_reasons:
            raise ValueError(f"工作表“{worksheet.title}”暂不支持安全插列：{'；'.join(unsafe_reasons)}。")

        targets: list[dict[str, Any]] = []
        seen_languages: set[str] = set()
        for target in mapping.get("targets") or []:
            target_column = int(target.get("target_column", 0))
            if (
                target_column < 1
                or target_column > int(worksheet.max_column or 1)
                or target_column == source_column
            ):
                raise ValueError(f"工作表“{worksheet.title}”的译文列无效。")
            target_language = normalize_language_code(target.get("target_language"), field_label="目标语言")
            if not target_language:
                raise ValueError("每个译文列都必须选择目标语言。")
            require_language_pair(source_language, target_language)
            if target_language in seen_languages:
                raise ValueError(f"工作表“{worksheet.title}”中同一目标语言只能映射一列。")
            binding_key = (sheet_index, target_column)
            if binding_key in seen_targets:
                raise ValueError("同一个译文列不能重复映射。")
            seen_languages.add(target_language)
            seen_targets.add(binding_key)
            targets.append({"target_column": target_column, "target_language": target_language})
        if not targets:
            raise ValueError(f"工作表“{worksheet.title}”至少需要一个译文列。")
        if int(worksheet.max_column or 1) + sum(1 for index, _ in seen_targets if index == sheet_index) > 16384:
            raise ValueError(f"工作表“{worksheet.title}”没有空间追加校对列。")
        normalized_mappings.append({
            "sheet_index": sheet_index,
            "header_row": header_row,
            "source_column": source_column,
            "targets": targets,
        })
    return normalized_mappings


def create_batch_from_workbook(
    db: Session,
    *,
    project: Project,
    current_user: User,
    raw_bytes: bytes,
    filename: str,
    source_language: str,
    mappings: list[dict[str, Any]],
) -> ProofreadingBatch:
    source_language = normalize_language_code(source_language, field_label="源语言") or ""
    if not source_language:
        raise ValueError("请选择源语言。")
    if not is_standalone_proofreading(project):
        raise ValueError("只有“校对”工作流项目可以创建多语种校对批次。")
    workbook = load_workbook(BytesIO(raw_bytes), read_only=False, data_only=False)
    try:
        normalized_mappings = _validate_mapping(workbook, mappings, source_language)
        batch = ProofreadingBatch(
            project_id=project.id,
            created_by_id=current_user.id,
            filename=filename,
            file_hash=hashlib.sha256(raw_bytes).hexdigest(),
            source_language=source_language,
            batch_kind="xlsx_columns",
            workflow_stage="proofreading",
            status="ready",
            progress=0,
            message="已完成列映射，等待开始校对。",
            config_json=json.dumps({"mappings": normalized_mappings}, ensure_ascii=False),
        )
        db.add(batch)
        db.flush()

        target_languages = list(dict.fromkeys(
            target["target_language"]
            for mapping in normalized_mappings
            for target in mapping["targets"]
        ))
        file_records: dict[str, FileRecord] = {}
        filename_path = Path(filename)
        for target_language in target_languages:
            language_filename = f"{filename_path.stem} - {target_language}{filename_path.suffix}"
            file_record = FileRecord(
                project_id=project.id,
                filename=language_filename,
                file_hash=batch.file_hash,
                status="in_progress",
                document_parse_mode="full",
                document_parse_options=json.dumps({"xlsx_mode": "proofread", "proofreading_batch_id": str(batch.id)}, ensure_ascii=False),
                creator_id=current_user.id,
                deadline=project.deadline,
                access_level=project.access_level,
                source_language=source_language,
                target_language=target_language,
            )
            db.add(file_record)
            db.flush()
            save_source_file(file_record.id, language_filename, raw_bytes)
            attach_project_reference_bases_to_file(db, file_record)
            file_records[target_language] = file_record

        total_segments = 0
        skipped_segments = 0
        first_step = proofreading_step_id(project)
        preserve_template = _preserve_workbook_template(workbook)
        output_columns = {
            (sheet_index, target_column): int(workbook.worksheets[sheet_index].max_column or 1) + offset
            for sheet_index in {mapping["sheet_index"] for mapping in normalized_mappings}
            for offset, target_column in enumerate(sorted(
                target["target_column"]
                for mapping in normalized_mappings if mapping["sheet_index"] == sheet_index
                for target in mapping["targets"]
            ), start=1)
        }
        for mapping in normalized_mappings:
            worksheet = workbook.worksheets[mapping["sheet_index"]]
            header_row = mapping["header_row"]
            source_column = mapping["source_column"]
            source_header = _cell_text(worksheet.cell(row=header_row, column=source_column).value)
            for target in sorted(mapping["targets"], key=lambda item: item["target_column"]):
                target_column = target["target_column"]
                target_language = target["target_language"]
                file_record = file_records[target_language]
                target_header = _cell_text(worksheet.cell(row=header_row, column=target_column).value)
                binding = ProofreadingColumnBinding(
                    batch_id=batch.id,
                    file_record_id=file_record.id,
                    sheet_index=mapping["sheet_index"],
                    sheet_name=worksheet.title,
                    header_row=header_row,
                    source_column=source_column,
                    target_column=target_column,
                    output_column=(
                        output_columns[(mapping["sheet_index"], target_column)]
                        if preserve_template else target_column + 1
                    ),
                    source_header=source_header,
                    target_header=target_header,
                    target_language=target_language,
                )
                db.add(binding)
                db.flush()

                sequence_index = db.query(Segment).filter(Segment.file_record_id == file_record.id).count()
                for row_index in range(header_row + 1, int(worksheet.max_row or header_row) + 1):
                    source_text = _cell_text(worksheet.cell(row=row_index, column=source_column).value)
                    if not source_text:
                        continue
                    original_target = _cell_text(worksheet.cell(row=row_index, column=target_column).value)
                    if not original_target:
                        skipped_segments += 1
                    sentence_id = f"proof-{mapping['sheet_index'] + 1}-{row_index}-{source_column}-{target_column}"
                    metadata = {
                        "proofreading_batch_id": str(batch.id),
                        "proofreading_binding_id": str(binding.id),
                        "sheet_index": mapping["sheet_index"],
                        "sheet_name": worksheet.title,
                        "source_cell_ref": f"{get_column_letter(source_column)}{row_index}",
                        "target_cell_ref": f"{get_column_letter(target_column)}{row_index}",
                        "original_target_text": original_target,
                    }
                    segment = Segment(
                        file_record_id=file_record.id,
                        workflow_step_id=first_step,
                        sentence_id=sentence_id,
                        source_text=source_text,
                        source_hash=build_source_hash(source_text),
                        display_text=source_text,
                        target_text=original_target,
                        status="none",
                        source=IMPORTED_TRANSLATION_SOURCE if original_target else "none",
                        source_word_count=count_source_words(source_text),
                        block_type="table_cell",
                        block_index=mapping["sheet_index"],
                        row_index=row_index - 1,
                        cell_index=target_column - 1,
                        sequence_index=sequence_index,
                        display_index=sequence_index,
                        segment_metadata=json.dumps(metadata, ensure_ascii=False),
                    )
                    db.add(segment)
                    db.flush()
                    db.add(ProofreadingSegmentBaseline(
                        batch_id=batch.id,
                        binding_id=binding.id,
                        segment_id=segment.id,
                        sheet_index=mapping["sheet_index"],
                        row_index=row_index,
                        source_cell_ref=metadata["source_cell_ref"],
                        target_cell_ref=metadata["target_cell_ref"],
                        original_target_text=original_target,
                    ))
                    sequence_index += 1
                    total_segments += 1

        batch.total_segments = total_segments
        batch.skipped_segments = skipped_segments
        project.status = "in_progress"
        db.commit()
        db.refresh(batch)
        return batch
    except Exception:
        db.rollback()
        raise
    finally:
        workbook.close()


def _safe_json_array(content: str) -> list[dict[str, Any]]:
    cleaned = re.sub(r"```(?:json)?|```", "", content or "").strip()
    match = re.search(r"\[.*\]", cleaned, re.S)
    if match:
        cleaned = match.group(0)
    try:
        value = json.loads(cleaned)
    except (TypeError, ValueError):
        return []
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _validate_target_language_script(text_value: str, target_language: str) -> None:
    """拦截明显输出成错误文字系统的结果；拉丁语种的细分仍由提示词与人工复核保证。"""
    letters = re.findall(r"[A-Za-z\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af\u0400-\u04ff\u0600-\u06ff]", text_value)
    if len(letters) < 3:
        return
    language_base = target_language.split("-", 1)[0].lower()
    patterns = {
        "zh": r"[\u3400-\u9fff]",
        "ja": r"[\u3040-\u30ff\u3400-\u9fff]",
        "ko": r"[\uac00-\ud7af]",
        "ru": r"[\u0400-\u04ff]",
        "uk": r"[\u0400-\u04ff]",
        "ar": r"[\u0600-\u06ff]",
        "fa": r"[\u0600-\u06ff]",
        "ur": r"[\u0600-\u06ff]",
    }
    expected_pattern = patterns.get(language_base)
    if expected_pattern and not re.search(expected_pattern, text_value):
        raise LLMResponseValidationError("LLM 输出未使用目标语言对应的文字系统。")
    if not expected_pattern:
        non_latin = len(re.findall(r"[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af\u0400-\u04ff\u0600-\u06ff]", text_value))
        latin = len(re.findall(r"[A-Za-z]", text_value))
        if non_latin >= 3 and non_latin > latin:
            raise LLMResponseValidationError("LLM 输出疑似不是所选目标语言。")


def _pack_groups(groups: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    batches: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    current_chars = 0
    for group in groups:
        item_chars = (
            len(group["source_text"])
            + sum(len(value) for value in group["variants"])
            + len(json.dumps(group.get("term_references", []), ensure_ascii=False))
            + len(json.dumps(group.get("glossary_references", []), ensure_ascii=False))
            + len(json.dumps(group.get("tm_reference", {}), ensure_ascii=False))
            + len(json.dumps(group.get("readonly_context", []), ensure_ascii=False))
            + 200
        )
        if current and (len(current) >= PROOFREADING_BATCH_SIZE or current_chars + item_chars > PROOFREADING_BATCH_CHAR_LIMIT):
            batches.append(current)
            current = []
            current_chars = 0
        current.append(group)
        current_chars += item_chars
    if current:
        batches.append(current)
    return batches


def _parse_uuid_values(values: list[Any] | None) -> list[UUID]:
    result: list[UUID] = []
    for value in values if isinstance(values, list) else []:
        try:
            result.append(UUID(str(value)))
        except (TypeError, ValueError):
            continue
    return list(dict.fromkeys(result))


def _parse_uuid_list(raw_value: str | None) -> list[UUID]:
    try:
        values = json.loads(raw_value or "[]")
    except (TypeError, ValueError):
        return []
    return _parse_uuid_values(values)


def _build_term_matches_by_text(
    db: Session,
    source_texts: list[str],
    term_base_ids: list[UUID],
    *,
    source_language: str,
    target_language: str,
    max_matches_per_segment: int = 12,
) -> dict[str, list[dict[str, str]]]:
    unique_source_texts = [text for text in dict.fromkeys(source_texts) if normalize_text(text)]
    normalized_base_ids = list(dict.fromkeys(term_base_ids))
    if not unique_source_texts or not normalized_base_ids:
        return {}
    query = db.query(TermEntry).filter(TermEntry.term_base_id.in_(normalized_base_ids))
    if source_language:
        query = query.filter(TermEntry.source_language == source_language)
    if target_language:
        query = query.filter(TermEntry.target_language == target_language)
    entries = query.all()
    if not entries:
        return {}
    priority_by_base_id = {base_id: index for index, base_id in enumerate(normalized_base_ids)}
    prepared: list[TermEntry] = []
    seen_keys: set[tuple[UUID, str]] = set()
    for entry in sorted(
        entries,
        key=lambda item: (
            priority_by_base_id.get(item.term_base_id, len(priority_by_base_id)),
            -len(normalize_text(item.source_text)),
        ),
    ):
        source_text = normalize_text(entry.source_text)
        target_text = normalize_text(entry.target_text)
        if not source_text or not target_text:
            continue
        key = (entry.term_base_id, source_text.lower())
        if key in seen_keys:
            continue
        seen_keys.add(key)
        prepared.append(entry)
    result: dict[str, list[dict[str, str]]] = {}
    for source_text in unique_source_texts:
        matched = find_non_overlapping_term_text_matches(
            source_text,
            prepared,
            lambda item: item.source_text,
            case_sensitive=False,
        )
        deduped: list[dict[str, str]] = []
        seen_pairs: set[tuple[str, str]] = set()
        for hit in matched:
            src = normalize_text(hit.item.source_text)
            tgt = normalize_text(hit.item.target_text)
            pair = (src.lower(), tgt)
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            deduped.append({"source_text": src, "target_text": tgt})
            if len(deduped) >= max_matches_per_segment:
                break
        if deduped:
            result[source_text] = deduped
    return result


def _attach_reference_context(
    db: Session,
    file_record: FileRecord,
    groups: list[dict[str, Any]],
    *,
    source_language: str,
    target_language: str,
    term_base_ids_override: list[UUID] | None = None,
    glossary_base_ids_override: list[UUID] | None = None,
) -> None:
    source_texts = [group["source_text"] for group in groups]
    term_base_ids = (
        list(dict.fromkeys(term_base_ids_override))
        if term_base_ids_override is not None
        else _parse_uuid_list(getattr(file_record, "term_base_ids", "[]"))
    )
    if term_base_ids:
        term_matches_by_text = _build_term_matches_by_text(
            db,
            source_texts,
            term_base_ids,
            source_language=source_language,
            target_language=target_language,
        )
        for group in groups:
            group["term_references"] = term_matches_by_text.get(group["source_text"], [])

    glossary_ids = (
        list(dict.fromkeys(glossary_base_ids_override))
        if glossary_base_ids_override is not None
        else _parse_uuid_list(getattr(file_record, "glossary_base_ids", "[]"))
    )
    if glossary_ids:
        matches_by_text = build_glossary_matches_by_text(
            db,
            source_texts,
            glossary_ids,
            source_language=source_language,
            target_language=target_language,
        )
        for group in groups:
            group["glossary_references"] = [
                {"source_text": item.source_text, "target_text": item.target_text, "note": item.note}
                for item in matches_by_text.get(group["source_text"], [])
            ]

    collection_ids = _parse_uuid_list(getattr(file_record, "collection_ids_json", "[]"))
    if collection_ids:
        try:
            tm_results = match_sentences(
                db,
                source_texts,
                float(getattr(file_record, "tm_match_threshold", 0.8) or 0.8),
                collection_ids=collection_ids,
                source_language=source_language,
                target_language=target_language,
                include_fuzzy=True,
            )
        except Exception as exc:  # noqa: BLE001 - TM 不可用不应阻断校对
            logger.warning("proofreading TM lookup failed file=%s: %s", file_record.id, exc)
            return
        for group, match in zip(groups, tm_results):
            if match.status != "none" and normalize_text(match.target_text):
                group["tm_reference"] = {
                    "source_text": match.matched_source_text or group["source_text"],
                    "target_text": match.target_text,
                    "score": round(float(match.score or 0), 4),
                }


def _build_prompt(
    groups: list[dict[str, Any]],
    source_language: str,
    target_language: str,
    rules_text: str,
    user_instructions: str = "",
) -> str:
    context = pack_readonly_context(groups)
    # 上下文与待校对项使用相同换行编码，防止模型误解版式换行。
    for item in context["readonly_context"]:
        for field in ("source_text", "target_text"):
            item[field] = _encode_line_break_placeholders(item[field])
    logger.info("proofreading context items=%s chars=%s", len(context["readonly_context"]),
                len(json.dumps(context, ensure_ascii=False)))
    items = []
    for seq, group in enumerate(groups):
        variants = "\n".join(
            f"    - {_encode_line_break_placeholders(value)}" for value in group["variants"]
        )
        merged_terms: list[dict[str, Any]] = []
        seen_terms: set[tuple[str, str]] = set()
        for item in (*group.get("term_references", []), *group.get("glossary_references", [])):
            key = (str(item.get("source_text") or "").strip().lower(), str(item.get("target_text") or "").strip())
            if not key[0] or not key[1] or key in seen_terms:
                continue
            seen_terms.add(key)
            merged_terms.append(item)
        glossary = "\n".join(
            f"    - {item['source_text']} → {item['target_text']}"
            for item in merged_terms
        )
        tm_reference = group.get("tm_reference")
        references = ""
        if glossary:
            references += f"\n  术语库命中（必须保持）：\n{glossary}"
        if tm_reference:
            references += (
                "\n  TM 参考（仅供参考，不得直接覆盖现有译文）："
                f"\n    - {tm_reference['source_text']} → {tm_reference['target_text']}"
            )
        source_label = (
            "（译文侧新增，无对应原文；只检查目标语表达，不判断翻译准确性）"
            if group.get("translation_only") else _encode_line_break_placeholders(group["source_text"])
        )
        items.append(
            f"[{seq}] <sid={group['sid']}>\n"
            f"  原文：{source_label}\n"
            f"  现有译文候选：\n{variants}{references}"
        )
    rules = rules_text.strip() or "准确、自然、简洁；保留数字、占位符、标签和专有名词；结合各句段上下文保持术语一致。"
    user_rules = user_instructions.strip()
    user_section = f"\n【本批次用户校对要求】\n{user_rules}\n" if user_rules else ""
    return (
        f"源语言：{source_language}\n目标语言：{target_language}\n"
        f"【项目/系统校对规则】\n{rules}\n{user_section}\n"
        "请为每组原文及现有译文候选生成一个唯一、完整的校对版译文。只输出 JSON 数组，顺序和 sid 必须保持不变。\n"
        "字段：seq、sid、reviewed_target_text、changed、reason、category、confidence。"
        "reason 必须使用简体中文，便于中文审校人员复核；category 使用简短的问题类别。"
        "confidence 只能是 high/medium/low。不得省略任何输入项。\n\n"
        "对于标记为‘译文侧新增、无对应原文’的项目，只校对目标语语法、术语、流畅度和格式，"
        "不得补写、删减或声称核验了翻译准确性。\n\n"
        "版式换行在原文和译文中以 ⟦LB_1⟧、⟦LB_2⟧ 等占位符表示。reviewed_target_text 必须在与现有译文相同的位置"
        "原样保留全部 ⟦LB_n⟧ 占位符（数量和顺序一致），不得改写为真实换行、删除或合并；"
        "若现有译文不含占位符，则输出也不得包含。\n\n"
        + "只读参考 readonly_context 仅用于理解上下文，禁止为参考项返回修改。"
        + "仅返回 editable_items 中列出的 sid，不能用 seq 替代 sid。\n"
        + json.dumps(context, ensure_ascii=False) + "\n\neditable_items：\n"
        + "\n\n".join(items)
    )


def _validate_reviewed_text(
    group: dict[str, Any],
    text_value: str,
    *,
    source_language: str,
    target_language: str,
) -> None:
    """校验校对结果。

    校对对象是已有译文，其版式换行可能与原文不同（如多行原文被译成一段），
    因此换行以现有译文为准，而不是套用翻译链路“与原文换行数相同”的规则。
    """
    try:
        _validate_translation_output(
            LLMTranslationTask(
                sentence_id=group["sid"],
                status="none",
                source_text=group["source_text"],
                source_language=source_language,
                target_language=target_language,
            ),
            text_value,
        )
    except LLMResponseValidationError as exc:
        if str(exc) != LINE_BREAK_VALIDATION_ERROR_MESSAGE:
            raise
    _validate_target_language_script(text_value, target_language)
    expected_breaks = {_line_break_count(value.strip()) for value in group["variants"]}
    actual_breaks = _line_break_count(text_value)
    if expected_breaks and actual_breaks not in expected_breaks:
        expected_text = "/".join(str(value) for value in sorted(expected_breaks))
        raise LLMResponseValidationError(
            f"校对译文的换行数（{actual_breaks}）与现有译文（{expected_text}）不一致，"
            "请按 ⟦LB_n⟧ 占位符原样保留换行。"
        )


async def _review_group_batch(
    groups: list[dict[str, Any]],
    *,
    source_language: str,
    target_language: str,
    rules_text: str,
    user_instructions: str = "",
    provider: str,
    model: str | None,
) -> tuple[dict[str, dict[str, Any]], str, str]:
    """校对一批原文组。

    返回 sid -> 结果。个别项校验失败时不拖累整批：失败项以 {"error": 原因} 返回，
    仅在整批都没拿到模型响应时才抛出异常。第二轮只重试尚未成功的项。
    """
    results: dict[str, dict[str, Any]] = {}
    errors: dict[str, str] = {}
    pending = list(groups)
    request_error = "LLM 返回格式无效。"
    got_completion = False
    actual_provider = provider
    actual_model = model or ""

    for attempt in range(PROOFREADING_REVIEW_ATTEMPTS):
        if not pending:
            break
        prompt = _build_prompt(pending, source_language, target_language, rules_text, user_instructions)
        hint = ""
        if attempt:
            previous_errors = "; ".join(
                dict.fromkeys(errors.get(group["sid"]) or request_error for group in pending)
            )
            hint = f"\n\n上次错误：{previous_errors}，请修正后重试。"
        messages = [
            {"role": "system", "content": "你是资深本地化校对专家。严格返回 JSON，不要解释。"},
            {"role": "user", "content": prompt + hint},
        ]
        try:
            async with llm_gate():
                completion = await request_chat_completion(
                    messages=messages,
                    provider=provider,
                    model_override=model,
                    temperature=0,
                    allow_fallback=provider == "auto",
                )
        except Exception as exc:  # noqa: BLE001
            request_error = str(exc)
            continue
        got_completion = True
        actual_provider = completion.provider
        actual_model = completion.model
        pending_by_sid = {group["sid"]: group for group in pending}
        for item in _safe_json_array(completion.content):
            sid = str(item.get("sid") or "")
            group = pending_by_sid.get(sid)
            if group is None:
                logger.warning("ignored proofreading result outside editable whitelist sid=%s", sid)
                continue
            text_value = _decode_line_break_placeholders(str(item.get("reviewed_target_text") or "")).strip()
            try:
                _validate_reviewed_text(
                    group,
                    text_value,
                    source_language=source_language,
                    target_language=target_language,
                )
            except LLMResponseValidationError as exc:
                errors[sid] = str(exc)
                continue
            confidence = str(item.get("confidence") or "medium").lower()
            if confidence not in {"high", "medium", "low"}:
                confidence = "medium"
            results[sid] = {
                "reviewed_target_text": text_value,
                "changed": item["changed"] if isinstance(item.get("changed"), bool) else None,
                "reason": str(item.get("reason") or "")[:1000],
                "category": str(item.get("category") or "校对改写")[:40],
                "confidence": confidence,
            }
            errors.pop(sid, None)
        pending = [group for group in pending if group["sid"] not in results]

    if not got_completion:
        raise ValueError(request_error)
    for group in pending:
        results[group["sid"]] = {"error": errors.get(group["sid"]) or "模型未返回该项的有效校对结果。"}
    return results, actual_provider, actual_model


def get_latest_generation_error_segment_ids(db: Session, batch_id: UUID) -> set[UUID]:
    """返回批次内仍未解决的生成失败句段。

    失败项在被后续任意一轮成功处理时会置为 resolved，因此“仅重试失败项”或被取消的
    部分运行不会让更早的失败记录丢失。
    """
    return {
        segment_id
        for (segment_id,) in (
            db.query(TranslationReviewReportItem.segment_id)
            .join(TranslationReviewReport, TranslationReviewReport.id == TranslationReviewReportItem.report_id)
            .filter(
                TranslationReviewReport.proofreading_batch_id == batch_id,
                TranslationReviewReportItem.category_key == GENERATION_ERROR_CATEGORY,
                TranslationReviewReportItem.status == "open",
                TranslationReviewReportItem.segment_id.is_not(None),
            )
            .all()
        )
        if segment_id is not None
    }


def _add_generation_error_items(
    db: Session,
    batch: ProofreadingBatch,
    report: TranslationReviewReport,
    groups: list[dict[str, Any]],
    error_text: str,
) -> int:
    count = 0
    for group in groups:
        for baseline, segment in group["segments"]:
            db.add(TranslationReviewReportItem(
                report_id=report.id,
                project_id=batch.project_id,
                file_record_id=segment.file_record_id,
                segment_id=segment.id,
                sentence_id=segment.sentence_id,
                file_name=segment.file_record.filename,
                display_index=segment.display_index,
                sequence_index=segment.sequence_index,
                category_key=GENERATION_ERROR_CATEGORY,
                severity="error",
                origin="ai",
                source_text=segment.source_text,
                target_text=baseline.original_target_text,
                reason=error_text,
                confidence="low",
                apply_mode="manual",
                locate_status="invalid",
                original_target_text=baseline.original_target_text,
                applied=False,
                status="open",
                block_index=segment.block_index,
                row_index=segment.row_index,
                cell_index=segment.cell_index,
            ))
            count += 1
    return count


def _resolve_generation_errors(db: Session, segment_ids: list[UUID], *, keep_report_id: UUID) -> None:
    if not segment_ids:
        return
    db.query(TranslationReviewReportItem).filter(
        TranslationReviewReportItem.segment_id.in_(segment_ids),
        TranslationReviewReportItem.category_key == GENERATION_ERROR_CATEGORY,
        TranslationReviewReportItem.status == "open",
        TranslationReviewReportItem.report_id != keep_report_id,
    ).update({"status": GENERATION_ERROR_RESOLVED_STATUS}, synchronize_session=False)


async def generate_batch(
    db: Session,
    batch: ProofreadingBatch,
    *,
    current_user: User | None,
    provider: str = "auto",
    model: str | None = None,
    user_instructions: str = "",
    retry_scope: str = "all",
) -> None:
    batch_id = batch.id
    actor_id = current_user.id if current_user else None
    source_language = batch.source_language
    if _batch_cancel_requested(db, batch_id):
        _finalize_canceled_batch(db, batch)
        return

    batch.status = "running"
    batch.progress = 1
    batch.message = "正在整理校对句段与只读上下文。"
    batch.error_message = ""
    db.commit()

    failed_segment_ids = (
        get_latest_generation_error_segment_ids(db, batch.id)
        if retry_scope == "failed_only"
        else set()
    )

    workflow_mode = batch.batch_kind == "workflow_segments"
    restricted_mode = workflow_mode or not can_access_all_projects(current_user)
    generation = batch_config(batch).get("generation", {})
    requested_ids = generation.get("segment_ids")
    if retry_scope == "failed_only" and requested_ids is not None:
        # 排队前已按失败记录、权限和内容指纹筛选；也包含中断而未形成失败报告的句段。
        failed_segment_ids.update(UUID(value) for value in requested_ids)
    allowed_ids = {UUID(value) for value in requested_ids} if requested_ids is not None else None
    if restricted_mode:
        eligible_ids = {segment.id for segment in eligible_workflow_segments(db, batch, current_user)}
        allowed_ids = eligible_ids if allowed_ids is None else allowed_ids & eligible_ids

    bindings = (
        db.query(ProofreadingColumnBinding)
        .filter(ProofreadingColumnBinding.batch_id == batch.id)
        .order_by(ProofreadingColumnBinding.target_language, ProofreadingColumnBinding.sheet_index, ProofreadingColumnBinding.target_column)
        .all()
    )
    file_ids = list(dict.fromkeys(binding.file_record_id for binding in bindings))
    report = TranslationReviewReport(
        project_id=batch.project_id,
        created_by_id=current_user.id if current_user else batch.created_by_id,
        scope="proofreading_batch",
        report_mode="proofread_generate",
        proofreading_batch_id=batch.id,
        file_ids=json.dumps([str(value) for value in file_ids]),
        total_files=len(file_ids),
        provider=provider,
        model=model or "",
        status="running",
        progress="{}",
        category_counts="{}",
        file_counts="{}",
        failed_categories="[]",
        # 显式记录微秒级时间，避免数据库 transaction timestamp 让连续重试并列，
        # 从而错误地把上一轮失败报告识别为“最新一轮”。
        created_at=_utcnow_naive(),
    )
    db.add(report)
    db.flush()

    rules_text = batch.project.translation_rules or ""
    changed_count = 0
    failed_count = 0
    checked_count = 0
    category_counts: dict[str, int] = defaultdict(int)

    bindings_by_language: dict[str, list[ProofreadingColumnBinding]] = defaultdict(list)
    for binding in bindings:
        bindings_by_language[binding.target_language].append(binding)

    total_groups = 0
    skipped_protected_ids = set()
    loaded_versions: dict[UUID, int] = {}
    grouped_by_language: dict[str, list[dict[str, Any]]] = {}
    for target_language, language_bindings in bindings_by_language.items():
        if _batch_cancel_requested(db, batch_id):
            _finalize_canceled_batch(
                db,
                batch,
                report=report,
                file_ids=file_ids,
                failed_count=failed_count,
                checked_count=checked_count,
                changed_count=changed_count,
                category_counts=category_counts,
            )
            return
        binding_ids = [binding.id for binding in language_bindings]
        rows = (
            db.query(ProofreadingSegmentBaseline, Segment)
            .join(Segment, Segment.id == ProofreadingSegmentBaseline.segment_id)
            .filter(ProofreadingSegmentBaseline.binding_id.in_(binding_ids))
            .order_by(ProofreadingSegmentBaseline.sheet_index, ProofreadingSegmentBaseline.row_index)
            .all()
        )
        from app.routers.api import _filter_writable_segments
        context_readable_ids = set()
        for context_file_id in {s.file_record_id for _, s in rows}:
            context_file = db.get(FileRecord, context_file_id)
            context_readable_ids.update(s.id for s in _filter_writable_segments(
                db, context_file, current_user, [s for _, s in rows if s.file_record_id == context_file_id],
            ))
        groups_by_id: dict[str, dict[str, Any]] = {}
        for baseline, segment in rows:
            if is_auto_write_protected(segment):
                if current_user and (can_access_all_projects(current_user) or segment.id in context_readable_ids):
                    skipped_protected_ids.add(segment.id)
                continue
            if allowed_ids is not None and segment.id not in allowed_ids:
                continue
            if retry_scope == "failed_only" and segment.id not in failed_segment_ids:
                continue
            candidate_text = segment.target_text or ""
            if not normalize_text(candidate_text) or segment.status == "confirmed":
                continue
            loaded_versions[segment.id] = int(segment.version or 1)
            try:
                segment_metadata = json.loads(segment.segment_metadata or "{}")
            except (TypeError, ValueError, json.JSONDecodeError):
                segment_metadata = {}
            group = groups_by_id.setdefault(str(segment.id), {
                "sid": str(segment.id),
                "source_text": segment.source_text,
                "file_record_id": segment.file_record_id,
                "variants": [],
                "segments": [],
                "translation_only": bool(segment_metadata.get("translation_only")),
            })
            if candidate_text not in group["variants"]:
                group["variants"].append(candidate_text)
            # 跨模型调用只保留普通值，不能保留会隐式访问数据库的 ORM 对象。
            group["segments"].append((
                _BaselineSnapshot(baseline.original_target_text, baseline.id, baseline.created_at), _SegmentSnapshot(segment.id),
            ))
        groups = list(groups_by_id.values())
        attach_neighbor_context(db, rows, groups, current_user)
        generation_config = batch_config(batch).get("generation")
        term_override = (
            _parse_uuid_values(generation_config.get("term_base_ids"))
            if isinstance(generation_config, dict) and isinstance(generation_config.get("term_base_ids"), list)
            else None
        )
        glossary_override = (
            _parse_uuid_values(generation_config.get("glossary_base_ids"))
            if isinstance(generation_config, dict) and isinstance(generation_config.get("glossary_base_ids"), list)
            else None
        )
        for reference_file_id in dict.fromkeys(group["file_record_id"] for group in groups):
            file_record = db.get(FileRecord, reference_file_id)
            file_groups = [group for group in groups if group["file_record_id"] == reference_file_id]
            if file_record:
                _attach_reference_context(
                    db, file_record, file_groups,
                    source_language=batch.source_language,
                    target_language=target_language,
                    term_base_ids_override=term_override,
                    glossary_base_ids_override=glossary_override,
                )
        grouped_by_language[target_language] = groups
        total_groups += len(groups)

    config = batch_config(batch)
    config["skipped_protected_segments"] = len(skipped_protected_ids)
    batch.config_json = json.dumps(config, ensure_ascii=False)
    processed_groups = 0
    for target_language, groups in grouped_by_language.items():
        for packed in _pack_groups(groups):
            if _batch_cancel_requested(db, batch_id):
                _finalize_canceled_batch(
                    db,
                    batch,
                    report=report,
                    file_ids=file_ids,
                    failed_count=failed_count,
                    checked_count=checked_count,
                    changed_count=changed_count,
                    category_counts=category_counts,
                )
                return
            packed_segment_ids = [segment.id for group in packed for _, segment in group["segments"]]
            # 先持久化报告并归还连接，再等待模型；commit 后仅使用快照参数，
            # 避免 expire_on_commit 的隐式读取重新开启一个长时间闲置的事务。
            db.commit()
            request_error = None
            try:
                results, actual_provider, actual_model = await _review_group_batch(
                    packed,
                    source_language=source_language,
                    target_language=target_language,
                    rules_text=rules_text,
                    user_instructions=user_instructions,
                    provider=provider,
                    model=model,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("proofreading batch=%s language=%s group failed", batch_id, target_language, exc_info=True)
                request_error = proofreading_error_message(exc)

            # 模型调用结束后在新事务中读取并锁定当前句段，继续校验人工编辑和权限。
            current_segments = {
                segment.id: segment for segment in db.query(Segment).filter(
                    Segment.id.in_(packed_segment_ids),
                ).order_by(Segment.id).with_for_update().populate_existing().all()
            }
            current_baselines = {baseline.id: baseline for baseline in db.query(ProofreadingSegmentBaseline).filter(
                ProofreadingSegmentBaseline.segment_id.in_(packed_segment_ids),
            ).populate_existing().all()}
            skipped_protected_ids.update(s.id for s in current_segments.values() if is_auto_write_protected(s))
            for group in packed:
                group["segments"] = [
                    (current_baselines[baseline.id], current_segments[segment.id]) for baseline, segment in group["segments"]
                    if baseline.id in current_baselines and current_baselines[baseline.id].created_at == baseline.created_at
                    and segment.id in current_segments
                    and int(current_segments[segment.id].version or 1) == loaded_versions.get(segment.id)
                    and current_segments[segment.id].status != "confirmed"
                    and automatic_write_allowed(current_segments[segment.id], entrypoint="proofreading_writeback")
                ]

            if restricted_mode:
                if current_user is not None:
                    db.refresh(current_user)
                live_ids = {segment.id for segment in eligible_workflow_segments(db, batch, current_user)}
                for group in packed:
                    group["segments"] = [(baseline, segment) for baseline, segment in group["segments"]
                                         if segment.id in live_ids and int(segment.version or 1) == loaded_versions.get(segment.id)]
            if _batch_cancel_requested(db, batch_id):
                _finalize_canceled_batch(db, batch, report=report, file_ids=file_ids,
                                         failed_count=failed_count, checked_count=checked_count,
                                         changed_count=changed_count, category_counts=category_counts)
                return

            if request_error is not None:
                packed_failed_count = _add_generation_error_items(db, batch, report, packed, request_error)
                failed_count += packed_failed_count
                category_counts[GENERATION_ERROR_CATEGORY] += packed_failed_count
                processed_groups += len(packed)
                batch.progress = min(99, round(processed_groups / max(total_groups, 1) * 100))
                batch.message = f"{target_language} 部分句段校对失败，继续处理其余内容。"
                db.commit()
                continue

            report.provider = actual_provider
            report.model = actual_model
            failed_groups = [group for group in packed if "error" in (results.get(group["sid"]) or {"error": ""})]
            for group in failed_groups:
                error_text = proofreading_error_message((results.get(group["sid"]) or {}).get("error") or "模型未返回该项的有效校对结果。")
                group_failed_count = _add_generation_error_items(db, batch, report, [group], error_text)
                failed_count += group_failed_count
                category_counts[GENERATION_ERROR_CATEGORY] += group_failed_count
            if failed_groups:
                batch.message = f"{target_language} 部分句段校对失败，继续处理其余内容。"

            resolved_segment_ids: list[UUID] = []
            for group in packed:
                result = results.get(group["sid"])
                if not result or "error" in result:
                    continue
                reviewed_text = result["reviewed_target_text"]
                for baseline, segment in group["segments"]:
                    if is_auto_write_protected(segment) or segment.status == "confirmed" or int(segment.version or 1) != loaded_versions.get(segment.id):
                        continue
                    resolved_segment_ids.append(segment.id)
                    before_text = segment.target_text or ""
                    checked_count += 1
                    segment.source = PROOFREADING_SOURCE
                    segment.llm_provider = actual_provider
                    segment.llm_model = actual_model
                    segment.last_modified_by_id = actor_id
                    # 无需修改也属于成功校对；指纹必须记录模型写回后的内容。
                    baseline.reviewed_at = _utcnow_naive()
                    if before_text == reviewed_text:
                        baseline.reviewed_fingerprint = proofreading_fingerprint(segment, baseline)
                        continue
                    segment.target_text = reviewed_text
                    baseline.reviewed_fingerprint = proofreading_fingerprint(segment, baseline)
                    segment.target_html = None
                    segment.version = int(segment.version or 1) + 1
                    segment.last_modified_by_id = actor_id
                    db.add(SegmentRevision(
                        file_record_id=segment.file_record_id,
                        segment_id=segment.id,
                        sentence_id=segment.sentence_id,
                        before_text=before_text,
                        after_text=reviewed_text,
                        source=PROOFREADING_SOURCE,
                        status="pending",
                        author_id=actor_id,
                    ))
                    record_translation_metric_event(
                        db,
                        segment=segment,
                        before_text=before_text,
                        after_text=reviewed_text,
                        source=PROOFREADING_SOURCE,
                        current_user=current_user,
                    )
                    category = result["category"] or "校对改写"
                    category_counts[category] += 1
                    db.add(TranslationReviewReportItem(
                        report_id=report.id,
                        project_id=batch.project_id,
                        file_record_id=segment.file_record_id,
                        segment_id=segment.id,
                        sentence_id=segment.sentence_id,
                        file_name=segment.file_record.filename,
                        display_index=segment.display_index,
                        sequence_index=segment.sequence_index,
                        category_key=category,
                        severity="warning",
                        origin="ai",
                        source_text=segment.source_text,
                        target_text=before_text,
                        suggested_target_text=reviewed_text,
                        reason=result["reason"],
                        confidence=result["confidence"],
                        apply_mode="full",
                        locate_status="ok",
                        original_target_text=before_text,
                        applied=True,
                        applied_at=_utcnow_naive(),
                        status="applied",
                        block_index=segment.block_index,
                        row_index=segment.row_index,
                        cell_index=segment.cell_index,
                    ))
                    changed_count += 1
            _resolve_generation_errors(db, resolved_segment_ids, keep_report_id=report.id)
            processed_groups += len(packed)
            batch.progress = min(99, round(processed_groups / max(total_groups, 1) * 100))
            if not failed_groups:
                batch.message = f"正在校对 {target_language}。"
            report.progress = json.dumps({"overall_percent": batch.progress, "target_language": target_language}, ensure_ascii=False)
            db.commit()

    for file_id in file_ids:
        sync_file_record_status(db, file_id)
    _refresh_batch_change_stats(db, batch)
    failed_ids = get_latest_generation_error_segment_ids(db, batch.id)
    unresolved_failed_count = db.query(Segment).filter(
        Segment.id.in_(failed_ids), Segment.auto_write_protection != "protected",
    ).count() if failed_ids else 0
    config = batch_config(batch)
    config["skipped_protected_segments"] = len(skipped_protected_ids)
    batch.config_json = json.dumps(config, ensure_ascii=False)
    batch.failed_segments = unresolved_failed_count
    batch.progress = 100
    batch.status = "partial_failed" if unresolved_failed_count else "completed"
    batch.message = "校对部分完成。" if unresolved_failed_count else "校对完成，可复核或导出。"
    if not total_groups:
        batch.message = f"没有需要校对的句段，已跳过 {len(skipped_protected_ids)} 条受保护译文。"
    batch.finished_at = _utcnow_naive()
    report.total_segments = checked_count
    report.checked_segments = checked_count
    report.issue_count = changed_count + failed_count
    report.active_issue_count = failed_count
    report.applied_count = changed_count
    report.category_counts = json.dumps(dict(category_counts), ensure_ascii=False)
    report.enabled_categories = json.dumps(sorted(category_counts), ensure_ascii=False)
    report.failed_categories = json.dumps(["generation_error"] if failed_count else [])
    report.status = (
        "partial_failed"
        if failed_count and checked_count
        else "failed"
        if failed_count
        else "completed"
    )
    report.finished_at = _utcnow_naive()
    db.commit()


def run_generate_batch(
    batch_id: UUID,
    current_user_id: UUID | None,
    provider: str,
    model: str | None,
    user_instructions: str = "",
    retry_scope: str = "all",
    run_id: str | None = None,
) -> None:
    with SessionLocal() as db:
        query = db.query(ProofreadingBatch).filter(ProofreadingBatch.id == batch_id)
        if run_id is not None:
            query = query.with_for_update().populate_existing()
        batch = query.first()
        if not batch:
            return
        # 排队取消后可能立即启动新一轮；旧后台回调不得认领新一轮任务。
        if run_id is not None and (
            batch_config(batch).get("generation", {}).get("run_id") != run_id or batch.status != "queued"
        ):
            return
        if _batch_cancel_requested(db, batch.id):
            _finalize_canceled_batch(db, batch)
            return
        current_user = db.query(User).filter(User.id == current_user_id).first() if current_user_id else None
        try:
            asyncio.run(generate_batch(
                db,
                batch,
                current_user=current_user,
                provider=provider,
                model=model,
                user_instructions=user_instructions,
                retry_scope=retry_scope,
            ))
        except ProofreadingCanceled:
            batch = db.query(ProofreadingBatch).filter(ProofreadingBatch.id == batch_id).first()
            if batch and batch.status not in {"canceled"}:
                _finalize_canceled_batch(db, batch)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            batch = db.query(ProofreadingBatch).filter(ProofreadingBatch.id == batch_id).first()
            if batch:
                if getattr(batch, "cancel_requested", False) or batch.status in {"canceling", "canceled"}:
                    _finalize_canceled_batch(db, batch)
                    return
                _refresh_batch_change_stats(db, batch)
                batch.status = "failed"
                batch.error_message = proofreading_error_message(exc)
                batch.message = "校对失败。"
                batch.finished_at = _utcnow_naive()
                db.query(TranslationReviewReport).filter(
                    TranslationReviewReport.proofreading_batch_id == batch_id,
                    TranslationReviewReport.status.in_(["queued", "running"]),
                ).update({"status": "failed", "error_message": batch.error_message,
                          "finished_at": batch.finished_at}, synchronize_session=False)
                db.commit()
            logger.exception("proofreading generation failed batch_id=%s", batch_id)


def export_batch_xlsx(db: Session, batch: ProofreadingBatch) -> tuple[bytes, str]:
    bindings = (
        db.query(ProofreadingColumnBinding)
        .filter(ProofreadingColumnBinding.batch_id == batch.id)
        .order_by(ProofreadingColumnBinding.sheet_index, ProofreadingColumnBinding.target_column.desc())
        .all()
    )
    if not bindings:
        raise ValueError("校对批次没有可导出的列映射。")
    source_record = db.query(FileRecord).filter(FileRecord.id == bindings[0].file_record_id).first()
    raw_bytes = load_file_record_source(source_record) if source_record else None
    if not raw_bytes:
        raise ValueError("原始 Excel 文件缺失。")
    workbook = load_workbook(BytesIO(raw_bytes), read_only=False, data_only=False)
    try:
        if _preserve_workbook_template(workbook):
            from app.services.proofreading_xlsx_template import append_proofreading_columns

            columns = []
            for binding in bindings:
                header = binding.target_header or f"{LANGUAGE_LABELS.get(binding.target_language, binding.target_language)}译文"
                baseline_rows = (
                    db.query(ProofreadingSegmentBaseline, Segment)
                    .join(Segment, Segment.id == ProofreadingSegmentBaseline.segment_id)
                    .filter(ProofreadingSegmentBaseline.binding_id == binding.id)
                    .all()
                )
                columns.append({
                    "sheet_index": binding.sheet_index,
                    "target_column": binding.target_column,
                    "header_row": binding.header_row,
                    "header": f"{header}（校对版）",
                    "values": {baseline.row_index: segment.target_text or "" for baseline, segment in baseline_rows},
                })
            content = append_proofreading_columns(raw_bytes, workbook, columns)
            return content, f"{Path(batch.filename).stem}_校对版.xlsx"
        for binding in bindings:
            worksheet = workbook.worksheets[binding.sheet_index]
            insert_at = binding.target_column + 1
            worksheet.insert_cols(insert_at, 1)
            source_letter = get_column_letter(binding.target_column)
            output_letter = get_column_letter(insert_at)
            source_dimension = worksheet.column_dimensions[source_letter]
            output_dimension = worksheet.column_dimensions[output_letter]
            output_dimension.width = source_dimension.width
            output_dimension.hidden = source_dimension.hidden
            output_dimension.bestFit = source_dimension.bestFit

            for row_index in range(1, int(worksheet.max_row or 1) + 1):
                source_cell = worksheet.cell(row=row_index, column=binding.target_column)
                output_cell = worksheet.cell(row=row_index, column=insert_at)
                if source_cell.has_style:
                    output_cell._style = copy(source_cell._style)  # noqa: SLF001 - openpyxl 的公开复制惯例
                output_cell.number_format = source_cell.number_format
                output_cell.alignment = copy(source_cell.alignment)
                output_cell.protection = copy(source_cell.protection)

            header = binding.target_header or f"{LANGUAGE_LABELS.get(binding.target_language, binding.target_language)}译文"
            worksheet.cell(row=binding.header_row, column=insert_at).value = f"{header}（校对版）"
            baseline_rows = (
                db.query(ProofreadingSegmentBaseline, Segment)
                .join(Segment, Segment.id == ProofreadingSegmentBaseline.segment_id)
                .filter(ProofreadingSegmentBaseline.binding_id == binding.id)
                .all()
            )
            for baseline, segment in baseline_rows:
                output_cell = worksheet.cell(row=baseline.row_index, column=insert_at)
                output_cell.value = segment.target_text or ""
                if (segment.target_text or "") != (baseline.original_target_text or ""):
                    changed_font = copy(output_cell.font)
                    changed_font.color = "FF0563C1"
                    changed_font.bold = True
                    output_cell.font = changed_font
                    output_cell.fill = PatternFill(fill_type="solid", fgColor="FFDDEBFF")

            if worksheet.auto_filter.ref:
                min_col, min_row, max_col, max_row = range_boundaries(worksheet.auto_filter.ref)
                if insert_at <= max_col:
                    max_col += 1
                worksheet.auto_filter.ref = f"{get_column_letter(min_col)}{min_row}:{get_column_letter(max_col)}{max_row}"

        output = BytesIO()
        workbook.save(output)
    finally:
        workbook.close()
    filename_path = Path(batch.filename)
    return output.getvalue(), f"{filename_path.stem}_校对版.xlsx"


def run_export_batch(batch_id: UUID) -> None:
    with SessionLocal() as db:
        batch = db.query(ProofreadingBatch).filter(ProofreadingBatch.id == batch_id).first()
        if not batch:
            return
        batch.export_status = "running"
        batch.export_progress = 10
        batch.export_error_message = ""
        db.commit()
        try:
            if getattr(batch, "batch_kind", "xlsx_columns") == "document_pair":
                from app.services.document_alignment.export import export_document_pair_xlsx
                content, filename = export_document_pair_xlsx(db, batch)
            else:
                content, filename = export_batch_xlsx(db, batch)
            export_dir = Path(get_settings().file_storage_dir) / "proofreading_exports"
            export_dir.mkdir(parents=True, exist_ok=True)
            output_path = export_dir / f"{batch.id}.xlsx"
            temporary_path = export_dir / f"{batch.id}.tmp"
            temporary_path.write_bytes(content)
            temporary_path.replace(output_path)
            batch.export_status = "completed"
            batch.export_progress = 100
            batch.export_filename = filename
            batch.export_path = str(output_path)
            db.commit()
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            batch = db.query(ProofreadingBatch).filter(ProofreadingBatch.id == batch_id).first()
            if batch:
                batch.export_status = "failed"
                batch.export_progress = 0
                batch.export_error_message = str(exc)
                db.commit()
            logger.exception("proofreading export failed batch_id=%s", batch_id)


def load_exported_batch(batch: ProofreadingBatch) -> tuple[bytes, str]:
    if batch.export_status != "completed" or not batch.export_path:
        raise ValueError("校对版 Excel 尚未生成完成。")
    path = Path(batch.export_path)
    if not path.is_file():
        raise ValueError("校对版 Excel 文件已失效，请重新生成。")
    return path.read_bytes(), batch.export_filename or f"{Path(batch.filename).stem}_校对版.xlsx"


def serialize_batch(db: Session, batch: ProofreadingBatch) -> dict[str, Any]:
    from app.services.document_alignment.export import target_revision_export_available

    bindings = (
        db.query(ProofreadingColumnBinding)
        .filter(ProofreadingColumnBinding.batch_id == batch.id)
        .order_by(ProofreadingColumnBinding.sheet_index, ProofreadingColumnBinding.target_column)
        .all()
    )
    config = _load_batch_config(batch)
    generation = config.get("generation") if isinstance(config.get("generation"), dict) else {}
    latest_report = (
        db.query(TranslationReviewReport)
        .filter(TranslationReviewReport.proofreading_batch_id == batch.id)
        .order_by(TranslationReviewReport.created_at.desc())
        .first()
    )
    latest_llm_segment = (
        db.query(Segment)
        .join(ProofreadingSegmentBaseline, ProofreadingSegmentBaseline.segment_id == Segment.id)
        .filter(
            ProofreadingSegmentBaseline.batch_id == batch.id,
            Segment.llm_provider.is_not(None),
            Segment.source == PROOFREADING_SOURCE,
        )
        .order_by(Segment.updated_at.desc())
        .first()
    )
    actual_provider = (
        latest_llm_segment.llm_provider
        if latest_llm_segment and latest_llm_segment.llm_provider
        else latest_report.provider if latest_report else ""
    )
    actual_model = (
        latest_llm_segment.llm_model
        if latest_llm_segment and latest_llm_segment.llm_model
        else latest_report.model if latest_report else ""
    )
    bound_file_ids = list(dict.fromkeys(binding.file_record_id for binding in bindings))
    bound_files = (
        db.query(FileRecord).filter(FileRecord.id.in_(bound_file_ids)).all()
        if bound_file_ids
        else []
    )
    if isinstance(generation.get("term_base_ids"), list):
        effective_term_base_ids = [str(uid) for uid in _parse_uuid_values(generation.get("term_base_ids"))]
    else:
        effective_term_base_ids = [
            str(uid)
            for uid in dict.fromkeys(
                uid
                for file_record in bound_files
                for uid in _parse_uuid_list(getattr(file_record, "term_base_ids", "[]"))
            )
        ]
    if isinstance(generation.get("glossary_base_ids"), list):
        effective_glossary_base_ids = [str(uid) for uid in _parse_uuid_values(generation.get("glossary_base_ids"))]
    else:
        effective_glossary_base_ids = [
            str(uid)
            for uid in dict.fromkeys(
                uid
                for file_record in bound_files
                for uid in _parse_uuid_list(getattr(file_record, "glossary_base_ids", "[]"))
            )
        ]
    return {
        "id": str(batch.id),
        "pair_format": "xlsx" if config.get("pair_format") == "xlsx" else "document",
        "project_id": str(batch.project_id),
        "filename": batch.filename,
        "source_language": batch.source_language,
        "target_language": getattr(batch, "target_language", ""),
        "batch_kind": getattr(batch, "batch_kind", "xlsx_columns"),
        "alignment_status": getattr(batch, "alignment_status", "not_applicable"),
        "workflow_stage": getattr(batch, "workflow_stage", "not_applicable"),
        "target_revision_export_available": target_revision_export_available(batch),
        "status": batch.status,
        "progress": batch.progress,
        "message": batch.message,
        "error_message": proofreading_error_message(batch.error_message),
        "cancel_requested": bool(getattr(batch, "cancel_requested", False)),
        "total_segments": batch.total_segments,
        "changed_segments": batch.changed_segments,
        "skipped_protected_segments": int(config.get("skipped_protected_segments", 0)),
        "skipped_segments": batch.skipped_segments,
        "failed_segments": batch.failed_segments,
        "export_status": batch.export_status,
        "export_progress": batch.export_progress,
        "export_error_message": batch.export_error_message,
        "export_filename": batch.export_filename,
        "created_at": batch.created_at.isoformat() if batch.created_at else None,
        "finished_at": batch.finished_at.isoformat() if batch.finished_at else None,
        "generation_settings": {
            "provider": str(generation.get("provider") or "auto"),
            "model": str(generation.get("model") or ""),
            "user_instructions": str(generation.get("user_instructions") or ""),
            "actual_provider": str(actual_provider or ""),
            "actual_model": str(actual_model or ""),
            "term_base_ids": effective_term_base_ids,
            "glossary_base_ids": effective_glossary_base_ids,
        },
        "bindings": [
            {
                "id": str(binding.id),
                "file_record_id": str(binding.file_record_id),
                "sheet_index": binding.sheet_index,
                "sheet_name": binding.sheet_name,
                "header_row": binding.header_row,
                "source_column": binding.source_column,
                "target_column": binding.target_column,
                "output_column": binding.output_column,
                "source_header": binding.source_header,
                "target_header": binding.target_header,
                "target_language": binding.target_language,
            }
            for binding in bindings
        ],
    }
