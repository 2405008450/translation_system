import asyncio
import json
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException
from openpyxl import load_workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.routers import api
from app.services import term_extraction_service as extraction


@pytest.fixture
def batch(monkeypatch):
    engine = create_engine("sqlite://")
    # 仅创建提取和导出所用的列，使用真实 SQL 查询验证各文件的句段范围。
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE segments (id CHAR(32), file_record_id CHAR(32), source_text TEXT, target_text TEXT)"
        )
    project_id = uuid4()
    files = [SimpleNamespace(id=uuid4(), project_id=project_id, filename=f"{name}.docx",
                             source_language="en-US", target_language="zh-CN", term_base_id=None)
             for name in ("first", "second", "empty")]
    first_id, second_id, variant_id, hidden_id = [uuid4() for _ in range(4)]
    data = [
        (first_id, files[0].id, "Visit Acme", "访问艾克米"),
        (second_id, files[1].id, "About Acme", "关于艾克米"),
        (variant_id, files[1].id, "About Acme", "关于阿克米"),
        (hidden_id, files[1].id, "Hidden Acme", "隐藏的艾克米"),
    ]
    by_id = {file.id: file for file in files}
    monkeypatch.setattr(api, "get_file_record_model", lambda db, file_id: by_id.get(file_id))
    monkeypatch.setattr(api, "_require_file_record_read_access", lambda file, user: None)
    monkeypatch.setattr(api, "get_segment_ordering_for_file_record", lambda file: (api.Segment.id,))
    monkeypatch.setattr(api, "_apply_segment_assignment_visibility_filter",
                        lambda db, query, file, user: query.filter(api.Segment.id != hidden_id))
    monkeypatch.setattr(api, "SessionLocal", lambda: Session(engine))

    async def fake_completion(*, messages, **kwargs):
        rows = json.loads(messages[-1]["content"])["segments"]
        assert all(row["segment_id"] != str(hidden_id) for row in rows)
        terms = [{"source_text": "Acme", "target_text": row["target_text"][2:], "segment_id": row["segment_id"]}
                 for row in rows]
        return SimpleNamespace(provider="openrouter", model=extraction.TERM_EXTRACTION_MODEL,
                               content=json.dumps({"terms": terms}))

    monkeypatch.setattr(extraction, "_build_model_attempts", lambda *args: [SimpleNamespace(provider="openrouter")])
    monkeypatch.setattr(extraction, "_request_term_extraction_completion", fake_completion)
    with Session(engine) as db:
        db.connection().exec_driver_sql("INSERT INTO segments VALUES (?, ?, ?, ?)",
                                        [(sid.hex, fid.hex, src, tgt) for sid, fid, src, tgt in data])
        db.commit()
        yield db, files, (first_id, second_id, variant_id, hidden_id)
    engine.dispose()


def test_combines_visible_terms_and_exports_sources(batch, monkeypatch):
    db, (first, second, empty), (first_id, second_id, variant_id, _) = batch
    additional_ids = [second.id, second.id, empty.id]
    result = asyncio.run(api.extract_file_record_terms(
        first.id, api.TermExtractionRequest(mode="bilingual_names", additional_file_record_ids=additional_ids), db, None,
    ))
    assert result["scanned_segments"] == 3
    assert result["skipped_files"] == [empty.filename]
    by_translation = {term["target_text"]: term for term in result["terms"]}
    assert set(by_translation["艾克米"]["segment_ids"]) == {str(first_id), str(second_id)}
    assert by_translation["阿克米"]["segment_ids"] == [str(variant_id)]
    assert all(term["inconsistent_translation"] for term in result["terms"])

    monkeypatch.setattr(api, "build_xlsx_download_response", lambda filename, data: data)
    contents = api.export_file_record_terms(
        first.id, api.TermExtractionExportRequest(additional_file_record_ids=additional_ids, entries=result["terms"]),
        db, None,
    )
    workbook = load_workbook(BytesIO(contents))
    rows = list(workbook.active.values)
    workbook.close()
    assert rows[0][-1] == "来源文件"
    assert {row[1]: row[-1] for row in rows[1:]} == {"艾克米": "first.docx, second.docx", "阿克米": "second.docx"}


def test_rejects_incompatible_files_and_hidden_export_sources(batch):
    db, (first, second, _), (_, second_id, _, hidden_id) = batch
    second.target_language = "fr-FR"
    with pytest.raises(HTTPException) as error:
        asyncio.run(api.extract_file_record_terms(
            first.id, api.TermExtractionRequest(additional_file_record_ids=[second.id]), db, None,
        ))
    assert error.value.status_code == 400

    second.target_language = first.target_language
    for file_ids, segment_id in (([], second_id), ([second.id], hidden_id)):
        with pytest.raises(HTTPException) as error:
            api.export_file_record_terms(first.id, api.TermExtractionExportRequest(
                additional_file_record_ids=file_ids,
                entries=[api.TermExtractionExportEntry(source_text="Acme", target_text="艾克米", segment_ids=[segment_id])],
            ), db, None)
        assert error.value.status_code == 403


def test_rejects_files_from_another_project_or_without_read_access(batch, monkeypatch):
    db, (first, second, _), _ = batch
    payload = api.TermExtractionRequest(additional_file_record_ids=[second.id])
    second.project_id = uuid4()
    with pytest.raises(HTTPException) as error:
        asyncio.run(api.extract_file_record_terms(first.id, payload, db, None))
    assert error.value.status_code == 404

    second.project_id = first.project_id

    def require_read_access(file, user):
        if file.id == second.id:
            raise HTTPException(status_code=404)

    monkeypatch.setattr(api, "_require_file_record_read_access", require_read_access)
    with pytest.raises(HTTPException) as error:
        asyncio.run(api.extract_file_record_terms(first.id, payload, db, None))
    assert error.value.status_code == 404


def test_source_batch_scans_later_chunks_after_reaching_limit(monkeypatch):
    monkeypatch.setattr(extraction, "TERM_EXTRACTION_CHUNK_MAX_CHARS", 20)
    monkeypatch.setattr(extraction, "_build_model_attempts", lambda *args: [SimpleNamespace(provider="openrouter")])
    completion = AsyncMock(side_effect=[
        SimpleNamespace(provider="openrouter", model="test", content=json.dumps({
            "terms": [{"source_text": term, "target_text": f"{term} translation"}],
        })) for term in ("Alpha", "Beta")
    ])
    monkeypatch.setattr(extraction, "_request_term_extraction_completion", completion)
    segments = [SimpleNamespace(source_text=f"Visit the {term} company") for term in ("Alpha", "Beta")]
    result = asyncio.run(extraction.extract_terms_from_segments(
        segments, "en-US", "zh-CN", max_terms=1, scan_all_chunks=True,
    ))
    assert completion.await_count == 2
    assert [term.source_text for term in result.terms] == ["Alpha"]
    assert result.truncated
