from __future__ import annotations

from app.services.auto_write_protection import automatic_write_allowed, set_auto_write_protection

import logging
import json
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, func, or_, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.models import AutoTMOutbox, AutoTMRematchQueue, FileRecord, MemoryBase, Project, Segment, User
from app.services.automatic_numbering import (
    is_word_document_filename,
    strip_automatic_numbering_prefix,
)
from app.services.matcher import match_sentences_with_stats
from app.services.normalizer import normalize_text
from app.services.segment_events import publish_segment_changes
from app.services.segment_status import apply_segment_status
from app.services.tm_vector import sync_tm_embeddings
from app.services.translation_memory_service import TMUpsertEntry, batch_upsert_tm_entries


logger = logging.getLogger(__name__)

AUTO_TM_BATCH_SIZE = 200
AUTO_TM_REMATCH_COUNT_THRESHOLD = 200
AUTO_TM_REMATCH_AGE = timedelta(minutes=15)
AUTO_TM_REMATCH_CHUNK_SIZE = 200


@dataclass
class AutoTMEnqueueSummary:
    queued_count: int = 0
    skipped_no_collection_count: int = 0
    skipped_invalid_count: int = 0

    def to_dict(self) -> dict[str, int]:
        return {
            "queued_count": self.queued_count,
            "skipped_no_collection_count": self.skipped_no_collection_count,
            "skipped_invalid_count": self.skipped_invalid_count,
        }


def enqueue_confirmed_segments_for_auto_tm(
    db: Session,
    *,
    file_record: FileRecord,
    segments: list[Segment],
    current_user: User | None = None,
) -> AutoTMEnqueueSummary:
    if not _project_allows_auto_tm(db, file_record):
        return AutoTMEnqueueSummary()

    eligible_segments = [
        segment
        for segment in segments
        if segment.status == "confirmed"
        and normalize_text(segment.source_text)
        and normalize_text(segment.target_text)
    ]
    if not eligible_segments:
        return AutoTMEnqueueSummary()

    if file_record.collection_id is None:
        return AutoTMEnqueueSummary(skipped_no_collection_count=len(eligible_segments))

    collection = (
        db.query(MemoryBase)
        .filter(MemoryBase.id == file_record.collection_id)
        .first()
    )
    source_language = (file_record.source_language or (collection.source_language if collection else "") or "").strip()
    target_language = (file_record.target_language or (collection.target_language if collection else "") or "").strip()
    if collection is None or not source_language or not target_language:
        return AutoTMEnqueueSummary(skipped_invalid_count=len(eligible_segments))

    now = datetime.now()
    segment_ids = [segment.id for segment in eligible_segments]
    existing_rows = (
        db.query(AutoTMOutbox)
        .filter(
            AutoTMOutbox.file_record_id == file_record.id,
            AutoTMOutbox.collection_id == file_record.collection_id,
            AutoTMOutbox.segment_id.in_(segment_ids),
        )
        .all()
    )
    existing_by_segment_id = {row.segment_id: row for row in existing_rows}

    clean_numbering = is_word_document_filename(file_record.filename)
    queued_count = 0
    skipped_invalid_count = 0
    for segment in eligible_segments:
        source_text = normalize_text(segment.source_text)
        target_text = normalize_text(
            strip_automatic_numbering_prefix(
                segment.target_text,
                source_text=segment.source_text,
                display_text=segment.display_text,
                reference_texts=[segment.matched_source_text],
            )
            if clean_numbering
            else segment.target_text
        )
        if not source_text or not target_text:
            skipped_invalid_count += 1
            continue
        existing = existing_by_segment_id.get(segment.id)
        if existing is not None:
            existing.sentence_id = segment.sentence_id
            existing.source_text = source_text
            existing.target_text = target_text
            existing.source_language = source_language
            existing.target_language = target_language
            existing.creator_id = current_user.id if current_user else existing.creator_id
            existing.status = "pending"
            existing.attempt_count = 0
            existing.processed_at = None
            existing.error_message = ""
            existing.last_enqueued_at = now
        else:
            db.add(
                AutoTMOutbox(
                    file_record_id=file_record.id,
                    segment_id=segment.id,
                    sentence_id=segment.sentence_id,
                    collection_id=file_record.collection_id,
                    source_text=source_text,
                    target_text=target_text,
                    source_language=source_language,
                    target_language=target_language,
                    creator_id=current_user.id if current_user else None,
                    last_enqueued_at=now,
                )
            )
        queued_count += 1

    return AutoTMEnqueueSummary(queued_count=queued_count, skipped_invalid_count=skipped_invalid_count)


