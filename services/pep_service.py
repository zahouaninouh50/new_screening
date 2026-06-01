# -*- coding: utf-8 -*-
"""
AML/PEP/Sanctions Web Agent - PEP & Sanctions Service
Author: Expert Senior Software Engineer & AML/Compliance Architect
"""

import os
import requests
import logging
from dotenv import load_dotenv

logger = logging.getLogger(__name__)
load_dotenv()

class PEPService:
    """
    Handles API connections to OpenSanctions for PEP and Sanction screening.
    Enforces real API execution with no mock fallback database.
    """
    
    def __init__(self):
        self.api_key = os.getenv("OPENSANCTIONS_API_KEY", "").strip()
        self.api_url = "https://api.opensanctions.org"
        self.session = requests.Session()
        if self.api_key:
            self.session.headers['Authorization'] = f"ApiKey {self.api_key}"
        else:
            raise ValueError("OPENSANCTIONS_API_KEY environment variable is missing. Please configure it in your .env file.")

    def screen_individual(self, name: str, dob: str = None, nationality: str = None) -> dict:
        """
        Verify an individual against global PEP and Sanction databases.
        Uses real OpenSanctions API call.
        """
        if not name:
            return {"pep_status": False, "sanctions_found": False, "matches": [], "mode": "ERROR"}

        try:
            # Prepare OpenSanctions Match schema body
            properties = {"name": [name]}
            if dob:
                properties["birthDate"] = [dob]
            if nationality:
                properties["nationality"] = [nationality]

            query = {
                "schema": "Person",
                "properties": properties
            }
            
            request_data = {"queries": {"query1": query}}
            
            # Make POST request
            response = self.session.post(
                f"{self.api_url}/match/default",
                json=request_data,
                timeout=5
            )
            
            if response.status_code == 200:
                resp_json = response.json()
                q_res = resp_json.get("responses", {}).get("query1", {})
                results = q_res.get("results", [])
                
                matches = []
                pep_status = False
                sanctions_found = False
                
                for match in results:
                    score = match.get("score", 0.0)
                    # We only care about high similarity matches (typically > 0.6 in OpenSanctions)
                    if score < 0.6:
                        continue
                        
                    properties = match.get("properties", {})
                    topics = properties.get("topics", [])
                    
                    # Determine PEP & Sanction status from API properties
                    is_pep = "role.pep" in topics or "pep" in topics or match.get("schema") == "Person" and "pep" in str(match.get("datasets", []))
                    is_sanctioned = match.get("target", False) or "sanction" in str(match.get("datasets", []))
                    
                    if is_pep:
                        pep_status = True
                    if is_sanctioned:
                        sanctions_found = True
                        
                    matches.append({
                        "entity_id": match.get("id"),
                        "name": match.get("caption"),
                        "score": round(score * 100, 2),
                        "pep_status": is_pep,
                        "sanctions_found": is_sanctioned,
                        "datasets": match.get("datasets", []),
                        "details": "; ".join(properties.get("notes", [])) or "No detailed description provided by database.",
                        "nationality": properties.get("nationality", [None])[0],
                        "birth_date": properties.get("birthDate", [None])[0]
                    })
                    
                return {
                    "pep_status": pep_status,
                    "sanctions_found": sanctions_found,
                    "matches": sorted(matches, key=lambda x: x["score"], reverse=True),
                    "mode": "API"
                }
            else:
                raise RuntimeError(f"OpenSanctions API returned status code {response.status_code}.")
        except Exception as e:
            logger.error(f"OpenSanctions API failure: {e}")
            raise e
