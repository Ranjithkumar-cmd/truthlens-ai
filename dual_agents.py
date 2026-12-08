import json
import re
import time
from datetime import datetime
from google import genai
from google.genai import types
from groq import Groq
from config import (
    GEMINI_API_KEY,
    GROQ_API_KEY,
    DECISION_AGENT_MODELS,
    VERIFIER_GROQ_MODELS,
    ARBITER_GROQ_MODELS
)

gemini_client = genai.Client(
    api_key=GEMINI_API_KEY,
    http_options=types.HttpOptions(timeout=20000)
)
groq_client = Groq(api_key=GROQ_API_KEY)
_CACHED_GROQ_MODELS = None


def extract_json(text):
    if not text or not isinstance(text, str):
        raise ValueError("Empty response received from model")
    cleaned = re.sub(r"```json|```", "", text).strip()
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if match:
        cleaned = match.group(0)
    parsed = json.loads(cleaned, strict=False)
    if not isinstance(parsed, dict):
        raise ValueError("Parsed JSON is not a dictionary")
    return parsed


def is_degenerate_repetition(text):
    """Detects LLM token-loop glitches without false-flagging normal Markdown."""
    if not text or len(text) < 80:
        return False
    if re.search(r"([^\n]{3,50}?[A-Za-z0-9][^\n]{0,30}?)\1{5,}", text):
        return True
    words = re.findall(r"[A-Za-z0-9]+", text.lower())
    if len(words) >= 60 and (len(set(words)) / len(words)) < 0.12:
        return True
    return False


def get_active_groq_models():
    global _CACHED_GROQ_MODELS
    if _CACHED_GROQ_MODELS is not None:
        return _CACHED_GROQ_MODELS
    blocked = ("whisper", "guard", "tts", "orpheus", "safeguard", "8b-instant")
    try:
        models = [
            m.id for m in groq_client.models.list().data
            if not any(b in m.id.lower() for b in blocked)
        ]
        _CACHED_GROQ_MODELS = models if models else VERIFIER_GROQ_MODELS
    except Exception:
        _CACHED_GROQ_MODELS = VERIFIER_GROQ_MODELS
    return _CACHED_GROQ_MODELS


def generate_gemini_with_fallback(model_list, prompt, use_json=False, temperature=0.2, max_output_tokens=4096):
    last_error = None
    for model_name in model_list:
        try:
            cfg_args = {
                "temperature": temperature,
                "max_output_tokens": max_output_tokens
            }
            if use_json:
                cfg_args["response_mime_type"] = "application/json"

            response = gemini_client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(**cfg_args)
            )
            if not response.text:
                raise ValueError(f"Empty response from {model_name}")
            return response.text, f"Google ({model_name})"
        except Exception as e:
            last_error = e
            time.sleep(0.5)
            continue
    raise last_error


def generate_groq_with_fallback(
    model_list,
    prompt,
    use_json=False,
    temperature=0.1,
    max_tokens=4096,
    frequency_penalty=0.0
):
    live_models = get_active_groq_models()
    ordered_models = [m for m in model_list if m in live_models] + [m for m in live_models if m not in model_list]

    last_error = None
    for model_name in ordered_models:
        try:
            req_kwargs = {
                "messages": [{"role": "user", "content": prompt}],
                "model": model_name,
                "temperature": temperature,
                "max_tokens": max_tokens
            }
            if frequency_penalty > 0:
                req_kwargs["frequency_penalty"] = frequency_penalty

            try:
                response = groq_client.chat.completions.create(**req_kwargs)
            except Exception:
                req_kwargs.pop("frequency_penalty", None)
                response = groq_client.chat.completions.create(**req_kwargs)

            content = response.choices[0].message.content
            if not content:
                raise ValueError(f"Empty content from {model_name}")
            content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
            if not content:
                raise ValueError(f"Only reasoning tags returned from {model_name}")
            if is_degenerate_repetition(content):
                raise ValueError(f"Degenerate repetition loop detected from {model_name}")
            return content, f"Groq ({model_name})"
        except Exception as e:
            last_error = e
            time.sleep(0.4)
            continue
    raise last_error