def run_auto_tm_background_once() -> None:
    with SessionLocal() as db:
        try:
            settings = get_settings()
            max_batches = int(getattr(settings, "auto_tm_outbox_max_batches_per_run", 5) or 1)
            max_batches = max(max_batches, 1)
            processed_count = 0
            for _ in range(max_batches):
                batch_count = process_auto_tm_outbox(db)
                processed_count += batch_count
                if batch_count < AUTO_TM_BATCH_SIZE:
                    break
            force_rematch = bool(getattr(settings, "auto_tm_rematch_force_immediate", False))
            process_due_auto_tm_rematches(db, force=force_rematch and processed_count > 0)
        except Exception:
            logger.exception("auto TM background task failed")


def run_auto_tm_rematch_background_once() -> None:
    with SessionLocal() as db:
        try:
            process_due_auto_tm_rematches(db, force=True)
        except Exception:
            logger.exception("auto TM rematch background task failed")


def process_auto_tm_outbox(db: Session, *, batch_size: int = AUTO_TM_BATCH_SIZE) -> int:
    query = (
        db.query(AutoTMOutbox)
        .filter(or_(
            AutoTMOutbox.status == "pending",
            and_(AutoTMOutbox.status == "processing", AutoTMOutbox.updated_at < datetime.now() - timedelta(minutes=10)),
        ))
        .order_by(AutoTMOutbox.created_at.asc(), AutoTMOutbox.id.asc())
        .limit(batch_size)
    )
    if db.get_bind().dialect.name == "postgresql":
        query = query.with_for_update(skip_locked=True)
    rows = query.all()
    if not rows:
        return 0

    # 认领时保留纯数据快照，避免提交后再次逐条懒加载，或把新一代确认标为已处理。
    claimed_at = datetime.now()
    generations = {row.id: row.last_enqueued_at for row in rows}
    entries = [
        TMUpsertEntry(
            collection_id=row.collection_id, source_text=row.source_text, target_text=row.target_text,
            source_language=row.source_language, target_language=row.target_language, creator_id=row.creator_id,
        )
        for row in rows
    ]
    for row in rows:
        row.status = "processing"
        row.attempt_count += 1
        row.error_message = ""
        row.updated_at = claimed_at
    db.commit()

    def owned_rows():
        return (db.query(AutoTMOutbox).filter(
            AutoTMOutbox.id.in_(generations.keys()), AutoTMOutbox.status == "processing",
            AutoTMOutbox.updated_at == claimed_at,
        ).order_by(AutoTMOutbox.id).with_for_update().populate_existing().all())

    try:
        summary = batch_upsert_tm_entries(db, entries)
        current = owned_rows()
        if len(current) != len(entries) or any(row.last_enqueued_at != generations[row.id] for row in current):
            # 批量 upsert 已经合并相同原文，不能只撤销其中一条。
            db.rollback()
            for row in owned_rows():
                row.status = "pending"
                row.attempt_count = max(0, row.attempt_count - 1)
            db.commit()
            return 0
        processed_at = datetime.now()
        for row in current:
            row.status = "completed"
            row.processed_at = processed_at
            row.error_message = ""
        _register_rematch_work(db, current)
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.exception("auto TM outbox processing failed")
        for row in owned_rows():
            row.status = "failed" if row.attempt_count >= 3 else "pending"
            row.error_message = str(exc)[:2000]
        db.commit()
        return 0
    # 向量补写失败不能把已提交的词条或新确认任务回退。
    try:
        sync_tm_embeddings(db, summary.sync_rows or [])
    except Exception:
        db.rollback()
        logger.exception("auto TM embedding sync failed")
    return len(entries)


