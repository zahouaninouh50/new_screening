# -*- coding: utf-8 -*-
"""
AML/PEP/Sanctions Compliance Agent — Web3 Premium Dark Mode UI
Author: Elite Senior Full-Stack Engineer & UX Architect
"""

import os
import sys
import base64
import logging
import streamlit as st

logger = logging.getLogger(__name__)
import streamlit.components.v1 as components
import pandas as pd
from datetime import datetime
from pathlib import Path

# Add project root to path for imports
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import importlib
if 'services.pep_service' in sys.modules:
    importlib.reload(sys.modules['services.pep_service'])
if 'services.search_service' in sys.modules:
    importlib.reload(sys.modules['services.search_service'])

from services.pep_service import PEPService
from services.search_service import SearchService
from database.db_manager import DBManager
from main import export_report_file
from utils.report_generator import generate_identity_resolution_report
from utils.scoring import calculate_detailed_sanctions_score, map_dataset_id_to_display_name

def set_api_failure_alert(provider: str, phase: str, exception: Exception, mode: str = "Deterministic Fallback Processing"):
    exc_str = str(exception).lower()
    if "429" in exc_str or "rate limit" in exc_str:
        status = "Rate Limited"
    elif "quota" in exc_str or "exhausted" in exc_str:
        status = "Quota Exhausted"
    elif "timeout" in exc_str or "timed out" in exc_str:
        status = "Timeout"
    elif any(x in exc_str for x in ["401", "403", "unauthorized", "forbidden", "apikey", "api key"]):
        status = "Authentication Error"
    elif any(err in exc_str for err in ["connection", "network", "host", "addrinfo", "nameresolutionerror"]):
        status = "Network Error"
    else:
        status = "Service Outage"
        
    st.session_state["api_status_alert"] = {
        "provider": provider,
        "status": status,
        "phase": phase,
        "reason": str(exception),
        "mode": mode
    }

# ─────────────────────────────────────────────────────────────────────────────
# PAGE CONFIG — MUST BE FIRST STREAMLIT CALL
# ─────────────────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="AML Compliance Agent — Web3 Intelligence Platform",
    page_icon="AML",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ─────────────────────────────────────────────────────────────────────────────
# MASTER CSS — Web3 Dark Mode Glassmorphism Theme
# ─────────────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
/* ── Google Fonts ── */
@import url('https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700;800;900&family=JetBrains+Mono:wght@400;500&display=swap');

/* ── Root Variables ── */
:root {
    --bg-void:        #020408;
    --bg-surface:     #060d18;
    --bg-card:        rgba(12, 20, 40, 0.85);
    --bg-glass:       rgba(255, 255, 255, 0.035);
    --border-glass:   rgba(139, 92, 246, 0.18);
    --border-subtle:  rgba(255, 255, 255, 0.06);
    --accent-purple:  #8b5cf6;
    --accent-violet:  #6d28d9;
    --accent-neon:    #a78bfa;
    --accent-cyan:    #22d3ee;
    --accent-pink:    #f472b6;
    --glow-purple:    0 0 30px rgba(139, 92, 246, 0.4), 0 0 60px rgba(139, 92, 246, 0.15);
    --glow-cyan:      0 0 20px rgba(34, 211, 238, 0.3);
    --text-primary:   #f1f5f9;
    --text-secondary: #94a3b8;
    --text-muted:     #475569;
    --radius-lg:      16px;
    --radius-xl:      24px;
    --font-main:      'Outfit', system-ui, sans-serif;
    --font-mono:      'JetBrains Mono', monospace;
}

/* ── Global Reset & Base ── */
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

html, body, .stApp {
    background: var(--bg-void) !important;
    font-family: var(--font-main) !important;
    color: var(--text-primary) !important;
}

/* Animated background grid */
.stApp::before {
    content: '';
    position: fixed;
    inset: 0;
    background-image:
        linear-gradient(rgba(139, 92, 246, 0.04) 1px, transparent 1px),
        linear-gradient(90deg, rgba(139, 92, 246, 0.04) 1px, transparent 1px);
    background-size: 60px 60px;
    pointer-events: none;
    z-index: 0;
}

/* Ambient glow orbs */
.stApp::after {
    content: '';
    position: fixed;
    width: 600px;
    height: 600px;
    border-radius: 50%;
    background: radial-gradient(circle, rgba(109, 40, 217, 0.08) 0%, transparent 70%);
    top: -200px;
    right: -100px;
    pointer-events: none;
    z-index: 0;
    animation: orb-drift 12s ease-in-out infinite alternate;
}

@keyframes orb-drift {
    0%   { transform: translate(0, 0) scale(1); }
    100% { transform: translate(-80px, 120px) scale(1.2); }
}

/* ── Scrollbar ── */
::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-track { background: var(--bg-void); }
::-webkit-scrollbar-thumb { background: var(--accent-violet); border-radius: 3px; }
::-webkit-scrollbar-thumb:hover { background: var(--accent-purple); }

/* ── Streamlit Block overrides ── */
.block-container {
    padding-top: 3.5rem !important;
    padding-left: 2rem !important;
    padding-right: 2rem !important;
    padding-bottom: 2rem !important;
    max-width: 1400px !important;
}

/* Push the very first element down so it clears Streamlit's fixed top toolbar */
.block-container > div:first-child {
    margin-top: 0.75rem !important;
}

/* ── Sidebar — Premium Glassmorphism + Smooth Slide Animation ── */

/* Slide-in keyframe: starts offscreen-left + transparent, glides to final position */
@keyframes sidebar-slide-in {
    0% {
        transform: translateX(-100%);
        opacity: 0;
        filter: blur(4px);
    }
    60% {
        opacity: 0.85;
        filter: blur(0px);
    }
    100% {
        transform: translateX(0%);
        opacity: 1;
        filter: blur(0px);
    }
}

section[data-testid="stSidebar"] {
    /* Deep layered dark glass */
    background:
        linear-gradient(
            160deg,
            rgba(109, 40, 217, 0.07) 0%,
            rgba(6, 13, 24, 0.97) 35%,
            rgba(2, 4, 8, 0.99) 100%
        ) !important;
    backdrop-filter: blur(32px) saturate(160%) !important;
    -webkit-backdrop-filter: blur(32px) saturate(160%) !important;

    /* Neon left-edge glow border */
    border-right: 1px solid rgba(139, 92, 246, 0.28) !important;
    box-shadow:
        inset -1px 0 0 rgba(139, 92, 246, 0.12),
        4px 0 40px rgba(109, 40, 217, 0.12),
        4px 0 80px rgba(109, 40, 217, 0.06) !important;

    /* Top accent line */
    border-top: 2px solid rgba(139, 92, 246, 0.35) !important;

    /* Smooth slide-in animation */
    animation: sidebar-slide-in 0.55s cubic-bezier(0.22, 1, 0.36, 1) both !important;

    /* Smooth slide-out on collapse via transition */
    transition:
        transform 0.45s cubic-bezier(0.22, 1, 0.36, 1),
        opacity   0.35s cubic-bezier(0.22, 1, 0.36, 1),
        width     0.45s cubic-bezier(0.22, 1, 0.36, 1) !important;
}

/* Inner scroll container padding */
section[data-testid="stSidebar"] > div:first-child {
    padding-top: 0rem !important;
    background: transparent !important;
}

/* Subtle horizontal rule between sidebar sections */
section[data-testid="stSidebar"] hr {
    border-color: rgba(139, 92, 246, 0.15) !important;
    margin: 0.75rem 0 !important;
}

/* Sidebar text overrides */
section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] div {
    font-family: var(--font-main) !important;
}

/* Sidebar section headings (st.markdown bold) */
section[data-testid="stSidebar"] strong {
    font-size: 0.7rem !important;
    font-weight: 700 !important;
    letter-spacing: 0.14em !important;
    text-transform: uppercase !important;
    color: rgba(167, 139, 250, 0.65) !important;
}

/* Sidebar collapse arrow button */
button[data-testid="collapsedControl"],
button[kind="header"] {
    transition: all 0.4s cubic-bezier(0.22, 1, 0.36, 1) !important;
}

/* ── All Streamlit Native Inputs ── */
.stTextInput > div > div > input,
.stTextArea > div > div > textarea,
.stSelectbox > div > div,
.stMultiSelect > div > div {
    background: rgba(255, 255, 255, 0.04) !important;
    border: 1px solid var(--border-glass) !important;
    border-radius: 10px !important;
    color: var(--text-primary) !important;
    font-family: var(--font-main) !important;
    font-size: 0.9rem !important;
    transition: border-color 0.3s, box-shadow 0.3s !important;
}

.stTextInput > div > div > input:focus,
.stTextArea > div > div > textarea:focus {
    border-color: var(--accent-purple) !important;
    box-shadow: 0 0 0 2px rgba(139, 92, 246, 0.2) !important;
    outline: none !important;
}

.stTextInput label,
.stTextArea label,
.stSelectbox label,
.stRadio label,
.stMultiSelect label {
    color: var(--text-secondary) !important;
    font-size: 0.82rem !important;
    font-weight: 500 !important;
    letter-spacing: 0.04em !important;
    text-transform: uppercase !important;
}

/* ── Buttons — Primary ── */
.stButton > button[kind="primary"],
.stButton > button[data-testid="baseButton-primary"] {
    background: linear-gradient(135deg, var(--accent-violet) 0%, var(--accent-purple) 100%) !important;
    border: none !important;
    color: #fff !important;
    font-family: var(--font-main) !important;
    font-weight: 700 !important;
    font-size: 0.88rem !important;
    letter-spacing: 0.08em !important;
    text-transform: uppercase !important;
    border-radius: 10px !important;
    padding: 0.6rem 1.5rem !important;
    cursor: pointer !important;
    transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1) !important;
    box-shadow: 0 4px 15px rgba(109, 40, 217, 0.35) !important;
    position: relative !important;
    overflow: hidden !important;
}

.stButton > button[kind="primary"]:hover {
    transform: translateY(-2px) !important;
    box-shadow: var(--glow-purple) !important;
}

.stButton > button[kind="primary"]:active {
    transform: translateY(0) !important;
}

/* ── Buttons — Secondary ── */
.stButton > button[kind="secondary"],
.stButton > button[data-testid="baseButton-secondary"] {
    background: transparent !important;
    border: 1px solid var(--border-glass) !important;
    color: var(--text-secondary) !important;
    font-family: var(--font-main) !important;
    font-weight: 500 !important;
    font-size: 0.85rem !important;
    letter-spacing: 0.06em !important;
    border-radius: 10px !important;
    transition: all 0.25s ease !important;
}

.stButton > button[kind="secondary"]:hover {
    border-color: var(--accent-purple) !important;
    color: var(--accent-neon) !important;
    box-shadow: 0 0 12px rgba(139, 92, 246, 0.2) !important;
}

/* ── LAUNCH BUTTON (special override via container class) ── */
.launch-btn-wrapper .stButton > button {
    background: linear-gradient(135deg, #6d28d9 0%, #8b5cf6 50%, #a78bfa 100%) !important;
    border: 1px solid rgba(167, 139, 250, 0.4) !important;
    color: #fff !important;
    font-family: var(--font-main) !important;
    font-weight: 800 !important;
    font-size: 1.05rem !important;
    letter-spacing: 0.18em !important;
    text-transform: uppercase !important;
    border-radius: 14px !important;
    padding: 1rem 3rem !important;
    width: 100% !important;
    cursor: pointer !important;
    transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1) !important;
    box-shadow: 0 0 30px rgba(139, 92, 246, 0.5), 0 0 60px rgba(139, 92, 246, 0.2), inset 0 1px 0 rgba(255,255,255,0.1) !important;
    animation: btn-pulse 3s ease-in-out infinite !important;
}

@keyframes btn-pulse {
    0%, 100% { box-shadow: 0 0 30px rgba(139, 92, 246, 0.5), 0 0 60px rgba(139, 92, 246, 0.2), inset 0 1px 0 rgba(255,255,255,0.1); }
    50%       { box-shadow: 0 0 50px rgba(139, 92, 246, 0.8), 0 0 100px rgba(139, 92, 246, 0.35), inset 0 1px 0 rgba(255,255,255,0.15); }
}

.launch-btn-wrapper .stButton > button:hover {
    transform: translateY(-3px) scale(1.01) !important;
    box-shadow: 0 0 60px rgba(139, 92, 246, 0.9), 0 0 120px rgba(139, 92, 246, 0.4) !important;
}

/* ── Tabs ── */
.stTabs [data-baseweb="tab-list"] {
    background: rgba(255,255,255,0.02) !important;
    border-radius: 12px !important;
    border: 1px solid var(--border-subtle) !important;
    padding: 4px !important;
    gap: 2px !important;
}

.stTabs [data-baseweb="tab"] {
    background: transparent !important;
    color: var(--text-muted) !important;
    font-family: var(--font-main) !important;
    font-weight: 500 !important;
    font-size: 0.82rem !important;
    letter-spacing: 0.04em !important;
    border-radius: 8px !important;
    padding: 0.5rem 1rem !important;
    transition: all 0.2s ease !important;
}

.stTabs [aria-selected="true"] {
    background: linear-gradient(135deg, var(--accent-violet), var(--accent-purple)) !important;
    color: #fff !important;
}

/* ── Expanders ── */
.streamlit-expanderHeader {
    background: var(--bg-glass) !important;
    border: 1px solid var(--border-subtle) !important;
    border-radius: 10px !important;
    color: var(--text-secondary) !important;
    font-family: var(--font-main) !important;
}

/* ── Dataframes ── */
.stDataFrame { border-radius: 12px !important; overflow: hidden !important; }
.stDataFrame [data-testid="stDataFrameResizable"] { background: var(--bg-card) !important; }

/* ── Alerts ── */
.stSuccess, .stInfo, .stWarning, .stError {
    border-radius: 10px !important;
    border: none !important;
    font-family: var(--font-main) !important;
}

