"""Execution service for Snowball 01."""

from __future__ import annotations

import datetime as dt
import hashlib

import pandas as pd

from common.snowball.backtest_cache import cached_download_yahoo_prices, cached_result
from snowball.builtin_library import run_user_backtest
from snowball.domestic import domestic_symbols
from snowball.user_presets import UserPreset, export_user_presets


def prepare_individual_prices(
    record: UserPreset, start_date: dt.date, end_date: dt.date,
) -> None:
    """Populate only the Snowball backtest price cache."""
    warmup = pd.Timestamp(start_date) - pd.DateOffset(months=18)
    symbols = tuple(dict.fromkeys(record.strategy.symbols + ("QQQ",)))
    cached_download_yahoo_prices(symbols, warmup, pd.Timestamp(end_date))
    if record.domestic_execution:
        execution_us = tuple(dict.fromkeys(
            record.strategy.attack_tickers + record.strategy.defense_tickers
            + ((record.strategy.cash_replacement_ticker,) if record.strategy.cash_replacement_ticker else ())
            + ("QQQ",)
        ))
        cached_download_yahoo_prices(
            domestic_symbols(execution_us), warmup, pd.Timestamp(end_date),
        )


def run_individual_backtest(
    record: UserPreset,
    start_date: dt.date,
    end_date: dt.date,
    *,
    initial_investment: float,
    transaction_cost_rate: float,
    market_data_mode: str,
) -> tuple[dict, object, bool]:
    fingerprint = hashlib.sha256(export_user_presets([record])).hexdigest()
    key = (
        "snowball01", fingerprint, start_date.isoformat(), end_date.isoformat(),
        float(initial_investment), float(transaction_cost_rate), market_data_mode,
    )

    def calculate():
        return run_user_backtest(
            record, start_date, end_date,
            initial_investment=initial_investment,
            transaction_cost_rate=transaction_cost_rate,
            market_data_mode=market_data_mode,
            price_loader=cached_download_yahoo_prices,
        )

    (result, bundle), hit = cached_result(key, calculate)
    return result, bundle, hit
