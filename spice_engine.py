"""ngspice adapter for the reference Common-Emitter voltage-divider circuit.

The adapter owns three responsibilities:

1. build a SPICE netlist from already-validated numeric parameters,
2. run ngspice as an external process in an isolated temporary directory,
3. parse the ASCII data that ngspice actually produced and derive the
   engineering quantities shown in the browser.

Nothing in this module invents simulation data.  If ngspice is missing, times
out, returns a non-zero status, reports an error in its log, or writes no data,
a :class:`SpiceError` is raised and the caller must show the failure.
"""

from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

MODEL_NAME = "QN3904"
MODEL_BETA = 416.4
MODEL_VBE = 0.7
MODEL_CARD = (
    ".model QN3904 NPN(IS=6.734f XTI=3 EG=1.11 VAF=74.03 BF=416.4 NE=1.259 "
    "ISE=6.734f IKF=66.78m XTB=1.5 BR=.7371 NC=2 ISC=0 IKR=0 RC=1 CJC=3.638p "
    "MJC=.3085 VJC=.75 FC=.5 CJE=4.493p MJE=.2593 VJE=.75 TR=239.5n TF=301.2p "
    "ITF=.4 VTF=4 XTF=2 RB=10)"
)
MODEL_NOTE = (
    "generic 2N3904 Gummel-Poon card supplied with this project; replace it "
    "with the instructor starter-kit model if one is provided"
)
TIMEOUT_S = 30.0
VT_27C = 0.02585  # thermal voltage at 27 °C, used only for the estimate


