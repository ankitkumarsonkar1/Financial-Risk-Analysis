"""Run with:  python -m unittest"""
import unittest
import advanced, risk

PRICES = advanced.market("SAMPLE", "2y")["prices"]

class RiskTests(unittest.TestCase):
    def test_var_is_not_above_expected_shortfall(self):
        m, _ = risk.analyze(PRICES, 1_000_000, .95)
        self.assertLessEqual(m["Historical VaR (1 day)"], m["Expected Shortfall"])

    def test_kupiec(self):
        self.assertAlmostEqual(advanced.kupiec(5, 100, .05), 1.0)
        self.assertLess(advanced.kupiec(20, 100, .05), .05)

    def test_basel_zone(self):
        self.assertEqual(advanced.zone(3, 250, .01), "Green")
        self.assertEqual(advanced.zone(7, 250, .01), "Yellow")
        self.assertEqual(advanced.zone(12, 250, .01), "Red")

    def test_backtest_uses_only_past_data(self):
        a = advanced.backtest(PRICES, .95, 100)
        b = advanced.backtest(PRICES[:-20], .95, 100)
        self.assertEqual(a["methods"][0]["var"][:len(b["returns"])], b["methods"][0]["var"])

    def test_optimizer_weights_add_to_100(self):
        out = advanced.optimize({"a": PRICES[:200], "b": PRICES[200:400]})
        for p in out["portfolios"]:
            self.assertAlmostEqual(sum(p["weights"]), 100, delta=.3)

    def test_more_debt_means_more_risk(self):
        base = [15, 0, 40, 5, 600000, 100000, 36]
        worse = [35, 2, 90, 0, 600000, 300000, 60]
        self.assertLess(risk.credit(base)["probability"], risk.credit(worse)["probability"])

    def test_yahoo_parser(self):
        data = {"chart": {"result": [{"meta": {"currency": "INR"}, "timestamp": [0, 86400, 172800],
                "indicators": {"quote": [{"close": [1, None, 3]}]}}]}}
        self.assertEqual(advanced.parse_yahoo(data)["prices"], [1, 3])

if __name__ == "__main__":
    unittest.main()
