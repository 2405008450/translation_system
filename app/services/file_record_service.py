import hashlib
from app.services.docx_segmentation import new_import_options
from app.services.auto_write_protection import automatic_write_allowed, set_auto_write_protection

import json
import logging
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import case, event, func, insert, or_, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    DocumentAlignmentPair,
    DocumentAlignmentUnit,
    FileRecord,
    FileSegmentStats,
    ProofreadingBatch,
    ProofreadingColumnBinding,
    ProofreadingSegmentBaseline,
    Segment,
    TranslationMemory,
    User,
)
from app.services.document_storage import (
    delete_source_file,
    load_source_file,
    resolve_source_file_path,
    save_source_file,
    save_source_file_from_path,
)
from app.services.document_statistics import (
    normalize_document_statistics,
    serialize_document_statistics,
)
from app.services.document_workspace import (
    DOCUMENT_PARSE_MODE_FULL,
    normalize_document_parse_options,
    normalize_document_parse_mode,
    parse_docx_workspace,
)
from app.services.analytics_service import count_source_words, record_translation_metric_event
from app.services.automatic_numbering import (
    is_word_document_filename,
    strip_segment_automatic_numbering_prefix,
)
from app.services.normalizer import build_source_hash, normalize_text
from app.services.revision_service import create_revision
from app.services.segment_status import apply_segment_status, resolve_unconfirmed_segment_status
from app.services.task_file_service import build_task_workspace

logger = logging.getLogger(__name__)

# 支持通过 DOCX 专用流程处理的扩展名
_DOCX_EXTENSIONS = {".docx"}
_WORKSPACE_SOURCE_BYTES_KEY = "_source_bytes"
_WORKSPACE_SOURCE_FILENAME_KEY = "_source_filename"
# 分批写入保持事务活跃，并限制待入库对象的数量；由调用方统一提交。
_SEGMENT_INSERT_BATCH_SIZE = 1000

# 运行中的校对批次不随文件删除联动清理，避免中断后台任务；可先取消再手动删除。
_ACTIVE_PROOFREADING_STATUSES = {"aligning", "queued", "running", "canceling"}
_ACTIVE_EXPORT_STATUSES = {"queued", "running"}


SEGMENT_ORDERING = (
    # 新导入文档的 sequence_index 是解析器按 Word 阅读顺序生成的权威位置。
    # 必须先按它排序，否则嵌套表格的较大 block_index 会把表格内容排到
    # 同一外层单元格的后续段落之后，造成句段编号跳跃和分页错位。
    case((Segment.sequence_index >= 0, 0), else_=1).asc(),
    Segment.sequence_index.asc(),
    # 历史数据的 sequence_index 为 -1；这时继续按结构坐标稳定回退。
    Segment.block_index.asc(),
    Segment.row_index.asc().nullsfirst(),
    Segment.cell_index.asc().nullsfirst(),
    Segment.sentence_id.asc(),
)

# 双文档校对的 block/row/cell 分别来自原文和译文两份独立文档，不能互相比较。
# 其唯一权威顺序是对齐物化时写入的 sequence_index（即 alignment pair order）。
DOCUMENT_PAIR_SEGMENT_ORDERING = (
    case((Segment.sequence_index >= 0, 0), else_=1).asc(),
    Segment.sequence_index.asc(),
    Segment.sentence_id.asc(),
)

PPTX_SEGMENT_ORDERING = (
    case((Segment.sequence_index >= 0, 0), else_=1).asc(),
    Segment.sequence_index.asc(),
    Segment.sentence_id.asc(),
    Segment.block_index.asc(),
    Segment.row_index.asc().nullsfirst(),
    Segment.cell_index.asc().nullsfirst(),
)

_PENDING_SOURCE_FILES_KEY = "pending_source_files"


@dataclass
class SegmentUpdateConflict:
    sentence_id: str
    current_version: int
    attempted_version: int | None
    current_target_text: str
    current_source: str | None = None
    current_updated_at: datetime | None = None
    current_last_modified_by_id: UUID | None = None
    resolution: str = "conflict"


@dataclass
class SegmentBatchUpdateResult:
    updated_count: int
    updated_segments: list[Segment]
    conflicts: list[SegmentUpdateConflict]


@event.listens_for(Session, "after_commit")
def _clear_committed_source_files(session: Session) -> None:
    session.info.pop(_PENDING_SOURCE_FILES_KEY, None)


@event.listens_for(Session, "after_rollback")
def _cleanup_rolled_back_source_files(session: Session) -> None:
    pending_source_files = session.info.pop(_PENDING_SOURCE_FILES_KEY, [])
    for file_record_id, filename in pending_source_files:
        try:
            delete_source_file(file_record_id, filename)
        except Exception:
            logger.warning(
                "failed to cleanup rolled back source file file_record_id=%s filename=%s",
                file_record_id,
                filename,
                exc_info=True,
            )


def _remember_pending_source_file(db: Session, file_record_id: UUID, filename: str) -> None:
    pending_source_files = db.info.setdefault(_PENDING_SOURCE_FILES_KEY, [])
    pending_source_files.append((file_record_id, filename))


def calculate_file_record_progress(total_segments: int, translated_segments: int) -> int:
    if total_segments <= 0:
        return 0
    if translated_segments >= total_segments:
        return 100
    if translated_segments <= 0:
        return 0
    return min(99, int(translated_segments / total_segments * 100))


def resolve_file_record_status(
    current_status: str | None,
    total_segments: int,
    translated_segments: int,
) -> str:
    status = current_status or "draft"
    if status == "error":
        return status
    if total_segments > 0:
        if translated_segments >= total_segments:
            return "completed"
        return "in_progress"
    return status


def get_file_record_segment_counts(db: Session, file_record_id: UUID) -> tuple[int, int]:
    total_segments, translated_segments = (
        db.query(
            func.count(Segment.id),
            func.count(case((Segment.status == "confirmed", 1))),
        )
        .filter(Segment.file_record_id == file_record_id)
        .one()
    )
    return int(total_segments or 0), int(translated_segments or 0)


def get_file_segment_status_counts(db: Session, file_record_id: UUID) -> tuple[int, int]:
    """读取文件的 (总句段数, 已确认数)。优先读触发器维护的统计表，缺行时回退实时计数。"""
    stats_row = (
        db.query(FileSegmentStats.total, FileSegmentStats.confirmed_count)
        .filter(FileSegmentStats.file_record_id == file_record_id)
        .first()
    )
    if stats_row is not None:
        return int(stats_row.total or 0), int(stats_row.confirmed_count or 0)
    row = (
        db.query(
            func.count(Segment.id),
            func.count(case((Segment.status == "confirmed", 1))),
        )
        .filter(Segment.file_record_id == file_record_id)
        .one()
    )
    return int(row[0] or 0), int(row[1] or 0)


def sync_file_record_status(db: Session, file_record_id: UUID) -> str | None:
    db.flush()
    total_segments, translated_segments = get_file_segment_status_counts(db, file_record_id)
    if total_segments <= 0:
        row = db.query(FileRecord.status).filter(FileRecord.id == file_record_id).first()
        return row[0] if row else None

    next_status = "completed" if translated_segments >= total_segments else "in_progress"
    result = db.execute(
        update(FileRecord)
        .where(FileRecord.id == file_record_id)
        .values(
            status=case(
                (FileRecord.status == "error", FileRecord.status),
                else_=next_status,
            )
        )
        .returning(FileRecord.status)
        .execution_options(synchronize_session="fetch")
    )
    return result.scalar_one_or_none()


