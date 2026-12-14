import html
import time
import streamlit as st
from dual_agents import (
    run_decision_agent,
    run_verification_agent,
    synthesize_verified_response,
    run_post_synthesis_gate,
    compute_trust_metrics
)
from retriever import fetch_evidence_for_claims, fetch_followup_evidence
from config import DECISION_AGENT_MODELS, VERIFIER_GROQ_MODELS, ARBITER_GROQ_MODELS
from storage import (
    register_user,
    authenticate_user,
    get_user_sessions,
    get_session_messages,
    save_session,
    delete_session
)

st.set_page_config(
    page_title="TruthLens",
    page_icon="🔷",
    layout="wide",
    initial_sidebar_state="auto"
)

# ==========================================
# OPTICAL PRISM SVG LOGOS (NO EXTERNAL FILES)
# ==========================================
PRISM_LOGO_SM = '<svg width="24" height="24" viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="pg1" x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse"><stop offset="0%" stop-color="#0284C7"/><stop offset="100%" stop-color="#4F46E5"/></linearGradient></defs><circle cx="12.5" cy="16" r="8.2" stroke="url(#pg1)" stroke-width="2.3" fill="rgba(2,132,199,0.10)"/><circle cx="19.5" cy="16" r="8.2" stroke="#4F46E5" stroke-width="2.3" fill="rgba(79,70,229,0.08)"/><path d="M16 11.2L17.8 16L16 20.8L14.2 16L16 11.2Z" fill="url(#pg1)"/></svg>'

PRISM_LOGO_MD = '<svg width="32" height="32" viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="pg2" x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse"><stop offset="0%" stop-color="#0284C7"/><stop offset="100%" stop-color="#4F46E5"/></linearGradient></defs><circle cx="12.5" cy="16" r="8.2" stroke="url(#pg2)" stroke-width="2.3" fill="rgba(2,132,199,0.12)"/><circle cx="19.5" cy="16" r="8.2" stroke="#4F46E5" stroke-width="2.3" fill="rgba(79,70,229,0.10)"/><path d="M16 11.2L17.8 16L16 20.8L14.2 16L16 11.2Z" fill="url(#pg2)"/></svg>'

PRISM_LOGO_LG = '<svg width="48" height="48" viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="pg3" x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse"><stop offset="0%" stop-color="#0284C7"/><stop offset="100%" stop-color="#4F46E5"/></linearGradient></defs><circle cx="12.5" cy="16" r="8.2" stroke="url(#pg3)" stroke-width="2.2" fill="rgba(2,132,199,0.12)"/><circle cx="19.5" cy="16" r="8.2" stroke="#4F46E5" stroke-width="2.2" fill="rgba(79,70,229,0.10)"/><path d="M16 10.8L18 16L16 21.2L14 16L16 10.8Z" fill="url(#pg3)"/></svg>'

# ==========================================
# OPTICAL PRISM THEME (DESKTOP + MOBILE READY)
# ==========================================
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600&display=swap');

:root {
  --bg: #F7F9FC;
  --side: #EEF3F9;
  --card: #FFFFFF;
  --line: #DCE4F0;
  --line-strong: #CBD5E1;
  --ink: #0F172A;
  --ink-soft: #334155;
  --mute: #64748B;
  --sky: #0284C7;
  --indigo: #4F46E5;
  --prism: linear-gradient(135deg, #0284C7 0%, #4F46E5 100%);
  --prism-soft: linear-gradient(135deg, rgba(2,132,199,0.10) 0%, rgba(79,70,229,0.10) 100%);
  --tint: #E0F2FE;
  --rose: #E11D48;
  --rose-bg: #FFF1F2;
  --rose-line: #FECDD3;
  --emerald: #059669;
  --emerald-bg: #ECFDF5;
  --emerald-line: #A7F3D0;
}

html, body, [class*="css"] {
  font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
  color: var(--ink);
}

#MainMenu,
[data-testid="stMainMenu"],
[data-testid="stToolbarActions"],
footer,
[data-testid="stFooter"],
[data-testid="stDecoration"],
[data-testid="stStatusWidget"],
[data-testid="stAppDeployButton"],
.stDeployButton,
[class*="viewerBadge"],
[data-testid="manage-app-button"] {
  visibility: hidden !important;
  display: none !important;
}

/* Keep sidebar re-open button always visible */
[data-testid="stHeader"] {
  background: transparent !important;
  visibility: visible !important;
}
[data-testid="stExpandSidebarButton"],
[data-testid="collapsedControl"],
[data-testid="stSidebarCollapsedControl"] {
  visibility: visible !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  background: #FFFFFF !important;
  border: 1px solid #DCE4F0 !important;
  border-radius: 10px !important;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.08) !important;
  color: #0284C7 !important;
}
[data-testid="stExpandSidebarButton"]:hover,
[data-testid="collapsedControl"]:hover,
[data-testid="stSidebarCollapsedControl"]:hover {
  border-color: #0284C7 !important;
  background: #F0F9FF !important;
}

[data-testid="stAppViewContainer"] {
  background-color: var(--bg);
  background-image:
    radial-gradient(circle at 86% 6%, rgba(2, 132, 199, 0.08), transparent 34%),
    radial-gradient(circle at 12% 92%, rgba(79, 70, 229, 0.06), transparent 36%);
  overflow-x: hidden;
}

.block-container {
  max-width: 860px;
  padding-top: 2rem !important;
  padding-bottom: 6rem;
}

/* Sidebar (Ice-Slate) */
[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #EEF3F9 0%, #E8EFF7 100%);
  border-right: 1px solid var(--line);
}
[data-testid="stSidebar"] .block-container {
  padding-top: 1.3rem !important;
}
[data-testid="stSidebar"] hr {
  border-color: var(--line);
  margin: 0.9rem 0;
}
[data-testid="stSidebar"] h5 {
  font-family: 'Plus Jakarta Sans', sans-serif;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.07em;
  color: var(--mute);
  font-size: 0.72rem;
  margin-bottom: 0.5rem;
}

