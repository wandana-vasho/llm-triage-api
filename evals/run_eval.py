"""
Runs all 8 eval cases against the live /triage endpoint and reports
how many matched on category (the key field).

Usage: python3 evals/run_eval.py [--url http://127.0.0.1:8000]
"""
import json
import sys
import argparse
from pathlib import Path
import urllib.request
import urllib.error

CASES_PATH = Path(__file__).parent / "cases.json"


def call_endpoint(url: str, text: str) -> dict:
    data = json.dumps({"text": text}).encode()
    req = urllib.request.Request(
        f"{url}/triage", data=data,
        headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=35) as resp:
        return json.loads(resp.read())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    cases = json.loads(CASES_PATH.read_text())
    results = []
    matched = 0

    for case in cases:
        try:
            output = call_endpoint(args.url, case["text"])
            actual_category = output.get("category")
            is_match = actual_category == case["expected_category"]
            if is_match:
                matched += 1
            results.append({
                "id": case["id"],
                "text": case["text"][:60] + ("..." if len(case["text"]) > 60 else ""),
                "expected": case["expected_category"],
                "actual": actual_category,
                "match": is_match,
            })
        except (urllib.error.URLError, urllib.error.HTTPError) as e:
            results.append({
                "id": case["id"], "text": case["text"][:60],
                "expected": case["expected_category"], "actual": f"ERROR: {e}",
                "match": False,
            })

    print(f"\n{'ID':<4}{'Match':<7}{'Expected':<12}{'Actual':<12}Text")
    print("-" * 80)
    for r in results:
        mark = "✓" if r["match"] else "✗"
        print(f"{r['id']:<4}{mark:<7}{r['expected']:<12}{str(r['actual']):<12}{r['text']}")

    score = f"{matched}/{len(cases)}"
    print(f"\nScore: {score} ({matched/len(cases)*100:.0f}%)")

    failed = [r for r in results if not r["match"]]
    if failed:
        print("\nFailed cases:")
        for r in failed:
            print(f"  #{r['id']}: expected {r['expected']}, got {r['actual']}")

    return matched, len(cases)


if __name__ == "__main__":
    main()