class SpiceError(RuntimeError):
    """A simulation step failed.  The message is safe to show to the user."""

    def __init__(self, message: str, *, stage: str = "run", log: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.stage = stage
        self.log = log


@dataclass(frozen=True)
class CircuitParams:
    """Validated circuit parameters in SI units."""

    vcc: float
    r1: float
    r2: float
    rc: float
    re: float
    rl: float
    cin_f: float
    cout_f: float
    amp_v: float
    freq_hz: float
    ac_start_hz: float
    ac_stop_hz: float
    tran_stop_s: float

    @property
    def rc_parallel_rl(self) -> float:
        return self.rc * self.rl / (self.rc + self.rl)


# --------------------------------------------------------------------------- #
# Engine discovery
# --------------------------------------------------------------------------- #

_engine_cache: dict[str, object] | None = None


def _candidate_paths() -> list[Path]:
    paths: list[Path] = []
    env = os.environ.get("NGSPICE_BIN")
    if env:
        paths.append(Path(env))
    for name in ("ngspice_con", "ngspice_con.exe", "ngspice", "ngspice.exe"):
        found = shutil.which(name)
        if found:
            paths.append(Path(found))
    local = os.environ.get("LOCALAPPDATA")
    roots = []
    if local:
        roots.append(Path(local) / "ngspice")
    roots += [Path("C:/Program Files/ngspice"), Path("C:/Program Files (x86)/ngspice")]
    for root in roots:
        if root.is_dir():
            paths.extend(sorted(root.glob("**/ngspice_con.exe")))
            paths.extend(sorted(root.glob("**/ngspice.exe")))
    return paths


def find_ngspice() -> Path | None:
    """Return a usable ngspice executable, or ``None`` if none is installed."""

    seen: set[str] = set()
    for path in _candidate_paths():
        key = str(path).lower()
        if key in seen:
            continue
        seen.add(key)
        if path.is_file():
            return path
    return None


def _read_version(exe: Path) -> str:
    try:
        proc = subprocess.run(
            [str(exe), "-v"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    text = (proc.stdout or "") + (proc.stderr or "")
    match = re.search(r"ngspice-([0-9][0-9.a-zA-Z]*)", text, re.I)
    return f"ngspice-{match.group(1)}" if match else "unknown"


def engine_info(refresh: bool = False) -> dict:
    """Describe the external engine once per process (cheap for every request)."""

    global _engine_cache
    if _engine_cache is not None and not refresh:
        return dict(_engine_cache)
    exe = find_ngspice()
    if exe is None:
        _engine_cache = {
            "available": False,
            "path": None,
            "version": "not found",
            "model": MODEL_NAME,
            "model_note": MODEL_NOTE,
        }
    else:
        _engine_cache = {
            "available": True,
            "path": str(exe),
            "version": _read_version(exe),
            "model": MODEL_NAME,
            "model_note": MODEL_NOTE,
        }
    return dict(_engine_cache)


# --------------------------------------------------------------------------- #
# Netlist construction
# --------------------------------------------------------------------------- #


def _fmt(value: float) -> str:
    """Format a number for SPICE without locale surprises or needless digits."""

    return f"{value:.10g}"


def _netlist(params: CircuitParams, control: str) -> str:
    return f"""* ENG29 2121 Lab 04 - Common-Emitter voltage-divider amplifier
* Reference circuit: NPN Q1, R1/R2 divider, RC, unbypassed RE, Cin/Cout, RL
* Generated by spice_engine.py from validated form values.
VCC vcc 0 DC {_fmt(params.vcc)}
R1 vcc vb {_fmt(params.r1)}
R2 vb 0 {_fmt(params.r2)}
RC vcc vc {_fmt(params.rc)}
RE ve 0 {_fmt(params.re)}
Q1 vc vb ve {MODEL_NAME}
CIN vin vb {_fmt(params.cin_f)}
COUT vc vout {_fmt(params.cout_f)}
RL vout 0 {_fmt(params.rl)}
VIN vin 0 DC 0 AC 1 SIN(0 {_fmt(params.amp_v)} {_fmt(params.freq_hz)})
{MODEL_CARD}
.control
{control}
.endc
.end
"""


def build_dc_netlist(params: CircuitParams) -> str:
    control = "\n".join(
        [
            "op",
            "print v(vb) v(ve) v(vc) i(vcc) @q1[ic] @q1[ib] @q1[vbe]",
        ]
    )
    return _netlist(params, control)


def build_ac_netlist(params: CircuitParams) -> str:
    control = "\n".join(
        [
            f"ac dec 30 {_fmt(params.ac_start_hz)} {_fmt(params.ac_stop_hz)}",
            "set wr_singlescale",
            "set wr_vecnames",
            "wrdata ac.dat v(vin) v(vout)",
        ]
    )
    return _netlist(params, control)


def build_tran_netlist(params: CircuitParams) -> str:
    # Resolve the time step from the requested stop time and source frequency:
    # at least ~200 samples per cycle, but never more than ~20 000 rows.
    step = min(
        params.tran_stop_s / 1200.0,
        1.0 / (params.freq_hz * 200.0),
    )
    step = max(step, params.tran_stop_s / 20000.0)
    control = "\n".join(
        [
            f"tran {_fmt(step)} {_fmt(params.tran_stop_s)}",
            "set wr_singlescale",
            "set wr_vecnames",
            "wrdata tran.dat v(vin) v(vout) v(vb)",
        ]
    )
    return _netlist(params, control)


# --------------------------------------------------------------------------- #
# External process execution
# --------------------------------------------------------------------------- #

_ERROR_LINE = re.compile(r"(?im)^\s*(error|fatal|doanalyses:.*error)")
_DATA_ROWS = re.compile(r"No\. of Data Rows\s*:\s*(\d+)")


def _run_netlist(netlist: str, data_files: list[str]) -> dict:
    exe = find_ngspice()
    if exe is None:
        raise SpiceError(
            "ไม่พบโปรแกรม ngspice ในเครื่อง (ตรวจ NGSPICE_BIN หรือ PATH)",
            stage="discover",
        )

    run_id = uuid.uuid4().hex[:10]
    started = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix=f"lab04_{run_id}_") as workdir:
        work = Path(workdir)
        circuit = work / "circuit.cir"
        circuit.write_text(netlist, encoding="ascii")
        command = [str(exe), "-b", "-o", "run.log", "circuit.cir"]
        try:
            proc = subprocess.run(
                command,
                cwd=work,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=TIMEOUT_S,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired as exc:
            raise SpiceError(
                f"ngspice ใช้เวลาเกิน {TIMEOUT_S:.0f} วินาที จึงถูกยกเลิก",
                stage="run",
            ) from exc
        except OSError as exc:
            raise SpiceError(f"เรียก ngspice ไม่สำเร็จ: {exc}", stage="run") from exc

        log_path = work / "run.log"
        log = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
        log = (log + "\n" + (proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
        elapsed_ms = (time.perf_counter() - started) * 1000.0

        if proc.returncode != 0:
            raise SpiceError(
                f"ngspice จบด้วย exit code {proc.returncode}",
                stage="run",
                log=log,
            )
        if _ERROR_LINE.search(log):
            raise SpiceError("ngspice รายงานข้อผิดพลาดระหว่างจำลอง", stage="run", log=log)
        rows_match = _DATA_ROWS.search(log)
        if rows_match and int(rows_match.group(1)) == 0:
            raise SpiceError("ngspice ไม่ได้สร้างข้อมูลผลลัพธ์", stage="parse", log=log)

        payload: dict[str, str] = {}
        for name in data_files:
            path = work / name
            if not path.exists() or path.stat().st_size == 0:
                raise SpiceError(
                    f"ไม่พบไฟล์ผลลัพธ์ {name} จาก ngspice", stage="parse", log=log
                )
            payload[name] = path.read_text(encoding="utf-8", errors="replace")

    return {
        "run_id": run_id,
        "engine": "ngspice",
        "version": engine_info()["version"],
        "model": MODEL_NAME,
        "elapsed_ms": elapsed_ms,
        "netlist": netlist,
        "log": log[-6000:],
        "files": payload,
    }


# --------------------------------------------------------------------------- #
# Parsing helpers
# --------------------------------------------------------------------------- #

_PRINT_LINE = re.compile(
    r"^\s*(v\([a-zA-Z0-9_#]+\)|i\([a-zA-Z0-9_#]+\)|@[a-zA-Z0-9_]+\[[a-zA-Z0-9_]+\])"
    r"\s*=\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*$",
    re.M,
)


def _numeric_rows(text: str, minimum_columns: int) -> list[list[float]]:
    rows: list[list[float]] = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < minimum_columns:
            continue
        try:
            values = [float(part) for part in parts[:minimum_columns]]
        except ValueError:
            continue
        rows.append(values)
    return rows


def _unwrap_degrees(phases: list[float]) -> list[float]:
    if not phases:
        return []
    out = [phases[0]]
    for phase in phases[1:]:
        previous = out[-1]
        delta = phase - previous
        while delta > 180.0:
            phase -= 360.0
            delta = phase - previous
        while delta < -180.0:
            phase += 360.0
            delta = phase - previous
        out.append(phase)
    return out


def _interpolate_log_x(xs: list[float], ys: list[float], target: float) -> float | None:
    if not xs or target <= 0:
        return None
    if target < xs[0] or target > xs[-1]:
        return None
    for index in range(1, len(xs)):
        if xs[index] >= target:
            x0, x1 = xs[index - 1], xs[index]
            if x1 <= 0 or x0 <= 0:
                return ys[index]
            ratio = (math.log10(target) - math.log10(x0)) / (
                math.log10(x1) - math.log10(x0)
            )
            return ys[index - 1] + ratio * (ys[index] - ys[index - 1])
    return ys[-1]


def _decimate(rows: list[list[float]], limit: int = 1200) -> list[list[float]]:
    if len(rows) <= limit:
        return rows
    stride = math.ceil(len(rows) / limit)
    sampled = rows[::stride]
    if sampled[-1] != rows[-1]:
        sampled.append(rows[-1])
    return sampled


def _find_corner(freqs: list[float], gains: list[float], level: float, rising: bool) -> float | None:
    """Find a -3 dB crossing and interpolate it in log-frequency space."""

    for index in range(1, len(freqs)):
        low, high = gains[index - 1], gains[index]
        if rising:
            crossed = low < level <= high
        else:
            crossed = low >= level > high
        if not crossed:
            continue
        if high == low:
            return freqs[index]
        ratio = (level - low) / (high - low)
        log_f = math.log10(freqs[index - 1]) + ratio * (
            math.log10(freqs[index]) - math.log10(freqs[index - 1])
        )
        return 10.0 ** log_f
    return None


# --------------------------------------------------------------------------- #
# Analyses
# --------------------------------------------------------------------------- #


def run_dc(params: CircuitParams) -> dict:
    """Run the DC operating point (.op) and return node/source quantities."""

    netlist = build_dc_netlist(params)
    run = _run_netlist(netlist, [])
    log = run["log"]
    raw = {key.lower(): float(value) for key, value in _PRINT_LINE.findall(log)}
    required = ["v(vb)", "v(ve)", "v(vc)", "i(vcc)", "@q1[ic]", "@q1[ib]", "@q1[vbe]"]
    missing = [key for key in required if key not in raw]
    if missing:
        raise SpiceError(
            "อ่านค่า DC operating point จาก ngspice ไม่ครบ: " + ", ".join(missing),
            stage="parse",
            log=log,
        )

    vb, ve, vc = raw["v(vb)"], raw["v(ve)"], raw["v(vc)"]
    ic = raw["@q1[ic]"]
    ib = raw["@q1[ib]"]
    vbe = raw["@q1[vbe]"]
    vce = vc - ve
    isupply = -raw["i(vcc)"]
    region = "active" if 0.3 < vce < params.vcc else ("saturation" if vce <= 0.3 else "cutoff")

    return {
        "mode": "dc",
        **run,
        "node": {"vb": vb, "ve": ve, "vc": vc, "vcc": params.vcc},
        "op": {
            "ic_ma": ic * 1e3,
            "ib_ua": ib * 1e6,
            "ie_ma": (ic + ib) * 1e3,
            "vbe": vbe,
            "vce": vce,
            "isupply_ma": isupply * 1e3,
            "pdiss_mw": vce * ic * 1e3,
            "region": region,
        },
    }


def run_ac(params: CircuitParams) -> dict:
    """Run the small-signal AC sweep and return Bode data in dB and degrees."""

    netlist = build_ac_netlist(params)
    run = _run_netlist(netlist, ["ac.dat"])
    rows = _numeric_rows(run["files"]["ac.dat"], 5)
    if len(rows) < 3:
        raise SpiceError("ข้อมูล AC จาก ngspice มีน้อยเกินไป", stage="parse", log=run["log"])

    freqs: list[float] = []
    gains_db: list[float] = []
    phases: list[float] = []
    for freq, vin_re, vin_im, vout_re, vout_im in rows:
        if freq <= 0:
            continue
        vin_mag = math.hypot(vin_re, vin_im)
        vout_mag = math.hypot(vout_re, vout_im)
        if vin_mag <= 0:
            continue
        freqs.append(freq)
        gains_db.append(20.0 * math.log10(max(vout_mag / vin_mag, 1e-12)))
        phases.append(math.degrees(math.atan2(vout_im, vout_re) - math.atan2(vin_im, vin_re)))

    if len(freqs) < 3:
        raise SpiceError("แปลงข้อมูล AC ไม่สำเร็จ", stage="parse", log=run["log"])

    phases = _unwrap_degrees(phases)
    peak_db = max(gains_db)
    peak_index = gains_db.index(peak_db)
    level = peak_db - 3.0
    f_low = _find_corner(freqs[: peak_index + 1], gains_db[: peak_index + 1], level, rising=True)
    f_high = _find_corner(freqs[peak_index:], gains_db[peak_index:], level, rising=False)

    gain_1k = _interpolate_log_x(freqs, gains_db, 1000.0)
    phase_1k = _interpolate_log_x(freqs, phases, 1000.0)

    # Independent small-signal estimate from the DC operating point:
    # |Av| = (RC || RL) / (re + RE), re = VT / IC.
    estimate = None
    try:
        dc = run_dc(params)
        ic = dc["op"]["ic_ma"] * 1e-3
        if ic > 0:
            re_small = VT_27C / ic
            estimate = {
                "re_ohm": re_small,
                "gain_v": params.rc_parallel_rl / (re_small + params.re),
                "gain_db": 20.0 * math.log10(params.rc_parallel_rl / (re_small + params.re)),
                "ic_ma": ic * 1e3,
            }
    except SpiceError:
        estimate = None

    display_rows = _decimate(
        [[f, g, p] for f, g, p in zip(freqs, gains_db, phases)], limit=400
    )

    return {
        "mode": "ac",
        **run,
        "freq_hz": [row[0] for row in display_rows],
        "gain_db": [row[1] for row in display_rows],
        "phase_deg": [row[2] for row in display_rows],
        "metrics": {
            "peak_gain_db": peak_db,
            "peak_gain_v": 10.0 ** (peak_db / 20.0),
            "peak_freq_hz": freqs[peak_index],
            "gain_db_at_1k": gain_1k,
            "gain_v_at_1k": 10.0 ** (gain_1k / 20.0) if gain_1k is not None else None,
            "phase_deg_at_1k": phase_1k,
            "f_low_hz": f_low,
            "f_high_hz": f_high,
            "sweep": [params.ac_start_hz, params.ac_stop_hz],
        },
        "estimate": estimate,
    }


def run_tran(params: CircuitParams) -> dict:
    """Run the transient analysis and return input/output waveforms."""

    netlist = build_tran_netlist(params)
    run = _run_netlist(netlist, ["tran.dat"])
    rows = _numeric_rows(run["files"]["tran.dat"], 4)
    if len(rows) < 10:
        raise SpiceError("ข้อมูล Transient จาก ngspice มีน้อยเกินไป", stage="parse", log=run["log"])

    # Ignore the start-up interval when measuring amplitude.
    start_index = int(len(rows) * 0.4)
    steady = rows[start_index:] or rows
    vin_peak = max(abs(row[1]) for row in steady)
    vout_peak = max(abs(row[2]) for row in steady)
    vin_mean = sum(row[1] for row in steady) / len(steady)
    vout_mean = sum(row[2] for row in steady) / len(steady)

    # Sign of the covariance tells us whether the output is inverted.
    covariance = sum((row[1] - vin_mean) * (row[2] - vout_mean) for row in steady)
    inverted = covariance < 0
    gain = vout_peak / vin_peak if vin_peak > 0 else None

    display_rows = _decimate(rows, limit=1400)
    return {
        "mode": "tran",
        **run,
        "t_ms": [row[0] * 1e3 for row in display_rows],
        "vin_mv": [row[1] * 1e3 for row in display_rows],
        "vout_mv": [row[2] * 1e3 for row in display_rows],
        # AC component of the output, used only for the overlay chart so that
        # the DC collector level does not flatten the input waveform.
        "vout_ac_mv": [(row[2] - vout_mean) * 1e3 for row in display_rows],
        "vb_v": [row[3] for row in display_rows],
        "metrics": {
            "vin_peak_mv": vin_peak * 1e3,
            "vout_peak_mv": vout_peak * 1e3,
            "vin_mean_mv": vin_mean * 1e3,
            "vout_mean_v": vout_mean,
            "gain": gain,
            "inverted": inverted,
            "stop_ms": params.tran_stop_s * 1e3,
            "freq_hz": params.freq_hz,
            "rows": len(rows),
        },
    }


def run(mode: str, params: CircuitParams) -> dict:
    """Dispatch an analysis mode.  Unknown modes are rejected, never guessed."""

    if mode == "dc":
        return run_dc(params)
    if mode == "ac":
        return run_ac(params)
    if mode == "tran":
        return run_tran(params)
    raise SpiceError(f"ไม่รู้จักโหมดวิเคราะห์: {mode!r}", stage="validate")
