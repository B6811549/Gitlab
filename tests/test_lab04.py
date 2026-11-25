"""Checks for the Lab 04 simulator.

Run with:  python -m unittest discover -s tests -v

The SPICE tests are skipped automatically when ngspice is not installed, so the
analytical and validation checks still run on a machine without the engine.
"""

from __future__ import annotations

import unittest

import dc_bias
import spice_engine
from app import app


def sample_params(**overrides) -> spice_engine.CircuitParams:
    values = dict(
        vcc=12.0,
        r1=100e3,
        r2=22e3,
        rc=2.2e3,
        re=1e3,
        rl=10e3,
        cin_f=10e-6,
        cout_f=10e-6,
        amp_v=0.010,
        freq_hz=1000.0,
        ac_start_hz=0.1,
        ac_stop_hz=1e9,
        tran_stop_s=5e-3,
    )
    values.update(overrides)
    return spice_engine.CircuitParams(**values)


class AnalyticalBiasTests(unittest.TestCase):
    def test_divider_bias_reference_values(self):
        result = dc_bias.voltage_divider_bias(
            vcc=12, r1=100e3, r2=22e3, rc=2.2e3, re=1e3, beta=100, vbe=0.7
        )
        self.assertAlmostEqual(result.vb, 1.942, places=3)
        self.assertAlmostEqual(result.ic_ma, 1.230, places=3)
        self.assertAlmostEqual(result.vce, 8.052, places=3)
        self.assertEqual(result.region, "active")

    def test_fixed_bias_reference_values(self):
        result = dc_bias.fixed_bias(vcc=12, rb=240e3, rc=2.2e3, beta=100, vbe=0.7)
        self.assertAlmostEqual(result.ib_ma, 0.047083, places=5)
        self.assertAlmostEqual(result.ic_ma, 4.7083, places=3)
        self.assertAlmostEqual(result.vce, 1.6417, places=3)

    def test_emitter_bias_is_lower_than_fixed_bias(self):
        fixed = dc_bias.fixed_bias(vcc=12, rb=240e3, rc=2.2e3, beta=100, vbe=0.7)
        emitter = dc_bias.emitter_bias(
            vcc=12, rb=240e3, rc=2.2e3, re=1e3, beta=100, vbe=0.7
        )
        self.assertLess(emitter.ic_ma, fixed.ic_ma)
        self.assertGreater(emitter.ve, 0.0)

    def test_zero_resistance_is_rejected(self):
        with self.assertRaises(ValueError):
            dc_bias.voltage_divider_bias(
                vcc=12, r1=100e3, r2=22e3, rc=2.2e3, re=0, beta=100
            )


class NetlistTests(unittest.TestCase):
    def test_dc_netlist_contains_reference_circuit(self):
        netlist = spice_engine.build_dc_netlist(sample_params())
        for fragment in (
            "R1 vcc vb 100000",
            "R2 vb 0 22000",
            "RC vcc vc 2200",
            "RE ve 0 1000",
            "Q1 vc vb ve QN3904",
            "CIN vin vb 1e-05",
            "COUT vc vout 1e-05",
            "RL vout 0 10000",
            "VIN vin 0 DC 0 AC 1 SIN(0 0.01 1000)",
        ):
            self.assertIn(fragment, netlist)
        self.assertIn("print v(vb) v(ve) v(vc)", netlist)

    def test_ac_and_transient_netlists_use_their_own_analysis(self):
        ac = spice_engine.build_ac_netlist(sample_params())
        tran = spice_engine.build_tran_netlist(sample_params())
        self.assertIn("ac dec 30 0.1 1000000000", ac)
        self.assertIn("wrdata ac.dat", ac)
        self.assertIn("tran ", tran)
        self.assertIn("wrdata tran.dat", tran)
        self.assertNotIn("ac dec", tran)


class FormValidationTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.base = {
            "mode": "dc",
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

    def test_zero_re_is_reported_not_simulated(self):
        data = dict(self.base, re="0")
        response = self.client.post("/", data=data)
        text = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("status-pill error", text)
        self.assertIn("RE", text)
        self.assertIn("ต้องอยู่ระหว่าง", text)

    def test_non_numeric_input_is_reported(self):
        response = self.client.post("/", data=dict(self.base, rc="abc"))
        text = response.get_data(as_text=True)
        self.assertIn("ต้องเป็นตัวเลข", text)

    def test_stop_must_exceed_start(self):
        response = self.client.post(
            "/", data=dict(self.base, ac_start_hz="1000", ac_stop_hz="100")
        )
        self.assertIn("ต้องมากกว่า AC start", response.get_data(as_text=True))

    def test_bias_page_renders(self):
        response = self.client.get("/bias")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Bias Calculator", response.get_data(as_text=True))

    def test_bias_page_computes_divider(self):
        response = self.client.post(
            "/bias",
            data={
                "bias_mode": "divider",
                "vcc": "12",
                "r1": "100",
                "r2": "22",
                "rc": "2.2",
                "re": "1",
                "beta": "100",
                "vbe": "0.7",
            },
        )
        text = response.get_data(as_text=True)
        self.assertIn("Success", text)
        self.assertIn("8.052", text)


@unittest.skipUnless(spice_engine.find_ngspice(), "ngspice is not installed")
class SpiceIntegrationTests(unittest.TestCase):
    def test_dc_operating_point(self):
        result = spice_engine.run_dc(sample_params())
        self.assertGreater(result["op"]["ic_ma"], 1.0)
        self.assertLess(result["op"]["ic_ma"], 1.6)
        self.assertGreater(result["op"]["vce"], 6.5)
        self.assertLess(result["op"]["vce"], 8.5)
        self.assertEqual(result["op"]["region"], "active")
        self.assertIn("v(vb)", result["log"])

    def test_ac_sweep_has_real_points_and_gain(self):
        result = spice_engine.run_ac(sample_params())
        self.assertGreater(len(result["freq_hz"]), 50)
        self.assertGreater(result["metrics"]["peak_gain_db"], 0.0)
        self.assertLess(result["metrics"]["peak_gain_db"], 12.0)
        self.assertAlmostEqual(
            result["metrics"]["peak_gain_v"],
            result["estimate"]["gain_v"],
            delta=0.4,
        )

    def test_transient_is_inverted_and_tracks_amplitude(self):
        result = spice_engine.run_tran(sample_params())
        self.assertGreater(result["metrics"]["vin_peak_mv"], 9.5)
        self.assertLess(result["metrics"]["vin_peak_mv"], 10.5)
        self.assertAlmostEqual(
            result["metrics"]["vout_peak_mv"] / result["metrics"]["vin_peak_mv"],
            result["metrics"]["gain"],
            places=6,
        )
        self.assertTrue(result["metrics"]["inverted"])

    def test_transient_scales_with_source_amplitude(self):
        small = spice_engine.run_tran(sample_params(amp_v=0.005))
        large = spice_engine.run_tran(sample_params(amp_v=0.020))
        ratio = large["metrics"]["vout_peak_mv"] / small["metrics"]["vout_peak_mv"]
        self.assertAlmostEqual(ratio, 4.0, delta=0.15)


if __name__ == "__main__":
    unittest.main()
