"""Flask routes for the BJT common-emitter DC bias calculator.

This module only parses the form, calls the engineering functions in
``bjt``, and renders the page.
"""

import math
from dataclasses import astuple

from flask import Flask, render_template, request

import bjt

import fet


app = Flask(__name__)

DEFAULTS = {
    "vcc": "12.0",
    "r1": "100",
    "r2": "22",
    "rc": "2.2",
    "re": "1.0",
    "rb": "1000",
    "beta": "100",
    "vbe": "0.70",
}

BIAS_MODES = (
    ("divider", "Voltage Divider Bias"),
    ("fixed", "Fixed Bias"),
    ("emitter", "Emitter Bias (single supply)"),
)

DEFAULT_BIAS_MODE = "divider"

FIELD_META = (
    {"name": "vcc", "symbol": "V<sub>CC</sub>",
     "caption": "Supply Voltage", "units": ("V",),
     "modes": ("divider", "fixed", "emitter")},
    {"name": "r1", "symbol": "R<sub>1</sub>",
     "caption": "Upper Divider", "units": ("Ω", "kΩ"),
     "modes": ("divider",)},
    {"name": "r2", "symbol": "R<sub>2</sub>",
     "caption": "Lower Divider", "units": ("Ω", "kΩ"),
     "modes": ("divider",)},
    {"name": "rc", "symbol": "R<sub>C</sub>",
     "caption": "Collector Resistor", "units": ("Ω", "kΩ"),
     "modes": ("divider", "fixed", "emitter")},
    {"name": "re", "symbol": "R<sub>E</sub>",
     "caption": "Emitter Resistor", "units": ("Ω", "kΩ"),
     "modes": ("divider", "emitter")},
    {"name": "rb", "symbol": "R<sub>B</sub>",
     "caption": "Base Resistor", "units": ("Ω", "kΩ", "MΩ"),
     "modes": ("fixed", "emitter")},
    {"name": "beta", "symbol": "β",
     "caption": "Current Gain", "units": ("–",),
     "modes": ("divider", "fixed", "emitter")},
    {"name": "vbe", "symbol": "V<sub>BE</sub>",
     "caption": "Base-Emitter Voltage", "units": ("V",),
     "modes": ("divider", "fixed", "emitter")},
)

UNIT_OPTIONS = {meta["name"]: meta["units"] for meta in FIELD_META}

DEFAULT_UNITS = {
    meta["name"]: ("kΩ" if "kΩ" in meta["units"] else meta["units"][0])
    for meta in FIELD_META
}

ALL_RESISTORS = ("r1", "r2", "rc", "re", "rb")

EXTREME_MESSAGE = "ผลลัพธ์เกินขอบเขตที่คำนวณได้ กรุณาลดขนาดค่าอินพุต"


def _mode_fields(bias_mode):
    """Return the tuple of field names required for the given bias mode."""
    return bjt.MODE_FIELDS.get(bias_mode, bjt.MODE_FIELDS["divider"])


def _read_units(source):
    """Pick the posted unit for each field.

    Missing or unknown units fall back to Ω when available so older or
    partial form posts keep their physical meaning.
    """
    units = {}
    for field in UNIT_OPTIONS:
        allowed = UNIT_OPTIONS[field]
        posted = source.get(f"{field}_unit")
        if posted in allowed:
            units[field] = posted
        elif "Ω" in allowed:
            units[field] = "Ω"
        else:
            units[field] = allowed[0]
    return units


def _apply_units(form, units, fields):
    """Convert the display-unit form strings to SI values as strings.

    kΩ and MΩ are multiplied by 1000 / 1e6. Missing or unknown units are
    treated as Ω. Non-numeric text passes through untouched so validation
    reports it. Only converts fields in ``fields``.
    """
    scaled = dict(form)
    for field in fields:
        text = (form.get(field) or "").strip()
        unit = units.get(field)
        if unit == "kΩ":
            try:
                scaled[field] = repr(float(text) * 1000)
            except ValueError:
                scaled[field] = text
        elif unit == "MΩ":
            try:
                scaled[field] = repr(float(text) * 1_000_000)
            except ValueError:
                scaled[field] = text
    return scaled


def _is_finite(point):
    return all(math.isfinite(value) for value in astuple(point))


