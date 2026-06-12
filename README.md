# AML / PEP / Sanctions Compliance Agent

An enterprise-grade Anti-Money Laundering screening platform with real-time adverse media detection, PEP and sanctions list screening, multilingual OSINT, and risk scoring.

---

## Features

- **PEP & Sanctions Screening** — OpenSanctions API covering OFAC SDN, OFAC Consolidated, UN Security Council, EU FSF, US SAM, and US Federal Enforcement datasets
- **Multilingual Adverse Media** — Tavily-powered OSINT with AI query generation in English, French, and Arabic
- **4-Factor Scoring Model** — String confidence × Whitelist status × Schema classification × Biographical completeness
- **Anti-Homonym AI** — Groq LLM semantic verification distinguishes the target from false positives
- **50/50 Risk Score** — OpenSanctions component (50%) + AI LLM media component (50%)
- **7-Day Cache** — Avoids redundant API calls for recently screened entities
- **Database** — SQLite by default, PostgreSQL when configured
- **Report Export** — Plain-text audit reports saved to `reports/`

---

## Project Structure

```
aml_screening_project/
│
├── app.py              # Streamlit UI + business pipeline
├── main.py             # CLI entry point + export_report_file()
├── requirements.txt
├── .env                # API keys & DB config (never commit)
│
├── services/
│   ├── pep_service.py      # OpenSanctions API client
│   └── search_service.py   # Tavily + Groq OSINT engine
│
├── utils/
│   ├── keyword_detector.py # AML keyword scanner (EN / FR / AR)
│   ├── network_helper.py   # Retry decorator with exponential backoff
│   ├── scoring.py          # 4-factor sanctions scoring (pure functions)
│   └── text_cleaner.py     # HTML / text cleaning pipeline
│
├── database/
│   └── db_manager.py   # SQLite & PostgreSQL persistence + 7-day cache
│
└── reports/            # Generated plain-text audit reports (output only)
```

---

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure environment variables

Copy `.env.example` to `.env` (or edit `.env` directly):

```env
# Required
OPENSANCTIONS_API_KEY=your_key_here
TAVILY_API_KEY=your_key_here
GROQ_API_KEY=your_key_here

# Optional — PostgreSQL (falls back to SQLite if not set)
DB_HOST=localhost
DB_PORT=5432
DB_USER=postgres
DB_PASSWORD=your_password
DB_NAME=aml_db
```

### 3. Run the Streamlit app

```bash
streamlit run app.py
```

### 4. Run via CLI (optional)

```bash
python main.py
```

---

## Screening Workflow

1. **Enter target details** — name, DOB, nationality, occupation in the sidebar
2. **Verify Homonyms** — Tavily + Groq discover distinct individuals sharing the name
3. **Select the correct profile** — disambiguate when multiple people share the name
4. **Run Full Audit** — parallel PEP/sanctions check + multilingual media scan + LLM verification
5. **Review results** — 5-tab dashboard: Screening Workspace, PEP & Sanctions, AI Verification, Keyword Audit, History

---

## Risk Scoring Model

| Component | Weight | Source |
|---|---|---|
| OpenSanctions (Component A) | 50% | 4-factor match score against 6 enforcement datasets |
| AI LLM Media (Component B) | 50% | Groq semantic risk score across all fetched articles |

| Score Range | Risk Level | Decision |
|---|---|---|
| 0 – 20 | LOW | APPROVE |
| 21 – 50 | MEDIUM | APPROVE with monitoring |
| 51 – 80 | HIGH | REJECT / EDD required |
| 81 – 100 | CRITICAL | REJECT / halt all transactions |

---

## API Keys

| Service | Purpose | Get Key |
|---|---|---|
| [OpenSanctions](https://www.opensanctions.org/api/) | PEP & sanctions database | opensanctions.org |
| [Tavily](https://tavily.com/) | Web OSINT search engine | tavily.com |
| [Groq](https://console.groq.com/) | LLM inference (Llama 3.3 70B) | console.groq.com |