/* Brand + User Pill */
.sidebar-brand {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0.25rem 0.2rem 0.85rem 0.2rem;
  margin-bottom: 0.45rem;
}
.sidebar-brand-icon {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: var(--card);
  border: 1px solid var(--line);
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.05);
  flex-shrink: 0;
}
.sidebar-brand-title {
  font-size: 1.15rem;
  font-weight: 800;
  letter-spacing: -0.02em;
  color: var(--ink);
  margin: 0;
  line-height: 1.1;
}
.sidebar-brand-sub {
  font-size: 0.71rem;
  font-weight: 500;
  color: var(--mute);
  margin: 2px 0 0 0;
}
.user-pill {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  background: rgba(255, 255, 255, 0.92);
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 9px 12px;
  margin-bottom: 0.8rem;
  font-size: 0.82rem;
  font-weight: 600;
  color: var(--ink);
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.03);
}
.user-online-tag {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 0.71rem;
  font-weight: 600;
  color: var(--emerald);
  background: var(--emerald-bg);
  border: 1px solid var(--emerald-line);
  padding: 2px 8px;
  border-radius: 999px;
  flex-shrink: 0;
}

/* Buttons */
.stButton > button[kind="primary"],
.stButton > button[data-testid="baseButton-primary"] {
  background: var(--prism) !important;
  color: #FFFFFF !important;
  border: none !important;
  border-radius: 11px !important;
  font-weight: 600 !important;
  font-size: 0.86rem !important;
  padding: 0.55rem 1rem !important;
  box-shadow: 0 4px 14px rgba(2, 132, 199, 0.24) !important;
  transition: transform 0.16s ease, box-shadow 0.16s ease, filter 0.16s ease !important;
}
.stButton > button[kind="primary"]:hover,
.stButton > button[data-testid="baseButton-primary"]:hover {
  transform: translateY(-1px);
  box-shadow: 0 6px 18px rgba(79, 70, 229, 0.30) !important;
  filter: brightness(1.04);
  color: #FFFFFF !important;
}
.stButton > button[kind="secondary"],
.stButton > button[data-testid="baseButton-secondary"] {
  background: var(--card) !important;
  color: var(--ink-soft) !important;
  border: 1px solid var(--line) !important;
  border-radius: 10px !important;
  font-weight: 500 !important;
  font-size: 0.83rem !important;
  transition: all 0.15s ease !important;
}
.stButton > button[kind="secondary"]:hover,
.stButton > button[data-testid="baseButton-secondary"]:hover {
  border-color: var(--sky) !important;
  color: var(--sky) !important;
  background: #F8FBFF !important;
}
[data-testid="stDownloadButton"] button {
  border-radius: 11px !important;
  border: 1px solid var(--line) !important;
  background: var(--card) !important;
  color: var(--ink) !important;
  font-weight: 600 !important;
  font-size: 0.82rem !important;
}
[data-testid="stDownloadButton"] button:hover {
  border-color: var(--sky) !important;
  color: var(--sky) !important;
  background: #F0F9FF !important;
}

/* Toggle Switch */
[data-testid="stToggle"] input:checked + div,
div[role="switch"][aria-checked="true"] {
  background: var(--prism) !important;
}

/* Inputs, Tabs, Expanders */
[data-baseweb="input"],
[data-baseweb="base-input"],
[data-baseweb="select"] > div {
  border-radius: 11px !important;
  border-color: var(--line) !important;
  background: var(--card) !important;
}
[data-baseweb="input"]:focus-within,
[data-baseweb="select"] > div:focus-within {
  border-color: var(--sky) !important;
  box-shadow: 0 0 0 3px rgba(2, 132, 199, 0.16) !important;
}
[data-baseweb="tab-list"] {
  gap: 5px;
  background: var(--side);
  padding: 5px;
  border-radius: 12px;
  border: 1px solid var(--line);
}
[data-baseweb="tab"] {
  border-radius: 9px !important;
  font-weight: 600 !important;
  font-size: 0.86rem !important;
  height: 2.45rem;
  z-index: 1;
}
[data-baseweb="tab-highlight"] {
  background: var(--card) !important;
  border-radius: 9px !important;
  height: 100% !important;
  box-shadow: 0 2px 6px rgba(15, 23, 42, 0.08);
  z-index: 0;
}
[data-baseweb="tab-border"] {
  display: none;
}
[data-testid="stChatInput"] {
  border-radius: 18px !important;
  border: 1.5px solid var(--line) !important;
  background: var(--card) !important;
  box-shadow: 0 8px 28px rgba(15, 23, 42, 0.07) !important;
}
[data-testid="stChatInput"]:focus-within {
  border-color: var(--sky) !important;
  box-shadow: 0 0 0 3px rgba(2, 132, 199, 0.15), 0 10px 28px rgba(15, 23, 42, 0.08) !important;
}
[data-testid="stChatInputSubmitButton"] {
  background: var(--prism) !important;
  color: #FFFFFF !important;
  border-radius: 11px !important;
}
[data-testid="stExpander"] {
  border: 1px solid var(--line) !important;
  border-radius: 12px !important;
  background: var(--card) !important;
  box-shadow: 0 1px 4px rgba(15, 23, 42, 0.03);
}

