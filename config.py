"""Small configuration helper supporting local .env and Streamlit Cloud Secrets."""
import os


def get_setting(name: str, default: str | None = None) -> str | None:
    """Read environment variables first, then Streamlit secrets, then default."""
    value = os.getenv(name)
    if value is not None and value != "":
        return value
    try:
        import streamlit as st
        value = st.secrets.get(name)
        if value is not None and str(value) != "":
            return str(value)
    except Exception:
        # Streamlit secrets are unavailable during local tests or without secrets.toml.
        pass
    return default
