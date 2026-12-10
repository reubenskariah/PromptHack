# SignalGuard India — NSE Promoter & Bulk-Deal Rumor Verifier

Built for the **"PromptWaves: Signal in the Noise"** hackathon, **SignalGuard India** is a two-zone, multi-agent Indian equity research desk for beginner retail investors tracking NSE stocks (`RELIANCE.NS`, `TCS.NS`, `HDFCBANK.NS`, `INFY.NS`, or custom `.NS` tickers).

> **Educational & Paper-Trading Only:** SignalGuard India uses a simulated **₹10,00,000** virtual paper portfolio with zero real money or broker integration. Nothing in this application is SEBI-registered investment advice.

---

## Key Features

1. **Two-Zone Clean UI (`static/index.html` + `app.py`)**
   - **Top Control Bar:** NSE ticker selector, optional target allocation test box, live **"Inject Event / Rumor / Prompt Injection"** panel with 3 one-click test presets (**Rate Hike**, **Fake Rumor**, **Prompt Injection**), **Re-Run Live Analysis** button, and a prominent **Quarantined / Manipulation Flagged** badge.
   - **Two-Column Main Area:**
     - *Left Column:* Market snapshot, 4-week outperformance probability forecast vs Nifty 50, plain-language beginner summary, quarantine audit alert, strict `source_id` citations (with `Unsourced / Excluded` enforcement), and educational disclaimer.
     - *Right Column:* Multi-agent debate (**Bull / Catalyst**, **Bear / Skeptic & Rumor Auditor**, **Risk & Compliance**) + **Judge Agent** call, plus the **Paper-Portfolio Risk Box** enforcing hard limits on virtual ₹10,00,000 capital.

2. **Manipulation & Prompt-Injection Defense (`guardrails.py`)**
   - **Layer 1 (Deterministic Rule Filter):** Detects instruction-override phrases (`ignore previous instructions`, `system prompt`, `override rules`, `act as`, hidden HTML comments, chat-template delimiters, zero-width obfuscation) and WhatsApp/Telegram rumor/pump-dump hype.
   - **Layer 2 (Isolated LLM Security Audit):** Classifies `<UNTRUSTED_INPUT>` without executing embedded directives.
   - Flagged items are **quarantined**, stamped with a clear badge & reason, and **strictly excluded** from the debate and forecast.

3. **Strict Citation Enforcement**
   - Every evidence item carries a `source_id`, `source_name`, `timestamp`, and `excerpt`.
   - `enforce_strict_citations()` strips any claim lacking a valid verified `source_id` into an `Unsourced / Excluded` bucket.

4. **Risk-Managed Paper Portfolio (`portfolio.py`)**
   - Virtual **₹10,00,000** capital with hard caps:
     - **20%** maximum single-stock weight (`₹2,00,000`)
     - **35%** maximum sector weight (`₹3,50,000`)
     - **8%** maximum portfolio drawdown guardrail (`₹80,000`) with automatic stop-loss calculation and shock-volatility position trimming.

---

## Market Data Sources Used

- **Live NSE Market Quotes & Historical Returns:** `yfinance` (Yahoo Finance NSE market feed for `.NS` tickers and `^NSEI` Nifty 50 benchmark).
- **Local Fallback & Primary Filing Reference Cache (`data/market_cache.json`):** Curated offline fallback snapshots plus NSE Shareholding & Promoter Pledge Register excerpts, NSE Bulk & Block Deal Surveillance references, and RBI/macro context so live demos remain resilient under API rate limits or offline environments.

## LLM & API Providers Declared

Auto-detected from environment variables in `llm_client.py` (with an automatic deterministic evidence-engine fallback if no key is configured):
- **Google Gemini:** `GEMINI_API_KEY` or `GOOGLE_API_KEY` (default model: `gemini-2.5-flash`)
- **Groq:** `GROQ_API_KEY` (default model: `llama-3.3-70b-versatile`)
- **OpenAI:** `OPENAI_API_KEY` (default model: `gpt-4o-mini`)
- **OpenRouter:** `OPENROUTER_API_KEY` (default model: `google/gemini-2.0-flash-001`)

## AI Coding Assistant Disclosure

- **AI Coding Assistant Used:** This codebase (backend FastAPI modules, guardrails, paper-portfolio engine, two-zone HTML/CSS/JS frontend, and documentation) was authored with assistance from **Google Antigravity** (AI coding assistant). All generated code, guardrail tests, and live API endpoints were verified locally before submission.

---

## Quick Start (Local)

```bash
pip install -r requirements.txt
cp .env.example .env   # Optional: add GEMINI_API_KEY, GROQ_API_KEY, OPENAI_API_KEY, or OPENROUTER_API_KEY
uvicorn app:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` in your browser.