def _count_filled_targets(items: list[dict]) -> int:
    return sum(1 for item in items if item.get("target_text", "") != "")


def _count_confirmed_segments(items: list[dict]) -> int:
    return sum(1 for item in items if item.get("status") == "confirmed")


def get_segment_ordering_for_file_record(file_record: FileRecord | None):
    if file_record is not None:
        raw_options = file_record.document_parse_options
        try:
            parse_options = json.loads(raw_options or "{}") if isinstance(raw_options, str) else raw_options or {}
        except (TypeError, ValueError, json.JSONDecodeError):
            parse_options = {}
        if isinstance(parse_options, dict) and parse_options.get("alignment_mode") == "document_pair":
            return DOCUMENT_PAIR_SEGMENT_ORDERING
    if file_record is not None and Path(file_record.filename or "").suffix.lower() == ".pptx":
        return PPTX_SEGMENT_ORDERING
    return SEGMENT_ORDERING


def refresh_segment_display_indexes(db: Session, file_record: FileRecord) -> None:
    """按文档权威顺序重建整个文件的持久化 display_index（一条 UPDATE）。

    供导入、拆分/合并等结构变更后调用；常规译文保存不需要。
    """
    ordered = (
        db.query(
            Segment.id.label("id"),
            (func.row_number().over(order_by=get_segment_ordering_for_file_record(file_record)) - 1).label("rn"),
        )
        .filter(Segment.file_record_id == file_record.id)
        .subquery()
    )
    db.execute(
        update(Segment)
        .where(Segment.id == ordered.c.id, Segment.display_index != ordered.c.rn)
        .values(display_index=ordered.c.rn)
        .execution_options(synchronize_session=False)
    )
    # 让 ORM 中已加载的句段在下次访问时取到新序号。
    for obj in list(db.identity_map.values()):
        if isinstance(obj, Segment) and obj.file_record_id == file_record.id:
            db.expire(obj, ["display_index"])


def _record_initial_translation_events(db: Session, segments: list[Segment]) -> None:
    for segment in segments:
        if not (segment.target_text or "").strip():
            continue
        record_translation_metric_event(
            db,
            segment=segment,
            before_text="",
            after_text=segment.target_text,
            source=segment.source,
            event_key=f"initial:{segment.id}",
            created_at=segment.created_at,
        )


def _insert_initial_segment_batch(db: Session, segments: list[Segment]) -> None:
    if not segments:
        return
    # 使用多行 INSERT，并取回默认 ID、创建时间，供初始翻译事件使用。
    # 所有行使用一致的列集合，避免有无记忆库保护的句段被拆成逐条 SQL。
    rows = []
    for segment in segments:
        row = {key: value for key, value in vars(segment).items() if key != "_sa_instance_state"}
        row.setdefault("auto_write_protection", "none")
        row.setdefault("auto_write_protection_reason", None)
        row.setdefault("auto_write_protection_updated_at", None)
        row.setdefault("auto_write_protection_updated_by_id", None)
        row.setdefault("version", 1)
        rows.append(row)
    inserted = db.scalars(
        insert(Segment).returning(Segment),
        rows,
        execution_options={"render_nulls": True},
    ).all()
    _record_initial_translation_events(db, inserted)
    db.flush()


