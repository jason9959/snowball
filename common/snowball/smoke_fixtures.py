"""Deterministic market data used only by local browser smoke tests."""

from __future__ import annotations

import hashlib
import math

import pandas as pd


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