def _page(form, units, errors, bias_mode, result=None, independent=None,
          difference=None, agrees=None):
    active_fields = set(_mode_fields(bias_mode))
    return render_template(
        "index.html",
        fields=FIELD_META,
        bias_modes=BIAS_MODES,
        bias_mode=bias_mode,
        bias_mode_label=dict(BIAS_MODES).get(bias_mode, bias_mode),
        active_fields=active_fields,
        form=form,
        units=units,
        errors=errors,
        result=result,
        independent=independent,
        difference=difference,
        agrees=agrees,
        vce_sat=bjt.VCE_SAT,
    )


def _unknown_mode_page():
    """Return the default Divider form with 400; never calculate a guess."""
    fields = _mode_fields(DEFAULT_BIAS_MODE)
    form = {k: DEFAULTS[k] for k in fields}
    units = {k: DEFAULT_UNITS[k] for k in fields}
    return _page(form, units, {"_form": "โหมดไบอัสไม่รู้จัก"},
                 DEFAULT_BIAS_MODE), 400


def _render_page(form, units, errors, bias_mode, values):
    if errors:
        return _page(form, units, errors, bias_mode), 400

    try:
        if bias_mode == "divider":
            result = bjt.analyze_ce_bias(**values)
            independent = bjt.solve_nodal(**values)
        elif bias_mode == "fixed":
            result = bjt.analyze_fixed_bias(**values)
            independent = None
        elif bias_mode == "emitter":
            result = bjt.analyze_emitter_bias(**values)
            independent = None
        else:
            return _page(form, units, {"_form": "โหมดไบอัสไม่รู้จัก"}, bias_mode), 400
    except (ValueError, ZeroDivisionError, OverflowError):
        return _page(form, units, {"_form": EXTREME_MESSAGE}, bias_mode), 400

    if not _is_finite(result.point):
        return _page(form, units, {"_form": EXTREME_MESSAGE}, bias_mode), 400

    difference = None
    agrees = None
    if independent is not None and _is_finite(independent):
        difference = bjt.compare_operating_points(result.point, independent)
        agrees = difference <= bjt.CHECK_TOLERANCE

    return _page(form, units, {}, bias_mode,
                 bjt.as_dict(result, bias_mode), independent,
                 difference, agrees)


@app.template_filter("current")
def format_current(amps):
    if abs(amps) >= 1e-3:
        return f"{amps * 1e3:.2f} mA"
    if abs(amps) >= 1e-6:
        return f"{amps * 1e6:.1f} µA"
    if amps == 0:
        return "0.0 µA"
    return f"{amps * 1e9:.1f} nA"


@app.template_filter("current_ma")
def format_current_ma(milliamp):
    return format_current(milliamp / 1e3)


@app.template_filter("voltage")
def format_voltage(volts):
    return f"{volts:.2f} V"


@app.get("/")
def index():
    bias_mode = request.args.get("bias_mode", DEFAULT_BIAS_MODE)
    if bias_mode not in dict(BIAS_MODES):
        return _unknown_mode_page()
    fields = _mode_fields(bias_mode)
    defaults_subset = {k: DEFAULTS[k] for k in fields}
    units_subset = {k: DEFAULT_UNITS[k] for k in fields}
    values, errors = bjt.validate_inputs(
        _apply_units(defaults_subset, units_subset, fields), fields)
    return _render_page(defaults_subset, units_subset, errors, bias_mode, values)


@app.post("/")
def calculate():
    bias_mode = request.form.get("bias_mode", DEFAULT_BIAS_MODE)
    if bias_mode not in dict(BIAS_MODES):
        return _unknown_mode_page()
    fields = _mode_fields(bias_mode)
    form = {field: request.form.get(field, "") for field in fields}
    form["bias_mode"] = bias_mode
    units = _read_units(request.form)
    units_subset = {k: units[k] for k in fields if k in units}
    scaled = _apply_units(form, units_subset, fields)
    values, errors = bjt.validate_inputs(scaled, fields)
    return _render_page(form, units_subset, errors, bias_mode, values)


# ---------------------------------------------------------------------------
# FET Bias & Q-Point Analyzer (Lab 06) — แยกจากหน้า BJT เดิม
# ---------------------------------------------------------------------------

DEFAULT_FET_TYPE = "jfet"
DEFAULT_FET_BIAS_MODE = "self"

FET_DEFAULTS = {
    "fet_type": "jfet",
    "bias_mode": "self",
    "vdd": "15.0",
    "rd": "2.0",
    "rs": "1.0",
    "idss": "8.0",
    "vp": "-4.0",
    "vt": "2.0",
    "k": "1.0",
    "vg": "0.0",
    "r1": "400.0",
    "r2": "100.0",
}

