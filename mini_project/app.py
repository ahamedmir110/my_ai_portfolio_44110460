import os
import re
import pandas as pd
import streamlit as st
from groq import Groq

# ---------------------------------------------------------------------------
# Page Setup
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Server Log Incident Summarizer (AI-35)",
    page_icon="🚨",
    layout="wide",
)

st.title("🚨 Server Log Incident Summarizer")
st.caption(
    "Groups error logs, detects 15-minute spikes with Pandas, scrubs PII/tokens, "
    "and generates actionable on-call incident reports."
)

# ---------------------------------------------------------------------------
# Step 1: Secure API Key Loading & Model Configuration
# ---------------------------------------------------------------------------
MODEL_NAME = "openai/gpt-oss-20b"
REQUIRED_COLUMNS = [
    "timestamp",
    "service",
    "level",
    "status_code",
    "response_ms",
    "message",
]

api_key = None
try:
    api_key = st.secrets.get("GROQ_API_KEY")
except Exception:
    api_key = None

if not api_key:
    api_key = os.getenv("GROQ_API_KEY")

if not api_key or api_key == "your_groq_api_key_here":
    st.error(
        "Missing `GROQ_API_KEY`. Add it to `.streamlit/secrets.toml` locally "
        "or in Streamlit Community Cloud App Secrets."
    )
    st.stop()


# ---------------------------------------------------------------------------
# Step 4 Helper: PII & Secret Masking + Log Normalization
# ---------------------------------------------------------------------------
IP_PATTERN = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
TOKEN_PATTERN = re.compile(
    r"\b(?:sk|tok|api|key|secret|bearer)[_-]?[A-Za-z0-9_\-]{8,}\b",
    re.IGNORECASE,
)


def mask_sensitive_data(text: str) -> tuple[str, int]:
    """Scrubs IPs, emails, and API tokens/keys and returns (masked_text, count)."""
    total_masked = 0

    text, n_ip = IP_PATTERN.subn("[REDACTED_IP]", text)
    total_masked += n_ip

    text, n_email = EMAIL_PATTERN.subn("[REDACTED_EMAIL]", text)
    total_masked += n_email

    text, n_token = TOKEN_PATTERN.subn("[REDACTED_TOKEN]", text)
    total_masked += n_token

    return text, total_masked


def normalize_message_pattern(msg: str) -> str:
    """Normalizes variable numbers/IDs so similar error messages group cleanly."""
    masked, _ = mask_sensitive_data(str(msg))
    # Replace standalone numbers/hex IDs with <NUM> to group recurring templates
    normalized = re.sub(r"\b\d+\b", "<NUM>", masked)
    return normalized


# ---------------------------------------------------------------------------
# Step 2: CSV Upload & Validation
# ---------------------------------------------------------------------------
st.sidebar.header("1. Load Server Logs")
use_default = st.sidebar.checkbox(
    "Use sample dataset (data/server_logs.csv)", value=True
)
uploaded_file = st.sidebar.file_uploader("Or upload a custom CSV", type=["csv"])

df = None
if uploaded_file is not None:
    try:
        df = pd.read_csv(uploaded_file)
    except Exception as e:
        st.error(f"Could not read uploaded CSV file: {e}")
        st.stop()
elif use_default:
    default_path = os.path.join("data", "server_logs.csv")
    if os.path.exists(default_path):
        df = pd.read_csv(default_path)
    else:
        st.warning(
            "Default file `data/server_logs.csv` not found. Run `python generate_data.py` "
            "or upload a CSV file in the sidebar."
        )
        st.stop()
else:
    st.info("Upload a CSV file or check the box in the sidebar to load sample logs.")
    st.stop()

if df is None or df.empty:
    st.error("The loaded CSV file is empty. Please provide a CSV with log rows.")
    st.stop()

missing_cols = [col for col in REQUIRED_COLUMNS if col not in df.columns]
if missing_cols:
    st.error(
        f"Invalid CSV format. Missing required column(s): {', '.join(missing_cols)}. "
        f"Expected: {', '.join(REQUIRED_COLUMNS)}"
    )
    st.stop()

