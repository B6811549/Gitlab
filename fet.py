"""Engineering logic for the FET Bias & Q-Point Analyzer (Lab 06).

Pure functions only: no Flask, no HTML, no I/O.

Covers N-channel JFET / d-MOSFET (Shockley) and e-MOSFET (square-law)
with Fixed, Self-Bias, Voltage-Divider and Drain-to-Gate Feedback bias.
"""

import math
from dataclasses import dataclass
from typing import Callable, Mapping, Optional, Tuple

# ตัวแก้สมการเชิงลบโดยวิธีไบเซกชัน
BISECT_ITERATIONS = 200
BISECT_TOL = 1e-12

# คำเตือนภาษาไทย
CUTOFF_WARNING = "Cutoff: อุปกรณ์ปิด (กระแส Drain เป็นศูนย์) โมเดลนำกระแสใช้ไม่ได้"
TRIODE_WARNING = (
    "Triode / Ohmic: VDS ต่ำกว่าแรงดันเกินที่กำหนด "
    "สมการ Saturation ที่ใช้คำนวณอาจใช้ไม่ได้สนิท"
)
NO_ROOT_WARNING = "ไม่พบรากทางฟิสิกส์ที่ใช้ได้สำหรับจุดทำงานนี้"
INVALID_JFET_VGS_WARNING = (
    "คำเตือน: JFET N-channel ไม่ควรใช้ VGS บวก "
    "(ขั้ว Gate–Source เบี่ยงไปทาง forward)"
)


@dataclass(frozen=True)
class QPoint:
    idq_a: float      # กระแส Drain ที่จุด Q (A)
    vgsq_v: float     # แรงดัน Gate–Source ที่จุด Q (V)
    vdsq_v: float     # แรงดัน Drain–Source ที่จุด Q (V)
    vg_v: float       # แรงดัน Gate อ้างอิงกราวด์ (V)
    vs_v: float       # แรงดัน Source อ้างอิงกราวด์ (V)
    vd_v: float       # แรงดัน Drain อ้างอิงกราวด์ (V)


@dataclass(frozen=True)
class BiasResult:
    point: QPoint
    region: str       # "cutoff" | "active" | "triode"
    warnings: Tuple[str, ...]
    equation_used: str


def _symbol(field: str) -> str:
    return {
        "vdd": "VDD", "rd": "RD", "rs": "RS", "r1": "R1", "r2": "R2",
        "idss": "IDSS", "vp": "VP", "vt": "VT", "k": "K", "vg": "VG",
    }.get(field, field.upper())


def validate_fet_inputs(raw: Mapping[str, str], fields: Tuple[str, ...] = ()) -> Tuple[dict, dict]:
    """แปลงและตรวจค่าอินพุต FET (หน่วย SI: V, Ω, A).

    คืน ``(values, errors)`` เช่นเดียวกับ ``bjt.validate_inputs``.
    """
    fields = fields or (
        "vdd", "rd", "rs", "r1", "r2", "idss", "vp", "vt", "k", "vg",
    )
    resistors = ("rd", "rs", "r1", "r2")
    values: dict = {}
    errors: dict = {}

    for field in fields:
        text = (raw.get(field) or "").strip()
        try:
            value = float(text)
        except ValueError:
            errors[field] = f"{_symbol(field)} ต้องเป็นตัวเลข"
            continue
        if not math.isfinite(value):
            errors[field] = f"{_symbol(field)} ต้องเป็นตัวเลข"
            continue
        values[field] = value

    if "vdd" in values and values["vdd"] <= 0:
        errors["vdd"] = "VDD ต้องมากกว่า 0 V"

    for field in resistors:
        if field in values and values[field] <= 0:
            errors[field] = f"{_symbol(field)} ต้องมากกว่า 0 โอห์ม"

    if "idss" in values and values["idss"] <= 0:
        errors["idss"] = "IDSS ต้องมากกว่า 0 แอมแปร์"

    if "vt" in values and values["vt"] < 0:
        errors["vt"] = "VT ต้องไม่น้อยกว่า 0 V"

    if "k" in values and values["k"] <= 0:
        errors["k"] = "K ต้องมากกว่า 0"

    return values, errors


