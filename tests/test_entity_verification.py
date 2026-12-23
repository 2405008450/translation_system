import asyncio
import json
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import httpx
import pytest

from app.routers import api
from app.services import entity_verification as ev
from app.services.glossary_matcher import GlossaryMatch
from app.services.llm_service import LLMTranslationTask, _build_messages, _build_paragraph_messages, ParagraphTaskGroup

NAME = "环境及生态局"
TARGET = "Environment and Ecology Bureau"
URL = "https://www.eeb.gov.hk/page"
QUOTE = f"{NAME} ({TARGET})"
TASK = LLMTranslationTask("1", "none", f"{NAME}今天公布计划。", "zh-CN", "en-US")


def completion(terms, url=URL):
    return SimpleNamespace(content=json.dumps({"terms": terms}), annotations=[
        {"type": "url_citation", "url_citation": {"url": url}}])


@pytest.fixture
def setup(monkeypatch):
    settings = SimpleNamespace(openrouter_api_key="mock", entity_web_domains="gov.hk,gov.mo",
                               entity_web_max_terms=20, online_term_search_max_results=5,
                               online_term_search_max_uses=2, online_term_search_model=None,
                               online_term_search_engine="auto")
    monkeypatch.setattr(ev, "get_settings", lambda: settings)
    ev._cache.clear()
    extract = completion([{"source_text": name, "domain": "gov.hk"}
                          for name in [NAME, NAME, "并不存在", "其他部门"]])
    lookup = completion([dict(source_url=URL, target_text=TARGET, evidence=QUOTE)])
    chat = AsyncMock(side_effect=[extract, lookup])
    monkeypatch.setattr(ev, "request_chat_completion", chat)
    monkeypatch.setattr(ev, "_read_page", AsyncMock(return_value=QUOTE))
    return settings, chat, extract, lookup


async def collect(tasks, user="user"):
    return [event async for event in ev.verify_names(tasks, "zh-CN", "en-US", "openrouter", None, user)]


def test_extract_lookup_cache_and_injection(setup):
    settings, chat, extract, lookup = setup
    tasks = [TASK, replace(TASK, sentence_id="2"), replace(TASK, sentence_id="3", should_translate=False)]
    chat.side_effect = [extract, lookup, extract, extract, lookup]
    events = asyncio.run(collect(tasks))
    items = events[-2]["items"]
    assert len(items) == 1 and items[0]["status"] == "verified"
    search = chat.call_args.kwargs
    assert "今天公布" not in str(search)
    assert [tool["type"] for tool in search["tools"]] == ["openrouter:web_search", "openrouter:web_fetch"]
    assert all(tool["parameters"]["allowed_domains"] == ["gov.hk"] for tool in search["tools"])
    updated = ev.apply_verified(tasks, items)
    assert TARGET in str(_build_messages(updated[0]))
    assert TARGET in str(_build_paragraph_messages(ParagraphTaskGroup(updated)))
    assert not updated[2].glossary_matches and not TASK.glossary_matches
    assert asyncio.run(collect(tasks))[-2]["items"] == items
    assert chat.await_count == 3
    asyncio.run(collect(tasks, "another"))
    assert chat.await_count == 5


def test_paired_pages_require_both_names(setup):
    url = "https://www.eeb.gov.hk/sc/message_index.html"
    other = url.replace("/sc/", "/en/")
    _, chat, extract, _ = setup
    answer = completion([dict(source_url=url, target_text=TARGET, evidence="")], url)
    chat.side_effect = [extract, answer, extract, answer]
    ev._read_page.side_effect = [NAME, TARGET, NAME, "Other"]
    item = asyncio.run(collect([TASK]))[-2]["items"][0]
    assert item["target_url"] == other and item["source_url"] == url
    assert item["status"] == "verified"
    assert asyncio.run(collect([TASK], "new"))[-2]["items"][0]["status"] == "unverified"
    assert ev._paired_urls(url, "zh", "fr") is None
    assert ev._paired_urls(other, "en", "zh-HK") == (other, url.replace("/sc/", "/tc/"))


def test_existing_terms_and_context(setup):
    _, chat, *_ = setup
    match = GlossaryMatch(uuid4(), "user", NAME, "custom")
    tasks = [replace(TASK, glossary_matches=[match]), replace(TASK, source_text="其他部门", should_translate=False)]
    assert asyncio.run(collect(tasks))[-1]["total"] == 0
    assert chat.await_count == 1 and "其他部门" not in str(chat.call_args)
    assert ev.apply_verified(tasks, [dict(source_text=NAME, target_text=TARGET, status="verified")]) == tasks


@pytest.mark.parametrize("url", ["https://gov.hk.example.org/x", "https://fakegov.hk",
                                 "http://gov.hk", "https://gov.hk@localhost",
                                 "https://gov.hk:444", "https://gov.hk\\@example.com"])
def test_reject_invalid_host(url):
    assert not ev._allowed_url(url, "gov.hk")


