# Lab 04 — Validation and Browser Acceptance

**Project:** BJT Common-Emitter Amplifier Simulator v1
**Handout:** `Lab04_BJT_Amplifier_Simulator_2-2569.html`
**Design reference:** Lab 2 final-project handout (`docs/reference/lab02-img1.webp`)
**Date:** 26 November 2026
**Machine:** Windows 11, Python 3.12.10, Flask 3.1.3, ngspice 47 (`ngspice_con.exe`)

All results below were produced by the application itself (real `ngspice` runs)
and by the local acceptance script. Nothing is hand-copied from an imaginary
run. Screenshots are in [`docs/captures/`](captures/), and the raw assertion
records are in [`docs/validation-results.json`](validation-results.json).

---

## 1. What was executed

| Command | Result |
| --- | --- |
| `python -m unittest discover -s tests -v` | **15 tests, OK** (analytical, netlist, validation, real ngspice) |
| `python tests/browser_acceptance.py` | **31/31 checks PASS**, 0 browser console errors |
| `python -m flask --app app run --port 5000` | server up on `http://127.0.0.1:5000/` |

Full unit-test output: [`docs/unittest-output.txt`](unittest-output.txt).

### Acceptance harness note (important, stated honestly)

| Tool named in the handout | Availability here | What was used instead |
| --- | --- | --- |
| ngspice | available (47) | used directly |
| Playwright **MCP** | **not available** | local Playwright Python script driving installed Chrome |
| **Impeccable** skill | **not available** (not installed; Node/npx absent) | manual UI review of desktop/mobile screenshots + layout polish |
| GitHub push | **no remote / credentials configured** | local git commit; see final submission message |

Playwright MCP was **not available** in this environment, so no MCP results are
claimed. Instead, `tests/browser_acceptance.py` drives the **installed Chrome**
through the Playwright Python library (Chromium via `channel="chrome"`,
headless). It exercises the same real UI, reads the rendered DOM values and
writes the screenshots cited below. This is a local Playwright script, not MCP.

Impeccable was not run; the UI was reviewed from the generated desktop and
mobile captures, then adjusted (field grouping, mobile breakpoints, KPI
formatting, favicon, error-state copy) and re-verified.

### Design target from the Lab 2 handout

The final-project UI follows the structure of the Lab 2 handout's **Design
Target** image (`docs/reference/lab02-img1.webp`), not a pixel copy:

| Target element | Implementation in this app |
| --- | --- |
| Light app bar with blue course badge and teal vision badge | `.appbar` with ENG29 2121, Lab 04, version, model + ngspice chips |
| Left workspace rail | `.labs-sidebar` with navigation, analysis-mode radios, source readout, project facts |
| Central annotated schematic | one CE voltage-divider SVG; Q-point / AC / transient annotations appear only after a real run |
| Right Circuit Configuration panel | `.config-column` form with grouped fields, units on every input, Run / Reset |
| Results band with DC / AC / Transient tabs | `.results-card` + `.result-grid` |
| Test / Validation checklist | `app.build_checks()` derives each item from the run that just happened |

The handout states that its image is a design reference and that layout choices
are allowed, so the 3-column shell, responsive stacking and Thai labels are
intentional adaptations rather than an exact reproduction. The idle page is
captured with **no fabricated values** on the schematic:
[`captures/design-idle-1280.png`](captures/design-idle-1280.png).

### Reference values used by the checks

The circuit is fixed to one topology. Defaults:

| Parameter | Value |
| --- | --- |
| VCC | 12 V |
| R1 / R2 | 100 kΩ / 22 kΩ |
| RC / RE / RL | 2.2 kΩ / 1 kΩ / 10 kΩ |
| Cin / Cout | 10 µF / 10 µF |
| Source | 10 mV peak, 1 kHz |
| AC sweep | 0.1 Hz – 1 GHz, 30 points/decade |
| Transient | 5 ms |

BJT model: inline `QN3904` Gummel-Poon card, `BF = 416.4`. Analytical reference
uses the same `BF` and `VBE = 0.7 V`.

