import os
import streamlit as st

def _get_secret(key_name, default=""):
    try:
        if key_name in st.secrets:
            return st.secrets[key_name]
    except Exception:
        pass
    return os.getenv(key_name, default)

GEMINI_API_KEY = _get_secret("GEMINI_API_KEY")
GROQ_API_KEY = _get_secret("GROQ_API_KEY")

DECISION_AGENT_MODELS = ["gemini-3.5-flash", "gemini-3.5-flash-lite"]
VERIFIER_GROQ_MODELS = ["openai/gpt-oss-120b", "llama-3.3-70b-versatile"]
ARBITER_GROQ_MODELS = ["llama-3.3-70b-versatile", "openai/gpt-oss-120b"]