/* Grand Prism Header */
.grand-hero {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 0.75rem;
  padding: 0 0 1rem 0;
  margin-bottom: 1.35rem;
  border-bottom: 1px solid var(--line);
}
.hero-left {
  display: flex;
  align-items: center;
  gap: 13px;
  min-width: 0;
}
.hero-emblem-box {
  width: 46px;
  height: 46px;
  border-radius: 13px;
  background: var(--card);
  border: 1px solid var(--line);
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 4px 14px rgba(2, 132, 199, 0.10);
  flex-shrink: 0;
}
.hero-title {
  font-size: 1.45rem;
  font-weight: 800;
  letter-spacing: -0.025em;
  margin: 0;
  color: var(--ink);
  line-height: 1.1;
}
.hero-sub {
  font-size: 0.79rem;
  font-weight: 500;
  color: var(--mute);
  margin: 3px 0 0 0;
}
.hero-badge {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  border: 1px solid var(--emerald-line);
  background: var(--emerald-bg);
  padding: 6px 14px;
  border-radius: 999px;
  font-size: 0.74rem;
  font-weight: 600;
  color: #065F46;
  white-space: nowrap;
}
.live-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--emerald);
  display: inline-block;
  box-shadow: 0 0 0 3px rgba(5, 150, 105, 0.22);
}

/* Chat Messages */
[data-testid="stChatMessage"] {
  background: transparent;
  border: none;
  padding: 0.85rem 0.2rem;
  margin-bottom: 0.45rem;
}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
  background: linear-gradient(135deg, #EBF3FC 0%, #EEF2FF 100%);
  border: 1px solid #D5E4F7;
  border-radius: 16px;
  padding: 0.9rem 1.15rem;
}
[data-testid="stChatMessage"] .stMarkdown {
  overflow-wrap: break-word;
  word-wrap: break-word;
}
[data-testid="stChatMessage"] .stMarkdown h1,
[data-testid="stChatMessage"] .stMarkdown h2,
[data-testid="stChatMessage"] .stMarkdown h3 {
  font-family: 'Plus Jakarta Sans', sans-serif !important;
  color: var(--ink) !important;
  font-weight: 700 !important;
  letter-spacing: -0.015em;
}
[data-testid="stChatMessage"] .stMarkdown h1 { font-size: 1.28rem !important; margin: 1rem 0 0.4rem !important; }
[data-testid="stChatMessage"] .stMarkdown h2 { font-size: 1.14rem !important; margin: 0.95rem 0 0.4rem !important; }
[data-testid="stChatMessage"] .stMarkdown h3 { font-size: 1.02rem !important; margin: 0.8rem 0 0.3rem !important; }
[data-testid="stChatMessage"] .stMarkdown p,
[data-testid="stChatMessage"] .stMarkdown li {
  font-size: 0.94rem;
  line-height: 1.7;
  color: var(--ink-soft);
}
[data-testid="stChatMessage"] table {
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  border: 1px solid var(--line);
  border-radius: 12px;
  overflow: hidden;
  margin: 0.8rem 0;
  font-size: 0.86rem;
  background: var(--card);
}
[data-testid="stChatMessage"] thead th {
  background: #F1F5F9;
  color: var(--ink);
  font-weight: 700;
  text-align: left;
  padding: 10px 13px;
  border-bottom: 1px solid var(--line);
}
[data-testid="stChatMessage"] tbody td {
  padding: 9px 13px;
  border-bottom: 1px solid #EEF2F6;
  color: var(--ink-soft);
}
[data-testid="stChatMessage"] tbody tr:last-child td {
  border-bottom: none;
}

/* 4-Card Prism KPI Strip */
.kpi-strip {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 11px;
  margin-bottom: 1.3rem;
}
.kpi-box {
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 14px;
  padding: 13px 15px;
  box-shadow: 0 2px 10px rgba(15, 23, 42, 0.035);
  position: relative;
  overflow: hidden;
  min-width: 0;
}
.kpi-box::before {
  content: "";
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  height: 3px;
  background: var(--prism);
  opacity: 0.85;
}
.kpi-lbl {
  font-size: 0.67rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--mute);
}
.kpi-val {
  font-size: 1.5rem;
  font-weight: 800;
  letter-spacing: -0.02em;
  color: var(--ink);
  margin-top: 3px;
  line-height: 1.2;
}
.kpi-sub {
  font-size: 0.72rem;
  font-weight: 500;
  color: var(--mute);
  margin-top: 3px;
}
.kpi-bar-track {
  width: 100%;
  height: 5px;
  background: #E2E8F0;
  border-radius: 999px;
  margin-top: 8px;
  overflow: hidden;
}
.kpi-pips {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 7px;
}
.kpi-pip-ok {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--emerald);
  display: inline-block;
}
.kpi-pip-bad {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--rose);
  display: inline-block;
}
.study-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 11px;
  padding: 4px 13px;
  border-radius: 999px;
  background: var(--prism-soft);
  border: 1px solid #BFDBFE;
  color: #1D4ED8;
  font-size: 0.75rem;
  font-weight: 600;
}