def classify_region(idq_a: float, vdsq_v: float, vov_v: float) -> str:
    """จำแนกพื้นที่การทำงานของ FET ตามโมเดลที่ใช้คำนวณกระแส.

    - cutoff: กระแสเป็นศูนย์ (อุปกรณ์ปิด)
    - active: โมเดลถูกต้อง (VDS ≥ overdrive, Shockley/Square-law saturation ใช้ได้)
    - triode: VDS < overdrive สมการอิเล็กทรอนิกส์ที่ใช้อาจใช้ไม่ได้สนิท
    """
    if idq_a <= 0:
        return "cutoff"
    if vdsq_v < vov_v - 1e-12:
        return "triode"
    return "active"


def _device_current_jfet_dmosfet(vgs_v: float, idss_a: float, vp_v: float) -> float:
    """Shockley transfer: ID = IDSS * (1 − VGS/VP)^2, VP < 0."""
    return idss_a * (1.0 - vgs_v / vp_v) ** 2


def _device_current_emostfet(vgs_v: float, vt_v: float, k_a_per_v2: float) -> float:
    """Square-law: ID = K * (VGS − VT)^2 เมื่อ VGS > VT; ตัด-off เมื่อ VGS ≤ VT."""
    if vgs_v <= vt_v:
        return 0.0
    return k_a_per_v2 * (vgs_v - vt_v) ** 2


def _bisection_root(h: Callable[[float], float], i_lo: float, i_hi: float) -> Optional[float]:
    """หาค่ารากของ h(i)=0 บน [i_lo, i_hi] โดยไบเซกชัน; คืน None ถ้าไม่มีการเปลี่ยนเครื่องหมาย."""
    f_lo = h(i_lo)
    if abs(f_lo) <= BISECT_TOL:
        return i_lo
    f_hi = h(i_hi)
    if abs(f_hi) <= BISECT_TOL:
        return i_hi
    if f_lo * f_hi > 0:
        return None
    lo, hi = i_lo, i_hi
    for _ in range(BISECT_ITERATIONS):
        mid = 0.5 * (lo + hi)
        f_mid = h(mid)
        if abs(f_mid) <= BISECT_TOL or (hi - lo) < BISECT_TOL:
            return mid
        if f_lo * f_mid <= 0:
            hi = mid
            f_hi = f_mid
        else:
            lo = mid
            f_lo = f_mid
    return 0.5 * (lo + hi)


