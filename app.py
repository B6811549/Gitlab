"""Flask application for the ENG29 2121 Lab 04 BJT CE amplifier simulator.

Two routes are exposed:

``/``      the Lab 4 simulator (ngspice DC / AC / Transient on one reference
           common-emitter voltage-divider circuit),
``/bias``  the Lab 3 analytical DC bias calculator with its three bias modes.

Request validation happens here, before any netlist is built.  Simulation is
delegated to :mod:`spice_engine`; analytical values come from :mod:`dc_bias`.
"""

from __future__ import annotations

import math
import sys

from flask import Flask, render_template, request

import dc_bias
import spice_engine

app = Flask(__name__)

MODES = ("dc", "ac", "tran")

# Field metadata used by the template: (key, label, unit, min, max, step)
FIELDS = [
    {"key": "vcc", "label": "VCC", "unit": "V", "group": "supply",
     "min": 1.0, "max": 60.0, "step": "0.1",
     "hint": "แรงดันไฟเลี้ยง collector"},
    {"key": "r1", "label": "R1", "unit": "kΩ", "group": "supply",
     "min": 0.1, "max": 10000.0, "step": "0.1",
     "hint": "ตัวต้านทาน divider ด้านบน"},
    {"key": "r2", "label": "R2", "unit": "kΩ", "group": "supply",
     "min": 0.1, "max": 10000.0, "step": "0.1",
     "hint": "ตัวต้านทาน divider ด้านล่าง"},
    {"key": "rc", "label": "RC", "unit": "kΩ", "group": "amplifier",
     "min": 0.01, "max": 1000.0, "step": "0.01",
     "hint": "collector resistor"},
    {"key": "re", "label": "RE", "unit": "kΩ", "group": "amplifier",
     "min": 0.001, "max": 100.0, "step": "0.01",
     "hint": "ต้องมากกว่า 0 (baseline ไม่มี bypass)"},
    {"key": "rl", "label": "RL", "unit": "kΩ", "group": "amplifier",
     "min": 0.1, "max": 10000.0, "step": "0.1",
     "hint": "โหลดฝั่ง output"},
    {"key": "cin", "label": "Cin", "unit": "µF", "group": "coupling",
     "min": 0.001, "max": 10000.0, "step": "0.1",
     "hint": "input coupling capacitor"},
    {"key": "cout", "label": "Cout", "unit": "µF", "group": "coupling",
     "min": 0.001, "max": 10000.0, "step": "0.1",
     "hint": "output coupling capacitor"},
    {"key": "amp_mv", "label": "Amplitude", "unit": "mV peak", "group": "source",
     "min": 0.1, "max": 500.0, "step": "0.1",
     "hint": "แอมพลิจูดของ SIN source"},
    {"key": "freq_hz", "label": "Frequency", "unit": "Hz", "group": "source",
     "min": 1.0, "max": 1000000.0, "step": "10",
     "hint": "ความถี่ของ SIN source"},
    {"key": "ac_start_hz", "label": "AC start", "unit": "Hz", "group": "analysis",
     "min": 0.01, "max": 100000000.0, "step": "0.1",
     "hint": "จุดเริ่มต้น sweep (.ac)"},
    {"key": "ac_stop_hz", "label": "AC stop", "unit": "Hz", "group": "analysis",
     "min": 1.0, "max": 1000000000.0, "step": "1000",
     "hint": "จุดสิ้นสุด sweep (.ac)"},
    {"key": "tran_stop_ms", "label": "Transient stop", "unit": "ms", "group": "analysis",
     "min": 0.05, "max": 100.0, "step": "0.1",
     "hint": "ระยะเวลาจำลอง (.tran)"},
]

GROUPS = [
    ("supply", "Supply & bias network"),
    ("amplifier", "Amplifier & load"),
    ("coupling", "Coupling capacitors"),
    ("source", "Input source"),
    ("analysis", "Analysis settings"),
]