/* Connected 3-Step Prism Headers */
.step-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 1.35rem;
  margin-bottom: 0.6rem;
  padding: 0.45rem 0.65rem;
  background: rgba(238, 243, 249, 0.72);
  border: 1px solid var(--line);
  border-radius: 11px;
}
.step-left {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  min-width: 0;
}
.step-num {
  font-family: 'JetBrains Mono', monospace;
  font-size: 0.67rem;
  font-weight: 600;
  padding: 3px 9px;
  border-radius: 7px;
  letter-spacing: 0.05em;
  flex-shrink: 0;
}
.num-slate { background: #E2E8F0; color: #334155; }
.num-rose { background: #FFE4E6; color: #BE123C; }
.num-green { background: #D1FAE5; color: #047857; }
.num-royal { background: var(--prism); color: #FFFFFF; box-shadow: 0 2px 8px rgba(2,132,199,0.28); }
.step-heading {
  font-size: 0.96rem;
  font-weight: 700;
  color: var(--ink);
  letter-spacing: -0.01em;
}
.step-tag {
  font-family: 'JetBrains Mono', monospace;
  font-size: 0.69rem;
  font-weight: 500;
  color: var(--mute);
  border: 1px solid var(--line);
  padding: 2px 10px;
  border-radius: 999px;
  background: var(--card);
  white-space: nowrap;
}

/* Forensic Audit Diff Cards */
.diff-card {
  border: 1px solid var(--line);
  border-radius: 13px;
  overflow: hidden;
  margin-bottom: 11px;
  background: var(--card);
  box-shadow: 0 2px 10px rgba(15, 23, 42, 0.035);
}
.diff-wrong {
  background: var(--rose-bg);
  padding: 12px 16px;
  border-bottom: 1px solid var(--rose-line);
  border-left: 4px solid var(--rose);
  font-size: 0.87rem;
  line-height: 1.58;
  color: #4C0519;
  overflow-wrap: anywhere;
  word-break: break-word;
}
.diff-right {
  background: var(--emerald-bg);
  padding: 12px 16px;
  border-left: 4px solid var(--emerald);
  font-size: 0.87rem;
  line-height: 1.58;
  color: #064E3B;
  overflow-wrap: anywhere;
  word-break: break-word;
}
.err-pill {
  display: inline-block;
  background: var(--rose);
  color: #FFFFFF;
  font-size: 0.65rem;
  font-weight: 700;
  padding: 2px 9px;
  border-radius: 999px;
  margin-left: 6px;
  vertical-align: middle;
  letter-spacing: 0.02em;
}
.diff-src {
  display: block;
  margin-top: 7px;
  font-family: 'JetBrains Mono', monospace;
  font-size: 0.72rem;
  color: #0F766E;
  opacity: 0.92;
  overflow-wrap: anywhere;
  word-break: break-word;
}
.clean-verified-banner {
  background: var(--emerald-bg);
  border: 1px solid var(--emerald-line);
  color: #065F46;
  border-radius: 12px;
  padding: 11px 16px;
  font-size: 0.87rem;
  font-weight: 600;
  margin-bottom: 10px;
}
.verified-accent-bar {
  height: 3.5px;
  border-radius: 999px;
  background: var(--prism);
  margin: 0 0 9px 2px;
  width: 72px;
}

/* Welcome Showcase */
.welcome-panel {
  text-align: center;
  padding: 3.1rem 1rem 1.8rem 1rem;
}
.welcome-kicker-box {
  width: 72px;
  height: 72px;
  border-radius: 20px;
  background: var(--card);
  border: 1px solid var(--line);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 1.1rem;
  box-shadow: 0 10px 30px rgba(2, 132, 199, 0.13);
}
.welcome-panel h2 {
  font-size: 2.25rem;
  font-weight: 800;
  color: var(--ink);
  margin: 0 0 0.65rem 0;
  letter-spacing: -0.03em;
}
.welcome-panel h2 span {
  background: var(--prism);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
}
.welcome-panel p {
  font-size: 0.96rem;
  color: var(--mute);
  max-width: 520px;
  margin: 0 auto 1.45rem auto;
  line-height: 1.65;
}
.prism-flow-strip {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: center;
  gap: 8px;
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 999px;
  padding: 7px 16px;
  font-size: 0.76rem;
  font-weight: 600;
  color: var(--ink-soft);
  box-shadow: 0 3px 12px rgba(15, 23, 42, 0.04);
}
.prism-flow-arrow {
  color: var(--sky);
  font-weight: 700;
}

/* Login Gate Header */
.auth-head {
  text-align: center;
  padding: 2rem 0 1.4rem 0;
}
.auth-logo-wrap {
  width: 68px;
  height: 68px;
  border-radius: 18px;
  background: var(--card);
  border: 1px solid var(--line);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 0.85rem;
  box-shadow: 0 10px 26px rgba(2, 132, 199, 0.14);
}
.auth-head h3 {
  font-size: 1.85rem;
  font-weight: 800;
  letter-spacing: -0.025em;
  margin: 0.1rem 0 0.35rem 0;
  color: var(--ink);
}
.auth-head p {
  margin: 0;
  color: var(--mute);
  font-size: 0.9rem;
}
.auth-pill {
  display: inline-block;
  margin-top: 0.7rem;
  padding: 3px 12px;
  border-radius: 999px;
  background: var(--prism-soft);
  border: 1px solid #BFDBFE;
  color: #0369A1;
  font-size: 0.72rem;
  font-weight: 600;
}

/* ==========================================
   MOBILE & TABLET RESPONSIVE OPTIMIZATIONS
   ========================================== */
@media (max-width: 768px) {
  .kpi-strip {
    grid-template-columns: repeat(2, 1fr);
    gap: 8px;
  }
}

@media (max-width: 640px) {
  .block-container {
    padding-top: 3.2rem !important;
    padding-left: 0.75rem !important;
    padding-right: 0.75rem !important;
    padding-bottom: 5.5rem !important;
  }

  /* Keep sidebar buttons (New Chat/Logout & History/Trash) side-by-side */
  [data-testid="stSidebar"] [data-testid="stHorizontalBlock"] {
    flex-direction: row !important;
    flex-wrap: nowrap !important;
    align-items: center !important;
    gap: 6px !important;
  }
  [data-testid="stSidebar"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:first-child {
    flex: 1 1 auto !important;
    min-width: 0 !important;
    width: auto !important;
  }
  [data-testid="stSidebar"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child {
    flex: 0 0 auto !important;
    min-width: 48px !important;
    width: auto !important;
  }

  /* Compact Hero Header */
  .grand-hero {
    padding-bottom: 0.8rem;
    margin-bottom: 1rem;
    gap: 0.55rem;
  }
  .hero-emblem-box {
    width: 38px;
    height: 38px;
    border-radius: 10px;
  }
  .hero-title {
    font-size: 1.2rem;
  }
  .hero-sub {
    font-size: 0.72rem;
  }
  .hero-badge {
    padding: 4px 10px;
    font-size: 0.68rem;
  }

  /* Compact Welcome & Login */
  .welcome-panel {
    padding: 1.4rem 0.25rem 1.2rem 0.25rem;
  }
  .welcome-kicker-box {
    width: 58px;
    height: 58px;
    border-radius: 16px;
    margin-bottom: 0.85rem;
  }
  .welcome-panel h2 {
    font-size: 1.65rem;
    line-height: 1.2;
  }
  .welcome-panel p {
    font-size: 0.88rem;
    margin-bottom: 1.1rem;
  }
  .prism-flow-strip {
    border-radius: 14px;
    padding: 8px 12px;
    font-size: 0.71rem;
    gap: 5px;
  }
  .auth-head {
    padding: 0.5rem 0 1rem 0;
  }
  .auth-head h3 {
    font-size: 1.5rem;
  }

  /* Maximize Chat & Card Width on Phone */
  [data-testid="stChatMessage"] {
    padding: 0.45rem 0 !important;
    gap: 0.45rem !important;
  }
  [data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]) {
    padding: 0.7rem 0.85rem !important;
    border-radius: 13px;
  }
  [data-testid="stChatMessage"] .stMarkdown p,
  [data-testid="stChatMessage"] .stMarkdown li {
    font-size: 0.89rem;
    line-height: 1.6;
  }

  /* Prevent Tables from Breaking Mobile Width */
  [data-testid="stChatMessage"] table {
    display: block;
    width: 100%;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
    font-size: 0.8rem;
  }
  [data-testid="stChatMessage"] thead th,
  [data-testid="stChatMessage"] tbody td {
    padding: 7px 10px;
  }

  /* Compact KPI Cards */
  .kpi-box {
    padding: 10px 11px;
    border-radius: 12px;
  }
  .kpi-lbl {
    font-size: 0.61rem;
  }
  .kpi-val {
    font-size: 1.22rem;
  }
  .kpi-sub {
    font-size: 0.68rem;
  }

  /* Compact Step Headers & Audit Diff Cards */
  .step-row {
    margin-top: 1rem;
    padding: 0.45rem 0.55rem;
    gap: 6px;
  }
  .step-heading {
    font-size: 0.87rem;
  }
  .step-tag {
    font-size: 0.64rem;
    padding: 2px 8px;
  }
  .diff-wrong,
  .diff-right {
    padding: 10px 12px;
    font-size: 0.82rem;
  }
  .diff-src {
    font-size: 0.68rem;
  }
}
</style>
""", unsafe_allow_html=True)

# ==========================================
# SESSION STATE INITIALIZATION
# ==========================================
if "logged_in_user" not in st.session_state:
    st.session_state.logged_in_user = None
if "user_display_name" not in st.session_state:
    st.session_state.user_display_name = ""
if "current_session_id" not in st.session_state:
    st.session_state.current_session_id = None
if "messages" not in st.session_state:
    st.session_state.messages = []


# ==========================================
# LOGIN / SIGN-UP GATE (STORED IN data/users.json)
# ==========================================
if not st.session_state.logged_in_user:
    _, mid_col, _ = st.columns([1, 1.6, 1])
    with mid_col:
        st.markdown(f"""
<div class="auth-head">
  <div class="auth-logo-wrap">{PRISM_LOGO_LG}</div>
  <h3>Welcome to TruthLens</h3>
  <p>Answers checked by two independent AIs against live sources.</p>
  <span class="auth-pill">Dual-Agent Optical Prism Verification</span>
</div>
""", unsafe_allow_html=True)

        with st.container(border=True):
            tab_login, tab_register = st.tabs(["🔐 Sign In", "✨ Create Account"])

            with tab_login:
                with st.form("login_form", clear_on_submit=False):
                    login_user = st.text_input("Username", placeholder="Enter your username")
                    login_pass = st.text_input("Password", type="password", placeholder="Enter your password")
                    login_submit = st.form_submit_button("Sign In", type="primary", use_container_width=True)

                if login_submit:
                    ok, record, msg_text = authenticate_user(login_user, login_pass)
                    if ok:
                        st.session_state.logged_in_user = record["username"]
                        st.session_state.user_display_name = record.get("full_name", record["username"])
                        st.session_state.current_session_id = None
                        st.session_state.messages = []
                        st.rerun()
                    else:
                        st.error(msg_text)

            with tab_register:
                with st.form("register_form", clear_on_submit=False):
                    reg_name = st.text_input("Full Name", placeholder="e.g., Ranjithkumar")
                    reg_user = st.text_input("Choose Username", placeholder="e.g., ranjith (no spaces)")
                    reg_pass = st.text_input("Choose Password", type="password", placeholder="Minimum 4 characters")
                    reg_pass2 = st.text_input("Confirm Password", type="password", placeholder="Re-enter password")
                    reg_submit = st.form_submit_button("Create Account", type="primary", use_container_width=True)

                if reg_submit:
                    if reg_pass != reg_pass2:
                        st.error("Passwords do not match.")
                    else:
                        ok, msg_text = register_user(reg_user, reg_pass, full_name=reg_name)
                        if ok:
                            st.success(f"{msg_text} Switch to the Sign In tab to log in.")
                        else:
                            st.error(msg_text)
    st.stop()


# ==========================================
# GRAND HERO HEADER (AUTHENTICATED WORKSPACE)
# ==========================================
st.markdown(f"""
<div class="grand-hero">
  <div class="hero-left">
    <div class="hero-emblem-box">{PRISM_LOGO_MD}</div>
    <div>
      <p class="hero-title">TruthLens</p>
      <p class="hero-sub">Independent dual-agent fact verification</p>
    </div>
  </div>
  <div class="hero-badge"><span class="live-dot"></span>Live verification</div>
</div>
""", unsafe_allow_html=True)

# ==========================================
# SIDEBAR CONTROLS + JSON CHAT HISTORY
# ==========================================
with st.sidebar:
    st.markdown(f"""
<div class="sidebar-brand">
  <div class="sidebar-brand-icon">{PRISM_LOGO_SM}</div>
  <div>
    <p class="sidebar-brand-title">TruthLens</p>
    <p class="sidebar-brand-sub">Verified answers</p>
  </div>
</div>
""", unsafe_allow_html=True)

    safe_display = html.escape(st.session_state.user_display_name)
    st.markdown(
        f'<div class="user-pill"><span>👤 {safe_display}</span><span class="user-online-tag">● Online</span></div>',
        unsafe_allow_html=True
    )

    btn_c1, btn_c2 = st.columns([2, 1])
    with btn_c1:
        if st.button("+ New Chat", use_container_width=True, type="primary"):
            st.session_state.current_session_id = None
            st.session_state.messages = []
            st.rerun()
    with btn_c2:
        if st.button("Logout", use_container_width=True):
            st.session_state.logged_in_user = None
            st.session_state.user_display_name = ""
            st.session_state.current_session_id = None
            st.session_state.messages = []
            st.rerun()

    st.divider()
    st.markdown("##### Modes")

    study_mode = st.toggle(
        "Exam / Study Mode",
        value=False,
        help="Formats answers for university exam marks and activates the Stage 4 Academic Logic & Proof Gate."
    )
    marks_choice = "12 Marks"
    if study_mode:
        marks_choice = st.selectbox(
            "Target Marks",
            ["2 Marks", "5 Marks", "8 Marks", "12 Marks", "16 Marks"],
            index=3
        )
        st.caption("Exam Mode ON: Stage 4 Academic Proof & Logic Gate is active.")

    st.divider()
    st.markdown("##### History")
    saved_sessions = get_user_sessions(st.session_state.logged_in_user)
    if not saved_sessions:
        st.caption("No saved conversations yet.")
    else:
        for sess in saved_sessions[:20]:
            sid = sess["session_id"]
            is_active = sid == st.session_state.current_session_id
            label = f"💬 {sess['title']}" if not is_active else f"▶ {sess['title']}"
            h_col1, h_col2 = st.columns([4.5, 1])
            with h_col1:
                if st.button(label, key=f"open_{sid}", use_container_width=True):
                    st.session_state.current_session_id = sid
                    st.session_state.messages = get_session_messages(st.session_state.logged_in_user, sid)
                    st.rerun()
            with h_col2:
                if st.button("🗑️", key=f"del_{sid}", use_container_width=True):
                    delete_session(st.session_state.logged_in_user, sid)
                    if st.session_state.current_session_id == sid:
                        st.session_state.current_session_id = None
                        st.session_state.messages = []
                    st.rerun()

    st.divider()

    with st.expander("Active Models"):
        st.caption(f"**Stage 1 (Agent 1):** `{DECISION_AGENT_MODELS[0]}`")
        st.caption(f"**Stage 2 (Agent 2):** `{VERIFIER_GROQ_MODELS[0]}`")
        st.caption(f"**Stage 3 (Arbiter):** `{ARBITER_GROQ_MODELS[0]}`")
        st.caption(f"**Stage 4 (Exam Gate):** `{VERIFIER_GROQ_MODELS[0]}` (Exam Mode only)")


# ==========================================
# GRAND 3-STEP ASSISTANT RESPONSE RENDERER
# ==========================================
def render_assistant_message(msg, turn_index):
    verifications = msg["verifications"]
    missing_essentials = msg.get("missing_essentials", [])
    gate_report = msg.get("gate_report") or {}
    evidence = msg.get("evidence", [])
    trust_score, supported, refuted = compute_trust_metrics(verifications)

    trust_color = "#059669" if trust_score >= 80 else ("#d97706" if trust_score >= 50 else "#e11d48")
    mistake_color = "#e11d48" if refuted > 0 else "#059669"

    gate_skipped = gate_report.get("skipped", False)
    if gate_skipped:
        gate_val = "3-Stage"
        gate_sub = "Exam Mode only"
        gate_color = "#475569"
    elif gate_report.get("passed_first_try", True):
        gate_val = "Verified"
        gate_sub = "Passed Exam Gate"
        gate_color = "#059669"
    else:
        fixed_cnt = len(gate_report.get("issues_fixed", []))
        gate_val = f"Repaired ({fixed_cnt})"
        gate_sub = "Fixed by Exam Gate"
        gate_color = "#d97706"

    if msg.get("study_tag"):
        st.markdown(
            f'<span class="study-chip">🎓 Exam Mode: {html.escape(msg["study_tag"])} · Stage 4 Active</span>',
            unsafe_allow_html=True
        )

    pips_html = ""
    if verifications:
        pip_spans = "".join(
            '<span class="kpi-pip-ok"></span>' if v.get("status") == "SUPPORTED" else '<span class="kpi-pip-bad"></span>'
            for v in verifications[:12]
        )
        pips_html = f'<div class="kpi-pips">{pip_spans}</div>'

    issues_sub = "Fixed in final" if refuted > 0 else "No issues"

    st.markdown(f"""
<div class="kpi-strip">
  <div class="kpi-box">
    <div class="kpi-lbl">Trust Score</div>
    <div class="kpi-val" style="color:{trust_color};">{trust_score}%</div>
    <div class="kpi-bar-track"><div style="width:{trust_score}%; height:100%; background:{trust_color}; border-radius:999px;"></div></div>
  </div>
  <div class="kpi-box">
    <div class="kpi-lbl">Claims Checked</div>
    <div class="kpi-val">{supported}<span style="font-size:0.9rem; color:#94a3b8; font-weight:600;">/{len(verifications)}</span></div>
    {pips_html if pips_html else '<div class="kpi-sub">Confirmed</div>'}
  </div>
  <div class="kpi-box">
    <div class="kpi-lbl">Issues Corrected</div>
    <div class="kpi-val" style="color:{mistake_color};">{refuted}</div>
    <div class="kpi-sub">{issues_sub}</div>
  </div>
  <div class="kpi-box">
    <div class="kpi-lbl">Exam Gate</div>
    <div class="kpi-val" style="font-size:1.05rem; color:{gate_color}; margin-top:6px;">{gate_val}</div>
    <div class="kpi-sub">{gate_sub}</div>
  </div>
</div>
""", unsafe_allow_html=True)

    st.markdown("""
<div class="step-row">
  <div class="step-left">
    <span class="step-num num-slate">STEP 01</span>
    <span class="step-heading">Initial Draft</span>
  </div>
  <span class="step-tag">Gemini · From memory</span>
</div>
""", unsafe_allow_html=True)

    draft_text = msg["draft_text"] or ""
    draft_box = st.container(height=260, border=True) if len(draft_text) > 700 else st.container(border=True)
    with draft_box:
        st.markdown(draft_text)

    caught = [v for v in verifications if v.get("status") != "SUPPORTED"]
    step2_badge = "num-rose" if caught else "num-green"
    st.markdown(f"""
<div class="step-row">
  <div class="step-left">
    <span class="step-num {step2_badge}">STEP 02</span>
    <span class="step-heading">Independent Audit · {len(caught)} issue(s) found</span>
  </div>
  <span class="step-tag">Live sources</span>
</div>
""", unsafe_allow_html=True)

    if caught:
        for idx, h in enumerate(caught, 1):
            err_type = html.escape(str(h.get("error_type") or "Hallucination"))
            claim_safe = html.escape(str(h.get("claim", "")))
            corr_safe = html.escape(str(h.get("correction") or "Contradicted by retrieved evidence."))
            src_safe = html.escape(str(h.get("source_matched", "Ground-Truth")))
            quote_safe = html.escape(str(h.get("evidence_quote", "")))

            st.markdown(f"""
<div class="diff-card">
  <div class="diff-wrong">
    <strong>❌ Issue #{idx} in draft:</strong>
    <span class="err-pill">{err_type}</span><br>
    {claim_safe}
  </div>
  <div class="diff-right">
    <strong>✅ Correction:</strong> {corr_safe}
    <span class="diff-src">🔍 Source: {src_safe} — {quote_safe}</span>
  </div>
</div>
""", unsafe_allow_html=True)
    else:
        st.markdown(
            '<div class="clean-verified-banner">✅ No factual errors found in the draft.</div>',
            unsafe_allow_html=True
        )

    if missing_essentials:
        st.caption(f"**Missing Concepts Added by Auditor:** {', '.join(missing_essentials)}")

    if not gate_skipped and not gate_report.get("passed_first_try", True) and gate_report.get("issues_fixed"):
        st.caption(f"**Exam Gate Repairs:** {'; '.join(gate_report['issues_fixed'])}")

    step3_title = (
        "Verified Answer · Exam Gate Approved"
        if not gate_skipped
        else "Verified Answer"
    )
    st.markdown(f"""
<div class="step-row">
  <div class="step-left">
    <span class="step-num num-royal">STEP 03</span>
    <span class="step-heading">{step3_title}</span>
  </div>
  <span class="step-tag">Final</span>
</div>
<div class="verified-accent-bar"></div>
""", unsafe_allow_html=True)

    with st.container(border=True):
        st.markdown(msg["final_verified_answer"])

    col_a, col_b, col_c = st.columns([2, 2, 1.5])
    with col_a:
        with st.expander(f"📋 Claim-by-Claim Log ({len(verifications)})", expanded=False):
            for idx, item in enumerate(verifications, 1):
                is_ok = item.get("status") == "SUPPORTED"
                dot = "🟢" if is_ok else "🔴"
                st.markdown(f"**{dot} #{idx}:** {item.get('claim')}")
                st.caption(f"{item.get('source_matched', 'Ground-Truth')} — {item.get('evidence_quote')}")
    with col_b:
        with st.expander(f"🌐 Verified Sources ({len(evidence)})", expanded=False):
            for ev in evidence:
                url = ev.get("url", "#")
                if url and url.startswith("http"):
                    st.markdown(f"- [{ev['source']}]({url})")
                else:
                    st.markdown(f"- **{ev['source']}**")
    with col_c:
        if gate_skipped:
            gate_summary = "Skipped (Normal 3-Stage Mode)"
        elif gate_report.get("passed_first_try", True):
            gate_summary = "Passed on first try (Exam Mode)"
        else:
            gate_summary = f"Auto-repaired {len(gate_report.get('issues_fixed', []))} defect(s)"
        report_text = (
            f"QUERY: {msg['query']}\n"
            f"PIPELINE: {msg['pipeline_trace']}\n"
            f"TRUST SCORE: {trust_score}% ({supported}/{len(verifications)} supported, {refuted} refuted)\n"
            f"STAGE 4 EXAM GATE: {gate_summary}\n\n"
            f"--- STEP 1: AGENT 1 FULL UNVERIFIED ANSWER ---\n{msg['draft_text']}\n\n"
            f"--- STEP 3: FINAL VERIFIED ANSWER ---\n{msg['final_verified_answer']}\n"
        )
        sid_tag = st.session_state.current_session_id or "new"
        st.download_button(
            label="📥 Download (.txt)",
            data=report_text,
            file_name=f"truthlens_report_q{turn_index + 1}.txt",
            mime="text/plain",
            key=f"dl_btn_{sid_tag}_{turn_index}",
            use_container_width=True
        )


# ==========================================
# GRAND WELCOME SHOWCASE
# ==========================================
selected_prompt = None
if not st.session_state.messages:
    st.markdown(f"""
<div class="welcome-panel">
  <div class="welcome-kicker-box">{PRISM_LOGO_LG}</div>
  <h2>What would you like to <span>verify?</span></h2>
  <p>Ask anything. A second AI fact-checks the answer against live sources before it reaches you.</p>
  <div class="prism-flow-strip">
    <span>01 · Initial Draft</span>
    <span class="prism-flow-arrow">→</span>
    <span>02 · Live Evidence Audit</span>
    <span class="prism-flow-arrow">→</span>
    <span>03 · Verified Answer</span>
  </div>
</div>
""", unsafe_allow_html=True)


# ==========================================
# CHAT HISTORY DISPLAY
# ==========================================
assistant_counter = 0
for msg in st.session_state.messages:
    avatar = "👤" if msg["role"] == "user" else "🔷"
    with st.chat_message(msg["role"], avatar=avatar):
        if msg["role"] == "user":
            st.markdown(msg["content"])
        else:
            render_assistant_message(msg, assistant_counter)
            assistant_counter += 1

# ==========================================
# PIPELINE EXECUTION (UNCHANGED + AUTO-SAVE TO JSON)
# ==========================================
user_query = st.chat_input("Ask anything. It is verified before you see it.") or selected_prompt

if user_query:
    t_start = time.perf_counter()
    recent_turns = []
    for m in st.session_state.messages[-6:]:
        if m["role"] == "user":
            recent_turns.append(f"User Question: {m['content']}")
        else:
            recent_turns.append(f"Assistant Verified Answer: {m['final_verified_answer'][:600]}")
    recent_history = "\n".join(recent_turns)

    st.session_state.messages.append({"role": "user", "content": user_query})
    with st.chat_message("user", avatar="👤"):
        st.markdown(user_query)

    with st.chat_message("assistant", avatar="🔷"):
        status_label = (
            "Verifying with Exam Gate..."
            if study_mode
            else "Verifying your answer..."
        )
        with st.status(status_label, expanded=True) as status_box:
            st.write("**Step 1** · Drafting the answer...")
            decision_output = run_decision_agent(
                user_query,
                inject_hallucination=False,
                chat_history=recent_history,
                study_mode=study_mode,
                marks_choice=marks_choice
            )
            draft_text = decision_output.get("draft_response", "")
            claims = decision_output.get("atomic_claims", [])
            planned_queries = decision_output.get("search_queries", [])

            st.write("**Step 2** · Gathering live evidence and auditing claims...")
            followup_phrases = ("same question", "explain again", "answer again", "repeat", "retry", "in detail")
            prev_user_qs = [m["content"] for m in st.session_state.messages[:-1] if m["role"] == "user"]
            if prev_user_qs and (len(user_query.split()) <= 6 and any(p in user_query.lower() for p in followup_phrases)):
                search_topic = prev_user_qs[-1]
            else:
                search_topic = user_query

            evidence = fetch_evidence_for_claims(
                claims,
                search_topic,
                custom_context="",
                search_queries=planned_queries
            )
            audit_output = run_verification_agent(
                claims,
                evidence,
                user_query=user_query,
                draft_response=draft_text
            )
            verifications = audit_output.get("verifications", [])
            missing_essentials = audit_output.get("missing_essentials", [])
            followup_queries = audit_output.get("followup_queries", [])

            if followup_queries or any(v.get("status") != "SUPPORTED" for v in verifications):
                st.write("**Step 2b** · Looking deeper for missing facts...")
                followup_ev = fetch_followup_evidence(verifications, followup_queries=followup_queries)
                seen_keys = {ev["source"] + ev["content"][:60] for ev in evidence}
                fresh_ev = [
                    fev for fev in followup_ev
                    if (fev["source"] + fev["content"][:60]) not in seen_keys
                ]
                if fresh_ev:
                    evidence = evidence[:1] + fresh_ev + evidence[1:]

            st.write("**Step 3** · Writing the verified answer...")
            draft_final_answer, arbiter_used = synthesize_verified_response(
                user_query,
                draft_text,
                verifications,
                evidence,
                chat_history=recent_history,
                study_mode=study_mode,
                marks_choice=marks_choice,
                missing_essentials=missing_essentials
            )

            if study_mode:
                st.write("**Step 4** · Running the exam gate...")
                final_verified_answer, gate_report = run_post_synthesis_gate(
                    user_query,
                    draft_final_answer,
                    verifications,
                    evidence
                )
                gate_report["skipped"] = False
            else:
                final_verified_answer = draft_final_answer
                gate_report = {"skipped": True, "passed_first_try": True, "issues_fixed": []}

            total_time = time.perf_counter() - t_start
            pipeline_trace = f"{decision_output.get('model_used')} → {audit_output.get('model_used')} → {arbiter_used}"
            status_box.update(label=f"Verification Complete ({total_time:.1f}s)", state="complete", expanded=False)

        assistant_msg = {
            "role": "assistant",
            "query": user_query,
            "draft_text": draft_text,
            "verifications": verifications,
            "missing_essentials": missing_essentials,
            "gate_report": gate_report,
            "evidence": evidence,
            "final_verified_answer": final_verified_answer,
            "pipeline_trace": pipeline_trace,
            "study_tag": marks_choice if study_mode else None
        }
        st.session_state.messages.append(assistant_msg)

        # Auto-save complete conversation to data/chat_history.json
        st.session_state.current_session_id = save_session(
            st.session_state.logged_in_user,
            st.session_state.current_session_id,
            user_query,
            st.session_state.messages
        )
        st.rerun()