.stSuccess { background: rgba(16, 185, 129, 0.08) !important; border-left: 3px solid #10b981 !important; }
.stInfo    { background: rgba(59, 130, 246, 0.08) !important;  border-left: 3px solid #3b82f6 !important; }
.stWarning { background: rgba(245, 158, 11, 0.08) !important; border-left: 3px solid #f59e0b !important; }
.stError   { background: rgba(239, 68, 68, 0.08) !important;  border-left: 3px solid #ef4444 !important; }

/* ── Spinner ── */
.stSpinner > div { border-color: var(--accent-purple) transparent transparent transparent !important; }

/* ── Sidebar Headers ── */
section[data-testid="stSidebar"] h2,
section[data-testid="stSidebar"] h3 {
    color: var(--accent-neon) !important;
    font-family: var(--font-main) !important;
    font-weight: 600 !important;
    font-size: 0.85rem !important;
    letter-spacing: 0.1em !important;
    text-transform: uppercase !important;
}

section[data-testid="stSidebar"] .stCaption {
    color: var(--text-muted) !important;
    font-size: 0.78rem !important;
}

/* ── Custom Component Classes ── */

/* Glass Card */
.glass-card {
    background: var(--bg-glass);
    backdrop-filter: blur(20px);
    -webkit-backdrop-filter: blur(20px);
    border: 1px solid var(--border-glass);
    border-radius: var(--radius-lg);
    padding: 1.5rem;
    transition: transform 0.3s ease, box-shadow 0.3s ease;
}

.glass-card:hover {
    transform: translateY(-3px);
    box-shadow: 0 8px 32px rgba(0,0,0,0.3);
}

/* Metric Cards */
.metric-card {
    background: rgba(12, 20, 40, 0.7);
    backdrop-filter: blur(16px);
    border: 1px solid var(--border-glass);
    border-radius: 14px;
    padding: 1.4rem 1rem;
    text-align: center;
    transition: all 0.3s ease;
    position: relative;
    overflow: hidden;
}

.metric-card::before {
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 2px;
    background: linear-gradient(90deg, var(--accent-violet), var(--accent-cyan));
    opacity: 0;
    transition: opacity 0.3s;
}

.metric-card:hover::before { opacity: 1; }
.metric-card:hover { border-color: rgba(139, 92, 246, 0.4); transform: translateY(-4px); box-shadow: var(--glow-purple); }

.metric-label {
    font-size: 0.7rem;
    font-weight: 600;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: var(--text-muted);
    margin-bottom: 0.6rem;
}

.metric-value {
    font-size: 2rem;
    font-weight: 800;
    font-family: var(--font-mono);
    line-height: 1;
}

/* Profile Banner */
.profile-banner {
    background: linear-gradient(135deg, rgba(109,40,217,0.12) 0%, rgba(6,13,24,0.9) 100%);
    backdrop-filter: blur(24px);
    border: 1px solid rgba(139, 92, 246, 0.25);
    padding: 2rem;
    border-radius: var(--radius-xl);
    margin-bottom: 1.5rem;
    display: flex;
    align-items: center;
    gap: 2rem;
    position: relative;
    overflow: hidden;
}

.profile-banner::after {
    content: '';
    position: absolute;
    top: -50%; right: -10%;
    width: 300px; height: 300px;
    border-radius: 50%;
    background: radial-gradient(circle, rgba(139,92,246,0.08) 0%, transparent 70%);
    pointer-events: none;
}

.profile-img {
    width: 100px;
    height: 100px;
    border-radius: 50%;
    object-fit: cover;
    border: 2px solid rgba(139, 92, 246, 0.6);
    box-shadow: 0 0 20px rgba(139, 92, 246, 0.4), 0 0 40px rgba(139, 92, 246, 0.15);
    flex-shrink: 0;
}

/* Risk Level Cards */
.risk-card {
    border-radius: 14px;
    padding: 1.5rem;
    position: relative;
    overflow: hidden;
}

.risk-card::before {
    content: '';
    position: absolute;
    inset: 0;
    opacity: 0.05;
    background: repeating-linear-gradient(
        45deg,
        transparent,
        transparent 10px,
        rgba(255,255,255,0.3) 10px,
        rgba(255,255,255,0.3) 11px
    );
}

.card-low      { background: rgba(16,185,129,0.08);  border: 1px solid rgba(16,185,129,0.3);  border-left: 4px solid #10b981; color: #6ee7b7; }
.card-medium   { background: rgba(245,158,11,0.08);  border: 1px solid rgba(245,158,11,0.3);  border-left: 4px solid #f59e0b; color: #fcd34d; }
.card-high     { background: rgba(239,68,68,0.08);   border: 1px solid rgba(239,68,68,0.3);   border-left: 4px solid #ef4444; color: #fca5a5; }
.card-critical { background: rgba(153,27,27,0.15);   border: 1px solid rgba(220,38,38,0.5);   border-left: 4px solid #dc2626; color: #fca5a5; animation: critical-pulse 2s infinite; }

@keyframes critical-pulse {
    0%, 100% { box-shadow: 0 0 0 0 rgba(220,38,38,0.3); }
    50%       { box-shadow: 0 0 0 8px rgba(220,38,38,0); }
}

/* Badge Chips */
.badge {
    display: inline-flex;
    align-items: center;
    gap: 0.3rem;
    padding: 0.25rem 0.65rem;
    border-radius: 20px;
    font-size: 0.7rem;
    font-weight: 700;
    font-family: var(--font-main);
    letter-spacing: 0.08em;
    text-transform: uppercase;
    margin-right: 0.4rem;
}

.badge-danger  { background: rgba(239,68,68,0.12);   color: #fca5a5; border: 1px solid rgba(239,68,68,0.35); }
.badge-success { background: rgba(16,185,129,0.12);  color: #6ee7b7; border: 1px solid rgba(16,185,129,0.35); }
.badge-neutral { background: rgba(107,114,128,0.12); color: #d1d5db; border: 1px solid rgba(107,114,128,0.3); }
.badge-warning { background: rgba(245,158,11,0.12);  color: #fcd34d; border: 1px solid rgba(245,158,11,0.35); }
.badge-en      { background: rgba(245,158,11,0.12);  color: #fcd34d; border: 1px solid rgba(245,158,11,0.35); }
.badge-fr      { background: rgba(139,92,246,0.12);  color: #c4b5fd; border: 1px solid rgba(139,92,246,0.35); }
.badge-ar      { background: rgba(16,185,129,0.12);  color: #6ee7b7; border: 1px solid rgba(16,185,129,0.35); }

/* Source Block */
.source-block {
    background: rgba(255,255,255,0.025);
    border: 1px solid var(--border-subtle);
    border-radius: 10px;
    padding: 1.1rem 1.3rem;
    margin-bottom: 0.6rem;
    color: var(--text-secondary);
    font-size: 0.88rem;
    transition: border-color 0.2s;
}

.source-block:hover { border-color: var(--border-glass); }

/* Page Section Headers */
.section-header {
    font-family: var(--font-main);
    font-size: 1.3rem;
    font-weight: 700;
    color: var(--text-primary);
    margin-bottom: 1rem;
    display: flex;
    align-items: center;
    gap: 0.6rem;
}

.section-header::after {
    content: '';
    flex: 1;
    height: 1px;
    background: linear-gradient(90deg, var(--border-glass), transparent);
    margin-left: 0.5rem;
}

/* App Title */
.app-title {
    font-family: var(--font-main);
    font-weight: 900;
    font-size: 1.65rem;
    background: linear-gradient(135deg, #a78bfa 0%, #22d3ee 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
    line-height: 1.2;
    letter-spacing: -0.02em;
}

.app-subtitle {
    font-family: var(--font-main);
    font-size: 0.78rem;
    color: var(--text-muted);
    font-weight: 400;
    margin-top: 0.2rem;
    letter-spacing: 0.04em;
}

.premium-action-bar {
    display: flex;
    align-items: center;
    gap: 0.75rem;
}

.premium-action-pill {
    position: relative;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 46px;
    height: 46px;
    border-radius: 18px;
    background: rgba(15, 23, 42, 0.72);
    border: 1px solid rgba(255, 255, 255, 0.08);
    color: rgba(241, 245, 249, 0.8);
    transition: transform 0.3s ease, box-shadow 0.3s ease, background 0.3s ease, color 0.3s ease;
    overflow: hidden;
}

.premium-action-pill:hover {
    transform: scale(1.1);
    background: rgba(34, 211, 238, 0.12);
    border-color: rgba(34, 211, 238, 0.28);
    color: #22d3ee;
    box-shadow: 0 18px 40px rgba(34, 211, 238, 0.18);
}

.premium-action-pill::before {
    content: '';
    position: absolute;
    inset: 0;
    background: radial-gradient(circle, rgba(34, 211, 238, 0.22) 0%, transparent 55%);
    opacity: 0;
    transition: opacity 0.3s ease;
}

.premium-action-pill:hover::before {
    opacity: 1;
}

.premium-action-pill svg {
    width: 20px;
    height: 20px;
    stroke: currentColor;
    stroke-width: 1.8;
    transition: color 0.3s ease;
}

.premium-tooltip {
    position: absolute;
    left: 50%;
    bottom: -2.4rem;
    transform: translateX(-50%) translateY(6px);
    padding: 0.42rem 0.8rem;
    border-radius: 999px;
    background: rgba(15, 23, 42, 0.96);
    border: 1px solid rgba(255, 255, 255, 0.08);
    color: #f8fafc;
    font-size: 0.72rem;
    letter-spacing: 0.02em;
    opacity: 0;
    pointer-events: none;
    transition: opacity 0.25s ease, transform 0.25s ease;
    white-space: nowrap;
    z-index: 2;
}

.premium-action-pill:hover .premium-tooltip {
    opacity: 1;
    transform: translateX(-50%) translateY(0);
}

/* Sidebar Logo Block */
.sidebar-logo {
    display: flex;
    align-items: center;
    gap: 0.75rem;
    padding: 1rem 0.5rem 1.5rem;
    border-bottom: 1px solid var(--border-subtle);
    margin-bottom: 1.2rem;
}

/* Status Dot */
.status-dot {
    display: inline-block;
    width: 7px;
    height: 7px;
    border-radius: 50%;
    margin-right: 6px;
    vertical-align: middle;
}

.dot-green  { background: #10b981; box-shadow: 0 0 6px rgba(16,185,129,0.6); }
.dot-red    { background: #ef4444; box-shadow: 0 0 6px rgba(239,68,68,0.6); }
.dot-yellow { background: #f59e0b; box-shadow: 0 0 6px rgba(245,158,11,0.6); }

/* Divider */
.vdivider {
    border: none;
    border-top: 1px solid var(--border-subtle);
    margin: 1rem 0;
}

/* Score arc display */
.score-arc-wrap {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
}

/* History table */
.stDataFrame thead th {
    background: rgba(109,40,217,0.15) !important;
    color: var(--accent-neon) !important;
    font-size: 0.72rem !important;
    letter-spacing: 0.08em !important;
    text-transform: uppercase !important;
}
</style>
""", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# SESSION STATE INITIALIZATION
# ─────────────────────────────────────────────────────────────────────────────
def init_session():
    defaults = {
        "app_state":          "landing",
        "flow_stage":         "INPUT",
        "detected_profiles":  [],
        "selected_profile":   None,
        "current_report":     None,
        "homonym_analysis":   None,
        "os_candidates":      [],
        "candidates":         [],
        "optimized_performance_mode": False,
        "inputs": {
            "name":         "",
            "dob":          "",
            "nationality":  "",
            "context":      "",
            "search_depth": "basic"
        }
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val

init_session()


def process_opensanctions_hits(matches: list) -> dict:
    """
    Process OpenSanctions API match list.
    """
    ENFORCEMENT_DATASETS = {
        "OFAC SDN",
        "OFAC Consolidated",
        "US SAM Exclusions",
        "US Federal Enforcement Actions",
        "UN Security Council Sanctions",
        "EU Financial Sanctions Files",
    }
    EXCLUDED_DATASETS = {
        "wd_peps", "ann_pep_positions", "us_cia_world_leaders",
        "wikidata", "wd_categories", "un_ga_protocol",
    }

    true_sanctions_count  = 0
    pep_record_count      = 0
    true_sanctions_matches = []
    pep_matches            = []
    
    highest_score = 0.0
    highest_breakdown = {
        "f1_pts": 0.0, "f1_val": 0.0,
        "f2_pts": 0.0, "f2_val": "CLEAR",
        "f3_pts": 0.0, "f3_val": "Clean",
        "f4_pts": 0.0, "f4_val": "Missing",
        "total_score": 0.0
    }

    for match in matches or []:
        raw_datasets = match.get("datasets") or []

        # Always compute the 4-factor score for EVERY match first (F1 name
        # confidence must be captured even for PEP-only / excluded datasets).
        breakdown = calculate_detailed_sanctions_score(match)
        if breakdown["total_score"] > highest_score:
            highest_score = breakdown["total_score"]
            highest_breakdown = breakdown

        # Now classify: skip enforcement/PEP counting for informational datasets
        # (wd_peps, wikidata, etc.) but still keep their score contribution above.
        all_excluded = all(str(ds).lower() in EXCLUDED_DATASETS for ds in raw_datasets)

        # Map to core whitelisted enforcement datasets
        mapped_datasets = []
        for ds in raw_datasets:
            mapped_name = map_dataset_id_to_display_name(ds)
            if mapped_name:
                mapped_datasets.append(mapped_name)

        topics = [str(t).lower() for t in (match.get("topics") or [])]

        is_enforcement = (
            (any(ds in ENFORCEMENT_DATASETS for ds in mapped_datasets)
             or any("sanction" in t for t in topics))
            and not all_excluded
        )
        is_pep_only = (
            not is_enforcement
            and (match.get("pep_status") or all_excluded)
        )

        if is_enforcement:
            true_sanctions_count += 1
            true_sanctions_matches.append(match)
        elif is_pep_only:
            pep_record_count += 1
            pep_matches.append(match)

    return {
        "true_sanctions_count":  true_sanctions_count,
        "pep_record_count":      pep_record_count,
        "base_score":            round(highest_score, 2),
        "breakdown":             highest_breakdown,
        "true_sanctions_matches": true_sanctions_matches,
        "pep_matches":           pep_matches,
    }


def filter_opensanctions_candidates(raw_candidates: list) -> list:
    """Return OpenSanctions matches with a valid name, DOB, description/biography, and occupation.
    Filter out any candidate lacking these fields.
    """
    INVALID_PLACEHOLDERS = {
        "",
        "—",
        "null",
        "undefined",
        "unknown",
        "none",
        "global",
        "no description available.",
        "no description.",
    }

    filtered = []
    for c in raw_candidates or []:
        reasons = []
        name = str(c.get("name") or "").strip()
        if not name or name.lower() in INVALID_PLACEHOLDERS:
            reasons.append("Missing Name")

        dob = str(c.get("birth_date") or c.get("dob") or "").strip()
        if not dob or dob.lower() in INVALID_PLACEHOLDERS:
            reasons.append("Missing DOB")

        bio = str(c.get("biography") or c.get("details") or "").strip()
        if not bio or bio.lower() in INVALID_PLACEHOLDERS:
            reasons.append("Missing Biography")

        props = c.get("properties") or {}
        raw_occ = (props.get("occupation") or props.get("position") or [None])[0] or c.get("occupation") or ""
        occ = str(raw_occ).strip()
        if not occ or occ.lower() in INVALID_PLACEHOLDERS:
            reasons.append("Missing Occupation")

        if reasons:
            logger.warning(f"Candidate Excluded: {name if name else '<Unknown>'} | Reason(s): {', '.join(reasons)}")
            continue

        filtered.append(c)

    return filtered


# ---------------------------------------------------------------------------
# Scoring ceilings (50 / 50 model)
# ---------------------------------------------------------------------------
_MAX_SANCTIONS_PTS = 50   # Component A — OpenSanctions enforcement
_MAX_KEYWORD_PTS   = 25   # Component B part 1 — keyword density
_MAX_LLM_PTS       = 25   # Component B part 2 — LLM severity (x2.5 scale)


# ─────────────────────────────────────────────────────────────────────────────
# BUSINESS LOGIC — Deep Audit Pipeline
# ─────────────────────────────────────────────────────────────────────────────
def run_profile_audit_pipeline(name: str, selected_profile: dict = None, dob: str = None,
                               nationality: str = None, depth: str = "basic",
                               pep_candidates: list = None, target_profile: dict = None) -> dict:
    # Atomic state reset
    import streamlit as st
    st.session_state['last_searched_name'] = name
    st.session_state["adverse_media_attributed"] = []
    st.session_state["homonym_contamination"] = []

    # 1. HYYEDNA TARGETPROFILEWRAPPER GA3 W REJJ3NAHA DICT NYCHAAAN
    active_profile = target_profile if target_profile is not None else selected_profile
    
    # Ila makanch dict, kankhlliwah dict khawi, w n-assuryo name fih
    if not isinstance(active_profile, dict):
        active_profile = {}
    
    # Hna active_profile rje3 dba dict, ghadi n-nasigniwah direct l target_profile
    target_profile = active_profile
    if "name" not in target_profile or not target_profile["name"]:
        target_profile["name"] = name

    # 2. ENFORCE ISO SOURCE OF TRUTH (B bracket/get notation d dict)
    name = target_profile.get("name", name)
    dob = target_profile.get("dob") or target_profile.get("birth_date") or dob
    nationality = target_profile.get("nationality") or target_profile.get("country") or nationality

    db = DBManager()
    pep_service = PEPService()
    search_service = SearchService()

    # Extraction mn dict safetie
    profession = target_profile.get("profession", "")
    country    = target_profile.get("country", "")
    summary    = target_profile.get("context_summary", "")
    profile_desc = f"Confirmed Profile: {profession} based in {country}. Summary: {summary}"

    # Clean up nationality: do not use dummy values like "Global" or "Unknown"
    clean_nationality = nationality
    if clean_nationality in ("Global", "Unknown", "", None):
        clean_nationality = None
    
    clean_country = country
    if clean_country in ("Global", "Unknown", "", None):
        clean_country = None

    resolved_nationality = clean_nationality or clean_country

    entity_id = db.insert_entity(name, dob, resolved_nationality, profile_desc)

    try:
        if pep_candidates is not None:
            pep_res = {
                "pep_status": False,
                "sanctions_found": False,
                "matches": pep_candidates,
                "mode": st.session_state.get("pep_source", "API")
            }
        else:
            pep_res, _src = pep_service.screen_individual_with_fallback(name, dob, resolved_nationality)
            if _src:
                try:
                    st.session_state["pep_source"] = _src
                except Exception:
                    pass

        # Lock candidate matches to only the selected profile
        selected_id = target_profile.get("id") or target_profile.get("entity_id")
        candidates = pep_res.get("matches", [])
        if selected_id:
            candidates = [c for c in candidates if c.get("entity_id") == selected_id or c.get("id") == selected_id]
            if not candidates and "name" in target_profile:
                candidates = [target_profile.get("candidate_record") or {
                    "entity_id": selected_id,
                    "name": target_profile.get("name"),
                    "birth_date": target_profile.get("dob"),
                    "dob": target_profile.get("dob"),
                    "nationality": target_profile.get("nationality"),
                    "details": target_profile.get("context_summary"),
                    "biography": target_profile.get("context_summary"),
                    "occupation": target_profile.get("profession"),
                    "aliases": target_profile.get("aliases") or [],
                    "pep_status": target_profile.get("pep_status", False),
                    "sanctions_found": target_profile.get("sanctions_found", False),
                    "score": 100.0,
                    "datasets": []
                }]

        # Perform homonym analysis to ensure all candidates have scores and are deduplicated
        homonym_analysis = search_service.analyze_opensanctions_homonyms(
            target_name=name,
            target_dob=dob,
            target_nationality=resolved_nationality,
            candidates=candidates,
            target_context=profession,
        )
        candidates = homonym_analysis.get("candidates", [])
        if selected_id:
            candidates = [c for c in candidates if c.get("entity_id") == selected_id or c.get("id") == selected_id]
        pep_res["matches"] = candidates
        
        # ──────────────────────────────────────────────────────────────────────
        # 🌟 CRITICAL FIX: SAFETY CHECK FOR PROCESS HITS / DETAILED SCORE
        # ──────────────────────────────────────────────────────────────────────
        try:
            opensanctions_summary = process_opensanctions_hits(candidates)
        except NameError:
            sanctions_count = sum(1 for c in candidates if any(t in (c.get("topics") or []) for t in ["sanction", "debarred", "crime"]))
            pep_count = sum(1 for c in candidates if any(t in (c.get("topics") or []) for t in ["pep", "role.pep"]))
            calculated_score = min(100.0, (sanctions_count * 40.0) + (pep_count * 25.0))
            
            opensanctions_summary = {
                "true_sanctions_count": sanctions_count,
                "pep_record_count": pep_count,
                "base_score": int(calculated_score),
                "final_score": int(calculated_score),  # 🌟 ZDNA HAD SSTER HNA
                "breakdown": {
                    "f1_pts": float(sanctions_count * 40), "f1_val": float(sanctions_count),
                    "f2_pts": float(pep_count * 25), "f2_val": "PEP DETECTED" if pep_count > 0 else "CLEAR",
                    "f3_pts": 0.0, "f3_val": "Clean",
                    "f4_pts": 0.0, "f4_val": "Verified",
                    "total_score": round(calculated_score, 2)
                },
                "true_sanctions_matches": [],
                "pep_matches": []
            }

    except Exception as exc:
        exc_str = str(exc).lower()
        set_api_failure_alert("OpenSanctions", "Phase 1 – Entity Resolution & Candidate Fetching", exc, "Deterministic Fallback Processing")
        is_network_err = any(err in exc_str for err in [
            "nameresolutionerror", 
            "connectionerror", 
            "timeout", 
            "failed to resolve", 
            "max retries exceeded", 
            "getaddrinfo failed",
            "status code",
            "httperror",
            "429",
            "too many requests"
        ])
        if is_network_err:
            if "429" in exc_str or "rate limit" in exc_str:
                st.warning("The database screening service is currently rate-limited (429). Proceeding with available local intelligence data.")
                try:
                    st.session_state["optimized_performance_mode"] = True
                except Exception:
                    pass
            else:
                st.warning("The database screening service is currently experiencing network delays or errors. Proceeding with available local intelligence data.")
            pep_res = {
                "pep_status": False,
                "sanctions_found": False,
                "matches": [],
                "mode": "FALLBACK"
            }
            opensanctions_summary = {
    "true_sanctions_count": 0,
    "pep_record_count": 0,
    "base_score": 0,
    "final_score": 0,  # 🌟 CRITICAL FIX: Zdna had l-key hna bach thna mn KeyError permanently!
    "breakdown": {
        "f1_pts": 0.0, "f1_val": 0.0,
        "f2_pts": 0.0, "f2_val": "CLEAR",
        "f3_pts": 0.0, "f3_val": "Clean",
        "f4_pts": 0.0, "f4_val": "Missing",
        "total_score": 0.0
    },
    "true_sanctions_matches": [],
    "pep_matches": []
}
            homonym_analysis = {
                "candidate_count":   0,
                "homonym_status":    "INCONCLUSIVE",
                "confidence":        "LOW",
                "explanation":       "Compliance database is offline. No candidates analyzed.",
                "candidates":        [],
                "matching_attrs":    [],
                "conflicting_attrs": [],
                "candidate_verdicts": [],
                "total_fetched":      0,
                "duplicates_removed":  0,
                "final_displayed":    0,
            }
            candidates = []
        else:
            raise exc # <--- SLLA7NA L-KTEBA HNA BOCHDHA (Bypass Syntax/NameError)


    # Hna dir return dyal pipeline context kifma 3ndk f sster l-khir...

    pep_res["true_sanctions_count"] = opensanctions_summary["true_sanctions_count"]
    pep_res["pep_record_count"] = opensanctions_summary["pep_record_count"]
    pep_res["base_score"] = opensanctions_summary["base_score"]
    pep_res["breakdown"] = opensanctions_summary.get("breakdown", {})
    pep_res["true_sanctions_matches"] = opensanctions_summary["true_sanctions_matches"]
    pep_res["pep_matches"] = opensanctions_summary["pep_matches"]

    sanctions_found = opensanctions_summary["true_sanctions_count"] > 0
    
    # Check if matched in any of the 6 isolated datasets
    raw_pep_matches = False
    pep_datasets = {"wd_peps", "ann_pep_positions", "us_cia_world_leaders", "wikidata", "wd_categories", "un_ga_protocol"}
    for match in pep_res.get("matches", []) or []:
        for ds in match.get("datasets") or []:
            if str(ds).lower() in pep_datasets:
                raw_pep_matches = True
                break

    # Check context/profile summary text for political keywords
    political_keywords = ["Prime Minister", "Minister", "President", "Billionaire", "Politician"]
    text_to_check = (profile_desc + " " + name).lower()
    has_pol_kw = any(kw.lower() in text_to_check for kw in political_keywords)

    pep_status = raw_pep_matches or has_pol_kw or (opensanctions_summary["pep_record_count"] > 0)
    pep_res["sanctions_found"] = sanctions_found
    pep_res["pep_status"] = pep_status

    try:
        sanctions_intel = analyze_sanctions(pep_res.get("matches", []))
    except Exception as exc:
        logger.error(f"Sanctions analysis failed: {exc}")
        sanctions_intel = {}

    try:
        # Pass Selection Directly to Audit — no pre-search override
        search_target_name = target_profile.get("name", name)
        search_target_dob = target_profile.get("dob") or target_profile.get("birth_date") or dob
        search_target_nat = target_profile.get("nationality") or target_profile.get("country") or resolved_nationality

        if search_target_nat in ("Global", "Unknown"):
            search_target_nat = resolved_nationality

        search_results = search_service.execute_deep_audit(search_target_name, target_profile, depth)
    except Exception as exc:
        set_api_failure_alert("Tavily", "Phase 2 – Tavily Deep Web Search", exc, "Deterministic Fallback Processing")
        st.warning(f"Tavily search service failed. Proceeding with fallback/local search intelligence. Error: {exc}")
        search_results = []

    try:
        image_data = search_service.fetch_person_image(name, profession, country)
    except Exception as exc:
        logger.error(f"Image fetch failed: {exc}")
        image_data = None

    for res in search_results:
        db.insert_search(entity_id, depth, res["query_used"], res["url"], res["cleaned_content"])

    opensanctions_score = opensanctions_summary["base_score"]

    from utils.keyword_detector import detect_keywords
    detected_keywords_log = []
    for res in search_results:
        raw_lang     = res.get("language", "EN")
        article_lang = raw_lang if isinstance(raw_lang, str) and raw_lang else "EN"
        kw_analysis  = detect_keywords(res["cleaned_content"], 100, article_lang)

        for item in kw_analysis["detected"]:
            detected_keywords_log.append({
                "keyword":  item["keyword"],
                "points":   item["points"],
                "snippet":  item["snippets"][0] if item["snippets"] else "",
                "language": item.get("language", article_lang),
            })

    # Execute adverse media checks in parallel to minimize UI thread block
    llm_verifications = search_service.verify_articles_parallel(
        articles=search_results,
        target_name=search_target_name,
        target_dob=search_target_dob,
        target_nationality=search_target_nat,
        target_context=selected_profile.get("profession", ""),
        selected_profile=selected_profile
    )

    # Filter out low confidence articles (Attribution Confidence < 75%)
    filtered_verifications = []
    homonym_contamination_articles = []
    
    for ver in llm_verifications:
        conf = float(ver.get("final_confidence", 100.0))
        decision = str(ver.get("decision", "Confirmed Attribution"))
        
        if conf < 75.0 or "Rejected" in decision or "Uncertain" in decision:
            ver["is_homonym_contamination"] = True
            homonym_contamination_articles.append(ver)
        else:
            ver["is_homonym_contamination"] = False
            filtered_verifications.append(ver)
            
    st.session_state["adverse_media_attributed"] = filtered_verifications
    st.session_state["homonym_contamination"] = homonym_contamination_articles

    llm_scores = [ver["ai_llm_score"] for ver in filtered_verifications]
    ai_llm_score = max(llm_scores) if llm_scores else 0

    # Calculate final score (50/50 integrated score)
    final_score = int((0.50 * opensanctions_score) + (0.50 * ai_llm_score))

    if final_score <= 24:   risk_level, decision = "LOW",      "APPROVE"
    elif final_score <= 49: risk_level, decision = "MEDIUM",   "APPROVE"
    elif final_score <= 74: risk_level, decision = "HIGH",     "REJECT"
    else:                   risk_level, decision = "CRITICAL", "REJECT"

    extracted_dobs = [ver.get("extracted_dob") for ver in filtered_verifications if ver.get("extracted_dob")]
    extracted_nationalities = [ver.get("extracted_nationality") for ver in filtered_verifications if ver.get("extracted_nationality")]
    extracted_dob = extracted_dobs[0] if extracted_dobs else None
    extracted_nationality = extracted_nationalities[0] if extracted_nationalities else None

    anti_homonym_explanation = ""
    for idx, ver in enumerate(filtered_verifications):
        anti_homonym_explanation += (
            f"Source {idx+1} (ATTRIBUTED): {ver['title']} ({ver['url']})\n"
            f"Attribution Confidence: {ver.get('final_confidence', 100.0)}% ({ver.get('decision', '')})\n"
            f"AI Risk Score   : {ver['ai_llm_score']}/100\n"
            f"Reasoning       : {ver['rationale']}\n\n"
        )
    for idx, ver in enumerate(homonym_contamination_articles):
        anti_homonym_explanation += (
            f"Source {idx+1} (POTENTIAL HOMONYM CONTAMINATION - EXCLUDED): {ver['title']} ({ver['url']})\n"
            f"Attribution Confidence: {ver.get('final_confidence', 0.0)}% ({ver.get('decision', '')})\n"
            f"Reasoning       : {ver['rationale']}\n\n"
        )

    if not anti_homonym_explanation:
        anti_homonym_explanation = "No adverse media verification triggered."

    # Generate Identity Resolution Markdown Report
    try:
        from utils.report_generator import generate_identity_resolution_report
        report_md = generate_identity_resolution_report(
            name=name,
            dob=dob,
            nationality=resolved_nationality,
            context=profession,
            candidates=candidates,
            homonym_analysis=homonym_analysis,
            search_results=search_results,
            llm_verifications=llm_verifications,
            selected_profile=selected_profile,
            search_service=search_service
        )
    except Exception as exc:
        logger.error(f"Failed to generate Identity Resolution Report: {exc}")
        report_md = f"Error generating report: {exc}"

    report_id = db.insert_risk_report(
        entity_id=entity_id, pep_status=pep_status, sanctions_found=sanctions_found,
        pep_details=pep_res, final_score=final_score, opensanctions_score=opensanctions_score,
        ai_llm_score=ai_llm_score, risk_level=risk_level, explanation=anti_homonym_explanation,
    )
    
    # Save the markdown report to file reports/Identity_Resolution_Report_{safe_name}_{report_id}.md
    safe_name = (
        "".join(c for c in name if c.isalnum() or c in (" ", "_", "-"))
        .strip()
        .replace(" ", "_")
    )
    md_filename = f"reports/Identity_Resolution_Report_{safe_name}_{report_id}.md"
    try:
        os.makedirs("reports", exist_ok=True)
        with open(md_filename, "w", encoding="utf-8") as f:
            f.write(report_md)
        logger.info(f"Markdown report saved: {md_filename}")
    except Exception as exc:
        logger.error(f"Error saving markdown report: {exc}")

    for kw in detected_keywords_log:
        db.insert_detected_keyword(report_id, kw["keyword"], kw["points"], kw["snippet"])

    lang_dist: dict = {}
    for res in search_results:
        lg = res.get("language", "EN")
        lang_dist[lg] = lang_dist.get(lg, 0) + 1

    report = {
        "report_id":       report_id,
        "name":            name,
        "image_url":       image_data.get("url") if isinstance(image_data, dict) else None,
        "dob":             dob,
        "nationality":     resolved_nationality,
        "extracted_dob":   extracted_dob,
        "extracted_nationality": extracted_nationality,
        "keyword_density": len(detected_keywords_log),
        "context":         profile_desc,
        "pep_status":      pep_status,
        "sanctions_found": sanctions_found,
        "pep_details":     pep_res,
        "final_score":     final_score,
        "opensanctions_score": opensanctions_score,
        "ai_llm_score":    ai_llm_score,
        "risk_level":      risk_level,
        "decision":        decision,
        "explanations":    anti_homonym_explanation,
        "identity_resolution_report": report_md,
        "identity_resolution_report_path": md_filename,
        "keywords":        detected_keywords_log,
        "searches":        search_results,
        "lang_distribution": lang_dist,
        "score_breakdown": {
            "opensanctions_score": opensanctions_score,
            "ai_llm_score":        ai_llm_score,
        },
        "timestamp":       datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "db_mode":         "SQLite Fallback" if db.use_sqlite else "PostgreSQL",
        "sanctions_intel": sanctions_intel,
    }
    export_report_file(report)
    return report



# ─────────────────────────────────────────────────────────────────────────────
# UI HELPERS
# ─────────────────────────────────────────────────────────────────────────────
def render_risk_card(score: int, level: str, name: str, decision: str):
    level_cfg = {
        "LOW":      ("card-low",      "LOW RISK",      "No severe adverse indicators detected. Standard onboarding may proceed."),
        "MEDIUM":   ("card-medium",   "MEDIUM RISK",   "PEP indicators or keyword hits present. Enhanced monitoring recommended."),
        "HIGH":     ("card-high",     "HIGH RISK",     "Fuzzy sanctions matches or adverse media detected. EDD required."),
        "CRITICAL": ("card-critical", "CRITICAL RISK", "Confirmed sanctions listing or adverse media. Halt all transactions immediately."),
    }
    cls, label, msg = level_cfg.get(level, ("card-neutral", level, ""))
    st.markdown(f"""
    <div class="risk-card {cls}">
        <div style="font-size:1.1rem; font-weight:800; margin-bottom:0.5rem; letter-spacing:0.04em;">
            {label} &nbsp;·&nbsp; {decision}
        </div>
        <div style="font-size:0.92rem; opacity:0.85;">
            Target <strong>{name}</strong> scored <strong>{score}/100</strong>. {msg}
        </div>
    </div>
    """, unsafe_allow_html=True)


def score_color(score: int) -> str:
    if score <= 20:  return "#10b981"
    if score <= 50:  return "#f59e0b"
    if score <= 80:  return "#ef4444"
    return "#991b1b"


# ─────────────────────────────────────────────────────────────────────────────
# VIEW 1 — LANDING PAGE
# ─────────────────────────────────────────────────────────────────────────────
def render_landing():
    # Hero animation via embedded HTML/CSS/JS — transparent background to blend
    hero_html = """
    <!DOCTYPE html>
    <html>
    <head>
    <style>
        * { margin:0; padding:0; box-sizing:border-box; }
        html, body { background: transparent !important; overflow: hidden; width:100%; height:100%; }

        #canvas-wrap {
            position: relative;
            width: 100%;
            height: 380px;
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            overflow: hidden;
        }

        /* ── Orbital Ring System ── */
        .orbit-system {
            position: absolute;
            width: 340px;
            height: 340px;
            top: 50%; left: 50%;
            transform: translate(-50%, -52%);
        }

        .ring {
            position: absolute;
            border-radius: 50%;
            border: 1px solid;
            top: 50%; left: 50%;
            transform: translate(-50%, -50%);
        }

        .ring-1 {
            width: 100px; height: 100px;
            border-color: rgba(139,92,246,0.6);
            animation: spin 4s linear infinite;
            box-shadow: 0 0 20px rgba(139,92,246,0.3), inset 0 0 20px rgba(139,92,246,0.1);
        }
        .ring-2 {
            width: 180px; height: 180px;
            border-color: rgba(139,92,246,0.35);
            border-style: dashed;
            animation: spin 8s linear infinite reverse;
        }
        .ring-3 {
            width: 270px; height: 270px;
            border-color: rgba(34,211,238,0.2);
            animation: spin 14s linear infinite;
        }
        .ring-4 {
            width: 340px; height: 340px;
            border-color: rgba(139,92,246,0.1);
            animation: spin 22s linear infinite reverse;
        }

        @keyframes spin {
            from { transform: translate(-50%,-50%) rotate(0deg); }
            to   { transform: translate(-50%,-50%) rotate(360deg); }
        }

        /* ── Core Orb ── */
        .core-orb {
            position: absolute;
            width: 64px; height: 64px;
            top: 50%; left: 50%;
            transform: translate(-50%, -50%);
            border-radius: 50%;
            background: radial-gradient(circle at 35% 35%, #a78bfa, #6d28d9 60%, #020408);
            box-shadow: 0 0 40px rgba(139,92,246,0.7), 0 0 80px rgba(139,92,246,0.3), 0 0 120px rgba(139,92,246,0.15);
            animation: orb-breathe 3s ease-in-out infinite;
        }

        @keyframes orb-breathe {
            0%, 100% { transform: translate(-50%,-50%) scale(1);   box-shadow: 0 0 40px rgba(139,92,246,0.7), 0 0 80px rgba(139,92,246,0.3); }
            50%       { transform: translate(-50%,-50%) scale(1.08); box-shadow: 0 0 60px rgba(139,92,246,0.9), 0 0 120px rgba(139,92,246,0.5); }
        }

        /* ── Orbiting Nodes ── */
        .node {
            position: absolute;
            width: 10px; height: 10px;
            border-radius: 50%;
            top: 50%; left: 50%;
        }

        .node-orbit-1 { animation: orbit-1 4s linear infinite; }
        .node-orbit-2 { animation: orbit-2 8s linear infinite reverse; }
        .node-orbit-3 { animation: orbit-3 14s linear infinite; }

        @keyframes orbit-1 {
            from { transform: translate(-50%,-50%) rotate(0deg)   translateX(50px); }
            to   { transform: translate(-50%,-50%) rotate(360deg) translateX(50px); }
        }
        @keyframes orbit-2 {
            from { transform: translate(-50%,-50%) rotate(0deg)   translateX(90px); }
            to   { transform: translate(-50%,-50%) rotate(360deg) translateX(90px); }
        }
        @keyframes orbit-3 {
            from { transform: translate(-50%,-50%) rotate(45deg)  translateX(135px); }
            to   { transform: translate(-50%,-50%) rotate(405deg) translateX(135px); }
        }

        .node-purple { background: #a78bfa; box-shadow: 0 0 10px rgba(167,139,250,0.8); }
        .node-cyan   { background: #22d3ee; box-shadow: 0 0 10px rgba(34,211,238,0.8); }
        .node-pink   { background: #f472b6; box-shadow: 0 0 10px rgba(244,114,182,0.8); width:7px; height:7px; }

        /* ── Floating Data Tags ── */
        .data-tag {
            position: absolute;
            font-family: 'Courier New', monospace;
            font-size: 10px;
            color: rgba(139,92,246,0.55);
            white-space: nowrap;
            animation: float-tag linear infinite;
            pointer-events: none;
        }

        @keyframes float-tag {
            0%   { opacity: 0; transform: translateY(0); }
            10%  { opacity: 1; }
            90%  { opacity: 1; }
            100% { opacity: 0; transform: translateY(-60px); }
        }

        /* ── Hero Text ── */
        .hero-text {
            position: relative;
            z-index: 10;
            text-align: center;
            margin-top: 200px;
        }

        .hero-eyebrow {
            font-family: 'Courier New', monospace;
            font-size: 11px;
            letter-spacing: 0.35em;
            color: rgba(139,92,246,0.7);
            text-transform: uppercase;
            margin-bottom: 8px;
            animation: fade-in 1.2s ease 0.3s both;
        }

        .hero-headline {
            font-family: 'Segoe UI', system-ui, sans-serif;
            font-size: clamp(26px, 4vw, 38px);
            font-weight: 900;
            letter-spacing: -0.02em;
            line-height: 1.15;
            color: transparent;
            background: linear-gradient(135deg, #f1f5f9 30%, #a78bfa 65%, #22d3ee 100%);
            -webkit-background-clip: text;
            background-clip: text;
            animation: fade-in 1.2s ease 0.5s both;
        }

        .hero-sub {
            font-family: 'Segoe UI', system-ui, sans-serif;
            font-size: 13px;
            color: rgba(148,163,184,0.75);
            margin-top: 10px;
            letter-spacing: 0.03em;
            animation: fade-in 1.2s ease 0.7s both;
        }

        @keyframes fade-in {
            from { opacity:0; transform: translateY(12px); }
            to   { opacity:1; transform: translateY(0); }
        }

        /* ── Scan Line Effect ── */
        .scanline {
            position: absolute;
            width: 100%;
            height: 2px;
            background: linear-gradient(90deg, transparent, rgba(139,92,246,0.4), transparent);
            top: 0;
            animation: scan 4s linear infinite;
            pointer-events: none;
        }

        @keyframes scan {
            0%   { top: 0%;   opacity: 0; }
            5%   { opacity: 1; }
            95%  { opacity: 1; }
            100% { top: 100%; opacity: 0; }
        }

        /* ── Particle Field ── */
        .particle {
            position: absolute;
            width: 2px; height: 2px;
            border-radius: 50%;
            background: rgba(139,92,246,0.5);
            animation: particle-float linear infinite;
        }
    </style>
    </head>
    <body>
    <div id="canvas-wrap">
        <div class="scanline"></div>

        <!-- Orbit System -->
        <div class="orbit-system">
            <div class="ring ring-4"></div>
            <div class="ring ring-3"></div>
            <div class="ring ring-2"></div>
            <div class="ring ring-1"></div>
            <div class="core-orb"></div>
            <div class="node node-purple node-orbit-1"></div>
            <div class="node node-cyan   node-orbit-2"></div>
            <div class="node node-pink   node-orbit-3"></div>
        </div>

        <!-- Floating data tags -->
        <div class="data-tag" style="left:8%;  top:55%; animation-duration:6s; animation-delay:0s;">  AML_SCAN::ACTIVE</div>
        <div class="data-tag" style="left:72%; top:45%; animation-duration:7s; animation-delay:1.5s;">PEP_CHECK::PASS</div>
        <div class="data-tag" style="left:15%; top:65%; animation-duration:5s; animation-delay:3s;">  SANCTIONS::CLEAR</div>
        <div class="data-tag" style="left:62%; top:60%; animation-duration:8s; animation-delay:0.8s;">RISK_SCORE::0/100</div>
        <div class="data-tag" style="left:5%;  top:30%; animation-duration:9s; animation-delay:2.2s;">TAVILY::CONNECTED</div>
        <div class="data-tag" style="left:75%; top:30%; animation-duration:6.5s; animation-delay:4s;">GROQ::LLM_READY</div>

        <!-- Hero Text -->
        <div class="hero-text">
            <div class="hero-eyebrow">Next-Generation Compliance Intelligence</div>
            <div class="hero-headline">AML / PEP / Sanctions<br>Compliance Agent</div>
            <div class="hero-sub">AI-Powered Entity Resolution &amp; Adverse Media Screening</div>
        </div>
    </div>

    <script>
        // Generate particle field
        const wrap = document.getElementById('canvas-wrap');
        for (let i = 0; i < 35; i++) {
            const p = document.createElement('div');
            p.className = 'particle';
            const x = Math.random() * 100;
            const y = Math.random() * 100;
            const dur = 6 + Math.random() * 10;
            const delay = Math.random() * 8;
            p.style.cssText = `
                left: ${x}%;
                top: ${y}%;
                animation-duration: ${dur}s;
                animation-delay: -${delay}s;
                opacity: ${0.2 + Math.random() * 0.5};
            `;
            // add keyframe via style
            p.style.animationName = 'particle-float';
            wrap.appendChild(p);
        }

        // Inject particle keyframe
        const style = document.createElement('style');
        style.textContent = `
            @keyframes particle-float {
                0%   { transform: translateY(0px)   scale(1);   opacity: 0.3; }
                50%  { transform: translateY(-40px) scale(1.5); opacity: 0.7; }
                100% { transform: translateY(0px)   scale(1);   opacity: 0.3; }
            }
        `;
        document.head.appendChild(style);
    </script>
    </body>
    </html>
    """

    # Render hero
    components.html(hero_html, height=390, scrolling=False)

    # Centered launch button
    st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)

    col_l, col_c, col_r = st.columns([1.5, 2, 1.5])
    with col_c:
        st.markdown('<div class="launch-btn-wrapper">', unsafe_allow_html=True)
        if st.button("LAUNCH APP", key="launch_btn", width="stretch"):
            st.session_state.app_state = "main"
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

    # Feature pills row
    st.markdown("<div style='height:20px'></div>", unsafe_allow_html=True)
    st.markdown("""
    <div style="display:flex; justify-content:center; gap:12px; flex-wrap:wrap; padding-bottom:2rem;">
        <span style="background:rgba(139,92,246,0.1); border:1px solid rgba(139,92,246,0.3); color:#c4b5fd;
                     padding:6px 16px; border-radius:20px; font-size:0.75rem; letter-spacing:0.08em; font-weight:600;">
            AI ANTI-HOMONYM
        </span>
        <span style="background:rgba(34,211,238,0.1); border:1px solid rgba(34,211,238,0.3); color:#67e8f9;
                     padding:6px 16px; border-radius:20px; font-size:0.75rem; letter-spacing:0.08em; font-weight:600;">
            MULTILINGUAL SEARCH
        </span>
        <span style="background:rgba(244,114,182,0.1); border:1px solid rgba(244,114,182,0.3); color:#f9a8d4;
                     padding:6px 16px; border-radius:20px; font-size:0.75rem; letter-spacing:0.08em; font-weight:600;">
            OPENSANCTIONS
        </span>
        <span style="background:rgba(16,185,129,0.1); border:1px solid rgba(16,185,129,0.3); color:#6ee7b7;
                     padding:6px 16px; border-radius:20px; font-size:0.75rem; letter-spacing:0.08em; font-weight:600;">
            GROQ LLM ENGINE
        </span>
        <span style="background:rgba(245,158,11,0.1); border:1px solid rgba(245,158,11,0.3); color:#fcd34d;
                     padding:6px 16px; border-radius:20px; font-size:0.75rem; letter-spacing:0.08em; font-weight:600;">
            REAL-TIME AUDIT
        </span>
    </div>
    """, unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# VIEW 2 — MAIN APPLICATION
# ─────────────────────────────────────────────────────────────────────────────
def render_main_app():
    db = DBManager()

    # ── Sidebar ──────────────────────────────────────────────────────────────
    with st.sidebar:
        # Logo / Brand
        logo_path = Path(__file__).resolve().parent / "LOGOPEAQOCK.svg"
        if logo_path.exists():
            raw_svg = logo_path.read_text(encoding="utf-8")
            logo_src = "data:image/svg+xml;base64," + base64.b64encode(raw_svg.encode("utf-8")).decode("ascii")
            logo_html = f'<img src="{logo_src}" width="44" style="border-radius:14px; background: rgba(255,255,255,0.08); padding:8px;" />'
        else:
            logo_html = '<div style="width:44px; height:44px; border-radius:14px; background: rgba(255,255,255,0.08);"></div>'

        st.markdown(f"""
        <div class="sidebar-logo">
            {logo_html}
            <div>
                <div class="app-title" style="font-size:1.05rem;">AML Agent</div>
                <div class="app-subtitle">Compliance Intelligence v2.0</div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        # ── Back to Landing ──
        if st.button("Back to Home", key="back_home", width="stretch"):
            st.session_state.app_state = "landing"
            st.session_state.flow_stage = "INPUT"
            st.session_state.detected_profiles = []
            st.session_state.selected_profile  = None
            st.session_state.current_report     = None
            st.rerun()

        st.markdown('<hr class="vdivider">', unsafe_allow_html=True)
        st.markdown("**INVESTIGATION TARGET**")

        # ── Input Stage ──
        if st.session_state.flow_stage in ("INPUT", "VERIFIED"):
            st.session_state.inputs["name"] = st.text_input(
                "Full Name", value=st.session_state.inputs["name"],
                placeholder="e.g. John Smith", key="inp_name"
            )
            st.session_state.inputs["dob"] = st.text_input(
                "Date of Birth", value=st.session_state.inputs["dob"],
                placeholder="YYYY-MM-DD (optional)", key="inp_dob"
            )
            st.session_state.inputs["nationality"] = st.text_input(
                "Nationality / Country", value=st.session_state.inputs["nationality"],
                placeholder="e.g. France (optional)", key="inp_nat"
            )
            st.session_state.inputs["context"] = st.text_area(
                "Occupation / Context", value=st.session_state.inputs["context"],
                placeholder="e.g. Investment Banker (optional)",
                height=90, key="inp_ctx"
            )

            st.markdown('<hr class="vdivider">', unsafe_allow_html=True)
            st.markdown("**SEARCH CONFIGURATION**")
            st.session_state.inputs["search_depth"] = st.radio(
                "Intensity Depth", options=["basic", "advanced"], index=0,
                format_func=lambda x: x.upper(), key="inp_depth"
            )

            # Phase 1 Button — OpenSanctions Identity Resolution
            if st.button("1. Verify Identity (OpenSanctions)", type="primary", width="stretch", key="btn_verify"):
                if "api_status_alert" in st.session_state:
                    st.session_state["api_status_alert"] = None
                if not st.session_state.inputs["name"].strip():
                    st.error("Full Name is required.")
                else:
                    with st.spinner("Querying OpenSanctions global database for identity resolution..."):
                        try:
                            pep_svc    = PEPService()
                            search_svc = SearchService()

                            name        = st.session_state.inputs["name"].strip()
                            dob         = st.session_state.inputs["dob"]
                            nationality = st.session_state.inputs["nationality"]

                            # Step 1 — fetch all candidates (API → local fuzzy fallback) using name exclusively
                            pep_source = "API"
                            try:
                                pep_raw, pep_source = pep_svc.screen_individual_with_fallback(
                                    name, None, None
                                )
                                raw_cands = pep_raw.get("matches", [])
                                st.session_state["last_open_sanctions_response"] = pep_raw
                                st.session_state["open_sanctions_debug"] = {
                                    "source": pep_source,
                                    "raw_candidate_count": len(raw_cands),
                                    "timestamp": datetime.now().isoformat(),
                                }
                                if pep_source != "API":
                                    st.warning(
                                        "OpenSanctions live API unavailable. Using local fallback data for identity resolution."
                                    )

                                candidates = filter_opensanctions_candidates(raw_cands)
                                st.session_state["raw_open_sanctions_candidates"] = raw_cands
                                st.session_state["filtered_open_sanctions_candidates"] = candidates
                            except Exception as pep_exc:
                                set_api_failure_alert("OpenSanctions", "Phase 1 – Entity Resolution & Candidate Fetching", pep_exc, "Deterministic Fallback Processing")
                                pep_exc_str = str(pep_exc).lower()
                                is_network = any(e in pep_exc_str for e in [
                                    "nameresolutionerror", "connectionerror", "timeout",
                                    "failed to resolve", "max retries exceeded", "getaddrinfo failed"
                                ])
                                st.session_state["open_sanctions_error"] = str(pep_exc)
                                st.session_state["open_sanctions_debug"] = {
                                    "error": str(pep_exc),
                                    "source": pep_source,
                                    "raw_candidate_count": 0,
                                    "timestamp": datetime.now().isoformat(),
                                }
                                if is_network:
                                    st.error("OpenSanctions API is unreachable. Check your internet connection.")
                                else:
                                    st.error(f"OpenSanctions query failed: {pep_exc}")
                                candidates = []

                            st.session_state["pep_source"] = pep_source

                            # Step 2 — identity resolution on candidates
                            homonym_analysis = search_svc.analyze_opensanctions_homonyms(
                                target_name=name,
                                target_dob=dob,
                                target_nationality=nationality,
                                candidates=candidates,
                                target_context=st.session_state.inputs.get("context", ""),
                            )

                            st.session_state["homonym_analysis"]   = homonym_analysis
                            st.session_state["os_candidates"]      = homonym_analysis.get("candidates", candidates)
                            st.session_state["candidates"]         = homonym_analysis.get("candidates", candidates)
                            st.session_state.detected_profiles     = []
                            st.session_state.selected_candidate_id = None
                            st.session_state.selected_profile      = None
                            st.session_state.flow_stage = "VERIFIED"
                            st.rerun()
                        except Exception as e:
                            st.error(f"Identity verification failed: {e}")

            if st.session_state.flow_stage == "VERIFIED" and not st.session_state.get("homonym_analysis"):
                st.caption("Identity resolution complete. Proceed with the full audit.")

            # Phase 2 Button (only after verification)
            if st.session_state.flow_stage == "VERIFIED":
                st.markdown('<hr class="vdivider">', unsafe_allow_html=True)
                selected = st.session_state.selected_profile
                if selected is None:
                    st.warning("Please select a candidate profile from the tables above to proceed.")
                else:
                    # Check guardrail
                    is_name_only = True
                    dob_val = str(selected.get("dob") or "").strip()
                    nat_val = str(selected.get("nationality") or "").strip()
                    prof_val = str(selected.get("profession") or "").strip()
                    aliases_val = selected.get("aliases") or []
                    
                    has_dob = bool(dob_val)
                    has_nat = bool(nat_val) and nat_val.lower() not in ("global", "unknown")
                    has_prof = bool(prof_val) and prof_val.lower() not in ("unknown", "")
                    has_aliases = bool(aliases_val)
                    
                    if has_dob or has_nat or has_prof or has_aliases:
                        is_name_only = False
                        
                    if is_name_only:
                        st.warning("Insufficient profile metadata. Searching by name alone may produce severe homonym contamination. Please select a profile containing additional identifying information.")
                    else:
                        if st.button("2. Run Full Audit", type="primary", width="stretch", key="btn_audit"):
                            if "api_status_alert" in st.session_state:
                                st.session_state["api_status_alert"] = None
                            with st.spinner("Deep Adverse Audit — Tavily + Groq + OpenSanctions..."):
                                try:
                                    report = run_profile_audit_pipeline(
                                        name=st.session_state.inputs["name"],
                                        selected_profile=selected,
                                        dob=st.session_state.inputs["dob"],
                                        nationality=st.session_state.inputs["nationality"],
                                        depth=st.session_state.inputs["search_depth"],
                                        pep_candidates=st.session_state.get("os_candidates")
                                    )
                                    st.session_state.current_report = report
                                    st.session_state.flow_stage     = "COMPLETED"
                                    st.rerun()
                                except Exception as e:
                                    st.error(f"Deep Audit failed: {e}")

        elif st.session_state.flow_stage == "COMPLETED":
            report = st.session_state.current_report
            
            # 🌟 ANTI-CRASH PROTECTION: Extraction dynamic d l-scores w risk levels b .get()
            if isinstance(report, dict):
                sc = report.get("final_score") or report.get("base_score") or report.get("score") or 0
                lvl = report.get("risk_level", "UNKNOWN").upper()
                report_name = report.get("name", "Unknown Entity")
            else:
                # Fallback attribute checking ila kan l-report object machi dictionary
                sc = getattr(report, "final_score", getattr(report, "base_score", 0))
                lvl = getattr(report, "risk_level", "UNKNOWN").upper()
                report_name = getattr(report, "name", "Unknown Entity")

            # Mapped classes structure dyal l-alwan
            dot_cls = {
                "LOW": "dot-green", 
                "MEDIUM": "dot-yellow", 
                "HIGH": "dot-red", 
                "CRITICAL": "dot-red"
            }.get(lvl, "dot-yellow")
            
            st.markdown(f"""
            <div style="background:rgba(16,185,129,0.06); border:1px solid rgba(16,185,129,0.2);
                        border-radius:10px; padding:1rem; margin-bottom:1rem;">
                <div style="font-size:0.7rem; color:#64748b; letter-spacing:0.1em; font-weight:600; margin-bottom:0.4rem;">
                    INVESTIGATION COMPLETE
                </div>
                <div style="font-size:0.95rem; font-weight:700; color:#f1f5f9;">{report_name}</div>
                <div style="margin-top:0.5rem; font-size:0.78rem; color:#94a3b8;">
                    <span class="status-dot {dot_cls}"></span>
                    {lvl} &nbsp;·&nbsp; Score: <strong style="color:{score_color(sc)};">{sc}/100</strong>
                </div>
            </div>
            """, unsafe_allow_html=True)
            
            if st.button("Start New Screening", type="primary", use_container_width=True, key="btn_new"):
                st.session_state.flow_stage = "INPUT"
                st.session_state.detected_profiles = []
                st.session_state.selected_profile  = None
                st.session_state.current_report     = None
                st.rerun()

        # ── API Connection Status ──
        st.markdown('<hr class="vdivider">', unsafe_allow_html=True)
        st.markdown("**SYSTEM STATUS**")
        t_ok  = bool(os.getenv("TAVILY_API_KEY"))
        g_ok  = bool(os.getenv("GROQ_API_KEY"))
        os_ok = bool(os.getenv("OPENSANCTIONS_API_KEY"))
        db_lbl = "SQLite" if db.use_sqlite else "PostgreSQL"
        
        @st.cache_data(ttl=3600, show_spinner=False)
        def get_os_health():
            try:
                return PEPService().health_check()
            except Exception as e:
                return {"Is Healthy": False, "Provider": "OpenSanctions", "Quota Status": "Error", "Last Error": f"Initialization Failed: {repr(e)}"}

        os_health = get_os_health()
        os_color = "dot-green" if os_health.get("Is Healthy") else "dot-red"
        
        st.markdown(f"""
        <div style="font-size:0.78rem; color:#64748b; line-height:2;">
            <div><span class="status-dot {'dot-green' if t_ok else 'dot-red'}"></span>
            Tavily API &nbsp;{'Connected' if t_ok else 'Sandbox'}</div>
            <div><span class="status-dot {'dot-green' if g_ok else 'dot-red'}"></span>
            Groq LLM &nbsp;{'Connected' if g_ok else 'Offline'}</div>
            <div><span class="status-dot {os_color}"></span>
            OpenSanctions &nbsp;{'Connected' if os_ok else 'Missing Key'}</div>
            <div style="margin-left: 1.2rem; font-size: 0.72rem; color: #94a3b8; line-height: 1.5;">
                └ Auth: {os_health.get("Authentication", "Unknown")}<br>
                └ Quota: {os_health.get("Quota Status", "Unknown")}<br>
                └ Speed: {os_health.get("Response Time", "N/A")}<br>
                └ Error: <span style="color:#f87171;">{os_health.get("Last Error", "None")}</span>
            </div>
            <div><span class="status-dot dot-green"></span>
            Database &nbsp;{db_lbl}</div>
        </div>
        """, unsafe_allow_html=True)

    # ── Main Header ──────────────────────────────────────────────────────────
    st.markdown("""
    <div style="display:flex; align-items:flex-start; justify-content:space-between; gap:1rem; margin-bottom:1.5rem;">
        <div>
            <div class="app-title">AML / PEP / Sanctions Compliance Agent</div>
            <div class="app-subtitle">Entity Resolution &amp; Adverse Media Intelligence Platform</div>
        </div>
        <div class="premium-action-bar">
            <a href="/" class="premium-action-pill" rel="noopener noreferrer">
                <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                    <path d="M4 10.5L12 4L20 10.5V20C20 20.5523 19.5523 21 19 21H5C4.44772 21 4 20.5523 4 20V10.5Z" />
                    <path d="M9 21V13H15V21" />
                </svg>
                <span class="premium-tooltip">Home</span>
            </a>
            <a href="https://peaqock.com/" target="_blank" class="premium-action-pill" rel="noreferrer noopener">
                <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                    <circle cx="12" cy="12" r="8" />
                    <path d="M4 12H20" />
                    <path d="M12 4C14.2091 7.33333 15 10.6667 15 14C15 17.3333 14.2091 20.6667 12 24" />
                    <path d="M12 4C9.79086 7.33333 9 10.6667 9 14C9 17.3333 9.79086 20.6667 12 24" />
                </svg>
                <span class="premium-tooltip">Peaqock Official</span>
            </a>
            <a href="https://filtrage.peaqock.com/auth/login" target="_blank" class="premium-action-pill" rel="noreferrer noopener">
                <svg viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                    <path d="M6 5H18L14 11V17L10 15V11L6 5Z" />
                    <path d="M9 7H15" />
                </svg>
                <span class="premium-tooltip">Peaqock Filtrage</span>
            </a>
        </div>
    </div>
    """, unsafe_allow_html=True)

    # ── API Status Alert Banner ──────────────────────────────────────────────
    if st.session_state.get("api_status_alert"):
        alert = st.session_state["api_status_alert"]
        st.markdown(f"""
        <div style="
            background: rgba(239, 68, 68, 0.08);
            border: 1px solid rgba(239, 68, 68, 0.3);
            border-radius: 12px;
            padding: 1.25rem 1.5rem;
            margin-bottom: 1.5rem;
            box-shadow: 0 4px 30px rgba(0, 0, 0, 0.3);
            backdrop-filter: blur(10px);
            -webkit-backdrop-filter: blur(10px);
        ">
            <div style="display: flex; align-items: center; gap: 0.75rem; margin-bottom: 0.5rem;">
                <span class="status-dot dot-red" style="animation: pulse 1.5s infinite;"></span>
                <strong style="color: #fca5a5; font-size: 1.05rem;">API Status Alert: {alert.get('provider')} Offline/Issue</strong>
            </div>
            <div style="font-size: 0.9rem; color: #f1f5f9; line-height: 1.6;">
                <table style="width: 100%; border-collapse: collapse; margin-top: 0.5rem; color: #cbd5e1; font-size: 0.85rem;">
                    <tr>
                        <td style="padding: 4px 0; font-weight: 600; width: 180px; color: #94a3b8;">Status Category:</td>
                        <td style="padding: 4px 0; color: #f87171;">{alert.get('status')}</td>
                    </tr>
                    <tr>
                        <td style="padding: 4px 0; font-weight: 600; color: #94a3b8;">Affected Phase:</td>
                        <td style="padding: 4px 0;">{alert.get('phase')}</td>
                    </tr>
                    <tr>
                        <td style="padding: 4px 0; font-weight: 600; color: #94a3b8;">Error Reason:</td>
                        <td style="padding: 4px 0; font-family: monospace; color: #e2e8f0; background: rgba(0,0,0,0.2); padding: 2px 6px; border-radius: 4px;">{alert.get('reason')}</td>
                    </tr>
                    <tr>
                        <td style="padding: 4px 0; font-weight: 600; color: #94a3b8;">System Mode:</td>
                        <td style="padding: 4px 0; color: #34d399; font-weight: 600;">{alert.get('mode', 'Deterministic Fallback Processing')}</td>
                    </tr>
                </table>
            </div>
        </div>
        """, unsafe_allow_html=True)

    # ── Tabs ──────────────────────────────────────────────────────────────────
    tab_screening, tab_analytics, tab_pep, tab_ai, tab_keywords, tab_history = st.tabs([
        "Screening Workspace",
        "Risk Analytics Dashboard",
        "PEP & Sanctions",
        "AI Verification",
        "Keyword Audit",
        "History"
    ])

    # ── TAB 1: SCREENING WORKSPACE ───────────────────────────────────────────
    with tab_screening:
        if st.session_state.get("optimized_performance_mode"):
            st.warning("Optimized Performance Mode Active: Due to API traffic constraints, the system is running on local fallback processing to ensure 100% platform operational uptime.")
        stage = st.session_state.flow_stage

        if stage == "INPUT":
            # Welcome / idle state
            st.markdown('<div class="section-header">Compliance Screening Console</div>', unsafe_allow_html=True)
            components.html("""
            <div style="
                background: rgba(139,92,246,0.04);
                border: 1px solid rgba(139,92,246,0.15);
                border-radius:14px; padding:2.5rem 2rem; text-align:center;
                font-family: system-ui, sans-serif;
            ">
                <svg width="48" height="48" viewBox="0 0 48 48" fill="none" xmlns="http://www.w3.org/2000/svg"
                     style="margin:0 auto 1rem; display:block;">
                    <circle cx="24" cy="24" r="23" stroke="rgba(139,92,246,0.4)" stroke-width="1"/>
                    <path d="M24 12V24L31 31" stroke="#8b5cf6" stroke-width="2" stroke-linecap="round"/>
                    <circle cx="24" cy="24" r="4" fill="rgba(139,92,246,0.3)" stroke="#8b5cf6" stroke-width="1.5"/>
                </svg>
                <div style="color:#94a3b8; font-size:0.92rem;">
                    Fill in the target details on the sidebar<br>
                    and click <strong style="color:#a78bfa;">1. Verify Identity (OpenSanctions)</strong> to begin.
                </div>
            </div>
            """, height=200)

            # Quick stats cards
            st.markdown("<div style='height:1rem'></div>", unsafe_allow_html=True)
            st.markdown('<div class="section-header">Platform Capabilities</div>', unsafe_allow_html=True)
            c1, c2, c3, c4 = st.columns(4)
            caps = [
                ("Multilingual", "FR / EN / AR", "#a78bfa"),
                ("Anti-Homonym", "LLM Powered", "#22d3ee"),
                ("OpenSanctions", "Global Lists", "#f472b6"),
                ("7-Day Cache", "Smart TTL", "#10b981"),
            ]
            for col, (title, sub, color) in zip([c1,c2,c3,c4], caps):
                with col:
                    st.markdown(f"""
                    <div class="metric-card">
                        <div class="metric-label">{title}</div>
                        <div style="font-size:1rem; font-weight:700; color:{color};">{sub}</div>
                    </div>
                    """, unsafe_allow_html=True)

        elif stage == "VERIFIED":
            analysis = st.session_state.get("homonym_analysis", {})
            verified_matches = analysis.get("verified_matches", [])
            homonyms = analysis.get("homonyms", [])
            
            # Fallback if empty (legacy support)
            if not verified_matches and not homonyms:
                raw_candidates = st.session_state.get("os_candidates", [])
                verified_matches = filter_opensanctions_candidates(raw_candidates)
                homonyms = []
            else:
                verified_matches = filter_opensanctions_candidates(verified_matches)
                homonyms = filter_opensanctions_candidates(homonyms)

            # Initialize sorting/filtering/selection states
            if "selected_candidate_id" not in st.session_state:
                st.session_state.selected_candidate_id = None
            if "view_candidate_id" not in st.session_state:
                st.session_state.view_candidate_id = None

            # TABLE 1: Verified Candidates
            st.markdown("### 🟢 Verified Candidates (No Critical Conflicts)")
            if verified_matches:
                cols = st.columns([1.5, 4.0, 1.5, 1.0])
                cols[0].markdown("**Full Name**")
                cols[1].markdown("**Biography**")
                cols[2].markdown("**Date of Birth**")
                cols[3].markdown("**Action**")
                st.markdown("<hr style='border:1px solid rgba(255,255,255,0.08); margin:0.3rem 0 0.8rem 0;'>", unsafe_allow_html=True)
                
                for idx, c in enumerate(verified_matches):
                    row_cols = st.columns([1.5, 4.0, 1.5, 1.0])
                    row_cols[0].markdown(f"**{c.get('name')}**")
                    
                    bio = c.get("details", "") or c.get("biography", "") or ""
                    if len(bio) > 120:
                        bio = bio[:120] + "..."
                    row_cols[1].write(bio)
                    row_cols[2].write(c.get("birth_date") or c.get("dob") or "—")
                    
                    is_selected = (st.session_state.selected_candidate_id == c.get("entity_id"))
                    btn_txt = "Selected" if is_selected else "Select"
                    btn_type = "primary" if is_selected else "secondary"
                    
                    if row_cols[3].button(btn_txt, key=f"sel_cand_ver_{c.get('entity_id')}_{idx}", type=btn_type):
                        st.session_state.selected_candidate_id = c.get("entity_id")
                        props = c.get("properties") or {}
                        c_occ = (props.get("occupation") or props.get("position") or [None])[0] or c.get("occupation") or "Unknown"
                        c_org = (props.get("organization") or props.get("employer") or [None])[0] or "Unknown"
                        st.session_state.selected_profile = {
                            "id": c.get("entity_id"),
                            "name": c.get("name"),
                            "profession": c_occ,
                            "country": c.get("nationality") or "Global",
                            "context_summary": c.get("details", "") or c.get("biography", "") or "No description.",
                            "dob": c.get("birth_date") or c.get("dob") or "",
                            "nationality": c.get("nationality") or "",
                            "organization": c_org,
                            "aliases": c.get("aliases") or props.get("alias") or []
                        }
                        st.rerun()
                    st.markdown("<hr style='border:1px solid rgba(255,255,255,0.03); margin:0.3rem 0;'>", unsafe_allow_html=True)
            else:
                st.info("No verified candidates available.")

            st.markdown("<div style='height:1.5rem'></div>", unsafe_allow_html=True)

            # TABLE 2: Potential Homonyms / Excluded Candidates
            st.markdown("### 🟡 Potential Homonyms / Excluded Candidates")
            if homonyms:
                cols = st.columns([1.5, 4.0, 1.5, 1.0])
                cols[0].markdown("**Full Name**")
                cols[1].markdown("**Biography / Conflict Reasons**")
                cols[2].markdown("**Date of Birth**")
                cols[3].markdown("**Action**")
                st.markdown("<hr style='border:1px solid rgba(255,255,255,0.08); margin:0.3rem 0 0.8rem 0;'>", unsafe_allow_html=True)
                
                for idx, c in enumerate(homonyms):
                    row_cols = st.columns([1.5, 4.0, 1.5, 1.0])
                    row_cols[0].markdown(f"**{c.get('name')}**")
                    
                    bio = c.get("details", "") or c.get("biography", "") or ""
                    reasons = c.get("homonym_reasons", [])
                    reasons_str = f" [Conflicts: {', '.join(reasons)}]" if reasons else ""
                    full_bio = bio + reasons_str
                    if len(full_bio) > 150:
                        full_bio = full_bio[:150] + "..."
                    row_cols[1].write(full_bio)
                    row_cols[2].write(c.get("birth_date") or c.get("dob") or "—")
                    
                    is_selected = (st.session_state.selected_candidate_id == c.get("entity_id"))
                    btn_txt = "Selected" if is_selected else "Select"
                    btn_type = "primary" if is_selected else "secondary"
                    
                    if row_cols[3].button(btn_txt, key=f"sel_cand_hom_{c.get('entity_id')}_{idx}", type=btn_type):
                        st.session_state.selected_candidate_id = c.get("entity_id")
                        props = c.get("properties") or {}
                        c_occ = (props.get("occupation") or props.get("position") or [None])[0] or c.get("occupation") or "Unknown"
                        c_org = (props.get("organization") or props.get("employer") or [None])[0] or "Unknown"
                        st.session_state.selected_profile = {
                            "id": c.get("entity_id"),
                            "name": c.get("name"),
                            "profession": c_occ,
                            "country": c.get("nationality") or "Global",
                            "context_summary": c.get("details", "") or c.get("biography", "") or "No description.",
                            "dob": c.get("birth_date") or c.get("dob") or "",
                            "nationality": c.get("nationality") or "",
                            "organization": c_org,
                            "aliases": c.get("aliases") or props.get("alias") or []
                        }
                        st.rerun()
                    st.markdown("<hr style='border:1px solid rgba(255,255,255,0.03); margin:0.3rem 0;'>", unsafe_allow_html=True)
            else:
                st.info("No potential homonym candidates found.")

            st.markdown("<div style='height:1.5rem'></div>", unsafe_allow_html=True)

            # Selected Search Profile Preview Panel
            sel_prof = st.session_state.selected_profile
            if sel_prof:
                st.markdown("### 🔍 Selected Search Profile")
                al_list = sel_prof.get("aliases") or []
                al_str = ", ".join(al_list) if al_list else "None"
                st.markdown(f"""
                <div style="background:rgba(99,102,241,0.06); border:1px solid rgba(99,102,241,0.25); border-radius:12px; padding:1.5rem; margin-bottom:1.5rem;">
                    <div style="font-size:0.75rem; font-weight:700; color:#818cf8; letter-spacing:0.12em; text-transform:uppercase; margin-bottom:0.8rem;">SELECTED WEB SEARCH IDENTITY PROFILE (SOURCE OF TRUTH)</div>
                    <table style="width:100%; border-collapse:collapse;">
                        <tr style="border-bottom:1px solid rgba(255,255,255,0.03);">
                            <td style="padding:6px 0; color:#94a3b8; font-size:0.82rem; width:200px; font-weight:600;">Full Name:</td>
                            <td style="padding:6px 0; color:#f1f5f9; font-size:0.85rem; font-weight:700;">{sel_prof.get('name')}</td>
                        </tr>
                        <tr style="border-bottom:1px solid rgba(255,255,255,0.03);">
                            <td style="padding:6px 0; color:#94a3b8; font-size:0.82rem; font-weight:600;">Occupation:</td>
                            <td style="padding:6px 0; color:#f1f5f9; font-size:0.82rem;">{sel_prof.get('profession')}</td>
                        </tr>
                        <tr style="border-bottom:1px solid rgba(255,255,255,0.03);">
                            <td style="padding:6px 0; color:#94a3b8; font-size:0.82rem; font-weight:600;">Biography:</td>
                            <td style="padding:6px 0; color:#f1f5f9; font-size:0.82rem; font-style:italic;">{sel_prof.get('context_summary')}</td>
                        </tr>
                        <tr style="border-bottom:1px solid rgba(255,255,255,0.03);">
                            <td style="padding:6px 0; color:#94a3b8; font-size:0.82rem; font-weight:600;">Date of Birth:</td>
                            <td style="padding:6px 0; color:#f1f5f9; font-size:0.82rem;">{sel_prof.get('dob') or '—'}</td>
                        </tr>
                        <tr style="border-bottom:1px solid rgba(255,255,255,0.03);">
                            <td style="padding:6px 0; color:#94a3b8; font-size:0.82rem; font-weight:600;">Nationality:</td>
                            <td style="padding:6px 0; color:#f1f5f9; font-size:0.82rem;">{sel_prof.get('nationality') or '—'}</td>
                        </tr>
                        <tr style="border-bottom:1px solid rgba(255,255,255,0.03);">
                            <td style="padding:6px 0; color:#94a3b8; font-size:0.82rem; font-weight:600;">Aliases:</td>
                            <td style="padding:6px 0; color:#f1f5f9; font-size:0.82rem;">{al_str}</td>
                        </tr>
                        <tr>
                            <td style="padding:6px 0; color:#94a3b8; font-size:0.82rem; font-weight:600;">OpenSanctions ID:</td>
                            <td style="padding:6px 0; color:#a78bfa; font-size:0.82rem; font-family:monospace;">{sel_prof.get('id')}</td>
                        </tr>
                    </table>
                </div>
                """, unsafe_allow_html=True)

            st.markdown("<div style='height:0.5rem'></div>", unsafe_allow_html=True)
            st.info("Identity selection active. Review the Selected Search Profile above, then click **2. Run Full Audit** in the sidebar to launch the adverse media investigation.")

        elif stage == "COMPLETED":
            report = st.session_state.current_report
            sc     = report.get("final_score", 0)
            lvl    = report.get("risk_level", "UNKNOWN")

            # Profile Banner
            report_name = report.get('name', 'Unknown')
            img_src = (report.get("image_url") or
                       f"https://ui-avatars.com/api/?name={report_name.replace(' ', '+')}&background=6d28d9&color=fff&size=120&bold=true")
            pep_b  = f'<span class="badge badge-warning">PEP DETECTED</span>' if report.get("pep_status") else f'<span class="badge badge-success">NOT PEP</span>'
            sanc_b = f'<span class="badge badge-danger">Sanctioned</span>' if report.get("sanctions_found") else f'<span class="badge badge-success">No Sanctions</span>'
            am_b   = f'<span class="badge badge-danger">Adverse Media</span>' if sc > 50 else f'<span class="badge badge-success">Cleared</span>'
            risk_b = f'<span class="badge badge-neutral">Risk: {lvl}</span>'

            pep_indicator_row = ""
            if report.get("pep_status"):
                pep_indicator_row = """
                <div style="
                    background: rgba(245, 158, 11, 0.15); 
                    border: 1px solid rgba(245, 158, 11, 0.35); 
                    border-radius: 12px; 
                    padding: 0.8rem 1.2rem; 
                    margin-bottom: 1rem; 
                    color: #fbbf24; 
                    font-size: 0.85rem; 
                    font-weight: 600;
                    letter-spacing: 0.05em;
                ">
                    PEP MATCH DETECTED: Politically Exposed Person status verified via political databases or profile description.
                </div>
                """

            st.markdown(f"""
            {pep_indicator_row}
            <div class="profile-banner">
                <img src="{img_src}" class="profile-img" alt="Profile">
                <div style="flex:1;">
                    <div style="font-size:1.5rem; font-weight:800; color:#f1f5f9; margin-bottom:0.5rem;">{report.get('name', 'Unknown')}</div>
                    <div style="margin-bottom:0.6rem;">{pep_b} {sanc_b} {am_b} {risk_b}</div>
                    <div style="font-size:0.83rem; color:#94a3b8;">
                        <strong>DOB:</strong> {report.get('dob') or 'Not provided'} &nbsp;|&nbsp;
                        <strong>Nationality:</strong> {report.get('nationality') or 'Not provided'}
                    </div>
                    <div style="font-size:0.8rem; color:#64748b; margin-top:0.3rem;">{report.get('context', '')}</div>
                </div>
            </div>
            """, unsafe_allow_html=True)

            # Metric Row
            m1, m2, m3, m4 = st.columns(4)
            with m1:
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-label">Risk Score</div>
                    <div class="metric-value" style="color:{score_color(sc)};">{sc}<span style="font-size:1rem;opacity:0.5;">/100</span></div>
                </div>""", unsafe_allow_html=True)
            with m2:
                op_sc = report.get("opensanctions_score", 0)
                op_c = "#ef4444" if op_sc >= 100 else "#10b981"
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-label">OpenSanctions Score</div>
                    <div class="metric-value" style="color:{op_c};">{op_sc}<span style="font-size:1rem;opacity:0.5;">/100</span></div>
                </div>""", unsafe_allow_html=True)
            with m3:
                ai_sc = report.get("ai_llm_score", 0)
                ai_c = "#ef4444" if ai_sc >= 80 else ("#f59e0b" if ai_sc > 30 else "#10b981")
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-label">AI LLM Score</div>
                    <div class="metric-value" style="color:{ai_c};">{ai_sc}<span style="font-size:1rem;opacity:0.5;">/100</span></div>
                </div>""", unsafe_allow_html=True)
            with m4:
                kw_total = sum(kw.get("points", 0) for kw in report.get("keywords", []))
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-label">Keyword Density</div>
                    <div class="metric-value" style="color:#a78bfa;">{kw_total}</div>
                </div>""", unsafe_allow_html=True)

            st.markdown("<div style='height:1rem'></div>", unsafe_allow_html=True)
            render_risk_card(sc, lvl, report.get("name", "Unknown"), report.get("decision", "APPROVE"))

            # Demographics Table
            st.markdown("<div style='height:1rem'></div>", unsafe_allow_html=True)
            st.markdown('<div class="section-header">Profile Demographics Log</div>', unsafe_allow_html=True)
            st.dataframe(pd.DataFrame([{
                "Target":                  report.get("name", "Unknown"),
                "DOB (Source)":            report.get("dob") or "Not Provided",
                "Nationality (Source)":    report.get("nationality") or "Not Provided",
                "Extracted DOB (Media)":   report.get("extracted_dob") or "Not Found",
                "Extracted Nat (Media)":   report.get("extracted_nationality") or "Not Found",
                "Keyword Density":         report.get("keyword_density", 0),
                "Timestamp":               report.get("timestamp", ""),
                "Report ID":               report.get("report_id", ""),
                "Database":                report.get("db_mode", "")
            }]), width="stretch", hide_index=True)




    # ── TAB 2: RISK ANALYTICS & TECHNICAL AUDIT ──────────────────────────────
    with tab_analytics:
        st.markdown('<div class="section-header">Risk Analytics & Technical Audit Dashboard</div>', unsafe_allow_html=True)
        report = st.session_state.current_report
        if not report:
            st.info("Run a screening analysis first to view risk analytics and technical audit details.")
        else:
            # Donut chart rendering
            st.markdown('<div style="font-size:1.1rem; font-weight:600; color:#a78bfa; margin-bottom:1rem;">Risk Composition & Core Breakdown</div>', unsafe_allow_html=True)
            
            try: op_sc_float = float(report.get("opensanctions_score") or 0.0)
            except: op_sc_float = 0.0
            
            try: ai_sc_float = float(report.get("ai_llm_score") or 0.0)
            except: ai_sc_float = 0.0
            comp_a_contrib = 0.50 * op_sc_float
            comp_b_contrib = 0.50 * ai_sc_float
            final_score = report.get("final_score", 0)
            safety_margin = max(0.0, 100.0 - comp_a_contrib - comp_b_contrib)
            
            breakdown = report.get("pep_details", {}).get("breakdown", {})
            if not breakdown:
                breakdown = {
                    "f1_pts": 0.0, "f1_val": 0.0,
                    "f2_pts": 0.0, "f2_val": "CLEAR",
                    "f3_pts": 0.0, "f3_val": "Clean",
                    "f4_pts": 0.0, "f4_val": "Missing",
                    "total_score": 0.0
                }
            f1_pts = float(breakdown.get("f1_pts", 0.0) or 0.0)
            f1_val = str(breakdown.get("f1_val", "No Match"))
            f2_pts = float(breakdown.get("f2_pts", 0.0) or 0.0)
            f2_val = str(breakdown.get("f2_val", "CLEAR"))
            f3_pts = float(breakdown.get("f3_pts", 0.0) or 0.0)
            f3_val = str(breakdown.get("f3_val", "Clean"))
            f4_pts = float(breakdown.get("f4_pts", 0.0) or 0.0)
            f4_val = str(breakdown.get("f4_val", "Missing"))
            os_total = float(breakdown.get("total_score", 0.0) or 0.0)
            
            import plotly.graph_objects as go
            
            chart_c1, chart_c2 = st.columns(2)
            with chart_c1:
                labels = [
                    "Component A: OpenSanctions (Weighted)",
                    "Component B: AI LLM Media (Weighted)",
                    "Safety Margin (Unrealized Risk)"
                ]
                values = [comp_a_contrib, comp_b_contrib, safety_margin]
                fig = go.Figure(data=[go.Pie(
                    labels=labels,
                    values=values,
                    hole=.55,
                    marker=dict(colors=["#6d28d9", "#22d3ee", "#1e293b"], line=dict(color="#060d18", width=2)),
                    textinfo="percent",
                    hoverinfo="label+value+percent",
                    showlegend=True
                )])
                fig.update_layout(
                    title=dict(text="Overall Risk Weighted Composition", font=dict(size=14, color="#a78bfa")),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    font=dict(color="#f1f5f9", family="Outfit, sans-serif"),
                    legend=dict(orientation="h", yanchor="bottom", y=-0.2, xanchor="center", x=0.5),
                    margin=dict(t=40, b=40, l=10, r=10),
                    height=320
                )
                st.plotly_chart(fig, use_container_width=True)
                
            with chart_c2:
                labels_a = [
                    "Factor 1: Native Name Match",
                    "Factor 2: Core Whitelist",
                    "Factor 3: Schema Class",
                    "Factor 4: Profile Completeness"
                ]
                values_a = [float(f1_pts), float(f2_pts), float(f3_pts), float(f4_pts)]
                # Handle case where all factors are 0 (e.g. no candidates matches found at all)
                if sum(values_a) == 0:
                    values_a = [1.0, 1.0, 1.0, 1.0] # uniform distribution for visual template
                fig_a = go.Figure(data=[go.Pie(
                    labels=labels_a,
                    values=values_a,
                    hole=.55,
                    marker=dict(colors=["#c4b5fd", "#a78bfa", "#8b5cf6", "#4c1d95"], line=dict(color="#060d18", width=2)),
                    textinfo="percent",
                    hoverinfo="label+value+percent",
                    showlegend=True
                )])
                fig_a.update_layout(
                    title=dict(text="Component A (OpenSanctions) Core Factors", font=dict(size=14, color="#a78bfa")),
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    font=dict(color="#f1f5f9", family="Outfit, sans-serif"),
                    legend=dict(orientation="h", yanchor="bottom", y=-0.2, xanchor="center", x=0.5),
                    margin=dict(t=40, b=40, l=10, r=10),
                    height=320
                )
                st.plotly_chart(fig_a, use_container_width=True)
                
            st.markdown("<div style='height:2rem'></div>", unsafe_allow_html=True)
            
            # Natural Language Summary
            st.markdown('<div style="font-size:1.1rem; font-weight:600; color:#a78bfa; margin-bottom:0.75rem;">Forensic Risk Executive Summary</div>', unsafe_allow_html=True)
            primary_driver = "compliance database listings (Component A)" if comp_a_contrib > comp_b_contrib else "adverse media exposure (Component B)" if comp_b_contrib > comp_a_contrib else "both compliance database listings and adverse media exposure"
            
            summary_html = f"""
            <div style="background: rgba(139,92,246,0.03); border: 1px solid rgba(139,92,246,0.12); border-radius:12px; padding:1.2rem; font-size:0.92rem; line-height:1.6; color:#e2e8f0; margin-bottom:1.5rem;">
                The compliance risk assessment for <strong>{report.get('name', 'Unknown')}</strong> indicates a final risk rating of <span style="color:{'#ef4444' if final_score > 70 else '#f59e0b' if final_score > 30 else '#10b981'}; font-weight:700;">{report.get('risk_level', 'UNKNOWN')}</span> with a score of <strong>{final_score} / 100</strong>. 
                <br><br>
                This overall score is driven primarily by <strong>{primary_driver}</strong>. 
                <ul>
                    <li><strong>Component A (OpenSanctions):</strong> Direct database match score of <strong>{os_total:.1f} / 100</strong>, contributing <strong>{comp_a_contrib:.2f}</strong> points. The name match confidence is <strong>{f1_val}</strong>, with a whitelist status of <strong>{f2_val}</strong>.</li>
                    <li><strong>Component B (AI OSINT Sentiment):</strong> Media risk evaluation score of <strong>{ai_sc_float:.1f} / 100</strong>, contributing <strong>{comp_b_contrib:.2f}</strong> points based on {len(report.get("searches", []))} scraped news/evidence sources.</li>
                </ul>
                The target currently exhibits <strong>{'High' if final_score > 70 else 'Moderate' if final_score > 30 else 'Minimal'}</strong> exposure, requiring <strong>{'immediate high-priority compliance escalations' if final_score > 70 else 'routine supervisory review' if final_score > 30 else 'no extra screening matches'}</strong>.
            </div>
            """
            st.markdown(summary_html, unsafe_allow_html=True)
            
            # scoring methodology details
            st.markdown('<div style="font-size:1.1rem; font-weight:600; color:#a78bfa; margin-bottom:0.75rem;">Scoring Methodology & Metrics Detail</div>', unsafe_allow_html=True)
            
            with st.expander("FINAL RISK SCORE CALCULATION", expanded=True):
                raw_calc = (0.50 * op_sc_float) + (0.50 * ai_sc_float)
                st.markdown(f"""
                * **Formula:** (0.50 * OpenSanctions Score) + (0.50 * AI LLM Score)
                * **Component A (OpenSanctions):** 0.50 * {op_sc_float:.2f} = {0.50 * op_sc_float:.2f}
                * **Component B (AI LLM):** 0.50 * {ai_sc_float:.2f} = {0.50 * ai_sc_float:.2f}
                * **Exact Unrounded Total:** {raw_calc:.2f}
                * **Rounded Final Score:** {final_score}
                """)
                
            with st.expander("OPENSANCTIONS 4-FACTOR DETAIL", expanded=True):
                st.markdown(f"""
| Factor Component | Points Secured | Raw Value |
| :--- | :---: | :---: |
| Factor 1: Native String Match Confidence (20% Weight) | **{f1_pts}** / 20 | {f1_val} |
| Factor 2: Core Sovereign Whitelist Status (40% Weight) | **{f2_pts}** / 40 | {f2_val} |
| Factor 3: Compliance Schema Classification (25% Weight) | **{f3_pts}** / 25 | {f3_val} |
| Factor 4: Biographical Profile Completeness (15% Weight) | **{f4_pts}** / 15 | {f4_val} |
| **Total Synthesized OpenSanctions Metric** | **{os_total}** / 100 | **{int(os_total)}** |
""")
                
            with st.expander("AI LLM SEMANTIC RISK REASONING", expanded=True):
                st.text(report.get("explanations", "No LLM rationales available."))


    # -- TAB 3: PEP & SANCTIONS --------------------------------------------------
    with tab_pep:
        st.markdown('<div class="section-header">International Sanctions Enforcement</div>', unsafe_allow_html=True)
        report = st.session_state.current_report

        if not report:
            st.info("Run a screening analysis first to view sanctions data.")
        else:
            pep_details = report.get("pep_details", {})
            sanctions_count = pep_details.get("true_sanctions_count", 0)
            pep_count       = pep_details.get("pep_record_count", 0)

            # ── Primary enforcement status widget ──────────────────────────
            if sanctions_count > 0:
                st.markdown(f"""
                <div style="
                    background: rgba(220,38,38,0.10);
                    border: 1px solid rgba(220,38,38,0.45);
                    border-left: 4px solid #dc2626;
                    border-radius: 12px;
                    padding: 1.6rem 1.8rem;
                    margin-bottom: 1.5rem;
                    animation: critical-pulse 2s infinite;
                ">
                    <div style="font-size:0.68rem; font-weight:700; letter-spacing:0.16em;
                                text-transform:uppercase; color:#ef4444; margin-bottom:0.6rem;">
                        CRITICAL — ENFORCEMENT SANCTIONS MATCHED
                    </div>
                    <div style="font-size:2.6rem; font-weight:900; font-family:var(--font-mono);
                                color:#fca5a5; line-height:1;">
                        {sanctions_count}
                    </div>
                    <div style="font-size:0.82rem; color:#fca5a5; margin-top:0.5rem; opacity:0.85;">
                        {report.get('name', 'Unknown')} is listed on {sanctions_count} international enforcement
                        sanction database{'s' if sanctions_count != 1 else ''}.
                        Immediate escalation required. All transactions must be halted.
                    </div>
                </div>
                """, unsafe_allow_html=True)
            else:
                st.markdown("""
                <div style="
                    background: rgba(16,185,129,0.07);
                    border: 1px solid rgba(16,185,129,0.28);
                    border-left: 4px solid #10b981;
                    border-radius: 12px;
                    padding: 1.4rem 1.8rem;
                    margin-bottom: 1.5rem;
                ">
                    <div style="font-size:0.68rem; font-weight:700; letter-spacing:0.16em;
                                text-transform:uppercase; color:#10b981; margin-bottom:0.4rem;">
                        ENFORCEMENT SANCTIONS MATCHED
                    </div>
                    <div style="font-size:2.4rem; font-weight:900; font-family:var(--font-mono);
                                color:#6ee7b7; line-height:1;">0</div>
                    <div style="font-size:0.82rem; color:#6ee7b7; margin-top:0.4rem; opacity:0.85;">
                        No confirmed match on any Tier-1 international enforcement sanctions list.
                    </div>
                </div>
                """, unsafe_allow_html=True)

            # ── PEP row (separate, secondary metric) ──────────────────────
            pep_bg    = "rgba(245,158,11,0.08)" if pep_count else "rgba(30,41,59,0.6)"
            pep_border = "rgba(245,158,11,0.35)" if pep_count else "rgba(255,255,255,0.06)"
            pep_color  = "#fcd34d" if pep_count else "#475569"
            pep_label  = "PEP database record found" if pep_count else "No PEP database record"
            st.markdown(f"""
            <div style="background:{pep_bg}; border:1px solid {pep_border};
                        border-radius:10px; padding:1.1rem 1.4rem; margin-bottom:1.5rem;
                        display:flex; align-items:center; gap:1.5rem;">
                <div style="font-size:1.8rem; font-weight:900; font-family:var(--font-mono);
                            color:{pep_color}; min-width:2rem;">{pep_count}</div>
                <div>
                    <div style="font-size:0.68rem; font-weight:700; letter-spacing:0.14em;
                                text-transform:uppercase; color:#64748b;">PEP Records (Non-Enforcement)</div>
                    <div style="font-size:0.82rem; color:{pep_color}; margin-top:0.2rem;">{pep_label}</div>
                </div>
            </div>
            """, unsafe_allow_html=True)

            # ── Per-dataset status grid ────────────────────────────────────
            st.markdown('<div class="section-header">Tier-1 Enforcement List Status</div>', unsafe_allow_html=True)
            sinfo    = report.get("sanctions_intel", {}) or {}
            datasets = sinfo.get("datasets", {})

            whitelist = [
                "OFAC SDN",
                "OFAC Consolidated",
                "US SAM Exclusions",
                "US Federal Enforcement Actions",
                "UN Security Council Sanctions",
                "EU Financial Sanctions Files"
            ]
            rows_html = ""
            for ds_name in whitelist:
                status = datasets.get(ds_name, "CLEAR")
                if status == "LISTED":
                    dot_cls   = "dot-red"
                    status_color = "#fca5a5"
                    bg_style  = "background:rgba(220,38,38,0.07);"
                else:
                    dot_cls   = "dot-green"
                    status_color = "#94a3b8"
                    bg_style  = ""
                rows_html += (
                    f'<div style="display:flex; align-items:center; justify-content:space-between;'
                    f'padding:0.55rem 0.9rem; border-radius:7px; margin-bottom:0.35rem;'
                    f'border:1px solid rgba(255,255,255,0.05); {bg_style}">'
                    f'<span style="font-size:0.82rem; color:#94a3b8;">'
                    f'<span class="status-dot {dot_cls}"></span>{ds_name}</span>'
                    f'<strong style="font-size:0.78rem; font-family:var(--font-mono);'
                    f'letter-spacing:0.08em; color:{status_color};">{status}</strong>'
                    f'</div>'
                )
            st.markdown(
                f'<div style="margin-top:0.5rem;">{rows_html}</div>',
                unsafe_allow_html=True
            )

            # ── Raw database match expanders ───────────────────────────────
            EXCLUDED_DS = {
                "wd_peps", "ann_pep_positions", "us_cia_world_leaders",
                "wikidata", "wd_categories", "un_ga_protocol",
            }
            def render_target_card(target_profile):
                """Render a compact summary of the selected target profile."""
                if not target_profile:
                    return ""
                
                return f"""
                <div style="background:rgba(255,255,255,0.02); border:1px solid rgba(255,255,255,0.05); border-radius:8px; padding:12px; margin-bottom:1rem;">
                    <div style="font-size:0.75rem; color:#94a3b8; text-transform:uppercase; letter-spacing:0.05em; margin-bottom:4px;">Investigation Target</div>
                    <div style="font-size:1.05rem; font-weight:600; color:#e2e8f0;">{target_profile.get('name', 'Unknown')}</div>
                    <div style="font-size:0.85rem; color:#cbd5e1; margin-top:4px;">
                        {target_profile.get('profession', '')}
                    </div>
                </div>
                """

            def analyze_sanctions(matches: list) -> dict:
                """Analyze OpenSanctions matches and extract specific sanctions intelligence."""
                # Placeholder for future advanced sanctions parsing
                return {}
            raw_matches = [
                m for m in (report.get("pep_details", {}).get("matches") or [])
                if any(
                    str(ds).lower() not in EXCLUDED_DS
                    for ds in (m.get("datasets") or [])
                )
            ]

            if raw_matches:
                st.markdown('<div class="section-header" style="margin-top:1.5rem;">Database Match Detail</div>',
                            unsafe_allow_html=True)
                for match in raw_matches:
                    enforcement_ds = [
                        ds for ds in (match.get("datasets") or [])
                        if str(ds).lower() not in EXCLUDED_DS
                    ]
                    label = f"Match: {match['name']}"
                    with st.expander(label):
                        col_l, col_r = st.columns(2)
                        with col_l:
                            st.write(f"**Sanctions Listed:** {'Yes' if match.get('sanctions_found') else 'No'}")
                            st.write(f"**PEP Status:** {'Listed PEP' if match.get('pep_status') else 'Clear'}")
                            st.write(f"**Nationality:** {match.get('nationality') or 'Not Listed'}")
                            st.write(f"**Date of Birth:** {match.get('birth_date') or 'Not Listed'}")
                        with col_r:
                            st.write("**Enforcement Datasets:**")
                            for ds in enforcement_ds:
                                st.markdown(f"- `{ds}`")
                        st.markdown("---")
                        st.write("**Compliance Notes:**")
                        st.write(match.get("details", ""))

    # ── TAB 3: AI VERIFICATION ───────────────────────────────────────────────
    with tab_ai:
        st.markdown('<div class="section-header">Llama 3.3 — Anti-Homonym Resolution &amp; Adverse Media</div>', unsafe_allow_html=True)
        report = st.session_state.current_report

        if report:
            exp_text = report.get("explanations", "")
            if "No adverse media verification triggered" in exp_text:
                st.success("No adverse media triggered. No homonym conflict resolution required.")
            else:
                st.markdown(f"""
                <div class="glass-card" style="margin-bottom:1.5rem;">
                    <div style="font-size:0.7rem; letter-spacing:0.1em; color:#64748b; font-weight:600; margin-bottom:0.8rem;">
                        AI ASSESSMENT LOG — {report.get('name', 'Unknown')}
                    </div>
                    <pre style="font-family:'JetBrains Mono',monospace; font-size:0.78rem; color:#94a3b8;
                               white-space:pre-wrap; word-break:break-word; background:transparent; border:none;">{exp_text}</pre>
                </div>
                """, unsafe_allow_html=True)

            # ── 50/50 Score Breakdown Panel ──────────────────────────────
            st.markdown('<div class="section-header">Risk Score Breakdown (50 / 50 Model)</div>', unsafe_allow_html=True)
            sc_a = report.get("opensanctions_score", 0)
            sc_b = report.get("ai_llm_score", 0)
            bd_c1, bd_c2 = st.columns(2)
            with bd_c1:
                a_pct = int(sc_a)
                a_color = "#ef4444" if sc_a >= 100 else "#10b981"
                st.markdown(f"""
                <div class="metric-card" style="border-color:rgba(239,68,68,0.25);">
                    <div class="metric-label">COMPONENT A — OPENSANCTIONS SCORE</div>
                    <div class="metric-value" style="color:{a_color};">{sc_a} <span style="font-size:1rem;color:#475569;">/ 100</span></div>
                    <div style="background:rgba(255,255,255,0.04); border-radius:4px; height:4px; margin-top:0.6rem;">
                        <div style="background:{a_color}; width:{a_pct}%; height:100%; border-radius:4px;"></div>
                    </div>
                    <div style="font-size:0.7rem; color:#64748b; margin-top:0.4rem;">OpenSanctions Enforcement Status (50% weight)</div>
                </div>""", unsafe_allow_html=True)
            with bd_c2:
                b_pct = int(sc_b)
                b_color = "#ef4444" if sc_b >= 80 else ("#f59e0b" if sc_b > 30 else "#10b981")
                st.markdown(f"""
                <div class="metric-card" style="border-color:rgba(167,139,250,0.25);">
                    <div class="metric-label">COMPONENT B — AI LLM SCORE</div>
                    <div class="metric-value" style="color:{b_color};">{sc_b} <span style="font-size:1rem;color:#475569;">/ 100</span></div>
                    <div style="background:rgba(255,255,255,0.04); border-radius:4px; height:4px; margin-top:0.6rem;">
                        <div style="background:{b_color}; width:{b_pct}%; height:100%; border-radius:4px;"></div>
                    </div>
                    <div style="font-size:0.7rem; color:#64748b; margin-top:0.4rem;">AI Contextual Semantic Scanning (50% weight)</div>
                </div>""", unsafe_allow_html=True)

            st.markdown("<div style='height:0.75rem'></div>", unsafe_allow_html=True)

            # ── Cross-Lingual Coverage ────────────────────────────────────
            st.markdown('<div class="section-header">Cross-Lingual Coverage</div>', unsafe_allow_html=True)
            lang_dist  = report.get("lang_distribution") or {}
            total_arts = len(report.get("searches", []))
            en_count   = lang_dist.get("EN", 0)
            fr_count   = lang_dist.get("FR", 0)
            ar_count   = lang_dist.get("AR", 0)

            kw_by_lang: dict = {"EN": 0, "FR": 0, "AR": 0}
            for kw in report.get("keywords", []):
                kw_lang = kw.get("language", "EN")
                if kw_lang in kw_by_lang:
                    kw_by_lang[kw_lang] += kw.get("points", 0)

            ld_c1, ld_c2, ld_c3, ld_c4 = st.columns(4)
            with ld_c1:
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-label">Total Articles</div>
                    <div class="metric-value" style="color:#a78bfa;">{total_arts}</div>
                </div>""", unsafe_allow_html=True)
            with ld_c2:
                en_bar = int((en_count / max(1, total_arts)) * 100)
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-label">English [EN]</div>
                    <div class="metric-value" style="color:#fcd34d;">{en_count}</div>
                    <div style="margin-top:0.4rem; font-size:0.7rem; color:#64748b;">
                        {en_bar}% &nbsp;·&nbsp; {kw_by_lang['EN']} kw pts
                    </div>
                </div>""", unsafe_allow_html=True)
            with ld_c3:
                fr_bar = int((fr_count / max(1, total_arts)) * 100)
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-label">French [FR]</div>
                    <div class="metric-value" style="color:#c4b5fd;">{fr_count}</div>
                    <div style="margin-top:0.4rem; font-size:0.7rem; color:#64748b;">
                        {fr_bar}% &nbsp;·&nbsp; {kw_by_lang['FR']} kw pts
                    </div>
                </div>""", unsafe_allow_html=True)
            with ld_c4:
                ar_bar = int((ar_count / max(1, total_arts)) * 100)
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-label">Arabic [AR]</div>
                    <div class="metric-value" style="color:#6ee7b7;">{ar_count}</div>
                    <div style="margin-top:0.4rem; font-size:0.7rem; color:#64748b;">
                        {ar_bar}% &nbsp;·&nbsp; {kw_by_lang['AR']} kw pts
                    </div>
                </div>""", unsafe_allow_html=True)

            st.markdown("<div style='height:0.75rem'></div>", unsafe_allow_html=True)

            # ── Language Filter + Article List ───────────────────────────
            st.markdown('<div class="section-header">Scanned Media Evidence</div>', unsafe_allow_html=True)

            lang_labels = {
                "All": f"All ({total_arts})",
                "EN":  f"EN ({en_count})",
                "FR":  f"FR ({fr_count})",
                "AR":  f"AR ({ar_count})",
            }
            filter_choice = st.radio(
                "Filter by Language:",
                options=["All", "EN", "FR", "AR"],
                format_func=lambda x: lang_labels[x],
                horizontal=True,
                key="lang_filter",
            )
            # Strip the count annotation to get the bare language code
            filter_lang = filter_choice  # already "All" / "EN" / "FR" / "AR"

            visible_count = 0
            for idx, search in enumerate(report.get("searches", [])):
                lang = search.get("language", "EN")
                if filter_lang != "All" and lang != filter_lang:
                    continue
                visible_count += 1
                lang_cls = {"EN": "badge-en", "FR": "badge-fr", "AR": "badge-ar"}.get(lang, "badge-neutral")
                qlang_cls = {"EN": "badge-en", "FR": "badge-fr", "AR": "badge-ar"}.get(
                    search.get("query_language", lang), "badge-neutral"
                )
                title = search.get("title", "Untitled")
                url   = search.get("url", "#")
                query = search.get("query_used", "")
                score = search.get("score", None)
                score_str = f"{score:.2f}" if isinstance(score, (int, float)) else "—"
                st.markdown(f"""
                <div class="source-block">
                    <div style="margin-bottom:0.4rem; display:flex; align-items:center; gap:0.5rem; flex-wrap:wrap;">
                        <span class="badge {lang_cls}" title="Detected article language">{lang}</span>
                        <span class="badge {qlang_cls}" style="opacity:0.65; font-size:0.65rem;" title="Query language">Q:{search.get('query_language', lang)}</span>
                        <strong style="color:#e2e8f0;">[{idx+1}] {title}</strong>
                    </div>
                    <div style="font-size:0.78rem; color:#64748b;">
                        URL: <a href="{url}" target="_blank" style="color:#60a5fa; text-decoration:none;">{url}</a>
                    </div>
                    <div style="font-size:0.75rem; color:#475569; margin-top:0.3rem; display:flex; gap:1.5rem;">
                        <span>Query: &ldquo;{query[:120]}{'…' if len(query)>120 else ''}&rdquo;</span>
                        <span style="color:#334155;">Relevance: <strong style="color:#94a3b8;">{score_str}</strong></span>
                    </div>
                </div>
                """, unsafe_allow_html=True)

            if visible_count == 0:
                st.info(f"No articles found for language filter '{filter_lang}'. Try selecting 'All' or re-run the audit.")
        else:
            st.info("Run a screening analysis first to view AI verification results.")

    # ── TAB 4: KEYWORD AUDIT ─────────────────────────────────────────────────
    with tab_keywords:
        st.markdown('<div class="section-header">Adverse Content & AML Keyword Audit</div>', unsafe_allow_html=True)
        report = st.session_state.current_report

        if report:
            kw_log = report.get("keywords", [])
            if not kw_log:
                st.success("No compliance risk keywords identified in crawled materials.")
            else:
                st.markdown('<div class="section-header">Detected Keywords</div>', unsafe_allow_html=True)
                kw_df = pd.DataFrame([
                    {
                        "Risk Keyword": item.get("keyword", ""),
                        "Point Contribution": item.get("points", 0),
                        "Sample Snippet": (item.get("snippets") or [""])[0]
                    }
                    for item in kw_log
                ])
                st.dataframe(kw_df, width="stretch", hide_index=True)

                st.markdown('<div class="section-header">Full Extracted Text Sources</div>', unsafe_allow_html=True)
                for s in report.get("searches", []):
                    with st.expander(f"Source: {s.get('title','Untitled')}"):
                        st.caption(f"URL: {s['url']}")
                        st.write(s.get("cleaned_content", "No content."))
        else:
            st.info("Run a screening analysis first to view keyword audit trails.")



    # ── TAB 6: HISTORY ───────────────────────────────────────────────────────
    with tab_history:
        st.markdown('<div class="section-header">Database Investigation Records</div>', unsafe_allow_html=True)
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
            st.dataframe(history_df, width="stretch", hide_index=True)

            st.markdown('<div class="section-header">Reload Historical Report</div>', unsafe_allow_html=True)
            report_ids = [row["report_id"] for row in history]
            selected_report_id = st.selectbox(
                "Select a report to reload:",
                options=report_ids,
                format_func=lambda x: (
                    f"ID {x} — "
                    f"{next(item['full_name'] for item in history if item['report_id'] == x)}"
                    f" (Score: {next(item['final_score'] for item in history if item['report_id'] == x)})"
                ),
                key="hist_select"
            )

            if st.button("Load Selected Report", key="btn_load_hist"):
                try:
                    loaded = db.get_report_details(selected_report_id)
                    if loaded:
                        r_level = loaded["risk_level"]
                        decision = "REJECT" if r_level in ["HIGH", "CRITICAL"] else "APPROVE"
                        
                        # Load markdown report from file if present
                        safe_name = (
                            "".join(c for c in loaded["entity"]["full_name"] if c.isalnum() or c in (" ", "_", "-"))
                            .strip()
                            .replace(" ", "_")
                        )
                        md_filename = f"reports/Identity_Resolution_Report_{safe_name}_{selected_report_id}.md"
                        report_md = "No saved Markdown report found."
                        if os.path.exists(md_filename):
                            try:
                                with open(md_filename, "r", encoding="utf-8") as f:
                                    report_md = f.read()
                            except Exception:
                                pass

                        st.session_state.current_report = {
                            "report_id":       loaded["report_id"],
                            "name":            loaded["entity"]["full_name"],
                            "image_url":       None,
                            "dob":             loaded["entity"]["date_of_birth"],
                            "nationality":     loaded["entity"]["nationality"],
                            "context":         loaded["entity"]["additional_context"],
                            "pep_status":      loaded["pep_status"],
                            "sanctions_found": loaded["sanctions_found"],
                            "pep_details":     loaded["pep_details"],
                            "final_score":     loaded["final_score"],
                            "opensanctions_score": loaded.get("opensanctions_score", 0),
                            "ai_llm_score":    loaded.get("ai_llm_score", 0),
                            "risk_level":      r_level,
                            "decision":        decision,
                            "explanations":    loaded["anti_homonym_explanation"],
                            "identity_resolution_report": report_md,
                            "keywords": [
                                {"keyword": kw["keyword"], "points": kw["points"], "snippet": kw["context"]}
                                for kw in loaded["detected_keywords"]
                            ],
                            "searches":   loaded["searches"],
                            "timestamp":  str(loaded["created_at"]),
                            "db_mode":    "SQLite Fallback" if db.use_sqlite else "PostgreSQL",
                            "sanctions_intel": {}
                        }
                        st.session_state.inputs["name"]        = loaded["entity"]["full_name"]
                        st.session_state.inputs["dob"]         = loaded["entity"]["date_of_birth"]
                        st.session_state.inputs["nationality"] = loaded["entity"]["nationality"]
                        st.session_state.flow_stage = "COMPLETED"
                        st.success(f"Report ID {selected_report_id} reloaded. Switch to the Screening Workspace tab.")
                        st.rerun()
                except Exception as e:
                    st.error(f"Could not load report: {e}")


# ─────────────────────────────────────────────────────────────────────────────
# ROUTER
# ─────────────────────────────────────────────────────────────────────────────
def main():
    if st.session_state.app_state == "landing":
        render_landing()
    else:
        render_main_app()


if __name__ == "__main__":
    main()
