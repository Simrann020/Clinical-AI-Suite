from __future__ import annotations

import asyncio
from typing import AsyncGenerator, Dict

from agents.abstract_agent import AbstractAgent
from agents.eligibility_agent import EligibilityAgent
from agents.llm_eligibility_agent import LLMEligibilityAgent
from agents.ranker_agent import RankerAgent
from agents.report_agent import ReportAgent
from agents.search_agent import SearchAgent
from models import MatchReport, PatientProfile
from rag.retriever import RAGAgent
from services.embeddings import build_patient_text, build_trial_text, compute_semantic_score


class ClinicalTrialPipeline:
    """Multi-agent pipeline with LLM eligibility, semantic scoring, and SSE streaming."""

    def __init__(self) -> None:
        self.search_agent = SearchAgent()
        self.eligibility_agent = EligibilityAgent()
        self.llm_eligibility_agent = LLMEligibilityAgent()
        self.ranker_agent = RankerAgent()
        self.rag_agent = RAGAgent()
        self.report_agent = ReportAgent()
        self.abstract_agent = AbstractAgent()

    # ── Sync run (kept for tests + CLI) ──────────────────────────────────────

    def run(self, patient: PatientProfile, max_candidates: int = 20, top_k: int = 5) -> Dict:
        trials = self.search_agent.search(patient, max_results=max_candidates)

        if self.llm_eligibility_agent.available:
            eligibility = self.llm_eligibility_agent.assess(patient, trials[:10])
            eligibility += self.eligibility_agent.assess(patient, trials[10:])
        else:
            eligibility = self.eligibility_agent.assess(patient, trials)

        matched_ids = {e.nct_id for e in eligibility if e.match}
        filtered = [t for t in trials if t.nct_id in matched_ids] or trials[:min(10, len(trials))]

        ranked = self.ranker_agent.rank(patient, filtered, eligibility, top_k=top_k)

        # Attach semantic scores
        pt_text = build_patient_text(patient)
        for rt in ranked:
            rt.semantic_score = compute_semantic_score(pt_text, build_trial_text(rt.trial))

        evidence = self.rag_agent.retrieve_evidence(patient, ranked, per_trial=1)
        evidence = self.abstract_agent.enrich_evidence(evidence, patient.diagnosis)
        report: MatchReport = self.report_agent.generate(patient, ranked, eligibility, evidence)

        return {"report": report}

    # ── Async streaming run (used by SSE endpoint) ────────────────────────────

    async def run_streaming(
        self,
        patient: PatientProfile,
        max_candidates: int = 20,
        top_k: int = 5,
    ) -> AsyncGenerator[dict, None]:
        # Stage 1 — Search
        yield {"stage": "search", "status": "running", "label": "Searching ClinicalTrials.gov"}
        trials = await asyncio.to_thread(self.search_agent.search, patient, max_candidates)
        yield {"stage": "search", "status": "done", "count": len(trials)}

        # Stage 2 — Eligibility
        yield {"stage": "eligibility", "status": "running", "label": "Assessing eligibility criteria"}
        if self.llm_eligibility_agent.available:
            llm_results = await asyncio.to_thread(self.llm_eligibility_agent.assess, patient, trials[:10])
            heuristic_results = await asyncio.to_thread(self.eligibility_agent.assess, patient, trials[10:])
            eligibility = llm_results + heuristic_results
            yield {"stage": "eligibility", "status": "done", "mode": "llm", "matched": sum(1 for e in eligibility if e.match)}
        else:
            eligibility = await asyncio.to_thread(self.eligibility_agent.assess, patient, trials)
            yield {"stage": "eligibility", "status": "done", "mode": "heuristic", "matched": sum(1 for e in eligibility if e.match)}

        matched_ids = {e.nct_id for e in eligibility if e.match}
        filtered = [t for t in trials if t.nct_id in matched_ids] or trials[:min(10, len(trials))]

        # Stage 3 — Ranking + semantic scoring
        yield {"stage": "ranking", "status": "running", "label": "Ranking and scoring trials"}
        ranked = await asyncio.to_thread(self.ranker_agent.rank, patient, filtered, eligibility, top_k)
        pt_text = build_patient_text(patient)
        for rt in ranked:
            rt.semantic_score = compute_semantic_score(pt_text, build_trial_text(rt.trial))
        yield {"stage": "ranking", "status": "done", "count": len(ranked)}

        # Stage 4 — Evidence + abstract enrichment
        yield {"stage": "evidence", "status": "running", "label": "Retrieving PubMed evidence & abstracts"}
        evidence = await asyncio.to_thread(self.rag_agent.retrieve_evidence, patient, ranked, 1)
        evidence = await asyncio.to_thread(self.abstract_agent.enrich_evidence, evidence, patient.diagnosis)
        yield {"stage": "evidence", "status": "done", "count": len(evidence)}

        # Stage 5 — Report
        yield {"stage": "report", "status": "running", "label": "Generating report"}
        report: MatchReport = self.report_agent.generate(patient, ranked, eligibility, evidence)
        yield {"stage": "report", "status": "done"}

        # Final
        yield {"stage": "complete", "status": "done", "report": report.model_dump()}
