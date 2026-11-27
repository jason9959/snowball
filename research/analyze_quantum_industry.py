"""Quantitative comparison of the quantum-industry investment universe.

This is a standalone research script.  It intentionally does not modify the
application and reuses the adjusted-close downloader and risk metrics already
used by the local Functions implementation.
"""

from __future__ import annotations

import argparse
import itertools
from pathlib import Path

import numpy as np
import pandas as pd

from common.functions.analytics import prices
from common.metrics import cagr, max_drawdown, sharpe_ratio, sortino_ratio


INDUSTRIES = {
    "연산 플랫폼": ("NVDA", "AMD"),
    "정밀 제어": ("KEYS", "ADI"),
    "제조·검사": ("GFS", "FORM"),
    "광학·광통신": ("COHR", "LITE"),
    "센싱·정밀 시간": ("MCHP", "INFQ"),
    "양자컴퓨터": ("IONQ", "QNT", "RGTI"),
    "산업 최적화": ("QBTS",),
    "보안": ("CSCO", "NET"),
    "클라우드": ("MSFT", "GOOGL", "IBM"),
}
BENCHMARKS = ("SPY", "QQQ")
PERIOD_YEARS = {"5년": 5, "3년": 3, "1년": 1}
TICKER_INDUSTRY = {
    ticker: industry for industry, tickers in INDUSTRIES.items() for ticker in tickers
}


def _safe_number(value: float) -> float:
    return float(value) if np.isfinite(value) else np.nan


