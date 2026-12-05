from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from urllib.parse import quote
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse, FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.services.workflow_capabilities import is_standalone_proofreading
from app.services.workflow_proofreading import (
    batch_config, can_read_workflow_file, eligible_workflow_segments,
    prepare_workflow_proofreading, segment_already_reviewed,
)
from app.auth import can_access_all_projects, get_current_user, require_business_manager
from app.database import get_db
from app.models import (
    FileAssignment,
    FileRecord,
    GlossaryBase,
    Project,
    ProofreadingBatch,
    ProofreadingColumnBinding,
    ProofreadingSegmentBaseline,
    Segment,
    TermBase,
    TranslationReviewReport,
    TranslationReviewReportItem,
    User,
)
from app.services.import_task_storage import (
    cleanup_expired_import_staging,
    cleanup_import_task_staging,
    get_import_task_staging_dir,
    stage_import_file_streams,
)
from app.services.proofreading import (
    create_batch_from_workbook,
    get_latest_generation_error_segment_ids,
    load_exported_batch,
    preview_workbook,
    run_generate_batch,
    run_export_batch,
    serialize_batch,
    proofreading_error_message,
)
from app.services.llm_service import LLMConfigurationError, validate_provider_choice
from app.services.document_alignment.segments import ensure_document_pair_segments_complete
from app.services.document_alignment.export import build_export_readiness, export_batch_is_busy, is_xlsx_pair, target_revision_export_available
from app.services.file_export_queue import queue_file_export
from app.services.file_record_service import delete_proofreading_batch

router = APIRouter()


class ProofreadingTargetMapping(BaseModel):
    target_column: int
    target_language: str


class ProofreadingSheetMapping(BaseModel):
    sheet_index: int
    header_row: int
    source_column: int
    targets: list[ProofreadingTargetMapping] = Field(default_factory=list)


class ProofreadingBatchCreateRequest(BaseModel):
    preview_token: str
    source_language: str
    mappings: list[ProofreadingSheetMapping] = Field(default_factory=list)


class ProofreadingGenerateRequest(BaseModel):
    provider: Literal["auto", "deepseek", "openrouter"] = "auto"
    model: str | None = None
    user_instructions: str = Field(default="", max_length=12000)
    retry_scope: Literal["all", "failed_only", "unreviewed"] = "all"
    term_base_ids: list[UUID] | None = None
    glossary_base_ids: list[UUID] | None = None


def _parse_json_uuid_strings(raw_value: str | None) -> list[str]:
    try:
        values = json.loads(raw_value or "[]")
    except (TypeError, ValueError):
        return []
    result: list[str] = []
    for item in values if isinstance(values, list) else []:
        try:
            result.append(str(UUID(str(item))))
        except (TypeError, ValueError):
            continue
    return list(dict.fromkeys(result))


def _validate_resource_uuid_ids(db: Session, model_cls, ids: list[UUID], not_found_detail: str) -> list[UUID]:
    normalized = list(dict.fromkeys(ids))
    if not normalized:
        return []
    existing_ids = {row[0] for row in db.query(model_cls.id).filter(model_cls.id.in_(normalized)).all()}
    if any(item not in existing_ids for item in normalized):
        raise HTTPException(status_code=404, detail=not_found_detail)
    return normalized


class ProofreadingExportTaskRequest(BaseModel):
    format: Literal[
        "proofreading_docx_revisions",
        "proofreading_docx_target_revisions",
        "proofreading_docx_layout",
        "proofreading_docx_ordered",
        "proofreading_audit_xlsx",
        "proofreading_xlsx_original",
        "proofreading_xlsx_target",
    ]
    acknowledge_warnings: bool = False


def _get_project_or_404(db: Session, project_id: UUID) -> Project:
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="项目不存在。")
    return project


def _get_batch_or_404(db: Session, batch_id: UUID) -> ProofreadingBatch:
    batch = db.query(ProofreadingBatch).filter(ProofreadingBatch.id == batch_id).first()
    if not batch:
        raise HTTPException(status_code=404, detail="校对批次不存在。")
    return batch


def _require_batch_access(db: Session, batch: ProofreadingBatch, user: User) -> None:
    if can_access_all_projects(user):
        return
    files = db.query(FileRecord).join(ProofreadingColumnBinding).filter(ProofreadingColumnBinding.batch_id == batch.id).all()
    if not any(can_read_workflow_file(db, file, user) for file in files):
        raise HTTPException(404, "校对任务不存在或未分配给当前用户。")