def process_due_auto_tm_rematches(db: Session, *, force: bool = False, max_files: int | None = None) -> int:
    settings = get_settings()
    if max_files is None:
        max_files = int(getattr(settings, "auto_tm_rematch_max_files_per_run", 10) or 0)
    now = datetime.now()
    cutoff = now - _get_auto_tm_rematch_age(settings)
    count_threshold = _get_auto_tm_rematch_count_threshold(settings)
    # 仅提取到期 ID。每次只认领一个文件，避免多个 worker 重复跑同一份全文。
    db.flush()
    due = or_(
        AutoTMRematchQueue.pending_entry_count >= count_threshold,
        AutoTMRematchQueue.first_pending_at <= cutoff,
    )
    if force:
        due = or_(due, AutoTMRematchQueue.pending_entry_count > 0,
                  AutoTMRematchQueue.first_pending_at.isnot(None), AutoTMRematchQueue.last_pending_at.isnot(None))
    ready = or_(
        and_(AutoTMRematchQueue.status == "pending", due),
        and_(AutoTMRematchQueue.status == "running", AutoTMRematchQueue.updated_at < now - timedelta(hours=1)),
    )
    candidates = (db.query(AutoTMRematchQueue.id).filter(ready)
                  .order_by(AutoTMRematchQueue.first_pending_at.asc().nullsfirst(), AutoTMRematchQueue.id.asc()))
    if max_files and max_files > 0:
        candidates = candidates.limit(max_files)
    refreshed_count = 0
    for (queue_id,) in candidates.all():
        query = db.query(AutoTMRematchQueue).filter(AutoTMRematchQueue.id == queue_id)
        queue = query.filter(ready).with_for_update(skip_locked=True).populate_existing().first()
        if not queue:
            continue
        claimed_count = queue.pending_entry_count
        file_id = queue.file_record_id
        queue.status = "running"
        queue.error_message = ""
        queue.updated_at = datetime.now()
        db.commit()
        try:
            updated_count = refresh_unconfirmed_segment_matches(
                db, file_record_id=file_id, include_fuzzy=_get_auto_tm_rematch_enable_fuzzy(settings),
                commit_chunks=True,
            )
            queue = query.with_for_update().populate_existing().first()
            if queue is None:
                db.rollback()
                continue
            # 只消费认领时已有的工作，保留处理期间新入队的请求。
            queue.pending_entry_count = max(0, queue.pending_entry_count - claimed_count)
            if not queue.pending_entry_count:
                queue.first_pending_at = None
                queue.last_pending_at = None
            queue.last_processed_at = datetime.now()
            queue.status = "pending"
            queue.error_message = ""
            db.commit()
            refreshed_count += updated_count
        except Exception as exc:
            db.rollback()
            query.update({"status": "pending", "error_message": str(exc)[:2000]}, synchronize_session=False)
            db.commit()
            logger.exception("auto TM rematch refresh failed")
    return refreshed_count