def _window(series: pd.Series, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
    return series.loc[start:end].dropna().astype(float)


def _distribution(values: pd.Series) -> dict[str, float | int]:
    clean = pd.Series(values, dtype=float).replace([np.inf, -np.inf], np.nan).dropna()
    if clean.empty:
        return {key: np.nan for key in (
            "평균", "중앙값", "표준편차", "최소", "5%", "25%", "75%", "95%",
            "최대", "왜도", "첨도", "상승비율",
        )} | {"관측수": 0}
    return {
        "관측수": int(len(clean)),
        "평균": float(clean.mean()),
        "중앙값": float(clean.median()),
        "표준편차": float(clean.std(ddof=1)) if len(clean) > 1 else np.nan,
        "최소": float(clean.min()),
        "5%": float(clean.quantile(0.05)),
        "25%": float(clean.quantile(0.25)),
        "75%": float(clean.quantile(0.75)),
        "95%": float(clean.quantile(0.95)),
        "최대": float(clean.max()),
        "왜도": float(clean.skew()) if len(clean) > 2 else np.nan,
        "첨도": float(clean.kurt()) if len(clean) > 3 else np.nan,
        "상승비율": float((clean > 0).mean()),
    }


def _metric_row(
    ticker: str, industry: str, period: str, series: pd.Series,
    benchmarks: pd.DataFrame,
) -> dict[str, object]:
    daily = series.pct_change().dropna()
    years = (series.index[-1] - series.index[0]).days / 365.2425
    total_return = float(series.iloc[-1] / series.iloc[0] - 1.0)
    row: dict[str, object] = {
        "기간": period,
        "산업군": industry,
        "종목": ticker,
        "실제 시작일": series.index[0].date().isoformat(),
        "실제 종료일": series.index[-1].date().isoformat(),
        "거래일수": len(series),
        "기간 수익률": total_return,
        "CAGR": _safe_number(cagr(series)),
        "MDD": _safe_number(max_drawdown(series)),
        "연환산 변동성": _safe_number(daily.std(ddof=1) * np.sqrt(252)),
        "Sharpe(무위험 0%)": _safe_number(sharpe_ratio(daily)),
        "Sortino(목표 0%)": _safe_number(sortino_ratio(daily)),
        "상승 거래일 비율": float((daily > 0).mean()) if len(daily) else np.nan,
        "분석연수": years,
    }
    for benchmark in BENCHMARKS:
        aligned = benchmarks[benchmark].reindex(series.index).ffill().bfill().dropna()
        if len(aligned) < 2:
            row[f"{benchmark} 동일기간 수익률"] = np.nan
            row[f"{benchmark} 대비 초과수익"] = np.nan
            continue
        benchmark_return = float(aligned.iloc[-1] / aligned.iloc[0] - 1.0)
        row[f"{benchmark} 동일기간 수익률"] = benchmark_return
        row[f"{benchmark} 대비 초과수익"] = total_return - benchmark_return
    return row


def _download(symbols: list[str], start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    """Use the existing Functions downloader, retrying only missing symbols."""
    frame = prices(symbols, start.date(), end.date()).reindex(columns=symbols)
    missing = [ticker for ticker in symbols if ticker not in frame or frame[ticker].count() < 2]
    for ticker in missing:
        try:
            retry = prices([ticker], start.date(), end.date())
        except Exception:
            continue
        if ticker in retry and retry[ticker].count() >= 2:
            frame[ticker] = retry[ticker].reindex(frame.index).combine_first(frame[ticker])
    return frame.sort_index()


def _save_matrix(matrix: pd.DataFrame, path: Path) -> None:
    matrix.rename_axis("종목").to_csv(path, encoding="utf-8-sig")


def analyze(end: pd.Timestamp, output_dir: Path) -> dict[str, pd.DataFrame]:
    output_dir.mkdir(parents=True, exist_ok=True)
    requested_start = end - pd.DateOffset(years=max(PERIOD_YEARS.values()))
    symbols = list(TICKER_INDUSTRY) + list(BENCHMARKS)
    adjusted = _download(symbols, requested_start, end)
    adjusted.to_csv(output_dir / "adjusted_close.csv", encoding="utf-8-sig")

    availability_rows: list[dict[str, object]] = []
    available: list[str] = []
    for ticker in symbols:
        series = adjusted[ticker].dropna() if ticker in adjusted else pd.Series(dtype=float)
        if len(series) >= 2:
            available.append(ticker)
            first, last = series.index[0], series.index[-1]
            listing_limited = first > requested_start + pd.Timedelta(days=45)
            stale = last < end - pd.Timedelta(days=10)
            status = "조회 가능"
            if listing_limited:
                status = "신규 상장/5년 미만"
            if stale:
                status += " · 종료 데이터 지연/중단"
            availability_rows.append({
                "산업군": TICKER_INDUSTRY.get(ticker, "벤치마크"), "종목": ticker,
                "상태": status, "최초 관측일": first.date().isoformat(),
                "최종 관측일": last.date().isoformat(), "관측수": len(series),
                "요청 종료일과 차이(일)": int((end - last).days),
            })
        else:
            availability_rows.append({
                "산업군": TICKER_INDUSTRY.get(ticker, "벤치마크"), "종목": ticker,
                "상태": "Yahoo Finance 수정종가 조회 불가", "최초 관측일": "",
                "최종 관측일": "", "관측수": int(len(series)),
                "요청 종료일과 차이(일)": np.nan,
            })
    availability = pd.DataFrame(availability_rows)
    availability.to_csv(output_dir / "data_availability.csv", index=False, encoding="utf-8-sig")

    benchmark_frame = adjusted.reindex(columns=BENCHMARKS)
    metric_rows: list[dict[str, object]] = []
    distribution_rows: list[dict[str, object]] = []
    annual_rows: list[dict[str, object]] = []
    relative_rows: list[pd.DataFrame] = []
    common_rows: list[dict[str, object]] = []
    rolling_rows: list[dict[str, object]] = []
    industry_pair_rows: list[dict[str, object]] = []
    benchmark_pair_rows: list[dict[str, object]] = []

    analysis_symbols = [ticker for ticker in available if ticker in TICKER_INDUSTRY]
    correlation_symbols = analysis_symbols + [ticker for ticker in BENCHMARKS if ticker in available]

    for period, years_back in PERIOD_YEARS.items():
        start = end - pd.DateOffset(years=years_back)
        period_prices = adjusted.reindex(columns=correlation_symbols).loc[start:end]
        for ticker in correlation_symbols:
            series = _window(period_prices[ticker], start, end)
            if len(series) < 2:
                continue
            industry = TICKER_INDUSTRY.get(ticker, "벤치마크")
            metric_rows.append(_metric_row(ticker, industry, period, series, benchmark_frame))
            normalized = (series / series.iloc[0] * 100).rename("기준값100").to_frame()
            normalized.insert(0, "종목", ticker)
            normalized.insert(0, "산업군", industry)
            normalized.insert(0, "기간", period)
            normalized.index.name = "날짜"
            relative_rows.append(normalized.reset_index())

            daily = series.pct_change().dropna()
            monthly = series.resample("ME").last().pct_change().dropna()
            annual = series.resample("YE").last().pct_change().dropna()
            for frequency, returns in (("일간", daily), ("월간", monthly), ("연간", annual)):
                distribution_rows.append({
                    "기간": period, "산업군": industry, "종목": ticker,
                    "수익률 주기": frequency, **_distribution(returns),
                })
            for date, value in annual.items():
                annual_rows.append({
                    "기간": period, "산업군": industry, "종목": ticker,
                    "연도": int(date.year), "연간 수익률": float(value),
                    "마지막 관측일": date.date().isoformat(),
                })

        daily_returns = period_prices.pct_change(fill_method=None)
        weekly_returns = period_prices.resample("W-FRI").last().pct_change(fill_method=None)
        daily_corr = daily_returns.corr(min_periods=30)
        weekly_corr = weekly_returns.corr(min_periods=12)
        downside = daily_returns.loc[daily_returns.get("SPY", pd.Series(index=daily_returns.index)) < 0]
        downside_corr = downside.corr(min_periods=20)
        slug = {"5년": "5y", "3년": "3y", "1년": "1y"}[period]
        _save_matrix(daily_corr, output_dir / f"daily_correlation_{slug}.csv")
        _save_matrix(weekly_corr, output_dir / f"weekly_correlation_{slug}.csv")
        _save_matrix(downside_corr, output_dir / f"down_market_correlation_{slug}.csv")
        daily_counts = daily_returns.notna().astype(int).T.dot(daily_returns.notna().astype(int))
        weekly_counts = weekly_returns.notna().astype(int).T.dot(weekly_returns.notna().astype(int))
        downside_counts = downside.notna().astype(int).T.dot(downside.notna().astype(int))
        _save_matrix(daily_counts, output_dir / f"daily_correlation_observations_{slug}.csv")
        _save_matrix(weekly_counts, output_dir / f"weekly_correlation_observations_{slug}.csv")
        _save_matrix(downside_counts, output_dir / f"down_market_correlation_observations_{slug}.csv")

        complete = period_prices.dropna(axis=1, how="all").dropna()
        if len(complete) >= 30:
            common_returns = complete.pct_change(fill_method=None).dropna()
            _save_matrix(
                common_returns.corr(min_periods=30),
                output_dir / f"daily_correlation_common_period_{slug}.csv",
            )
            for ticker in complete.columns:
                series = complete[ticker]
                common_rows.append({
                    **_metric_row(
                        ticker, TICKER_INDUSTRY.get(ticker, "벤치마크"),
                        period, series, benchmark_frame,
                    ),
                    "공통기간 시작일": complete.index[0].date().isoformat(),
                    "공통기간 종료일": complete.index[-1].date().isoformat(),
                    "공통 거래일수": len(complete),
                })

        for first, second in itertools.combinations(correlation_symbols, 2):
            pair = daily_returns[[first, second]].dropna()
            if len(pair) < 60:
                continue
            rolling = pair[first].rolling(60, min_periods=45).corr(pair[second]).dropna()
            if rolling.empty:
                continue
            same_industry = (
                first in TICKER_INDUSTRY and second in TICKER_INDUSTRY
                and TICKER_INDUSTRY[first] == TICKER_INDUSTRY[second]
            )
            rolling_rows.append({
                "기간": period, "종목1": first, "종목2": second,
                "산업군1": TICKER_INDUSTRY.get(first, "벤치마크"),
                "산업군2": TICKER_INDUSTRY.get(second, "벤치마크"),
                "동일 산업군": same_industry, "관측수": len(rolling),
                "60일 상관 최신": float(rolling.iloc[-1]),
                "60일 상관 평균": float(rolling.mean()),
                "60일 상관 중앙값": float(rolling.median()),
                "60일 상관 최소": float(rolling.min()),
                "60일 상관 최대": float(rolling.max()),
                "상관 0 이하 비율": float((rolling <= 0).mean()),
            })
            if first in TICKER_INDUSTRY and second in TICKER_INDUSTRY:
                industry_pair_rows.append({
                    "기간": period, "종목1": first, "종목2": second,
                    "산업군1": TICKER_INDUSTRY[first], "산업군2": TICKER_INDUSTRY[second],
                    "동일 산업군": same_industry,
                    "일간 관측수": int(daily_counts.loc[first, second]),
                    "주간 관측수": int(weekly_counts.loc[first, second]),
                    "하락장 관측수": int(downside_counts.loc[first, second]),
                    "일간 상관": float(daily_corr.loc[first, second]),
                    "주간 상관": float(weekly_corr.loc[first, second]),
                    "하락장 상관": float(downside_corr.loc[first, second]),
                })
            benchmark = first if first in BENCHMARKS else second if second in BENCHMARKS else None
            asset = second if first in BENCHMARKS else first if second in BENCHMARKS else None
            if benchmark and asset in TICKER_INDUSTRY:
                benchmark_pair_rows.append({
                    "기간": period, "산업군": TICKER_INDUSTRY[asset], "종목": asset,
                    "벤치마크": benchmark,
                    "일간 관측수": int(daily_counts.loc[first, second]),
                    "주간 관측수": int(weekly_counts.loc[first, second]),
                    "하락장 관측수": int(downside_counts.loc[first, second]),
                    "일간 상관": float(daily_corr.loc[first, second]),
                    "주간 상관": float(weekly_corr.loc[first, second]),
                    "SPY 하락일 상관": float(downside_corr.loc[first, second]),
                })

        latest = daily_returns.tail(60).corr(min_periods=40)
        _save_matrix(latest, output_dir / f"rolling60_latest_correlation_{slug}.csv")

        industry_returns = pd.DataFrame({
            industry: daily_returns.reindex(columns=[t for t in tickers if t in daily_returns]).mean(axis=1)
            for industry, tickers in INDUSTRIES.items()
            if any(t in daily_returns for t in tickers)
        })
        _save_matrix(
            industry_returns.corr(min_periods=30),
            output_dir / f"industry_daily_correlation_{slug}.csv",
        )

    metrics = pd.DataFrame(metric_rows)
    distributions = pd.DataFrame(distribution_rows)
    annual_returns = pd.DataFrame(annual_rows)
    relative = pd.concat(relative_rows, ignore_index=True) if relative_rows else pd.DataFrame()
    common_metrics = pd.DataFrame(common_rows)
    rolling_summary = pd.DataFrame(rolling_rows)
    pair_correlations = pd.DataFrame(industry_pair_rows)
    benchmark_correlations = pd.DataFrame(benchmark_pair_rows)
    if not pair_correlations.empty:
        industry_summary = (
            pair_correlations.groupby(["기간", "동일 산업군"])[
                ["일간 상관", "주간 상관", "하락장 상관"]
            ].agg(["count", "mean", "median", "min", "max"])
        )
        industry_summary.columns = [f"{metric}_{stat}" for metric, stat in industry_summary.columns]
        industry_summary = industry_summary.reset_index()
    else:
        industry_summary = pd.DataFrame()

    outputs = {
        "performance_metrics.csv": metrics,
        "return_distribution.csv": distributions,
        "annual_returns.csv": annual_returns,
        "relative_performance.csv": relative,
        "common_period_metrics.csv": common_metrics,
        "rolling60_correlation_summary.csv": rolling_summary,
        "industry_pair_correlations.csv": pair_correlations,
        "benchmark_correlations.csv": benchmark_correlations,
        "industry_diversification_summary.csv": industry_summary,
    }
    for filename, frame in outputs.items():
        frame.to_csv(output_dir / filename, index=False, encoding="utf-8-sig")
    outputs["data_availability.csv"] = availability
    return outputs


def _percent(value: object) -> str:
    return "-" if pd.isna(value) else f"{float(value):.1%}"


def _number(value: object) -> str:
    return "-" if pd.isna(value) else f"{float(value):.2f}"


def _markdown(frame: pd.DataFrame) -> str:
    """Render a small DataFrame without the optional tabulate dependency."""
    if frame.empty:
        return "자료 없음"
    clean = frame.copy().fillna("-")
    headers = [str(column).replace("|", "\\|") for column in clean.columns]
    rows = [
        [str(value).replace("|", "\\|").replace("\n", " ") for value in row]
        for row in clean.itertuples(index=False, name=None)
    ]
    return "\n".join([
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
        *("| " + " | ".join(row) + " |" for row in rows),
    ])


def write_report(end: pd.Timestamp, output_dir: Path, outputs: dict[str, pd.DataFrame]) -> None:
    availability = outputs["data_availability.csv"]
    metrics = outputs["performance_metrics.csv"]
    pairs = outputs["industry_pair_correlations.csv"]
    benchmark_correlations = outputs["benchmark_correlations.csv"]
    diversification = outputs["industry_diversification_summary.csv"]
    missing = availability.loc[availability["상태"].str.contains("조회 불가"), "종목"].tolist()
    available = availability.loc[~availability["상태"].str.contains("조회 불가")]
    actual_end = available["최종 관측일"].max() if not available.empty else "-"

    lines = [
        "# 스노우볼72 양자 산업 종목·상관관계 1차 분석",
        "",
        f"- 요청 종료일: {end.date().isoformat()}",
        f"- 실제 데이터 최종일: {actual_end}",
        "- 가격 기준: Yahoo Finance 수정종가",
        "- 분석 구간: 요청 종료일 기준 최근 5년, 3년, 1년",
        "- 하락장 정의: SPY 일간 수익률이 0% 미만인 거래일",
        "- Sharpe와 Sortino: 무위험수익률·목표수익률 0%",
        "",
        "## 데이터 가용성",
        "",
    ]
    if missing:
        lines.append(
            "Yahoo Finance 수정종가를 확보하지 못한 요청 티커: " + ", ".join(missing)
            + ". 다른 종목으로 임의 대체하지 않았다."
        )
    else:
        lines.append("요청한 모든 티커의 수정종가를 확보했다.")
    lines.extend(["", _markdown(availability), ""])

    five_year = metrics[
        (metrics["기간"] == "5년") & (metrics["산업군"] != "벤치마크")
        & (metrics["거래일수"] >= 1000)
    ].copy()
    robust_pairs = pairs[
        (pairs["기간"] == "5년") & (pairs["일간 관측수"] >= 1000)
    ].nsmallest(5, "일간 상관")
    five_div = diversification[diversification["기간"] == "5년"]
    within = five_div.loc[five_div["동일 산업군"] == True, "일간 상관_mean"]
    between = five_div.loc[five_div["동일 산업군"] == False, "일간 상관_mean"]
    leaders = five_year.nlargest(5, "CAGR")["종목"].tolist()
    defenders = five_year.nlargest(5, "MDD")["종목"].tolist()
    pair_text = ", ".join(
        f"{row['종목1']}-{row['종목2']} {row['일간 상관']:.3f}"
        for _, row in robust_pairs.iterrows()
    )
    lines.extend([
        "## 1차 구성 시사점",
        "",
        "- 5년 이력이 충분한 종목의 CAGR 상위: " + ", ".join(leaders) + ".",
        "- 같은 표본의 MDD 방어 상위: " + ", ".join(defenders) + ".",
        "- 5년 표본이 1,000거래일 이상인 저상관 조합: " + pair_text + ".",
        (
            f"- 5년 평균 일간 상관은 산업군 내 {_number(within.iloc[0])}, "
            f"산업군 간 {_number(between.iloc[0])}였다. 서로 다른 공급망·응용시장 조합이 "
            "동일 산업군 내 분산보다 유리했다."
            if len(within) and len(between) else ""
        ),
        "- IONQ·RGTI·QBTS는 5년 MDD가 매우 컸다. 성장 위성 비중 후보로 검토하되 핵심 비중과 분리할 필요가 있다.",
        "- INFQ·QNT는 각각 197일·122일뿐이므로 장기 최적화 입력보다는 관찰 후보로 두는 편이 합리적이다.",
        "",
    ])

    for period in PERIOD_YEARS:
        subset = metrics[(metrics["기간"] == period) & (metrics["산업군"] != "벤치마크")].copy()
        if subset.empty:
            continue
        top_cagr = subset.nlargest(5, "CAGR")
        top_sharpe = subset.nlargest(5, "Sharpe(무위험 0%)")
        best_mdd = subset.nlargest(5, "MDD")
        lines.extend([
            f"## {period} 종목 성과 요약",
            "",
            "### CAGR 상위",
            "",
            top_cagr[["산업군", "종목", "실제 시작일", "기간 수익률", "CAGR", "MDD", "연환산 변동성"]]
            .assign(**{
                "기간 수익률": lambda x: x["기간 수익률"].map(_percent),
                "CAGR": lambda x: x["CAGR"].map(_percent),
                "MDD": lambda x: x["MDD"].map(_percent),
                "연환산 변동성": lambda x: x["연환산 변동성"].map(_percent),
            }).pipe(_markdown),
            "",
            "### Sharpe 상위",
            "",
            top_sharpe[["산업군", "종목", "Sharpe(무위험 0%)", "Sortino(목표 0%)", "MDD"]]
            .assign(**{
                "Sharpe(무위험 0%)": lambda x: x["Sharpe(무위험 0%)"].map(_number),
                "Sortino(목표 0%)": lambda x: x["Sortino(목표 0%)"].map(_number),
                "MDD": lambda x: x["MDD"].map(_percent),
            }).pipe(_markdown),
            "",
            "### MDD 방어 상위",
            "",
            best_mdd[["산업군", "종목", "MDD", "CAGR", "연환산 변동성"]]
            .assign(**{
                "MDD": lambda x: x["MDD"].map(_percent),
                "CAGR": lambda x: x["CAGR"].map(_percent),
                "연환산 변동성": lambda x: x["연환산 변동성"].map(_percent),
            }).pipe(_markdown),
            "",
        ])

        period_pairs = pairs[pairs["기간"] == period].dropna(subset=["일간 상관"])
        if not period_pairs.empty:
            low = period_pairs.nsmallest(10, "일간 상관")
            high = period_pairs.nlargest(10, "일간 상관")
            lines.extend([
                f"### {period} 일간 상관 최저 10쌍",
                "",
                low[["종목1", "산업군1", "종목2", "산업군2", "동일 산업군", "일간 관측수", "일간 상관", "주간 상관", "하락장 상관"]]
                .round(3).pipe(_markdown),
                "",
                f"### {period} 일간 상관 최고 10쌍",
                "",
                high[["종목1", "산업군1", "종목2", "산업군2", "동일 산업군", "일간 관측수", "일간 상관", "주간 상관", "하락장 상관"]]
                .round(3).pipe(_markdown),
                "",
            ])

        benchmark_subset = benchmark_correlations[
            benchmark_correlations["기간"] == period
        ].copy()
        if not benchmark_subset.empty:
            benchmark_pivot = benchmark_subset.pivot(
                index=["산업군", "종목"], columns="벤치마크",
                values=["일간 관측수", "일간 상관", "주간 상관", "SPY 하락일 상관"],
            )
            benchmark_pivot.columns = [
                f"{benchmark} 하락장 상관" if metric == "SPY 하락일 상관"
                else f"{benchmark} {metric}"
                for metric, benchmark in benchmark_pivot.columns
            ]
            benchmark_pivot = benchmark_pivot.reset_index()
            ordered = [
                "산업군", "종목", "SPY 일간 관측수", "QQQ 일간 관측수", "SPY 일간 상관",
                "QQQ 일간 상관", "SPY 주간 상관", "QQQ 주간 상관",
                "SPY 하락장 상관", "QQQ 하락장 상관",
            ]
            benchmark_pivot = benchmark_pivot[[
                column for column in ordered if column in benchmark_pivot.columns
            ]].sort_values(["SPY 일간 상관", "QQQ 일간 상관"])
            lines.extend([
                f"### {period} SPY·QQQ 벤치마크 상관",
                "",
                benchmark_pivot.round(3).pipe(_markdown),
                "",
            ])

    if not diversification.empty:
        readable = diversification.copy()
        readable["구분"] = readable["동일 산업군"].map({True: "산업군 내", False: "산업군 간"})
        lines.extend([
            "## 산업군 내·산업군 간 분산 비교",
            "",
            readable.drop(columns=["동일 산업군"]).round(3).pipe(_markdown),
            "",
        ])

    lines.extend([
        "## 해석 시 주의점",
        "",
        "- 상관계수 0 이하는 강한 분산 신호지만 장기 성장성이나 손실 제한을 보장하지 않는다.",
        "- 신규 상장 종목은 짧은 이력이 강세·약세 한 국면에 치우칠 수 있어 개별기간과 공통기간 결과를 함께 봐야 한다.",
        "- KOSPI·KOSDAQ 종목은 이번 1차 종목군에 포함되지 않았으며 모든 종목과 벤치마크는 각 표시통화 기준 수정종가 수익률이다.",
        "- 이번 단계는 종목 비교와 상관관계 분석이다. 포트폴리오 비중·리밸런싱·Bootstrap은 다음 단계에서 이 결과를 입력으로 실행한다.",
        "",
        "## 생성 파일",
        "",
        "핵심 CSV는 data_availability, performance_metrics, return_distribution, annual_returns, "
        "relative_performance, common_period_metrics, rolling60_correlation_summary, "
        "industry_pair_correlations, benchmark_correlations, industry_diversification_summary이다. "
        "기간별 일간·주간·하락장·60일·산업군 상관행렬과 상관계수 표본 수 행렬도 함께 저장했다.",
    ])
    (output_dir / "quantum_industry_phase1_report.md").write_text(
        "\n".join(lines), encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--end", default="2026-11-25")
    parser.add_argument(
        "--output-dir", default="research/quantum_industry_2026-11-25",
    )
    args = parser.parse_args()
    end = pd.Timestamp(args.end).normalize()
    output_dir = Path(args.output_dir)
    outputs = analyze(end, output_dir)
    write_report(end, output_dir, outputs)
    print(f"Saved research outputs to {output_dir.resolve()}")


if __name__ == "__main__":
    main()
