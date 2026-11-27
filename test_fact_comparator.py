"""Opt-in live fact comparison; default pytest does not collect this script."""

import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Explicitly allow model requests")
    if not parser.parse_args().live:
        parser.error("The live model runner requires --live.")

    from features.fact_comparator import compare_facts

    path = Path(__file__).parent / "evaluation" / "fact_comparator_live_cases.json"
    for case in json.loads(path.read_text(encoding="utf-8")):
        try:
            result = compare_facts(case["first"], case["second"])
            print(case["case_id"], "expected:", case["expected_status"], "observed:", result["status"])
        except Exception as error:
            print(case["case_id"], "failed:", type(error).__name__)


if __name__ == "__main__":
    main()
