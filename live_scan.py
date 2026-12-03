"""Playwright-based live tests for the DVWA workbook dataset.

Only run this against an isolated DVWA instance that you own or have permission
 to test. The stored-XSS workflow clears the guestbook between cases.
"""
from __future__ import annotations

import asyncio
import ipaddress
import re
from pathlib import Path
from urllib.parse import urljoin, urlencode, urlparse, quote
from typing import Any

from openpyxl import load_workbook
from playwright.async_api import async_playwright, Page


BASE_DIR = Path(__file__).resolve().parent
DEFAULT_WORKBOOK = BASE_DIR / "dataset" / "TestCases.xlsx"


def validate_local_target(url: str) -> None:
    """Allow localhost or literal private/loopback IP targets only."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Target must be an HTTP(S) URL with a hostname.")
    hostname = parsed.hostname.lower()
    if hostname == "localhost":
        return
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError as exc:
        raise ValueError("Use localhost or a literal private lab IP address.") from exc
    if not (address.is_private or address.is_loopback):
        raise ValueError("Use localhost or a literal private lab IP address.")


def load_dvwa_cases(workbook_path: Path, selected_ids: set[str] | None = None,
                    selected_type: str | None = None) -> list[dict[str, Any]]:
    """Read DVWA cases from the workbook without altering its labels."""
    if not workbook_path.is_file():
        raise FileNotFoundError(f"Dataset workbook not found: {workbook_path}")
    sheet = load_workbook(workbook_path, read_only=True, data_only=True).active
    rows = sheet.iter_rows(values_only=True)
    try:
        headers = [str(value or "").strip().lower() for value in next(rows)]
    except StopIteration as exc:
        raise ValueError("Dataset workbook is empty.") from exc
    cases = []
    for values in rows:
        row = {headers[i]: values[i] if i < len(values) else None
               for i in range(len(headers))}
        test_id = str(row.get("test_id") or "").strip()
        source = str(row.get("source") or "").strip().lower()
        if not test_id or source != "dvwa":
            continue
        if selected_ids and test_id not in selected_ids:
            continue
        xss_type = str(row.get("xss_type") or "").strip().title()
        if selected_type and xss_type.lower() != selected_type.lower():
            continue
        endpoint = str(row.get("endpoint") or "").strip()
        payload = str(row.get("payload") or "")
        level = str(row.get("security_level") or "").strip().lower()
        ground_truth = str(row.get("ground_truth (safe or vulnerable)") or "").strip().lower()
        if not endpoint or not payload or level not in {"low", "impossible"}:
            continue
        if ground_truth not in {"safe", "vulnerable"}:
            continue
        cases.append({
            "test_id": test_id,
            "source": "DVWA",
            "xss_type": xss_type,
            "endpoint": endpoint,
            "payload": payload,
            "input_location": str(row.get("input_location") or "").strip(),
            "security_level": level,
            "ground_truth": ground_truth,
            "expected_behavior": str(row.get("expected_behavior") or "").strip(),
        })
    if not cases:
        raise ValueError("No matching DVWA cases found in the workbook.")
    return cases


def _query_parameter(case: dict[str, Any]) -> str:
    kind = case["xss_type"].lower()
    if kind == "reflected":
        return "name"
    if kind == "dom":
        return "default"
    raise ValueError(f"No GET parameter mapping for XSS type {case['xss_type']!r}.")


async def _set_security_level(page: Page, base_url: str, level: str) -> None:
    await page.goto(urljoin(base_url, "security.php"), wait_until="domcontentloaded")
    select = page.locator('select[name="security"]')
    if await select.count() != 1:
        raise RuntimeError("Could not find DVWA security selector; confirm login and base URL.")
    await select.select_option(level)
    await page.locator('input[name="seclev_submit"]').click()
    await page.wait_for_load_state("domcontentloaded")
    current_text = (await page.locator("body").inner_text()).lower()
    if f"currently: {level}" not in current_text:
        raise RuntimeError(f"DVWA did not confirm security level {level!r}.")


async def _clear_guestbook(page: Page, base_url: str, dialog_messages: list[str]) -> None:
    guestbook_url = urljoin(base_url, "vulnerabilities/xss_s/")
    await page.goto(guestbook_url, wait_until="domcontentloaded")
    clear_button = page.locator('input[name="btnClear"]')
    if await clear_button.count() != 1:
        raise RuntimeError("Could not find DVWA Clear Guestbook button.")
    # Any old stored payload may run on the initial page load. Discard those
    # dialog events; the new case is measured only after the guestbook is empty.
    dialog_messages.clear()
    await clear_button.click()
    await page.wait_for_load_state("domcontentloaded")
    dialog_messages.clear()


async def _submit_stored_case(page: Page, base_url: str, case: dict[str, Any],
                              dialog_messages: list[str]) -> tuple[str, str, bool, bool]:
    guestbook_url = urljoin(base_url, case["endpoint"].lstrip("/"))
    await _clear_guestbook(page, base_url, dialog_messages)
    message = page.locator('textarea[name="mtxMessage"]')
    name = page.locator('input[name="txtName"]')
    if await message.count() != 1 or await name.count() != 1:
        raise RuntimeError("Could not locate DVWA stored-XSS guestbook fields.")
    await name.fill("XSStreme")
    await message.fill(case["payload"])
    dialog_messages.clear()
    await page.locator('input[name="btnSign"]').click()
    await page.wait_for_load_state("domcontentloaded")
    # The form submission is a POST. Use a fresh GET to verify the stored entry;
    # page.reload() can trigger Firefox's native "resubmit this form" prompt,
    # which Playwright cannot reliably treat as a page navigation.
    dialog_messages.clear()
    await page.goto(guestbook_url, wait_until="domcontentloaded", timeout=30000)
    await page.wait_for_timeout(500)
    return await _collect_evidence(page, case, dialog_messages)


async def _collect_evidence(page: Page, case: dict[str, Any],
                            dialog_messages: list[str]) -> tuple[str, str, bool, bool]:
    await page.wait_for_timeout(500)
    body_text = await page.locator("body").inner_text()
    rendered_html = await page.content()
    alert_match = re.search(r"alert\s*\(\s*(['\"]?)([^'\")]+)", case["payload"], re.I)
    expected_dialog = alert_match.group(2).strip() if alert_match else None
    if expected_dialog:
        executed = any(msg.strip() == expected_dialog for msg in dialog_messages)
        marker_found = expected_dialog in body_text or expected_dialog in rendered_html
    else:
        executed = bool(dialog_messages)
        marker_found = case["payload"] in body_text or case["payload"] in rendered_html
    evidence = (
        f"Matching JavaScript alert executed (message: {expected_dialog})."
        if executed else
        "Payload marker was present in the rendered page; matching alert was not observed."
        if marker_found else
        "Payload marker was not found in the rendered page; no matching alert was observed."
    )
    return page.url, evidence, executed, marker_found


async def scan_dvwa_dataset_async(base_url: str, workbook_path: Path = DEFAULT_WORKBOOK,
                                  selected_ids: set[str] | None = None,
                                  selected_type: str | None = None) -> list[dict[str, Any]]:
    validate_local_target(base_url)
    base_url = base_url.rstrip("/") + "/"
    cases = load_dvwa_cases(workbook_path, selected_ids, selected_type)
    has_stored = any(case["xss_type"].lower() == "stored" for case in cases)
    if has_stored:
        print("WARNING: stored-XSS tests clear all existing DVWA guestbook entries between cases.")
        if input("Continue only if this is a disposable/test DVWA database? Type CLEAR to continue: ").strip() != "CLEAR":
            raise RuntimeError("Stored-XSS dataset run cancelled; guestbook was not cleared.")

    results = []
    async with async_playwright() as playwright:
        browser = await playwright.firefox.launch(headless=False)
        context = await browser.new_context()
        page = await context.new_page()
        dialog_messages: list[str] = []

        async def handle_dialog(dialog):
            if dialog.type == "confirm":
                await dialog.accept()
            else:
                dialog_messages.append(dialog.message)
                await dialog.dismiss()

        page.on("dialog", handle_dialog)
        await page.goto(base_url, wait_until="domcontentloaded")
        print("Log in to DVWA in this Firefox window, then return here.")
        input("Press Enter after login is complete: ")
        await page.goto(urljoin(base_url, "security.php"), wait_until="domcontentloaded")
        security_selector = page.locator('select[name="security"]')
        if await security_selector.count() != 1:
            raise RuntimeError("DVWA login was not detected; the security selector is unavailable.")
        original_security_level = await security_selector.input_value()

        for index, case in enumerate(cases, start=1):
            case_id = case["test_id"]
            level = case["security_level"]
            kind = case["xss_type"].lower()
            print(f"\n[{index}/{len(cases)}] {case_id} — {case['xss_type']} XSS ({level})")
            endpoint_url = urljoin(base_url, case["endpoint"].lstrip("/"))
            try:
                await _set_security_level(page, base_url, level)
                dialog_messages.clear()
                if kind == "stored":
                    final_url, evidence, executed, reflected = await _submit_stored_case(
                        page, base_url, case, dialog_messages
                    )
                else:
                    parameter = _query_parameter(case)
                    if kind == "dom":
                        # DVWA's DOM challenge applies decodeURI() to the query
                        # value. Preserve URI-reserved '/' and '=' characters so
                        # payloads containing closing tags remain valid after
                        # decodeURI(); encode the rest of the value for the URL.
                        encoded_payload = quote(case["payload"], safe="/=")
                        test_url = f"{endpoint_url}?{parameter}={encoded_payload}"
                    else:
                        test_url = endpoint_url + "?" + urlencode({parameter: case["payload"]})
                    await page.goto(test_url, wait_until="domcontentloaded", timeout=30000)
                    final_url, evidence, executed, reflected = await _collect_evidence(
                        page, case, dialog_messages
                    )
                observed = {
                    "test_id": case_id,
                    "source": "DVWA",
                    "xss_type": case["xss_type"],
                    "endpoint": final_url,
                    "requested_endpoint": endpoint_url,
                    "payload": case["payload"],
                    "input_location": case["input_location"],
                    "security_level": level,
                    "live_evidence": evidence,
                    "browser_execution_confirmed": executed,
                    "payload_reflected": reflected,
                    "ground_truth": case["ground_truth"],
                    "expected_behavior": case["expected_behavior"],
                    "error": "",
                }
                results.append(observed)
                result_text = "Vulnerability confirmed" if executed else (
                    "Payload reflected; no execution observed" if reflected else "No execution observed"
                )
                print(f"Result: {result_text}\nWhat happened: {evidence}")
            except Exception as exc:
                results.append({
                    "test_id": case_id, "source": "DVWA", "xss_type": case["xss_type"],
                    "endpoint": endpoint_url, "requested_endpoint": endpoint_url,
                    "payload": case["payload"], "input_location": case["input_location"],
                    "security_level": level, "live_evidence": "",
                    "browser_execution_confirmed": False, "payload_reflected": False,
                    "ground_truth": case["ground_truth"],
                    "expected_behavior": case["expected_behavior"], "error": str(exc),
                })
                print(f"Result: Needs review\nWhat happened: {exc}")

        # Leave the test database clean after a batch containing stored cases.
        if has_stored:
            try:
                await _set_security_level(page, base_url, "impossible")
                await _clear_guestbook(page, base_url, dialog_messages)
            except Exception as exc:
                print(f"Cleanup warning: could not clear guestbook: {exc}")
        try:
            await _set_security_level(page, base_url, original_security_level)
        except Exception as exc:
            print(f"Cleanup warning: could not restore the original security level: {exc}")
        await browser.close()
    return results


def scan_dvwa_dataset(base_url: str, workbook_path: Path = DEFAULT_WORKBOOK,
                      selected_ids: set[str] | None = None,
                      selected_type: str | None = None) -> list[dict[str, Any]]:
    """Synchronous entry point for the workbook-driven DVWA scan."""
    return asyncio.run(scan_dvwa_dataset_async(base_url, workbook_path, selected_ids, selected_type))


async def scan_target_async(target: str, base_url: str) -> list[dict[str, Any]]:
    """Run one live proof-of-concept test for DVWA or Juice Shop."""
    validate_local_target(base_url)
    target = target.lower().strip()
    if target not in ("dvwa", "juice_shop"):
        raise ValueError("Target must be dvwa or juice_shop.")
    base_url = base_url.rstrip("/") + "/"
    results = []
    async with async_playwright() as playwright:
        browser = await playwright.firefox.launch(headless=False)
        context = await browser.new_context()
        page = await context.new_page()
        dialogs = []

        async def handle_dialog(dialog):
            dialogs.append(dialog.message)
            await dialog.dismiss()

        page.on("dialog", handle_dialog)
        if target == "dvwa":
            await page.goto(base_url, wait_until="domcontentloaded")
            print("Log in to DVWA in Firefox, set Security to Low, then return here.")
            input("Press Enter when ready: ")
            payload = "<script>alert('LIVE_XSS_DVWA')</script>"
            url = urljoin(base_url, "vulnerabilities/xss_r/") + "?" + urlencode({"name": payload})
            test_id, kind = "LIVE_DVWA_REFLECTED_001", "Reflected"
        else:
            payload = "<img src=x onerror=alert('LIVE_XSS_JUICE')>"
            url = base_url + "#/search?q=" + urlencode({"q": payload})[2:]
            test_id, kind = "LIVE_JUICE_SEARCH_001", "DOM"
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(1000)
        body, html = await page.locator("body").inner_text(), await page.content()
        marker = "LIVE_XSS_DVWA" if target == "dvwa" else "LIVE_XSS_JUICE"
        executed = any(marker in msg for msg in dialogs)
        reflected = marker in body or marker in html
        result = "JavaScript alert executed." if executed else (
            "Marker reflected without confirmed execution." if reflected else "Marker not found; execution not observed."
        )
        results.append({"test_id": test_id, "source": target, "xss_type": kind,
                        "endpoint": page.url, "payload": payload, "live_evidence": result,
                        "browser_execution_confirmed": executed, "payload_reflected": reflected,
                        "code_snippet": ""})
        await browser.close()
    return results


def scan_target(target: str, base_url: str) -> list[dict[str, Any]]:
    return asyncio.run(scan_target_async(target, base_url))
