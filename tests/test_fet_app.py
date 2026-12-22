import unittest

from app import app


class FetRouteTest(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_fet_get_shows_form(self):
        resp = self.client.get("/fet?fet_type=jfet&bias_mode=self")
        self.assertEqual(resp.status_code, 200)
        text = resp.get_data(as_text=True)
        self.assertIn("DSS", text)
        self.assertIn("VP", text)
        self.assertIn("คำนวณ", text)

    def test_fet_post_e02_self_bias_shows_qpoint_and_graph(self):
        resp = self.client.post("/fet", data={
            "fet_type": "jfet", "bias_mode": "self",
            "vdd": "15", "rd": "2", "rd_unit": "kΩ",
            "rs": "1", "rs_unit": "kΩ",
            "idss": "8", "idss_unit": "mA",
            "vp": "-4",
        })
        self.assertEqual(resp.status_code, 200)
        text = resp.get_data(as_text=True)
        self.assertIn("<svg", text)
        self.assertIn("2.00 mA", text)
        self.assertIn("Q", text)

    def test_fet_post_emostfet_fixed_e07(self):
        resp = self.client.post("/fet", data={
            "fet_type": "emostfet", "bias_mode": "fixed",
            "vdd": "15", "rd": "2", "rd_unit": "kΩ",
            "vt": "2", "vt_unit": "V",
            "k": "1", "k_unit": "mA/V²",
            "vg": "4", "vg_unit": "V",
        })
        self.assertEqual(resp.status_code, 200)
        text = resp.get_data(as_text=True)
        self.assertIn("4.00 mA", text)

    def test_fet_invalid_returns_400(self):
        resp = self.client.post("/fet", data={
            "fet_type": "jfet", "bias_mode": "self",
            "vdd": "0", "rd": "2", "rd_unit": "kΩ",
            "rs": "1", "rs_unit": "kΩ",
            "idss": "8", "idss_unit": "mA",
            "vp": "-4",
        })
        self.assertEqual(resp.status_code, 400)
        self.assertIn("VDD ต้องมากกว่า 0 V", resp.get_data(as_text=True))

    def test_fet_stylesheet_served(self):
        resp = self.client.get("/static/style.css")
        self.assertEqual(resp.status_code, 200)

    def test_fet_page_has_graph_svg(self):
        resp = self.client.post("/fet", data={
            "fet_type": "jfet", "bias_mode": "self",
            "vdd": "15", "rd": "2", "rd_unit": "kΩ",
            "rs": "1", "rs_unit": "kΩ",
            "idss": "8", "idss_unit": "mA",
            "vp": "-4",
        })
        text = resp.get_data(as_text=True)
        self.assertIn("Transfer", text)
        self.assertIn("Load Line", text)


if __name__ == "__main__":
    unittest.main()
