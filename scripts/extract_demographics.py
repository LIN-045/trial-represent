import json
import sqlite3
from collections import Counter


DEMOGRAPHIC_SEX_TITLES = {
    "sex: female, male",
    "sex/gender, customized",
}
STANDARD_SEX_TITLE = "sex: female, male"

def connect_to_sqlite():
    return sqlite3.connect("data/trials.db")


def load_result_records(connection):
    query = """
        SELECT c.nct_id, c.raw_json
        FROM ctgov_records AS c
        JOIN trials AS t
            ON c.nct_id = t.nct_id
        WHERE t.results_posted = 1
        ORDER BY c.nct_id;
    """

    return connection.execute(query).fetchall()


def get_baseline_measures(study):
    return (
        study
        .get("resultsSection", {})
        .get("baselineCharacteristicsModule", {})
        .get("measures", [])
    )


def profile_baseline_titles(records):
    all_titles = Counter()
    sex_gender_titles = Counter()
    studies_with_baseline = 0
    studies_with_sex_gender = set()

    for nct_id, raw_json in records:
        study = json.loads(raw_json)
        measures = get_baseline_measures(study)

        if measures:
            studies_with_baseline += 1

        for measure in measures:
            title = measure.get("title", "").strip()

            if not title:
                continue

            all_titles[title] += 1

            normalized_title = title.lower()

            if normalized_title in DEMOGRAPHIC_SEX_TITLES:
                sex_gender_titles[title] += 1
                studies_with_sex_gender.add(nct_id)

    return {
        "all_titles": all_titles,
        "sex_gender_titles": sex_gender_titles,
        "studies_with_baseline": studies_with_baseline,
        "studies_with_sex_gender": studies_with_sex_gender,
    }

def profile_standard_sex_measures(records):
    stats = Counter()

    for _, raw_json in records:
        study = json.loads(raw_json)

        baseline_module = (
            study
            .get("resultsSection", {})
            .get("baselineCharacteristicsModule", {})
        )

        measures = baseline_module.get("measures", [])
        groups = baseline_module.get("groups", [])

        standard_measure = next(
            (
                measure
                for measure in measures
                if measure.get("title", "").strip().lower()
                == STANDARD_SEX_TITLE
            ),
            None,
        )

        if standard_measure is None:
            continue

        stats["standard_sex_studies"] += 1

        total_group_ids = {
            group["id"]
            for group in groups
            if group.get("title", "").strip().lower() == "total"
        }

        if total_group_ids:
            stats["with_total_group"] += 1
        else:
            stats["without_total_group"] += 1

        categories = {}

        for measure_class in standard_measure.get("classes", []):
            for category in measure_class.get("categories", []):
                category_title = category.get("title", "").strip().lower()

                if category_title:
                    categories[category_title] = category

        if "female" not in categories:
            stats["missing_female_category"] += 1

        if "male" not in categories:
            stats["missing_male_category"] += 1

        has_non_integer_value = False

        for category_name in ("female", "male"):
            category = categories.get(category_name)

            if category is None:
                continue

            for measurement in category.get("measurements", []):
                value = measurement.get("value", "")

                try:
                    int(value.replace(",", ""))
                except (ValueError, AttributeError):
                    has_non_integer_value = True

        if has_non_integer_value:
            stats["with_non_integer_values"] += 1

        female_total_found = False
        male_total_found = False

        if "female" in categories:
            female_total_found = any(
                measurement.get("groupId") in total_group_ids
                for measurement in categories["female"].get(
                    "measurements", []
                )
            )

        if "male" in categories:
            male_total_found = any(
                measurement.get("groupId") in total_group_ids
                for measurement in categories["male"].get(
                    "measurements", []
                )
            )

        if female_total_found and male_total_found:
            stats["with_usable_total_values"] += 1
        else:
            stats["without_usable_total_values"] += 1

    return stats

