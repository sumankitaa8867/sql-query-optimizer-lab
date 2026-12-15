from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
import psycopg2
from psycopg2.extras import RealDictCursor
import requests
import json
import re
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="SQL Query Optimizer & Execution Plan Analyzer")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allows Angular dev server and deployed frontend
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

DB_CONFIG = {
    "host": "127.0.0.1",
    "port": 5433,
    "dbname": "ecommerce_lab",
    "user": "admin",
    "password": "password123",
}

OLLAMA_URL = "http://localhost:11434/api/chat"
OLLAMA_MODEL = "qwen2.5-coder:3b"


class SQLRequest(BaseModel):
    query: str


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/docs")


def validate_read_only(query: str) -> str:
    cleaned = query.strip().rstrip(";")
    if not re.match(r"^(SELECT|WITH)\b", cleaned, re.IGNORECASE):
        raise HTTPException(
            status_code=400,
            detail="Only read-only SELECT or WITH queries are allowed.",
        )
    forbidden = r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE)\b"
    if re.search(forbidden, cleaned, re.IGNORECASE):
        raise HTTPException(
            status_code=400,
            detail="Mutating or DDL SQL keywords are forbidden.",
        )
    return cleaned


def validate_index_ddl(ddl: str) -> str:
    cleaned = ddl.strip().rstrip(";")
    if not re.match(r"^CREATE\s+(UNIQUE\s+)?INDEX\b", cleaned, re.IGNORECASE):
        raise ValueError(f"Unsafe DDL blocked: {ddl}")
    if ";" in cleaned:
        raise ValueError("Multiple statements in single DDL blocked.")
    return cleaned


def extract_bottlenecks(node: dict, bottlenecks: list):
    node_type = node.get("Node Type", "")
    relation = node.get("Relation Name", "")
    actual_rows = node.get("Actual Rows", 0)
    actual_loops = node.get("Actual Loops", 1)
    total_time = node.get("Actual Total Time", 0.0) * actual_loops
    rows_removed = node.get("Rows Removed by Filter", 0)
    is_parallel = node.get("Parallel Aware", False)

    if node_type == "Seq Scan" and (actual_rows * actual_loops > 500 or rows_removed > 500):
        scan_label = "Parallel Seq Scan" if is_parallel else "Seq Scan"
        bottlenecks.append({
            "type": scan_label,
            "table": relation,
            "severity": "HIGH",
            "time_ms": round(total_time, 2),
            "details": (
                f"{scan_label} on '{relation}' scanned {actual_rows * actual_loops:,} kept rows "
                f"and discarded {rows_removed:,} rows via filter: {node.get('Filter', 'None')}"
            ),
        })

    if node_type == "Nested Loop" and actual_loops > 100 and total_time > 20:
        bottlenecks.append({
            "type": "Nested Loop",
            "table": relation or "Join",
            "severity": "MEDIUM",
            "time_ms": round(total_time, 2),
            "details": f"Nested Loop executed {actual_loops:,} iterations taking {round(total_time, 2)} ms.",
        })

    if node_type == "Sort" and total_time > 15:
        sort_method = node.get("Sort Method", "Unknown")
        bottlenecks.append({
            "type": "Expensive Sort",
            "table": "Sort Operation",
            "severity": "HIGH" if "Disk" in sort_method else "MEDIUM",
            "time_ms": round(total_time, 2),
            "details": f"Sort ({sort_method}) on keys {node.get('Sort Key')} took {round(total_time, 2)} ms.",
        })

    for child in node.get("Plans", []):
        extract_bottlenecks(child, bottlenecks)


def get_schema_context(cur) -> str:
    cur.execute("""
        SELECT table_name, column_name, data_type
        FROM information_schema.columns
        WHERE table_schema = 'public'
        ORDER BY table_name, ordinal_position;
    """)
    cols = cur.fetchall()

    cur.execute("""
        SELECT tablename, indexdef
        FROM pg_indexes
        WHERE schemaname = 'public';
    """)
    idxs = cur.fetchall()

    schema_lines = ["TABLES & COLUMNS:"]
    for c in cols:
        schema_lines.append(f"- {c['table_name']}.{c['column_name']} ({c['data_type']})")

    schema_lines.append("\nEXISTING INDEXES:")
    for i in idxs:
        schema_lines.append(f"- {i['indexdef']}")

    return "\n".join(schema_lines)