FET_BIAS_MODES = (
    ("fixed", "Fixed Bias"),
    ("self", "Self-Bias"),
    ("divider", "Voltage-Divider Bias"),
    ("feedback", "Drain-to-Gate Feedback"),
)

FET_TYPES = (
    ("jfet", "JFET"),
    ("dmosfet", "d-MOSFET (ขั้วเสื่อม)"),
    ("emostfet", "e-MOSFET (ขั้วเพิ่ม)"),
)

FET_FIELD_META = (
    {"name": "vdd", "symbol": "V<sub>DD</sub>", "caption": "แรงดันจ่าย", "units": ("V",),
     "modes": ("fixed", "self", "divider", "feedback"), "types": None},
    {"name": "rd", "symbol": "R<sub>D</sub>", "caption": "ตัวต้านทานที่ Drain", "units": ("Ω", "kΩ"),
     "modes": ("fixed", "self", "divider", "feedback"), "types": None},
    {"name": "rs", "symbol": "R<sub>S</sub>", "caption": "ตัวต้านทานที่ Source", "units": ("Ω", "kΩ"),
     "modes": ("self", "divider"), "types": None},
    {"name": "idss", "symbol": "I<sub>DSS</sub>", "caption": "กระแสตัวอย่าง", "units": ("mA",),
     "modes": ("fixed", "self", "divider", "feedback"), "types": ("jfet", "dmosfet")},
    {"name": "vp", "symbol": "V<sub>P</sub>", "caption": "แรงดันหนีบ VGS(off)", "units": ("V",),
     "modes": ("fixed", "self", "divider", "feedback"), "types": ("jfet", "dmosfet")},
    {"name": "vt", "symbol": "V<sub>T</sub>", "caption": "แรงดันเกณฑ์", "units": ("V",),
     "modes": ("fixed", "divider", "feedback"), "types": ("emostfet",)},
    {"name": "k", "symbol": "K", "caption": "ตัวคูณโมเดล e-MOSFET", "units": ("mA/V²",),
     "modes": ("fixed", "divider", "feedback"), "types": ("emostfet",)},
    {"name": "vg", "symbol": "V<sub>G</sub>", "caption": "แรงดัน Gate", "units": ("V",),
     "modes": ("fixed",), "types": None},
    {"name": "r1", "symbol": "R<sub>1</sub>", "caption": "ตัวต้านทานแบ่งบน", "units": ("Ω", "kΩ"),
     "modes": ("divider",), "types": None},
    {"name": "r2", "symbol": "R<sub>2</sub>", "caption": "ตัวต้านทานแบ่งล่าง", "units": ("Ω", "kΩ"),
     "modes": ("divider",), "types": None},
)

# หน่วยเริ่มต้นต่อฟิลด์ (หน่วยย่อยจะถูกแปลงเป็น SI ใน _apply_units + ขยะเพิ่มด้านล่าง)
DEFAULT_FET_UNITS = {
    "vdd": "V",
    "rd": "kΩ",
    "rs": "kΩ",
    "idss": "mA",
    "vp": "V",
    "vt": "V",
    "k": "mA/V²",
    "vg": "V",
    "r1": "kΩ",
    "r2": "kΩ",
}

FETCH_EXTRA_SCALE = {
    # ฟิลด์เหล่านี้ต้องคูณตัวคูณเพิ่มเติมหลังจาก _apply_units แปลง Ω/kΩ แล้ว
    "idss": {"mA": 1e-3},
    "k": {"mA/V²": 1e-3},
}


def _fet_active_fields(fet_type, bias_mode):
    active = set()
    for f in FET_FIELD_META:
        if bias_mode in f["modes"] and (f["types"] is None or fet_type in f["types"]):
            active.add(f["name"])
    return active


def _read_fet_units(source):
    units = {}
    for meta in FET_FIELD_META:
        field = meta["name"]
        allowed = meta["units"]
        posted = source.get(f"{field}_unit")
        if posted in allowed:
            units[field] = posted
        else:
            # ถ้าไม่ได้ระบุหน่วย ให้ใช้หน่วยเริ่มต้นเดียวกับที่ UI แสดง (เช่น kΩ ไม่ใช่ Ω)
            units[field] = DEFAULT_FET_UNITS.get(field, allowed[0])
    return units


