"""Run a single live smoke test or the workbook-backed DVWA test set."""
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
LIVE_RESULTS_PATH = RESULTS_DIR / "live_scan_results.csv"
DATASET_RESULTS_PATH = RESULTS_DIR / "dataset_scan_results.csv"


def _detector_input(case: dict[str, Any]) -> dict[str, Any]:
    """Pass only observed evidence to the model; keep labels out of its prompt."""
    allowed_fields = (
        "test_id", "source", "xss_type", "endpoint", "payload", "input_location",
        "security_level", "live_evidence", "browser_execution_confirmed", "payload_reflected",
    )
    return {key: case[key] for key in allowed_fields if key in case}


def _print_recommendation(case: dict[str, Any], rag_result: dict[str, Any]) -> None:
    if case.get("browser_execution_confirmed"):
        status = "Vulnerability confirmed"
        what = "The browser executed the test JavaScript during this case."
        why = "An attacker may be able to make a visitor's browser run unwanted script."
        action = "Apply a context-appropriate fix and rerun this same test to verify it."
    elif case.get("payload_reflected"):
        status = "Payload reflected; no execution observed"
        what = "The test marker appeared in the rendered page, but the alert did not fire."
        why = "Reflection alone does not prove XSS; review the output context and browser evidence."
        action = "Review encoding/sanitization and test additional payloads before concluding."
    else:
        status = "No execution observed"
        what = "The marker was not found in the rendered page and no matching alert fired."
        why = "This result applies to this payload and setting; it does not establish that the app is safe."
        action = "Confirm the URL, login, and security level, then continue with other cases."
    print(f"{case.get('test_id')} - {case.get('xss_type')} XSS ({case.get('security_level', 'live')})")
    print(f"Result: {status}")
    print(f"What happened: {what}")
    print(f"Why this matters: {why}")
    print(f"Recommended action: {action}")
    print(f"RAG assessment: {rag_result.get('prediction', 'uncertain')} — {rag_result.get('explanation', '')}")


def _analyze_cases(cases: list[dict[str, Any]], output_path: Path,
                   target: str) -> Path:
    if not cases:
        raise RuntimeError("No test cases were returned by the scanner.")
    rows = []
    for case in cases:
        started = time.perf_counter()
        try:
            rag_result = detect_xss(_detector_input(case))
        except Exception as exc:
            rag_result = {
                "prediction": "uncertain", "explanation": f"Detector failed: {exc}",
                "evidence": "", "retrieved_sources": [], "remediation": "",
                "fixed_code": "", "remediation_explanation": "", "error": str(exc),
            }
        elapsed = round(time.perf_counter() - started, 3)
        row = {
            "test_id": case.get("test_id", ""),
            "target": target,
            "xss_type": case.get("xss_type", ""),
            "endpoint": case.get("endpoint", ""),
            "requested_endpoint": case.get("requested_endpoint", ""),
            "payload": case.get("payload", ""),
            "input_location": case.get("input_location", ""),
            "security_level": case.get("security_level", ""),
            "ground_truth": case.get("ground_truth", ""),
            "expected_behavior": case.get("expected_behavior", ""),
            "live_evidence": case.get("live_evidence", ""),
            "browser_execution_confirmed": case.get("browser_execution_confirmed", False),
            "payload_reflected": case.get("payload_reflected", False),
            "prediction": rag_result.get("prediction", "uncertain"),
            "rag_prediction": rag_result.get("prediction", "uncertain"),
            "explanation": rag_result.get("explanation", ""),
            "detector_evidence": rag_result.get("evidence", ""),
            "retrieved_sources": json.dumps(rag_result.get("retrieved_sources", []), ensure_ascii=False),
            "detection_time_seconds": elapsed,
            "remediation": rag_result.get("remediation", ""),
            "fixed_code": rag_result.get("fixed_code", ""),
            "remediation_explanation": rag_result.get("remediation_explanation", ""),
            "error": case.get("error", "") or rag_result.get("error", ""),
        }
        rows.append(row)
        _print_recommendation(case, rag_result)
        print(f"Recorded detector time: {elapsed:.3f} seconds\n")
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(output_path, index=False, encoding="utf-8-sig")
    print(f"Detailed results saved to: {output_path}")
    return output_path


def run_live_scan(target: str, url: str) -> Path:
    from live_scan import scan_target
    print(f"Starting live proof-of-concept scan: {target} at {url}")
    cases = scan_target(target, url)
    return _analyze_cases(cases, LIVE_RESULTS_PATH, target)


def run_dataset_scan(url: str, workbook: Path, selected_ids: set[str] | None,
                     xss_type: str | None) -> Path:
    from live_scan import scan_dvwa_dataset
    print(f"Starting DVWA workbook scan: {workbook}")
    cases = scan_dvwa_dataset(url, workbook, selected_ids, xss_type)
    return _analyze_cases(cases, DATASET_RESULTS_PATH, "dvwa")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run live XSS checks against local lab applications.")
    parser.add_argument("--mode", choices=["live", "dataset"], default="live")
    parser.add_argument("--target", choices=["dvwa", "juice_shop"], default="dvwa")
    parser.add_argument("--url", required=True, help="Local app base URL, e.g. http://localhost/DVWA/")
    parser.add_argument("--workbook", type=Path, default=BASE_DIR / "dataset" / "TestCases.xlsx")
    parser.add_argument("--test-id", nargs="+", help="Optional IDs to run, e.g. --test-id XSS_003 XSS_009")
    parser.add_argument("--xss-type", choices=["Reflected", "Stored", "DOM"], help="Optional dataset category filter")
    args = parser.parse_args()

    if args.mode == "dataset":
        if args.target != "dvwa":
            parser.error("The workbook dataset mode currently supports DVWA cases only.")
        run_dataset_scan(args.url, args.workbook,
                         set(args.test_id) if args.test_id else None,
                         args.xss_type)
    else:
        run_live_scan(args.target, args.url)


if __name__ == "__main__":
    main()