---

## 2. B1 — Lab 3 bias modes still work (regression)

The three analytical modes on `/bias` were exercised in the browser and their
`IC` compared with the Lab 3 reference values.

| Mode | Expected IC | Observed IC | Status |
| --- | --- | --- | --- |
| Fixed | 4.708 mA | 4.708 mA | **PASS** |
| Emitter | 3.314 mA | 3.314 mA | **PASS** |
| Voltage Divider | 1.230 mA | 1.230 mA | **PASS** |

Screenshot: [`captures/b1-bias-divider.png`](captures/b1-bias-divider.png)

## 3. B2 — Real DC operating point

`DC · .op` on the default circuit, read from the rendered KPI cards and
comparison table.

| Check | Expected | Observed | Status |
| --- | --- | --- | --- |
| Run status | Success | Success | **PASS** |
| VB | ≈ 2.004 V | 2.004 V | **PASS** |
| VCE | ≈ 7.754 V | 7.754 V | **PASS** |
| IC | ≈ 1.324 mA | 1.324 mA | **PASS** |
| Region | Active | Active | **PASS** |
| Provenance | engine + run id + model | `ngspice Run <id> ngspice-47 Model QN3904 ~0.2 s` (run id/time vary) | **PASS** |
| Netlist visible | `Q1 vc vb ve QN3904` | present | **PASS** |

The DC comparison table reports SPICE vs analytical deltas, e.g.
VB −4.7 %, IC +5.4 %, which is the expected first-order-model difference and is
shown rather than hidden.

Screenshot: [`captures/b2-dc-operating-point.png`](captures/b2-dc-operating-point.png)

## 4. B3 — Change one parameter, results follow the solver

RE changed from **1 kΩ → 1.5 kΩ** in the browser; every other value unchanged.

| Check | Expected | Observed | Status |
| --- | --- | --- | --- |
| IC follows analytical divider within 8 % | 0.946 mA ± 8 % | 0.919 mA (2.9 % off) | **PASS** |
| VCE follows analytical divider within 0.2 V | 8.495 V ± 0.2 V | 8.591 V | **PASS** |
| Result is not the previous value | VCE ≠ 7.754 V | 8.591 V | **PASS** |

The revised expectations come from `dc_bias.voltage_divider_bias(...re=1.5k,
beta=416.4, vbe=0.7)` at test time, not from a copied UI number.

Screenshot: [`captures/b3-dc-re-changed.png`](captures/b3-dc-re-changed.png)

## 5. B4 — AC Bode sweep from real `.ac` data

| Check | Expected | Observed | Status |
| --- | --- | --- | --- |
| Frequency points | > 100 | 301 | **PASS** |
| Bode charts | 2 (magnitude + phase) | 2 | **PASS** |
| Gain @ 1 kHz | +4.89 dB | +4.89 dB | **PASS** |
| Low corner fL | 1.786 Hz | 1.786 Hz | **PASS** |
| High corner fH | 128.7 MHz | 128.7 MHz | **PASS** |

The AC section also shows the small-signal estimate
`|Av| ≈ RC‖RL / (re + RE) = 1.769 × (4.953 dB)` for comparison with the
measured 1.756 × (4.89 dB).

Screenshot: [`captures/b4-ac-bode.png`](captures/b4-ac-bode.png)

## 6. B5 — Transient waveform

10 mV peak, 1 kHz, 5 ms.

| Check | Expected | Observed | Status |
| --- | --- | --- | --- |
| Vin peak | 10 mV | 10 mV | **PASS** |
| Vout peak | 17.594 mV | 17.594 mV | **PASS** |
| Phase | กลับเฟส 180° | กลับเฟส 180° | **PASS** |
| Waveform series | 2 (Vin + Vout AC) | 2 | **PASS** |

Screenshot: [`captures/b5-transient.png`](captures/b5-transient.png)

## 7. B6 — Change the source, waveform scales

