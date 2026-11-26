"""Browser acceptance for Lab 04 (B1–B8) using Playwright + installed Chrome.

This is not the Playwright MCP integration used in the lab; it is a local
Playwright script that drives a real Chromium browser and records the values
and screenshots that the report cites.  It never edits the application.

Run (server must already be listening on 127.0.0.1:5000):

    python tests/browser_acceptance.py

Writes docs/validation-results.json and PNG captures to docs/captures/.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5000"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import dc_bias  # noqa: E402  (needs ROOT on sys.path first)

CAPTURES = ROOT / "docs" / "captures"
RESULTS = ROOT / "docs" / "validation-results.json"

DEFAULT_FIELDS = {
    "vcc": "12",
    "r1": "100",
    "r2": "22",
    "rc": "2.2",
    "re": "1",
    "rl": "10",
    "cin": "10",
    "cout": "10",
    "amp_mv": "10",
    "freq_hz": "1000",
    "ac_start_hz": "0.1",
    "ac_stop_hz": "1000000000",
    "tran_stop_ms": "5",
}

checks: list[dict] = []


def check(case: str, name: str, expected, observed, passed: bool, evidence: str = "") -> None:
    checks.append(
        {
            "case": case,
            "check": name,
            "expected": expected,
            "observed": observed,
            "pass": bool(passed),
            "evidence": evidence,
        }
    )


def number(text: str) -> float:
    match = re.search(r"[-+]?\d[\d,]*(?:\.\d+)?", text)
    if not match:
        raise ValueError(f"no number in {text!r}")
    return float(match.group(0).replace(",", ""))


def kpis(page) -> dict[str, str]:
    result = {}
    for card in page.locator(".kpi").all():
        lines = [line.strip() for line in card.inner_text().splitlines() if line.strip()]
        if len(lines) >= 2:
            result[lines[0]] = lines[1]
    return result


def run_sim(page, **overrides) -> None:
    """Fill the single configuration form and submit once.

    One submission now asks ngspice for .op, .ac and .tran together; the
    three result cards render at the same time.
    """

    page.goto(BASE + "/", wait_until="load")
    page.evaluate("const details = document.querySelector('.field-details'); if (details) details.open = true;")
    values = dict(DEFAULT_FIELDS)
    values.update({key: str(value) for key, value in overrides.items()})
    for key, value in values.items():
        page.fill(f'input[name="{key}"]', value)
    page.click(".run-button")
    page.wait_for_load_state("load")
    page.wait_for_selector(".status-pill")


def run_bias(page, mode: str, **overrides) -> None:
    page.goto(BASE + "/bias", wait_until="load")
    page.click(f'[data-bias-tab="{mode}"]')
    for key, value in overrides.items():
        page.fill(f'[data-bias-form="{mode}"] input[name="{key}"]', str(value))
    page.click(f'[data-bias-form="{mode}"] .run-button')
    page.wait_for_load_state("load")


def bias_values(page) -> dict[str, float]:
    values = {}
    for row in page.locator(".bias-result-panel .data-table tbody tr").all():
        cells = [cell.strip() for cell in row.inner_text().split("\t")]
        if len(cells) >= 2:
            try:
                values[cells[0]] = number(cells[1])
            except ValueError:
                values[cells[0]] = cells[1]
    return values


def main() -> int:
    CAPTURES.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        console_errors: list[str] = []
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)

        # B1 — Lab 3 regression across the three analytical bias modes
        for mode, expected_ic in (("fixed", 4.708), ("emitter", 3.314), ("divider", 1.230)):
            run_bias(page, mode)
            values = bias_values(page)
            observed = values.get("IC", float("nan"))
            check(
                "B1",
                f"{mode} analytical IC",
                f"{expected_ic:.3f} mA",
                f"{observed} mA",
                abs(observed - expected_ic) <= 0.02,
                f"/bias?mode={mode}",
            )
        page.screenshot(path=str(CAPTURES / "b1-bias-divider.png"), full_page=True)

        # B2 — DC operating point from ngspice
        run_sim(page)
        dc = kpis(page)
        vce = number(dc["VCE"])
        ic = number(dc["IC"])
        vb = number(dc["VB"])
        check("B2", "status", "Success", page.locator(".status-pill").inner_text(), page.locator(".status-pill").inner_text() == "Success")
        check("B2", "VB", "≈ 2.004 V", f"{vb} V", abs(vb - 2.004) <= 0.01)
        check("B2", "VCE", "≈ 7.754 V", f"{vce} V", abs(vce - 7.754) <= 0.02)
        check("B2", "IC", "≈ 1.324 mA", f"{ic} mA", abs(ic - 1.324) <= 0.01)
        check("B2", "region", "Active", dc.get("REGION"), dc.get("REGION") == "Active")
        provenance = page.locator(".provenance-line").inner_text()
        check("B2", "engine provenance", "ngspice + run id + model", provenance.replace("\n", " "), "ngspice" in provenance and "QN3904" in provenance)
        page.locator(".provenance-blocks summary").first.click()
        netlist = page.locator(".provenance-blocks pre").first.inner_text()
        check("B2", "netlist visible", "Q1 vc vb ve QN3904", "Q1 vc vb ve QN3904" in netlist, "Q1 vc vb ve QN3904" in netlist)
        page.screenshot(path=str(CAPTURES / "b2-dc-operating-point.png"), full_page=True)

        # B3 — change RE only; the solver result must move and stay near the
        # analytical divider model (beta = model BF, VBE = 0.7 V).
        analytical = dc_bias.voltage_divider_bias(
            vcc=12, r1=100e3, r2=22e3, rc=2.2e3, re=1.5e3, beta=416.4, vbe=0.7
        )
        run_sim(page, re="1.5")
        dc2 = kpis(page)
        vce2 = number(dc2["VCE"])
        ic2 = number(dc2["IC"])
        ic_error = abs(ic2 - analytical.ic_ma) / analytical.ic_ma
        check(
            "B3",
            "IC follows analytical divider within 8%",
            f"{analytical.ic_ma:.3f} mA ± 8%",
            f"{ic2} mA ({ic_error * 100:.1f}% off)",
            ic_error <= 0.08,
        )
        check(
            "B3",
            "VCE follows analytical divider within 0.2 V",
            f"{analytical.vce:.3f} V ± 0.2 V",
            f"{vce2} V",
            abs(vce2 - analytical.vce) <= 0.2,
        )
        check("B3", "results are not identical to defaults", "VCE ≠ 7.754 V", f"{vce2} V vs 7.754 V", abs(vce2 - 7.754) > 0.5)
        page.screenshot(path=str(CAPTURES / "b3-dc-re-changed.png"), full_page=True)

        # B4 — AC Bode plots from real sweep data (one dual-axis chart)
        run_sim(page)
        ac = kpis(page)
        points = page.evaluate("JSON.parse(document.getElementById('sim-data').textContent).ac.freq_hz.length")
        series = page.locator("#chart-ac svg path.series-line").count()
        check("B4", "frequency points", "> 100", points, points > 100)
        check("B4", "magnitude + phase series", 2, series, series == 2)
        check("B4", "gain at 1 kHz", "+4.89 dB", ac.get("GAIN @ 1 KHZ"), "4.89" in (ac.get("GAIN @ 1 KHZ") or ""))
        check("B4", "low corner fL", "1.786 Hz", ac.get("FL (−3 DB)"), "1.786" in (ac.get("FL (−3 DB)") or ""))
        check("B4", "high corner fH", "128.7 MHz", ac.get("FH (−3 DB)"), "128.7" in (ac.get("FH (−3 DB)") or ""))
        page.screenshot(path=str(CAPTURES / "b4-ac-bode.png"), full_page=True)

        # B5 — transient at 10 mV / 1 kHz
        run_sim(page)
        tran = kpis(page)
        vout = number(tran["VOUT PEAK"])
        check("B5", "Vin peak", "10 mV", tran.get("VIN PEAK"), "10" in (tran.get("VIN PEAK") or ""))
        check("B5", "Vout peak", "17.594 mV", f"{vout} mV", abs(vout - 17.594) <= 0.1)
        check("B5", "phase inversion", "กลับเฟส 180°", tran.get("PHASE"), "กลับเฟส" in (tran.get("PHASE") or ""))
        check("B5", "waveform series", 2, page.locator("#chart-tran path.series-line").count(), page.locator("#chart-tran path.series-line").count() == 2)
        page.screenshot(path=str(CAPTURES / "b5-transient.png"), full_page=True)

        # B6 — change source amplitude, waveform must scale
        run_sim(page, amp_mv="20")
        tran2 = kpis(page)
        vout2 = number(tran2["VOUT PEAK"])
        check("B6", "Vout peak doubles with 20 mV source", f"≈ {2 * vout:.3f} mV", f"{vout2} mV", abs(vout2 - 2 * vout) <= 0.3)
        check("B6", "Vin peak follows input", "≈ 20 mV", tran2.get("VIN PEAK"), abs(number(tran2["VIN PEAK"]) - 20.0) <= 0.05)
        page.screenshot(path=str(CAPTURES / "b6-transient-20mv.png"), full_page=True)

        # B7 — invalid RE must fail loudly and show no result
        run_sim(page, re="0")
        alert = page.locator(".alert.error").inner_text()
        status = page.locator(".status-pill").inner_text()
        has_result = page.locator(".provenance-line").count()
        check("B7", "error state shown", "Error + RE range message", status, status == "Error")
        check("B7", "no successful result", 0, has_result, has_result == 0)
        check("B7", "message explains RE", "RE must be within range", alert.splitlines()[-1], "RE" in alert and "ต้องอยู่ระหว่าง" in alert)
        page.screenshot(path=str(CAPTURES / "b7-invalid-re.png"), full_page=True)

        # B8 — desktop and mobile layout, no clipped content
        run_sim(page)
        page.set_viewport_size({"width": 1280, "height": 900})
        page.goto(BASE + "/", wait_until="load")
        overflow_desktop = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        check("B8", "desktop 1280 px has no horizontal overflow", 0, overflow_desktop, overflow_desktop <= 1)
        page.screenshot(path=str(CAPTURES / "b8-desktop-1280.png"), full_page=True)

        page.set_viewport_size({"width": 390, "height": 844})
        run_sim(page)
        overflow_mobile = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        check("B8", "mobile 390 px has no horizontal overflow", 0, overflow_mobile, overflow_mobile <= 1)
        page.screenshot(path=str(CAPTURES / "b8-mobile-390.png"), full_page=True)

        # Mobile results view too, so both chart types are proven at phone width.
        page.set_viewport_size({"width": 390, "height": 844})
        run_sim(page)
        overflow_ac = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        check("B8", "mobile AC view has no horizontal overflow", 0, overflow_ac, overflow_ac <= 1)
        page.screenshot(path=str(CAPTURES / "b8-mobile-390-ac.png"), full_page=True)

        check("ALL", "no browser console errors", "none", console_errors, not console_errors)
        browser.close()

    RESULTS.write_text(json.dumps(checks, indent=2, ensure_ascii=False), encoding="utf-8")

    failed = [item for item in checks if not item["pass"]]
    for item in checks:
        mark = "PASS" if item["pass"] else "FAIL"
        print(f"{mark}  {item['case']:<4} {item['check']:<46} expected={item['expected']!r} observed={item['observed']!r}")
    print(f"\n{len(checks) - len(failed)}/{len(checks)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
