# -*- coding: utf-8 -*-
"""
AML/PEP/Sanctions Web Agent - Streamlit Dashboard
Author: Expert Senior Software Engineer & AML/Compliance Architect
"""

import os
import sys
import streamlit as st
import pandas as pd
from datetime import datetime

# Add project root to path for imports
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from services.pep_service import PEPService
from services.search_service import SearchService
from utils.keyword_detector import detect_keywords
from database.db_manager import DBManager
from main import export_report_file

# Streamlit Configuration - MUST BE FIRST
st.set_page_config(
    page_title="AML / PEP / Sanctions Compliance Agent",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom premium CSS styling injection
st.markdown("""
<style>
    .main-title {
        font-family: 'Outfit', 'Inter', sans-serif;
        font-weight: 800;
        font-size: 2.5rem;
        color: #1E3A8A;
        margin-bottom: 0.2rem;
    }
    .subtitle {
        font-family: 'Inter', sans-serif;
        font-size: 1.1rem;
        color: #4B5563;
        margin-bottom: 2rem;
    }
    .metric-card {
        background-color: #FFFFFF;
        border: 1px solid #E5E7EB;
        padding: 1.25rem;
        border-radius: 12px;
        box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.05);
        text-align: center;
    }
    .metric-value {
        font-size: 2.2rem;
        font-weight: 700;
        margin-top: 0.5rem;
    }
    .card-low {
        background-color: #F0FDF4;
        border-left: 6px solid #16A34A;
        color: #14532D;
        padding: 1.5rem;
        border-radius: 8px;
    }
    .card-medium {
        background-color: #FEF3C7;
        border-left: 6px solid #D97706;
        color: #78350F;
        padding: 1.5rem;
        border-radius: 8px;
    }
    .card-high {
        background-color: #FEF2F2;
        border-left: 6px solid #DC2626;
        color: #7F1D1D;
        padding: 1.5rem;
        border-radius: 8px;
    }
    .card-critical {
        background-color: #FFF5F5;
        border-left: 8px solid #991B1B;
        color: #7F1D1D;
        padding: 1.5rem;
        border-radius: 8px;
    }
    .source-block {
        background-color: #F9FAFB;
        border: 1px solid #F3F4F6;
        padding: 1rem;
        border-radius: 8px;
        margin-bottom: 0.75rem;
    }
    .profile-banner {
        background: linear-gradient(135deg, #EFF6FF, #DBEAFE);
        border: 1px solid #BFDBFE;
        padding: 1.25rem;
        border-radius: 12px;
        margin-bottom: 1.5rem;
    }
</style>
""", unsafe_allow_html=True)

# Session State Initialization
if "flow_stage" not in st.session_state:
    st.session_state.flow_stage = "INPUT"
if "detected_profiles" not in st.session_state:
    st.session_state.detected_profiles = []
if "selected_profile" not in st.session_state:
    st.session_state.selected_profile = None
if "current_report" not in st.session_state:
    st.session_state.current_report = None
if "inputs" not in st.session_state:
    st.session_state.inputs = {
        "name": "",
        "dob": "",
        "nationality": "",
        "context": "",
        "search_depth": "basic"
    }

def run_profile_audit_pipeline(name: str, selected_profile: dict, dob: str = None, 
                               nationality: str = None, depth: str = "basic") -> dict:
    """
    Step 3 Phase 2 - Deep Audit & Final Risk Scoring matching the confirmed profile.
    """
    db = DBManager()
    pep_service = PEPService()
    search_service = SearchService()
    
    # Construct combined profession-country profile description
    profession = selected_profile.get("profession", "")
    country = selected_profile.get("country", "")
    summary = selected_profile.get("context_summary", "")
    
    profile_desc = f"Confirmed Profile: {profession} based in {country}. Summary: {summary}"
    
    # 1. Insert entity with selected profile details
    entity_id = db.insert_entity(name, dob or summary, nationality or country, profile_desc)
    
    # 2. PEP/Sanctions screening
    pep_res = pep_service.screen_individual(name, dob, nationality or country)
    
    # 3. Deep target search and content extraction matching selected context
    search_results = search_service.execute_deep_audit(name, selected_profile, depth)
    
    # 4. Save searches to DB
    for res in search_results:
        db.insert_search(entity_id, depth, res["query_used"], res["url"], res["cleaned_content"])
        
    pep_status = pep_res.get("pep_status", False)
    sanctions_found = pep_res.get("sanctions_found", False)
    
    pep_points = 0
    if sanctions_found:
        pep_points += 50
    elif pep_status:
        pep_points += 20
        
    keyword_points = 0
    llm_points = 0
    detected_keywords_log = []
    llm_verifications = []
    
    for res in search_results:
        kw_analysis = detect_keywords(res["cleaned_content"])
        
        for item in kw_analysis["detected"]:
            detected_keywords_log.append({
                "keyword": item["keyword"],
                "points": item["points"],
                "snippet": item["snippets"][0] if item["snippets"] else ""
            })
            
        keyword_points += kw_analysis["capped_points"]
        
        # Verify with selected profile details
        if kw_analysis["total_points"] > 0:
            llm_res = search_service.verify_with_llm(
                target_name=name,
                target_dob=dob,
                target_nationality=nationality or country,
                target_context=profile_desc,
                article_title=res["title"],
                article_url=res["url"],
                article_content=res["cleaned_content"],
                selected_profile=selected_profile
            )
            
            # Anti-homonym condition check
            if not llm_res.get("is_homonym", True) and llm_res.get("is_adverse_media", False):
                sev = llm_res.get("severity_score", 0)
                llm_points = max(llm_points, sev * 4)  # Scale to 0-40 points
                
            llm_verifications.append({
                "url": res["url"],
                "title": res["title"],
                "is_homonym": llm_res.get("is_homonym", True),
                "is_adverse_media": llm_res.get("is_adverse_media", False),
                "rationale": llm_res.get("entity_resolution_rationale", "No explanation."),
                "severity": llm_res.get("severity_score", 0),
                "explanation": llm_res.get("risk_explanation", "")
            })
            
    keyword_points = min(40, keyword_points)
    final_score = min(100, pep_points + keyword_points + llm_points)
    
    # Score classification and final decision
    if final_score <= 20:
        risk_level = "LOW"
        decision = "APPROVE"
    elif final_score <= 50:
        risk_level = "MEDIUM"
        decision = "APPROVE"
    elif final_score <= 80:
        risk_level = "HIGH"
        decision = "REJECT"
    else:
        risk_level = "CRITICAL"
        decision = "REJECT"
        
    anti_homonym_explanation = ""
    for idx, ver in enumerate(llm_verifications):
        status_str = "MATCHED (Not Homonym)" if not ver["is_homonym"] else "FALSE POSITIVE (Homonym)"
        anti_homonym_explanation += (
            f"Source {idx+1}: {ver['title']} ({ver['url']})\n"
            f"Resolution Decision: {status_str}\n"
            f"Demographic & Rationale Analysis: {ver['rationale']}\n"
            f"Adverse Content Finding: {'YES' if ver['is_adverse_media'] else 'NO'} (Severity: {ver['severity']}/10)\n"
            f"Risk Explanation: {ver['explanation']}\n\n"
        )
        
    if not anti_homonym_explanation:
        anti_homonym_explanation = "No adverse media verification triggered."
        
    # 5. Insert report into DB
    report_id = db.insert_risk_report(
        entity_id=entity_id,
        pep_status=pep_status,
        sanctions_found=sanctions_found,
        pep_details=pep_res,
        final_score=final_score,
        risk_level=risk_level,
        explanation=anti_homonym_explanation
    )
    
    # 6. Insert detected keywords to DB
    for kw in detected_keywords_log:
        db.insert_detected_keyword(report_id, kw["keyword"], kw["points"], kw["snippet"])
        
    # Build report dict
    report = {
        "report_id": report_id,
        "name": name,
        "dob": dob,
        "nationality": nationality or country,
        "context": profile_desc,
        "pep_status": pep_status,
        "sanctions_found": sanctions_found,
        "pep_details": pep_res,
        "final_score": final_score,
        "risk_level": risk_level,
        "decision": decision,
        "explanations": anti_homonym_explanation,
        "keywords": detected_keywords_log,
        "searches": search_results,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "db_mode": "SQLite Fallback" if db.use_sqlite else "PostgreSQL"
    }
    
    export_report_file(report)
    return report

def render_risk_level_card(score: int, level: str, name: str, decision: str):
    icon = "🔴" if decision == "REJECT" else "🟢"
    action_text = f"Compliance Action: <b>{decision}</b>"
    
    if level == "LOW":
        st.markdown(f"""
        <div class="card-low">
            <h3>🟢 LOW RISK LEVEL ({decision})</h3>
            <p>Target entity <b>{name}</b> has completed the screening process with a risk score of <b>{score}/100</b>. 
            No severe adverse sanctions or confirmed Politically Exposed Person (PEP) indicators detected. {action_text}.</p>
        </div>
        """, unsafe_allow_html=True)
    elif level == "MEDIUM":
        st.markdown(f"""
        <div class="card-medium">
            <h3>🟡 MEDIUM RISK LEVEL ({decision})</h3>
            <p>Target entity <b>{name}</b> screened with a risk score of <b>{score}/100</b>. 
            Contains PEP indicators or mild keyword hits. Monitor and perform standard due diligence checks. {action_text}.</p>
        </div>
        """, unsafe_allow_html=True)
    elif level == "HIGH":
        st.markdown(f"""
        <div class="card-high">
            <h3>🔴 HIGH RISK LEVEL ({decision})</h3>
            <p>Target entity <b>{name}</b> has returned a high risk score of <b>{score}/100</b>. 
            Fuzzy matches found on global sanctions, PEP registers, or adverse media. Enhanced Due Diligence (EDD) is recommended. {action_text}.</p>
        </div>
        """, unsafe_allow_html=True)
    else:
        st.markdown(f"""
        <div class="card-critical">
            <h3>🚨 CRITICAL RISK LEVEL ({decision})</h3>
            <p>Target entity <b>{name}</b> has returned a critical risk score of <b>{score}/100</b>. 
            Confirmed matches found on international sanctions registers or verified adverse media. 
            Immediate compliance review required. Recommended Action: Halt all business transactions. {action_text}.</p>
        </div>
        """, unsafe_allow_html=True)

def main():
    db = DBManager()
    
    # Sidebar logo/titles
    st.markdown('<div class="main-title">🛡️ AML / PEP / Sanctions Compliance Agent</div>', unsafe_allow_html=True)
    st.markdown('<div class="subtitle">Interactive Entity Resolution & Adverse Media Screening Engine</div>', unsafe_allow_html=True)

    # Sidebar Header
    st.sidebar.header("🎯 Investigation Target")

    # Render inputs in Sidebar for INPUT and VERIFIED stages
    if st.session_state.flow_stage in ("INPUT", "VERIFIED"):
        st.session_state.inputs["name"] = st.sidebar.text_input(
            "Full Name", value=st.session_state.inputs["name"], placeholder="E.g., John Smith"
        )
        st.session_state.inputs["dob"] = st.sidebar.text_input(
            "Date of Birth", value=st.session_state.inputs["dob"], placeholder="YYYY-MM-DD (Optional)"
        )
        st.session_state.inputs["nationality"] = st.sidebar.text_input(
            "Nationality / Country", value=st.session_state.inputs["nationality"], placeholder="E.g., United Kingdom (Optional)"
        )
        st.session_state.inputs["context"] = st.sidebar.text_area(
            "Occupation / Company Context", value=st.session_state.inputs["context"], placeholder="E.g., Investment Banker (Optional)"
        )
        st.sidebar.markdown("---")
        st.sidebar.header("⚙️ Search Configurations")
        st.session_state.inputs["search_depth"] = st.sidebar.radio(
            "Search Intensity Depth", options=["basic", "advanced"], index=0, format_func=lambda x: x.upper()
        )
        
        # Phase 1 Button: Verify Homonyms
        verify_btn = st.sidebar.button("1. 🔍 Verify Homonyms", type="primary", use_container_width=True)
        
        if verify_btn:
            if not st.session_state.inputs["name"].strip():
                st.error("❌ Error: Target Name is required.")
            else:
                with st.spinner("Executing Homonym Discovery Phase via Tavily + Groq..."):
                    try:
                        search_service = SearchService()
                        profiles = search_service.discover_homonyms(
                            person_name=st.session_state.inputs["name"],
                            country=st.session_state.inputs["nationality"]
                        )
                        st.session_state.detected_profiles = profiles
                        st.session_state.selected_profile = None
                        st.session_state.flow_stage = "VERIFIED"
                        st.rerun()
                    except Exception as e:
                        st.error(f"Homonym discovery failed: {e}")
        
        # Phase 3 Button: Start Full Audit (only visible after verification)
        if st.session_state.flow_stage == "VERIFIED":
            st.sidebar.markdown("---")
            audit_btn = st.sidebar.button("2. 🚀 Start Full Web Search & Audit", type="primary", use_container_width=True)
            
            if audit_btn:
                # Determine which profile to use
                selected = st.session_state.selected_profile
                if selected is None:
                    profiles = st.session_state.detected_profiles
                    if profiles:
                        selected = profiles[0]
                    else:
                        selected = {
                            "id": "default-slug",
                            "profession": st.session_state.inputs["context"] or "Corporate Professional",
                            "country": st.session_state.inputs["nationality"] or "Global",
                            "context_summary": "No profile background description."
                        }
                
                with st.spinner("Running Deep Adverse Audit via Tavily + Groq + OpenSanctions..."):
                    try:
                        report = run_profile_audit_pipeline(
                            name=st.session_state.inputs["name"],
                            selected_profile=selected,
                            dob=st.session_state.inputs["dob"],
                            nationality=st.session_state.inputs["nationality"],
                            depth=st.session_state.inputs["search_depth"]
                        )
                        st.session_state.current_report = report
                        st.session_state.flow_stage = "COMPLETED"
                        st.rerun()
                    except Exception as e:
                        st.error(f"Deep Audit failed: {e}")

    elif st.session_state.flow_stage == "DISAMBIGUATION":
        st.sidebar.info("⏳ Awaiting target profile resolution...")
        st.sidebar.write(f"**Target Name:** {st.session_state.inputs['name']}")
        st.sidebar.caption(f"Resolve homonyms in the main workspace to proceed.")
        
        reset_btn = st.sidebar.button("↩️ Reset Investigation", type="secondary", use_container_width=True)
        if reset_btn:
            st.session_state.flow_stage = "INPUT"
            st.session_state.detected_profiles = []
            st.session_state.selected_profile = None
            st.session_state.current_report = None
            st.rerun()

    else: # COMPLETED stage
        st.sidebar.success("✅ Investigation Complete")
        st.sidebar.write(f"**Name:** {st.session_state.inputs['name']}")
        st.sidebar.write(f"**DOB:** {st.session_state.inputs['dob'] or 'Not provided'}")
        
        # Display short profile metadata card
        st.sidebar.info(f"**Audited Context:**\n{st.session_state.current_report['context']}")
        
        new_audit_btn = st.sidebar.button("↩️ Start New Screening", type="primary", use_container_width=True)
        if new_audit_btn:
            st.session_state.flow_stage = "INPUT"
            st.session_state.detected_profiles = []
            st.session_state.selected_profile = None
            st.session_state.current_report = None
            st.rerun()

    # Sidebar Keys Check/Status
    st.sidebar.markdown("---")
    st.sidebar.subheader("🔌 Connection Status")
    tavily_ok = bool(os.getenv("TAVILY_API_KEY"))
    groq_ok = bool(os.getenv("GROQ_API_KEY"))
    opensanctions_ok = bool(os.getenv("OPENSANCTIONS_API_KEY"))
    st.sidebar.caption(f"Database Engine: {'SQLite' if db.use_sqlite else 'PostgreSQL'}")
    st.sidebar.caption(f"Tavily API: {'🟢 Connected' if tavily_ok else '🔴 Sandbox Demo'}")
    st.sidebar.caption(f"Groq API: {'🟢 Connected' if groq_ok else '🔴 Sandbox Demo'}")
    st.sidebar.caption(f"OpenSanctions: {'🟢 Connected' if opensanctions_ok else '🟡 Local Match Fallback'}")

    # Layout Workspace Tabs
    tab_screening, tab_pep, tab_ai, tab_keywords, tab_history = st.tabs([
        "🔍 Screening Workspace", 
        "📂 PEP & Sanctions Database", 
        "🤖 AI Anti-Homonym Verification",
        "🔤 Keyword Audit", 
        "📜 Investigation History"
    ])

    with tab_screening:
        if st.session_state.flow_stage == "INPUT":
            st.subheader("Compliance Screening Console")
            st.write("Submit target details on the sidebar to execute real-time adverse screening and compliance validation.")
            st.info('💡 Fill out the parameters in the sidebar and click **"1. Verify Homonyms"** to start.')

        elif st.session_state.flow_stage == "VERIFIED":
            profiles = st.session_state.detected_profiles
            
            if len(profiles) > 1:
                # Multiple profiles detected — show disambiguation UI
                st.subheader(f"⚠️ Multiple Profiles Detected for '{st.session_state.inputs['name']}'")
                st.markdown(
                    "We detected multiple distinct individuals sharing this name. "
                    "Select the profile that matches your actual target, then click "
                    '**"2. Start Full Web Search & Audit"** in the sidebar.'
                )
                
                st.markdown("### Discovered Profiles Comparison")
                comparison_list = []
                for p in profiles:
                    comparison_list.append({
                        "Profession / Role": p["profession"],
                        "Country / Location": p["country"],
                        "Biography & Context Summary": p["context_summary"]
                    })
                st.dataframe(pd.DataFrame(comparison_list), use_container_width=True)
                
                st.markdown("### Resolve Target Profile")
                options = []
                for idx, p in enumerate(profiles):
                    options.append(f"Profile {idx+1}: {p['profession']} ({p['country']})")
                    
                selected_label = st.radio(
                    "Which profile represents the targeted individual under audit?",
                    options=options,
                    index=0
                )
                
                selected_idx = options.index(selected_label)
                st.session_state.selected_profile = profiles[selected_idx]
                
            elif len(profiles) == 1:
                # Single profile — auto-select and show confirmation
                st.subheader("✅ Single Profile Identified")
                p = profiles[0]
                st.session_state.selected_profile = p
                st.markdown(f"**Profession:** {p['profession']}")
                st.markdown(f"**Country:** {p['country']}")
                st.markdown(f"**Context:** {p['context_summary']}")
                st.info('Profile auto-selected. Click **"2. Start Full Web Search & Audit"** in the sidebar to proceed.')
                
            else:
                # No profiles found
                st.subheader("ℹ️ No Distinct Profiles Found")
                st.warning("The homonym discovery did not return any distinct profiles. You can still run the Deep Audit with the details you provided.")
                st.session_state.selected_profile = {
                    "id": "manual-input",
                    "profession": st.session_state.inputs["context"] or "Unknown",
                    "country": st.session_state.inputs["nationality"] or "Global",
                    "context_summary": "Manually entered target."
                }

        elif st.session_state.flow_stage == "DISAMBIGUATION":
            # Legacy compatibility — redirect to VERIFIED
            st.session_state.flow_stage = "VERIFIED"
            st.rerun()

        elif st.session_state.flow_stage == "COMPLETED":
            report = st.session_state.current_report
            st.subheader("Audited Risk Assessment Report")
            
            # Display target banner
            st.markdown(f"""
            <div class="profile-banner">
                <h4>👤 Confirmed Audit Target Profile</h4>
                <b>Name:</b> {report['name']} | <b>DOB:</b> {report['dob'] or 'Not provided'} | <b>Nationality:</b> {report['nationality']}<br>
                <b>Profile context:</b> {report['context']}
            </div>
            """, unsafe_allow_html=True)

            # Columns for metrics
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.markdown(f"""
                <div class="metric-card">
                    <span style="color: #6B7280; font-size: 0.9rem;">FINAL RISK SCORE</span>
                    <div class="metric-value" style="color: {'#991B1B' if report['final_score'] > 80 else '#DC2626' if report['final_score'] > 50 else '#D97706' if report['final_score'] > 20 else '#16A34A'}">
                        {report['final_score']}/100
                    </div>
                </div>
                """, unsafe_allow_html=True)
            with col2:
                st.markdown(f"""
                <div class="metric-card">
                    <span style="color: #6B7280; font-size: 0.9rem;">PEP STATUS</span>
                    <div class="metric-value" style="color: {'#DC2626' if report['pep_status'] else '#16A34A'}">
                        {'MATCHED' if report['pep_status'] else 'CLEAR'}
                    </div>
                </div>
                """, unsafe_allow_html=True)
            with col3:
                st.markdown(f"""
                <div class="metric-card">
                    <span style="color: #6B7280; font-size: 0.9rem;">SANCTION WATCH</span>
                    <div class="metric-value" style="color: {'#991B1B' if report['sanctions_found'] else '#16A34A'}">
                        {'LISTED' if report['sanctions_found'] else 'CLEAR'}
                    </div>
                </div>
                """, unsafe_allow_html=True)
            with col4:
                st.markdown(f"""
                <div class="metric-card">
                    <span style="color: #6B7280; font-size: 0.9rem;">KEYWORDS SCORE</span>
                    <div class="metric-value" style="color: #4B5563">
                        {sum(kw['points'] for kw in report['keywords'])}
                    </div>
                </div>
                """, unsafe_allow_html=True)
                
            st.markdown("<br>", unsafe_allow_html=True)
            
            # Decision Risk Card
            render_risk_level_card(report["final_score"], report["risk_level"], report["name"], report.get("decision", "APPROVE"))
            
            st.markdown("### Profile Demographics Log")
            st.dataframe(pd.DataFrame([{
                "Profile Target": report["name"],
                "DOB Details": report["dob"] or "Not Provided",
                "Nationality": report["nationality"] or "Not Provided",
                "Screening Timestamp": report["timestamp"],
                "Persisted ID": report["report_id"],
                "Database Engine": report["db_mode"]
            }]), use_container_width=True, hide_index=True)

    with tab_pep:
        st.subheader("Sanctions & Politically Exposed Persons (PEP) Matches")
        report = st.session_state.current_report
        
        if report:
            matches = report["pep_details"]["matches"]
            if not matches:
                st.success("🎉 No fuzzy matches detected in the OpenSanctions databases.")
            else:
                st.warning(f"⚠️ Detected {len(matches)} potential database match(es).")
                for match in matches:
                    with st.expander(f"👤 Match: {match['name']} (Match Confidence Score: {match['score']}%)"):
                        col_left, col_right = st.columns(2)
                        with col_left:
                            st.write(f"**PEP Status:** {'Listed PEP' if match['pep_status'] else 'Clear'}")
                            st.write(f"**Sanctions Found:** {'Listed Sanctioned' if match['sanctions_found'] else 'Clear'}")
                            st.write(f"**Nationality:** {match['nationality'] or 'Not Listed'}")
                            st.write(f"**Birth Date:** {match['birth_date'] or 'Not Listed'}")
                        with col_right:
                            st.write(f"**Sources/Datasets:**")
                            for ds in match["datasets"]:
                                st.markdown(f"- `{ds}`")
                        st.markdown("---")
                        st.write(f"**Compliance Notes / Description:**")
                        st.write(match["details"])
        else:
            st.info("💡 Run a screening analysis first to see database details.")

    with tab_ai:
        st.subheader("Llama 3.3 AI Anti-Homonym Resolution & Adverse Media Insights")
        report = st.session_state.current_report
        
        if report:
            st.markdown(f"#### Target Entity: **{report['name']}**")
            st.markdown("---")
            
            exp_text = report["explanations"]
            if "No adverse media verification triggered" in exp_text:
                st.success("🟢 No adverse media triggered. No homonym conflict resolution required.")
            else:
                st.info("💡 **AI Assessment Log:**")
                st.text(exp_text)
                
            st.markdown("### Scanned Media Evidence")
            for idx, search in enumerate(report["searches"]):
                st.markdown(f"""
                <div class="source-block">
                    <b>[{idx+1}] {search['title']}</b><br>
                    URL: <a href="{search['url']}" target="_blank">{search['url']}</a><br>
                    <i>Search Query: "{search['query_used']}"</i>
                </div>
                """, unsafe_allow_html=True)
        else:
            st.info("💡 Run a screening analysis first to see AI resolution metrics.")

    with tab_keywords:
        st.subheader("Adverse Content & AML Keyword Audit")
        report = st.session_state.current_report
        
        if report:
            kw_log = report["keywords"]
            if not kw_log:
                st.success("🟢 No compliance risk keywords were identified in the crawled materials.")
            else:
                st.markdown("### Detected Keyword Occurrences")
                kw_df = pd.DataFrame(kw_log)
                kw_df.columns = ["Risk Keyword", "Point Contribution", "Sample Text Snippet"]
                st.dataframe(kw_df, use_container_width=True, hide_index=True)
                
                st.markdown("### Full Extracted Texts Snippet")
                for s in report["searches"]:
                    with st.expander(f"📄 Source: {s['title']}"):
                        st.caption(f"URL: {s['url']}")
                        st.write(s["cleaned_content"])
        else:
            st.info("💡 Run a screening analysis to see keyword audit trails.")

    with tab_history:
        st.subheader("Database Investigation Records")
        history = db.get_investigation_reports()
        
        if not history:
            st.info("No investigations stored in the database yet.")
        else:
            history_df = pd.DataFrame(history)
            history_df.columns = [
                "Report ID", "Full Name", "DOB", "Nationality", 
                "Risk Score", "Risk Level", "PEP Status", 
                "Sanctions Found", "Date Screened"
            ]
            st.dataframe(history_df, use_container_width=True, hide_index=True)
            
            st.markdown("### Load Historical Report Detail")
            report_ids = [row["report_id"] for row in history]
            selected_report_id = st.selectbox(
                "Select a report by ID and Name to reload into screen workspace:", 
                options=report_ids,
                format_func=lambda x: f"ID {x} - {next(item['full_name'] for item in history if item['report_id'] == x)} (Score: {next(item['final_score'] for item in history if item['report_id'] == x)})"
            )
            
            load_hist = st.button("🔄 Load Selected Report", type="secondary")
            if load_hist:
                try:
                    loaded_data = db.get_report_details(selected_report_id)
                    if loaded_data:
                        # Extract decision from Risk level
                        r_level = loaded_data["risk_level"]
                        decision = "REJECT" if r_level in ["HIGH", "CRITICAL"] else "APPROVE"
                        
                        st.session_state.current_report = {
                            "report_id": loaded_data["report_id"],
                            "name": loaded_data["entity"]["full_name"],
                            "dob": loaded_data["entity"]["date_of_birth"],
                            "nationality": loaded_data["entity"]["nationality"],
                            "context": loaded_data["entity"]["additional_context"],
                            "pep_status": loaded_data["pep_status"],
                            "sanctions_found": loaded_data["sanctions_found"],
                            "pep_details": loaded_data["pep_details"],
                            "final_score": loaded_data["final_score"],
                            "risk_level": loaded_data["risk_level"],
                            "decision": decision,
                            "explanations": loaded_data["anti_homonym_explanation"],
                            "keywords": [
                                {
                                    "keyword": item["keyword"],
                                    "points": item["points"],
                                    "snippet": item["context"]
                                } for item in loaded_data["detected_keywords"]
                            ],
                            "searches": loaded_data["searches"],
                            "timestamp": str(loaded_data["created_at"]),
                            "db_mode": "SQLite Fallback" if db.use_sqlite else "PostgreSQL"
                        }
                        # Map current inputs in session state to match reloaded report
                        st.session_state.inputs["name"] = loaded_data["entity"]["full_name"]
                        st.session_state.inputs["dob"] = loaded_data["entity"]["date_of_birth"]
                        st.session_state.inputs["nationality"] = loaded_data["entity"]["nationality"]
                        
                        st.session_state.flow_stage = "COMPLETED"
                        st.success(f"Report ID {selected_report_id} reloaded successfully. View screening workspace.")
                        st.rerun()
                except Exception as e:
                    st.error(f"Could not load historical report: {e}")

if __name__ == "__main__":
    main()
