import csv
import sqlite3
from collections import defaultdict


DATABASE_PATH = "data/trials.db"
UNAIDS_PATH = (
    "data/raw/unaids/estimates_2025/"
    "Estimates_2025_en.csv"
)

INDICATOR_ID = "NEW_INFECTIONS"
DATASET_VERSION = "2025"
SOURCE_NAME = "UNAIDS"

SUBGROUPS = {
    "Females All ages estimate": "female",
    "Males All ages estimate": "male",
    "All ages estimate": "all",
}

COUNTRY_NAME_MAP = {
    "United Republic of Tanzania": "Tanzania",
}


def load_unaids_records():
    grouped_records = defaultdict(dict)

    with open(
        UNAIDS_PATH,
        encoding="utf-8-sig",
        newline="",
    ) as csv_file:
        reader = csv.DictReader(csv_file)

        for row in reader:
            if row["Indicator_GId"] != INDICATOR_ID:
                continue

            if row["Subgroup"] not in SUBGROUPS:
                continue

            if row["Area Level"] != "2":
                continue

            value = row["Data value"].strip()

            if not value:
                continue

            try:
                numeric_value = float(value)
                year = int(row["Time Period"])
            except ValueError:
                continue

            country = COUNTRY_NAME_MAP.get(
                row["Area"],
                row["Area"],
            )
            subgroup = SUBGROUPS[row["Subgroup"]]

            grouped_records[(country, year)][subgroup] = (
                numeric_value
            )

    records = []

    for (country, year), values in grouped_records.items():
        female = values.get("female")
        male = values.get("male")
        reported_all = values.get("all")

        if female is None or male is None:
            continue

        sex_total = female + male

        if sex_total <= 0:
            continue

        records.append((
            country,
            year,
            female,
            male,
            reported_all,
            female / sex_total,
            SOURCE_NAME,
            DATASET_VERSION,
        ))

    return records


def create_reference_table(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS reference_populations (
            country TEXT NOT NULL,
            year INTEGER NOT NULL,
            female_new_infections REAL NOT NULL,
            male_new_infections REAL NOT NULL,
            reported_all_new_infections REAL,
            reference_female_proportion REAL NOT NULL,
            source TEXT NOT NULL,
            dataset_version TEXT NOT NULL,
            imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (
                country,
                year,
                source,
                dataset_version
            )
        );
    """)


def save_reference_records(connection, records):
    connection.executemany("""
        INSERT INTO reference_populations (
            country,
            year,
            female_new_infections,
            male_new_infections,
            reported_all_new_infections,
            reference_female_proportion,
            source,
            dataset_version
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(
            country,
            year,
            source,
            dataset_version
        ) DO UPDATE SET
            female_new_infections =
                excluded.female_new_infections,
            male_new_infections =
                excluded.male_new_infections,
            reported_all_new_infections =
                excluded.reported_all_new_infections,
            reference_female_proportion =
                excluded.reference_female_proportion,
            imported_at = CURRENT_TIMESTAMP;
    """, records)


def main():
    records = load_unaids_records()

    with sqlite3.connect(DATABASE_PATH) as connection:
        create_reference_table(connection)
        save_reference_records(connection, records)

    print(f"Imported UNAIDS reference records: {len(records)}")


if __name__ == "__main__":
    main()