@pytest.mark.parametrize("reason", ["citation", "page", "conflict", "missing", "timeout"])
def test_insufficient_evidence(setup, reason):
    _, chat, extract, lookup = setup
    if reason == "citation":
        lookup.annotations.clear()
    elif reason == "page":
        ev._read_page.return_value = "Other name"
    elif reason == "conflict":
        lookup.content = json.dumps(json.loads(lookup.content)["terms"] * 2)
    elif reason == "missing":
        lookup.content = lookup.content.replace(TARGET, "Unsupported", 1)
    else:
        chat.side_effect = [extract, TimeoutError()]
    items = asyncio.run(collect([TASK]))[-2]["items"]
    assert items[0]["status"] in ("unverified", "failed")
    assert ev.apply_verified([TASK], items) == [TASK]
    assert not ev._cache


def test_html_and_defaults(setup):
    assert not api.LLMTranslateRequest().verify_official_names
    assert not api.PretranslationRunRequest().verify_official_names
    assert ev._visible_text(b"<p>OK</p><script>bad</script><span hidden>bad</span>") == "OK"
    setup[0].openrouter_api_key = None
    assert asyncio.run(collect([TASK])) == [{"stage": "unavailable"}]


@pytest.mark.parametrize("mode", ["on", "off", "failed", "cancel", "tavily", "limited"])
def test_stream(monkeypatch, setup, mode):
    _, chat, *_ = setup
    for key, value in {
        "get_file_record_model": SimpleNamespace(collection_id=None, project_id=None),
        "_require_file_record_work_access": None, "ensure_file_record_write_allowed": None,
        "_resolve_file_record_language_pair": ("zh-CN", "en-US"), "validate_provider_choice": [],
        "_resolve_llm_guidelines": "", "_load_file_record_glossary_base_ids": [],
        "_validate_glossary_base_ids": [], "get_file_record_source_filename": "sample.docx",
        "_build_llm_translation_tasks": [TASK],
    }.items():
        monkeypatch.setattr(api, key, MagicMock(return_value=value))
    prepared = []
    async def translate(tasks, **kwargs):
        prepared.extend(tasks)
        if False:
            yield None
    monkeypatch.setattr(api, "iter_batch_translate", translate)
    search = AsyncMock(return_value=[{"url": URL, "content": QUOTE}])
    monkeypatch.setattr(ev, "_tavily_search", search)
    if mode == "limited":
        search.side_effect = ev.TavilyRateLimited()
    if mode == "failed":
        chat.side_effect = RuntimeError()
    async def run():
        request = SimpleNamespace(is_disconnected=AsyncMock(return_value=mode == "cancel"))
        response = await api.llm_translate_file_record(
            uuid4(), request, api.LLMTranslateRequest(
                verify_official_names=mode != "off",
                name_search_provider="tavily" if mode in ("tavily", "limited", "off") else "openrouter"),
            MagicMock(), SimpleNamespace(id=uuid4()), operation_token=None)
        return [event async for chunk in response.body_iterator for event in api._parse_sse_events(chunk)]
    events = asyncio.run(run())
    if mode == "cancel":
        assert not prepared and not chat.called
        return
    assert events[-1][0] == "complete"
    assert bool(prepared[0].glossary_matches) == (mode in ("on", "tavily"))
    assert search.await_count == int(mode in ("tavily", "limited"))
    if mode == "off":
        assert not chat.called
    if mode == "failed":
        assert ("official_names", {"stage": "failed"}) in events


def test_background_report_preserves_run_options(monkeypatch):
    db = MagicMock()
    run = SimpleNamespace(created_by_id=uuid4(), options_json='{"use_llm":true}')
    task = SimpleNamespace(file_record=object(), run=run, file_record_id=uuid4(),
                           run_id=uuid4(), operation_token="lock")
    db.query.return_value.filter.return_value.first.side_effect = [task, SimpleNamespace(id=uuid4())]
    report_db = db.__enter__.return_value
    report_db.query.return_value.filter_by.return_value.with_for_update.return_value.one.return_value = run

    async def events():
        yield api._sse_event("official_names", {"stage": "results", "items": [{"source_text": NAME}]})
        yield api._sse_event("official_names", {"stage": "done"})

    translate = AsyncMock(return_value=SimpleNamespace(body_iterator=events()))
    monkeypatch.setattr(api, "SessionLocal", lambda: db)
    monkeypatch.setattr(api, "llm_translate_file_record", translate)
    for fn in ("_pretranslation_task_cancel_requested", "_touch_pretranslation_task_heartbeat",
               "_update_pretranslation_task"):
        monkeypatch.setattr(api, fn, MagicMock(return_value=False))
    asyncio.run(api._run_pretranslation_llm_stage(uuid4(), {"use_llm": True, "verify_official_names": True, "name_search_provider": "tavily"}))
    assert translate.call_args.args[2].verify_official_names
    assert translate.call_args.args[2].name_search_provider == "tavily"
    saved = json.loads(run.options_json)
    assert saved["use_llm"]
    assert saved["official_name_reports"][str(task.file_record_id)][0]["items"][0]["source_text"] == NAME