DEFAULTS = {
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

SI_SCALE = {
    "vcc": 1.0,
    "r1": 1e3,
    "r2": 1e3,
    "rc": 1e3,
    "re": 1e3,
    "rl": 1e3,
    "cin": 1e-6,
    "cout": 1e-6,
    "amp_mv": 1e-3,
    "freq_hz": 1.0,
    "ac_start_hz": 1.0,
    "ac_stop_hz": 1.0,
    "tran_stop_ms": 1e-3,
}


@app.template_filter("num")
def format_number(value, digits: int = 3) -> str:
    """Compact engineering-style number formatting for the results tables."""

    if value is None:
        return "—"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(number):
        return "—"
    magnitude = abs(number)
    if magnitude >= 1000:
        return f"{number:,.0f}"
    if magnitude >= 100:
        return f"{number:.1f}"
    if magnitude >= 1:
        return f"{number:.3f}".rstrip("0").rstrip(".")
    if magnitude == 0:
        return "0"
    if magnitude < 10 ** (-digits):
        return f"{number:.2e}"
    return f"{number:.{digits}f}".rstrip("0").rstrip(".")


@app.template_filter("freq")
def format_frequency(value) -> str:
    """Frequency with an engineering unit that keeps KPI cards compact."""

    if value is None:
        return "—"
    number = float(value)
    if not math.isfinite(number):
        return "—"
    if number >= 1e6:
        return f"{number / 1e6:.4g} MHz"
    if number >= 1e3:
        return f"{number / 1e3:.4g} kHz"
    return f"{number:.4g} Hz"


@app.template_filter("db")
def format_db(value) -> str:
    if value is None:
        return "—"
    return f"{float(value):+.2f} dB"


def _parse_number(
    form,
    field: dict,
    values: dict[str, str],
    errors: list[str],
) -> float | None:
    key = field["key"]
    raw = (form.get(key) or "").strip().replace(",", "")
    values[key] = raw
    if not raw:
        errors.append(f"{field['label']} ({field['unit']}): ต้องกรอกค่า")
        return None
    try:
        number = float(raw)
    except ValueError:
        errors.append(f"{field['label']} ({field['unit']}): ต้องเป็นตัวเลข")
        return None
    if not math.isfinite(number):
        errors.append(f"{field['label']} ({field['unit']}): ค่าไม่ถูกต้อง")
        return None
    low, high = field["min"], field["max"]
    if number < low or number > high:
        errors.append(
            f"{field['label']} ({field['unit']}): ต้องอยู่ระหว่าง {low:g} – {high:g}"
        )
        return None
    return number


def parse_spice_form(form) -> tuple[spice_engine.CircuitParams | None, dict[str, str], list[str]]:
    """Validate the simulator form and convert displayed units to SI."""

    values: dict[str, str] = {}
    errors: list[str] = []
    numbers: dict[str, float] = {}

    for field in FIELDS:
        number = _parse_number(form, field, values, errors)
        if number is not None:
            numbers[field["key"]] = number

    if "ac_start_hz" in numbers and "ac_stop_hz" in numbers:
        if numbers["ac_stop_hz"] <= numbers["ac_start_hz"]:
            errors.append("AC stop (Hz): ต้องมากกว่า AC start")

    if errors:
        return None, values, errors

    try:
        params = spice_engine.CircuitParams(
            vcc=numbers["vcc"],
            r1=numbers["r1"] * SI_SCALE["r1"],
            r2=numbers["r2"] * SI_SCALE["r2"],
            rc=numbers["rc"] * SI_SCALE["rc"],
            re=numbers["re"] * SI_SCALE["re"],
            rl=numbers["rl"] * SI_SCALE["rl"],
            cin_f=numbers["cin"] * SI_SCALE["cin"],
            cout_f=numbers["cout"] * SI_SCALE["cout"],
            amp_v=numbers["amp_mv"] * SI_SCALE["amp_mv"],
            freq_hz=numbers["freq_hz"],
            ac_start_hz=numbers["ac_start_hz"],
            ac_stop_hz=numbers["ac_stop_hz"],
            tran_stop_s=numbers["tran_stop_ms"] * SI_SCALE["tran_stop_ms"],
        )
    except (KeyError, ValueError) as exc:
        errors.append(f"ค่าอินพุตไม่ครบหรือไม่ถูกต้อง: {exc}")
        return None, values, errors
    return params, values, errors


def analytical_divider(params: spice_engine.CircuitParams) -> dc_bias.BiasResult | None:
    """Analytical reference for the same circuit, using the model's BF value."""

    try:
        return dc_bias.voltage_divider_bias(
            vcc=params.vcc,
            r1=params.r1,
            r2=params.r2,
            rc=params.rc,
            re=params.re,
            beta=spice_engine.MODEL_BETA,
            vbe=spice_engine.MODEL_VBE,
        )
    except ValueError:
        return None


def build_comparison(result: dict, analytical: dict | None) -> list[dict]:
    """Row-by-row SPICE vs analytical comparison for the DC panel."""

    if not analytical or result.get("mode") != "dc":
        return []
    rows = [
        ("VB", result["node"]["vb"], analytical["vb"], "V", "base"),
        ("VE", result["node"]["ve"], analytical["ve"], "V", "emitter"),
        ("VC", result["node"]["vc"], analytical["vc"], "V", "collector"),
        ("VCE", result["op"]["vce"], analytical["vce"], "V", "operating point"),
        ("IC", result["op"]["ic_ma"], analytical["ic_ma"], "mA", "collector"),
    ]
    comparison = []
    for label, spice, reference, unit, note in rows:
        delta = spice - reference
        percent = abs(delta / reference) * 100.0 if reference else None
        comparison.append(
            {
                "label": label,
                "note": note,
                "spice": spice,
                "analytical": reference,
                "delta": delta,
                "percent": percent,
                "unit": unit,
            }
        )
    return comparison


def human_frequency(value: float | None) -> str:
    """Short engineering frequency for the validation checklist."""

    if not value:
        return "—"
    if value >= 1e6:
        return f"{value / 1e6:.3g} MHz"
    if value >= 1e3:
        return f"{value / 1e3:.3g} kHz"
    return f"{value:.3g} Hz"


def build_checks(
    result: dict | None,
    params: spice_engine.CircuitParams | None,
    comparison: list[dict],
) -> list[dict]:
    """Acceptance-style checks derived only from the run that just happened.

    A check is ``pass`` when the measured data satisfies the statement, ``fail``
    when it does not, and ``info`` when the sweep simply cannot answer it.
    Nothing here invents a value; every detail string is built from the result.
    """

    if not result:
        return []

    checks: list[dict] = [
        {
            "label": "ngspice run completed",
            "detail": f"run {result['run_id']} · {result['elapsed_ms']:.0f} ms · {result['version']}",
            "status": "pass",
        }
    ]

    if result["mode"] == "dc":
        op = result["op"]
        vce = op["vce"]
        checks.append(
            {
                "label": "Operating point in active region",
                "detail": f"VCE = {vce:.3f} V · region = {op['region']}",
                "status": "pass" if op["region"] == "active" else "fail",
            }
        )
        checks.append(
            {
                "label": "VCE below the supply rail",
                "detail": f"{vce:.3f} V < VCC = {params.vcc:g} V" if params else f"{vce:.3f} V",
                "status": "pass" if params and vce < params.vcc else "fail",
            }
        )
        ic_row = next((row for row in comparison if row["label"] == "IC"), None)
        if ic_row and ic_row["percent"] is not None:
            checks.append(
                {
                    "label": "IC near analytical divider model",
                    "detail": f"{ic_row['percent']:.2f}% difference (limit 10%)",
                    "status": "pass" if ic_row["percent"] <= 10.0 else "fail",
                }
            )
        checks.append(
            {
                "label": "Node voltages parsed from the log",
                "detail": f"VB {result['node']['vb']:.3f} V · VC {result['node']['vc']:.3f} V",
                "status": "pass" if vce > 0 else "fail",
            }
        )

    elif result["mode"] == "ac":
        metrics = result["metrics"]
        points = len(result["freq_hz"])
        checks.append(
            {
                "label": "Frequency sweep returned data",
                "detail": f"{points} plotted points over {human_frequency(metrics['sweep'][0])} – {human_frequency(metrics['sweep'][1])}",
                "status": "pass" if points >= 20 else "fail",
            }
        )
        checks.append(
            {
                "label": "Mid-band gain above 0 dB",
                "detail": f"peak {metrics['peak_gain_db']:+.2f} dB at {human_frequency(metrics['peak_freq_hz'])}",
                "status": "pass" if metrics["peak_gain_db"] > 0 else "fail",
            }
        )
        estimate = result.get("estimate")
        if estimate and metrics.get("gain_db_at_1k") is not None:
            delta = abs(metrics["gain_db_at_1k"] - estimate["gain_db"])
            checks.append(
                {
                    "label": "Gain near small-signal estimate",
                    "detail": f"Δ = {delta:.2f} dB (limit 1.5 dB)",
                    "status": "pass" if delta <= 1.5 else "fail",
                }
            )
        checks.append(
            {
                "label": "Low corner located in sweep",
                "detail": human_frequency(metrics["f_low_hz"]) + " (−3 dB)",
                "status": "pass" if metrics["f_low_hz"] else "info",
            }
        )
        checks.append(
            {
                "label": "High corner located in sweep",
                "detail": human_frequency(metrics["f_high_hz"]) + " (−3 dB)",
                "status": "pass" if metrics["f_high_hz"] else "info",
            }
        )

    else:
        metrics = result["metrics"]
        expected_vin = params.amp_v * 1e3 if params else None
        vin_error = (
            abs(metrics["vin_peak_mv"] - expected_vin) / expected_vin * 100.0
            if expected_vin
            else None
        )
        checks.append(
            {
                "label": "Transient returned a waveform",
                "detail": f"{metrics['rows']} rows over {metrics['stop_ms']:.3g} ms",
                "status": "pass" if metrics["rows"] >= 100 else "fail",
            }
        )
        checks.append(
            {
                "label": "Source amplitude follows the form",
                "detail": (
                    f"{metrics['vin_peak_mv']:.3f} mV vs {expected_vin:.3f} mV ({vin_error:.2f}%)"
                    if vin_error is not None
                    else f"{metrics['vin_peak_mv']:.3f} mV"
                ),
                "status": "pass" if vin_error is not None and vin_error <= 2.0 else "fail",
            }
        )
        checks.append(
            {
                "label": "Common-emitter phase inversion",
                "detail": "กลับเฟส 180°" if metrics["inverted"] else "ไม่กลับเฟส",
                "status": "pass" if metrics["inverted"] else "fail",
            }
        )
        checks.append(
            {
                "label": "Output amplitude above zero",
                "detail": f"Vout = {metrics['vout_peak_mv']:.3f} mV peak",
                "status": "pass" if metrics["vout_peak_mv"] > 0 else "fail",
            }
        )

    return checks


@app.context_processor
def inject_engine() -> dict:
    return {
        "engine": spice_engine.engine_info(),
        "model_name": spice_engine.MODEL_NAME,
        "model_beta": spice_engine.MODEL_BETA,
        "model_note": spice_engine.MODEL_NOTE,
        "field_groups": GROUPS,
        "fields": FIELDS,
        "modes": MODES,
    }


@app.route("/", methods=["GET", "POST"])
def index():
    values = dict(DEFAULTS)
    mode = "dc"
    errors: list[str] = []
    result = None
    failure = None
    analytical = None
    params = None

    if request.method == "POST":
        mode = request.form.get("mode", "dc")
        if mode not in MODES:
            errors.append("โหมดวิเคราะห์ไม่ถูกต้อง")
            mode = "dc"
        params, values, errors = parse_spice_form(request.form)
        if params is not None:
            analytical = analytical_divider(params)
            if not errors:
                try:
                    result = spice_engine.run(mode, params)
                except spice_engine.SpiceError as exc:
                    errors.append(exc.message)
                    failure = {"stage": exc.stage, "log": exc.log}
                except Exception as exc:  # pragma: no cover - defensive boundary
                    print(f"unexpected simulation failure: {exc}", file=sys.stderr)
                    errors.append("เกิดข้อผิดพลาดที่ไม่คาดคิดระหว่างจำลอง ดู Log ด้านล่าง")
                    failure = {"stage": "internal", "log": ""}

    chart_data = None
    if result and result["mode"] == "ac":
        chart_data = {
            "mode": "ac",
            "freq_hz": result["freq_hz"],
            "gain_db": result["gain_db"],
            "phase_deg": result["phase_deg"],
        }
    elif result and result["mode"] == "tran":
        chart_data = {
            "mode": "tran",
            "t_ms": result["t_ms"],
            "vin_mv": result["vin_mv"],
            "vout_mv": result["vout_mv"],
            "vout_ac_mv": result["vout_ac_mv"],
        }

    analytical_dict = analytical.as_dict() if analytical else None
    comparison = build_comparison(result, analytical_dict)
    checks = build_checks(result, params, comparison)
    return render_template(
        "index.html",
        values=values,
        mode=mode,
        errors=errors,
        result=result,
        failure=failure,
        analytical=analytical_dict,
        comparison=comparison,
        checks=checks,
        check_failures=sum(1 for check in checks if check["status"] == "fail"),
        params=params,
        chart_data=chart_data,
        status=("error" if errors else ("success" if result else "idle")),
        defaults=DEFAULTS,
    )


# --------------------------------------------------------------------------- #
# Lab 3 analytical bias page
# --------------------------------------------------------------------------- #

BIAS_FIELDS = {
    "fixed": [
        {"key": "vcc", "label": "VCC", "unit": "V", "min": 1.0, "max": 60.0, "step": "0.1"},
        {"key": "rb", "label": "RB", "unit": "kΩ", "min": 0.1, "max": 10000.0, "step": "1"},
        {"key": "rc", "label": "RC", "unit": "kΩ", "min": 0.01, "max": 1000.0, "step": "0.01"},
        {"key": "beta", "label": "β (hFE)", "unit": "—", "min": 10.0, "max": 1000.0, "step": "1"},
        {"key": "vbe", "label": "VBE", "unit": "V", "min": 0.3, "max": 0.9, "step": "0.01"},
    ],
    "emitter": [
        {"key": "vcc", "label": "VCC", "unit": "V", "min": 1.0, "max": 60.0, "step": "0.1"},
        {"key": "rb", "label": "RB", "unit": "kΩ", "min": 0.1, "max": 10000.0, "step": "1"},
        {"key": "rc", "label": "RC", "unit": "kΩ", "min": 0.01, "max": 1000.0, "step": "0.01"},
        {"key": "re", "label": "RE", "unit": "kΩ", "min": 0.001, "max": 100.0, "step": "0.01"},
        {"key": "beta", "label": "β (hFE)", "unit": "—", "min": 10.0, "max": 1000.0, "step": "1"},
        {"key": "vbe", "label": "VBE", "unit": "V", "min": 0.3, "max": 0.9, "step": "0.01"},
    ],
    "divider": [
        {"key": "vcc", "label": "VCC", "unit": "V", "min": 1.0, "max": 60.0, "step": "0.1"},
        {"key": "r1", "label": "R1", "unit": "kΩ", "min": 0.1, "max": 10000.0, "step": "0.1"},
        {"key": "r2", "label": "R2", "unit": "kΩ", "min": 0.1, "max": 10000.0, "step": "0.1"},
        {"key": "rc", "label": "RC", "unit": "kΩ", "min": 0.01, "max": 1000.0, "step": "0.01"},
        {"key": "re", "label": "RE", "unit": "kΩ", "min": 0.001, "max": 100.0, "step": "0.01"},
        {"key": "beta", "label": "β (hFE)", "unit": "—", "min": 10.0, "max": 1000.0, "step": "1"},
        {"key": "vbe", "label": "VBE", "unit": "V", "min": 0.3, "max": 0.9, "step": "0.01"},
    ],
}

BIAS_DEFAULTS = {
    "fixed": {"vcc": "12", "rb": "240", "rc": "2.2", "beta": "100", "vbe": "0.7"},
    "emitter": {"vcc": "12", "rb": "240", "rc": "2.2", "re": "1", "beta": "100", "vbe": "0.7"},
    "divider": {
        "vcc": "12", "r1": "100", "r2": "22", "rc": "2.2", "re": "1",
        "beta": "100", "vbe": "0.7",
    },
}

BIAS_TITLES = {
    "fixed": "Fixed Bias",
    "emitter": "Emitter Bias",
    "divider": "Voltage Divider Bias",
}


@app.route("/bias", methods=["GET", "POST"])
def bias():
    mode = request.form.get("bias_mode", "fixed") if request.method == "POST" else "fixed"
    if mode not in BIAS_FIELDS:
        mode = "fixed"

    forms: dict[str, dict[str, str]] = {key: dict(value) for key, value in BIAS_DEFAULTS.items()}
    errors: list[str] = []
    result = None

    if request.method == "POST":
        submitted = dict(BIAS_DEFAULTS[mode])
        for field in BIAS_FIELDS[mode]:
            raw = (request.form.get(field["key"]) or "").strip().replace(",", "")
            submitted[field["key"]] = raw
            if not raw:
                errors.append(f"{field['label']} ({field['unit']}): ต้องกรอกค่า")
                continue
            try:
                number = float(raw)
            except ValueError:
                errors.append(f"{field['label']} ({field['unit']}): ต้องเป็นตัวเลข")
                continue
            if not math.isfinite(number) or not (field["min"] <= number <= field["max"]):
                errors.append(
                    f"{field['label']} ({field['unit']}): ต้องอยู่ระหว่าง "
                    f"{field['min']:g} – {field['max']:g}"
                )
        forms[mode] = submitted

        if not errors:
            numbers = {key: float(value) for key, value in submitted.items()}
            try:
                if mode == "fixed":
                    result = dc_bias.fixed_bias(
                        vcc=numbers["vcc"], rb=numbers["rb"] * 1e3,
                        rc=numbers["rc"] * 1e3, beta=numbers["beta"], vbe=numbers["vbe"],
                    )
                elif mode == "emitter":
                    result = dc_bias.emitter_bias(
                        vcc=numbers["vcc"], rb=numbers["rb"] * 1e3,
                        rc=numbers["rc"] * 1e3, re=numbers["re"] * 1e3,
                        beta=numbers["beta"], vbe=numbers["vbe"],
                    )
                else:
                    result = dc_bias.voltage_divider_bias(
                        vcc=numbers["vcc"], r1=numbers["r1"] * 1e3,
                        r2=numbers["r2"] * 1e3, rc=numbers["rc"] * 1e3,
                        re=numbers["re"] * 1e3, beta=numbers["beta"], vbe=numbers["vbe"],
                    )
            except ValueError as exc:
                errors.append(str(exc))

    return render_template(
        "bias.html",
        bias_fields=BIAS_FIELDS,
        bias_forms=forms,
        bias_mode=mode,
        bias_titles=BIAS_TITLES,
        result=result.as_dict() if result else None,
        errors=errors,
        status=("error" if errors else ("success" if result else "idle")),
    )


if __name__ == "__main__":
    app.run(debug=True, port=5000)
