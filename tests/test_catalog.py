import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.catalog import DIMENSIONS, rank, read_catalog, render_report, validate


def entry(identifier="candidate", value=4):
    return {
        "id": identifier,
        "title": "Test conjecture",
        "source_url": "https://example.org/source",
        "statement_reference": "Section 1",
        "statement": "A test statement.",
        "field": "number theory",
        "status": "SCREENED",
        "status_checked_at_utc": "2026-12-01T00:00:00Z",
        "prize": {
            key: None for key in (
                "amount", "currency", "sponsor", "source_url", "eligibility",
                "ai_policy", "deadline", "checked_at_utc",
            )
        },
        "scores": {
            **dict.fromkeys(DIMENSIONS),
            "tractability": value,
            "evidence": {"tractability": "Small exact models are available."},
        },
        "literature": [],
        "next_action": "Try a small model.",
        "problem_directory": None,
    }


class CatalogTest(unittest.TestCase):
    def test_valid_record(self):
        self.assertEqual(validate(entry(), "candidate.json"), [])

    def test_missing_evidence_and_invalid_numeric_values(self):
        record = entry(value=True)
        record["scores"]["evidence"] = {}
        record["prize"]["amount"] = 100
        errors = validate(record, "wrong.json")
        self.assertIn("filename must match id", errors)
        self.assertIn("scores.tractability requires evidence", errors)
        self.assertIn("scores.tractability must be null or a number between 0 and 5", errors)
        self.assertTrue(any("currency" in error for error in errors))

    def test_reports_unknown_columns_without_zero_imputation(self):
        unknown = entry("unknown", None)
        closed = entry("closed", 5)
        closed["status"] = "CLOSED"
        known = entry("known")
        records = [unknown, closed, known]
        ranking = rank(records, dict.fromkeys(DIMENSIONS, 1 / 6))
        self.assertEqual([row[0]["id"] for row in ranking], ["known", "unknown"])
        self.assertEqual(ranking[0][1:], (4, 1 / 6))
        self.assertEqual(ranking[1][1:], (None, 0))
        self.assertIn("| unknown | SCREENED | — | 0% |", render_report(records, ranking))

    def test_invalid_file_is_reported_with_filename(self):
        with TemporaryDirectory() as directory:
            tmp = Path(directory)
            (tmp / "candidate.json").write_text(json.dumps(entry()), encoding="utf-8")
            (tmp / "broken.json").write_text("{", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, r"broken\.json:"):
                read_catalog(tmp)


if __name__ == "__main__":
    unittest.main()