@router.post("/file-records/{file_record_id}/workflow/proofreading/prepare")
def prepare_file_workflow_proofreading(
    file_record_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    file = db.get(FileRecord, file_record_id)
    if file is None or not can_read_workflow_file(db, file, current_user):
        raise HTTPException(404, "任务不存在或未分配给当前用户。")
    batch = prepare_workflow_proofreading(db, file, current_user)
    db.commit()
    return {"batch_id": str(batch.id) if batch else None}


def _load_preview_file(preview_token: str) -> tuple[str, bytes]:
    token = (preview_token or "").strip()
    if not token or any(char not in "0123456789abcdef-" for char in token.lower()):
        raise HTTPException(status_code=400, detail="预览令牌无效。")
    task_dir = get_import_task_staging_dir(token)
    files = sorted(path for path in task_dir.iterdir() if path.is_file()) if task_dir.exists() else []
    if len(files) != 1:
        raise HTTPException(status_code=410, detail="预览文件已过期，请重新上传。")
    staged_path = files[0]
    original_name = staged_path.name.split("_", 1)[1] if "_" in staged_path.name else staged_path.name
    return original_name, staged_path.read_bytes()


@router.post("/projects/{project_id}/proofreading/preview")
async def preview_proofreading_workbook(
    project_id: UUID,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_business_manager),
):
    project = _get_project_or_404(db, project_id)
    if not is_standalone_proofreading(project):
        raise HTTPException(status_code=400, detail="当前项目不是“校对”工作流。")
    filename = file.filename or "proofreading.xlsx"
    if Path(filename).suffix.lower() != ".xlsx":
        raise HTTPException(status_code=400, detail="校对工作流一期仅支持 .xlsx 文件。")
    cleanup_expired_import_staging()
    preview_token = str(uuid4())
    try:
        staged = await asyncio.to_thread(
            stage_import_file_streams,
            preview_token,
            [(filename, file.file)],
            max_files=1,
        )
        raw_bytes = Path(str(staged[0]["path"])).read_bytes()
        result = await asyncio.to_thread(preview_workbook, raw_bytes, filename)
    except Exception as exc:  # noqa: BLE001
        cleanup_import_task_staging(preview_token)
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {**result, "preview_token": preview_token}


@router.post("/projects/{project_id}/proofreading-batches")
def create_proofreading_batch(
    project_id: UUID,
    payload: ProofreadingBatchCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_business_manager),
):
    project = _get_project_or_404(db, project_id)
    filename, raw_bytes = _load_preview_file(payload.preview_token)
    try:
        batch = create_batch_from_workbook(
            db,
            project=project,
            current_user=current_user,
            raw_bytes=raw_bytes,
            filename=filename,
            source_language=payload.source_language,
            mappings=[mapping.model_dump() for mapping in payload.mappings],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        cleanup_import_task_staging(payload.preview_token)
    return serialize_batch(db, batch)


@router.get("/projects/{project_id}/proofreading-batches")
def list_proofreading_batches(
    project_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_business_manager),
):
    _get_project_or_404(db, project_id)
    batches = (
        db.query(ProofreadingBatch)
        .filter(ProofreadingBatch.project_id == project_id)
        .order_by(ProofreadingBatch.created_at.desc())
        .all()
    )
    return {"items": [serialize_batch(db, batch) for batch in batches]}


@router.get("/proofreading-batches/{batch_id}")
def get_proofreading_batch(
    batch_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    batch = _get_batch_or_404(db, batch_id)
    _require_batch_access(db, batch, current_user)
    payload = serialize_batch(db, batch)
    if not can_access_all_projects(current_user):
        payload["bindings"] = [binding for binding in payload["bindings"]
                               if can_read_workflow_file(db, db.get(FileRecord, UUID(binding["file_record_id"])), current_user)]
    return payload


@router.delete("/proofreading-batches/{batch_id}")
def remove_proofreading_batch(
    batch_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_business_manager),
):
    """删除校对批次及其对齐数据、绑定的语言任务文件。"""
    batch = _get_batch_or_404(db, batch_id)
    if batch.status in {"aligning", "queued", "running", "canceling"}:
        raise HTTPException(status_code=409, detail="任务正在运行，请先暂停或取消后再删除。")
    if batch.export_status in {"queued", "running"}:
        raise HTTPException(status_code=409, detail="导出任务正在运行，请稍后再删除。")
    delete_proofreading_batch(db, batch)
    return {"message": "任务已删除。"}