Source amplitude changed **10 mV → 20 mV**.

| Check | Expected | Observed | Status |
| --- | --- | --- | --- |
| Vout peak doubles | ≈ 35.188 mV | 35.186 mV | **PASS** |
| Vin peak follows input | ≈ 20 mV | 19.999 mV | **PASS** |

Screenshot: [`captures/b6-transient-20mv.png`](captures/b6-transient-20mv.png)

## 8. B7 — Invalid input fails loudly

`RE = 0` is not a valid CE emitter resistor and is rejected by server-side
validation before any netlist is built.

| Check | Expected | Observed | Status |
| --- | --- | --- | --- |
| Error state shown | Error | Error | **PASS** |
| No successful result | 0 result panels | 0 | **PASS** |
| Message explains RE | range message | `RE (kΩ): ต้องอยู่ระหว่าง 0.001 – 100` | **PASS** |

Screenshot: [`captures/b7-invalid-re.png`](captures/b7-invalid-re.png)

## 9. B8 — Desktop and mobile layout

| Check | Expected | Observed | Status |
| --- | --- | --- | --- |
| Desktop 1280 px horizontal overflow | 0 px | 0 px | **PASS** |
| Mobile 390 px horizontal overflow | 0 px | 0 px | **PASS** |
| Mobile 390 px AC view overflow | 0 px | 0 px | **PASS** |
| Browser console errors | none | none | **PASS** |

Screenshots:
[`captures/b8-desktop-1280.png`](captures/b8-desktop-1280.png),
[`captures/b8-mobile-390.png`](captures/b8-mobile-390.png),
[`captures/b8-mobile-390-ac.png`](captures/b8-mobile-390-ac.png)

---

## 10. Requirement traceability

| Requirement | Where it is met | Evidence |
| --- | --- | --- |
| Keep all three Lab 3 bias modes | `dc_bias.py`, `/bias` | B1, unit tests |
| One reference CE circuit, no editor | `templates/index.html`, `spice_engine.py` | B2 netlist |
| Real ngspice DC / AC / transient | `spice_engine.run_*` | B2, B4, B5 |
| No fabricated traces or hard-coded success | parsing + `SpiceError` path | B7, code review |
| Show units and engine provenance | field units, KPI cards, provenance line | B2, B4 |
| Follow the Lab 2 Design Target layout | `templates/`, `static/style.css` | B2/B4/B8 screenshots, §1 design table |
| Separate SPICE from analytical | comparison table with delta | B2 |
| Validate before netlist | `app.parse_spice_form` | B7, unit tests |
| `subprocess`, argument list, no `shell=True` | `spice_engine._run_netlist` | code + unit tests |
| Timeout + isolated working dir per run | 30 s timeout, `TemporaryDirectory` | code |
| README with setup/run | `README.md` | — |
| B1–B8 evidence | this file | screenshots + JSON |
| Commit / push | local git repository | see final submission message |

## 11. Known gaps and honest notes

* **No remote GitHub repository was configured** in this environment, so the
  work was committed locally. The repository path and commit SHA are reported in
  the final submission message; pushing requires a remote chosen by the author.
* **Playwright MCP was unavailable**; acceptance used the local Playwright
  Python script against installed Chrome (see §1).
* **Impeccable was unavailable** (skill not installed, Node/npx absent); the UI
  was reviewed manually from the captures and refined, then re-tested.
* The **`QN3904` model is generic**, not a measured 2N3904 and not the
  instructor starter-kit model (none was present on this machine). It is a
  normal netlist line and can be replaced without UI changes.
* The **analytical comparison is first-order** (β = 416.4, VBE = 0.7 V). The
  3–5 % deviation from SPICE is real model error, and is displayed.
* **Transient amplitudes** are measured after discarding the first 40 % of the
  run to avoid startup transients; much shorter runs would be less accurate.
* Very high AC stop frequencies are allowed up to 1 GHz; the model's high
  corner is ~128.7 MHz, so the upper sweep region is model-limited.
