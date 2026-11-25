# AGENTS.md — working notes for this repository

## What this is

ENG29 2121 Lab 04: a Flask + ngspice Common-Emitter amplifier simulator that
also preserves the Lab 3 analytical DC-bias calculator. It is a course
assignment, not a product. Keep the scope tight.

## Non-negotiable constraints

* **Real ngspice output only.** Never invent, smooth over, or hard-code
  simulation data. Never render a chart or `Success` state when ngspice failed.
* **One reference circuit.** CE voltage-divider only. No circuit editor, no
  arbitrary topologies, no FET support, no home-made SPICE solver.
* **Lab 3 must keep working.** Fixed, Emitter and Voltage Divider analytical
  modes on `/bias` and their tests are regression-protected.
* **Validate before simulating.** All form values are parsed and range-checked
  in `app.parse_spice_form` before a netlist exists. Display units
  (kΩ, µF, mV, ms) are converted to SI only after validation.
* **Safe subprocess use.** `subprocess.run` with an argument list,
  `shell=False`, 30 s timeout, isolated `TemporaryDirectory` per run.
* **UI language is Thai** for labels/notes, with English technical terms.
  Keep units visible on every numeric field and every KPI.
* **No deployment work.** Local development server is the target.

## Commands

```powershell
# Python is at C:\Users\athan\AppData\Local\Programs\Python\Python312\python.exe
# New PowerShell sessions do not inherit the updated PATH; prepend it:
$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")

cd C:\Users\athan\Documents\transistor-simulator
.\run.cmd                            # finds Python + ngspice, port 5000
python -m flask --app app run --port 5000 --host 127.0.0.1
python -m unittest discover -s tests -v
python tests/browser_acceptance.py   # requires the server above to be running
```

ngspice console binary:
`C:\Users\athan\AppData\Local\ngspice\Spice64\bin\ngspice_con.EXE`.
Use `ngspice_con.exe`; the GUI binary detaches before data files are written.

## Architecture

| File | Responsibility |
| --- | --- |
| `app.py` | Routes `/` and `/bias`, field metadata, validation, unit conversion, comparison rows, template filters |
| `dc_bias.py` | Pure analytical bias maths for the three Lab 3 modes |
| `spice_engine.py` | Engine discovery, netlist builders, subprocess runner, parsers, metrics, `SpiceError` |
| `templates/index.html` | Lab 4 simulator; tabs, KPI cards, comparison, provenance, netlist/log panels |
| `templates/bias.html` | Lab 3 calculator |
| `static/app.js` | Tabs, live value strip, SVG chart renderer, submit-state handling |
| `static/style.css` | Styling and responsive breakpoints |

Data flow: form → validation → `CircuitParams` (SI) → netlist → ngspice →
parsed arrays/metrics → template context → SVG chart JSON in `#sim-data`.

## Gotchas discovered the hard way

* `@q1[vce]` is not a valid ngspice vector; `VCE` is computed as
  `v(vc) - v(ve)` from parsed node voltages. A single invalid vector makes
  `print` abort, so only request vectors that exist.
* The `.control` block must contain the analysis command and the `wrdata`
  calls; `set wr_singlescale` and `set wr_vecnames` are required for the parser.
* Transient `Vout` has a ~9 V DC offset; the chart plots the mean-removed
  `vout_ac_mv` and says so. Do not "fix" this by hiding the DC value.
* Chart JSON is served inline in `<script id="sim-data">`; `static/app.js`
  expects `mode` plus either `freq_hz`/`gain_db`/`phase_deg` or
  `t_ms`/`vin_mv`/`vout_ac_mv`.
* Inputs use `step="any"` on purpose. Integer-like steps caused false HTML5
  `:invalid` states for legitimate values such as `ac_stop_hz=1000000000`.
* The AC sweep defaults to 0.1 Hz – 1 GHz. A narrower stop hides the high
  corner and the UI then honestly reports “not determined in sweep range”.
* Flask dev server caches templates when `debug` is off; restart it after
  editing `templates/`.
* Browser acceptance runs headless Chrome via Playwright and writes
  `docs/validation-results.json` plus `docs/captures/*.png`. Re-run it after any
  UI change and update `docs/validation.md` if numbers move.

## Definition of done for changes

1. `python -m unittest discover -s tests -v` → all pass.
2. Run the app and `python tests/browser_acceptance.py` → 31/31 pass, no console
   errors.
3. `docs/validation.md` numbers/screenshots still match.
4. No new fabricated data path, no `shell=True`, no stale-success path.
