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
    page_icon="✻",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ==========================================
# WARM MINIMAL THEME (Claude-inspired)
# ==========================================
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Source+Serif+4:wght@400;500;600&display=swap');
:root{--bg:#faf9f5;--side:#f0eee6;--card:#ffffff;--line:#e8e6dc;--ink:#141413;--mute:#73726c;--clay:#c96442;--clay2:#d97757;--tint:#f5e6df;}
html, body, [class*="css"]{font-family:'Inter',-apple-system,sans-serif;color:var(--ink);}
#MainMenu,
[data-testid="stMainMenu"],
footer,
[data-testid="stFooter"],
[data-testid="stToolbar"],
[data-testid="stDecoration"],
[data-testid="stStatusWidget"],
[data-testid="stAppDeployButton"],
.stDeployButton,
[class*="viewerBadge"],
[data-testid="manage-app-button"] {
    visibility: hidden !important;
    display: none !important;
}
[data-testid="stAppViewContainer"]{background:var(--bg);}
[data-testid="stHeader"]{background:transparent !important;}
.block-container{max-width:820px;padding-top:2.2rem !important;padding-bottom:6rem;}
[data-testid="stSidebar"]{background:var(--side);border-right:1px solid var(--line);}
[data-testid="stSidebar"] .block-container{padding-top:1.4rem !important;}
[data-testid="stSidebar"] h5{font-family:'Source Serif 4',serif;font-weight:500;color:var(--ink);font-size:1rem;}

/* Brand + user */
.sidebar-brand{padding:.2rem .2rem .9rem .2rem;margin-bottom:.6rem;}
.sidebar-brand-title{font-family:'Source Serif 4',serif;font-size:1.35rem;font-weight:500;color:var(--ink);margin:0;}
.sidebar-brand-sub{font-size:.72rem;color:var(--mute);margin:2px 0 0 0;}
.user-pill{display:flex;align-items:center;justify-content:space-between;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:8px 12px;margin-bottom:.75rem;font-size:.82rem;font-weight:500;}

/* Buttons */
.stButton > button[kind="primary"]{background:var(--clay);color:#fff;border:none;border-radius:10px;font-weight:500;padding:.55rem 1rem;transition:background .15s ease;}
.stButton > button[kind="primary"]:hover{background:#b5573a;color:#fff;}
.stButton > button[kind="secondary"]{background:var(--card);color:var(--ink);border:1px solid var(--line);border-radius:10px;font-weight:500;font-size:.85rem;transition:all .15s ease;}
.stButton > button[kind="secondary"]:hover{border-color:var(--clay2);color:var(--clay);background:#fffaf7;}
[data-testid="stDownloadButton"] button{border-radius:10px;border:1px solid var(--line);font-weight:500;}
[data-testid="stDownloadButton"] button:hover{border-color:var(--clay2);color:var(--clay);}

/* Inputs, tabs */
[data-baseweb="input"], [data-baseweb="base-input"], [data-baseweb="select"] > div{border-radius:10px !important;}
[data-baseweb="input"]:focus-within{border-color:var(--clay2) !important;box-shadow:0 0 0 3px rgba(217,119,87,.18) !important;}
[data-baseweb="tab-list"]{gap:4px;background:var(--side);padding:4px;border-radius:12px;}
[data-baseweb="tab"]{border-radius:9px !important;font-weight:500;height:2.4rem;z-index:1;}
[data-baseweb="tab-highlight"]{background:#fff !important;border-radius:9px !important;height:100% !important;box-shadow:0 1px 4px rgba(20,20,19,.1);z-index:0;}
[data-baseweb="tab-border"]{display:none;}
[data-testid="stChatInput"]{border-radius:22px;border:1px solid var(--line);background:#fff;box-shadow:0 4px 24px rgba(20,20,19,.07);}
[data-testid="stChatInput"]:focus-within{border-color:var(--clay2);}
[data-testid="stExpander"]{border:1px solid var(--line);border-radius:12px;background:var(--card);}

/* Header */
.grand-hero{display:flex;align-items:center;justify-content:space-between;gap:1rem;padding:0 0 1rem 0;margin-bottom:1.4rem;border-bottom:1px solid var(--line);}
.hero-left{display:flex;align-items:center;gap:12px;}
.hero-emblem{font-size:1.9rem;line-height:1;color:var(--clay2);}
.hero-title{font-family:'Source Serif 4',serif;font-size:1.55rem;font-weight:500;margin:0;color:var(--ink);line-height:1.1;}
.hero-sub{font-size:.8rem;color:var(--mute);margin:3px 0 0 0;}
.hero-badge{display:inline-flex;align-items:center;gap:8px;border:1px solid var(--line);background:var(--card);padding:6px 13px;border-radius:999px;font-size:.75rem;font-weight:500;color:var(--mute);}
.live-dot{width:7px;height:7px;border-radius:50%;background:#3d9a6b;display:inline-block;}

/* Chat */
[data-testid="stChatMessage"]{background:transparent;border:none;padding:.9rem .2rem;margin-bottom:.4rem;}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]){background:var(--side);border-radius:16px;padding:.9rem 1.1rem;}
[data-testid="stChatMessage"] .stMarkdown h1, [data-testid="stChatMessage"] .stMarkdown h2, [data-testid="stChatMessage"] .stMarkdown h3{font-family:'Source Serif 4',serif !important;color:var(--ink) !important;font-weight:500 !important;}
[data-testid="stChatMessage"] .stMarkdown h1{font-size:1.35rem !important;margin:1rem 0 .4rem !important;}
[data-testid="stChatMessage"] .stMarkdown h2{font-size:1.2rem !important;margin:1rem 0 .4rem !important;}
[data-testid="stChatMessage"] .stMarkdown h3{font-size:1.05rem !important;margin:.8rem 0 .3rem !important;}
[data-testid="stChatMessage"] .stMarkdown p, [data-testid="stChatMessage"] .stMarkdown li{font-size:.95rem;line-height:1.7;color:#2b2a27;}
[data-testid="stChatMessage"] table{width:100%;border-collapse:separate;border-spacing:0;border:1px solid var(--line);border-radius:10px;overflow:hidden;margin:.7rem 0;font-size:.86rem;}
[data-testid="stChatMessage"] thead th{background:var(--side);font-weight:600;text-align:left;padding:9px 12px;border-bottom:1px solid var(--line);}
[data-testid="stChatMessage"] tbody td{padding:8px 12px;border-bottom:1px solid #f0eee6;}

/* KPI */
.kpi-strip{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-bottom:1.2rem;}
@media (max-width:768px){.kpi-strip{grid-template-columns:repeat(2,1fr);}}
.kpi-box{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px;}
.kpi-lbl{font-size:.68rem;font-weight:600;text-transform:uppercase;letter-spacing:.07em;color:var(--mute);}
.kpi-val{font-family:'Source Serif 4',serif;font-size:1.55rem;font-weight:500;color:var(--ink);margin-top:2px;line-height:1.2;}
.kpi-sub{font-size:.73rem;color:var(--mute);margin-top:2px;}
.kpi-bar-track{width:100%;height:4px;background:#efece0;border-radius:999px;margin-top:7px;overflow:hidden;}
.study-chip{display:inline-block;margin-bottom:10px;padding:3px 12px;border-radius:999px;background:var(--tint);color:var(--clay);font-size:.75rem;font-weight:500;}

/* Steps */
.step-row{display:flex;align-items:center;justify-content:space-between;margin-top:1.2rem;margin-bottom:.5rem;padding-bottom:.4rem;border-bottom:1px solid var(--line);}
.step-left{display:flex;align-items:center;gap:10px;}
.step-num{font-size:.68rem;font-weight:700;padding:3px 9px;border-radius:6px;letter-spacing:.06em;}
.num-slate{background:#ece9df;color:#5a5850;}
.num-rose{background:#fbe4e1;color:#b13a2c;}
.num-green{background:#e0f1e6;color:#26734a;}
.num-royal{background:var(--clay);color:#fff;}
.step-heading{font-family:'Source Serif 4',serif;font-size:1.02rem;font-weight:500;color:var(--ink);}
.step-tag{font-size:.72rem;color:var(--mute);border:1px solid var(--line);padding:2px 10px;border-radius:999px;background:var(--card);}

/* Audit */
.diff-card{border:1px solid var(--line);border-radius:12px;overflow:hidden;margin-bottom:10px;background:var(--card);}
.diff-wrong{background:#fdf3f1;padding:11px 15px;border-bottom:1px solid #f4dcd7;border-left:3px solid #c0412f;font-size:.87rem;line-height:1.55;color:#4a1d16;}
.diff-right{background:#f3f9f5;padding:11px 15px;border-left:3px solid #3d9a6b;font-size:.87rem;line-height:1.55;color:#143d29;}
.err-pill{display:inline-block;background:#c0412f;color:#fff;font-size:.65rem;font-weight:600;padding:2px 8px;border-radius:999px;margin-left:8px;vertical-align:middle;}
.diff-src{display:block;margin-top:6px;font-size:.76rem;color:var(--mute);}
.clean-verified-banner{background:#f3f9f5;border:1px solid #cfe7d8;color:#1f6b45;border-radius:10px;padding:10px 15px;font-size:.87rem;font-weight:500;margin-bottom:10px;}
.verified-accent-bar{height:3px;border-radius:999px;background:var(--clay2);margin-bottom:8px;width:56px;}

/* Welcome */
.welcome-panel{text-align:center;padding:3.2rem 1rem 1.6rem 1rem;}
.welcome-kicker{display:block;font-size:2.2rem;color:var(--clay2);margin-bottom:.6rem;line-height:1;}
.welcome-panel h2{font-family:'Source Serif 4',serif;font-size:2.3rem;font-weight:500;color:var(--ink);margin:0 0 .6rem 0;letter-spacing:-.01em;}
.welcome-panel p{font-size:.97rem;color:var(--mute);max-width:520px;margin:0 auto 1.4rem auto;line-height:1.65;}
.prompt-card-meta{background:var(--card);border:1px solid var(--line) !important;border-radius:14px;padding:1rem 1.1rem .7rem 1.1rem;margin-bottom:.5rem;transition:all .2s ease;}
.prompt-card-meta:hover{border-color:var(--clay2) !important;box-shadow:0 6px 18px rgba(20,20,19,.07);}
.prompt-card-title{font-family:'Source Serif 4',serif;font-size:1rem;font-weight:500;margin:0 0 4px 0;}
.prompt-card-desc{font-size:.79rem;color:var(--mute);margin:0;line-height:1.5;}

/* Login */
.auth-head{text-align:center;padding:2rem 0 1.4rem 0;}
.auth-head .mark{font-size:2.4rem;color:var(--clay2);line-height:1;}
.auth-head h3{font-family:'Source Serif 4',serif;font-size:2rem;font-weight:500;margin:.4rem 0 .35rem 0;}
.auth-head p{margin:0;color:var(--mute);font-size:.92rem;}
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
        st.markdown("""
        <div class="auth-head">
          <div class="mark">✻</div>
          <h3>Welcome to TruthLens</h3>
          <p>Answers checked by two independent AIs.</p>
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
st.markdown("""
<div class="grand-hero">
  <div class="hero-left">
    <div class="hero-emblem">✻</div>
    <div>
      <p class="hero-title">TruthLens</p>
      <p class="hero-sub">Answers checked by two AIs</p>
    </div>
  </div>
  <div class="hero-badge"><span class="live-dot"></span>Live verification</div>
</div>
""", unsafe_allow_html=True)

# ==========================================
# SIDEBAR CONTROLS + JSON CHAT HISTORY
# ==========================================
with st.sidebar:
    st.markdown("""
    <div class="sidebar-brand">
      <p class="sidebar-brand-title">✻ TruthLens</p>
      <p class="sidebar-brand-sub">Verified answers</p>
    </div>
    """, unsafe_allow_html=True)

    safe_display = html.escape(st.session_state.user_display_name)
    st.markdown(f'<div class="user-pill"><span>👤 {safe_display}</span><span style="color:#059669; font-size:0.72rem;">● Online</span></div>', unsafe_allow_html=True)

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
        st.markdown(f'<span class="study-chip">🎓 Exam Mode: {html.escape(msg["study_tag"])} · Stage 4 Active</span>', unsafe_allow_html=True)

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
        <div class="kpi-sub">Confirmed</div>
      </div>
      <div class="kpi-box">
        <div class="kpi-lbl">Issues Corrected</div>
        <div class="kpi-val" style="color:{mistake_color};">{refuted}</div>
        <div class="kpi-sub">{"Fixed in final" if refuted > 0 else "No issues"}</div>
      </div>
      <div class="kpi-box">
        <div class="kpi-lbl">Exam Gate</div>
        <div class="kpi-val" style="font-size:1.08rem; color:{gate_color}; margin-top:6px;">{gate_val}</div>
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
    st.markdown("""
    <div class="welcome-panel">
      <span class="welcome-kicker">✻</span>
      <h2>What would you like to verify?</h2>
      <p>Ask anything. A second AI fact-checks the answer against live sources before it reaches you.</p>
    </div>
    """, unsafe_allow_html=True)

    
         
       
# ==========================================
# CHAT HISTORY DISPLAY
# ==========================================
assistant_counter = 0
for msg in st.session_state.messages:
    avatar = "👤" if msg["role"] == "user" else "🔎"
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

    with st.chat_message("assistant", avatar="🔎"):
        status_label = (
            "Verifying with Exam Gate..."
            if study_mode
            else "Verifying your answer..."
        )
        with st.status(status_label, expanded=True) as status_box:
            st.write("**Step 1** · Drafting the answer...")
            decision_output = run_decision_agent(
                user_query,
                inject_hallucination=stress_mode,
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
                custom_context=custom_context,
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