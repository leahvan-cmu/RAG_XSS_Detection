"""Run a single live smoke test or the workbook-backed DVWA test set."""
from __future__ import annotations

import argparse
import json
import textwrap
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from rag_detector import detect_xss

BASE_DIR = Path(__file__).resolve().parent
RESULTS_DIR = BASE_DIR / "results"


def _new_output_paths(mode: str) -> tuple[Path, Path]:
    """Create a matching, timestamped CSV/TXT path pair without overwriting."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().astimezone().strftime("%Y-%m-%d_%H-%M-%S-%f")
    stem = f"{mode}_scan_{stamp}"
    csv_path = RESULTS_DIR / f"{stem}.csv"
    report_path = RESULTS_DIR / f"{stem}_report.txt"
    suffix = 2
    while csv_path.exists() or report_path.exists():
        csv_path = RESULTS_DIR / f"{stem}_{suffix:02d}.csv"
        report_path = RESULTS_DIR / f"{stem}_{suffix:02d}_report.txt"
        suffix += 1
    return csv_path, report_path


def _repair_guidance(case: dict[str, Any], confirmed: bool) -> tuple[str, str]:
    """Return concrete, readable remediation guidance for the tested context."""
    kind = str(case.get("xss_type", "")).lower()

    if kind == "reflected":
        steps = (
            "Locate the response template that prints the request value (for DVWA, "
            "the Reflected XSS source that reads the `name` query parameter). Encode "
            "the value at the point it is inserted into HTML. In PHP, replace direct "
            "output or string concatenation with `htmlspecialchars` using quotes and "
            "UTF-8. Apply the encoding for the actual output context; HTML text, HTML "
            "attributes, JavaScript, and URLs need different handling. Do not rely on "
            "a blacklist of suspicious strings."
        )
        code = (
            "$name = $_GET['name'] ?? '';\n"
            "echo htmlspecialchars($name, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');"
        )
        verify = (
            "Rerun the same reflected test at the same security level. The alert should "
            "not execute, and the submitted text should appear as harmless text."
        )
    elif kind == "stored":
        steps = (
            "Find the code that displays the saved guestbook message (for DVWA, the "
            "Stored XSS page that reads the stored `mtxMessage`). Escape the message "
            "when rendering it on every page view. Keep the stored value as data and "
            "encode it for the output context; encoding only when saving can lead to "
            "double encoding or unsafe output in another context. If the product must "
            "support rich text, use a maintained allowlist HTML sanitizer and allow "
            "only the specific tags and attributes the feature needs."
        )
        code = (
            "$message = $row['message'] ?? '';\n"
            "echo htmlspecialchars($message, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');"
        )
        verify = (
            "Clear the test guestbook entry, rerun the same case, then reload the page. "
            "The alert should not execute on submission or on a later page visit."
        )
    elif kind == "dom":
        steps = (
            "Find the client-side code that reads the `default` query parameter. Remove "
            "`document.write` or `innerHTML` string construction that puts this value "
            "into markup. Create the option with DOM methods and assign user-controlled "
            "content through `textContent` and `value`. `URLSearchParams` already reads "
            "and decodes the query component."
        )
        code = (
            "const language = new URLSearchParams(location.search).get('default') ?? '';\n"
            "const option = document.createElement('option');\n"
            "option.value = language;\n"
            "option.textContent = language;\n"
            "document.querySelector('#language').append(option);"
        )
        verify = (
            "Rerun the same DOM case. The alert should not execute, while ordinary "
            "language names should still appear in the selection list."
        )
    else:
        steps = (
            "Trace the untrusted value from its input to the exact output location. "
            "Use the framework's context-aware output encoding for that location, or "
            "a safe DOM API such as `textContent`; avoid building executable markup "
            "from untrusted strings."
        )
        code = "Use the output encoder or safe DOM API appropriate to the identified context."
        verify = "Rerun the same input and confirm no script executes while normal content remains usable."

    if not confirmed:
        status = str(case.get("ground_truth", "")).lower()
        if status == "vulnerable":
            steps = (
                "This case was expected to be vulnerable, but the browser did not confirm "
                "execution. Do not report a confirmed finding yet. First verify that the "
                "scanner submitted the exact payload, the intended DVWA security level "
                "was active, and the browser observed the matching dialog. Once execution "
                "is reproduced, apply this repair: " + steps
            )
        else:
            steps = (
                "No vulnerability was confirmed by this browser test, so a code change is "
                "not justified from this result alone. Keep the following defensive pattern "
                "for this input context and review it against the application source: " + steps
            )
    return steps, f"Example repair pattern (adapt to the actual template):\n{code}\n\nVerification: {verify}"


def _case_result(case: dict[str, Any]) -> str:
    if case.get("browser_execution_confirmed"):
        return "CONFIRMED: test JavaScript executed in the browser."
    if case.get("payload_reflected"):
        return "INCONCLUSIVE: payload text appeared, but JavaScript execution was not confirmed."
    if case.get("error"):
        return "NEEDS REVIEW: the test encountered an error."
    if str(case.get("ground_truth", "")).lower() == "safe":
        return "NO EXECUTION OBSERVED: consistent with this case's expected safe behavior."
    return "INCONCLUSIVE: expected behavior was not demonstrated by the browser test."


def _write_human_report(rows: list[dict[str, Any]], cases: list[dict[str, Any]],
                        target: str, report_path: Path, mode: str) -> None:
    case_by_id = {str(case.get("test_id", "")): case for case in cases}
    confirmed = sum(bool(row.get("browser_execution_confirmed")) for row in rows)
    errors = sum(bool(row.get("error")) for row in rows)
    lines = [
        "XSStreme XSS Scan Report",
        "=" * 78,
        f"Run time: {datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %Z')}",
        f"Scan mode: {mode}",
        f"Target: {target}",
        f"Cases tested: {len(rows)}",
        f"Browser-confirmed executions: {confirmed}",
        f"Cases needing review due to errors: {errors}",
        "",
        "How to read this report",
        "- A confirmed finding means the browser observed the test JavaScript execute.",
        "- Reflection alone is not proof of XSS; no execution means the result may be inconclusive.",
        "- The model's assessment is advisory and is reported separately from browser evidence.",
        "- Code examples are patterns to adapt to the real application and output context.",
        "",
    ]
    for index, row in enumerate(rows, start=1):
        case_id = str(row.get("test_id", f"Case {index}"))
        case = case_by_id.get(case_id, row)
        lines.extend([
            "-" * 78,
            f"{index}. {case_id} — {row.get('xss_type') or 'XSS'} ({row.get('security_level') or 'live'})",
            f"Result: {_case_result(row)}",
            f"Endpoint: {row.get('endpoint', '')}",
            f"Input location: {row.get('input_location', '') or 'Not recorded'}",
            f"Payload: {row.get('payload', '')}",
            f"Browser evidence: {row.get('live_evidence', '') or row.get('error', 'No evidence recorded.')}",
            f"Payload reflected: {row.get('payload_reflected', False)}",
            f"Browser execution confirmed: {row.get('browser_execution_confirmed', False)}",
            f"RAG/model assessment: {row.get('rag_prediction', row.get('prediction', 'uncertain'))}",
            f"Model explanation: {row.get('explanation', '') or 'No explanation returned.'}",
        ])
        guidance, example = _repair_guidance(case, bool(row.get("browser_execution_confirmed")))
        lines.extend([
            "",
            "Recommended next steps:",
            textwrap.fill(guidance, width=88),
            "",
            example,
            "",
        ])
    report_path.write_text("\n".join(lines), encoding="utf-8")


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
        action = ""
    elif case.get("payload_reflected"):
        status = "Payload reflected; no execution observed"
        what = "The test marker appeared in the rendered page, but the alert did not fire."
        why = "Reflection alone does not prove XSS; review the output context and browser evidence."
        action = ""
    else:
        status = "No execution observed"
        what = "The marker was not found in the rendered page and no matching alert fired."
        why = "This result applies to this payload and setting; it does not establish that the app is safe."
        action = ""
    print(f"{case.get('test_id')} - {case.get('xss_type')} XSS ({case.get('security_level', 'live')})")
    print(f"Result: {status}")
    print(f"What happened: {what}")
    print(f"Why this matters: {why}")
    guidance, _ = _repair_guidance(case, bool(case.get("browser_execution_confirmed")))
    print(f"Recommended next step: {textwrap.fill(guidance, width=88)}")
    print(f"RAG assessment: {rag_result.get('prediction', 'uncertain')} — {rag_result.get('explanation', '')}")


def _analyze_cases(cases: list[dict[str, Any]], output_path: Path,
                   report_path: Path, target: str, mode: str) -> Path:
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
    _write_human_report(rows, cases, target, report_path, mode)
    print(f"CSV results saved to: {output_path}")
    print(f"Readable remediation report saved to: {report_path}")
    return output_path


def run_live_scan(target: str, url: str) -> Path:
    from live_scan import scan_target
    print(f"Starting live proof-of-concept scan: {target} at {url}")
    csv_path, report_path = _new_output_paths("live")
    cases = scan_target(target, url)
    return _analyze_cases(cases, csv_path, report_path, target, "live proof-of-concept")


def run_dataset_scan(url: str, workbook: Path, selected_ids: set[str] | None,
                     xss_type: str | None) -> Path:
    from live_scan import scan_dvwa_dataset
    print(f"Starting DVWA workbook scan: {workbook}")
    csv_path, report_path = _new_output_paths("dataset")
    cases = scan_dvwa_dataset(url, workbook, selected_ids, xss_type)
    return _analyze_cases(cases, csv_path, report_path, "dvwa", "workbook dataset")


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