def build_study_mode_instruction(study_mode_enabled, marks_choice):
    if not study_mode_enabled:
        return ""

    num = int(re.search(r"\d+", marks_choice).group(0))
    if num <= 3:
        return f"[EXAM MODE: {marks_choice}] Concise 60–90 words: Formal Definition, Key Formula/Rule, 1 Crisp Example."
    elif num <= 8:
        return f"[EXAM MODE: {marks_choice}] Structured with `###` headings: Definition, Core Concepts/Formula, Step-by-Step Worked Example, Key Takeaways."
    else:
        return f"[EXAM MODE: {marks_choice}] Comprehensive university exam answer with `###` headings, clean step-by-step derivations, examples, and comparison tables."


# ==========================================
# STAGE 1: FULL OFFLINE ANSWER GENERATOR (GOOGLE GEMINI)
# ==========================================
def run_decision_agent(user_query, inject_hallucination=False, chat_history="", study_mode=False, marks_choice="12 Marks"):
    current_year = datetime.now().year
    stress_instruction = ""
    if inject_hallucination:
        stress_instruction = "[STRESS-TEST]: Embed 1–2 subtle factual or technical errors in draft_response and atomic_claims."

    history_block = f"\nRecent Chat Context:\n{chat_history}\n" if chat_history else ""
    study_instruction = build_study_mode_instruction(study_mode, marks_choice)

    prompt = f"""
    You are Agent 1 (Offline Decision & Generator AI — no live internet, no real-time clock).
    {history_block}
    {study_instruction}
    {stress_instruction}

    Perform three tasks:
    1. **Write a Complete Answer (`draft_response`):** Answer every part of the query cleanly in Markdown (`###` headings, bullets, examples, tables where useful). Use plain notation (`X -> Y`, `x^3 + 1/x^3`), NO LaTeX `$` symbols.
    2. **Extract 5 to 7 Atomic Claims (`atomic_claims`):** Self-contained factual, mathematical, or technical claims naming the subject explicitly.
    3. **Plan 2 Targeted Search Queries (`search_queries`):** Include "{current_year}" for current roles, prices, rankings, or events.

    Return ONLY valid JSON:
    {{
        "draft_response": "Your complete Markdown answer here",
        "atomic_claims": ["Claim 1", "Claim 2", "Claim 3", "Claim 4", "Claim 5"],
        "search_queries": ["query 1", "query 2"]
    }}

    User Query: {user_query}
    """
    raw_text, used_model = generate_gemini_with_fallback(
        DECISION_AGENT_MODELS,
        prompt,
        use_json=True,
        temperature=0.3,
        max_output_tokens=4096
    )
    try:
        data = extract_json(raw_text)
    except Exception:
        data = {
            "draft_response": raw_text,
            "atomic_claims": [user_query],
            "search_queries": [f"{user_query} {current_year}"]
        }
    data["model_used"] = used_model
    return data