def prepare_proofreading_generation(db, batch_id, payload, current_user, *, segment_ids=None, merge_run_id=None):
    """统一准备单文件或合并视图子任务，由调用方提交后调度。"""
    batch = db.query(ProofreadingBatch).filter_by(id=batch_id).with_for_update().populate_existing().first()
    if batch is None:
        raise HTTPException(404, "校对任务不存在。")
    _require_batch_access(db, batch, current_user)
    workflow_ids = None
    if batch.batch_kind == "workflow_segments":
        from app.services.file_operation_lock_service import clear_stale_file_operation_lock
        for file in db.query(FileRecord).join(ProofreadingColumnBinding).filter(ProofreadingColumnBinding.batch_id == batch.id):
            clear_stale_file_operation_lock(db, file)
            if file.active_operation:
                raise HTTPException(409, "文件正在被其他任务锁定。")
    if batch.batch_kind == "workflow_segments" or not can_access_all_projects(current_user):
        workflow_ids = [str(segment.id) for segment in eligible_workflow_segments(db, batch, current_user)]
        if not workflow_ids and not eligible_workflow_segments(db, batch, current_user, include_protected=True):
            raise HTTPException(403, "当前没有有权校对的未确认非空句段。")
    if batch.status in {"queued", "running", "canceling"}:
        raise HTTPException(status_code=409, detail="当前校对批次正在运行。")
    if batch.status not in {"ready", "partial_failed", "failed", "canceled"} and not (
        batch.status == "completed" and eligible_workflow_segments(db, batch, current_user, include_protected=True)
    ):
        raise HTTPException(status_code=409, detail=f"当前状态（{batch.status}）不可启动校对。")
    if getattr(batch, "batch_kind", "xlsx_columns") == "document_pair" and getattr(batch, "workflow_stage", "not_applicable") != "proofreading":
        raise HTTPException(status_code=409, detail="请先完成对齐再开始校对。")
    ensure_document_pair_segments_complete(db, batch)
    provider = payload.provider
    model = (payload.model or "").strip() or None
    user_instructions = payload.user_instructions.strip()
    retry_scope = payload.retry_scope
    if workflow_ids is not None and retry_scope == "failed_only":
        failed_ids = get_latest_generation_error_segment_ids(db, batch.id)
        if batch.status in {"failed", "canceled"}:
            generation_ids = json.loads(batch.config_json or "{}").get("generation", {}).get("segment_ids", [])
            for baseline, segment in db.query(ProofreadingSegmentBaseline, Segment).join(Segment).filter(ProofreadingSegmentBaseline.batch_id == batch.id):
                if str(segment.id) in generation_ids and not segment_already_reviewed(segment, baseline):
                    failed_ids.add(segment.id)
        workflow_ids = [value for value in workflow_ids if UUID(value) in failed_ids]
        if not workflow_ids:
            raise HTTPException(409, "当前分配范围内没有可重试的失败项。")
    if payload.retry_scope == "unreviewed":
        rows = db.query(ProofreadingSegmentBaseline, Segment).join(Segment).filter(
            ProofreadingSegmentBaseline.batch_id == batch.id,
        ).all()
        pending_ids = {str(segment.id) for baseline, segment in rows if not segment_already_reviewed(segment, baseline)}
        if workflow_ids is None:
            workflow_ids = list(pending_ids)
        else:
            workflow_ids = [value for value in workflow_ids if value in pending_ids]
        if not workflow_ids:
            raise HTTPException(409, "没有尚未校对的句段。")
    if segment_ids is not None:
        workflow_ids = [value for value in (workflow_ids or []) if value in segment_ids]
        if not workflow_ids:
            raise HTTPException(409, "当前范围没有可校对句段。")
    if retry_scope == "failed_only" and workflow_ids is None and not get_latest_generation_error_segment_ids(db, batch.id):
        raise HTTPException(status_code=409, detail="当前批次没有可重试的生成失败项。")
    pending_query = db.query(Segment.id).join(
        ProofreadingSegmentBaseline, ProofreadingSegmentBaseline.segment_id == Segment.id,
    ).filter(
        ProofreadingSegmentBaseline.batch_id == batch.id,
        Segment.status != "confirmed", Segment.auto_write_protection != "protected",
        Segment.target_text != "",
    )
    if workflow_ids is not None:
        pending_query = pending_query.filter(Segment.id.in_([UUID(value) for value in workflow_ids]))
    if pending_query.first() is not None:
        try:
            validate_provider_choice(provider=provider, model_override=model)
        except LLMConfigurationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    try:
        batch_config = json.loads(batch.config_json or "{}")
    except (TypeError, ValueError, json.JSONDecodeError):
        batch_config = {}
    if not isinstance(batch_config, dict):
        batch_config = {}
    previous_generation = batch_config.get("generation") if isinstance(batch_config.get("generation"), dict) else {}
    bound_files = (
        db.query(FileRecord)
        .join(ProofreadingColumnBinding, ProofreadingColumnBinding.file_record_id == FileRecord.id)
        .filter(ProofreadingColumnBinding.batch_id == batch.id)
        .all()
    )
    resolved_term_base_ids: list[str] | None = None
    if payload.term_base_ids is not None:
        validated_term_ids = _validate_resource_uuid_ids(db, TermBase, payload.term_base_ids, "选择的术语库不存在。")
        resolved_term_base_ids = [str(tid) for tid in validated_term_ids]
        serialized_term_ids = json.dumps(resolved_term_base_ids)
        primary_term_base_id = validated_term_ids[0] if validated_term_ids else None
        for bound_file in bound_files:
            bound_file.term_base_ids = serialized_term_ids
            bound_file.term_base_id = primary_term_base_id
    elif isinstance(previous_generation.get("term_base_ids"), list):
        resolved_term_base_ids = [str(item) for item in previous_generation["term_base_ids"]]

    resolved_glossary_base_ids: list[str] | None = None
    if payload.glossary_base_ids is not None:
        validated_glossary_ids = _validate_resource_uuid_ids(db, GlossaryBase, payload.glossary_base_ids, "选择的词汇表不存在。")
        resolved_glossary_base_ids = [str(gid) for gid in validated_glossary_ids]
        serialized_glossary_ids = json.dumps(resolved_glossary_base_ids)
        for bound_file in bound_files:
            bound_file.glossary_base_ids = serialized_glossary_ids
    elif isinstance(previous_generation.get("glossary_base_ids"), list):
        resolved_glossary_base_ids = [str(item) for item in previous_generation["glossary_base_ids"]]

    batch_config["generation"] = {
        "provider": provider,
        "model": model or "",
        "user_instructions": user_instructions,
        "retry_scope": retry_scope,
        "started_by_id": str(current_user.id),
        "run_id": str(uuid4()),
        **({"term_base_ids": resolved_term_base_ids} if resolved_term_base_ids is not None else {}),
        **({"glossary_base_ids": resolved_glossary_base_ids} if resolved_glossary_base_ids is not None else {}),
        **({"merge_run_id": str(merge_run_id)} if merge_run_id else {}),
        **({"segment_ids": workflow_ids} if workflow_ids is not None else {}),
    }
    batch.config_json = json.dumps(batch_config, ensure_ascii=False)
    batch.cancel_requested = False
    batch.status = "queued"
    batch.progress = 0
    batch.message = "校对任务已排队。"
    batch.error_message = ""
    batch.export_status = "idle"
    batch.export_progress = 0
    batch.export_error_message = ""
    batch.export_filename = ""
    batch.export_path = ""
    batch.finished_at = None
    return batch, batch_config


