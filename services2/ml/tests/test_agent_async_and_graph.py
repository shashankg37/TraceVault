from __future__ import annotations

import asyncio

import pytest

from app.agents.graph_analysis import async_knowledge_graph, sync_construction
from app.agents.runner import run_agents_async
from app.agents.orchestration import async_plan
from app.agents import evidence_quality, investigation


CASE = {
    "caseId": "case-test",
    "scopeFiltered": True,
    "chunks": [{"id": "chunk-1", "text": "Alex contacted Sam."}],
    "entities": [
        {"id": "person-1", "type": "Person", "name": "Alex", "chunkIds": ["chunk-1"]},
        {"id": "person-2", "type": "Person", "name": "Sam", "chunkIds": ["chunk-1"]},
    ],
    "events": [{"id": "event-1", "title": "Contact", "entityIds": ["person-1"], "evidenceChunkIds": ["chunk-1"]}],
    "evidence": [],
}


@pytest.mark.parametrize("runner", [sync_construction, async_knowledge_graph])
def test_knowledge_graph_combines_graph_and_relationship_results(runner):
    result = runner(CASE) if runner is sync_construction else asyncio.run(runner(CASE))

    assert {node["id"] for node in result["nodes"]} >= {"person-1", "person-2", "event-1"}
    assert result["edges"][0]["type"] == "PARTICIPATES_IN"
    assert result["samePersonCandidates"] == [
        {"entityIds": ["person-1", "person-2"], "sharedChunkIds": ["chunk-1"], "status": "candidate", "confidence": 0.5}
    ]
    assert result["centralFigures"][0] == {"entityId": "person-1", "eventDegree": 1}


def test_async_runner_rejects_removed_ocr_agent():
    with pytest.raises(ValueError, match="Unknown agents: ocr_intelligence"):
        asyncio.run(run_agents_async(CASE, ["ocr_intelligence"]))


def test_async_runner_returns_combined_knowledge_graph():
    result = asyncio.run(run_agents_async(CASE, ["knowledge_graph"]))

    assert "nodes" in result["results"]["knowledge_graph"]
    assert "samePersonCandidates" in result["results"]["knowledge_graph"]


def test_evidence_quality_flags_visual_review_and_retrieves_only_scoped_chunks(monkeypatch):
    case = {
        **CASE,
        "evidence": [{"id": "image-1", "kind": "screenshot", "mimeType": "image/png"}],
        "chunks": [{"id": "image-chunk", "evidenceId": "image-1", "text": "Payment sent yesterday."}],
    }

    class FakeEmbedder:
        def encode(self, _texts):
            return {"embeddings": [[0.1, 0.2]]}

    class FakeStore:
        def query(self, case_id, _vector, _limit):
            assert case_id == "case-test"
            return [{"chunkId": "related-chunk", "textEn": "Other case text"}, {"chunkId": "related-in-snapshot", "textEn": "ignored"}]

    monkeypatch.setattr(evidence_quality, "embedder", FakeEmbedder())
    monkeypatch.setattr(evidence_quality, "vector_store", FakeStore())
    result = evidence_quality.sync_quality(case, "image-1")

    assert result["reviewedEvidenceIds"] == ["image-1"]
    assert "VISUAL_REVIEW_REQUIRED" in {finding["code"] for finding in result["findings"]}
    assert result["relatedEvidence"] == []
    assert "image-1" in result["citations"]


def test_evidence_quality_planned_for_case_with_evidence():
    case = {**CASE, "evidence": [{"id": "e1", "kind": "image"}]}
    result = asyncio.run(async_plan(case, "Review this case"))
    assert "evidence_quality" in result["selectedAgents"]


def test_planner_only_selects_runnable_agents():
    result = asyncio.run(async_plan(CASE, "Review this case"))
    assert "metadata_analysis" not in result["selectedAgents"]
    assert set(result["selectedAgents"]) <= {"financial_investigation", "evidence_gap", "rag_investigation", "knowledge_graph", "investigation_replay", "report_generation", "evidence_quality"}


def test_async_runner_checkpoints_failure_and_continues(monkeypatch):
    def fail(_):
        raise RuntimeError("broken node")

    monkeypatch.setattr(investigation, "async_rag", fail)
    result = asyncio.run(run_agents_async(CASE, ["rag_investigation", "knowledge_graph"]))
    assert result["status"] == "partial"
    assert result["checkpoints"] == [
        {"agent": "rag_investigation", "status": "failed", "error": "RuntimeError"},
        {"agent": "knowledge_graph", "status": "completed"},
    ]
    assert "nodes" in result["results"]["knowledge_graph"]