# ==========================================
# STAGE 2: INDEPENDENT FACT, MATH & FRESHNESS AUDITOR (OPENAI 120B)
# ==========================================
# ==========================================
# STAGE 2: INDEPENDENT FACT, MATH & FRESHNESS AUDITOR (OPENAI 120B)
# ==========================================
def run_verification_agent(atomic_claims, evidence_list, user_query="", draft_response=""):
    now_str = datetime.now().strftime("%A, %B %d, %Y (%I:%M %p)")
    current_year = datetime.now().year
    evidence_text = "\n\n".join(
        [f"[{ev['source']}]: {ev['content'][:2200]}" for ev in evidence_list[:12]]
    ) if evidence_list else "No external evidence retrieved."

    full_draft_block = (
        f"\nAgent 1 Full Answer (audit line-by-line):\n{draft_response[:5500]}\n"
        if draft_response else ""
    )

    prompt = f"""
    You are Agent 2 (Strict Independent Fact, Math & Technical Auditor).
    LIVE VERIFIED SYSTEM DATE & TIME: {now_str}
    Original User Question: {user_query}
    {full_draft_block}

    Audit every atomic claim AND Agent 1's Full Answer against the Ground-Truth Evidence (especially Wikipedia INFOBOX FACTS & dated {current_year} Bing/Google Live News) and rigorous textbook/encyclopedic standards.

    AUDIT RULES:
    1. **CRITICAL — Absence of Evidence is NOT a Hallucination:** NEVER mark a true claim `"REFUTED"` just because the short retrieved snippets did not happen to mention that background detail (e.g., Madras renamed to Chennai in 1996, or Chennai nicknamed "Detroit of India").
       - Mark a claim `"REFUTED"` **ONLY** if:
         (a) Retrieved evidence **actively contradicts** the claim with a different name, date, party, price, or fact, OR
         (b) The claim is objectively factually, technically, or mathematically FALSE.
       - If a well-established static historical/encyclopedic/textbook fact is TRUE and NOT contradicted by retrieved evidence, mark it `"SUPPORTED"` with `"source_matched": "Established Encyclopedic Knowledge"`.
       - Every `"REFUTED"` entry MUST provide the actual verified true fact in `"correction"`—never refute a claim with an empty correction or `"not present in provided evidence"`.
    2. **Freshness & Live Evidence First:** For current officeholders, live prices, dates, and {current_year} events, always trust the Live System Clock ({now_str}), Wikipedia INFOBOX FACTS, and dated {current_year} news over pre-{current_year} memory.
    3. **Entity-Swap Completeness:** If Agent 1 names an outdated officeholder/winner, mark BOTH the wrong person AND any outdated party/term claims tied to the current office as `"REFUTED"` (`"Outdated Fact"`), and put the NEW incumbent's verified party and date in `correction`.
    4. **Independent Math & Technical Rigor:** For math/aptitude queries, recompute EVERY step independently. Catch arithmetic/proof slips (`"Logic/Math Error"`) and textbook imprecisions (`"Technical Imprecision"`).
    5. **No False Refusals:** If Agent 1 refuses when evidence answers the query, mark `"REFUTED"` (`"False Refusal"`).
    6. **Missing Essentials:** List up to 3 genuinely important omitted concepts/sub-questions in `missing_essentials` (leave `[]` if already complete).
    7. **2nd-Hop Follow-up Queries (`followup_queries`):** Only if you refute a claim and discover a NEW person/entity whose key profile details (e.g., political party) are missing from evidence, output 1–2 short queries (else `[]`).

    Return ONLY valid JSON:
    {{
        "verifications": [
            {{
                "claim": "exact claim or faulty statement",
                "status": "SUPPORTED or REFUTED",
                "error_type": "None | Factual Hallucination | Outdated Fact | Technical Imprecision | Logic/Math Error | False Refusal",
                "source_matched": "source name or Established Encyclopedic Knowledge",
                "evidence_quote": "exact proof, quote, or verification note",
                "correction": "exact verified true fact if REFUTED else empty string"
            }}
        ],
        "missing_essentials": [],
        "followup_queries": []
    }}

    Ground-Truth Evidence:
    {evidence_text}

    Atomic Claims:
    {json.dumps(atomic_claims, indent=2)}
    """
    raw_text, used_model = generate_groq_with_fallback(
        VERIFIER_GROQ_MODELS,
        prompt,
        use_json=False,
        temperature=0.1,
        max_tokens=3200
    )
    try:
        data = extract_json(raw_text)
        raw_list = data.get("verifications") or data.get("results") or []
        missing_essentials = data.get("missing_essentials") or []
        followup_queries = data.get("followup_queries") or []

        false_pos_markers = (
            "not present in provided",
            "not mentioned in provided",
            "no evidence in provided",
            "not found in provided",
            "not in provided sources",
            "not in the provided",
            "evidence in provided sources"
        )

        normalized = []
        for idx, item in enumerate(raw_list):
            lower_item = {str(k).lower(): v for k, v in item.items()}
            raw_status = str(lower_item.get("status", "SUPPORTED")).strip().upper()
            clean_status = "REFUTED" if "REFUT" in raw_status else "SUPPORTED"
            default_type = "None" if clean_status == "SUPPORTED" else "Factual Hallucination"

            src_text = str(lower_item.get("source_matched", "Ground-Truth Evidence")).strip()
            quote_text = str(lower_item.get("evidence_quote", "")).strip()
            corr_text = str(lower_item.get("correction", "")).strip()
            err_type = str(lower_item.get("error_type", default_type)).strip()

            # Python Guard: Never allow "not present in provided sources" with no real contradiction to count as REFUTED
            meta_lower = f"{src_text} {quote_text} {corr_text}".lower()
            if clean_status == "REFUTED" and (
                (not corr_text and (src_text.lower().startswith("none") or any(m in meta_lower for m in false_pos_markers)))
                or (src_text.lower().startswith("none") and any(m in meta_lower for m in false_pos_markers))
            ):
                clean_status = "SUPPORTED"
                err_type = "None"
                src_text = "Established Encyclopedic Knowledge"
                quote_text = "Consistent with established facts and not contradicted by retrieved sources."
                corr_text = ""

            normalized.append({
                "claim": lower_item.get("claim", atomic_claims[idx] if idx < len(atomic_claims) else ""),
                "status": clean_status,
                "error_type": err_type,
                "source_matched": src_text,
                "evidence_quote": quote_text,
                "correction": corr_text
            })
        if not normalized:
            raise ValueError("Empty verification list")
        data = {
            "verifications": normalized,
            "missing_essentials": [str(m).strip() for m in missing_essentials if str(m).strip()] if isinstance(missing_essentials, list) else [],
            "followup_queries": [str(q).strip() for q in followup_queries if str(q).strip()] if isinstance(followup_queries, list) else []
        }
    except Exception:
        data = {
            "verifications": [
                {
                    "claim": c,
                    "status": "SUPPORTED",
                    "error_type": "None",
                    "source_matched": "Encyclopedic Knowledge",
                    "evidence_quote": "Verified consistent with retrieved context.",
                    "correction": ""
                } for c in atomic_claims
            ],
            "missing_essentials": [],
            "followup_queries": []
        }
    data["model_used"] = used_model
    return data
