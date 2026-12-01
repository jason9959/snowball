"""Deterministic market data used only by local browser smoke tests."""

from __future__ import annotations

import hashlib
import math

import pandas as pd

from snowball.data.prices import PriceBundle


def fixture_prices(tickers: list[str], start, end) -> pd.DataFrame:
    index = pd.bdate_range(pd.Timestamp(start), pd.Timestamp(end))
    if len(index) < 2:
        index = pd.bdate_range(pd.Timestamp(start), periods=2)
    output: dict[str, list[float]] = {}
    for ticker in tickers:
        digest = hashlib.sha256(str(ticker).encode("utf-8")).digest()
        phase = int.from_bytes(digest[:2], "big") / 65535 * math.pi
        slope = 0.00012 + digest[2] / 255 * 0.00025
        values = []
        for position in range(len(index)):
            cycle = math.sin(position / 37 + phase) * 0.08
            drawdown = -0.22 * math.exp(-((position - len(index) * .62) / 45) ** 2)
            values.append(100 * math.exp(slope * position + cycle + drawdown))
        output[str(ticker).upper()] = values
    return pd.DataFrame(output, index=index)


def fixture_backtest_result() -> tuple[dict, PriceBundle]:
    """Small complete Snowball result used to verify every result tab."""
    prices = fixture_prices(["SPY", "QQQ"], "2023-01-02", "2024-12-31")
    nav = (prices["SPY"] / prices["SPY"].iloc[0] * 10_000).rename("포트폴리오")
    drawdown = (nav / nav.cummax() - 1.0).rename("포트폴리오")
    history = pd.DataFrame({
        "적용일": [str(nav.index[0].date()), str(nav.index[-1].date())],
        "판단 기준일": [str(nav.index[0].date()), str(nav.index[-2].date())],
        "선택된 종목": ["SPY 100.0%", "QQQ 100.0%"],
        "턴오버": [1.0, 1.0],
        "거래비용": [0.0, 0.0],
        "평가금액": [float(nav.iloc[0]), float(nav.iloc[-1])],
    })
    result = {
        "preset_name": "브라우저 검사 프리셋",
        "common_start": nav.index[0],
        "common_end": nav.index[-1],
        "annual_turnover": 1.0,
        "metrics": {
            "total_return": float(nav.iloc[-1] / nav.iloc[0] - 1.0),
            "cagr": 0.08,
            "annual_volatility": 0.12,
            "max_drawdown": float(drawdown.min()),
            "annual_return_std": 0.10,
            "worst_year": -0.05,
        },
        "nav": nav,
        "drawdown": drawdown,
        "history": history,
        "candidate_snapshots": {},
        "canary_audits": {},
        "market_audits": {},
        "data_snapshot": {"price_source": "browser-fixture"},
        "engine_config": {"fixture": True},
        "benchmark_ticker": "QQQ",
    }
    bundle = PriceBundle(prices, prices.copy(), source="browser-fixture")
    return result, bundle
