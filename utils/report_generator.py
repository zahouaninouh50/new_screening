# -*- coding: utf-8 -*-
"""
Identity Resolution Report Generator
Generates a structured Compliance Officer audit trail report in Markdown.
Supports primary LLM-driven synthesis and robust local programmatic fallbacks.
"""

import os
import json
import logging
from urllib.parse import urlparse
from datetime import datetime

logger = logging.getLogger(__name__)

def generate_identity_resolution_report(
    name: str,
    dob: str,
    nationality: str,
    context: str,
    candidates: list,
    homonym_analysis: dict,
    search_results: list,
    llm_verifications: list,
    selected_profile: dict,
    search_service
) -> str:
    """
    Generate the markdown report using LLM if available, otherwise fallback.
    """
    # Identify the selected candidate
    selected_id = selected_profile.get("id") if selected_profile else None
    selected_candidate = None
    if selected_id and candidates:
        for c in candidates:
            if c.get("entity_id") == selected_id:
                selected_candidate = c
                break
    if not selected_candidate and candidates:
        selected_candidate = candidates[0]

    # Try LLM first
    if search_service and getattr(search_service, "groq_key", None):
        try:
            return generate_report_via_llm(
                name=name,
                dob=dob,
                nationality=nationality,
                context=context,
                candidates=candidates,
                homonym_analysis=homonym_analysis,
                search_results=search_results,
                llm_verifications=llm_verifications,
                selected_candidate=selected_candidate,
                selected_profile=selected_profile,
                search_service=search_service
            )
        except Exception as e:
            logger.error("LLM report generation failed, running local fallback: %s", e)

    # Programmatic fallback
    return generate_report_fallback(
        name=name,
        dob=dob,
        nationality=nationality,
        context=context,
        candidates=candidates,
        homonym_analysis=homonym_analysis,
        search_results=search_results,
        llm_verifications=llm_verifications,
        selected_candidate=selected_candidate,
        selected_profile=selected_profile
    )

