"""Live XSS scan runner for the RAG XSS Detection project.

Run a targeted browser test against a local DVWA or Juice Shop instance,
pass the collected evidence to rag_detector.detect_xss(), and save the
assessment to results/live_scan_results.csv.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import pandas as pd

from rag_detector import detect_xss

BASE_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BASE_DIR / "results"
RESULTS_PATH = RESULTS_DIR / "live_scan_results.csv"


def run_live_scan(target: str, url: str) -> Path:
    """Run the live browser test and analyze each returned case."""
    from live_scan import scan_target

    print(f"Starting live scan: {target}")
    print(f"Target URL: {url}")

    live_cases = scan_target(target, url)
    if not live_cases:
        raise RuntimeError("The live scanner did not return any test cases.")

    results: list[dict[str, Any]] = []

    for case in live_cases:
        test_id = case.get("test_id", "LIVE_TEST")
        print(f"\nAnalyzing live test: {test_id}")
        start_time = time.perf_counter()

        try:
            detector_result = detect_xss(case)
            elapsed = time.perf_counter() - start_time
            prediction = detector_result.get("prediction", "uncertain")

            row = {
                "test_id": test_id,
                "target": target,
                "xss_type": case.get("xss_type", ""),
                "endpoint": case.get("endpoint", ""),
                "payload": case.get("payload", ""),
                "live_evidence": case.get("live_evidence", ""),
                "browser_execution_confirmed": case.get(
                    "browser_execution_confirmed", False
                ),
                "payload_reflected": case.get("payload_reflected", False),
                "prediction": prediction,
                # Keep this column name too for compatibility with prior result sheets.
                "rag_prediction": prediction,
                "explanation": detector_result.get("explanation", ""),
                "detector_evidence": detector_result.get("evidence", ""),
                "retrieved_sources": json.dumps(
                    detector_result.get("retrieved_sources", []),
                    ensure_ascii=False,
                ),
                "detection_time_seconds": round(elapsed, 3),
                "remediation": detector_result.get("remediation", ""),
                "fixed_code": detector_result.get("fixed_code", ""),
                "remediation_explanation": detector_result.get(
                    "remediation_explanation", ""
                ),
                "error": detector_result.get("error", ""),
            }
            results.append(row)

            print(f"RAG prediction: {prediction}")
            print(f"Explanation: {row['explanation']}")
            if row["error"]:
                print(f"Detector error: {row['error']}")

        except Exception as exc:
            elapsed = time.perf_counter() - start_time
            results.append({
                "test_id": test_id,
                "target": target,
                "xss_type": case.get("xss_type", ""),
                "endpoint": case.get("endpoint", ""),
                "payload": case.get("payload", ""),
                "live_evidence": case.get("live_evidence", ""),
                "browser_execution_confirmed": case.get(
                    "browser_execution_confirmed", False
                ),
                "payload_reflected": case.get("payload_reflected", False),
                "prediction": "uncertain",
                "rag_prediction": "uncertain",
                "explanation": "",
                "detector_evidence": "",
                "retrieved_sources": "[]",
                "detection_time_seconds": round(elapsed, 3),
                "remediation": "",
                "fixed_code": "",
                "remediation_explanation": "",
                "error": str(exc),
            })
            print(f"Detection failed for {test_id}: {exc}")

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(results).to_csv(RESULTS_PATH, index=False, encoding="utf-8-sig")
    print(f"\nLive scan results saved to: {RESULTS_PATH}")
    return RESULTS_PATH


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run a live RAG-based XSS test against a local lab application."
    )
    parser.add_argument(
        "--mode",
        choices=["live"],
        default="live",
        help="This runner currently supports live scanning only.",
    )
    parser.add_argument(
        "--target",
        required=True,
        choices=["dvwa", "juice_shop"],
        help="Local lab application to test.",
    )
    parser.add_argument(
        "--url",
        required=True,
        help="Base URL of your local DVWA or Juice Shop instance.",
    )
    args = parser.parse_args()

    run_live_scan(args.target, args.url)


if __name__ == "__main__":
    main()