def _apply_fet_units(form, units, fields):
    scaled = _apply_units(form, units, fields)  # Ω/kΩ → Ω
    for field in fields:
        if field in FETCH_EXTRA_SCALE:
            text = (form.get(field) or "").strip()
            unit = units.get(field)
            mult = FETCH_EXTRA_SCALE[field].get(unit)
            if mult is not None:
                try:
                    scaled[field] = repr(float(text) * mult)
                except ValueError:
                    pass  # ให้ validate รายงานค่าที่ไม่ใช่ตัวเลขต่อไป
    return scaled


def _frange(start, stop, step):
    vals = []
    v = start
    while v <= stop + 1e-12:
        vals.append(v)
        v += step
    return vals


from markupsafe import Markup


def _svg_graph(title, x_label, y_label, x_min, x_max, y_min, y_max,
               curves, dots, w=560, h=330):
    """สร้าง inline SVG กราฟแกน Cartesian เส้นโค้ง + จุด Q (สตริงพร้อมใส่ในเทมเพลต)."""
    mx, my = 52, 28
    gw, gh = w - 2 * mx, h - 2 * my

    def px(x):
        return mx + (x - x_min) / (x_max - x_min) * gw

    def py(y):
        return my + gh - (y - y_min) / (y_max - y_min) * gh

    parts = [
        f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" '
        f'class="graph" role="img" aria-label="{title}">',
        f'<rect width="{w}" height="{h}" fill="#fff"/>',
        f'<line x1="{px(x_min):.2f}" y1="{py(y_min):.2f}" x2="{px(x_max):.2f}" '
        f'y2="{py(y_min):.2f}" stroke="#3b4553" stroke-width="2"/>',
        f'<line x1="{px(x_min):.2f}" y1="{py(y_min):.2f}" x2="{px(x_min):.2f}" '
        f'y2="{py(y_max):.2f}" stroke="#3b4553" stroke-width="2"/>',
    ]
    for points, stroke, sw in curves:
        pts = " ".join(f"{px(x):.2f},{py(y):.2f}" for x, y in points)
        parts.append(f'<polyline points="{pts}" fill="none" stroke="{stroke}" '
                     f'stroke-width="{sw}"/>')
    for x, y, label in dots:
        parts.append(f'<circle cx="{px(x):.2f}" cy="{py(y):.2f}" r="5" '
                     f'fill="#10344b" stroke="#fff" stroke-width="3"/>')
        parts.append(f'<text x="{px(x) + 7:.2f}" y="{py(y) - 8:.2f}" '
                     f'font-size="12" fill="#10344b">{label}</text>')
    parts.append(
        f'<text x="{mx}" y="{my - 6}" font-size="14" font-weight="bold" '
        f'fill="#10344b">{title}</text>'
    )
    parts.append(
        f'<text x="{w - mx}" y="{h - 5}" font-size="11" fill="#486275" '
        f'text-anchor="end">{x_label}</text>'
    )
    parts.append(
        f'<text x="{mx - 24}" y="{my + gh / 2:.2f}" font-size="11" '
        f'fill="#486275" text-anchor="end" '
        f'transform="rotate(-90 {mx - 24:.2f} {my + gh / 2:.2f})">{y_label}</text>'
    )
    parts.append("</svg>")
    return Markup("".join(parts))


