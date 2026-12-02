
from pathlib import Path
import pandas as pd
import time
import argparse

from rag_detector import detect_xss


# Project paths
BASE_DIR = Path(__file__).resolve().parent

DATASET_PATH = BASE_DIR / "dataset" / "TestCases.xlsx"
RESULTS_DIR = BASE_DIR / "results"
RESULTS_PATH = RESULTS_DIR / "rag_results.csv"


def load_dataset():
    """Load the test cases from CSV or Excel."""

    if DATASET_PATH.suffix.lower() == ".csv":
        df = pd.read_csv(DATASET_PATH)
    elif DATASET_PATH.suffix.lower() in [".xlsx", ".xls"]:
        df = pd.read_excel(DATASET_PATH)
    else:
        raise ValueError("Dataset must be a CSV or Excel file.")

    # Cleans up column names and removes completely empty rows
    df.columns = df.columns.str.strip()
    df = df.dropna(how="all")

    # Clean up text values
    df = df.fillna("")
    for column in df.columns:
        df[column] = df[column].astype(str).str.strip()

    return df

def run_live_scan(target, url):
    """Run a live scan and analyze the collected evidence."""

    from live_scan import scan_target

    print(f"Starting live scan: {target}")
    print(f"Target URL: {url}")

    # live_scan.py will handle Playwright and browser interaction
    live_cases = scan_target(target, url)

    results = []

    for case in live_cases:
        print(f"Analyzing live test: {case['test_id']}")

        start_time = time.perf_counter()

        try:
            detector_result = detect_xss(case)

            elapsed_time = time.perf_counter() - start_time

            results.append({
                "test_id": case.get("test_id", ""),
                "ground_truth": case.get("ground_truth", ""),
                "rag_prediction": case.get("rag_prediction", ""),
                "correct": case.get("correct", ""),
                "detection_time_seconds": round(elapsed_time, 3),
                "xss_type": case["xss_type"],
                 "explanation": detector_result.get(
                    "explanation", ""
                ),
                "retrieved_sources": detector_result.get(
                    "retrieved_sources", ""
                ),
                "error": "",
                "remediation": detector_result.get(
                    "remediation", ""
                ),
                "fixed_code": detector_result.get(
                    "fixed_code", ""
                ),
                "remediation_explanation": detector_result.get(
                    "remediation_explanation", ""
                ),
            })

        except Exception as error:
            results.append({
                "test_id": case.get("test_id", ""),
                "target": target,
                "endpoint": case.get("endpoint", ""),
                "xss_type": case.get("xss_type", ""),
                "live_evidence": case.get("live_evidence", ""),
                "rag_prediction": "",
                "explanation": "",
                "detection_time_seconds": "",
                "error": str(error),
            })

    output_path = RESULTS_DIR / "live_scan_results.csv"

    pd.DataFrame(results).to_csv(
        output_path, index=False
    )

    print(f"Live scan results saved to: {output_path}")

def normalize_label(label):
    """Convert ground truth and predictions to consistent labels."""

    label = str(label).strip().lower()

    if label in ["vulnerable", "vuln"]:
        return "vulnerable"

    if label in ["safe", "not vulnerable", "not_vulnerable"]:
        return "safe"

    return ""


def main():
    parser = argparse.ArgumentParser(
        description="RAG XSS Detection Runner"
    )

    parser.add_argument(
        "--mode",
        choices=["dataset", "live"],
        default="dataset",
        help="Run dataset evaluation or live scanning"
    )

    parser.add_argument(
        "--target",
        choices=["dvwa", "juice_shop"],
        help="Web application to scan"
    )

    parser.add_argument(
        "--url",
        help="Base URL of the target application"
    )

    args = parser.parse_args()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    if args.mode == "dataset":
        # Keep your existing dataset evaluation here
        run_dataset()

    elif args.mode == "live":
        if not args.target or not args.url:
            parser.error(
                "Live mode requires --target and --url"
            )

        run_live_scan(args.target, args.url)

if __name__ == "__main__":
    main()
