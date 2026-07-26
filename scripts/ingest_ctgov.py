import json
import sqlite3

import requests

CTGOV_API_URL = "https://clinicaltrials.gov/api/v2/studies"


def fetch_ctgov_study(nct_id):
    url = f"{CTGOV_API_URL}/{nct_id}"

    response = requests.get(url, timeout=30)
    response.raise_for_status()

    return response.json()

def connect_to_sqlite():
    connection = sqlite3.connect("data/trials.db")
    connection.execute("PRAGMA foreign_keys = ON")
    return connection

def create_ctgov_records_table(connection):
    query = """
        CREATE TABLE IF NOT EXISTS ctgov_records (
            nct_id TEXT PRIMARY KEY,
            has_results INTEGER NOT NULL,
            raw_json TEXT NOT NULL,
            fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (nct_id) REFERENCES trials(nct_id)
        );
    """

    connection.execute(query)
    connection.commit()

def save_ctgov_study(connection, study):
    nct_id = study["protocolSection"]["identificationModule"]["nctId"]
    has_results = int(study.get("hasResults", False))
    raw_json = json.dumps(study, ensure_ascii=False)

    query = """
        INSERT INTO ctgov_records (
            nct_id,
            has_results,
            raw_json
        )
        VALUES (?, ?, ?)
        ON CONFLICT(nct_id) DO UPDATE SET
            has_results = excluded.has_results,
            raw_json = excluded.raw_json,
            fetched_at = CURRENT_TIMESTAMP;
    """

    connection.execute(
        query,
        (nct_id, has_results, raw_json),
    )
    connection.commit()

    return nct_id
def get_pending_nct_ids(connection):
    query = """
        SELECT t.nct_id
        FROM trials AS t
        LEFT JOIN ctgov_records AS c
            ON t.nct_id = c.nct_id
        WHERE t.results_posted = 1
          AND c.nct_id IS NULL
        ORDER BY t.nct_id;
    """

    rows = connection.execute(query).fetchall()

    return [row[0] for row in rows]


def ingest_pending_studies(connection, nct_ids):
    saved_count = 0
    failed_count = 0
    total = len(nct_ids)

    for index, nct_id in enumerate(nct_ids, start=1):
        try:
            study = fetch_ctgov_study(nct_id)
            save_ctgov_study(connection, study)

            saved_count += 1
            print(f"[{index}/{total}] Saved {nct_id}")

        except requests.RequestException as error:
            failed_count += 1
            print(f"[{index}/{total}] Failed {nct_id}: {error}")

    return saved_count, failed_count

def main():
    with connect_to_sqlite() as connection:
        create_ctgov_records_table(connection)

        nct_ids = get_pending_nct_ids(connection)

        print(f"Found {len(nct_ids)} pending studies")

        saved_count, failed_count = ingest_pending_studies(
            connection,
            nct_ids,
        )

    print()
    print(f"Saved: {saved_count}")
    print(f"Failed: {failed_count}")


if __name__ == "__main__":
    main()