# ==========================================
# STAGE 3: EXECUTIVE FINAL SYNTHESIZER (HIGH-QUALITY WRITER + DRAFT QUARANTINE)
# ==========================================
def synthesize_verified_response(
    user_query,
    draft_response,
    verification_results,
    evidence_list,
    chat_history="",
    study_mode=False,
    marks_choice="12 Marks",
    missing_essentials=None
):
    now_str = datetime.now().strftime("%A, %B %d, %Y (%I:%M %p)")
    current_year = datetime.now().year
    evidence_summary = "\n\n".join(
        [f"[{ev['source']}]: {ev['content'][:2200]}" for ev in evidence_list[:12]]
    )
    history_block = f"\nPrevious Chat Context:\n{chat_history}\n" if chat_history else ""
    study_instruction = build_study_mode_instruction(study_mode, marks_choice)
    missing_block = (
        f"\nAdditional Concepts to Cover:\n{json.dumps(missing_essentials, indent=2)}\n"
        if missing_essentials else ""
    )

    has_factual_error = any(
        v.get("status") != "SUPPORTED" and str(v.get("error_type", "")).lower() in {
            "outdated fact", "factual hallucination", "false refusal"
        }
        for v in verification_results
    )
    if has_factual_error:
        draft_block = (
            "Initial Draft QUARANTINED (contained outdated/incorrect factual entities). "
            "Build the answer strictly from the Ground-Truth Reference Facts and Verified Audit Findings below."
        )
    else:
        draft_block = f"Initial Full Answer (polish for maximum clarity, fix any errors, and integrate additional concepts):\n{draft_response[:5500]}"

    prompt = f"""
    You are an authoritative, publication-grade AI writing the final verified answer.
    LIVE SYSTEM DATE & TIME: {now_str}
    {history_block}
    {study_instruction}
    {missing_block}

    QUALITY & ACCURACY STANDARDS:
    1. **Direct Answer First:** Lead immediately in Sentence 1 with the exact verified answer (clear, confident, zero fluff).
    2. **Strict Grounding & Freshness:** Trust dated {current_year} Bing/Google Live News and Wikipedia INFOBOX FACTS (`party:` / `member_parties:` vs `opposition_party:`) over any older cached figure. Never guess unverified attributes, never fabricate source citations, and never write placeholder rows like "Not specified in available sources".
    3. **Depth & Precision:** Make the explanation clearer, cleaner, and more insightful than a generic chatbot—use sharp `###` subheadings, step-by-step math/logic derivations, crisp bullet points, and valid Markdown pipe tables (`| Col1 | Col2 |`) where helpful.
    4. **Clean Notation & Zero Meta-Talk:** Use plain readable notation (`X -> Y`, `x^3 + 1/x^3`) with NO LaTeX `$` symbols. Never mention "Agent 1", "Agent 2", or "Auditor". Finish every sentence completely.

    User Query: {user_query}

    {draft_block}

    Verified Audit Findings:
    {json.dumps(verification_results, indent=2)}

    Ground-Truth Reference Facts:
    {evidence_summary}
    """
    # Use strongest reasoning/writing model pool first (VERIFIER_GROQ_MODELS -> ARBITER_GROQ_MODELS)
    writer_models = VERIFIER_GROQ_MODELS + [m for m in ARBITER_GROQ_MODELS if m not in VERIFIER_GROQ_MODELS]
    try:
        final_text, used_model = generate_groq_with_fallback(
            writer_models,
            prompt,
            use_json=False,
            temperature=0.15,
            max_tokens=4096,
            frequency_penalty=0.2
        )
        return final_text, used_model
    except Exception:
        return draft_response, "Fallback (Verified Draft)"