def _build_fet_graphs(fet_type, bias_mode, values, result):
    """คืน (graph_transfer_svg, graph_loadline_svg) จากค่าคำนวณจริง."""
    vdd = values["vdd"]
    rd = values.get("rd", 0.0)
    rs = values.get("rs", 0.0)
    idq = result["idq_ma"] / 1e3
    vgsq = result["vgsq_v"]
    vdsq = result["vdsq_v"]

    # ---- อุปกรณ์ (transfer function) ----
    if fet_type == "emostfet":
        vt = values["vt"]; k = values["k"]

        def dev(vgs):
            return 0.0 if vgs <= vt else k * (vgs - vt) ** 2

        vgs_lo = vt - 1.0
        vgs_hi = max(vgsq + 3.0, vt + 2.0)
    else:
        idss = values.get("idss", 0.0); vp = values.get("vp", 0.0)

        def dev(vgs):
            return idss * (1.0 - vgs / vp) ** 2

        vgs_lo = vp - 1.0
        vgs_hi = max(vgsq + 2.0, vp + 2.0)
        if fet_type == "jfet":
            vgs_hi = min(vgs_hi, 0.5)

    id_max = max(dev(vgs_hi), idq * 2, 1e-9)
    id_max = max(id_max, 1e-6)

    # ---- เส้นเงื่อนไขวงจร (บนแกน VGS × ID) ----
    if bias_mode == "fixed":
        vg = values.get("vg", 0.0)
        bias_pts = [(vg, 0.0), (vg, id_max)]
    elif bias_mode == "self":
        bias_pts = [(-i * rs, i) for i in _frange(0.0, id_max, id_max / 200)]
    elif bias_mode == "divider":
        vg = vdd * values["r2"] / (values["r1"] + values["r2"])
        bias_pts = [(vg - i * rs, i) for i in _frange(0.0, id_max, id_max / 200)]
    elif bias_mode == "feedback":
        bias_pts = [(vdd - i * rd, i) for i in _frange(0.0, id_max, id_max / 200)]
    else:
        bias_pts = []

    transfer_pts = [(v, dev(v)) for v in _frange(vgs_lo, vgs_hi, (vgs_hi - vgs_lo) / 400)]

    t_x_min, t_x_max = vgs_lo, vgs_hi
    t_y_min, t_y_max = 0.0, id_max

    # ---- เส้นโหลด Drain (บนแกน VDS × ID) ----
    ll_i_max = vdd / (rd + rs) if (rd + rs) > 0 else idq * 2
    ll_i_max = max(ll_i_max, idq * 2, 1e-6)
    loadline_pts = [(vdd, 0.0), (0.0, ll_i_max)]

    l_x_min, l_x_max = 0.0, vdd
    l_y_min, l_y_max = 0.0, ll_i_max

    transfer_svg = _svg_graph(
        "Transfer Characteristic × Bias Line", "VGS (V)", "ID (mA)",
        t_x_min, t_x_max, t_y_min, t_y_max,
        [
            (transfer_pts, "#087d87", 3.0),      # เส้นอุปกรณ์ (เทล)
            (bias_pts, "#a65a2c", 2.0),          # เส้นเงื่อนไขวงจร (น้ำตาล)
        ],
        [(vgsq, idq / 1e3, "Q")],
    )
    loadline_svg = _svg_graph(
        "DC Drain Load Line", "VDS (V)", "ID (mA)",
        l_x_min, l_x_max, l_y_min, l_y_max,
        [(loadline_pts, "#4a6c9f", 3.0)],
        [(vdsq, idq / 1e3, "Q")],
    )
    return transfer_svg, loadline_svg


def _fet_page(form, units, errors, fet_type, bias_mode, result=None,
              graph_transfer=None, graph_loadline=None):
    active_fields = _fet_active_fields(fet_type, bias_mode)
    return render_template(
        "fet.html",
        fet_types=FET_TYPES,
        fet_bias_modes=FET_BIAS_MODES,
        fet_type=fet_type,
        bias_mode=bias_mode,
        bias_mode_label=dict(FET_BIAS_MODES).get(bias_mode, bias_mode),
        fet_type_label=dict(FET_TYPES).get(fet_type, fet_type),
        fields=[f for f in FET_FIELD_META if f["name"] in active_fields],
        active_fields=active_fields,
        form=form,
        units=units,
        errors=errors,
        result=result,
        graph_transfer=graph_transfer,
        graph_loadline=graph_loadline,
    )


def _unknown_fet_page():
    fields = _fet_active_fields(DEFAULT_FET_TYPE, DEFAULT_FET_BIAS_MODE)
    form = {k: FET_DEFAULTS[k] for k in fields}
    units = {k: DEFAULT_FET_UNITS[k] for k in fields}
    return _fet_page(form, units, {"_form": "ชนิด FET หรือวงจรไบอัสไม่รู้จัก"},
                     DEFAULT_FET_TYPE, DEFAULT_FET_BIAS_MODE), 400