def _solve_implicit(
    device_current: Callable[[float], float],
    bias_vgs: Callable[[float], float],
    vov_from_vgs: Callable[[float], float],
    i_lo: float,
    i_hi: float,
    fet_type: str,
    boundary_v: float,
) -> Tuple[Optional[float], Optional[float], Tuple[str, ...]]:
    """แก้สมการเชิงลบ ID = g(f(ID)) โดยสแกนหา sign change แล้วไบเซกชัน.

    คืน ``(idq_a, vgsq_v, warnings)``. กรองรากที่ไม่ใช่ทางฟิสิกส์ออกด้วย
    เงื่อนไขอุปกรณ์และเช็กพื้นที่การทำงานทีละราก; เลือกรากแรกที่ผ่าน
    (ไล่จากกระแสต่ำ = จุดทำงานที่เสถียรที่สุด).
    """
    warnings: list[str] = []

    def h(i_d: float) -> float:
        return device_current(bias_vgs(i_d)) - i_d

    i_max = max(i_hi, 1e-6)
    n_scan = 4000
    step = (i_max - i_lo) / n_scan

    roots: list[float] = []
    x_prev = i_lo
    f_prev = h(x_prev)
    if abs(f_prev) <= 1e-12:
        roots.append(x_prev)
    for k in range(1, n_scan + 1):
        x_cur = i_lo + k * step
        f_cur = h(x_cur)
        if f_prev == 0.0:
            roots.append(x_prev)
        elif f_prev * f_cur < 0:
            root = _bisection_root(h, x_prev, x_cur)
            if root is not None:
                roots.append(root)
        x_prev, f_prev = x_cur, f_cur
    if abs(h(i_max)) <= 1e-12:
        roots.append(i_max)

    for i_d in roots:
        if i_d < -1e-12:
            continue
        i_d = max(i_d, 0.0)
        vgs = bias_vgs(i_d)
        vov = vov_from_vgs(vgs)

        # เงื่อนไขอุปกรณ์ (physical validity)
        if fet_type == "jfet":
            if vgs > 1e-9:
                warnings.append(INVALID_JFET_VGS_WARNING)
                continue
            if vgs < boundary_v - 1e-9:
                continue
        elif fet_type == "dmosfet":
            if vgs < boundary_v - 1e-9:
                continue
        elif fet_type == "emostfet":
            if vgs <= boundary_v + 1e-12 and i_d > 1e-12:
                continue

        return i_d, vgs, tuple(warnings)

    warnings.append(NO_ROOT_WARNING)
    return None, None, tuple(warnings)


# ---------------------------------------------------------------------------
# Fixed Bias
# ---------------------------------------------------------------------------

def analyze_fixed_bias(
    *,
    fet_type: str,
    vdd: float,
    rd: float,
    rs: float,
    idss: float = 0.0,
    vp: float = 0.0,
    vt: float = 0.0,
    k: float = 0.0,
    vg: float = 0.0,
) -> BiasResult:
    """Fixed Bias: VGS = VG (Source อ้างกราวด์), VG ป้อนจากแหล่งจ่าย Gate."""
    warnings: list[str] = []

    if fet_type == "emostfet":
        equation_used = "Square-law: ID = K(VGS − VT)^2"
        if vg <= vt:
            pt = QPoint(0.0, vg, vdd, vg, 0.0, vdd)
            return BiasResult(pt, "cutoff", (CUTOFF_WARNING,), equation_used)
        vgs = vg
        idq = k * (vgs - vt) ** 2
    else:
        equation_used = "Shockley: ID = IDSS(1 − VGS/VP)^2"
        vgs = vg
        idq = _device_current_jfet_dmosfet(vgs, idss, vp)

    vs = idq * rs
    vd = vdd - idq * rd
    vds = vdd - idq * (rd + rs)
    vov = vgs - vp if fet_type != "emostfet" else vgs - vt
    region = classify_region(idq, vds, vov)
    if region == "triode":
        warnings.append(TRIODE_WARNING)

    pt = QPoint(idq, vgs, vds, vg, vs, vd)
    return BiasResult(pt, region, tuple(warnings), equation_used)


# ---------------------------------------------------------------------------
# Self-Bias (JFET / d-MOSFET)
# ---------------------------------------------------------------------------

def analyze_self_bias(
    *,
    fet_type: str,
    vdd: float,
    rd: float,
    rs: float,
    idss: float,
    vp: float,
) -> BiasResult:
    """Self-Bias: VG ≈ 0, VGS = −ID·RS. แก้สมการเชิงลบด้วยไบเซกชัน."""
    equation_used = (
        "Shockley: ID = IDSS(1 − VGS/VP)^2 (Self-Bias, VGS = −ID·RS)"
    )
    warnings: list[str] = []

    def device_current(vgs: float) -> float:
        return _device_current_jfet_dmosfet(vgs, idss, vp)

    def bias_vgs(i_d: float) -> float:
        return -i_d * rs

    def vov_from_vgs(vgs: float) -> float:
        return vgs - vp

    i_hi = abs(vp) / rs if rs > 0 else idss * 10
    idq, vgs, w = _solve_implicit(
        device_current, bias_vgs, vov_from_vgs, 0.0, i_hi, fet_type, vp
    )
    warnings.extend(w)

    if idq is None:
        pt = QPoint(0.0, 0.0, vdd, 0.0, 0.0, vdd)
        return BiasResult(pt, "cutoff", (NO_ROOT_WARNING,), equation_used)

    vs = idq * rs
    vd = vdd - idq * rd
    vds = vdd - idq * (rd + rs)
    vov = vgs - vp
    region = classify_region(idq, vds, vov)
    if region == "triode":
        warnings.append(TRIODE_WARNING)

    pt = QPoint(idq, vgs, vds, 0.0, vs, vd)
    return BiasResult(pt, region, tuple(warnings), equation_used)