def _hash_file_path(source_path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(source_path).open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def create_file_record_with_segments(
    db: Session,
    raw_bytes: bytes,
    filename: str,
    similarity_threshold: float = 0.6,
    workspace_data: dict | None = None,
    collection_ids: list[UUID] | None = None,
    source_language: str | None = None,
    target_language: str | None = None,
    document_parse_mode: str = DOCUMENT_PARSE_MODE_FULL,
    document_parse_options: dict[str, object] | str | None = None,
) -> FileRecord:
    file_hash = hashlib.sha256(raw_bytes).hexdigest()
    document_parse_mode = normalize_document_parse_mode(document_parse_mode)
    document_parse_options = normalize_document_parse_options(
        new_import_options(document_parse_options, filename, source_language), document_parse_mode
    )

    if workspace_data is None:
        workspace_data = build_task_workspace(
            db=db,
            raw_bytes=raw_bytes,
            filename=filename,
            similarity_threshold=similarity_threshold,
            collection_ids=collection_ids,
            source_language=source_language,
            target_language=target_language,
            document_parse_mode=document_parse_mode,
            document_parse_options=document_parse_options,
        )

    return _create_file_record_from_workspace(
        db=db,
        filename=filename,
        file_hash=file_hash,
        workspace_data=workspace_data,
        raw_bytes=raw_bytes,
        document_parse_mode=document_parse_mode,
        document_parse_options=document_parse_options,
    )


def create_file_record_with_segments_from_path(
    db: Session,
    source_path: str | Path,
    filename: str,
    similarity_threshold: float = 0.6,
    workspace_data: dict | None = None,
    collection_ids: list[UUID] | None = None,
    source_language: str | None = None,
    target_language: str | None = None,
    document_parse_mode: str = DOCUMENT_PARSE_MODE_FULL,
    document_parse_options: dict[str, object] | str | None = None,
) -> FileRecord:
    """从磁盘路径创建文件记录，全程不物化完整源文件。"""

    path = Path(source_path)
    file_hash = _hash_file_path(path)
    document_parse_mode = normalize_document_parse_mode(document_parse_mode)
    document_parse_options = normalize_document_parse_options(
        new_import_options(document_parse_options, filename, source_language), document_parse_mode
    )
    if workspace_data is None:
        workspace_data = build_task_workspace(
            db=db,
            raw_bytes=None,
            source_path=path,
            filename=filename,
            similarity_threshold=similarity_threshold,
            collection_ids=collection_ids,
            source_language=source_language,
            target_language=target_language,
            document_parse_mode=document_parse_mode,
            document_parse_options=document_parse_options,
        )

    return _create_file_record_from_workspace(
        db=db,
        filename=filename,
        file_hash=file_hash,
        workspace_data=workspace_data,
        source_path=path,
        document_parse_mode=document_parse_mode,
        document_parse_options=document_parse_options,
    )


def build_duplicate_filename(
    db: Session,
    filename: str,
    project_id: UUID | None,
) -> str:
    return build_labeled_copy_filename(db, filename, project_id, "副本")


def build_labeled_copy_filename(
    db: Session,
    filename: str,
    project_id: UUID | None,
    label: str,
) -> str:
    path = Path(filename or "untitled.txt")
    suffix = path.suffix
    stem = path.name[: -len(suffix)] if suffix else path.name
    stem = stem or "untitled"

    normalized_label = label.strip()
    if not normalized_label:
        raise ValueError("副本名称标签不能为空")
    base_name = f"{stem} - {normalized_label}{suffix}"
    query = db.query(FileRecord.filename)
    if project_id is None:
        query = query.filter(FileRecord.project_id.is_(None))
    else:
        query = query.filter(FileRecord.project_id == project_id)
    existing_names = {row.filename for row in query.all()}
    if base_name not in existing_names:
        return base_name

    index = 2
    while True:
        candidate = f"{stem} - {normalized_label} {index}{suffix}"
        if candidate not in existing_names:
            return candidate
        index += 1


def create_file_record_copy_shell(
    db: Session,
    source_record: FileRecord,
    *,
    filename: str,
    project_id: UUID | None,
    current_user: User | None,
    target_language: str | None = None,
    preserve_language_resources: bool = True,
) -> tuple[FileRecord, bytes | Path | None]:
    source_bytes = get_file_record_source_path(source_record)
    duplicate = FileRecord(
        project_id=project_id,
        filename=filename,
        file_hash=source_record.file_hash,
        status="in_progress",
        document_parse_mode=source_record.document_parse_mode,
        document_parse_options=source_record.document_parse_options,
        document_statistics=source_record.document_statistics,
        source_language=source_record.source_language,
        target_language=target_language if target_language is not None else source_record.target_language,
        creator_id=current_user.id if current_user is not None else source_record.creator_id,
        collection_id=source_record.collection_id if preserve_language_resources else None,
        collection_ids_json=(source_record.collection_ids_json if preserve_language_resources else "[]"),
        tm_match_threshold=getattr(source_record, "tm_match_threshold", 0.8),
        tm_scope_mode=(
            getattr(source_record, "tm_scope_mode", "selected")
            if preserve_language_resources
            else "selected"
        ),
        tm_match_signature=None,
        tm_last_matched_at=None,
        term_base_id=source_record.term_base_id if preserve_language_resources else None,
        term_base_ids=source_record.term_base_ids if preserve_language_resources else "[]",
        term_base_write_ids=(
            getattr(source_record, "term_base_write_ids", "[]")
            if preserve_language_resources
            else "[]"
        ),
        qa_term_base_ids=(
            getattr(source_record, "qa_term_base_ids", "[]")
            if preserve_language_resources
            else "[]"
        ),
        glossary_base_ids=(
            getattr(source_record, "glossary_base_ids", "[]")
            if preserve_language_resources
            else "[]"
        ),
        deadline=source_record.deadline,
        access_level=source_record.access_level,
    )
    db.add(duplicate)
    db.flush()
    return duplicate, source_bytes


def copy_file_record_source(
    db: Session,
    source_record: FileRecord,
    duplicate: FileRecord,
    source_bytes: bytes | Path | None,
) -> None:
    if source_bytes is None:
        return
    duplicate_source_filename = _build_duplicate_source_filename(
        source_record,
        duplicate.filename,
    )
    _remember_pending_source_file(db, duplicate.id, duplicate_source_filename)
    if isinstance(source_bytes, Path):
        save_source_file_from_path(duplicate.id, duplicate_source_filename, source_bytes)
    else:
        save_source_file(duplicate.id, duplicate_source_filename, source_bytes)


def duplicate_file_record(
    db: Session,
    file_record_id: UUID,
    *,
    current_user: User | None = None,
    filename: str | None = None,
    project_id: UUID | None = None,
) -> FileRecord | None:
    source_record = get_file_record(db, file_record_id)
    if source_record is None:
        return None

    target_project_id = project_id if project_id is not None else source_record.project_id
    next_filename = (filename or "").strip() or build_duplicate_filename(
        db,
        source_record.filename,
        target_project_id,
    )
    duplicate, source_bytes = create_file_record_copy_shell(
        db,
        source_record,
        filename=next_filename,
        project_id=target_project_id,
        current_user=current_user,
    )

    source_segments = list_segments_for_file_record(db, source_record.id)
    for sequence_index, segment in enumerate(source_segments):
        raw_sequence_index = getattr(segment, "sequence_index", -1)
        stored_sequence_index = int(raw_sequence_index if raw_sequence_index is not None else -1)
        db.add(
            Segment(
                file_record_id=duplicate.id,
                sentence_id=segment.sentence_id,
                source_text=segment.source_text,
                source_hash=segment.source_hash or build_source_hash(segment.source_text),
                display_text=segment.display_text,
                source_html=segment.source_html,
                target_text="",
                target_html=None,
                status="none",
                version=1,
                score=0.0,
                matched_source_text=None,
                matched_collection_name=None,
                matched_creator_name=None,
                matched_created_at=None,
                matched_updated_at=None,
                source="none",
                source_word_count=segment.source_word_count,
                llm_provider=None,
                llm_model=None,
                block_type=segment.block_type,
                block_index=segment.block_index,
                row_index=segment.row_index,
                cell_index=segment.cell_index,
                sequence_index=(
                    stored_sequence_index if stored_sequence_index >= 0 else sequence_index
                ),
                display_index=sequence_index,
                segment_metadata=getattr(segment, "segment_metadata", "{}") or "{}",
            )
        )

    copy_file_record_source(db, source_record, duplicate, source_bytes)

    db.flush()
    return duplicate


def _create_file_record_from_workspace(
    db: Session,
    filename: str,
    file_hash: str,
    workspace_data: dict,
    raw_bytes: bytes | None = None,
    source_path: str | Path | None = None,
    document_parse_mode: str = DOCUMENT_PARSE_MODE_FULL,
    document_parse_options: dict[str, object] | str | None = None,
) -> FileRecord:
    document_parse_mode = normalize_document_parse_mode(document_parse_mode)
    document_parse_options = normalize_document_parse_options(document_parse_options, document_parse_mode)
    file_record = FileRecord(
        filename=filename,
        file_hash=file_hash,
        status="in_progress",
        document_parse_mode=document_parse_mode,
        document_parse_options=json.dumps(document_parse_options, ensure_ascii=False, sort_keys=True),
        document_statistics=serialize_document_statistics(workspace_data.get("document_statistics")),
    )
    db.add(file_record)
    db.flush()

    created_segments: list[Segment] = []
    for sequence_index, seg in enumerate(workspace_data["segments"]):
        # 序列化 segment_metadata 为 JSON 字符串
        seg_metadata = seg.get("segment_metadata")
        if isinstance(seg_metadata, dict):
            seg_metadata_json = json.dumps(seg_metadata, ensure_ascii=False)
        elif isinstance(seg_metadata, str):
            seg_metadata_json = seg_metadata
        else:
            seg_metadata_json = "{}"
        
        segment = Segment(
            file_record_id=file_record.id,
            sentence_id=seg["sentence_id"],
            source_text=seg["source_text"],
            source_hash=build_source_hash(seg["source_text"]),
            display_text=seg["display_text"],
            source_html=seg.get("source_html"),
            target_text=seg["target_text"],
            status=seg["status"],
            score=seg["score"],
            matched_source_text=seg["matched_source_text"],
            matched_collection_name=seg.get("matched_collection_name"),
            matched_creator_name=seg.get("matched_creator_name"),
            matched_created_at=datetime.fromisoformat(seg["matched_created_at"]) if seg.get("matched_created_at") else None,
            matched_updated_at=datetime.fromisoformat(seg["matched_updated_at"]) if seg.get("matched_updated_at") else None,
            source="tm" if seg["status"] in ("exact", "fuzzy") else "none",
            source_word_count=count_source_words(seg["source_text"]),
            block_type=seg["block_type"],
            block_index=seg["block_index"],
            row_index=seg.get("row_index"),
            cell_index=seg.get("cell_index"),
            sequence_index=sequence_index,
            display_index=sequence_index,
            segment_metadata=seg_metadata_json,
        )
        if segment.source == "tm" and segment.status == "exact" and normalize_text(segment.target_text):
            set_auto_write_protection(segment, "protected", reason="tm_exact")
        created_segments.append(segment)
        if len(created_segments) >= _SEGMENT_INSERT_BATCH_SIZE:
            _insert_initial_segment_batch(db, created_segments)
            created_segments.clear()

    _insert_initial_segment_batch(db, created_segments)

    file_record.status = resolve_file_record_status(
        file_record.status,
        len(workspace_data["segments"]),
        _count_confirmed_segments(workspace_data["segments"]),
    )

    source_bytes = workspace_data.get(_WORKSPACE_SOURCE_BYTES_KEY, raw_bytes)
    source_filename = workspace_data.get(_WORKSPACE_SOURCE_FILENAME_KEY, filename)
    if source_bytes is not None:
        save_source_file(file_record.id, source_filename, source_bytes)
        _remember_pending_source_file(db, file_record.id, source_filename)
    elif source_path is not None:
        save_source_file_from_path(file_record.id, source_filename, source_path)
        _remember_pending_source_file(db, file_record.id, source_filename)
    db.flush()
    return file_record


def create_txt_file_record_with_segments(
    db: Session,
    content: str,
    filename: str,
    results: list,
) -> FileRecord:
    file_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()

    file_record = FileRecord(
        filename=filename,
        file_hash=file_hash,
        status="in_progress",
    )
    db.add(file_record)
    db.flush()

    created_segments: list[Segment] = []
    for index, result in enumerate(results):
        segment = Segment(
            file_record_id=file_record.id,
            sentence_id=f"sent-{index + 1:05d}",
            source_text=result.source_sentence,
            source_hash=build_source_hash(result.source_sentence),
            display_text=result.source_sentence,
            target_text=result.target_text or "",
            status=result.status,
            score=result.score,
            matched_source_text=result.matched_source_text,
            matched_collection_name=getattr(result, "matched_collection_name", None),
            source="tm" if result.status in ("exact", "fuzzy") else "none",
            source_word_count=count_source_words(result.source_sentence),
            block_type="paragraph",
            block_index=index,
            sequence_index=index,
            display_index=index,
        )
        if segment.source == "tm" and segment.status == "exact" and normalize_text(segment.target_text):
            set_auto_write_protection(segment, "protected", reason="tm_exact")
        db.add(segment)
        created_segments.append(segment)

    file_record.status = resolve_file_record_status(
        file_record.status,
        len(results),
        sum(1 for result in results if getattr(result, "status", None) == "confirmed"),
    )

    db.flush()
    _record_initial_translation_events(db, created_segments)
    db.commit()
    db.refresh(file_record)
    return file_record


def create_file_record_via_adapter(
    db: Session,
    raw_bytes: bytes,
    filename: str,
    similarity_threshold: float = 0.6,
    collection_ids: list[UUID] | None = None,
    source_language: str | None = None,
    target_language: str | None = None,
) -> FileRecord:
    """通过适配器系统创建文件记录（支持多格式）"""
    from app.services.adapters import get_registry, extract_segments
    from app.services.matcher import match_sentences_with_stats

    registry = get_registry()
    adapter = registry.get_adapter(filename)
    result = adapter.parse_with_validation(raw_bytes, filename)

    segments_data = []
    source_texts = []
    for i, seg in enumerate(result.segments):
        # 提取 segment metadata（包含 DXF/DWG 空间合并信息）
        seg_metadata = getattr(seg, 'metadata', {}) or {}
        
        segments_data.append({
            "sentence_id": seg.segment_id or f"sent-{i + 1:05d}",
            "source_text": seg.source_text,
            "display_text": seg.display_text,
            "target_text": "",
            "status": "none",
            "score": 0.0,
            "matched_source_text": None,
            "block_type": "paragraph",
            "block_index": i,
            "row_index": None,
            "cell_index": None,
            "segment_metadata": seg_metadata,
        })
        source_texts.append(seg.source_text)

    if source_texts:
        match_results, _ = match_sentences_with_stats(
            db=db,
            sentences=source_texts,
            auxiliary_sentences=source_texts,
            similarity_threshold=similarity_threshold,
            collection_ids=collection_ids,
            source_language=source_language,
            target_language=target_language,
        )
        for seg_data, match in zip(segments_data, match_results):
            seg_data["status"] = match.status
            seg_data["score"] = match.score
            seg_data["matched_source_text"] = match.matched_source_text
            seg_data["target_text"] = match.target_text or ""

    workspace_data = {
        "document_html": "",
        "segments": segments_data,
    }
    try:
        file_record = create_file_record_with_segments(
            db=db,
            raw_bytes=raw_bytes,
            filename=filename,
            similarity_threshold=similarity_threshold,
            workspace_data=workspace_data,
            collection_ids=collection_ids,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(file_record)
    return file_record


def get_file_record(db: Session, file_record_id: UUID) -> FileRecord | None:
    return db.query(FileRecord).filter(FileRecord.id == file_record_id).first()


def load_file_record_source(file_record: FileRecord) -> bytes | None:
    return load_source_file(file_record.id, file_record.filename)


def get_file_record_source_path(file_record: FileRecord) -> Path | None:
    return resolve_source_file_path(file_record.id, file_record.filename)


def get_file_record_source_size(file_record: FileRecord) -> int | None:
    source_path = get_file_record_source_path(file_record)
    return source_path.stat().st_size if source_path is not None else None


def get_file_record_source_filename(file_record: FileRecord) -> str:
    source_path = resolve_source_file_path(file_record.id, file_record.filename)
    if source_path is None:
        return file_record.filename

    stored_extension = source_path.suffix.lower()
    filename_extension = Path(file_record.filename).suffix.lower()
    if not stored_extension or stored_extension == filename_extension:
        return file_record.filename

    base_name = (
        file_record.filename[: -len(filename_extension)]
        if filename_extension
        else file_record.filename
    )
    return f"{base_name}{stored_extension}"


def _build_duplicate_source_filename(source_record: FileRecord, duplicate_filename: str) -> str:
    source_filename = get_file_record_source_filename(source_record)
    source_extension = Path(source_filename).suffix.lower()
    original_extension = Path(source_record.filename).suffix.lower()
    if not source_extension or source_extension == original_extension:
        return duplicate_filename

    duplicate_extension = Path(duplicate_filename).suffix
    base_name = (
        duplicate_filename[: -len(duplicate_extension)]
        if duplicate_extension
        else duplicate_filename
    )
    return f"{base_name}{source_extension}"


def backfill_file_record_source_html(db: Session, file_record: FileRecord) -> int:
    source_filename = get_file_record_source_filename(file_record)
    if Path(source_filename).suffix.lower() not in _DOCX_EXTENSIONS:
        return 0

    document_parse_mode = normalize_document_parse_mode(
        getattr(file_record, "document_parse_mode", DOCUMENT_PARSE_MODE_FULL)
    )
    document_parse_options = normalize_document_parse_options(
        getattr(file_record, "document_parse_options", None),
        document_parse_mode,
    )
    if document_parse_options.get("clean_format"):
        return 0

    missing_filter = or_(Segment.source_html.is_(None), Segment.source_html == "")
    missing_layout_filter = or_(
        Segment.segment_metadata.is_(None),
        ~Segment.segment_metadata.like('%"source_layout_formats"%'),
    )
    has_missing_source_html = (
        db.query(Segment.id)
        .filter(
            Segment.file_record_id == file_record.id,
            or_(missing_filter, missing_layout_filter),
        )
        .first()
        is not None
    )
    if not has_missing_source_html:
        return 0

    raw_bytes = load_file_record_source(file_record)
    if raw_bytes is None:
        return 0

    workspace = parse_docx_workspace(
        raw_bytes,
        document_parse_mode=document_parse_mode,
        document_parse_options=document_parse_options,
    )
    parsed_segments = {
        str(seg.get("sentence_id")): seg
        for seg in workspace.get("segments", [])
        if seg.get("sentence_id")
    }
    if not parsed_segments:
        return 0

    updated_count = 0
    segments = (
        db.query(Segment)
        .filter(
            Segment.file_record_id == file_record.id,
            or_(missing_filter, missing_layout_filter),
        )
        .all()
    )
    for segment in segments:
        parsed_segment = parsed_segments.get(str(segment.sentence_id))
        if not parsed_segment:
            continue
        if parsed_segment.get("source_text") != segment.source_text:
            continue
        segment.source_html = parsed_segment.get("source_html") or ""
        _merge_segment_layout_metadata(
            segment,
            parsed_segment.get("source_layout_text") or "",
            parsed_segment.get("source_format_map") or {},
        )
        updated_count += 1

    if updated_count:
        db.flush()
    return updated_count


def _merge_segment_layout_metadata(segment: Segment, layout_text: str, format_map: dict | None = None) -> None:
    """把带行内格式标签的版式原文与逐标记样式表合并进 segment_metadata（不动其它键）。"""
    try:
        metadata = json.loads(segment.segment_metadata) if segment.segment_metadata else {}
    except (TypeError, json.JSONDecodeError):
        metadata = {}
    if not isinstance(metadata, dict):
        metadata = {}
    if layout_text:
        metadata["source_layout_text"] = layout_text
    else:
        metadata.pop("source_layout_text", None)
    if format_map:
        metadata["source_layout_formats"] = format_map
    else:
        metadata["source_layout_formats"] = {}
    segment.segment_metadata = json.dumps(metadata, ensure_ascii=False)


_FORMAT_MARK_RE = re.compile(r"⟦\s*/?\s*\d+\s*⟧")


def strip_target_format_tags(text: str) -> str:
    """剥掉译文里的行内格式标签（⟦n⟧），用于校验 target_layout_text 与 target_text 一致。"""
    if not text:
        return text
    return _FORMAT_MARK_RE.sub("", text)


def set_segment_target_layout_text(segment: Segment, layout_text: str) -> None:
    """写入/清除句段的带标签版式译文（segment_metadata.target_layout_text）。

    译文本身（target_text）保持纯净；带标签版式译文单独存放，仅供导出还原 run 级格式。
    传空串表示清除（如手动改动译文后使旧版式译文失效）。
    """
    try:
        metadata = json.loads(segment.segment_metadata) if segment.segment_metadata else {}
    except (TypeError, json.JSONDecodeError):
        metadata = {}
    if not isinstance(metadata, dict):
        metadata = {}
    if layout_text:
        metadata["target_layout_text"] = layout_text
    elif "target_layout_text" in metadata:
        del metadata["target_layout_text"]
    else:
        return
    segment.segment_metadata = json.dumps(metadata, ensure_ascii=False)


def backfill_file_record_pptx_layout(db: Session, file_record: FileRecord) -> int:
    """为既有 PPTX 文件回填原文列样式与版式标签，不改动译文。

    从已落盘的源文件重新解析，按 sentence_id 把 ``source_html`` 与带标签的
    ``source_layout_text``（写入 segment_metadata）更新回现有句段。以 ``source_html``
    为 NULL 作为“未回填”标记：处理后即使无格式的句段也写为空串，避免每次打开重复解析。
    """
    source_filename = get_file_record_source_filename(file_record)
    if Path(source_filename).suffix.lower() != ".pptx":
        return 0

    missing_filter = or_(
        Segment.source_html.is_(None),
        Segment.segment_metadata.is_(None),
        ~Segment.segment_metadata.like('%"source_layout_formats"%'),
    )
    has_missing = (
        db.query(Segment.id)
        .filter(Segment.file_record_id == file_record.id, missing_filter)
        .first()
        is not None
    )
    if not has_missing:
        return 0

    raw_bytes = load_file_record_source(file_record)
    if raw_bytes is None:
        return 0

    from app.services.adapters import ensure_default_adapters_registered

    document_parse_options = normalize_document_parse_options(
        getattr(file_record, "document_parse_options", None)
    )
    registry = ensure_default_adapters_registered()
    adapter = registry.get_adapter(source_filename)
    parse_result = adapter.parse_with_options(
        raw_bytes, filename=source_filename, options=document_parse_options
    )
    parsed_by_sentence_id = {str(seg.segment_id): seg for seg in parse_result.segments}

    updated_count = 0
    segments = (
        db.query(Segment)
        .filter(Segment.file_record_id == file_record.id, missing_filter)
        .all()
    )
    for segment in segments:
        parsed_segment = parsed_by_sentence_id.get(str(segment.sentence_id))
        if parsed_segment is None or parsed_segment.source_text != segment.source_text:
            # 对不上就只落“已处理”标记，避免下次打开再全量解析。
            segment.source_html = ""
            updated_count += 1
            continue
        segment.source_html = parsed_segment.source_html or ""
        _merge_segment_layout_metadata(
            segment,
            parsed_segment.source_layout_text or "",
            getattr(parsed_segment, "source_format_map", {}) or {},
        )
        updated_count += 1

    if updated_count:
        db.flush()
    return updated_count


def backfill_file_record_xlsx_layout(db: Session, file_record: FileRecord) -> int:
    """为既有 XLSX 文件回填原文样式与版式标签，不改动译文。"""
    source_filename = get_file_record_source_filename(file_record)
    if Path(source_filename).suffix.lower() != ".xlsx":
        return 0

    missing_filter = or_(
        Segment.source_html.is_(None),
        Segment.segment_metadata.is_(None),
        ~Segment.segment_metadata.like('%"source_layout_formats"%'),
    )
    has_missing = (
        db.query(Segment.id)
        .filter(Segment.file_record_id == file_record.id, missing_filter)
        .first()
        is not None
    )
    if not has_missing:
        return 0

    raw_bytes = load_file_record_source(file_record)
    if raw_bytes is None:
        return 0

    from app.services.adapters import ensure_default_adapters_registered

    document_parse_options = normalize_document_parse_options(
        getattr(file_record, "document_parse_options", None)
    )
    registry = ensure_default_adapters_registered()
    adapter = registry.get_adapter(source_filename)
    parse_result = adapter.parse_with_options(
        raw_bytes, filename=source_filename, options=document_parse_options
    )
    parsed_by_sentence_id = {str(seg.segment_id): seg for seg in parse_result.segments}

    updated_count = 0
    segments = (
        db.query(Segment)
        .filter(Segment.file_record_id == file_record.id, missing_filter)
        .all()
    )
    for segment in segments:
        parsed_segment = parsed_by_sentence_id.get(str(segment.sentence_id))
        if parsed_segment is None or parsed_segment.source_text != segment.source_text:
            segment.source_html = ""
            updated_count += 1
            continue
        segment.source_html = parsed_segment.source_html or ""
        _merge_segment_layout_metadata(
            segment,
            parsed_segment.source_layout_text or "",
            getattr(parsed_segment, "source_format_map", {}) or {},
        )
        updated_count += 1

    if updated_count:
        db.flush()
    return updated_count


def get_file_record_document_statistics(file_record: FileRecord) -> dict:
    return normalize_document_statistics(getattr(file_record, "document_statistics", None))


def attach_source_document_to_file_record(
    db: Session,
    file_record: FileRecord,
    raw_bytes: bytes,
    source_filename: str,
    similarity_threshold: float = 0.6,
    collection_ids: list[UUID] | None = None,
    document_parse_mode: str = DOCUMENT_PARSE_MODE_FULL,
    document_parse_options: dict[str, object] | str | None = None,
) -> FileRecord:
    file_hash = hashlib.sha256(raw_bytes).hexdigest()
    document_parse_mode = normalize_document_parse_mode(document_parse_mode)
    document_parse_options = normalize_document_parse_options(document_parse_options, document_parse_mode)
    workspace_data = build_task_workspace(
        db=db,
        raw_bytes=raw_bytes,
        filename=source_filename,
        similarity_threshold=similarity_threshold,
        collection_ids=collection_ids,
        source_language=file_record.source_language,
        target_language=file_record.target_language,
        document_parse_mode=document_parse_mode,
        document_parse_options=document_parse_options,
    )

    file_record.file_hash = file_hash
    file_record.status = "in_progress"
    file_record.document_parse_mode = document_parse_mode
    file_record.document_parse_options = json.dumps(document_parse_options, ensure_ascii=False, sort_keys=True)
    file_record.document_statistics = serialize_document_statistics(workspace_data.get("document_statistics"))

    created_segments: list[Segment] = []
    for sequence_index, seg in enumerate(workspace_data["segments"]):
        # 序列化 segment_metadata 为 JSON 字符串
        seg_metadata = seg.get("segment_metadata")
        if isinstance(seg_metadata, dict):
            seg_metadata_json = json.dumps(seg_metadata, ensure_ascii=False)
        elif isinstance(seg_metadata, str):
            seg_metadata_json = seg_metadata
        else:
            seg_metadata_json = "{}"
        
        segment = Segment(
            file_record_id=file_record.id,
            sentence_id=seg["sentence_id"],
            source_text=seg["source_text"],
            source_hash=build_source_hash(seg["source_text"]),
            display_text=seg["display_text"],
            source_html=seg.get("source_html"),
            target_text=seg["target_text"],
            status=seg["status"],
            score=seg["score"],
            matched_source_text=seg["matched_source_text"],
            matched_collection_name=seg.get("matched_collection_name"),
            matched_creator_name=seg.get("matched_creator_name"),
            matched_created_at=datetime.fromisoformat(seg["matched_created_at"]) if seg.get("matched_created_at") else None,
            matched_updated_at=datetime.fromisoformat(seg["matched_updated_at"]) if seg.get("matched_updated_at") else None,
            source="tm" if seg["status"] in ("exact", "fuzzy") else "none",
            source_word_count=count_source_words(seg["source_text"]),
            block_type=seg["block_type"],
            block_index=seg["block_index"],
            row_index=seg.get("row_index"),
            cell_index=seg.get("cell_index"),
            sequence_index=sequence_index,
            display_index=sequence_index,
            segment_metadata=seg_metadata_json,
        )
        if segment.source == "tm" and segment.status == "exact" and normalize_text(segment.target_text):
            set_auto_write_protection(segment, "protected", reason="tm_exact")
        db.add(segment)
        created_segments.append(segment)

    file_record.status = resolve_file_record_status(
        file_record.status,
        len(workspace_data["segments"]),
        _count_confirmed_segments(workspace_data["segments"]),
    )

    stored_source_bytes = workspace_data.get(_WORKSPACE_SOURCE_BYTES_KEY, raw_bytes)
    stored_source_filename = workspace_data.get(_WORKSPACE_SOURCE_FILENAME_KEY, source_filename)
    try:
        save_source_file(file_record.id, stored_source_filename, stored_source_bytes)
        db.flush()
        _record_initial_translation_events(db, created_segments)
        db.commit()
    except Exception:
        db.rollback()
        delete_source_file(file_record.id, stored_source_filename)
        raise

    db.refresh(file_record)
    return file_record


def get_file_record_with_segments(
    db: Session,
    file_record_id: UUID,
    skip: int = 0,
    limit: int | None = None,
) -> dict | None:
    file_record = get_file_record(db, file_record_id)
    if not file_record:
        return None

    safe_skip = max(skip, 0)
    base_query = db.query(Segment).filter(Segment.file_record_id == file_record_id)
    total_segments = base_query.count()

    segments_query = base_query.order_by(*get_segment_ordering_for_file_record(file_record))
    if safe_skip:
        segments_query = segments_query.offset(safe_skip)
    if limit is not None:
        segments_query = segments_query.limit(max(limit, 0))

    return {
        "file_record": file_record,
        "segments": segments_query.all(),
        "total_segments": total_segments,
        "skip": safe_skip,
        "limit": limit,
    }


def list_file_records(db: Session, skip: int = 0, limit: int = 50) -> list[FileRecord]:
    return (
        db.query(FileRecord)
        .order_by(FileRecord.updated_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


def count_file_records(db: Session) -> int:
    return db.query(FileRecord).count()


def list_segments_for_file_record(
    db: Session,
    file_record_id: UUID,
) -> list[Segment]:
    file_record = get_file_record(db, file_record_id)
    return (
        db.query(Segment)
        .filter(Segment.file_record_id == file_record_id)
        .order_by(*get_segment_ordering_for_file_record(file_record))
        .all()
    )


def list_segments_for_llm_translation(
    db: Session,
    file_record_id: UUID,
    scope: str = "all",
) -> list[Segment]:
    file_record = get_file_record(db, file_record_id)
    statuses_by_scope = {
        "fuzzy_only": ["fuzzy"],
        "none_only": ["none"],
        "all": ["fuzzy", "none"],
        "all_with_exact": ["exact", "fuzzy", "none"],
    }
    if scope == "empty_target_only":
        return (
            db.query(Segment)
            .filter(
                Segment.file_record_id == file_record_id,
                func.coalesce(Segment.target_text, "") == "",
            )
            .order_by(*get_segment_ordering_for_file_record(file_record))
            .all()
        )

    statuses = statuses_by_scope.get(scope)
    if statuses is None:
        raise ValueError(f"不支持的 scope: {scope}")

    return (
        db.query(Segment)
        .filter(
            Segment.file_record_id == file_record_id,
            Segment.status.in_(statuses),
        )
        .order_by(*get_segment_ordering_for_file_record(file_record))
        .all()
    )


def get_tm_target_text_map(
    db: Session,
    source_texts: list[str],
    collection_id: UUID | None = None,
    source_language: str | None = None,
    target_language: str | None = None,
) -> dict[str, str]:
    unique_source_texts = [text for text in dict.fromkeys(source_texts) if text]
    if not unique_source_texts:
        return {}

    query = db.query(TranslationMemory).filter(TranslationMemory.source_text.in_(unique_source_texts))
    if collection_id is not None:
        query = query.filter(TranslationMemory.collection_id == collection_id)
    if source_language:
        query = query.filter(TranslationMemory.source_language == source_language)
    if target_language:
        query = query.filter(TranslationMemory.target_language == target_language)

    matches = query.all()
    return {match.source_text: match.target_text for match in matches}


def _clean_segment_target_for_automatic_numbering(
    segment: Segment,
    target_text: str | None,
    target_html: str | None,
    *,
    clean_numbering: bool | None = None,
) -> tuple[str, str | None]:
    original_target_text, target_html = _normalize_segment_target_for_save(
        segment,
        target_text,
        target_html,
    )
    if original_target_text and not original_target_text.strip():
        return original_target_text, None

    should_clean = clean_numbering
    if should_clean is None:
        should_clean = is_word_document_filename(
            getattr(getattr(segment, "file_record", None), "filename", None)
        )
    if not should_clean:
        return original_target_text, target_html

    cleaned_target_text = strip_segment_automatic_numbering_prefix(
        segment,
        original_target_text,
        reference_texts=[segment.matched_source_text],
    )
    cleaned_target_html = None if cleaned_target_text != original_target_text else target_html
    return cleaned_target_text, cleaned_target_html


def _normalize_segment_target_for_save(
    segment: Segment,
    target_text: str | None,
    target_html: str | None,
) -> tuple[str, str | None]:
    if target_text is None or target_text == "":
        return segment.source_text or segment.display_text or "", None
    return target_text, target_html


MACHINE_SEGMENT_SOURCES = {
    "llm",
    "llm_review",
    "tm",
    "project_sync",
    "english_variant_conversion",
    "imported_translation",
    "none",
    "",
}


def _mark_segment_modified_by(segment: Segment, current_user: User | None) -> None:
    segment.last_modified_by_id = current_user.id if current_user else None


def _can_auto_merge_stale_segment(
    segment: Segment,
    *,
    incoming_source: str,
    current_user: User | None,
    target_text: str,
) -> bool:
    if (segment.target_text or "") == (target_text or ""):
        return True
    if current_user is not None and segment.last_modified_by_id == current_user.id:
        return True
    if incoming_source == "manual" and (segment.source or "") in MACHINE_SEGMENT_SOURCES:
        return True
    return False


def _resolve_status_after_target_update(segment: Segment, before_text: str | None, target_text: str, confirm: bool) -> str:
    if confirm:
        return "confirmed"
    if segment.status == "confirmed" and (before_text or "") == (target_text or ""):
        return "confirmed"
    return resolve_unconfirmed_segment_status(segment)


def _clear_project_sync_origin(segment: Segment) -> None:
    segment.project_sync_source_segment_id = None
    segment.project_sync_source_file_record_id = None


def update_segment_target(
    db: Session,
    segment_id: UUID,
    target_text: str,
    target_html: str | None = None,
    source: str = "manual",
    current_user: User | None = None,
    llm_provider: str | None = None,
    llm_model: str | None = None,
    track_revision: bool = True,
    confirm: bool = False,
) -> Segment | None:
    from app.services.review_sync import lock_file_project, record_edit
    file_id = db.query(Segment.file_record_id).filter(Segment.id == segment_id).scalar()
    if file_id:
        lock_file_project(db, file_id)
    segment = db.query(Segment).filter(Segment.id == segment_id).with_for_update().populate_existing().first()
    if not segment:
        return None

    target_text, target_html = _clean_segment_target_for_automatic_numbering(
        segment,
        target_text,
        target_html,
    )
    # target_text 永远存纯文本；不触碰 target_layout_text（只由样式标记检查/人工标签
    # 编辑接口写入，译文本身的编辑与它解耦，靠 hash 判定是否失效）。
    if source != "manual" and not automatic_write_allowed(segment, entrypoint="segment_update"):
        return segment
    before_text = segment.target_text
    segment.target_text = target_text
    segment.target_html = target_html if target_html else None
    segment.source = source
    if source != "project_sync":
        _clear_project_sync_origin(segment)
    _mark_segment_modified_by(segment, current_user)
    segment.version = int(segment.version or 1) + 1
    segment.source_word_count = segment.source_word_count or count_source_words(segment.source_text)
    if source in {"llm", "llm_review"}:
        segment.llm_provider = llm_provider
        segment.llm_model = llm_model
    else:
        segment.llm_provider = None
        segment.llm_model = None
    apply_segment_status(segment, _resolve_status_after_target_update(segment, before_text, target_text, confirm))
    if track_revision:
        create_revision(
            db,
            file_record_id=segment.file_record_id,
            segment=segment,
            before_text=before_text,
            after_text=target_text,
            source=source,
            author=current_user,
        )
    record_edit(db, segment, before_text, current_user, track_revision, source)
    record_translation_metric_event(
        db,
        segment=segment,
        before_text=before_text,
        after_text=target_text,
        source=source,
        current_user=current_user,
    )

    sync_file_record_status(db, segment.file_record_id)
    db.commit()
    db.refresh(segment)
    return segment


def update_segment_by_sentence_id(
    db: Session,
    file_record_id: UUID,
    sentence_id: str,
    target_text: str,
    target_html: str | None = None,
    source: str = "manual",
    current_user: User | None = None,
    llm_provider: str | None = None,
    llm_model: str | None = None,
    track_revision: bool = True,
    confirm: bool = False,
    defer_commit: bool = False,
    *,
    segment_id: UUID | None = None,
    commit: bool = True,
) -> Segment | None:
    from app.services.review_sync import lock_file_project, record_edit
    lock_file_project(db, file_record_id)
    query = db.query(Segment)
    if segment_id is not None:
        query = query.filter(Segment.id == segment_id, Segment.file_record_id == file_record_id)
    else:
        query = query.filter(
            Segment.file_record_id == file_record_id,
            Segment.sentence_id == sentence_id,
        )
    segment = query.with_for_update().populate_existing().first()
    if not segment:
        return None

    target_text, target_html = _clean_segment_target_for_automatic_numbering(
        segment,
        target_text,
        target_html,
    )
    # target_text 永远存纯文本；不触碰 target_layout_text（同上）。
    if source != "manual" and not automatic_write_allowed(segment, entrypoint="segment_update"):
        return segment
    before_text = segment.target_text
    segment.target_text = target_text
    segment.target_html = target_html if target_html else None
    segment.source = source
    if source != "project_sync":
        _clear_project_sync_origin(segment)
    _mark_segment_modified_by(segment, current_user)
    segment.version = int(segment.version or 1) + 1
    segment.source_word_count = segment.source_word_count or count_source_words(segment.source_text)
    if source == "llm":
        segment.llm_provider = llm_provider
        segment.llm_model = llm_model
    else:
        segment.llm_provider = None
        segment.llm_model = None
    apply_segment_status(segment, _resolve_status_after_target_update(segment, before_text, target_text, confirm))
    if track_revision:
        create_revision(
            db,
            file_record_id=file_record_id,
            segment=segment,
            before_text=before_text,
            after_text=target_text,
            source=source,
            author=current_user,
        )
    record_edit(db, segment, before_text, current_user, track_revision, source)
    record_translation_metric_event(
        db,
        segment=segment,
        before_text=before_text,
        after_text=target_text,
        source=source,
        current_user=current_user,
    )

    sync_file_record_status(db, segment.file_record_id)
    if commit and not defer_commit:
        db.commit()
        db.refresh(segment)
    else:
        db.flush()
    return segment


def update_segment_source_text(
    db: Session,
    file_record_id: UUID,
    sentence_id: str,
    source_text: str,
    current_user: User | None = None,
) -> Segment | None:
    """更新片段的原文"""
    segment = (
        db.query(Segment)
        .filter(Segment.file_record_id == file_record_id, Segment.sentence_id == sentence_id)
        .first()
    )
    if not segment:
        return None

    segment.source_text = source_text
    segment.source_hash = build_source_hash(source_text)
    segment.display_text = source_text
    segment.source_html = None
    _clear_project_sync_origin(segment)
    _mark_segment_modified_by(segment, current_user)
    segment.version = int(segment.version or 1) + 1
    db.commit()
    db.refresh(segment)
    return segment


def update_segment_with_llm_result(
    db: Session,
    file_record_id: UUID,
    sentence_id: str,
    target_text: str,
    current_user: User | None = None,
    llm_provider: str | None = None,
    llm_model: str | None = None,
) -> Segment | None:
    return update_segment_by_sentence_id(
        db=db,
        file_record_id=file_record_id,
        sentence_id=sentence_id,
        target_text=target_text,
        source="llm",
        current_user=current_user,
        llm_provider=llm_provider,
        llm_model=llm_model,
    )


def batch_update_segments(
    db: Session,
    file_record_id: UUID,
    updates: list[dict],
    current_user: User | None = None,
    *,
    return_result: bool = False,
    defer_commit: bool = False,
) -> int | SegmentBatchUpdateResult:
    from app.services.review_sync import lock_file_project, record_edit
    lock_file_project(db, file_record_id)
    updates_by_sentence_id: dict[str, dict] = {}
    for item in updates:
        sentence_id = item.get("sentence_id")
        if sentence_id:
            updates_by_sentence_id[sentence_id] = item

    if not updates_by_sentence_id:
        empty_result = SegmentBatchUpdateResult(updated_count=0, updated_segments=[], conflicts=[])
        return empty_result if return_result else 0

    segments = (
        db.query(Segment)
        .filter(
            Segment.file_record_id == file_record_id,
            Segment.sentence_id.in_(list(updates_by_sentence_id.keys())),
        )
        # 修订锁不覆盖后台重复句 worker。锁后刷新权限预读的 ORM 实例再验版本。
        .order_by(Segment.id.asc())
        .with_for_update(of=Segment)
        .populate_existing()
        .all()
    )
    file_record = db.query(FileRecord).filter(FileRecord.id == file_record_id).first()
    clean_numbering = is_word_document_filename(file_record.filename if file_record else None)

    updated_segments: list[Segment] = []
    conflicts: list[SegmentUpdateConflict] = []
    for segment in segments:
        item = updates_by_sentence_id.get(segment.sentence_id)
        if item is None:
            continue

        base_version = item.get("base_version")
        attempted_version = int(base_version) if base_version is not None else None
        current_version = int(segment.version or 1)
        target_text = item.get("target_text", "")
        target_html = item.get("target_html")
        source = item.get("source", "manual")
        if attempted_version is not None and attempted_version != current_version:
            if not _can_auto_merge_stale_segment(
                segment,
                incoming_source=source,
                current_user=current_user,
                target_text=target_text,
            ):
                conflicts.append(
                    SegmentUpdateConflict(
                        sentence_id=segment.sentence_id,
                        current_version=current_version,
                        attempted_version=attempted_version,
                        current_target_text=segment.target_text or "",
                        current_source=segment.source,
                        current_updated_at=segment.updated_at,
                        current_last_modified_by_id=segment.last_modified_by_id,
                    )
                )
                continue

        before_text = segment.target_text
        target_text, target_html = _clean_segment_target_for_automatic_numbering(
            segment,
            target_text,
            target_html,
            clean_numbering=clean_numbering,
        )
        # target_text 永远存纯文本；不触碰 target_layout_text（同上）。
        track_revision = bool(item.get("track_revision", True))
        confirm = bool(item.get("confirm", False))
        if source != "manual" and not automatic_write_allowed(segment, entrypoint="batch_segment_update"):
            continue
        segment.target_text = target_text
        segment.target_html = target_html if target_html else None
        segment.source = source
        if source != "project_sync":
            _clear_project_sync_origin(segment)
        _mark_segment_modified_by(segment, current_user)
        segment.version = current_version + 1
        segment.source_word_count = segment.source_word_count or count_source_words(segment.source_text)
        if source == "llm":
            segment.llm_provider = item.get("llm_provider")
            segment.llm_model = item.get("llm_model")
        else:
            segment.llm_provider = None
            segment.llm_model = None
        apply_segment_status(segment, _resolve_status_after_target_update(segment, before_text, target_text, confirm))
        if track_revision:
            create_revision(
                db,
                file_record_id=file_record_id,
                segment=segment,
                before_text=before_text,
                after_text=target_text,
                source=source,
                author=current_user,
            )
        record_edit(db, segment, before_text, current_user, track_revision, source)
        record_translation_metric_event(
            db,
            segment=segment,
            before_text=before_text,
            after_text=target_text,
            source=source,
            current_user=current_user,
        )
        updated_segments.append(segment)

    updated_count = len(updated_segments)
    if updated_count > 0:
        sync_file_record_status(db, file_record_id)

    if defer_commit:
        db.flush()
    else:
        db.commit()
    result = SegmentBatchUpdateResult(
        updated_count=updated_count,
        updated_segments=updated_segments,
        conflicts=conflicts,
    )
    return result if return_result else updated_count


def delete_file_record(db: Session, file_record_id: UUID) -> bool:
    file_record = get_file_record(db, file_record_id)
    if not file_record:
        return False

    affected_batch_ids = [
        row[0]
        for row in db.query(ProofreadingColumnBinding.batch_id)
        .filter(ProofreadingColumnBinding.file_record_id == file_record_id)
        .distinct()
    ]
    binding_ids = [
        row[0]
        for row in db.query(ProofreadingColumnBinding.id)
        .filter(ProofreadingColumnBinding.file_record_id == file_record_id)
    ]
    if binding_ids:
        db.query(ProofreadingSegmentBaseline).filter(
            ProofreadingSegmentBaseline.binding_id.in_(binding_ids)
        ).delete(synchronize_session=False)
        db.query(ProofreadingColumnBinding).filter(
            ProofreadingColumnBinding.id.in_(binding_ids)
        ).delete(synchronize_session=False)
    db.delete(file_record)
    db.commit()
    if file_record.filename:
        delete_source_file(file_record.id, file_record.filename)
    for batch_id in affected_batch_ids:
        batch = db.query(ProofreadingBatch).filter(ProofreadingBatch.id == batch_id).first()
        if not batch:
            continue
        if (
            batch.status in _ACTIVE_PROOFREADING_STATUSES
            or batch.export_status in _ACTIVE_EXPORT_STATUSES
        ):
            continue
        has_remaining_binding = db.query(ProofreadingColumnBinding.id).filter(
            ProofreadingColumnBinding.batch_id == batch_id
        ).first()
        if has_remaining_binding is None:
            delete_proofreading_batch(db, batch)
    return True


def delete_proofreading_batch(db: Session, batch: ProofreadingBatch) -> None:
    """删除校对批次及其绑定、基线、对齐数据，并清理绑定文件与磁盘缓存。"""
    file_record_ids = [
        row[0]
        for row in db.query(ProofreadingColumnBinding.file_record_id)
        .filter(ProofreadingColumnBinding.batch_id == batch.id)
        .distinct()
    ]
    if batch.export_path:
        export_path = Path(batch.export_path)
        if export_path.is_file():
            try:
                export_path.unlink()
            except OSError:
                logger.warning("无法删除校对导出文件：%s", export_path)
    db.delete(batch)
    db.commit()
    cache_dir = Path(get_settings().file_storage_dir) / "alignment_sources"
    for stale in cache_dir.glob(f"{batch.id}*"):
        try:
            stale.unlink()
        except OSError:
            logger.warning("无法删除对齐原文缓存：%s", stale)
    if batch.batch_kind != "workflow_segments":
        for file_record_id in file_record_ids:
            delete_file_record(db, file_record_id)


def _is_docx_filename(filename: str) -> bool:
    return Path(filename).suffix.lower() == ".docx"
