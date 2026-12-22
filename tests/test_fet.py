import math
import unittest

from fet import (
    BiasResult,
    QPoint,
    analyze_divider_bias,
    analyze_emostfet_feedback_bias,
    analyze_fixed_bias,
    analyze_self_bias,
    as_dict,
    classify_region,
    validate_fet_inputs,
)


def raw(**overrides):
    values = {"vdd": "15", "rd": "2000", "rs": "1000", "idss": "0.008", "vp": "-4"}
    values.update(overrides)
    return values


class ValidateFetInputsTest(unittest.TestCase):
    def test_accepts_valid_input(self):
        values, errors = validate_fet_inputs(
            raw(), ("vdd", "rd", "rs", "idss", "vp")
        )
        self.assertEqual(errors, {})
        self.assertAlmostEqual(values["vdd"], 15.0)
        self.assertAlmostEqual(values["idss"], 8e-3)

    def test_missing_or_non_numeric_field(self):
        for bad in ("", "abc", "inf", "nan"):
            _, errors = validate_fet_inputs(raw(vdd=bad))
            self.assertIn("vdd", errors)

    def test_vdd_must_be_positive(self):
        _, errors = validate_fet_inputs(raw(vdd="0"))
        self.assertEqual(errors["vdd"], "VDD ต้องมากกว่า 0 V")

    def test_resistors_must_be_positive(self):
        for field in ("rd", "rs"):
            _, errors = validate_fet_inputs(raw(**{field: "0"}))
            self.assertIn("ต้องมากกว่า 0", errors[field])

    def test_idss_must_be_positive(self):
        _, errors = validate_fet_inputs(raw(idss="0"))
        self.assertIn("ต้องมากกว่า 0", errors["idss"])


class FixedBiasTest(unittest.TestCase):
    def test_jfet_fixed_bias_e01(self):
        r = analyze_fixed_bias(
            fet_type="jfet", vdd=15, rd=2000, rs=0, idss=8e-3, vp=-4, vg=-2
        )
        self.assertEqual(r.region, "active")
        self.assertAlmostEqual(r.point.idq_a, 2e-3)
        self.assertAlmostEqual(r.point.vgsq_v, -2.0)
        self.assertAlmostEqual(r.point.vdsq_v, 11.0)

    def test_dmosfet_fixed_bias_positive_vgs_e04(self):
        r = analyze_fixed_bias(
            fet_type="dmosfet", vdd=15, rd=500, rs=0, idss=8e-3, vp=-4, vg=1
        )
        self.assertEqual(r.region, "active")
        self.assertAlmostEqual(r.point.idq_a, 12.5e-3)
        self.assertAlmostEqual(r.point.vgsq_v, 1.0)

    def test_emostfet_fixed_bias_e07(self):
        r = analyze_fixed_bias(
            fet_type="emostfet", vdd=15, rd=2000, rs=0, vt=2, k=1e-3, vg=4
        )
        self.assertEqual(r.region, "active")
        self.assertAlmostEqual(r.point.idq_a, 4e-3)
        self.assertAlmostEqual(r.point.vgsq_v, 4.0)
        self.assertAlmostEqual(r.point.vdsq_v, 7.0)

    def test_emostfet_cutoff_below_threshold(self):
        r = analyze_fixed_bias(
            fet_type="emostfet", vdd=15, rd=2000, rs=0, vt=2, k=1e-3, vg=1.5
        )
        self.assertEqual(r.region, "cutoff")
        self.assertEqual(r.point.idq_a, 0.0)


class SelfBiasTest(unittest.TestCase):
    def test_jfet_self_bias_e02(self):
        r = analyze_self_bias(
            fet_type="jfet", vdd=15, rd=2000, rs=1000, idss=8e-3, vp=-4
        )
        self.assertEqual(r.region, "active")
        self.assertAlmostEqual(r.point.idq_a, 2e-3, places=6)
        self.assertAlmostEqual(r.point.vgsq_v, -2.0, places=6)
        self.assertAlmostEqual(r.point.vdsq_v, 9.0, places=6)