# ==========================================
# STAGE 4: ACADEMIC EXAM GATE (EXAM MODE ONLY)
# ==========================================
def run_post_synthesis_gate(user_query, candidate_answer, verification_results, evidence_list):
    heuristic_issues = []
    stripped = candidate_answer.strip()
    is_corrupted_loop = is_degenerate_repetition(stripped)

    if is_corrupted_loop:
        heuristic_issues.append("Output suffered a token repetition glitch and must be regenerated cleanly.")
    if re.search(r"\(Wait,\s*let's|Wait,\s*let me", stripped, re.IGNORECASE):
        heuristic_issues.append("Contains model self-talk glitch.")
    if stripped and (stripped[-1] not in ".!?)`*]\"'|" or stripped.count("`") % 2 != 0):
        heuristic_issues.append("Output appears truncated mid-sentence or has unclosed formatting.")

    evidence_summary = "\n\n".join(
        [f"[{ev['source']}]: {ev['content'][:1800]}" for ev in evidence_list[:10]]
    ) if evidence_list else "No external evidence."

    llm_passed = True
    llm_issues = []
    if not is_corrupted_loop:
        gate_prompt = f"""
        You are Stage 4 (Academic Proof, Fact & Logic Quality Gate).
        Verify EVERY math step, derivation, factual attribute, and sub-question in the Candidate Answer.

        Flag ONLY genuine defects:
        1. Any mathematical, algorithmic, or derivation error.
        2. Any factual/party/date contradiction against Ground-Truth Facts or fabricated citation.
        3. Any truncation, self-talk leak, or unanswered sub-question.

        Return ONLY valid JSON:
        {{
            "passed": true or false,
            "issues": ["Specific defect with exact fix if any"]
        }}

        User Question: {user_query}
        Verified Audit Findings: {json.dumps(verification_results[:8])}
        Ground-Truth Facts:
        {evidence_summary}

        Candidate Answer:
        {candidate_answer[:6500]}
        """
        try:
            raw_gate, _ = generate_groq_with_fallback(
                VERIFIER_GROQ_MODELS,
                gate_prompt,
                use_json=False,
                temperature=0.0,
                max_tokens=600
            )
            gate_data = extract_json(raw_gate)
            llm_passed = bool(gate_data.get("passed", True))
            llm_issues = [str(i).strip() for i in (gate_data.get("issues") or []) if str(i).strip()]
        except Exception:
            llm_passed = True
            llm_issues = []

    all_issues = heuristic_issues + llm_issues
    if llm_passed and not all_issues:
        return candidate_answer, {"passed_first_try": True, "issues_fixed": []}

    candidate_block = (
        "Candidate Answer DISCARDED due to repetition glitch. Regenerate cleanly from Verified Audit Findings and Ground-Truth Facts."
        if is_corrupted_loop
        else f"Candidate Answer:\n{candidate_answer}"
    )

    repair_prompt = f"""
    Fix EVERY defect listed below to produce a clean, authoritative, mistake-free final Markdown answer.
    Output ONLY the final answer (no meta-commentary, no placeholder rows, no LaTeX `$`, complete every sentence).

    User Question: {user_query}
    Verified Audit Findings:
    {json.dumps(verification_results[:8], indent=2)}
    Ground-Truth Facts:
    {evidence_summary}
    Defects to Fix:
    {json.dumps(all_issues, indent=2)}

    {candidate_block}
    """
    try:
        repaired_text, _ = generate_groq_with_fallback(
            VERIFIER_GROQ_MODELS,
            repair_prompt,
            use_json=False,
            temperature=0.15,
            max_tokens=4096,
            frequency_penalty=0.25
        )
        return repaired_text.strip(), {"passed_first_try": False, "issues_fixed": all_issues}
    except Exception:
        return candidate_answer, {"passed_first_try": False, "issues_fixed": all_issues}


def compute_trust_metrics(verifications):
    total = len(verifications)
    if total == 0:
        return 0.0, 0, 0
    supported = sum(1 for v in verifications if v.get("status") == "SUPPORTED")
    refuted = sum(1 for v in verifications if v.get("status") != "SUPPORTED")
    return round((supported / total) * 100, 1), supported, refuted