@router.post("/proofreading-batches/{batch_id}/generate")
def generate_proofreading_batch(
    batch_id: UUID,
    payload: ProofreadingGenerateRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    batch, batch_config = prepare_proofreading_generation(db, batch_id, payload, current_user)
    provider = batch_config["generation"]["provider"]
    model = batch_config["generation"]["model"] or None
    user_instructions = batch_config["generation"]["user_instructions"]
    retry_scope = batch_config["generation"]["retry_scope"]
    queued_batch_id = batch.id
    queued_user_id = current_user.id
    db.commit()
    background_tasks.add_task(
        run_generate_batch,
        queued_batch_id,
        queued_user_id,
        provider,
        model,
        user_instructions,
        retry_scope,
        batch_config["generation"]["run_id"],
    )
    return {"batch_id": str(queued_batch_id), "status": "queued"}


@router.post("/proofreading-batches/{batch_id}/cancel")
def cancel_proofreading_batch(
    batch_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    batch = db.query(ProofreadingBatch).filter_by(id=batch_id).with_for_update().populate_existing().first()
    if batch is None:
        raise HTTPException(404, "校对任务不存在。")
    _require_batch_access(db, batch, current_user)
    generation = batch_config(batch).get("generation", {})
    if not can_access_all_projects(current_user) and generation.get("started_by_id") != str(current_user.id):
        raise HTTPException(403, "只有启动者或管理人员可以取消校对。")
    if batch.status not in {"queued", "running", "canceling"}:
        raise HTTPException(status_code=409, detail="当前校对批次不在运行中，无法取消。")
    batch.cancel_requested = True
    batch.message = "正在取消校对。"
    if batch.status == "queued":
        batch.status = "canceled"
        batch.message = "校对已取消。"
        batch.finished_at = batch.finished_at or datetime.now(timezone.utc).replace(tzinfo=None)
    else:
        batch.status = "canceling"
    db.commit()
    return serialize_batch(db, batch)


@router.post("/proofreading-batches/{batch_id}/exports")
def export_proofreading_batch(
    batch_id: UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    _: User = Depends(require_business_manager),
):
    batch = _get_batch_or_404(db, batch_id)
    if batch.status in {"ready", "queued", "running", "canceling"}:
        raise HTTPException(status_code=409, detail="请先完成 LLM 校对，再生成合并 Excel。")
    if batch.export_status in {"queued", "running"}:
        raise HTTPException(status_code=409, detail="校对版 Excel 正在生成。")
    batch.export_status = "queued"
    batch.export_progress = 0
    batch.export_error_message = ""
    db.commit()
    background_tasks.add_task(run_export_batch, batch.id)
    return {"batch_id": str(batch.id), "export_status": "queued"}


@router.get("/proofreading-batches/{batch_id}/export-readiness")
def get_proofreading_export_readiness(
    batch_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    batch = _get_batch_or_404(db, batch_id)
    _require_batch_access(db, batch, current_user)
    readiness = build_export_readiness(db, batch)
    db.commit()
    return readiness


@router.post("/proofreading-batches/{batch_id}/export-tasks")
def create_proofreading_export_task(
    batch_id: UUID,
    payload: ProofreadingExportTaskRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    batch = _get_batch_or_404(db, batch_id)
    _require_batch_access(db, batch, current_user)
    if export_batch_is_busy(batch):
        raise HTTPException(status_code=409, detail="请先完成或结束当前解析、对齐或校对任务再导出。")
    readiness = build_export_readiness(db, batch)
    if payload.format not in readiness["available_formats"]:
        reason = readiness.get("unavailable_formats", {}).get(payload.format)
        if reason:
            raise HTTPException(status_code=400, detail=reason)
        if payload.format == "proofreading_docx_target_revisions":
            raise HTTPException(
                status_code=400,
                detail="该批次没有可用的目标 DOCX 原件；历史批次请重新导入双文档后再导出。",
            )
        raise HTTPException(status_code=400, detail="当前校对批次不支持所选导出格式。")
    requires_warning_ack = (
        readiness["has_warnings"]
        and payload.format != "proofreading_audit_xlsx"
    )
    if requires_warning_ack and not payload.acknowledge_warnings:
        raise HTTPException(status_code=409, detail={
            "message": "导出内容仍有未确认或待处理项目。",
            "readiness": readiness,
        })
    binding = db.query(ProofreadingColumnBinding).filter_by(batch_id=batch.id).order_by(
        ProofreadingColumnBinding.sheet_index,
    ).first()
    if binding is None:
        raise HTTPException(status_code=400, detail="校对批次没有可导出的文件绑定。")
    db.commit()
    task = queue_file_export(
        db,
        file_record_id=binding.file_record_id,
        export_type=payload.format,
        current_user=current_user,
    )
    return JSONResponse(status_code=202, content=task)


@router.get("/proofreading-batches/{batch_id}/exports/latest")
def download_proofreading_batch_export(
    batch_id: UUID,
    db: Session = Depends(get_db),
    _: User = Depends(require_business_manager),
):
    batch = _get_batch_or_404(db, batch_id)
    try:
        content, filename = load_exported_batch(batch)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"}
    return StreamingResponse(
        iter([content]),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=headers,
    )


@router.get("/file-records/{file_record_id}/proofreading-baselines")
def get_file_proofreading_baselines(
    file_record_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    file_record = db.query(FileRecord).filter(FileRecord.id == file_record_id).first()
    if not file_record:
        raise HTTPException(status_code=404, detail="任务不存在。")
    if not can_access_all_projects(current_user):
        assigned = db.query(FileAssignment.id).filter(
            FileAssignment.file_record_id == file_record_id,
            FileAssignment.assignee_id == current_user.id,
            FileAssignment.status == "active",
        ).first()
        if not assigned:
            raise HTTPException(status_code=404, detail="任务不存在或未分配给当前用户。")
    binding = db.query(ProofreadingColumnBinding).filter(
        ProofreadingColumnBinding.file_record_id == file_record_id,
    ).first()
    # 兼容由旧后端进程生成的双文档任务：进入工作台时幂等补齐所有纯增译项，
    # 确保“有译文、无原文”的内容不会因历史物化逻辑而永久丢失。
    if binding is not None:
        batch = db.get(ProofreadingBatch, binding.batch_id)
        if batch is not None and batch.batch_kind == "document_pair":
            ensure_document_pair_segments_complete(db, batch)
            db.commit()
    rows = (
        db.query(ProofreadingSegmentBaseline, Segment)
        .join(Segment, Segment.id == ProofreadingSegmentBaseline.segment_id)
        .filter(Segment.file_record_id == file_record_id)
        .order_by(Segment.display_index)
        .all()
    )
    batch = db.get(ProofreadingBatch, binding.batch_id) if binding else None
    workflow_mode = batch is not None and batch.batch_kind == "workflow_segments"
    if workflow_mode:
        step_id = batch_config(batch).get("workflow_step_id")
        rows = [(baseline, segment) for baseline, segment in rows if str(segment.workflow_step_id) == step_id]
        if not rows:
            binding = None
    is_proofreading = binding is not None and not workflow_mode
    proofreading_context = None
    review_items_by_segment: dict[UUID, TranslationReviewReportItem] = {}
    if binding is not None:
        batch = db.get(ProofreadingBatch, binding.batch_id)
        try:
            config = json.loads(batch.config_json or "{}") if batch else {}
        except (TypeError, ValueError, json.JSONDecodeError):
            config = {}
        generation = config.get("generation") if isinstance(config, dict) else {}
        if not isinstance(generation, dict):
            generation = {}
        latest_report = (
            db.query(TranslationReviewReport)
            .filter(TranslationReviewReport.proofreading_batch_id == binding.batch_id)
            .order_by(TranslationReviewReport.created_at.desc())
            .first()
        )
        # 每个句段取跨轮次中最新的一条记录：仅重试失败项或被取消的运行只会产生部分
        # 报告，不能让此前成功修改的句段丢失修改理由。已解决的失败项不再展示。
        review_items = (
            db.query(TranslationReviewReportItem)
            .join(TranslationReviewReport, TranslationReviewReport.id == TranslationReviewReportItem.report_id)
            .filter(
                TranslationReviewReport.proofreading_batch_id == binding.batch_id,
                TranslationReviewReportItem.file_record_id == file_record_id,
                TranslationReviewReportItem.segment_id.is_not(None),
                TranslationReviewReportItem.status != "resolved",
            )
            .order_by(
                TranslationReviewReport.created_at.desc(),
                TranslationReviewReportItem.created_at.desc(),
            )
            .all()
        )
        baseline_by_segment = {baseline.segment_id: baseline for baseline, _ in rows}
        for review_item in review_items:
            baseline = baseline_by_segment.get(review_item.segment_id)
            if workflow_mode and baseline and review_item.created_at and baseline.created_at and review_item.created_at < baseline.created_at:
                continue
            if review_item.segment_id is not None:
                review_items_by_segment.setdefault(review_item.segment_id, review_item)
        latest_llm_segment = (
            db.query(Segment)
            .filter(
                Segment.file_record_id == file_record_id,
                Segment.llm_provider.is_not(None),
                Segment.source == "llm_review",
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
        eligible = eligible_workflow_segments(db, batch, current_user)
        protected_count = sum(s.auto_write_protection == "protected" for s in eligible_workflow_segments(
            db, batch, current_user, include_protected=True,
        ))
        effective_term_base_ids = (
            list(dict.fromkeys(str(item) for item in generation["term_base_ids"]))
            if isinstance(generation.get("term_base_ids"), list)
            else _parse_json_uuid_strings(getattr(file_record, "term_base_ids", "[]"))
        )
        effective_glossary_base_ids = (
            list(dict.fromkeys(str(item) for item in generation["glossary_base_ids"]))
            if isinstance(generation.get("glossary_base_ids"), list)
            else _parse_json_uuid_strings(getattr(file_record, "glossary_base_ids", "[]"))
        )
        proofreading_context = {
            "can_generate": bool(eligible or protected_count),
            "can_cancel": can_access_all_projects(current_user) or generation.get("started_by_id") == str(current_user.id),
            "eligible_segments": len(eligible),
            "skipped_protected_segments": protected_count,
            "workflow_step_id": str(config.get("workflow_step_id") or ""),
            "pair_format": "xlsx" if batch and is_xlsx_pair(batch) else "document",
            "batch_id": str(binding.batch_id),
            "batch_kind": getattr(batch, "batch_kind", "xlsx_columns") if batch else "xlsx_columns",
            "workflow_stage": getattr(batch, "workflow_stage", "not_applicable") if batch else "not_applicable",
            "alignment_status": getattr(batch, "alignment_status", "not_applicable") if batch else "not_applicable",
            "batch_status": batch.status if batch else "",
            "batch_progress": int(batch.progress or 0) if batch else 0,
            "sheet_name": binding.sheet_name,
            "source_language": batch.source_language if batch else (file_record.source_language or ""),
            "target_language": binding.target_language,
            "provider": str(generation.get("provider") or "auto"),
            "model": str(generation.get("model") or ""),
            "user_instructions": str(generation.get("user_instructions") or ""),
            "actual_provider": str(actual_provider or ""),
            "actual_model": str(actual_model or ""),
            "term_base_ids": effective_term_base_ids,
            "glossary_base_ids": effective_glossary_base_ids,
            "failed_segments": int(batch.failed_segments or 0) if batch else 0,
            "target_revision_export_available": bool(
                batch and target_revision_export_available(batch)
            ),
        }
    return {
        "is_proofreading": is_proofreading,
        "proofreading_context": proofreading_context,
        "items": [
            {
                "segment_id": str(segment.id),
                "sentence_id": segment.sentence_id,
                "original_target_text": baseline.original_target_text,
                "llm_reviewed": segment_already_reviewed(segment, baseline) if workflow_mode else segment.source == "llm_review" and bool(segment.llm_provider),
                "review_suggestion": (
                    proofreading_error_message(review_items_by_segment[segment.id].reason)
                    if segment.id in review_items_by_segment
                    and review_items_by_segment[segment.id].category_key == "generation_error"
                    else review_items_by_segment[segment.id].reason
                    if segment.id in review_items_by_segment
                    else ""
                ),
                "review_category": (
                    review_items_by_segment[segment.id].category_key
                    if segment.id in review_items_by_segment
                    else ""
                ),
                "review_confidence": (
                    review_items_by_segment[segment.id].confidence
                    if segment.id in review_items_by_segment
                    else ""
                ),
                "source_cell_ref": baseline.source_cell_ref,
                "target_cell_ref": baseline.target_cell_ref,
                "sheet_index": baseline.sheet_index,
                "row_index": baseline.row_index,
            }
            for baseline, segment in rows
        ]
    }


# 合并视图只协调普通工作流文件，仍复用每个文件的校对批次。
class MergeProofreadingRequest(ProofreadingGenerateRequest):
    retry_scope: Literal["all", "failed_only", "unreviewed"] = "unreviewed"
    file_id: UUID | None = None


class MergeProofreadingExportRequest(ProofreadingExportTaskRequest):
    file_id: UUID | None = None


@router.get("/merge-views/{view_id}/proofreading/context")
def merge_proofreading_context(view_id: UUID, file_ids: str = "", db: Session = Depends(get_db),
                               current_user: User = Depends(get_current_user)):
    from app.services.merge_proofreading import context
    _, files = context(db, view_id, current_user)
    requested = set(file_ids.split(",")) if file_ids else None
    return {"files": [{"file_record_id": str(file.id), **get_file_proofreading_baselines(file.id, db, current_user)}
                      for file in files if requested is None or str(file.id) in requested]}


@router.post("/merge-views/{view_id}/proofreading/preview")
def preview_merge_proofreading(view_id: UUID, payload: MergeProofreadingRequest,
                               db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    from app.services.merge_proofreading import preview
    return preview(db, view_id, current_user, payload.model_dump(mode="json"))


@router.get("/merge-views/{view_id}/proofreading/export-readiness")
def merge_proofreading_export_readiness(view_id: UUID, file_id: UUID | None = None,
                                       db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    from app.services.merge_proofreading import preview
    return preview(db, view_id, current_user, {"file_id": str(file_id) if file_id else None}, "export")


async def _start_merge_proofreading(db, view_id, user, payload, kind):
    from app.services.merge_proofreading import create_run, dispatch_run, serialize_run, context
    from app.models import MergeProofreadingItem
    run = create_run(db, view_id, user, payload.model_dump(mode="json"), kind)
    try:
        await dispatch_run(run.id)
    except Exception as error:
        run.status = "failed"
        for item in db.query(MergeProofreadingItem).filter_by(run_id=run.id, status="pending"):
            item.status, item.message = "failed", "后台队列不可用，任务未开始，请重试。"
        db.commit()
        raise HTTPException(503, "后台队列不可用，任务未开始，请重试。") from error
    _, files = context(db, view_id, user)
    return JSONResponse(status_code=202, content=serialize_run(db, run, {file.id for file in files}))


@router.post("/merge-views/{view_id}/proofreading/runs")
async def start_merge_proofreading(view_id: UUID, payload: MergeProofreadingRequest,
                                  db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return await _start_merge_proofreading(db, view_id, current_user, payload, "proofreading")


@router.post("/merge-views/{view_id}/proofreading/export-tasks")
async def start_merge_proofreading_export(view_id: UUID, payload: MergeProofreadingExportRequest,
                                         db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return await _start_merge_proofreading(db, view_id, current_user, payload, "export")


@router.get("/merge-views/{view_id}/proofreading/runs")
def list_merge_proofreading_runs(view_id: UUID, db: Session = Depends(get_db),
                                 current_user: User = Depends(get_current_user)):
    from app.models import MergeProofreadingRun
    from app.services.merge_proofreading import context, serialize_run
    _, files = context(db, view_id, current_user)
    query = db.query(MergeProofreadingRun).filter_by(view_id=view_id)
    if not can_access_all_projects(current_user):
        query = query.filter_by(created_by_id=current_user.id)
    runs = query.order_by(MergeProofreadingRun.created_at.desc()).limit(20).all()
    return {"items": [serialize_run(db, run, {file.id for file in files}) for run in runs]}


@router.get("/merge-views/{view_id}/proofreading/runs/{run_id}")
def get_merge_proofreading_run(view_id: UUID, run_id: UUID, db: Session = Depends(get_db),
                               current_user: User = Depends(get_current_user)):
    from app.services.merge_proofreading import get_run, serialize_run
    run, visible = get_run(db, view_id, run_id, current_user)
    return serialize_run(db, run, visible)


@router.post("/merge-views/{view_id}/proofreading/runs/{run_id}/cancel")
def cancel_merge_proofreading_run(view_id: UUID, run_id: UUID, db: Session = Depends(get_db),
                                  current_user: User = Depends(get_current_user)):
    from app.services.merge_proofreading import get_run, cancel_run, serialize_run
    from app.models import MergeProofreadingRun
    run, visible = get_run(db, view_id, run_id, current_user)
    run = db.query(MergeProofreadingRun).filter_by(id=run.id).with_for_update().populate_existing().one()
    cancel_run(db, run, current_user)
    return serialize_run(db, run, visible)


@router.get("/merge-views/{view_id}/proofreading/runs/{run_id}/download")
def download_merge_proofreading_export(view_id: UUID, run_id: UUID, db: Session = Depends(get_db),
                                       current_user: User = Depends(get_current_user)):
    from datetime import timedelta
    from app.models import MergeProofreadingItem
    from app.services.merge_proofreading import get_run, now
    run, visible = get_run(db, view_id, run_id, current_user)
    item_file_ids = {value for (value,) in db.query(MergeProofreadingItem.file_record_id).filter_by(run_id=run.id)}
    if not item_file_ids.issubset(visible):
        raise HTTPException(403, "部分文件已失去访问权限，无法下载整包。")
    if run.kind != "export" or run.status not in {"completed", "partial_failed", "canceled"} or not run.result_path:
        raise HTTPException(409, "打包导出尚未完成或没有成功文件。")
    if now() - run.created_at > timedelta(hours=24) or not Path(run.result_path).is_file():
        raise HTTPException(410, "导出文件已过期，请重新导出。")
    return FileResponse(run.result_path, media_type="application/zip", filename=f"校对文件_{run.id.hex[:8]}.zip",
                        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