def generate_report_via_llm(
    name: str,
    dob: str,
    nationality: str,
    context: str,
    candidates: list,
    homonym_analysis: dict,
    search_results: list,
    llm_verifications: list,
    selected_candidate: dict,
    selected_profile: dict,
    search_service
) -> str:
    """
    Call Groq to perform detailed adverse synthesis into the advanced markdown format.
    """
    candidates_text = ""
    for i, c in enumerate(candidates or [], 1):
        c_idx = c.get("candidate_index", i)
        c_verdict = "UNCERTAIN"
        for v in homonym_analysis.get("candidate_verdicts", []):
            if v.get("candidate_index") == c_idx:
                c_verdict = v.get("verdict", "UNCERTAIN")
                break
        
        sem = c.get("semantic_analysis_details", {})
        ds_ctx = c.get("dataset_context_details", {})
        
        candidates_text += (
            f"Candidate #{i}:\n"
            f"  Name: {c.get('name', 'Unknown')}\n"
            f"  OpenSanctions ID: {c.get('entity_id', 'N/A')}\n"
            f"  Datasets: {', '.join(c.get('datasets', []))}\n"
            f"  Schema Type: {c.get('schema_type', 'Person')}\n"
            f"  Nationality/Country: {c.get('nationality') or 'N/A'}\n"
            f"  DOB: {c.get('birth_date') or 'N/A'}\n"
            f"  Aliases: {', '.join(c.get('aliases', [])) or 'None'}\n"
            f"  Biography/Details: {c.get('details') or 'N/A'}\n"
            f"  Semantic Match details:\n"
            f"    - Occupation: Raw target='{context}', Raw candidate='{sem.get('occupation', {}).get('raw')}', Normalized target='{sem.get('occupation', {}).get('normalized')}', Normalized candidate='{sem.get('occupation', {}).get('normalized')}', Score={sem.get('occupation', {}).get('score', 50.0)}%, Explanation='{sem.get('occupation', {}).get('explanation')}'\n"
            f"    - Organization: Raw candidate='{sem.get('organization', {}).get('raw')}', Normalized candidate='{sem.get('organization', {}).get('normalized')}', Score={sem.get('organization', {}).get('score', 50.0)}%, Explanation='{sem.get('organization', {}).get('explanation')}'\n"
            f"  Dataset Context Details:\n"
            f"    - Relevance Score: {ds_ctx.get('relevance_score', 50.0)}%\n"
            f"    - Confidence: {ds_ctx.get('confidence', 'Medium')}\n"
            f"    - Explanation: {ds_ctx.get('explanation')}\n"
            f"    - Boost: {ds_ctx.get('boost', 0.0)} points, Penalty: {ds_ctx.get('penalty', 0.0)} points\n"
            f"  Scores: Name={c.get('name_score', 0)}%, Alias={c.get('alias_score', 0)}%, DOB={c.get('dob_score', 0)}%, Nationality={c.get('nationality_score', 0)}%, Location={c.get('location_score', 0)}%, Dataset Relevance={c.get('dataset_context_score', 0)}%, Final={c.get('score', 0)}%\n"
            f"  Verdict: {c_verdict}\n\n"
        )

    articles_text = ""
    for i, art in enumerate(llm_verifications or [], 1):
        scores = art.get("scores", {})
        articles_text += (
            f"Article #{i}:\n"
            f"  Title: {art.get('title', 'No Title')}\n"
            f"  URL: {art.get('url', 'N/A')}\n"
            f"  Language: {art.get('language', 'EN')}\n"
            f"  Attribution Decision: {art.get('decision', 'Confirmed Attribution')}\n"
            f"  Attribution Confidence: {art.get('final_confidence', 100.0)}%\n"
            f"  Homonym Risk: {art.get('homonym_risk', 'Low')}\n"
            f"  Attribution Sub-scores: Name Match={scores.get('name_match', 0)}%, Occupation Match={scores.get('occupation_match', 0)}%, Organization Match={scores.get('organization_match', 0)}%, Location Match={scores.get('location_match', 0)}%, Nationality Match={scores.get('nationality_match', 0)}%, Alias Match={scores.get('alias_match', 0)}%, Context Match={scores.get('context_match', 0)}%\n"
            f"  AI LLM Adverse Media Score: {art.get('ai_llm_score', 0)}/100\n"
            f"  Semantic Reasoning: {art.get('rationale') or art.get('semantic_reasoning', 'N/A')}\n\n"
        )

    system_prompt = (
        "You are an expert AML/KYC Identity Resolution Analyst.\n"
        "Your task is to generate a comprehensive, audit-ready Identity Resolution Analysis report in Markdown format "
        "exactly following the required structure. Make your analysis highly professional and detailed so compliance "
        "officers can audit every decision."
    )

    user_prompt = f"""
Generate a complete Identity Resolution Analysis report based on the following input data.

SEARCH INPUT:
* Full Name: {name}
* Date of Birth: {dob or 'Not Provided'}
* Nationality: {nationality or 'Not Provided'}
* Occupation: {context or 'Not Provided'}
* Additional Context: {selected_profile.get('context_summary', 'Not Provided') if selected_profile else 'Not Provided'}

OPENSANCTIONS CANDIDATES MATCHED:
{candidates_text}

HOMONYM RESOLUTION STATUS:
* Global Status: {homonym_analysis.get('homonym_status', 'INCONCLUSIVE')}
* Confidence: {homonym_analysis.get('confidence', 'LOW')}
* Global Explanation: {homonym_analysis.get('explanation', '')}

SELECTED PROFILE DOSSIER (Selected Candidate):
* Name: {selected_candidate.get('name') if selected_candidate else 'None'}
* ID: {selected_candidate.get('entity_id') if selected_candidate else 'None'}

DETECTED ARTICLES & ADVERSE MEDIA EVIDENCES:
{articles_text}

You MUST generate a markdown document matching the structure below. All section titles, table structures, and lists must be present. Keep the tone analytical and objective.

Required Report Structure:

# Identity Resolution Analysis

## Search Input
* Full Name
* Date of Birth
* Nationality
* Occupation
* Additional Context

## Candidate Discovery
Explain why each candidate was retrieved from OpenSanctions.
For every candidate provide:
* Candidate Name
* OpenSanctions ID
* Source Dataset
* Entity Type
* Jurisdiction
* Retrieved Aliases

## Homonym Resolution Analysis
Perform explicit homonym analysis.
For each candidate compare against the search input using the following markdown table:

### Candidate: <Candidate Name> (<OpenSanctions ID>)
| Attribute     | Input | Candidate | Match Status |
| ------------- | ----- | --------- | ------------ |
| Full Name     |       |           |              |
| Date of Birth |       |           |              |
| Nationality   |       |           |              |
| Gender        |       |           |              |
| Occupation    |       |           |              |
| Position      |       |           |              |
| Aliases       |       |           |              |
| Organization  |       |           |              |

Then explain:
* Which attributes support identity matching.
* Which attributes create conflicts.
* Which attributes are missing.
* Whether the candidate is likely the same person or merely a namesake (Explain why the conflict outweighs name similarity for HOMONYM cases).

## Semantic Identity Analysis
Show normalization and semantic comparison results for occupations and organizations.
For each candidate show:
- Occupation target vs candidate details, normalized values, semantic similarity score, and explanation.
- Organization target vs candidate details, normalized values, semantic similarity score, and explanation.

## Dataset Context Analysis
Show why each dataset increased or decreased confidence. Describe the categories matched, relevance score (%), confidence, explanation, and boosts/penalties applied.

## Article Attribution Analysis
Show article-to-candidate matching evidence. For every article, output the Title, URL, Attribution Confidence %, Homonym Risk, and Decision.
Clearly flag any articles with Confidence < 75% as 'POTENTIAL HOMONYM CONTAMINATION - EXCLUDED' and justify the exclusion.

## Ranking Justification
Explain why Candidate #1 ranked above Candidate #2 using natural language, detailing their respective matches, conflicts, and context adjustments.

## False Positive Risk Assessment
Estimate the risk of identity confusion (Low/Medium/High) and provide professional reasons based on available data.

## Final Investigation Conclusion
Provide:
* Selected Identity
* Confidence Level (High/Medium/Low)
* Matching Evidence
* Conflicting Evidence
* Remaining Uncertainties
* Recommended Manual Review Actions
"""

    content = search_service._execute_groq_completion(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=0.1,
        max_tokens=4096
    )
    return content


