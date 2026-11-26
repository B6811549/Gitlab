# BJT Common-Emitter Amplifier Simulator — Lab 04

A small Flask app that extends the Lab 3 analytical DC-bias calculator into a
**working Common-Emitter amplifier simulator**. Every plotted number comes from a
real `ngspice` run on a single reference voltage-divider CE circuit; the app never
invents traces and never reports `Success` when the solver failed.

| Route | Purpose |
| --- | --- |
| `/` | Lab 4 simulator: DC `.op`, AC `.ac` Bode sweep, Transient `.tran` |
| `/bias` | Lab 3 analytical bias calculator (Fixed, Emitter, Voltage Divider) — preserved |

---

## 1. Requirements

| Component | Version used | Notes |
| --- | --- | --- |
| Python | 3.12.10 | 3.10+ should work |
| Flask | 3.1.3 | `requirements.txt` |
| ngspice | 47 (`ngspice_con.exe`) | must be installed separately |
| Playwright | 1.65.2 | only for `tests/browser_acceptance.py` |

### ngspice

Install ngspice 47 (or newer) and make sure the **console** binary is reachable.
The app looks for, in order:

1. `NGSPICE_BIN` (full path to the executable), then
2. `ngspice_con`, `ngspice_con.exe`, `ngspice`, `ngspice.exe` on `PATH`, then
3. `%LOCALAPPDATA%\ngspice\**\ngspice_con.exe`, then
4. `C:\Program Files\ngspice\**` and `C:\Program Files (x86)\ngspice\**`.

On this machine ngspice was extracted to:

```
C:\Users\athan\AppData\Local\ngspice\Spice64\bin
```

If discovery fails the UI shows a red **ngspice not found** chip and refuses to
simulate. Set `NGSPICE_BIN` to override discovery:

```powershell
$env:NGSPICE_BIN = "C:\path\to\ngspice_con.exe"
```

> Use `ngspice_con.exe`, not the GUI `ngspice.exe`: the GUI detaches and the
> batch log/data files may not exist yet when the app reads them.

## 2. Setup and run

```powershell
cd C:\Users\athan\Documents\transistor-simulator

# optional but recommended
python -m venv .venv
.\.venv\Scripts\Activate.ps1

python -m pip install -r requirements.txt
python -m flask --app app run --port 5000
```

Open <http://127.0.0.1:5000/>.

If `python` is not on `PATH`, the helper script finds a real interpreter under
`%LOCALAPPDATA%\Programs\Python` and ngspice under `%LOCALAPPDATA%\ngspice`:

```bat
run.cmd
run.cmd 5001
```

(`run.cmd` skips the Windows Store `python.exe` execution-alias stub.)

Quick sanity check without a browser:

```powershell
python -m unittest discover -s tests -v
```

## 3. Using the simulator

1. Pick an analysis: **DC `.op`**, **AC `.ac` sweep**, or **Transient `.tran`**.
2. Edit the circuit values (units are shown next to every field).
3. Press **Run simulation**. The page posts the form, the server validates the
   values, builds a netlist, runs ngspice, parses the real output, and renders
   the result with provenance.

Every result panel shows:

* **SPICE (ngspice)** values and, for DC, a row-by-row **Analytical (dc_bias.py)**
  comparison with absolute and percentage delta;
* engine version, model name, run id and wall-clock run time;
* the exact netlist that was executed;
* the raw ngspice log (collapsible).

If ngspice fails, times out, writes no data, or prints an error, the page shows an
`Error` status plus the log. No stale chart is reused.

### Reference circuit

```
VCC ──┬── R1 ──┬── RC ─────────────┬── Cout ── Vout
      │        │                   │
      │        ├── Q1 (QN3904) ────┘
      │        │        │
      │        R2       RE
      │        │        │
      └────────┴────────┴── GND
Vin ── Cin ── base
```

Netlist topology (one topology, three analyses):

```
VCC vcc 0 DC <VCC>
R1  vcc vb <R1>
R2  vb 0 <R2>
RC  vcc vc <RC>
RE  ve 0 <RE>
Q1  vc vb ve QN3904
CIN vin vb <Cin>
COUT vc vout <Cout>
RL  vout 0 <RL>
VIN vin 0 DC 0 AC 1 SIN(0 <amp> <freq>)
```