def ask_ollama_optimizer(sql_query: str, schema_ctx: str, bottlenecks: list) -> dict:
    prompt = f"""You are a senior PostgreSQL database performance engineer.
Analyze the slow SQL query, database schema, and execution bottlenecks below.

{schema_ctx}

SLOW QUERY:
{sql_query}

DETECTED BOTTLENECKS:
{json.dumps(bottlenecks, indent=2)}

Return a strict JSON object with exactly these 3 keys:
1. "optimized_query": A rewritten, semantically identical PostgreSQL SELECT query (e.g., replace correlated subqueries with JOINs/CTEs, make WHERE predicates SARGable). Do NOT include EXPLAIN or trailing semicolons.
2. "recommended_indexes": A JSON array of valid PostgreSQL "CREATE INDEX IF NOT EXISTS ..." statements using optimal composite column ordering (equality columns first, range/sort columns next). Return [] if no indexes are needed.
3. "explanation": A concise 2-3 sentence explanation of why the original query was slow and how your rewrite + indexes fix it.
"""

    payload = {
        "model": OLLAMA_MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "format": "json",
        "stream": False,
        "options": {"temperature": 0.1},
    }

    try:
        resp = requests.post(OLLAMA_URL, json=payload, timeout=120)
        resp.raise_for_status()
        content = resp.json()["message"]["content"]
        return json.loads(content)
    except requests.RequestException as e:
        raise HTTPException(status_code=502, detail=f"Ollama connection failed: {str(e)}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=502, detail="Ollama returned invalid JSON.")


@app.post("/analyze-sql")
def analyze_sql(payload: SQLRequest):
    safe_query = validate_read_only(payload.query)
    explain_sql = f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {safe_query}"

    conn = None
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        conn.set_session(readonly=True, autocommit=False)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(explain_sql)
            plan_json = cur.fetchone()["QUERY PLAN"][0]
        conn.rollback()

        root_plan = plan_json["Plan"]
        bottlenecks = []
        extract_bottlenecks(root_plan, bottlenecks)

        return {
            "execution_time_ms": plan_json.get("Execution Time"),
            "planning_time_ms": plan_json.get("Planning Time"),
            "total_cost": root_plan.get("Total Cost"),
            "bottlenecks": bottlenecks,
            "raw_plan": plan_json,
        }
    except psycopg2.Error as e:
        if conn:
            conn.rollback()
        raise HTTPException(status_code=400, detail=f"Database error: {e.pgerror or str(e)}")
    finally:
        if conn:
            conn.close()


@app.post("/optimize-sql")
def optimize_sql(payload: SQLRequest):
    safe_query = validate_read_only(payload.query)

    conn = None
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        conn.autocommit = False

        # Step 1: Baseline EXPLAIN ANALYZE & Schema Inspection
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {safe_query}")
            before_plan = cur.fetchone()["QUERY PLAN"][0]
            schema_ctx = get_schema_context(cur)
        conn.rollback()

        before_ms = before_plan.get("Execution Time", 0.0)
        before_bottlenecks = []
        extract_bottlenecks(before_plan["Plan"], before_bottlenecks)

        # Step 2: Ask Local Ollama for Rewrite + Index DDL
        ai_result = ask_ollama_optimizer(safe_query, schema_ctx, before_bottlenecks)
        optimized_query = validate_read_only(ai_result.get("optimized_query", safe_query))
        raw_indexes = ai_result.get("recommended_indexes", [])
        safe_indexes = [validate_index_ddl(idx) for idx in raw_indexes if idx.strip()]

        # Step 3: Auto-Verification Loop inside a Rolled-Back Transaction
        after_ms = None
        after_bottlenecks = []
        verification_status = "Verified in sandbox transaction (rolled back)"

        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                for idx_ddl in safe_indexes:
                    cur.execute(idx_ddl)
                cur.execute("ANALYZE;")
                cur.execute(f"EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {optimized_query}")
                after_plan = cur.fetchone()["QUERY PLAN"][0]
                after_ms = after_plan.get("Execution Time", 0.0)
                extract_bottlenecks(after_plan["Plan"], after_bottlenecks)
            # Always rollback so the lab DB stays clean for repeated demos
            conn.rollback()
        except psycopg2.Error as verify_err:
            conn.rollback()
            verification_status = f"AI query failed verification: {verify_err.pgerror or str(verify_err)}"

        improvement_pct = None
        if after_ms is not None and before_ms > 0:
            improvement_pct = round(((before_ms - after_ms) / before_ms) * 100, 2)

        return {
            "before": {
                "query": safe_query,
                "execution_time_ms": before_ms,
                "bottlenecks": before_bottlenecks,
            },
            "after": {
                "optimized_query": optimized_query,
                "recommended_indexes": safe_indexes,
                "execution_time_ms": after_ms,
                "bottlenecks": after_bottlenecks,
                "explanation": ai_result.get("explanation", ""),
            },
            "benchmark_summary": {
                "before_ms": before_ms,
                "after_ms": after_ms,
                "speedup_percent": improvement_pct,
                "verification_status": verification_status,
            },
        }

    except psycopg2.Error as e:
        if conn:
            conn.rollback()
        raise HTTPException(status_code=400, detail=f"Database error: {e.pgerror or str(e)}")
    finally:
        if conn:
            conn.close()