def generate_report_fallback(
    name: str,
    dob: str,
    nationality: str,
    context: str,
    candidates: list,
    homonym_analysis: dict,
    search_results: list,
    llm_verifications: list,
    selected_candidate: dict,
    selected_profile: dict
) -> str:
    """
    Robust local fallback report generator. Computes scores and formats the exact markdown.
    """
    lines = []
    
    # Header & Search Input
    lines.append("# Identity Resolution Analysis")
    lines.append("")
    lines.append("## Search Input")
    lines.append("")
    lines.append(f"* Full Name: {name}")
    lines.append(f"* Date of Birth: {dob or 'Not Provided'}")
    lines.append(f"* Nationality: {nationality or 'Not Provided'}")
    lines.append(f"* Occupation: {context or 'Not Provided'}")
    lines.append(f"* Additional Context: {selected_profile.get('context_summary', 'Not Provided') if selected_profile else 'Not Provided'}")
    lines.append("")

    # Candidate Discovery
    lines.append("## Candidate Discovery")
    lines.append("")
    lines.append("Explain why each candidate was retrieved from OpenSanctions:")
    lines.append("Candidates are retrieved based on fuzzy name-matching parameters queried against the OpenSanctions global compliance database.")
    lines.append("")

    for i, c in enumerate(candidates or [], 1):
        lines.append(f"### Candidate #{i}")
        lines.append(f"* Candidate Name: {c.get('name', 'Unknown')}")
        lines.append(f"* OpenSanctions ID: {c.get('entity_id', 'N/A')}")
        lines.append(f"* Source Dataset: {', '.join(c.get('datasets', [])) or 'N/A'}")
        lines.append(f"* Entity Type: {c.get('schema_type', 'Person')}")
        lines.append(f"* Jurisdiction: {c.get('nationality') or 'N/A'}")
        lines.append(f"* Retrieved Aliases: {', '.join(c.get('aliases', [])) or 'None'}")
        lines.append("")

    # Homonym Resolution Analysis
    lines.append("## Homonym Resolution Analysis")
    lines.append("")
    lines.append("Perform explicit homonym analysis:")
    lines.append("")

    for c in candidates or []:
        c_name = c.get('name', 'Unknown')
        c_id = c.get('entity_id', 'N/A')
        lines.append(f"### Candidate: {c_name} ({c_id})")
        lines.append("")
        lines.append("| Attribute     | Input | Candidate | Match Status |")
        lines.append("| ------------- | ----- | --------- | ------------ |")
        
        # Name comparison
        lines.append(f"| Full Name     | {name} | {c_name} | {c.get('name_score', 0.0)}% Similarity Match |")
        
        # DOB comparison
        c_dob = c.get('birth_date') or 'Not Provided'
        i_dob = dob or 'Not Provided'
        dob_status = "Exact Match" if c_dob == i_dob and i_dob != "Not Provided" else ("Conflict" if c_dob != i_dob and i_dob != "Not Provided" and c_dob != "Not Provided" else "Unconfirmed (Missing)")
        lines.append(f"| Date of Birth | {i_dob} | {c_dob} | {dob_status} |")
        
        # Nationality comparison
        c_nat = c.get('nationality') or 'Not Provided'
        i_nat = nationality or 'Not Provided'
        nat_status = "Exact Match" if c_nat.upper() == i_nat.upper() and i_nat != "Not Provided" else ("Conflict" if c_nat != i_nat and i_nat != "Not Provided" and c_nat != "Not Provided" else "Unconfirmed (Missing)")
        lines.append(f"| Nationality   | {i_nat} | {c_nat} | {nat_status} |")
        
        # Gender
        lines.append(f"| Gender        | Not Provided | Not Provided | Unconfirmed (Missing) |")
        
        # Occupation
        i_occ = context or 'Not Provided'
        sem = c.get("semantic_analysis_details", {})
        c_occ_score = sem.get("occupation", {}).get("score", 50.0)
        lines.append(f"| Occupation    | {i_occ} | {sem.get('occupation', {}).get('raw') or 'Not Provided'} | {c_occ_score}% Semantic Similarity |")
        
        # Position
        lines.append(f"| Position      | Not Provided | PEP listed positions | Unconfirmed (Missing) |")
        
        # Aliases
        lines.append(f"| Aliases       | None | {', '.join(c.get('aliases', [])) or 'None'} | Match Status |")
        
        # Organization
        c_org_score = sem.get("organization", {}).get("score", 50.0)
        lines.append(f"| Organization  | Not Provided | {sem.get('organization', {}).get('raw') or 'Not Provided'} | {c_org_score}% Semantic Similarity |")
        lines.append("")

        res_details = c.get('homonym_resolution_details', {})
        supporting = res_details.get('matched', [])
        conflicts = res_details.get('conflicted', [])
        missing = res_details.get('missing', [])

        lines.append(f"* **Which attributes support identity matching:** {', '.join(supporting) or 'None'}")
        lines.append(f"* **Which attributes create conflicts:** {', '.join(conflicts) or 'None'}")
        lines.append(f"* **Which attributes are missing:** {', '.join(missing) or 'None'}")
        lines.append(f"* **Whether the candidate is likely the same person or merely a namesake:** {res_details.get('reason')}")
        lines.append("")

    # Semantic Identity Analysis
    lines.append("## Semantic Identity Analysis")
    lines.append("")
    lines.append("Show normalization and semantic comparison results for professional roles and organizational affiliations:")
    lines.append("")
    for c in candidates or []:
        sem = c.get("semantic_analysis_details", {})
        lines.append(f"### Candidate: {c.get('name')} ({c.get('entity_id')})")
        lines.append(f"* **Occupation comparison:**")
        lines.append(f"  - Target Raw Value: `{context or 'Not Provided'}`")
        lines.append(f"  - Candidate Raw Value: `{sem.get('occupation', {}).get('raw') or 'Not Provided'}`")
        lines.append(f"  - Normalized Target Value: `{sem.get('occupation', {}).get('normalized') or 'Not Provided'}`")
        lines.append(f"  - Normalized Candidate Value: `{sem.get('occupation', {}).get('normalized') or 'Not Provided'}`")
        lines.append(f"  - Semantic Similarity Score: **{sem.get('occupation', {}).get('score', 50.0)}%**")
        lines.append(f"  - Explanation: {sem.get('occupation', {}).get('explanation')}")
        lines.append(f"* **Organization comparison:**")
        lines.append(f"  - Target Raw Value: `{context or 'Not Provided'}`")
        lines.append(f"  - Candidate Raw Value: `{sem.get('organization', {}).get('raw') or 'Not Provided'}`")
        lines.append(f"  - Normalized Target Value: `{sem.get('organization', {}).get('normalized') or 'Not Provided'}`")
        lines.append(f"  - Normalized Candidate Value: `{sem.get('organization', {}).get('normalized') or 'Not Provided'}`")
        lines.append(f"  - Semantic Similarity Score: **{sem.get('organization', {}).get('score', 50.0)}%**")
        lines.append(f"  - Explanation: {sem.get('organization', {}).get('explanation')}")
        lines.append("")

    # Dataset Context Analysis
    lines.append("## Dataset Context Analysis")
    lines.append("")
    lines.append("Show context-aware database listings and relevance scores:")
    lines.append("")
    for c in candidates or []:
        ds_ctx = c.get("dataset_context_details", {})
        lines.append(f"### Candidate: {c.get('name')} ({c.get('entity_id')})")
        lines.append(f"* **Context Relevance Score:** **{ds_ctx.get('relevance_score', 50.0)}%**")
        lines.append(f"* **Context Confidence Level:** {ds_ctx.get('confidence', 'Medium')}")
        lines.append(f"* **Categories Identified:** {', '.join(k.upper() for k, v in ds_ctx.get('categories', {}).items() if v) or 'None'}")
        lines.append(f"* **Explanation:** {ds_ctx.get('explanation')}")
        lines.append(f"* **Adjustments Applied:** Boost: +{ds_ctx.get('boost', 0.0)} pts, Penalty: -{ds_ctx.get('penalty', 0.0)} pts")
        lines.append("")

    # Article Attribution Analysis
    lines.append("## Article Attribution Analysis")
    lines.append("")
    lines.append("Show article-to-candidate attribution matching evidence:")
    lines.append("")
    for i, art in enumerate(llm_verifications or [], 1):
        url = art.get("url", "N/A")
        pub = urlparse(url).netloc or "Web Source"
        conf = float(art.get("final_confidence", 100.0))
        decision = str(art.get("decision", "Confirmed Attribution"))
        homonym_risk = str(art.get("homonym_risk", "Low"))
        scores = art.get("scores", {})
        
        is_contamination = conf < 75.0 or "Rejected" in decision or "Uncertain" in decision
        flag = " [POTENTIAL HOMONYM CONTAMINATION - EXCLUDED]" if is_contamination else " [ATTRIBUTED]"
        
        lines.append(f"### Article #{i}: {art.get('title', 'Untitled')}{flag}")
        lines.append(f"* **Publication:** {pub}")
        lines.append(f"* **URL:** {url}")
        lines.append(f"* **Attribution Confidence:** **{conf}%**")
        lines.append(f"* **Homonym Risk:** {homonym_risk}")
        lines.append(f"* **Attribution Decision:** {decision}")
        lines.append(f"* **Attribution Score Breakdown:**")
        lines.append(f"  - Name Match: {scores.get('name_match', 0)}%")
        lines.append(f"  - Occupation Match: {scores.get('occupation_match', 0)}%")
        lines.append(f"  - Organization Match: {scores.get('organization_match', 0)}%")
        lines.append(f"  - Location Match: {scores.get('location_match', 0)}%")
        lines.append(f"  - Nationality Match: {scores.get('nationality_match', 0)}%")
        lines.append(f"  - Alias Match: {scores.get('alias_match', 0)}%")
        lines.append(f"  - Context Match: {scores.get('context_match', 0)}%")
        lines.append(f"* **Semantic Reasoning:** {art.get('rationale') or art.get('semantic_reasoning', 'No explanation.')}")
        lines.append("")

    # Ranking Justification
    lines.append("## Ranking Justification")
    lines.append("")
    sorted_cands = sorted(candidates or [], key=lambda x: x.get("score", 0.0), reverse=True)
    if len(sorted_cands) > 1:
        c1_name = sorted_cands[0].get("name")
        c1_score = sorted_cands[0].get("score")
        c2_name = sorted_cands[1].get("name")
        c2_score = sorted_cands[1].get("score")
        lines.append(f"Candidate **{c1_name}** (Score: {c1_score}%) ranked above Candidate **{c2_name}** (Score: {c2_score}%) due to demographic alignment.")
        
        c1_details = sorted_cands[0].get("homonym_resolution_details", {})
        c2_details = sorted_cands[1].get("homonym_resolution_details", {})
        c1_matched = c1_details.get("matched", [])
        c2_conflicted = c2_details.get("conflicted", [])
        
        if c1_matched:
            lines.append(f"* Candidate #1 matches search input parameters: {', '.join(c1_matched)}.")
        if c2_conflicted:
            lines.append(f"* Candidate #2 exhibits conflicts on critical identity attributes: {', '.join(c2_conflicted)}.")
    else:
        lines.append("Only one candidate retrieved matching target name; comparative ranking not applicable.")
    lines.append("")

    # False Positive Risk Assessment
    lines.append("## False Positive Risk Assessment")
    lines.append("")
    if sorted_cands:
        highest_cand = sorted_cands[0]
        h_score = highest_cand.get("score", 0.0)
        res_details = highest_cand.get("homonym_resolution_details", {})
        conflicts = res_details.get("conflicted", [])
        
        if h_score >= 75.0 and len(conflicts) == 0:
            risk = "LOW"
            reason = "High score and direct biometric matches (DOB/Nationality) reduce false positive risk."
        elif h_score >= 45.0:
            risk = "MEDIUM"
            reason = "Missing confirmatory biometrics or minor demographic variances suggest possibility of naming confusion."
        else:
            risk = "HIGH"
            reason = "Only name similarity is present. Major attributes conflict or are completely missing, indicating a namesake."
            
        lines.append(f"* **False Positive Risk Rating:** **{risk}**")
        lines.append(f"* **Reasons:** {reason}")
    else:
        lines.append("* **False Positive Risk Rating:** **HIGH**")
        lines.append("* **Reasons:** No candidates retrieved for confirmation.")
    lines.append("")

    # Final Investigation Conclusion
    lines.append("## Final Investigation Conclusion")
    lines.append("")
    if selected_candidate:
        lines.append(f"* **Selected Identity:** {selected_candidate.get('name')} (ID: {selected_candidate.get('entity_id')})")
        lines.append(f"* **Confidence Level:** {homonym_analysis.get('confidence', 'MEDIUM')}")
        lines.append(f"* **Matching Evidence:** OpenSanctions match score of {selected_candidate.get('score')}% accompanied by corresponding adverse articles.")
        lines.append(f"* **Conflicting Evidence:** Mismatch in details or missing biometrics.")
        lines.append(f"* **Remaining Uncertainties:** Missing primary passport data, birth city, or official identification details.")
        lines.append("* **Recommended Manual Review Actions:** Verify national registries for ID validation, contact correspondent bank to confirm background, audit source files.")
    else:
        lines.append("No candidate was resolved. Manual case escalation is required.")
    lines.append("")

    return "\n".join(lines)