def create_demographics_table(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS trial_demographics (
            nct_id TEXT PRIMARY KEY,
            female_count INTEGER,
            male_count INTEGER,
            sex_total INTEGER,
            female_proportion REAL,
            extraction_method TEXT,
            extraction_status TEXT NOT NULL,
            measure_description TEXT,
            extracted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (nct_id) REFERENCES trials (nct_id)
        );
    """)

def get_total_value(category, total_group_ids):
    total_measurements = [
        measurement
        for measurement in category.get("measurements", [])
        if measurement.get("groupId") in total_group_ids
    ]

    if len(total_measurements) != 1:
        return None

    value = total_measurements[0].get("value")

    try:
        return int(value.replace(",", ""))
    except (ValueError, AttributeError):
        return None

def extract_standard_sex(study):
    baseline_module = (
        study
        .get("resultsSection", {})
        .get("baselineCharacteristicsModule", {})
    )

    groups = baseline_module.get("groups", [])
    measures = baseline_module.get("measures", [])

    standard_measures = [
        measure
        for measure in measures
        if measure.get("title", "").strip().lower()
        == STANDARD_SEX_TITLE
    ]

    if not standard_measures:
        return None

    if len(standard_measures) > 1:
        return {
            "female_count": None,
            "male_count": None,
            "sex_total": None,
            "female_proportion": None,
            "extraction_method": None,
            "extraction_status": "needs_review_multiple_measures",
            "measure_description": None,
        }

    measure = standard_measures[0]

    total_group_ids = {
        group.get("id")
        for group in groups
        if group.get("title", "").strip().lower() == "total"
    }

    categories = []

    for measure_class in measure.get("classes", []):
        categories.extend(measure_class.get("categories", []))

    female_categories = [
        category
        for category in categories
        if category.get("title", "").strip().lower() == "female"
    ]

    male_categories = [
        category
        for category in categories
        if category.get("title", "").strip().lower() == "male"
    ]

    if (
        len(female_categories) != 1
        or len(male_categories) != 1
        or not total_group_ids
    ):
        return {
            "female_count": None,
            "male_count": None,
            "sex_total": None,
            "female_proportion": None,
            "extraction_method": None,
            "extraction_status": "needs_review_no_usable_total",
            "measure_description": measure.get("description"),
        }

    female_count = get_total_value(
        female_categories[0],
        total_group_ids,
    )
    male_count = get_total_value(
        male_categories[0],
        total_group_ids,
    )

    if female_count is None or male_count is None:
        return {
            "female_count": None,
            "male_count": None,
            "sex_total": None,
            "female_proportion": None,
            "extraction_method": None,
            "extraction_status": "needs_review_no_usable_total",
            "measure_description": measure.get("description"),
        }

    sex_total = female_count + male_count

    if sex_total == 0:
        return {
            "female_count": female_count,
            "male_count": male_count,
            "sex_total": sex_total,
            "female_proportion": None,
            "extraction_method": "total_group",
            "extraction_status": "needs_review_zero_total",
            "measure_description": measure.get("description"),
        }

    return {
        "female_count": female_count,
        "male_count": male_count,
        "sex_total": sex_total,
        "female_proportion": female_count / sex_total,
        "extraction_method": "total_group",
        "extraction_status": "extracted",
        "measure_description": measure.get("description"),
    }

def extract_demographics(records):
    rows = []

    for nct_id, raw_json in records:
        study = json.loads(raw_json)
        result = extract_standard_sex(study)

        if result is None:
            continue

        rows.append((
            nct_id,
            result["female_count"],
            result["male_count"],
            result["sex_total"],
            result["female_proportion"],
            result["extraction_method"],
            result["extraction_status"],
            result["measure_description"],
        ))

    return rows

def save_demographics(connection, rows):
    connection.executemany("""
        INSERT INTO trial_demographics (
            nct_id,
            female_count,
            male_count,
            sex_total,
            female_proportion,
            extraction_method,
            extraction_status,
            measure_description
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(nct_id) DO UPDATE SET
            female_count = excluded.female_count,
            male_count = excluded.male_count,
            sex_total = excluded.sex_total,
            female_proportion = excluded.female_proportion,
            extraction_method = excluded.extraction_method,
            extraction_status = excluded.extraction_status,
            measure_description = excluded.measure_description,
            extracted_at = CURRENT_TIMESTAMP;
    """, rows)


def main():
    with connect_to_sqlite() as connection:
        records = load_result_records(connection)
        demographics = extract_demographics(records)

        create_demographics_table(connection)
        save_demographics(connection, demographics)

    profile = profile_baseline_titles(records)

    print(f"Loaded result records: {len(records)}")
    print(
        "Studies with baseline measures: "
        f"{profile['studies_with_baseline']}"
    )
    print(
        "Studies with candidate sex/gender measures: "
        f"{len(profile['studies_with_sex_gender'])}"
    )

    print()
    print("Candidate sex/gender measure titles:")

    for title, count in profile["sex_gender_titles"].most_common():
        print(f"{count:>4}  {title}")

        standard_stats = profile_standard_sex_measures(records)

    print()
    print("Standard sex measure structure:")

    stat_names = [
        "standard_sex_studies",
        "with_total_group",
        "without_total_group",
        "missing_female_category",
        "missing_male_category",
        "with_non_integer_values",
        "with_usable_total_values",
        "without_usable_total_values",
    ]

    for name in stat_names:
        print(f"{name}: {standard_stats[name]}")

        extraction_statuses = Counter(
        row[6] for row in demographics
    )

    print()
    print(f"Saved demographic records: {len(demographics)}")

    for status, count in extraction_statuses.items():
        print(f"{status}: {count}")


if __name__ == "__main__":
    main()
