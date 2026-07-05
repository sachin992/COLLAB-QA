from pathlib import Path

import pandas as pd
import streamlit as st


DLQ_PATH = Path("data/dlq/failed_calls.jsonl")


st.set_page_config(page_title="Collab-QA Observability", layout="wide")
st.title("Collab-QA Metrics Dashboard")

st.subheader("Dead Letter Queue")
if DLQ_PATH.exists() and DLQ_PATH.read_text(encoding="utf-8").strip():
    rows = [line for line in DLQ_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    frame = pd.DataFrame([__import__("json").loads(line) for line in rows])
    st.metric("DLQ Entries", len(frame))
    st.dataframe(frame)
else:
    st.info("No DLQ entries yet.")

st.subheader("Planned Charts")
st.markdown("- Latency distribution per MCP server")
st.markdown("- Success/failure rate over time")
st.markdown("- Cost per query")