def refresh_unconfirmed_segment_matches(
    db: Session,
    *,
    file_record_id: UUID,
    collection_id: UUID | None = None,
    collection_ids: list[UUID] | None = None,
    include_fuzzy: bool | None = None,
    commit_chunks: bool = False,
) -> int:
    settings = get_settings()
    file_record = db.query(FileRecord).filter(FileRecord.id == file_record_id).first()
    if file_record is None:
        return 0

    language_pair_all = (
        getattr(file_record, "tm_scope_mode", "selected") == "language_pair_all"
        and collection_id is None
        and collection_ids is None
    )
    selected_collection_ids = (
        None
        if language_pair_all
        else _resolve_refresh_collection_ids(
            db,
            file_record=file_record,
            collection_id=collection_id,
            collection_ids=collection_ids,
        )
    )
    if selected_collection_ids == []:
        return 0
    if not file_record.source_language or not file_record.target_language:
        return 0
    similarity_threshold = round(
        float(getattr(file_record, "tm_match_threshold", None) or settings.default_similarity_threshold),
        2,
    )
    similarity_threshold = min(max(similarity_threshold, 0.5), 1.0)
    clean_numbering = is_word_document_filename(file_record.filename)
    include_fuzzy = _get_auto_tm_rematch_enable_fuzzy(settings) if include_fuzzy is None else bool(include_fuzzy)
    chunk_size = _get_auto_tm_rematch_chunk_size(settings)

    updated_count = 0
    last_id = None
    while True:
        query = db.query(Segment).filter(
            Segment.file_record_id == file_record_id,
            Segment.status != "confirmed",
        )
        if last_id is not None:
            query = query.filter(Segment.id > last_id)
        segments = query.order_by(Segment.id).limit(chunk_size).all()
        if not segments:
            break
        last_id = segments[-1].id
        before_chunk = updated_count
        matchable = [segment for segment in segments if automatic_write_allowed(segment, entrypoint="auto_tm_selection")]
        if not matchable:
            continue
        source_sentences = [segment.source_text for segment in matchable]
        auxiliary_sentences = [segment.display_text for segment in matchable]
        matches, _ = match_sentences_with_stats(
            db=db,
            sentences=source_sentences,
            auxiliary_sentences=auxiliary_sentences,
            similarity_threshold=similarity_threshold,
            collection_ids=selected_collection_ids,
            source_language=file_record.source_language,
            target_language=file_record.target_language,
            include_fuzzy=include_fuzzy,
        )

        # 未命中时不加写锁；先做匹配，随后一次性按主键顺序锁定并校验版本。
        pending = {
            segment.id: (int(segment.version or 1), segment.source_text, match)
            for segment, match in zip(matchable, matches, strict=False)
            if include_fuzzy or match.status == "exact"
        }
        if not pending:
            continue
        if commit_chunks and db.get_bind().dialect.name == "postgresql":
            db.execute(text("SET LOCAL lock_timeout = '1s'"))
        locked = (db.query(Segment).filter(Segment.id.in_(pending.keys()), Segment.file_record_id == file_record_id)
                  .order_by(Segment.id).with_for_update(of=Segment).populate_existing().all())
        for segment in locked:
            loaded_version, original_source, match = pending[segment.id]
            if (segment.status == "confirmed" or int(segment.version or 1) != loaded_version
                    or segment.source_text != original_source
                    or not automatic_write_allowed(segment, entrypoint="auto_tm_rematch")):
                continue
            before = (
                segment.target_text,
                segment.target_html,
                segment.status,
                segment.source,
                segment.score,
                segment.matched_source_text,
                segment.matched_collection_name,
                segment.matched_creator_name,
                segment.matched_created_at,
                segment.matched_updated_at,
            )
            segment.score = float(match.score or 0)
            segment.matched_source_text = match.matched_source_text
            segment.matched_collection_name = match.matched_collection_name
            segment.matched_creator_name = match.matched_creator_name
            segment.matched_created_at = _parse_optional_datetime(match.matched_created_at)
            segment.matched_updated_at = _parse_optional_datetime(match.matched_updated_at)
            if (
                match.target_text is not None
                and match.status in {"exact", "fuzzy"}
                and not normalize_text(segment.target_text)
            ):
                target_text = (
                    strip_automatic_numbering_prefix(
                        match.target_text,
                        source_text=segment.source_text,
                        display_text=segment.display_text,
                        reference_texts=[match.matched_source_text],
                    )
                    if clean_numbering
                    else match.target_text
                )
                if not normalize_text(target_text):
                    continue
                segment.target_text = target_text
                segment.target_html = None
                apply_segment_status(segment, match.status)
                segment.source = "tm"
                if match.status == "exact" and segment.auto_write_protection != "released":
                    set_auto_write_protection(segment, "protected", reason="tm_exact")
            after = (
                segment.target_text,
                segment.target_html,
                segment.status,
                segment.source,
                segment.score,
                segment.matched_source_text,
                segment.matched_collection_name,
                segment.matched_creator_name,
                segment.matched_created_at,
                segment.matched_updated_at,
            )
            if before != after:
                segment.last_modified_by_id = None
                segment.version = int(segment.version or 1) + 1
                updated_count += 1

        db.flush()
        if commit_chunks:
            # 只有队列消费者拥有事务；资源绑定接口仍由调用方原子提交。
            db.commit()
            if updated_count > before_chunk:
                publish_segment_changes([file_record_id])

    return updated_count