# ---------------------------------------------------------------------------
# Voltage-Divider Bias (JFET / d-MOSFET)
# ---------------------------------------------------------------------------

def analyze_divider_bias(
    *,
    fet_type: str,
    vdd: float,
    rd: float,
    rs: float,
    idss: float,
    vp: float,
    r1: float,
    r2: float,
) -> BiasResult:
    """Voltage-Divider: VG = VDD·R2/(R1+R2), VGS = VG − ID·RS."""
    equation_used = (
        "Shockley: ID = IDSS(1 − VGS/VP)^2 (Divider, VGS = VG − ID·RS)"
    )
    warnings: list[str] = []

    vg = vdd * r2 / (r1 + r2)

    def device_current(vgs: float) -> float:
        return _device_current_jfet_dmosfet(vgs, idss, vp)

    def bias_vgs(i_d: float) -> float:
        return vg - i_d * rs

    def vov_from_vgs(vgs: float) -> float:
        return vgs - vp

    i_hi = (vg - vp) / rs if rs > 0 else idss * 10
    i_hi = max(i_hi, idss * 2)
    idq, vgs, w = _solve_implicit(
        device_current, bias_vgs, vov_from_vgs, 0.0, i_hi, fet_type, vp
    )
    warnings.extend(w)

    if idq is None:
        pt = QPoint(0.0, vg, vdd, vg, 0.0, vdd)
        return BiasResult(pt, "cutoff", (NO_ROOT_WARNING,), equation_used)

    vs = idq * rs
    vd = vdd - idq * rd
    vds = vdd - idq * (rd + rs)
    vov = vgs - vp
    region = classify_region(idq, vds, vov)
    if region == "triode":
        warnings.append(TRIODE_WARNING)

    pt = QPoint(idq, vgs, vds, vg, vs, vd)
    return BiasResult(pt, region, tuple(warnings), equation_used)


# ---------------------------------------------------------------------------
# e-MOSFET Fixed / Divider / Feedback
# ---------------------------------------------------------------------------

def analyze_emostfet_fixed_bias(
    *,
    vdd: float,
    rd: float,
    rs: float,
    vt: float,
    k: float,
    vg: float,
) -> BiasResult:
    """e-MOSFET Fixed Bias."""
    equation_used = "Square-law: ID = K(VGS − VT)^2"
    if vg <= vt:
        pt = QPoint(0.0, vg, vdd, vg, 0.0, vdd)
        return BiasResult(pt, "cutoff", (CUTOFF_WARNING,), equation_used)
    vgs = vg
    idq = k * (vgs - vt) ** 2
    vs = idq * rs
    vd = vdd - idq * rd
    vds = vdd - idq * (rd + rs)
    region = classify_region(idq, vds, vgs - vt)
    warnings: list[str] = []
    if region == "triode":
        warnings.append(TRIODE_WARNING)
    pt = QPoint(idq, vgs, vds, vg, vs, vd)
    return BiasResult(pt, region, tuple(warnings), equation_used)


