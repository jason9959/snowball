import datetime as dt
import os
import sys
import types
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

if "yfinance" not in sys.modules:
    try:
        __import__("yfinance")
    except ModuleNotFoundError:
        sys.modules["yfinance"] = types.SimpleNamespace(download=None)

if "nicegui" not in sys.modules:
    try:
        __import__("nicegui")
    except ModuleNotFoundError:
        sys.modules["nicegui"] = types.SimpleNamespace(ui=types.SimpleNamespace())

from common.functions.analytics import allocation_sweep, comparison, monte_carlo, periodic, prices, static_portfolio
from common.functions.analysis_results import _drawdowns, _line_chart
from common.functions.metric_help import metric_help


class FunctionsAnalyticsTests(unittest.TestCase):
    def setUp(self):
        index = pd.bdate_range("2020-01-02", "2024-12-31")
        self.frame = pd.DataFrame(
            {
                "SPY": 100 * np.exp(np.arange(len(index)) * 0.0003),
                "IEF": 100 * np.exp(np.arange(len(index)) * 0.00008),
                "GLD": 100 * np.exp(np.arange(len(index)) * 0.00015),
            },
            index=index,
        )
        self.start = dt.date(2020, 1, 2)
        self.end = dt.date(2024, 12, 31)

    def _prices(self, tickers, start, end, field="Close"):
        return self.frame[list(tickers)].copy()

    def test_comparison_and_periodic_keep_original_layout_data(self):
        with patch("common.functions.analytics.prices", side_effect=self._prices):
            compared = comparison(["SPY", "IEF"], self.start, self.end)
            periodic_result = periodic("SPY", self.start, self.end, "반기")
        self.assertEqual(list(compared.table["종목"]), ["SPY", "IEF"])
        self.assertEqual(compared.metrics["비교 종목"], "2개")
        self.assertIn("실제 분석기간", compared.metrics)
        self.assertIn("일평균 수익률(%)", compared.table)
        self.assertIn("일 수익률 분산(%²)", compared.table)
        self.assertIn("일 수익률 표준편차(%)", compared.table)
        self.assertIn("MDD 회복기간(일)", compared.table)
        self.assertIn("샤프지수", compared.table)
        self.assertIn("SPY · 시작값 100", periodic_result.series)
        self.assertFalse(periodic_result.table.empty)
        self.assertIn("주기 평균 수익률", periodic_result.metrics)
        self.assertIn("주기 수익률 분산(%²)", periodic_result.metrics)
        self.assertIn("주기 수익률 표준편차", periodic_result.metrics)
        self.assertIn("상승 확률", periodic_result.metrics)

    def test_comparison_rejects_partially_missing_tickers(self):
        with patch(
            "common.functions.analytics.prices",
            return_value=self.frame[["SPY"]].copy(),
        ):
            with self.assertRaisesRegex(ValueError, "IEF"):
                comparison(["SPY", "IEF"], self.start, self.end)

    def test_metric_help_is_limited_to_non_obvious_metrics(self):
        self.assertIsNone(metric_help("종목"))
        self.assertIsNone(metric_help("평균"))
        self.assertIn("하락 변동성", metric_help("소르티노지수"))
        self.assertIn("제곱 단위", metric_help("주기 수익률 분산(%²)"))
        self.assertIn("연간 기준", metric_help("연환산 변동성"))
        self.assertIn("고점", metric_help("MDD 회복기간"))

    def test_browser_smoke_fixture_is_deterministic_and_contains_a_drawdown(self):
        with patch.dict(os.environ, {"SNOWBALL_SMOKE_FIXTURES": "1"}):
            first = prices(["SPY", "QQQ"], self.start, self.end)
            second = prices(["SPY", "QQQ"], self.start, self.end)
        pd.testing.assert_frame_equal(first, second)
        self.assertEqual(list(first.columns), ["SPY", "QQQ"])
        self.assertLess(float((first["SPY"] / first["SPY"].cummax() - 1).min()), -.05)

    def test_long_price_and_drawdown_charts_keep_visible_connected_lines(self):
        dates = pd.bdate_range("2020-01-02", periods=1300)
        price = pd.Series(np.linspace(100, 160, len(dates)), index=dates)
        price.iloc[700:760] = np.linspace(135, 105, 60)

        price_options = _line_chart({"SPY": price}, baseline=100)
        self.assertLessEqual(len(price_options["xAxis"]["data"]), 1000)
        self.assertEqual(
            len(price_options["series"][0]["data"]),
            len(price_options["xAxis"]["data"]),
        )
        self.assertTrue(price_options["series"][0]["connectNulls"])
        self.assertGreater(sum(value is not None for value in price_options["series"][0]["data"]), 900)

        drawdowns = _drawdowns({"SPY": price})
        mdd_options = _line_chart(drawdowns, percent_axis=True)
        self.assertTrue(mdd_options["series"])
        self.assertLess(min(mdd_options["series"][0]["data"]), 0)
        self.assertTrue(mdd_options["series"][0]["connectNulls"])

    def test_static_portfolio_supports_contributions(self):
        with patch("common.functions.analytics.prices", side_effect=self._prices):
            result = static_portfolio(
                ["SPY", "IEF"], [60, 40], self.start, self.end, 10_000,
                "매월", contribution=100, contribution_frequency="매월",
            )
        self.assertIn("누적 투입금", result.series)
        self.assertGreater(result.series["누적 투입금"].iloc[-1], 10_000)

    def test_static_portfolio_adds_selected_benchmark_and_drawdown(self):
        with patch("common.functions.analytics.prices", side_effect=self._prices):
            result = static_portfolio(
                ["IEF", "GLD"], [60, 40], self.start, self.end, 10_000,
                "매월", contribution=100, contribution_frequency="매월",
                benchmark_ticker="SPY", benchmark_label="S&P 500",
            )
        self.assertIn("벤치마크 · S&P 500", result.series)
        self.assertIn("S&P 500 낙폭", result.series)
        self.assertEqual(result.metrics["벤치마크"], "S&P 500")
        self.assertIn("벤치마크 MDD", result.metrics)
        self.assertEqual(
            result.series["벤치마크 · S&P 500"].index.tolist(),
            result.series["포트폴리오"].index.tolist(),
        )

    def test_fixed_allocation_and_monte_carlo_options(self):
        with patch("common.functions.analytics.prices", side_effect=self._prices):
            sweep = allocation_sweep(
                ["SPY", "IEF", "GLD"], self.start, self.end, 5,
                fixed_index=0, fixed_ratio=40,
            )
            simulated = monte_carlo(
                "SPY", self.start, self.end, 2, 100, 10_000, "bootstrap", 100,
            )
        self.assertTrue((sweep.table["SPY 비율"] == 40).all())
        self.assertEqual(len(sweep.table), 13)
        self.assertIn("총 예정 투입금", simulated.metrics)


if __name__ == "__main__":
    unittest.main()