def _register_rematch_work(db: Session, rows: list[AutoTMOutbox]) -> None:
    grouped: dict[tuple[UUID, UUID], int] = {}
    for row in rows:
        grouped[(row.file_record_id, row.collection_id)] = grouped.get((row.file_record_id, row.collection_id), 0) + 1

    for (file_record_id, collection_id), count in sorted(grouped.items()):
        register_project_collection_rematch_work(
            db,
            collection_id=collection_id,
            source_file_record_id=file_record_id,
            count=count,
        )


def register_project_collection_rematch_work(
    db: Session,
    *,
    collection_id: UUID,
    source_file_record_id: UUID | None = None,
    count: int = 1,
) -> int:
    collection = db.query(MemoryBase).filter(MemoryBase.id == collection_id).first()
    if collection is None or not collection.source_language or not collection.target_language:
        return 0

    source_file_record = None
    if source_file_record_id is not None:
        source_file_record = (
            db.query(FileRecord)
            .filter(FileRecord.id == source_file_record_id)
            .first()
        )

    query = db.query(FileRecord).filter(
        FileRecord.source_language == collection.source_language,
        FileRecord.target_language == collection.target_language,
    )
    if source_file_record and source_file_record.project_id:
        query = query.filter(FileRecord.project_id == source_file_record.project_id)
    elif source_file_record:
        query = query.filter(FileRecord.id == source_file_record.id)

    queued_count = 0
    for file_record in query.order_by(FileRecord.id).all():
        if file_record.tm_scope_mode != "language_pair_all" and collection.id not in _load_file_record_collection_ids(file_record):
            continue
        _upsert_rematch_queue(
            db,
            file_record_id=file_record.id,
            collection_id=collection.id,
            count=count,
        )
        queued_count += 1

    return queued_count


def register_project_collections_rematch_work(
    db: Session,
    *,
    collection_ids: list[UUID],
    source_file_record_id: UUID | None = None,
    count: int = 1,
) -> int:
    queued_count = 0
    for collection_id in list(dict.fromkeys(collection_ids)):
        queued_count += register_project_collection_rematch_work(
            db,
            collection_id=collection_id,
            source_file_record_id=source_file_record_id,
            count=count,
        )
    return queued_count


def register_file_rematch_work(
    db: Session,
    *,
    file_record_id: UUID,
    collection_ids: list[UUID],
    count: int = 1,
) -> int:
    selected_ids = list(dict.fromkeys(collection_ids))
    if not selected_ids:
        return 0
    _upsert_rematch_queue(
        db,
        file_record_id=file_record_id,
        collection_id=selected_ids[0],
        count=count,
    )
    return 1


def _upsert_rematch_queue(
    db: Session,
    *,
    file_record_id: UUID,
    collection_id: UUID,
    count: int,
) -> None:
    now = datetime.now()
    if db.get_bind().dialect.name == "postgresql":
        stmt = pg_insert(AutoTMRematchQueue).values(
            file_record_id=file_record_id, collection_id=collection_id, pending_entry_count=count,
            first_pending_at=now, last_pending_at=now,
        )
        db.execute(stmt.on_conflict_do_update(
            index_elements=[AutoTMRematchQueue.file_record_id],
            set_={
                "collection_id": collection_id,
                "pending_entry_count": AutoTMRematchQueue.pending_entry_count + count,
                "first_pending_at": func.coalesce(AutoTMRematchQueue.first_pending_at, now),
                "last_pending_at": now,
                "updated_at": now,
            },
        ))
        return
    queue = (
        db.query(AutoTMRematchQueue)
        .filter(AutoTMRematchQueue.file_record_id == file_record_id)
        .first()
    )
    if queue is None:
        db.add(
            AutoTMRematchQueue(
                file_record_id=file_record_id,
                collection_id=collection_id,
                pending_entry_count=count,
                first_pending_at=now,
                last_pending_at=now,
            )
        )
        return

    queue.collection_id = collection_id
    queue.pending_entry_count = int(queue.pending_entry_count or 0) + count
    if queue.first_pending_at is None:
        queue.first_pending_at = now
    queue.last_pending_at = now


