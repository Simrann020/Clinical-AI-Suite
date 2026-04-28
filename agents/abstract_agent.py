from __future__ import annotations

import os
import re
from typing import List

import requests

from models import EvidenceItem

try:
    import anthropic as _anthropic
    _HAS_SDK = True
except ImportError:
    _HAS_SDK = False


class AbstractAgent:
    """Fetches full PubMed abstracts and summarises them with Claude."""

    EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
    MODEL = "claude-haiku-4-5-20251001"

    def __init__(self) -> None:
        self._ncbi_key = os.getenv("NCBI_API_KEY", "")
        api_key = os.getenv("ANTHROPIC_API_KEY", "")
        self._client = _anthropic.Anthropic(api_key=api_key) if (_HAS_SDK and api_key) else None

    def fetch_abstract(self, pmid: str) -> str:
        if pmid == "N/A":
            return ""
        params: dict = {"db": "pubmed", "id": pmid, "rettype": "abstract", "retmode": "text"}
        if self._ncbi_key:
            params["api_key"] = self._ncbi_key
        try:
            resp = requests.get(self.EFETCH_URL, params=params, timeout=12)
            return resp.text[:3000]
        except Exception:
            return ""

    def summarise(self, abstract: str, diagnosis: str) -> str:
        if not self._client or not abstract.strip():
            return ""
        try:
            msg = self._client.messages.create(
                model=self.MODEL,
                max_tokens=120,
                messages=[{
                    "role": "user",
                    "content": (
                        f"In one concise sentence, what is the most clinically relevant "
                        f"finding for a patient with {diagnosis}?\n\n{abstract}"
                    ),
                }],
            )
            return msg.content[0].text.strip()
        except Exception:
            return abstract[:300]

    def enrich_evidence(self, evidence: List[EvidenceItem], diagnosis: str) -> List[EvidenceItem]:
        enriched: List[EvidenceItem] = []
        for item in evidence:
            if item.pubmed_id != "N/A":
                abstract = self.fetch_abstract(item.pubmed_id)
                if abstract:
                    summary = self.summarise(abstract, diagnosis)
                    item = item.model_copy(update={"abstract_snippet": summary or abstract[:300]})
            enriched.append(item)
        return enriched