* Gain is defined as `V(vout) / V(vin)` — the source node before `Cin` — and the
  UI says so.
* The transient chart plots `Vin` and the **AC component** of `Vout`
  (`vout_ac_mv`, mean removed server-side) because the raw collector waveform has
  a ~9 V DC offset and would flatten the comparison.
* DC `.op` also reports `IC`, `IB`, `IE`, `VBE`, `VCE`, supply current, device
  dissipation and the inferred region (cut-off / active / saturation).

### BJT model

The project ships a generic 2N3904 Gummel-Poon card named `QN3904`
(`BF = 416.4`). It is a normal `.model` card in the generated netlist, so it can
be replaced by the instructor/starter-kit model without touching the UI:

```python
# spice_engine.py
MODEL_NAME = "QN3904"
MODEL_BETA = 416.4
MODEL_VBE = 0.7
MODEL_CARD = ".model QN3904 NPN(...)"
```

The analytical comparison uses `beta = MODEL_BETA` and `VBE = MODEL_VBE` and is
always labelled as a separate analytical reference.

## 4. Validation rules

Validation runs in `app.py` **before** a netlist is built. Values are converted
from display units (kΩ, µF, mV, ms) to SI only after they pass.

| Field | Unit | Allowed |
| --- | --- | --- |
| VCC | V | 1 – 60 |
| R1, R2 | kΩ | 0.1 – 10 000 |
| RC | kΩ | 0.01 – 1 000 |
| RE | kΩ | 0.001 – 100 (must be > 0) |
| RL | kΩ | 0.1 – 10 000 |
| Cin, Cout | µF | 0.001 – 10 000 |
| Amplitude | mV peak | 0.1 – 500 |
| Frequency | Hz | 1 – 1 000 000 |
| AC start | Hz | 0.01 – 1e8 |
| AC stop | Hz | 1 – 1e9, must be > AC start |
| Transient stop | ms | 0.05 – 100 |

Defaults: VCC 12 V, R1 100 kΩ, R2 22 kΩ, RC 2.2 kΩ, RE 1 kΩ, RL 10 kΩ,
Cin/Cout 10 µF, 10 mV peak at 1 kHz, AC 0.1 Hz – 1 GHz, transient 5 ms.

## 5. Execution safety

`spice_engine._run_netlist()`:

* creates a fresh `tempfile.TemporaryDirectory(prefix="lab04_<runid>_")` per run;
* writes `circuit.cir` there and runs `subprocess.run([...])` with an **argument
  list**, `shell=False`, `cwd=<that temp dir>`, and a **30 s timeout**;
* truncates the log it returns to the UI;
* treats non-zero exit status, `Error`/`Fatal`/`doAnalyses: ... error` in the log,
  and “No. of Data Rows : 0” as failures.

There is no `shell=True` anywhere in the project.

## 6. Tests and evidence

### Unit / integration tests

```powershell
python -m unittest discover -s tests -v
```

* analytical bias reference values for all three Lab 3 modes;
* netlist content for DC / AC / transient;
* server-side validation (RE = 0, non-numeric, AC stop ≤ start, `/bias` rendering);
* real ngspice integration tests (skipped automatically when ngspice is absent).

### Browser acceptance (B1–B8)

```powershell
python -m pip install -r requirements-dev.txt
python -m flask --app app run --port 5000   # in one terminal
python tests/browser_acceptance.py          # in another
```

The script drives an installed Chrome through Playwright, asserts the B1–B8
checks, writes `docs/validation-results.json` and captures screenshots into
`docs/captures/`.

> This is a local Playwright script, **not** the Playwright MCP integration.
> Playwright MCP was not available in this environment, so no MCP results are
> claimed.

### Browser acceptance results (B1–B8)

All **31 checks passed** on the latest commit.

