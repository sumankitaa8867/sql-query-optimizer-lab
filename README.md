# ⚡ SQL Query Optimizer & Execution Plan Analyzer

An AI-powered PostgreSQL performance engineering workbench that diagnoses slow SQL queries using real `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` execution plans, generates query rewrites and composite index recommendations via a local LLM (Ollama), and **automatically verifies measurable before-and-after latency gains** inside a rolled-back sandbox transaction.

## Dashboard

![SQL Query Optimizer dashboard showing the original query and AI solution panels](docs/images/optimizer-dashboard.png)

Select a benchmark preset or paste a query, then choose **Analyze & Optimize SQL**. The result panel displays the proposed rewrite, index recommendations and measured execution times when verification succeeds.

---

## 🏗️ Architecture & How It Works

```text
┌───────────────────┐      POST /optimize-sql      ┌──────────────────────────┐
│   Angular UI      │ ───────────────────────────► │   FastAPI Backend        │
│ (Side-by-Side UI) │ ◄─────────────────────────── │ (Plan Parser & Sandbox)  │
└───────────────────┘   Before/After Metrics + DDL └────────────┬─────────────┘
                                                                │
                          ┌─────────────────────────────────────┴─────────────────────────────────────┐
                          ▼                                                                           ▼
          ┌───────────────────────────────┐                                           ┌───────────────────────────────┐
          │   PostgreSQL 16 (Docker)      │                                           │   Local LLM (Ollama)          │
          │ • 370k unindexed rows         │                                           │ • qwen2.5-coder:3b            │
          │ • EXPLAIN (ANALYZE, JSON)     │                                           │ • Rewrites SQL (JOINs/CTEs)   │
          │ • Transactional Index Sandbox │                                           │ • Recommends Composite Indexes│
          └───────────────────────────────┘                                           └───────────────────────────────┘

```

## Key Engineering Highlights

• Real Execution Plan Diagnostics: Parses PostgreSQL's EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) tree to detect Seq Scan, Parallel Seq Scan, high row-filter discard rates, expensive Nested Loop iterations, and disk-spilling Sort operations.
• Transactional Auto-Verification Loop: Automatically tests LLM-generated CREATE INDEX DDL and rewritten queries inside a BEGIN ... ROLLBACK transaction—delivering verified before-and-after execution latency (ms and % speedup) without polluting the benchmark database.
• Strict Read-Only & DDL Guardrails: Enforces regex validation and PostgreSQL READ ONLY session constraints so mutating queries (DROP, DELETE, UPDATE) can never execute.
• 100% Local & Private: Powered by Dockerized PostgreSQL and Ollama (qwen2.5-coder:3b), requiring zero external API keys.


## 🛠️ Tech Stack

• Database: PostgreSQL 16 (Alpine) + Adminer (Docker Compose)
• Backend: Python 3, FastAPI, psycopg2, Pydantic
• AI Engine: Ollama (qwen2.5-coder:3b)
• Frontend: Angular (Standalone Components, TypeScript, CSS Grid)

## 🚀 Getting Started (Local Setup)

# Prerequisites

• Docker Desktop
• Python 3.10+
• Node.js 18+ & Angular CLI
• Ollama

1. Start the Unindexed Benchmark Database (370,000 Rows)
 `docker compose up -d`
• PostgreSQL: localhost:5433 (user: admin, password: password123, db: ecommerce_lab)
• Adminer DB UI: http://localhost:8080

2. Pull the Local LLM Model
 `ollama pull qwen2.5-coder:3b`

3. Start the FastAPI Backend

```
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -r requirements.txt
uvicorn main:app --reload

```

• API Swagger Docs: http://127.0.0.1:8000/docs

4. Start the Angular Frontend

```
cd sql-optimizer-ui
npm install
ng serve

```

• Open http://localhost:4200 in your browser and select one of the built-in slow benchmark presets to run an end-to-end optimization.


## Demo queries

Open [demo-queries.sql](demo-queries.sql) and copy one `SELECT` at a time into the dashboard. Click **Analyze & Optimize SQL** and wait for the result. The file uses the tables created by `init.sql`.

| Demo | What to look for |
| :--- | :--- |
| Correlated count | Repeated lookups in `orders`; the model may suggest a grouped join or an index on `user_id` and `total_amount`. |
| Date expression and sort | A possible rewrite to a date range and an index that supports filtering or sorting. |
| Four table join | Scan and join choices across the tables; compare the suggested indexes and execution times. |

Compare the before and after times in the result panel. Suggestions and timings vary by model, data and cache state. A faster run does not prove that a rewritten query returns the same results; review the SQL before using it. For a demo, capture the populated result panel after a successful run and add that image alongside the dashboard screenshot above.

## 🧪 Built-In Slow Benchmark Scenarios

| Benchmark Preset | Underlying Bottleneck | Expected AI Optimization |
| :--- | :--- | :--- |
| **Correlated Subquery Trap** | Repeatedly scans `orders` (100k rows) per `ENTERPRISE` user via `Nested Loop` / `Seq Scan`. | Rewrites correlated subquery into a single-pass `LEFT JOIN` + `GROUP BY` with a composite index on `(user_id, total_amount)`. |
| **Unindexed 4-Table Join** | `Parallel Seq Scan` across `users`, `orders`, `order_items`, and `products` (370k total rows). | Adds targeted foreign-key and filter composite indexes to convert full table scans into `Index Scan` / `Bitmap Index Scan`. |
| **Non-SARGable Date + Sort** | `EXTRACT(YEAR FROM order_date)` blocks index usage; unindexed `ORDER BY total_amount` causes heavy sorting. | Rewrites date predicate into an index-friendly range (`>=` / `<`) and recommends a composite index covering filter + sort keys. |



## 📁 Project Structure

```text
sql-optimizer-lab/
├── docker-compose.yml              # PostgreSQL 16 + Adminer container orchestration
├── init.sql                        # E-commerce schema DDL + 370,000-row synthetic seed script
├── main.py                         # FastAPI EXPLAIN ANALYZE parser & transactional sandbox verifier
├── requirements.txt                # Python dependencies (FastAPI, psycopg2, Pydantic, requests)
├── sql-optimizer-ui/               # Angular standalone side-by-side comparison dashboard
│   ├── src/
│   │   ├── app/
│   │   │   ├── app.ts              # Query submission, preset loader & API integration
│   │   │   ├── app.html            # Side-by-side bottlenecks vs. AI optimization layout
│   │   │   ├── app.css             # Responsive dashboard styling & latency badges
│   │   │   └── app.config.ts       # HttpClient provider configuration
│   │   └── main.ts                 # Angular application bootstrap
│   ├── angular.json                # Angular workspace configuration
│   └── package.json                # Frontend dependencies
├── .gitignore                      # Excludes virtual environments, build artifacts & node_modules
└── README.md                       # Setup guide, architecture overview & benchmark scenarios

