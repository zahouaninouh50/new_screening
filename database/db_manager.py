# -*- coding: utf-8 -*-
"""
AML/PEP/Sanctions Web Agent - Database Manager
Author: Expert Senior Software Engineer & AML/Compliance Architect
"""

import os
import sqlite3
import json
import logging
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv

# Set up logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

load_dotenv()

class DBManager:
    """
    Manages database connections, schemas, and transactions.
    Supports PostgreSQL connection with seamless SQLite fallback.
    """
    
    def __init__(self):
        self.db_host = os.getenv("DB_HOST", "localhost")
        self.db_port = os.getenv("DB_PORT", "5432")
        self.db_name = os.getenv("DB_NAME", "aml_db")
        self.db_user = os.getenv("DB_USER", "postgres")
        self.db_password = os.getenv("DB_PASSWORD", "postgres")
        
        self.use_sqlite = False
        self.sqlite_path = "aml_screening.db"
        
        # Test connection & Initialize schema
        self.init_db()

    def get_connection(self):
        """
        Create and return a database connection.
        If PostgreSQL connection fails, falls back to SQLite.
        """
        if self.use_sqlite or not self.db_host:
            self.use_sqlite = True
            try:
                conn = sqlite3.connect(self.sqlite_path)
                # Enable foreign keys for SQLite
                conn.execute("PRAGMA foreign_keys = ON;")
                return conn
            except Exception as e:
                logger.error(f"SQLite Connection Failure: {e}")
                raise e
                
        try:
            import psycopg2
            conn = psycopg2.connect(
                host=self.db_host,
                port=self.db_port,
                database=self.db_name,
                user=self.db_user,
                password=self.db_password,
                connect_timeout=3
            )
            return conn
        except Exception as e:
            logger.warning(f"PostgreSQL connection failed ({e}). Falling back to SQLite.")
            self.use_sqlite = True
            return self.get_connection()

    def execute_write(self, query: str, params: tuple = ()) -> int:
        """
        Execute a write query (INSERT, UPDATE, DELETE) and return the last row ID (or serial ID).
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        # Rewrite query placeholders if SQLite is used (%s -> ?)
        if self.use_sqlite:
            query = query.replace("%s", "?")
            # Replace serial/identity syntax
            query = query.replace("SERIAL PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT")
            query = query.replace("JSONB", "TEXT")
            # Strip RETURNING clause to prevent cursor result locks in SQLite
            if "RETURNING" in query.upper():
                returning_idx = query.upper().find("RETURNING")
                query = query[:returning_idx].strip()
                # Clean trailing semicolons
                if query.endswith(";"):
                    query = query[:-1].strip()
        
        last_id = None
        try:
            cursor.execute(query, params)
            if self.use_sqlite:
                last_id = cursor.lastrowid
            else:
                # PostgreSQL returning clause evaluation
                if "RETURNING" in query.upper():
                    last_id = cursor.fetchone()[0]
            conn.commit()
        except Exception as e:
            conn.rollback()
            logger.error(f"Database write error: {e}\nQuery: {query}\nParams: {params}")
            raise e
        finally:
            cursor.close()
            conn.close()
            
        return last_id

    def execute_read(self, query: str, params: tuple = ()) -> list:
        """
        Execute a read query (SELECT) and return the list of tuples.
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        
        if self.use_sqlite:
            query = query.replace("%s", "?")
            
        try:
            cursor.execute(query, params)
            results = cursor.fetchall()
            return results
        except Exception as e:
            logger.error(f"Database read error: {e}\nQuery: {query}\nParams: {params}")
            return []
        finally:
            cursor.close()
            conn.close()

    def init_db(self):
        """
        Create schema tables if they do not exist.
        """
        # We define schemas with %s placeholders, and replace them conditionally
        # Note: postgres uses SERIAL PRIMARY KEY, SQLite needs translation
        
        entities_table = """
        CREATE TABLE IF NOT EXISTS entities (
            id SERIAL PRIMARY KEY,
            full_name VARCHAR(255) NOT NULL,
            date_of_birth VARCHAR(100),
            nationality VARCHAR(100),
            additional_context TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """
        
        searches_table = """
        CREATE TABLE IF NOT EXISTS searches (
            id SERIAL PRIMARY KEY,
            entity_id INTEGER NOT NULL,
            search_depth VARCHAR(50),
            query_string TEXT,
            scraped_url TEXT,
            scraped_content TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (entity_id) REFERENCES entities(id) ON DELETE CASCADE
        );
        """
        
        reports_table = """
        CREATE TABLE IF NOT EXISTS risk_reports (
            id SERIAL PRIMARY KEY,
            entity_id INTEGER NOT NULL,
            pep_status BOOLEAN DEFAULT FALSE,
            sanctions_found BOOLEAN DEFAULT FALSE,
            pep_details JSONB,
            final_score INTEGER NOT NULL,
            opensanctions_score INTEGER DEFAULT 0,
            ai_llm_score INTEGER DEFAULT 0,
            risk_level VARCHAR(50) NOT NULL,
            anti_homonym_explanation TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (entity_id) REFERENCES entities(id) ON DELETE CASCADE
        );
        """
        
        keywords_table = """
        CREATE TABLE IF NOT EXISTS detected_keywords (
            id SERIAL PRIMARY KEY,
            report_id INTEGER NOT NULL,
            keyword VARCHAR(100) NOT NULL,
            risk_points INTEGER NOT NULL,
            context_snippet TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (report_id) REFERENCES risk_reports(id) ON DELETE CASCADE
        );
        """
        
        # Test connection first and check fallback
        conn = None
        try:
            conn = self.get_connection()
            # If PostgreSQL, we must handle serialization separately in SQL table creation
            # To bypass psycopg2 table creation syntax issues, we create tables one by one.
            cursor = conn.cursor()
            
            for query in [entities_table, searches_table, reports_table, keywords_table]:
                run_query = query
                if self.use_sqlite:
                    run_query = run_query.replace("SERIAL PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT")
                    run_query = run_query.replace("JSONB", "TEXT")
                cursor.execute(run_query)
            
            # Migrations to add columns to existing table
            for col in ["opensanctions_score", "ai_llm_score"]:
                try:
                    cursor.execute(f"ALTER TABLE risk_reports ADD COLUMN {col} INTEGER DEFAULT 0;")
                except Exception:
                    if not self.use_sqlite and conn:
                        conn.rollback()
            conn.commit()
            cursor.close()
            logger.info("Database schemas initialized successfully.")
        except Exception as e:
            logger.error(f"Database initialization failure: {e}")
        finally:
            if conn:
                conn.close()

    def insert_entity(self, full_name: str, dob: str = None, nationality: str = None, context: str = None) -> int:
        """
        Insert scanned entity.
        """
        query = """
        INSERT INTO entities (full_name, date_of_birth, nationality, additional_context)
        VALUES (%s, %s, %s, %s)
        RETURNING id;
        """
        return self.execute_write(query, (full_name, dob, nationality, context))

    def insert_search(self, entity_id: int, depth: str, query: str, url: str, content: str) -> int:
        """
        Insert search result log.
        """
        sql = """
        INSERT INTO searches (entity_id, search_depth, query_string, scraped_url, scraped_content)
        VALUES (%s, %s, %s, %s, %s)
        RETURNING id;
        """
        return self.execute_write(sql, (entity_id, depth, query, url, content))

    def insert_risk_report(self, entity_id: int, pep_status: bool, sanctions_found: bool, 
                           pep_details: dict, final_score: int, opensanctions_score: int, ai_llm_score: int,
                           risk_level: str, explanation: str) -> int:
        """
        Insert risk report.
        """
        pep_details_str = json.dumps(pep_details)
        sql = """
        INSERT INTO risk_reports (entity_id, pep_status, sanctions_found, pep_details, final_score, opensanctions_score, ai_llm_score, risk_level, anti_homonym_explanation)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id;
        """
        return self.execute_write(sql, (entity_id, pep_status, sanctions_found, pep_details_str, final_score, opensanctions_score, ai_llm_score, risk_level, explanation))

    def insert_detected_keyword(self, report_id: int, keyword: str, points: int, context: str) -> int:
        """
        Insert details about detected AML keywords.
        """
        sql = """
        INSERT INTO detected_keywords (report_id, keyword, risk_points, context_snippet)
        VALUES (%s, %s, %s, %s)
        RETURNING id;
        """
        return self.execute_write(sql, (report_id, keyword, points, context))

    def get_investigation_reports(self) -> list:
        """
        Fetch all historical investigation reports for display.
        """
        query = """
        SELECT r.id, e.full_name, e.date_of_birth, e.nationality, r.final_score, r.risk_level, r.pep_status, r.sanctions_found, r.created_at
        FROM risk_reports r
        JOIN entities e ON r.entity_id = e.id
        ORDER BY r.created_at DESC;
        """
        results = self.execute_read(query)
        reports = []
        for row in results:
            reports.append({
                "report_id": row[0],
                "full_name": row[1],
                "dob": row[2],
                "nationality": row[3],
                "final_score": row[4],
                "risk_level": row[5],
                "pep_status": bool(row[6]),
                "sanctions_found": bool(row[7]),
                "created_at": row[8]
            })
        return reports

    def get_report_details(self, report_id: int) -> dict:
        """
        Retrieve all data relating to a specific investigation report.
        """
        # Get report and entity info
        report_query = """
        SELECT r.id, r.pep_status, r.sanctions_found, r.pep_details, r.final_score, r.risk_level, r.anti_homonym_explanation, r.created_at,
               e.id, e.full_name, e.date_of_birth, e.nationality, e.additional_context, r.opensanctions_score, r.ai_llm_score
        FROM risk_reports r
        JOIN entities e ON r.entity_id = e.id
        WHERE r.id = %s;
        """
        r_rows = self.execute_read(report_query, (report_id,))
        if not r_rows:
            return {}
            
        r_row = r_rows[0]
        
        # Load pep details
        pep_details = {}
        if r_row[3]:
            try:
                pep_details = json.loads(r_row[3]) if isinstance(r_row[3], str) else r_row[3]
            except Exception:
                pep_details = {"raw": str(r_row[3])}

        report_data = {
            "report_id": r_row[0],
            "pep_status": bool(r_row[1]),
            "sanctions_found": bool(r_row[2]),
            "pep_details": pep_details,
            "final_score": r_row[4],
            "risk_level": r_row[5],
            "anti_homonym_explanation": r_row[6],
            "created_at": r_row[7],
            "opensanctions_score": r_row[13] if len(r_row) > 13 else 0,
            "ai_llm_score": r_row[14] if len(r_row) > 14 else 0,
            "entity": {
                "id": r_row[8],
                "full_name": r_row[9],
                "dob": r_row[10],
                "nationality": r_row[11],
                "additional_context": r_row[12]
            }
        }
        
        # Get searches
        searches_query = """
        SELECT query_string, scraped_url, scraped_content, created_at
        FROM searches
        WHERE entity_id = %s;
        """
        s_rows = self.execute_read(searches_query, (report_data["entity"]["id"],))
        report_data["searches"] = [
            {
                "query": row[0],
                "url": row[1],
                "content": row[2][:300] + "..." if row[2] and len(row[2]) > 300 else row[2],
                "created_at": row[3]
            } for row in s_rows
        ]
        
        # Get keywords
        keywords_query = """
        SELECT keyword, risk_points, context_snippet
        FROM detected_keywords
        WHERE report_id = %s;
        """
        k_rows = self.execute_read(keywords_query, (report_id,))
        report_data["detected_keywords"] = [
            {
                "keyword": row[0],
                "points": row[1],
                "context": row[2]
            } for row in k_rows
        ]
        
        return report_data

    # ==========================================================================
    #  CACHE MANAGEMENT METHODS (7-day TTL)
    # ==========================================================================

    def check_entity_cache(self, full_name: str, dob: str = None, nationality: str = None) -> tuple:
        """
        Search for an existing entity in the database matching name + dob + nationality.
        Returns (entity_id, created_at as timezone-aware datetime) if found, else (None, None).
        The match on dob and nationality uses IS NULL / IS NOT NULL logic to handle optional fields.
        """
        query = """
        SELECT e.id, r.created_at
        FROM entities e
        JOIN risk_reports r ON r.entity_id = e.id
        WHERE LOWER(e.full_name) = LOWER(%s)
          AND (e.date_of_birth = %s OR (e.date_of_birth IS NULL AND %s IS NULL))
          AND (e.nationality = %s OR (e.nationality IS NULL AND %s IS NULL))
        ORDER BY r.created_at DESC
        LIMIT 1;
        """
        rows = self.execute_read(query, (full_name, dob, dob, nationality, nationality))
        if not rows:
            return (None, None)

        entity_id = rows[0][0]
        raw_ts = rows[0][1]

        # Normalise the timestamp to a timezone-aware UTC datetime
        if isinstance(raw_ts, str):
            # SQLite stores timestamps as strings
            try:
                raw_ts = datetime.fromisoformat(raw_ts)
            except ValueError:
                raw_ts = datetime.strptime(raw_ts, "%Y-%m-%d %H:%M:%S")

        if isinstance(raw_ts, datetime):
            if raw_ts.tzinfo is None:
                # Assume UTC if no timezone info
                raw_ts = raw_ts.replace(tzinfo=timezone.utc)

        return (entity_id, raw_ts)

    def get_cached_report(self, entity_id: int) -> dict:
        """
        Build and return the full report dictionary for an entity from the database.
        The structure mirrors the dict returned by run_screening_pipeline so that
        the caller can use it transparently.
        """
        report_data = self.get_report_details_by_entity(entity_id)
        if not report_data:
            return {}

        # Map internal DB structure to the pipeline report structure
        report = {
            "report_id": report_data.get("report_id"),
            "name": report_data.get("entity", {}).get("full_name"),
            "dob": report_data.get("entity", {}).get("dob"),
            "nationality": report_data.get("entity", {}).get("nationality"),
            "context": report_data.get("entity", {}).get("additional_context"),
            "pep_status": report_data.get("pep_status", False),
            "sanctions_found": report_data.get("sanctions_found", False),
            "pep_details": report_data.get("pep_details", {"matches": []}),
            "final_score": report_data.get("final_score", 0),
            "risk_level": report_data.get("risk_level", "UNKNOWN"),
            "explanations": report_data.get("anti_homonym_explanation", ""),
            "keywords": [
                {
                    "keyword": kw.get("keyword"),
                    "points": kw.get("points"),
                    "snippet": kw.get("context", "")
                }
                for kw in report_data.get("detected_keywords", [])
            ],
            "searches": report_data.get("searches", []),
            "timestamp": str(report_data.get("created_at", "")),
            "db_mode": "SQLite Fallback" if self.use_sqlite else "PostgreSQL",
            "cache_hit": True
        }
        return report

    def get_report_details_by_entity(self, entity_id: int) -> dict:
        """
        Retrieve the latest full investigation report for a given entity_id.
        """
        report_query = """
        SELECT r.id, r.pep_status, r.sanctions_found, r.pep_details, r.final_score,
               r.risk_level, r.anti_homonym_explanation, r.created_at,
               e.id, e.full_name, e.date_of_birth, e.nationality, e.additional_context
        FROM risk_reports r
        JOIN entities e ON r.entity_id = e.id
        WHERE e.id = %s
        ORDER BY r.created_at DESC
        LIMIT 1;
        """
        r_rows = self.execute_read(report_query, (entity_id,))
        if not r_rows:
            return {}

        r_row = r_rows[0]
        pep_details = {}
        if r_row[3]:
            try:
                pep_details = json.loads(r_row[3]) if isinstance(r_row[3], str) else r_row[3]
            except Exception:
                pep_details = {"raw": str(r_row[3])}

        report_data = {
            "report_id": r_row[0],
            "pep_status": bool(r_row[1]),
            "sanctions_found": bool(r_row[2]),
            "pep_details": pep_details,
            "final_score": r_row[4],
            "risk_level": r_row[5],
            "anti_homonym_explanation": r_row[6],
            "created_at": r_row[7],
            "entity": {
                "id": r_row[8],
                "full_name": r_row[9],
                "dob": r_row[10],
                "nationality": r_row[11],
                "additional_context": r_row[12]
            }
        }

        searches_query = """
        SELECT query_string, scraped_url, scraped_content, created_at
        FROM searches
        WHERE entity_id = %s;
        """
        s_rows = self.execute_read(searches_query, (entity_id,))
        report_data["searches"] = [
            {
                "query": row[0],
                "url": row[1],
                "content": row[2][:300] + "..." if row[2] and len(row[2]) > 300 else row[2],
                "created_at": row[3]
            } for row in s_rows
        ]

        keywords_query = """
        SELECT keyword, risk_points, context_snippet
        FROM detected_keywords
        WHERE report_id = %s;
        """
        k_rows = self.execute_read(keywords_query, (r_row[0],))
        report_data["detected_keywords"] = [
            {
                "keyword": row[0],
                "points": row[1],
                "context": row[2]
            } for row in k_rows
        ]

        return report_data

    def clear_entity_data(self, entity_id: int) -> None:
        """
        Delete all child records linked to the entity (searches, risk_reports,
        detected_keywords). The ON DELETE CASCADE constraints handle the keyword
        cleanup automatically when risk_reports rows are deleted.
        The entity row itself is preserved so we can reuse its primary key.
        """
        # Delete risk_reports (cascades to detected_keywords)
        delete_reports = "DELETE FROM risk_reports WHERE entity_id = %s;"
        self.execute_write(delete_reports, (entity_id,))

        # Delete searches
        delete_searches = "DELETE FROM searches WHERE entity_id = %s;"
        self.execute_write(delete_searches, (entity_id,))

        logger.info(f"Cache cleared for entity_id={entity_id}: stale risk_reports and searches deleted.")

    def update_entity_timestamp(self, entity_id: int) -> None:
        """
        Refresh the created_at column of the entity row to the current UTC time.
        This is used after a successful re-screening of an expired cache entry
        so that the 7-day TTL window resets from now.
        """
        now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        query = "UPDATE entities SET created_at = %s WHERE id = %s;"
        self.execute_write(query, (now_utc, entity_id))
        logger.info(f"Timestamp refreshed for entity_id={entity_id} -> {now_utc}")
