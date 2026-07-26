import json
import sqlite3


DATABASE_PATH = "data/trials.db"


def connect_to_sqlite():
    return sqlite3.connect(DATABASE_PATH)


def load_records(connection):
    query = """
        SELECT c.nct_id, c.raw_json
        FROM ctgov_records AS c
        JOIN trial_demographics AS d
            ON d.nct_id = c.nct_id
        WHERE d.extraction_status = 'extracted'
        ORDER BY c.nct_id;
    """

    return connection.execute(query).fetchall()


def create_tables(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS trial_context (
            nct_id TEXT PRIMARY KEY,
            start_year INTEGER,
            eligibility_sex TEXT,
            minimum_age TEXT,
            maximum_age TEXT,
            healthy_volunteers INTEGER,
            extracted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (nct_id) REFERENCES trials (nct_id)
        );
    """)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS trial_countries (
            nct_id TEXT NOT NULL,
            country TEXT NOT NULL,
            PRIMARY KEY (nct_id, country),
            FOREIGN KEY (nct_id) REFERENCES trials (nct_id)
        );
    """)


def extract_start_year(status_module):
    start_date = (
        status_module
        .get("startDateStruct", {})
        .get("date")
    )

    if not start_date:
        return None

    try:
        return int(start_date[:4])
    except (ValueError, TypeError):
        return None


def extract_context(nct_id, raw_json):
    study = json.loads(raw_json)
    protocol = study.get("protocolSection", {})

    status_module = protocol.get("statusModule", {})
    eligibility_module = protocol.get("eligibilityModule", {})
    locations_module = protocol.get("contactsLocationsModule", {})

    countries = {
        location.get("country", "").strip()
        for location in locations_module.get("locations", [])
        if location.get("country", "").strip()
    }

    healthy_volunteers = eligibility_module.get("healthyVolunteers")

    if healthy_volunteers is True:
        healthy_volunteers_value = 1
    elif healthy_volunteers is False:
        healthy_volunteers_value = 0
    else:
        healthy_volunteers_value = None

    context = (
        nct_id,
        extract_start_year(status_module),
        eligibility_module.get("sex"),
        eligibility_module.get("minimumAge"),
        eligibility_module.get("maximumAge"),
        healthy_volunteers_value,
    )

    country_rows = [
        (nct_id, country)
        for country in sorted(countries)
    ]

    return context, country_rows


def save_context(connection, context_rows, country_rows):
    connection.executemany("""
        INSERT INTO trial_context (
            nct_id,
            start_year,
            eligibility_sex,
            minimum_age,
            maximum_age,
            healthy_volunteers
        )
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(nct_id) DO UPDATE SET
            start_year = excluded.start_year,
            eligibility_sex = excluded.eligibility_sex,
            minimum_age = excluded.minimum_age,
            maximum_age = excluded.maximum_age,
            healthy_volunteers = excluded.healthy_volunteers,
            extracted_at = CURRENT_TIMESTAMP;
    """, context_rows)

    nct_ids = [(row[0],) for row in context_rows]

    connection.executemany("""
        DELETE FROM trial_countries
        WHERE nct_id = ?;
    """, nct_ids)

    connection.executemany("""
        INSERT INTO trial_countries (
            nct_id,
            country
        )
        VALUES (?, ?);
    """, country_rows)


def main():
    with connect_to_sqlite() as connection:
        create_tables(connection)
        records = load_records(connection)

        context_rows = []
        country_rows = []

        for nct_id, raw_json in records:
            context, countries = extract_context(nct_id, raw_json)
            context_rows.append(context)
            country_rows.extend(countries)

        save_context(
            connection,
            context_rows,
            country_rows,
        )

    print(f"Saved trial context records: {len(context_rows)}")
    print(f"Saved trial-country records: {len(country_rows)}")


if __name__ == "__main__":
    main()