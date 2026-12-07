# 🚨 Server Log Incident Summarizer (Assignment AI-35)

An AI-powered DevOps incident response web application built with **Streamlit**, **Pandas**, and the **Groq API**. It ingests raw server logs, detects 15-minute error spikes deterministically, scrubs sensitive PII and API tokens via regex, and generates an actionable post-incident report for on-call engineers.

## 1. Problem & Dataset Source
- **Problem:** During production outages, on-call engineers face thousands of noisy server log lines, making it slow to identify which service spiked, when the outage began, and what failed.
- **Dataset Source:** Synthetic server log dataset (`data/server_logs.csv`, 350 rows) generated via `generate_data.py` with schema `timestamp`, `service`, `level`, `status_code`, `response_ms`, and `message`, including a simulated 15-minute outage spike in the `payments` service and dummy PII/tokens for redaction testing.

## 2. AI Workflow & Prompts
1. **Schema Validation:** Validates uploaded CSV columns and parses timestamps in Pandas.
2. **Deterministic Spike Detection (Pandas):** Filters `level == "ERROR"`, aggregates counts per service in 15-minute windows, flags statistical spikes (`mean + 1.5 * std`), and plots a timeline chart.
3. **Regex Masking & 20-Line Sampling:** Scrubs IP addresses, emails, and API tokens/keys, normalizes dynamic numbers to group identical error templates, and caps the sample payload at **20 lines maximum**.
4. **Incident Report Generation (Groq):** Sends only the Pandas spike metrics and ≤20 masked error lines to generate a fixed-template Markdown report. All exact prompts are documented in `prompts/prompts.md`.

## 3. Model Used
- **Provider:** Groq API
- **Model:** `openai/gpt-oss-20b`

## 4. Test Results Summary
All 10 test cases—including normal spikes, high-volume grouping, zero-error CSVs, fake API key/PII masking, and malformed/empty CSVs—passed. Full details are logged in `test-log.md`.

## 5. Prompt Improvement & Re-Test
- **Improvement:** Added an explicit rule requiring the model to cite exact HTTP status codes and average response latency (`ms`) in the Incident Summary impact section.
- **Re-Test Outcome:** Improved specificity and engineering usefulness of the generated Incident Summary across multi-error log samples.

## 6. Responsible AI Checks
- **PII & Secret Redaction:** Regex masks all IP addresses, email addresses, and API keys/tokens before any external API call, and displays the exact count of masked values in the UI.
- **Data Minimization:** Never sends full CSV logs; enforces a strict maximum of 20 grouped error patterns per API call.
- **Hypothesis Labeling:** Instructs the LLM to label all potential root causes explicitly as *Hypotheses* rather than verified facts.
- **Deterministic Math:** All row counts, error totals, latencies, and spike thresholds are computed strictly in Pandas.

## 7. Live App Link
- **Streamlit Community Cloud:** [YOUR-STREAMLIT-APP-URL]
```[cite: 1, 2, 3, 4, 5, 6, 7]