| Case | Check | Expected | Observed | Status |
| --- | --- | --- | --- | --- |
| B1 | Fixed bias IC | ≈ 4.708 mA | 4.708 mA | PASS |
| B1 | Emitter bias IC | ≈ 3.314 mA | 3.314 mA | PASS |
| B1 | Divider bias IC | ≈ 1.230 mA | 1.23 mA | PASS |
| B2 | Run status | Success | Success | PASS |
| B2 | VB | ≈ 2.004 V | 2.004 V | PASS |
| B2 | VCE | ≈ 7.754 V | 7.754 V | PASS |
| B2 | IC | ≈ 1.324 mA | 1.324 mA | PASS |
| B2 | Region | Active | Active | PASS |
| B2 | Engine provenance | ngspice + run id + model | ngspice Run … +2 more ngspice-47 Model QN3904 | PASS |
| B2 | Netlist visible | Q1 vc vb ve QN3904 | present | PASS |
| B3 | IC follows analytical (±8 %) | 0.946 mA ± 8 % | 0.919 mA (2.9 % off) | PASS |
| B3 | VCE follows analytical (±0.2 V) | 8.495 V ± 0.2 V | 8.591 V | PASS |
| B3 | Result differs from defaults | VCE ≠ 7.754 V | 8.591 V vs 7.754 V | PASS |
| B4 | Frequency points | > 100 | 301 | PASS |
| B4 | Gain + phase series | 2 | 2 | PASS |
| B4 | Gain at 1 kHz | +4.89 dB | +4.89 dB | PASS |
| B4 | Low corner fL | 1.786 Hz | 1.786 Hz | PASS |
| B4 | High corner fH | 128.7 MHz | 128.7 MHz | PASS |
| B5 | Vin peak | 10 mV | 10 mV | PASS |
| B5 | Vout peak | 17.594 mV | 17.594 mV | PASS |
| B5 | Phase inversion | กลับเฟส 180° | กลับเฟส 180° | PASS |
| B5 | Waveform series | 2 | 2 | PASS |
| B6 | Vout doubles at 20 mV | ≈ 35.188 mV | 35.186 mV | PASS |
| B6 | Vin follows input | ≈ 20 mV | 19.999 mV | PASS |
| B7 | Error state shown | Error | Error | PASS |
| B7 | No successful result | 0 | 0 | PASS |
| B7 | Message explains RE | range message | RE (kΩ): ต้องอยู่ระหว่าง 0.001 – 100 | PASS |
| B8 | Desktop 1280 px overflow | 0 px | 0 px | PASS |
| B8 | Mobile 390 px overflow | 0 px | 0 px | PASS |
| B8 | Mobile AC overflow | 0 px | 0 px | PASS |
| ALL | No browser console errors | none | none | PASS |

Results and screenshots: [`docs/validation.md`](docs/validation.md),
[`docs/validation-results.json`](docs/validation-results.json),
[`docs/captures/`](docs/captures/).

## 7. Scope and known limitations

In scope:

* one reference CE voltage-divider circuit;
* real DC, AC and transient analysis;
* all three analytical Lab 3 bias modes on `/bias`.

Out of scope (deliberately not implemented):

* free-form circuit editor or arbitrary topologies;
* AC/transient for every bias mode;
* FET support;
* a self-written SPICE solver;
* animated circuit overlays;
* deployment.

Other limitations:

* the shipped `QN3904` card is generic, not a measured device;
* the analytical comparison is a first-order DC model, so a few percent of
  difference from SPICE is expected and is shown, not hidden;
* transient amplitudes are measured after dropping the first 40 % of the run to
  avoid startup transients, so very short runs are less accurate.

## 8. Project layout

```
app.py                     Flask routes, validation, comparison rows
dc_bias.py                 Lab 3 analytical bias models
spice_engine.py            ngspice discovery, netlists, subprocess runner, parsers
run.cmd                    Windows launcher (finds Python + ngspice, sets port)
templates/base.html        Shared header, nav, engine chip, favicon
templates/index.html       Lab 4 simulator UI
templates/bias.html        Lab 3 analytical bias UI
static/style.css           Styling and responsive rules
static/app.js              Tabs, live input bindings, SVG chart renderer
tests/test_lab04.py        Analytical, netlist, validation, ngspice tests
tests/browser_acceptance.py Playwright B1–B8 acceptance + screenshots
docs/validation.md         Acceptance report with PASS/FAIL and evidence
docs/captures/             Screenshots referenced by the report
```