class DividerBiasTest(unittest.TestCase):
    def test_jfet_divider_bias_e03(self):
        r = analyze_divider_bias(
            fet_type="jfet",
            vdd=15,
            rd=1000,
            rs=1000,
            idss=8e-3,
            vp=-4,
            r1=400e3,
            r2=100e3,
        )
        self.assertEqual(r.region, "active")
        self.assertAlmostEqual(r.point.idq_a, 4.1270e-3, places=5)
        self.assertAlmostEqual(r.point.vgsq_v, -1.1270, places=4)
        self.assertAlmostEqual(r.point.vg_v, 3.0)


class FeedbackBiasTest(unittest.TestCase):
    def test_emostfet_feedback_bias_e09(self):
        r = analyze_emostfet_feedback_bias(
            vdd=12, rd=2000, rs=0, vt=2, k=1e-3
        )
        self.assertEqual(r.region, "active")
        self.assertAlmostEqual(r.point.idq_a, 4e-3, places=6)
        self.assertAlmostEqual(r.point.vgsq_v, 4.0, places=6)


class ResultContractTest(unittest.TestCase):
    def test_as_dict_contract(self):
        pt = QPoint(idq_a=2e-3, vgsq_v=-2.0, vdsq_v=9.0, vg_v=0.0, vs_v=2.0, vd_v=9.0)
        r = BiasResult(
            point=pt, region="active", warnings=(), equation_used="Shockley"
        )
        d = as_dict(r, "jfet", "self")
        self.assertEqual(d["idq_ma"], 2.0)
        self.assertEqual(d["vgsq_v"], -2.0)
        self.assertEqual(d["region"], "active")
        self.assertEqual(d["equation_used"], "Shockley")


class RegionTest(unittest.TestCase):
    def test_classify_region(self):
        self.assertEqual(classify_region(1e-3, 5.0, 2.0), "active")
        self.assertEqual(classify_region(1e-3, 1.0, 2.0), "triode")
        self.assertEqual(classify_region(0.0, 12.0, 2.0), "cutoff")


class ReferenceCasesTest(unittest.TestCase):
    def test_ee01_jfet_fixed(self):
        r = analyze_fixed_bias(
            fet_type="jfet", vdd=15, rd=2000, rs=0, idss=8e-3, vp=-4, vg=-2
        )
        self.assertEqual(r.region, "active")
        self.assertAlmostEqual(r.point.idq_a, 2e-3)
        self.assertAlmostEqual(r.point.vgsq_v, -2.0)
        self.assertAlmostEqual(r.point.vdsq_v, 11.0)

    def test_ee04_dmosfet_fixed_positive_vgs(self):
        r = analyze_fixed_bias(
            fet_type="dmosfet", vdd=15, rd=500, rs=0, idss=8e-3, vp=-4, vg=1
        )
        self.assertEqual(r.region, "active")
        self.assertAlmostEqual(r.point.idq_a, 12.5e-3)
        self.assertAlmostEqual(r.point.vgsq_v, 1.0)
        self.assertAlmostEqual(r.point.vdsq_v, 8.75)

    def test_ee05_dmosfet_self(self):
        r = analyze_self_bias(
            fet_type="dmosfet", vdd=15, rd=1000, rs=1000, idss=8e-3, vp=-4
        )
        self.assertEqual(r.region, "active")
        self.assertAlmostEqual(r.point.idq_a, 2e-3)
        self.assertAlmostEqual(r.point.vdsq_v, 11.0)

    def test_ee06_dmosfet_divider(self):
        r = analyze_divider_bias(
            fet_type="dmosfet",
            vdd=15, rd=500, rs=200, idss=8e-3, vp=-4, r1=400e3, r2=100e3,
        )
        self.assertEqual(r.region, "active")
        self.assertAlmostEqual(r.point.idq_a, 11.266e-3, places=4)
        self.assertAlmostEqual(r.point.vgsq_v, 0.7468, places=4)
        self.assertAlmostEqual(r.point.vdsq_v, 7.1138, places=4)

    def test_ee08_emostfet_divider(self):
        from fet import analyze_emostfet_divider_bias
        r = analyze_emostfet_divider_bias(
            vdd=15, rd=2000, rs=500, vt=2, k=0.5e-3, r1=200e3, r2=100e3,
        )
        self.assertEqual(r.region, "active")
        self.assertAlmostEqual(r.point.idq_a, 2e-3)
        self.assertAlmostEqual(r.point.vgsq_v, 4.0)
        self.assertAlmostEqual(r.point.vdsq_v, 10.0)


if __name__ == "__main__":
    unittest.main()


if __name__ == "__main__":
    unittest.main()