def _render_fet_page(form, units, errors, fet_type, bias_mode, values):
    if errors:
        return _fet_page(form, units, errors, fet_type, bias_mode), 400

    try:
        if fet_type == "emostfet":
            if bias_mode == "fixed":
                result = fet.analyze_emostfet_fixed_bias(
                    vdd=values["vdd"], rd=values["rd"], rs=values.get("rs", 0.0),
                    vt=values["vt"], k=values["k"], vg=values.get("vg", 0.0),
                )
            elif bias_mode == "divider":
                result = fet.analyze_emostfet_divider_bias(
                    vdd=values["vdd"], rd=values["rd"], rs=values.get("rs", 0.0),
                    vt=values["vt"], k=values["k"],
                    r1=values["r1"], r2=values["r2"],
                )
            elif bias_mode == "feedback":
                result = fet.analyze_emostfet_feedback_bias(
                    vdd=values["vdd"], rd=values["rd"], rs=values.get("rs", 0.0),
                    vt=values["vt"], k=values["k"],
                )
            else:
                return _fet_page(form, units, {"_form": "วงจรไบอัสนี้ยังไม่รองรับสำหรับ e-MOSFET"},
                                 fet_type, bias_mode), 400
        else:
            if bias_mode == "fixed":
                result = fet.analyze_fixed_bias(
                    fet_type=fet_type, vdd=values["vdd"], rd=values["rd"],
                    rs=values.get("rs", 0.0), idss=values.get("idss", 0.0),
                    vp=values.get("vp", 0.0), vg=values.get("vg", 0.0),
                )
            elif bias_mode == "self":
                result = fet.analyze_self_bias(
                    fet_type=fet_type, vdd=values["vdd"], rd=values["rd"],
                    rs=values["rs"], idss=values["idss"], vp=values["vp"],
                )
            elif bias_mode == "divider":
                result = fet.analyze_divider_bias(
                    fet_type=fet_type, vdd=values["vdd"], rd=values["rd"],
                    rs=values["rs"], idss=values["idss"], vp=values["vp"],
                    r1=values["r1"], r2=values["r2"],
                )
            else:
                return _fet_page(form, units, {"_form": "วงจรไบอัสไม่รู้จัก"},
                                 fet_type, bias_mode), 400
    except (ValueError, ZeroDivisionError, OverflowError):
        return _fet_page(form, units, {"_form": "ผลลัพธ์เกินขอบเขตที่คำนวณได้ กรุณาลดขนาดค่าอินพุต"},
                         fet_type, bias_mode), 400

    result_dict = fet.as_dict(result, fet_type, bias_mode)
    return _fet_page(form, units, {}, fet_type, bias_mode, result_dict,
                     *_build_fet_graphs(fet_type, bias_mode, values, result_dict))


@app.get("/fet")
def fet_index():
    fet_type = request.args.get("fet_type", DEFAULT_FET_TYPE)
    bias_mode = request.args.get("bias_mode", DEFAULT_FET_BIAS_MODE)
    if fet_type not in dict(FET_TYPES):
        return _unknown_fet_page()
    if bias_mode not in dict(FET_BIAS_MODES):
        return _fet_page({}, {}, {"_form": "วงจรไบอัสไม่รู้จัก"},
                         fet_type, bias_mode), 400
    fields = _fet_active_fields(fet_type, bias_mode)
    defaults_subset = {k: FET_DEFAULTS[k] for k in fields}
    # รองรับลิงก์แชร์กรณีตัวอย่าง (EE01–EE09): ค่าที่ส่งมาทาง query string จะทับค่าเริ่มต้น
    for field in fields:
        supplied = (request.args.get(field) or "").strip()
        if supplied:
            defaults_subset[field] = supplied
    units_all = _read_fet_units(request.args)
    units_subset = {k: units_all[k] for k in fields}
    values, errors = fet.validate_fet_inputs(
        _apply_fet_units(defaults_subset, units_subset, fields), fields)
    return _render_fet_page(defaults_subset, units_subset, errors,
                            fet_type, bias_mode, values)


@app.post("/fet")
def fet_calculate():
    fet_type = request.form.get("fet_type", DEFAULT_FET_TYPE)
    bias_mode = request.form.get("bias_mode", DEFAULT_FET_BIAS_MODE)
    if fet_type not in dict(FET_TYPES):
        return _unknown_fet_page()
    fields = _fet_active_fields(fet_type, bias_mode)
    form = {field: request.form.get(field, "") for field in fields}
    # R_S = 0 (Source ต่อกราวด์โดยตรง) ถือว่าถูกต้อง; ถ้าไม่ได้กรอกให้ค่าเริ่มต้นเป็น 0
    if "rs" in fields and not form.get("rs"):
        form["rs"] = "0"
    form["fet_type"] = fet_type
    form["bias_mode"] = bias_mode
    units = _read_fet_units(request.form)
    units_subset = {k: units[k] for k in fields if k in units}
    scaled = _apply_fet_units(form, units_subset, fields)
    values, errors = fet.validate_fet_inputs(scaled, fields)
    return _render_fet_page(form, units_subset, errors, fet_type, bias_mode, values)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
