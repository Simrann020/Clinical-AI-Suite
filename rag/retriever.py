from __future__ import annotations

import os
from typing import List, Tuple

import requests
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

from models import EvidenceItem, PatientProfile, RankedTrial


class RAGAgent:
    """Fetches PubMed citations related to trial + diagnosis."""

    ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    ESUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"

    def __init__(self) -> None:
        self.ncbi_key = os.getenv("NCBI_API_KEY", "")

    @retry(
        retry=retry_if_exception_type((requests.ConnectionError, requests.Timeout)),
        wait=wait_exponential(multiplier=1, min=2, max=8),
        stop=stop_after_attempt(3),
        reraise=True,
    )
    def _get(self, url: str, params: dict) -> dict:
        response = requests.get(url, params=params, timeout=20)
        response.raise_for_status()
        return response.json()

    def retrieve_evidence(
        self,
        patient: PatientProfile,
        ranked_trials: List[RankedTrial],
        per_trial: int = 1,
    ) -> List[EvidenceItem]:
        evidence: List[EvidenceItem] = []
        seen_pmids: set[str] = set()

        for ranked in ranked_trials:
            strategies = self._build_queries(ranked.trial.nct_id, patient.diagnosis)
            summaries: List[Tuple[dict, str]] = []
            had_request_error = False

            for query, strategy in strategies:
                try:
                    ids = self._search_pubmed(query, retmax=per_trial * 2)
                    if not ids:
                        continue
                    fetched = self._summaries(ids)
                    summaries = [(item, strategy) for item in fetched]
                    if summaries:
                        break
                except requests.RequestException:
                    had_request_error = True
                    continue

            if not summaries:
                fallback_title = (
                    f"No direct PubMed citation found for {ranked.trial.nct_id}"
                    if not had_request_error
                    else f"PubMed lookup unavailable for {ranked.trial.nct_id}"
                )
                fallback_note = (
                    "Fallback: no citation found after trial-linked and diagnosis queries."
                    if not had_request_error
                    else "Fallback: citation service request failed, showing registry link instead."
                )
                evidence.append(
                    EvidenceItem(
                        nct_id=ranked.trial.nct_id,
                        pubmed_id="N/A",
                        title=fallback_title,
                        abstract_snippet=fallback_note,
                        source_url=ranked.trial.url,
                        relevance_score=0.3,
                        evidence_quality="low",
                        query_strategy="registry_fallback",
                    )
                )
                continue

            per_trial_count = 0
            for summary, strategy in summaries:
                pmid = summary.get("uid", "")
                if not pmid or pmid in seen_pmids:
                    continue
                seen_pmids.add(pmid)
                title = summary.get("title", "PubMed article")
                relevance_score = self._score_relevance(
                    title=title,
                    ranked_nct_id=ranked.trial.nct_id,
                    diagnosis=patient.diagnosis,
                    strategy=strategy,
                )
                evidence.append(
                    EvidenceItem(
                        nct_id=ranked.trial.nct_id,
                        pubmed_id=pmid,
                        title=title,
                        abstract_snippet="Summary retrieved from PubMed metadata.",
                        source_url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                        relevance_score=relevance_score,
                        evidence_quality=self._quality_label(relevance_score),
                        query_strategy=strategy,
                    )
                )
                per_trial_count += 1
                if per_trial_count >= per_trial:
                    break

        return evidence

    def _build_queries(self, nct_id: str, diagnosis: str) -> List[Tuple[str, str]]:
        diagnosis_terms = " ".join(x for x in diagnosis.split() if x.strip())
        return [
            (f"{nct_id}[si] AND ({diagnosis_terms})", "trial_linked"),
            (f"{nct_id} AND ({diagnosis_terms})", "trial_and_diagnosis"),
            (f"({diagnosis_terms}) AND (clinical trial[Title/Abstract] OR phase[Title/Abstract])", "diagnosis_fallback"),
            (f"({diagnosis_terms})", "broad_diagnosis_fallback"),
        ]

    def _score_relevance(self, title: str, ranked_nct_id: str, diagnosis: str, strategy: str) -> float:
        score = 0.35
        title_l = title.lower()
        if ranked_nct_id.lower() in title_l:
            score += 0.35
        diagnosis_tokens = [t for t in diagnosis.lower().split() if len(t) > 3]
        overlap = sum(1 for token in diagnosis_tokens if token in title_l)
        score += min(0.2, overlap * 0.05)
        if strategy == "trial_linked":
            score += 0.15
        elif strategy == "trial_and_diagnosis":
            score += 0.08
        return round(min(1.0, score), 3)

    def _quality_label(self, relevance_score: float) -> str:
        if relevance_score >= 0.75:
            return "high"
        if relevance_score >= 0.55:
            return "medium"
        return "low"

    def _search_pubmed(self, term: str, retmax: int = 1) -> List[str]:
        params: dict = {"db": "pubmed", "term": term, "retmode": "json", "retmax": retmax}
        if self.ncbi_key:
            params["api_key"] = self.ncbi_key
        data = self._get(self.ESEARCH_URL, params)
        return data.get("esearchresult", {}).get("idlist", [])

    def _summaries(self, ids: List[str]) -> List[dict]:
        if not ids:
            return []
        params: dict = {"db": "pubmed", "id": ",".join(ids), "retmode": "json"}
        if self.ncbi_key:
            params["api_key"] = self.ncbi_key
        data = self._get(self.ESUMMARY_URL, params)
        result = data.get("result", {})
        return [result[x] for x in ids if x in result]
