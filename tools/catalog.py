"""Validate local conjecture records and produce a transparent ranking."""

import argparse
from datetime import datetime, timedelta
import json
import math
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DIMENSIONS = (
    "tractability",
    "decomposability",
    "formalization",
    "computational_leverage",
    "prize_value",
    "prize_credibility",
)
STATUSES = {
    "DISCOVERED", "SCREENED", "EXPLORING", "PROMISING", "FORMALIZING",
    "VERIFIED", "REVIEWED", "SUBMITTED", "PARKED", "CLOSED",
}
REQUIRED_TEXT = (
    "title", "statement_reference", "statement", "field", "status", "next_action",
)
PRIZE_FIELDS = (
    "amount", "currency", "sponsor", "source_url", "eligibility", "ai_policy",
    "deadline", "checked_at_utc",
)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def source_url(value):
    if not nonempty(value):
        return False
    try:
        parts = urlsplit(value)
    except ValueError:
        return False
    return parts.scheme in {"https", "http"} and bool(parts.hostname)


def utc_timestamp(value):
    if not nonempty(value):
        return False
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return False
    return parsed.utcoffset() == timedelta(0)


def number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def validate(record, filename):
    if not isinstance(record, dict):
        return ["record must be a JSON object"]

    errors = []
    identifier = record.get("id")
    if not nonempty(identifier) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", identifier):
        errors.append("id must use lowercase letters, digits and single hyphens")
    elif filename != f"{identifier}.json":
        errors.append("filename must match id")

    for key in REQUIRED_TEXT:
        if not nonempty(record.get(key)):
            errors.append(f"{key} must be nonempty text")
    if nonempty(record.get("status")) and record["status"] not in STATUSES:
        errors.append("status is outside the research funnel")
    if not source_url(record.get("source_url")):
        errors.append("source_url must be an HTTP(S) URL")
    if not utc_timestamp(record.get("status_checked_at_utc")):
        errors.append("status_checked_at_utc must be an ISO 8601 UTC timestamp")
    if not isinstance(record.get("literature"), list):
        errors.append("literature must be an array")
    if "problem_directory" not in record or record["problem_directory"] not in (
        None, f"problems/{identifier}",
    ):
        errors.append("problem_directory must be null or problems/<id>")

    prize = record.get("prize")
    if not isinstance(prize, dict):
        errors.append("prize must be an object")
    else:
        for key in PRIZE_FIELDS:
            if key not in prize:
                errors.append(f"missing prize.{key}")
            elif prize[key] is not None and key not in {"amount", "checked_at_utc", "source_url"}:
                if not nonempty(prize[key]):
                    errors.append(f"prize.{key} must be null or nonempty text")
        amount = prize.get("amount")
        if amount is not None and (
            not number(amount) or amount < 0 or not nonempty(prize.get("currency"))
        ):
            errors.append("a known prize amount requires a nonnegative number and a currency")
        if prize.get("source_url") is not None and not source_url(prize["source_url"]):
            errors.append("prize.source_url must be null or an HTTP(S) URL")
        if prize.get("checked_at_utc") is not None and not utc_timestamp(prize["checked_at_utc"]):
            errors.append("prize.checked_at_utc must be null or an ISO 8601 UTC timestamp")

    scores = record.get("scores")
    if not isinstance(scores, dict):
        errors.append("scores must be an object")
    else:
        evidence = scores.get("evidence")
        if not isinstance(evidence, dict):
            errors.append("scores.evidence must be an object")
            evidence = {}
        for dimension in DIMENSIONS:
            if dimension not in scores:
                errors.append(f"missing scores.{dimension}")
                continue
            value = scores[dimension]
            if value is None:
                continue
            if not number(value) or not 0 <= value <= 5:
                errors.append(f"scores.{dimension} must be null or a number between 0 and 5")
            if not nonempty(evidence.get(dimension)):
                errors.append(f"scores.{dimension} requires evidence")
    return errors


def read_catalog(directory):
    if not directory.is_dir():
        raise ValueError(f"catalog directory does not exist: {directory}")

    records = []
    errors = []
    for path in sorted(directory.glob("*.json")):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            problems = validate(record, path.name)
        except (OSError, ValueError) as error:
            problems = [str(error)]
        if problems:
            errors.extend(f"{path.name}: {problem}" for problem in problems)
        else:
            records.append(record)
    if errors:
        raise ValueError("\n".join(errors))
    return records


def read_weights(config):
    with config.open(encoding="utf-8") as stream:
        weights = json.load(stream)["ranking_weights"]
    if not isinstance(weights, dict) or set(weights) != set(DIMENSIONS) or any(
        not number(weight) or weight <= 0 for weight in weights.values()
    ) or not math.isclose(sum(weights.values()), 1):
        raise ValueError("ranking weights must cover all six dimensions and sum to 1")
    return weights


def rank(records, weights):
    scored = []
    for record in records:
        if record["status"] == "CLOSED":
            continue
        observed = [
            (weights[dimension], record["scores"][dimension])
            for dimension in DIMENSIONS if record["scores"][dimension] is not None
        ]
        coverage = sum(weight for weight, _ in observed)
        score = sum(weight * value for weight, value in observed) / coverage if coverage else None
        scored.append((record, score, coverage))

    return sorted(
        scored,
        key=lambda row: (row[1] is None, -(row[1] or 0), -row[2], row[0]["id"]),
    )


def render_report(records, ranking):
    rows = [
        "# Catalog ranking",
        "",
        f"{len(records)} records validated. Unknown dimensions are omitted from the mean.",
        "Coverage is the share of ranking weight with an observed score.",
        "",
        "| ID | Research status | Score / 5 | Coverage |",
        "| --- | --- | ---: | ---: |",
    ]
    for record, score, coverage in ranking:
        shown_score = f"{score:.3f}" if score is not None else "—"
        rows.append(f"| {record['id']} | {record['status']} | {shown_score} | {coverage:.0%} |")
    return "\n".join(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["validate", "rank", "report"])
    parser.add_argument("--catalog", type=Path, default=ROOT / "catalog")
    parser.add_argument("--config", type=Path, default=ROOT / "config/research.json")
    args = parser.parse_args()
    try:
        records = read_catalog(args.catalog)
        if args.action == "validate":
            print(f"{len(records)} record(s) validated")
            return 0
        ranking = rank(records, read_weights(args.config))
        if args.action == "report":
            print(render_report(records, ranking))
        else:
            for record, score, coverage in ranking:
                shown_score = f"{score:.3f}" if score is not None else "—"
                print(f"{record['id']}\t{shown_score}\t{coverage:.0%}\t{record['status']}")
        return 0
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
