# -*- coding: utf-8 -*-
"""
AML Scoring Utilities — OpenSanctions 4-Factor Scoring & Dataset Analysis

Pure functions: no API calls, no I/O. Handles:
  - Dataset ID → display name mapping
  - 6-whitelist enforcement dataset analysis
  - 4-factor sanctions scoring breakdown
"""

from typing import List, Dict


# Datasets excluded from all compliance calculations (informational/political only)
_EXCLUDED_DATASETS = frozenset({
    "wd_peps",
    "ann_pep_positions",
    "us_cia_world_leaders",
    "wikidata",
    "wd_categories",
    "un_ga_protocol",
})

# The 6 core enforcement datasets we score against
_ENFORCEMENT_DATASETS = [
    "OFAC SDN",
    "OFAC Consolidated",
    "US SAM Exclusions",
    "US Federal Enforcement Actions",
    "UN Security Council Sanctions",
    "EU Financial Sanctions Files",
]


def map_dataset_id_to_display_name(ds_id: str) -> str:
    """
    Map a raw dataset ID string to one of the 6 enforcement display names.
    Returns None if the dataset is not in the whitelist.
    """
    ds = str(ds_id).lower()

    if "ofac" in ds:
        if "sdn" in ds:
            return "OFAC SDN"
        if "cons" in ds or "consolidated" in ds:
            return "OFAC Consolidated"

    if "sam" in ds:
        return "US SAM Exclusions"

    if "us_fed" in ds or "fed_enforcements" in ds or "federal_enforcement" in ds:
        return "US Federal Enforcement Actions"

    if "un_sc" in ds or "un_security" in ds:
        return "UN Security Council Sanctions"

    if "eu_fsf" in ds or "eu_financial" in ds:
        return "EU Financial Sanctions Files"

    return None


def analyze_matches(matches: List[Dict]) -> Dict:
    """
    Analyze OpenSanctions match entries against the 6 core enforcement datasets only.
    Informational/political datasets are excluded entirely.

    Returns:
        {
            "datasets":                 { display_name: "CLEAR" | "LISTED" },
            "raw_dataset_hits":         { dataset_id: [match_entries] },
            "enforcement_listed_count": int,
        }
    """
    datasets_summary = {name: "CLEAR" for name in _ENFORCEMENT_DATASETS}
    raw_dataset_hits = {}
    enforcement_listed_count = 0

    for m in matches or []:
        for ds in (m.get("datasets") or []):
            ds_lower = str(ds).lower()
            if ds_lower in _EXCLUDED_DATASETS:
                continue

            display_name = map_dataset_id_to_display_name(ds)
            if display_name:
                raw_dataset_hits.setdefault(ds_lower, []).append(m)
                is_listed = m.get("sanctions_found") or m.get("target")
                if is_listed and datasets_summary[display_name] != "LISTED":
                    datasets_summary[display_name] = "LISTED"
                    enforcement_listed_count += 1

    return {
        "datasets":                  datasets_summary,
        "raw_dataset_hits":          raw_dataset_hits,
        "enforcement_listed_count":  enforcement_listed_count,
    }


def calculate_detailed_sanctions_score(match: dict) -> dict:
    """
    Compute the 4-factor scoring breakdown for a single OpenSanctions match entry.

    Factors:
      F1 — Native String Match Confidence  (weight 20%)
      F2 — Compliance Schema Classification(weight 30%)
      F3 — Whitelist dataset hits          (weight 35%)
      F4 — Biographical completeness       (weight 15%)

    Returns a dict with f1_pts/f1_val ... f4_pts/f4_val and total_score (0–100).
    """
    if not match:
        return {
            "f1_pts": 0.0, "f1_val": "No Match",
            "f2_pts": 0.0, "f2_val": "Clean",
            "f3_pts": 0.0, "f3_val": "CLEAR",
            "f4_pts": 0.0, "f4_val": "Missing profile demographics",
            "total_score": 0.0,
        }

    # F1 — String match confidence (0–20 pts)
    # Exact Match = 20%, Alias Match = 10–15%
    score_val = float(match.get("score", 0.0))
    raw_ratio = score_val / 100.0 if score_val > 1.0 else score_val
    raw_ratio = min(1.0, max(0.0, raw_ratio))
    
    if raw_ratio >= 0.85:
        f1_pts = 20.0
        f1_val = "Exact Match"
    else:
        f1_pts = round(10.0 + (raw_ratio * 5.0), 2)
        f1_val = "Alias Match"

    # F2 — Schema Confidence (0, 15, or 30 pts)
    # Verified PEP = 15%, Active Sanctions List = 30%
    topics = [str(t).lower() for t in (match.get("topics") or [])]
    raw_datasets = match.get("datasets") or []
    all_excluded = all(str(ds).lower() in _EXCLUDED_DATASETS for ds in raw_datasets) if raw_datasets else False

    is_sanction = (
        (match.get("sanctions_found")
         or match.get("target")
         or any("sanction" in t for t in topics))
        and not all_excluded
    )
    is_pep = match.get("pep_status") or any("pep" in t for t in topics) or all_excluded

    if is_sanction:
        f2_pts, f2_val = 30.0, "Active Sanctions List"
    elif is_pep:
        f2_pts, f2_val = 15.0, "Verified PEP"
    else:
        f2_pts, f2_val = 0.0, "Clean"

    # F3 — Whitelist dataset hit (0 or 35 pts)
    # Check OFAC, EU, UN, UK HMT, Interpol, SECO
    has_watchlist_hit = False
    for ds in raw_datasets:
        ds_lower = str(ds).lower()
        if any(x in ds_lower for x in ["ofac", "eu_fsf", "un_sc", "gb_hmt", "interpol", "seco"]):
            has_watchlist_hit = True
            break
    
    f3_pts = 35.0 if has_watchlist_hit else 0.0
    f3_val = "LISTED" if has_watchlist_hit else "CLEAR"

    # F4 — Biographical completeness (5 or 15 pts)
    # DOB + Biography present = 15, Partial (one of them) = 5
    has_dob = bool(match.get("birth_date") or match.get("dob"))
    has_bio = bool(match.get("biography") or match.get("details"))
    if has_dob and has_bio:
        f4_pts = 15.0
        f4_val = "DOB + Biography Present"
    elif has_dob or has_bio:
        f4_pts = 5.0
        f4_val = "Partial Profile Data"
    else:
        f4_pts = 0.0
        f4_val = "Missing profile demographics"

    return {
        "f1_pts": f1_pts,
        "f1_val": f1_val,
        "f2_pts": f2_pts,
        "f2_val": f2_val,
        "f3_pts": f3_pts,
        "f3_val": f3_val,
        "f4_pts": f4_pts,
        "f4_val": f4_val,
        "total_score": round(f1_pts + f2_pts + f3_pts + f4_pts, 2),
    }