# Parse timestamps safely
df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
if df["timestamp"].isna().all():
    st.error("Could not parse any valid timestamps in the `timestamp` column.")
    st.stop()
df = df.dropna(subset=["timestamp"]).sort_values("timestamp")
df["level"] = df["level"].astype(str).str.upper().str.strip()

with st.expander("Preview Uploaded Logs (Top 15 Rows)", expanded=False):
    st.dataframe(df.head(15), use_container_width=True)

# ---------------------------------------------------------------------------
# Step 3: Pandas Analytics, 15-Min Spike Detection & Chart (No AI)
# ---------------------------------------------------------------------------
st.subheader("2. Error Spike Analysis (15-Minute Windows)")

total_rows = len(df)
error_df = df[df["level"] == "ERROR"].copy()
total_errors = len(error_df)

col1, col2, col3 = st.columns(3)
col1.metric("Total Log Rows", f"{total_rows:,}")
col2.metric("Total ERROR Rows", f"{total_errors:,}")
col3.metric(
    "Affected Services",
    f"{error_df['service'].nunique() if total_errors > 0 else 0}",
)

# Zero-error edge case handling
if total_errors == 0:
    st.success(
        "✅ No ERROR logs detected in this dataset. All services are operating normally. "
        "No AI incident summary is required."
    )
    st.stop()

# Compute error counts per service per 15-minute bucket
error_df["window_15m"] = error_df["timestamp"].dt.floor("15min")
window_counts = (
    error_df.groupby(["window_15m", "service"])
    .size()
    .reset_index(name="error_count")
)

# Detect spikes mathematically using mean + 1.5 * std (minimum threshold of 3 errors)
mean_err = window_counts["error_count"].mean()
std_err = window_counts["error_count"].std()
spike_threshold = max(3.0, mean_err + (1.5 * std_err if pd.notna(std_err) else 0))

window_counts["is_spike"] = window_counts["error_count"] >= spike_threshold
spikes_df = window_counts[window_counts["is_spike"]].sort_values(
    "error_count", ascending=False
)

# Pivot for timeline bar/line visualization with spike highlights
pivot_chart = window_counts.pivot(
    index="window_15m", columns="service", values="error_count"
).fillna(0)

st.markdown(f"**Error Timeline by Service (Spike Threshold ≥ {spike_threshold:.1f} errors / 15 min)**")
st.bar_chart(pivot_chart)

if not spikes_df.empty:
    st.warning(f"🚨 Detected **{len(spikes_df)}** error spike window(s):")
    st.dataframe(
        spikes_df.rename(
            columns={
                "window_15m": "15-Min Window",
                "service": "Service",
                "error_count": "Error Count",
                "is_spike": "Spike Flag",
            }
        ),
        use_container_width=True,
    )
else:
    st.info("No statistical 15-minute spikes crossed the threshold, though errors exist.")

# ---------------------------------------------------------------------------
# Step 4: Group Similar Errors, Mask PII/Tokens & Cap at 20 Lines
# ---------------------------------------------------------------------------
st.subheader("3. Privacy Masking & Sampled Error Patterns")

# Count total masked items across all ERROR messages
masked_messages = []
total_masked_values = 0
for raw_msg in error_df["message"].astype(str):
    cleaned, count = mask_sensitive_data(raw_msg)
    masked_messages.append(cleaned)
    total_masked_values += count

error_df["masked_message"] = masked_messages
error_df["pattern"] = error_df["message"].apply(normalize_message_pattern)

grouped_errors = (
    error_df.groupby(["service", "status_code", "pattern"])
    .agg(
        occurrences=("pattern", "count"),
        avg_response_ms=("response_ms", "mean"),
        first_seen=("timestamp", "min"),
        last_seen=("timestamp", "max"),
    )
    .reset_index()
    .sort_values("occurrences", ascending=False)
)

