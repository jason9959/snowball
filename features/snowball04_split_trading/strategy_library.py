"""Shared strategy records exported from single-asset split backtests."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

def library_keys(funding_mode: str) -> tuple[str, str]:
    if funding_mode not in {"limited", "required"}:
        raise ValueError("지원하지 않는 전략 보관함입니다.")
    source = "split" if funding_mode == "limited" else "infinite_split"
    return (
        f"{source}_strategy_library_v1",
        f"snowball_{source}_strategy_library_v1",
    )


def load_strategy_library(funding_mode: str) -> dict[str, dict]:
    from .presets import load_presets

    user_key, _ = library_keys(funding_mode)
    return load_presets(user_key)


async def persist_strategy_library(
    records: dict[str, dict], funding_mode: str,
) -> None:
    from .presets import persist_presets

    user_key, local_key = library_keys(funding_mode)
    await persist_presets(records, user_key, local_key)


async def restore_strategy_library(
    records: dict[str, dict], funding_mode: str,
) -> bool:
    from .presets import restore_local_presets

    user_key, local_key = library_keys(funding_mode)
    return await restore_local_presets(records, user_key, local_key)


def strategy_record(
    *, title: str, symbol: str, symbol_label: str, country: str,
    funding_mode: str, slot_count: int, rate: float, tranche_amount: float,
    source_period: str, total_return: float, mdd: float,
    return_mdd: float, stability: float,
) -> tuple[str, dict]:
    """Create a durable, UI-independent condition record."""
    clean_symbol = str(symbol).strip().upper()
    count = max(1, int(slot_count))
    clean_rate = float(rate)
    tranche = float(tranche_amount)
    if not clean_symbol:
        raise ValueError("저장할 종목이 없습니다.")
    if not 0 < clean_rate < 1:
        raise ValueError("매수·매도율은 0%보다 크고 100%보다 작아야 합니다.")
    if tranche <= 0:
        raise ValueError("회당 매수금액은 0보다 커야 합니다.")
    name = f"{clean_symbol} · {title} · {count}회 · {clean_rate:.0%}"
    return name, {
        "version": 1,
        "name": name,
        "source_feature": "4" if funding_mode == "limited" else "5",
        "funding_mode": funding_mode,
        "symbol": clean_symbol,
        "symbol_label": str(symbol_label or clean_symbol),
        "country": str(country),
        "slot_count": count,
        "rate": clean_rate,
        "tranche_amount": tranche,
        "allocation": tranche * count,
        "source_period": str(source_period),
        "selection": str(title),
        "total_return": float(total_return),
        "mdd": float(mdd),
        "return_mdd": float(return_mdd),
        "stability": float(stability),
        "saved_at": datetime.now(ZoneInfo("Asia/Seoul")).isoformat(),
    }


def merge_strategy_record(
    symbols: list[str], rules: dict[str, dict], record: dict,
    *, funding_mode: str, allocation_mode: str = "weight", max_items: int = 10,
) -> tuple[list[str], dict[str, dict]]:
    """Add or replace one exported strategy in a multi-asset form state."""
    if str(record.get("funding_mode")) != funding_mode:
        raise ValueError("현재 기능에서 사용할 수 없는 전략입니다.")
    symbol = str(record.get("symbol", "")).strip().upper()
    if not symbol:
        raise ValueError("저장 전략에 종목이 없습니다.")
    output_symbols = list(dict.fromkeys(str(item).upper() for item in symbols))
    if symbol not in output_symbols:
        if len(output_symbols) >= max_items:
            raise ValueError(f"종목은 최대 {max_items}개까지 추가할 수 있습니다.")
        output_symbols.append(symbol)
    output_rules = {str(key).upper(): dict(value) for key, value in rules.items()}
    values = {
        "symbol": symbol,
        "slots": int(record["slot_count"]),
        "rate": float(record["rate"]) * 100.0,
        "source_strategy": str(record.get("name", "")),
    }
    if funding_mode == "required":
        values["tranche"] = float(record["tranche_amount"])
    elif allocation_mode == "amount":
        values["amount"] = float(record.get("allocation", 0))
    output_rules[symbol] = values
    if funding_mode == "limited" and allocation_mode == "weight":
        equal_weight = 100.0 / len(output_symbols)
        for item in output_symbols:
            output_rules.setdefault(item, {"symbol": item})["weight"] = equal_weight
    return output_symbols, output_rules
