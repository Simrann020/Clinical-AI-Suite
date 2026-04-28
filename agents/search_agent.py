from __future__ import annotations

from typing import List

import requests
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from models import PatientProfile, TrialCandidate, TrialGeoPoint


class SearchAgent:
    """Queries ClinicalTrials.gov v2 API for candidate trials."""

    BASE_URL = "https://clinicaltrials.gov/api/v2/studies"

    @retry(
        retry=retry_if_exception_type((requests.ConnectionError, requests.Timeout)),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        stop=stop_after_attempt(3),
        reraise=True,
    )
    def _fetch(self, params: dict) -> dict:
        response = requests.get(self.BASE_URL, params=params, timeout=25)
        response.raise_for_status()
        return response.json()

    def search(self, patient: PatientProfile, max_results: int = 20) -> List[TrialCandidate]:
        params = {
            "query.cond": patient.diagnosis,
            "filter.overallStatus": "RECRUITING|NOT_YET_RECRUITING|ACTIVE_NOT_RECRUITING",
            "pageSize": max_results,
            "format": "json",
        }

        payload = self._fetch(params)
        studies = payload.get("studies", [])
        candidates: List[TrialCandidate] = []

        for study in studies:
            protocol = study.get("protocolSection", {})
            ident = protocol.get("identificationModule", {})
            status = protocol.get("statusModule", {})
            conditions = protocol.get("conditionsModule", {})
            design = protocol.get("designModule", {})
            contacts = protocol.get("contactsLocationsModule", {})
            eligibility = protocol.get("eligibilityModule", {})

            locations: List[str] = []
            geo_points: List[TrialGeoPoint] = []

            for loc in contacts.get("locations", [])[:8]:
                city = loc.get("city", "")
                state = loc.get("state", "")
                country = loc.get("country", "")
                label = ", ".join(p for p in [city, state, country] if p)
                if label:
                    locations.append(label)
                gp = loc.get("geoPoint", {})
                if gp.get("lat") is not None and gp.get("lon") is not None:
                    geo_points.append(TrialGeoPoint(lat=gp["lat"], lon=gp["lon"], label=label))

            candidates.append(
                TrialCandidate(
                    nct_id=ident.get("nctId", ""),
                    title=ident.get("briefTitle", "Untitled Study"),
                    condition=(conditions.get("conditions", [""]) or [""])[0],
                    phase=(design.get("phases", [""]) or [""])[0],
                    status=status.get("overallStatus", ""),
                    locations=locations,
                    geo_points=geo_points,
                    eligibility_text=eligibility.get("eligibilityCriteria", ""),
                    url=f"https://clinicaltrials.gov/study/{ident.get('nctId', '')}",
                    raw=study,
                )
            )
        return [c for c in candidates if c.nct_id]