# CRITICAL AI RULE: Send max 20 grouped error lines to Groq, never the full log
sampled_errors = grouped_errors.head(20)

st.info(
    f"🔒 **Responsible AI Privacy Check:** Masked **{total_masked_values}** sensitive value(s) "
    f"(IP addresses, emails, API keys/tokens) using regex before sending **{len(sampled_errors)}** "
    f"grouped error pattern(s) (max 20) to Groq."
)

# ---------------------------------------------------------------------------
# Step 5: Generate Structured Incident Report via Groq
# ---------------------------------------------------------------------------
st.subheader("4. AI On-Call Incident Report")

# Format Pandas metrics & max-20 masked lines into compact context
spike_summary_lines = []
if not spikes_df.empty:
    for _, r in spikes_df.head(5).iterrows():
        spike_summary_lines.append(
            f"- {r['window_15m']} | Service: {r['service']} | Errors: {r['error_count']}"
        )
else:
    spike_summary_lines.append("- No 15-minute window exceeded the spike threshold.")

sample_log_lines = []
for idx, r in sampled_errors.iterrows():
    sample_log_lines.append(
        f"[{r['occurrences']}x] Service={r['service']} | HTTP={r['status_code']} | "
        f"AvgLatency={r['avg_response_ms']:.0f}ms | Window={r['first_seen']} to {r['last_seen']} | "
        f"Pattern: {r['pattern']}"
    )

SYSTEM_PROMPT = """You are a senior Site Reliability Engineer (SRE) writing an actionable post-incident report for an on-call engineer.
Strict Rules:
1. Base your report ONLY on the provided Pandas spike metrics and masked error log samples. Do not invent services, timestamps, or metrics.
2. Explicitly label every potential root cause as a HYPOTHESIS (never state unverified causes as confirmed facts).
3. Output strictly in the following Markdown template:

### Incident Summary
- **What Happened:** ...
- **When (Time Window):** ...
- **Affected Service(s):** ...
- **Impact:** ...

### Likely Root Causes (Hypotheses)
- **Hypothesis 1:** ...
- **Hypothesis 2:** ...

### Recommended Immediate Actions
1. ...
2. ...
3. ...
"""

USER_PROMPT = f"""Analyze these verified Pandas metrics and masked error samples (max 20 lines):

**Dataset Overview:**
- Total Logs Analyzed: {total_rows}
- Total ERROR Logs: {total_errors}
- Time Range: {df['timestamp'].min()} to {df['timestamp'].max()}

**Detected 15-Minute Error Spikes:**
{chr(10).join(spike_summary_lines)}

**Top Grouped & Masked Error Patterns (Max 20):**
{chr(10).join(sample_log_lines)}
"""

if st.button("Generate Incident Report", type="primary"):
    with st.spinner("Analyzing masked error patterns with Groq..."):
        try:
            client = Groq(api_key=api_key)
            response = client.chat.completions.create(
                model=MODEL_NAME,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": USER_PROMPT},
                ],
                temperature=0.2,
            )
            report_md = response.choices[0].message.content
            st.session_state["incident_report"] = report_md
        except Exception as api_err:
            st.error(f"Groq API call failed: {api_err}")

# ---------------------------------------------------------------------------
# Step 6: Report Preview, Download & Responsible AI Footer
# ---------------------------------------------------------------------------
if "incident_report" in st.session_state:
    st.markdown("---")
    st.markdown(st.session_state["incident_report"])
    st.download_button(
        label="⬇️ Download Incident Report (incident_report.md)",
        data=st.session_state["incident_report"],
        file_name="incident_report.md",
        mime="text/markdown",
    )

st.markdown("---")
st.caption(
    "**Responsible AI Notice:** All counts and spike thresholds are computed deterministically "
    "in Pandas. IP addresses, emails, and tokens were scrubbed via regex prior to API transmission "
    f"({total_masked_values} values masked). Root causes generated by `{MODEL_NAME}` are "
    "hypotheses and must be verified by an engineer before production changes."
)