def _project_allows_auto_tm(db: Session, file_record: FileRecord) -> bool:
    if not file_record.project_id:
        return True
    project = getattr(file_record, "project", None)
    if project is not None:
        return getattr(project, "auto_tm_enabled", True) is not False

    enabled = (
        db.query(Project.auto_tm_enabled)
        .filter(Project.id == file_record.project_id)
        .scalar()
    )
    return True if enabled is None else bool(enabled)


def _resolve_refresh_collection_ids(
    db: Session,
    *,
    file_record: FileRecord,
    collection_id: UUID | None,
    collection_ids: list[UUID] | None,
) -> list[UUID]:
    selected_ids = list(dict.fromkeys(collection_ids or ([] if collection_id is None else [collection_id])))
    if not selected_ids:
        selected_ids = _load_file_record_collection_ids(file_record)
    if not selected_ids or not file_record.source_language or not file_record.target_language:
        return []

    collections = (
        db.query(MemoryBase)
        .filter(
            MemoryBase.id.in_(selected_ids),
            or_(MemoryBase.source_language.is_(None), MemoryBase.source_language == file_record.source_language),
            or_(MemoryBase.target_language.is_(None), MemoryBase.target_language == file_record.target_language),
        )
        .all()
    )
    existing_ids = {collection.id for collection in collections}
    return [collection_id for collection_id in selected_ids if collection_id in existing_ids]


def _load_file_record_collection_ids(file_record: FileRecord) -> list[UUID]:
    raw_ids = getattr(file_record, "collection_ids_json", "") or "[]"
    parsed_ids: list[UUID] = []
    try:
        values = json.loads(raw_ids)
    except (TypeError, ValueError):
        values = []
    if isinstance(values, list):
        for value in values:
            try:
                parsed_ids.append(value if isinstance(value, UUID) else UUID(str(value)))
            except (TypeError, ValueError):
                continue
    if not parsed_ids and file_record.collection_id:
        parsed_ids.append(file_record.collection_id)
    return list(dict.fromkeys(parsed_ids))


def _get_auto_tm_rematch_enable_fuzzy(settings=None) -> bool:
    settings = settings or get_settings()
    return bool(getattr(settings, "auto_tm_rematch_enable_fuzzy", False))


def _get_auto_tm_rematch_count_threshold(settings=None) -> int:
    settings = settings or get_settings()
    configured = getattr(settings, "auto_tm_rematch_count_threshold", AUTO_TM_REMATCH_COUNT_THRESHOLD)
    return max(int(configured or AUTO_TM_REMATCH_COUNT_THRESHOLD), 1)


def _get_auto_tm_rematch_age(settings=None) -> timedelta:
    settings = settings or get_settings()
    configured = getattr(settings, "auto_tm_rematch_delay_minutes", None)
    minutes = max(int(configured if configured is not None else 15), 1)
    return timedelta(minutes=minutes)


def _get_auto_tm_rematch_chunk_size(settings=None) -> int:
    settings = settings or get_settings()
    configured = getattr(settings, "auto_tm_rematch_chunk_size", AUTO_TM_REMATCH_CHUNK_SIZE)
    return min(max(int(configured or AUTO_TM_REMATCH_CHUNK_SIZE), 1), AUTO_TM_REMATCH_CHUNK_SIZE)


def _parse_optional_datetime(value: str | datetime | None) -> datetime | None:
    if value is None or isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None
