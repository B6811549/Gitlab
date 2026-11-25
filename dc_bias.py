"""Analytical DC bias calculations for the three Lab 3 bias modes.

These are closed-form estimates that assume a constant beta and a constant
base-emitter voltage.  They are kept deliberately independent from ngspice so
that SPICE operating points can be compared against a transparent reference.

All resistances are in ohms and all voltages in volts.
"""

from __future__ import annotations

from dataclasses import dataclass

VBE_DEFAULT = 0.7
BETA_DEFAULT = 100.0


@dataclass(frozen=True)
class BiasResult:
    """Result of one analytical bias calculation."""

    mode: str
    label: str
    ib_ma: float
    ic_ma: float
    ie_ma: float
    vb: float
    ve: float
    vc: float
    vce: float
    region: str
    formula: str
    notes: str

    def as_dict(self) -> dict:
        return {
            "mode": self.mode,
            "label": self.label,
            "ib_ma": self.ib_ma,
            "ic_ma": self.ic_ma,
            "ie_ma": self.ie_ma,
            "vb": self.vb,
            "ve": self.ve,
            "vc": self.vc,
            "vce": self.vce,
            "region": self.region,
            "formula": self.formula,
            "notes": self.notes,
        }


def operating_region(vce: float, ic_ma: float) -> str:
    """Classify the estimated operating region (simple textbook test)."""

    if ic_ma <= 1e-6:
        return "cutoff"
    if vce <= 0.3:
        return "saturation"
    return "active"


def _check_positive(**values: float) -> None:
    for name, value in values.items():
        if value <= 0:
            raise ValueError(f"{name} must be greater than zero")


def fixed_bias(
    vcc: float,
    rb: float,
    rc: float,
    beta: float = BETA_DEFAULT,
    vbe: float = VBE_DEFAULT,
) -> BiasResult:
    """Fixed base-current bias: VCC -> RB -> base, emitter grounded."""

    _check_positive(vcc=vcc, rb=rb, rc=rc, beta=beta)
    ib = (vcc - vbe) / rb
    ic = beta * ib
    vce = vcc - ic * rc
    ic_ma = ic * 1e3
    return BiasResult(
        mode="fixed",
        label="Fixed Bias",
        ib_ma=ib * 1e3,
        ic_ma=ic_ma,
        ie_ma=ic_ma,
        vb=vbe,
        ve=0.0,
        vc=vce,
        vce=vce,
        region=operating_region(vce, ic_ma),
        formula="IB = (VCC − VBE) / RB · IC = β·IB · VCE = VCC − IC·RC",
        notes="Emitter tied to ground; base current set only by RB.",
    )


def emitter_bias(
    vcc: float,
    rb: float,
    rc: float,
    re: float,
    beta: float = BETA_DEFAULT,
    vbe: float = VBE_DEFAULT,
) -> BiasResult:
    """Emitter-resistor bias with the base resistor returned to VCC."""

    _check_positive(vcc=vcc, rb=rb, rc=rc, re=re, beta=beta)
    ib = (vcc - vbe) / (rb + (beta + 1.0) * re)
    ic = beta * ib
    ie = (beta + 1.0) * ib
    ve = ie * re
    vb = ve + vbe
    vc = vcc - ic * rc
    vce = vc - ve
    ic_ma = ic * 1e3
    return BiasResult(
        mode="emitter",
        label="Emitter Bias",
        ib_ma=ib * 1e3,
        ic_ma=ic_ma,
        ie_ma=ie * 1e3,
        vb=vb,
        ve=ve,
        vc=vc,
        vce=vce,
        region=operating_region(vce, ic_ma),
        formula="IB = (VCC − VBE) / (RB + (β+1)RE) · VCE = VCC − IC(RC+RE)",
        notes="Negative feedback through RE stabilises the operating point.",
    )


def voltage_divider_bias(
    vcc: float,
    r1: float,
    r2: float,
    rc: float,
    re: float,
    beta: float = BETA_DEFAULT,
    vbe: float = VBE_DEFAULT,
) -> BiasResult:
    """Voltage-divider bias, the circuit used by the SPICE model."""

    _check_positive(vcc=vcc, r1=r1, r2=r2, rc=rc, re=re, beta=beta)
    vbb = vcc * r2 / (r1 + r2)
    rb = r1 * r2 / (r1 + r2)
    ib = (vbb - vbe) / (rb + (beta + 1.0) * re)
    ic = beta * ib
    ie = (beta + 1.0) * ib
    ve = ie * re
    vb = vbb - ib * rb
    vc = vcc - ic * rc
    vce = vc - ve
    ic_ma = ic * 1e3
    return BiasResult(
        mode="divider",
        label="Voltage Divider Bias",
        ib_ma=ib * 1e3,
        ic_ma=ic_ma,
        ie_ma=ie * 1e3,
        vb=vb,
        ve=ve,
        vc=vc,
        vce=vce,
        region=operating_region(vce, ic_ma),
        formula="VBB = VCC·R2/(R1+R2) · IB = (VBB − VBE)/(R1‖R2 + (β+1)RE)",
        notes="The bias network is loaded by the base current, so VB < VBB.",
    )


def calculate(mode: str, **kwargs: float) -> BiasResult:
    """Dispatch to the requested analytical bias mode."""

    mode = (mode or "").strip().lower()
    if mode == "fixed":
        return fixed_bias(**kwargs)
    if mode == "emitter":
        return emitter_bias(**kwargs)
    if mode == "divider":
        return voltage_divider_bias(**kwargs)
    raise ValueError(f"unknown bias mode: {mode!r}")
