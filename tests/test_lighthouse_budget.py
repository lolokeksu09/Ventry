"""Regression tests for the V-01 Lighthouse budget, independent of Chrome."""
import importlib.util
import pathlib
import unittest

spec = importlib.util.spec_from_file_location("lighthouse_audit", pathlib.Path(__file__).resolve().parents[1] / "tools/lighthouse-audit.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def sample(score=.95, cls=.1, lcp=2500, route="/contact/"):
    return {"route": route, "scores": {"performance": score},
            "metrics": {"largest-contentful-paint": lcp, "cumulative-layout-shift": cls}}


class PerformanceBudgetTests(unittest.TestCase):
    def test_exact_limits_pass(self):
        self.assertEqual(audit.performance_budget([sample()] * 3)["failures"], [])

    def test_median_rejects_repeated_regression(self):
        result = audit.performance_budget([sample(.81, .39), sample(.82, .28), sample(.99, .01)])
        self.assertEqual({f["metric"] for f in result["failures"]}, {"performance", "cumulative-layout-shift"})

    def test_single_noisy_run_does_not_decide(self):
        self.assertEqual(audit.performance_budget([sample(.81, .39, 3000), sample(), sample()])["failures"], [])

    def test_missing_and_nonfinite_data_fail_closed(self):
        for bad in (None, float("nan"), -1, True):
            with self.subTest(bad=bad):
                result = audit.performance_budget([sample(cls=bad), sample(), sample()])
                self.assertEqual(result["failures"][0]["reason"], "missing_or_invalid")

    def test_reject_incomplete_or_mixed_samples(self):
        with self.assertRaises(ValueError):
            audit.performance_budget([sample()])
        with self.assertRaises(ValueError):
            audit.performance_budget([sample(), sample(), sample(route="/docs/")])

    def test_comparison_uses_three_medians_and_signed_delta(self):
        before = [sample(lcp=2400), sample(lcp=2500), sample(lcp=9000)]
        after = [sample(lcp=1900), sample(lcp=2000), sample(lcp=2100)]
        result = audit.compare_performance(before, after)
        self.assertEqual(result["metrics"]["largest-contentful-paint"],
                         {"baseline":2500, "candidate":2000, "delta":-500})
        with self.assertRaises(ValueError):
            audit.compare_performance(before, [sample(route="/docs/")] * 3)


if __name__ == "__main__":
    unittest.main()
