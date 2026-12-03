import logging

import pytest

from techdocs.errors import ConfigError
from techdocs.graph.store import GraphStore
from techdocs.mocks import VlmEscalationMock
from techdocs.models import Document
from techdocs.pipeline import INGEST_STAGES, Pipeline, build_stage, stage_table
from techdocs.stages import Mode, PipelineContext, Services, StageSpec


@pytest.fixture
def services(fake_llm):
    return Services(llm=fake_llm, store=GraphStore(":memory:"))


def test_every_configured_ingest_stage_has_an_implementation(settings, services):
    for name, spec in settings.ingest.items():
        stage = build_stage(name, spec, services)
        assert stage.mode is spec.mode


def test_stage_table_lists_all_groups_and_modes(settings):
    rows = stage_table(settings)
    assert {r.group for r in rows} == {"ingest", "query"}
    assert {r.mode for r in rows} == {Mode.REAL, Mode.MOCK}
    assert any(r.name == "embeddings" and r.mode is Mode.MOCK for r in rows)


def test_mock_stage_is_logged(services, caplog):
    stage = VlmEscalationMock("vlm_escalation", StageSpec(mode=Mode.MOCK), services)
    with caplog.at_level(logging.INFO):
        stage.run(PipelineContext(document=Document(id="x", path="x.pdf")))
    assert "[MOCK] stage=vlm_escalation" in caplog.text


def test_pipeline_order_is_fixed_by_code_not_config(settings, services):
    settings.ingest = dict(reversed(settings.ingest.items()))
    pipeline = Pipeline(settings, services)
    assert [s.name for s in pipeline.stages] == list(INGEST_STAGES)


def test_config_must_list_every_ingest_stage(settings, services):
    del settings.ingest["grounding"]
    with pytest.raises(ConfigError, match="missing ingest stages: grounding"):
        Pipeline(settings, services)


def test_unknown_stage_is_rejected(services):
    with pytest.raises(ConfigError, match="Unknown ingest stage"):
        build_stage("teleport", StageSpec(mode=Mode.REAL), services)


def test_missing_mode_implementation_is_rejected(services):
    assert Mode.MOCK not in INGEST_STAGES["extraction"]
    with pytest.raises(ConfigError, match="no 'mock' implementation"):
        build_stage("extraction", StageSpec(mode=Mode.MOCK), services)


def test_extraction_prompt_is_chosen_in_the_config(services, monkeypatch):
    from techdocs.extraction import prompts

    monkeypatch.setitem(prompts.EXTRACTION_PROMPTS, "terse", "Extract from {file}:\n{text}")
    stage = build_stage("extraction", StageSpec(mode=Mode.REAL, prompt="terse"), services)
    stage.run(PipelineContext(document=Document(id="x", path="pump.pdf")))
    [(task, prompt)] = services.llm.prompts
    assert task == "extraction" and prompt.startswith("Extract from pump.pdf:")

    with pytest.raises(ConfigError, match="Unknown extraction prompt 'missing'"):
        build_stage("extraction", StageSpec(mode=Mode.REAL, prompt="missing"), services)
