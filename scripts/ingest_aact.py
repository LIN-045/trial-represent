import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

import sqlite3

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

def connect_to_aact():
    return psycopg.connect(
        host=os.getenv("AACT_HOST"),
        port=os.getenv("AACT_PORT", "5432"),
        dbname=os.getenv("AACT_DATABASE", "aact"),
        user=os.getenv("AACT_USERNAME"),
        password=os.getenv("AACT_PASSWORD"),
        row_factory=dict_row,
        connect_timeout=10
    )

def fetch_sample_studies(connection):
    query = """
        SELECT
            nct_id,
            brief_title,
            official_title,
            overall_status,
            study_type,
            enrollment,
            start_date,
            completion_date
        FROM ctgov.studies
        LIMIT 5
    """
    with connection.cursor() as cursor:
        cursor.execute(query)
        return cursor.fetchall()

def fetch_candidate_studies(connection):
    query = """
        SELECT
            s.nct_id,
            s.brief_title,
            s.overall_status,
            s.study_type,
            s.enrollment,
            s.enrollment_type,
            d.primary_purpose,
            s.results_first_posted_date,
            (s.results_first_posted_date IS NOT NULL) AS results_posted
        FROM ctgov.studies AS s
        JOIN ctgov.designs AS d
            ON s.nct_id = d.nct_id
        WHERE s.study_type = 'INTERVENTIONAL'
          AND d.primary_purpose = 'PREVENTION'
          AND EXISTS (
              SELECT 1
              FROM ctgov.conditions AS c
              WHERE c.nct_id = s.nct_id
                AND (
                    c.name ~* '(^|[^[:alnum:]])(HIV|AIDS)([^[:alnum:]]|$)'
                    OR c.name ILIKE '%human immunodeficiency virus%'
                )
          )
        ORDER BY s.nct_id
    """

    with connection.cursor() as cursor:
        cursor.execute(query)
        return cursor.fetchall()

def candidate_number(connection):
    query = """
        SELECT COUNT(DISTINCT s.nct_id) AS candidate_count
        FROM ctgov.studies AS s
        JOIN ctgov.designs AS d
            ON s.nct_id = d.nct_id
        WHERE s.study_type = 'INTERVENTIONAL'
          AND d.primary_purpose = 'PREVENTION'
          AND EXISTS (
              SELECT 1
              FROM ctgov.conditions AS c
              WHERE c.nct_id = s.nct_id
                AND (
                    c.name ~* '(^|[^[:alnum:]])(HIV|AIDS)([^[:alnum:]]|$)'
                    OR c.name ILIKE '%human immunodeficiency virus%'
                )
          );"""

    with connection.cursor() as cursor:
        cursor.execute(query)
        result = cursor.fetchone()
        return result["candidate_count"] if result else 0


def count_candidates_by_results(connection):
    query = """
        SELECT
            (s.results_first_posted_date IS NOT NULL) AS results_posted,
            COUNT(DISTINCT s.nct_id) AS study_count
        FROM ctgov.studies AS s
        JOIN ctgov.designs AS d
            ON s.nct_id = d.nct_id
        WHERE s.study_type = 'INTERVENTIONAL'
          AND d.primary_purpose = 'PREVENTION'
          AND EXISTS (
              SELECT 1
              FROM ctgov.conditions AS c
              WHERE c.nct_id = s.nct_id
                AND (
                    c.name ~* '(^|[^[:alnum:]])(HIV|AIDS)([^[:alnum:]]|$)'
                    OR c.name ILIKE '%human immunodeficiency virus%'
                )
          )
        GROUP BY (s.results_first_posted_date IS NOT NULL)
        ORDER BY results_posted;
    """

    with connection.cursor() as cursor:
        cursor.execute(query)
        return cursor.fetchall()

def connect_to_sqlite():
    return sqlite3.connect("data/trials.db")

def create_trials_table(connection):
    query = """
        CREATE TABLE IF NOT EXISTS trials (
            nct_id TEXT PRIMARY KEY,
            brief_title TEXT,
            overall_status TEXT,
            study_type TEXT,
            enrollment INTEGER,
            enrollment_type TEXT,
            primary_purpose TEXT,
            results_first_posted_date TEXT,
            results_posted INTEGER NOT NULL,
            cohort_status TEXT NOT NULL DEFAULT 'candidate',
            ingested_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
    """

    connection.execute(query)
    connection.commit()


def save_trials_to_sqlite(connection, studies):
    query = """
        INSERT INTO trials (
            nct_id,
            brief_title,
            overall_status,
            study_type,
            enrollment,
            enrollment_type,
            primary_purpose,
            results_first_posted_date,
            results_posted
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(nct_id) DO UPDATE SET
            brief_title = excluded.brief_title,
            overall_status = excluded.overall_status,
            study_type = excluded.study_type,
            enrollment = excluded.enrollment,
            enrollment_type = excluded.enrollment_type,
            primary_purpose = excluded.primary_purpose,
            results_first_posted_date = excluded.results_first_posted_date,
            results_posted = excluded.results_posted,
            ingested_at = CURRENT_TIMESTAMP;
    """

    rows = []

    for study in studies:
        results_date = study["results_first_posted_date"]

        if results_date is not None:
            results_date = results_date.isoformat()

        rows.append(
            (
                study["nct_id"],
                study["brief_title"],
                study["overall_status"],
                study["study_type"],
                study["enrollment"],
                study["enrollment_type"],
                study["primary_purpose"],
                results_date,
                int(study["results_posted"]),
            )
        )

    connection.executemany(query, rows)
    connection.commit()

    return len(rows)

def main():
    with connect_to_aact() as connection:
        candidate_count = candidate_number(connection)
        result_counts = count_candidates_by_results(connection)
        studies = fetch_candidate_studies(connection)

    with connect_to_sqlite() as sqlite_connection:
        create_trials_table(sqlite_connection)
        saved_count = save_trials_to_sqlite(sqlite_connection, studies)

    print(f"Found {candidate_count} candidate studies")

    for row in result_counts:
        print(row)

    print(f"Fetched {len(studies)} candidate studies")

    for index, study in enumerate(studies, start=1):
        nct_id = study["nct_id"]

        print()
        print(f"{index}. {nct_id}")
        print(study["brief_title"])
        print(f"https://clinicaltrials.gov/study/{nct_id}")

if __name__ == "__main__":
    main()