def calculate_sanctions_score(match: dict = None, **kwargs) -> float:
    """
    Convenience wrapper — returns the total 4-factor score for a match as a float.
    """
    if isinstance(match, dict):
        return calculate_detailed_sanctions_score(match)["total_score"]

    score_val = kwargs.get("match_score", 0.0)
    raw_ratio = score_val / 100.0 if score_val > 1.0 else score_val
    raw_ratio = min(1.0, max(0.0, raw_ratio))
    return float(raw_ratio * 20.0)


def deduplicate_candidates(candidates: list) -> list:
    """
    Deduplicates and merges candidate profiles from OpenSanctions matching results.
    Prioritizes preserving distinct identities: false duplicates are acceptable,
    but false merges are strictly rejected.
    """
    if not candidates:
        return []

    def clean_str(s) -> str:
        return str(s or "").strip().lower()

    unique_candidates = []

    for c in candidates:
        name = clean_str(c.get("name"))
        birth_date = clean_str(c.get("birth_date"))
        nationality = clean_str(c.get("nationality"))
        
        props = c.get("properties") or {}
        occupation = clean_str((props.get("occupation") or props.get("position") or [None])[0] or c.get("occupation") or "")
        organization = clean_str((props.get("organization") or props.get("employer") or [None])[0] or "")
        aliases = [clean_str(a) for a in (c.get("aliases") or props.get("alias") or []) if a]

        merged = False
        for uc in unique_candidates:
            uc_name = clean_str(uc.get("name"))
            uc_birth_date = clean_str(uc.get("birth_date"))
            uc_nationality = clean_str(uc.get("nationality"))
            
            uc_props = uc.get("properties") or {}
            uc_occupation = clean_str((uc_props.get("occupation") or uc_props.get("position") or [None])[0] or uc.get("occupation") or "")
            uc_organization = clean_str((uc_props.get("organization") or uc_props.get("employer") or [None])[0] or "")
            uc_aliases = [clean_str(a) for a in (uc.get("aliases") or uc_props.get("alias") or []) if a]

            # 1. Names must match
            if name != uc_name:
                continue

            # 2. DOB must match and not be missing
            if not birth_date or not uc_birth_date or birth_date != uc_birth_date:
                continue

            # 3. Nationality must match and not be missing
            if not nationality or not uc_nationality or nationality != uc_nationality:
                continue

            # 4. Occupation must match and not be missing
            if not occupation or not uc_occupation or occupation != uc_occupation:
                continue

            # 5. Organization matches (when available)
            if organization and uc_organization and organization != uc_organization:
                continue

            # 6. Aliases match or do not conflict
            alias_conflict = False
            if aliases and uc_aliases:
                common_aliases = set(aliases) & set(uc_aliases)
                if not common_aliases:
                    alias_conflict = True
            if alias_conflict:
                continue

            # If we passed all checks, merge them
            merged_datasets = list(set(c.get("datasets") or []) | set(uc.get("datasets") or []))
            uc["datasets"] = merged_datasets

            merged_aliases = list(set(c.get("aliases") or []) | set(uc.get("aliases") or []))
            uc["aliases"] = merged_aliases

            if organization and not uc_organization:
                if "organization" not in uc_props:
                    uc_props["organization"] = [organization]
            
            merged = True
            break

        if not merged:
            c_occ_raw = (props.get("occupation") or props.get("position") or [None])[0] or c.get("occupation") or c.get("details", "") or "Unknown"
            if len(str(c_occ_raw)) > 100:
                c_occ_raw = str(c_occ_raw)[:100] + "..."
            c["occupation"] = c_occ_raw
            unique_candidates.append(c)

    return unique_candidates