async def collect_tavily(tasks):
    return [event async for event in ev.verify_names(
        tasks, "zh-CN", "en-US", "deepseek", "deepseek-chat", "user", "tavily")]


@pytest.mark.parametrize("key", [None, "test-token"])
def test_tavily_search_and_official_evidence(setup, monkeypatch, key):
    settings, chat, _, lookup = setup
    settings.tavily_api_key = key
    settings.openrouter_api_key = None
    lookup.annotations.clear()
    post = AsyncMock(return_value=httpx.Response(200, request=httpx.Request("POST", "https://api.tavily.com/search"),
        json={"results": [{"url": "https://gov.hk.example.org/", "content": "untrusted"},
                          {"url": URL, "content": QUOTE}]}))
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    items = asyncio.run(collect_tavily([TASK]))[-2]["items"]
    assert items[0]["status"] == "verified"
    assert ev.apply_verified([TASK], items)[0].glossary_matches[0].target_text == TARGET
    kwargs = post.call_args.kwargs
    assert kwargs["headers"] == ({"Authorization": "Bearer test-token"} if key else {"X-Tavily-Access-Mode": "keyless"})
    assert kwargs["json"]["query"] == NAME and kwargs["json"]["include_domains"] == ["gov.hk"]
    assert TASK.source_text not in str(kwargs)
    assert "untrusted" not in str(chat.call_args)
    assert chat.call_args.kwargs["provider"] == "deepseek" and "tools" not in chat.call_args.kwargs
    ev._read_page.assert_awaited_once_with(URL)


def test_tavily_rate_limit_stops_later_batches(setup, monkeypatch):
    settings, chat, *_ = setup
    settings.tavily_api_key = None
    names = ["示例部门甲", "示例部门乙", "示例部门丙", "示例部门丁"]
    chat.side_effect = [completion([dict(source_text=name, domain="gov.hk") for name in names])]
    post = AsyncMock(return_value=httpx.Response(429))
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    tasks = [replace(TASK, source_text=name) for name in names]
    events = asyncio.run(collect_tavily(tasks))
    items = [item for event in events for item in event.get("items", [])]
    assert len(items) == 4 and all(i["status"] == "rate_limited" for i in items)
    assert post.await_count == 3 and chat.await_count == 1
    assert ev.apply_verified(tasks, items) == tasks and not ev._cache


@pytest.mark.parametrize("url", [URL, "https://www.eeb.gov.hk/invented"])
def test_tavily_requires_original_page_and_search_url(setup, monkeypatch, url):
    monkeypatch.setattr(ev, "_tavily_search", AsyncMock(return_value=[{"url": url, "content": QUOTE}]))
    ev._read_page.return_value = "No bilingual evidence"
    items = asyncio.run(collect_tavily([TASK]))[-2]["items"]
    assert items[0]["status"] == "unverified"
    assert ev._read_page.await_count == int(url == URL)


def test_attribution_is_per_segment_and_preserves_layout():
    proof = dict(status="verified", source_text=NAME, target_text=TARGET, evidence=QUOTE,
                 source_url=URL, origin="library")
    ref = dict(status="unverified", source_text="其他部门", candidates=[dict(url=URL, title="官网")])
    other = replace(TASK, sentence_id="2", source_text="其他部门")
    known = replace(TASK, sentence_id="3", glossary_matches=[GlossaryMatch(uuid4(), "user", NAME, "custom")])
    sources = {}
    updated = ev.apply_verified([TASK, other, known, replace(TASK, sentence_id="4", should_translate=False)],
                                [proof, ref], sources)
    assert sources == {"1": [proof], "2": [ref]}
    assert not updated[1].glossary_matches and updated[2].glossary_matches == known.glossary_matches
    seg = SimpleNamespace(source_text=NAME, segment_metadata='{"source_layout_text":"keep"}')
    assert ev.save_name_sources(seg, sources["1"]) == [proof]
    assert json.loads(seg.segment_metadata)["official_name_sources"] == [proof]
    assert ev.save_name_sources(seg, []) == []
    assert json.loads(seg.segment_metadata) == {"source_layout_text": "keep"}
    seg.segment_metadata = "broken"
    assert ev.save_name_sources(seg, sources["1"]) == [] and seg.segment_metadata == "broken"


def test_unverified_sources_exclude_page_content(setup, monkeypatch):
    monkeypatch.setattr(ev, "_tavily_search", AsyncMock(return_value=[
        {"url": URL, "title": "Reference", "content": "never store this snippet"}]))
    ev._read_page.return_value = "unrelated"
    item = asyncio.run(collect_tavily([TASK]))[-2]["items"][0]
    assert item["status"] == "unverified"
    assert item["candidates"] == [{"url": URL, "title": "Reference"}]
    assert "never store" not in str(item)