def analyze_emostfet_divider_bias(
    *,
    vdd: float,
    rd: float,
    rs: float,
    vt: float,
    k: float,
    r1: float,
    r2: float,
) -> BiasResult:
    """e-MOSFET Voltage-Divider Bias: VG = VDD·R2/(R1+R2), VGS = VG − ID·RS."""
    vg = vdd * r2 / (r1 + r2)
    equation_used = (
        "Square-law: ID = K(VGS − VT)^2 (Divider, VGS = VG − ID·RS)"
    )
    if vg <= vt:
        pt = QPoint(0.0, vg, vdd, vg, 0.0, vdd)
        return BiasResult(pt, "cutoff", (CUTOFF_WARNING,), equation_used)

    def bias_vgs(i_d: float) -> float:
        return vg - i_d * rs

    i_hi = (vg - vt) / rs if rs > 0 else (vdd - vt) / rd if rd > 0 else 1e-3
    return _solve_emostfet_implicit(
        vdd=vdd, rd=rd, rs=rs, vt=vt, k=k,
        bias_vgs=bias_vgs, equation_used=equation_used, i_hi=max(i_hi, 1e-6),
    )


def analyze_emostfet_feedback_bias(
    *,
    vdd: float,
    rd: float,
    rs: float,
    vt: float,
    k: float,
) -> BiasResult:
    """e-MOSFET Drain-to-Gate Feedback: VGS ≈ VD = VDD − ID·RD (Source กราวด์)."""
    equation_used = (
        "Square-law: ID = K(VGS − VT)^2 (Feedback, VGS ≈ VD = VDD − ID·RD)"
    )

    def bias_vgs(i_d: float) -> float:
        return vdd - i_d * rd

    i_hi = (vdd - vt) / rd if rd > 0 and vdd > vt else 1e-3
    return _solve_emostfet_implicit(
        vdd=vdd, rd=rd, rs=rs, vt=vt, k=k,
        bias_vgs=bias_vgs, equation_used=equation_used, i_hi=max(i_hi, 1e-6),
    )


def _solve_emostfet_implicit(
    *,
    vdd: float,
    rd: float,
    rs: float,
    vt: float,
    k: float,
    bias_vgs: Callable[[float], float],
    equation_used: str,
    i_hi: float,
) -> BiasResult:
    """ตัวแก้ร่วมสำหรับ e-MOSFET Divider / Feedback (สมการเชิงลบ)."""
    warnings: list[str] = []

    def device_current(vgs: float) -> float:
        return _device_current_emostfet(vgs, vt, k)

    def vov_from_vgs(vgs: float) -> float:
        return vgs - vt

    idq, vgs, w = _solve_implicit(
        device_current, bias_vgs, vov_from_vgs, 0.0, i_hi, "emostfet", vt
    )
    warnings.extend(w)

    if idq is None:
        vg_at_zero = bias_vgs(0.0)
        pt = QPoint(0.0, vg_at_zero, vdd, vg_at_zero, 0.0, vdd)
        return BiasResult(pt, "cutoff", (CUTOFF_WARNING,), equation_used)

    vs = idq * rs
    vd = vdd - idq * rd
    vds = vdd - idq * (rd + rs)
    vov = vgs - vt
    region = classify_region(idq, vds, vov)
    if region == "triode":
        warnings.append(TRIODE_WARNING)

    pt = QPoint(idq, vgs, vds, bias_vgs(0.0), vs, vd)
    return BiasResult(pt, region, tuple(warnings), equation_used)


def as_dict(result: BiasResult, fet_type: str, bias_mode: str) -> dict:
    """คืน dict สำหรับ Flask template (หน่วย mA และ V) คล้าย bjt.as_dict."""
    point = result.point
    return {
        "fet_type": fet_type,
        "bias_mode": bias_mode,
        "idq_ma": point.idq_a * 1e3,
        "vgsq_v": point.vgsq_v,
        "vdsq_v": point.vdsq_v,
        "vg_v": point.vg_v,
        "vs_v": point.vs_v,
        "vd_v": point.vd_v,
        "region": result.region,
        "warnings": list(result.warnings),
        "equation_used": result.equation_used,
    }
