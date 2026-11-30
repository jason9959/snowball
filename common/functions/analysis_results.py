"""Feature-specific NiceGUI results for Functions analyses 1 and 2.

The generic Functions presenter remains the fallback for every other tool.  These
two analyses had richer Streamlit screens, so their charts and reports are kept
here instead of making the shared presenter aware of feature-specific columns.
"""

from __future__ import annotations

import io

import numpy as np
import pandas as pd
from nicegui import ui

from common.functions.metric_help import metric_help
from common.snowball.serialization import dataframe_records


def _metric_grid(metrics: dict[str, str]) -> None:
    with ui.grid().classes("analysis-metric-grid w-full"):
        for name, value in metrics.items():
            with ui.card().classes("analysis-metric-card"):
                with ui.row().classes("analysis-metric-heading items-center no-wrap"):
                    ui.label(str(name)).classes("analysis-metric-label")
                    explanation = metric_help(name)
                    if explanation:
                        with ui.button(icon="info_outline").props(
                            "flat round dense size=sm aria-label='지표 설명'"
                        ).classes("analysis-metric-help"):
                            with ui.menu().props(
                                'anchor="bottom right" self="top right"'
                            ).classes("analysis-metric-popover"):
                                ui.label(str(name)).classes("analysis-metric-popover-title")
                                ui.label(explanation).classes("analysis-metric-popover-copy")
                ui.label(str(value)).classes("analysis-metric-value")


def _line_chart(
    series: dict[str, pd.Series], *, baseline: float | None = None,
    percent_axis: bool = False,
) -> dict:
    normalized: dict[str, pd.Series] = {}
    for name, raw in series.items():
        clean = pd.to_numeric(pd.Series(raw), errors="coerce").dropna()
        if len(clean) > 1000:
            positions = np.linspace(0, len(clean) - 1, 1000).astype(int)
            clean = clean.iloc[np.unique(positions)]
        normalized[str(name)] = clean

    # Build the axis from the same down-sampled observations used by the chart.
    # Keeping the full axis while reducing only values inserts nulls between
    # virtually every point, which makes long-period lines appear empty.
    categories = sorted({
        str(pd.Timestamp(index).date())
        for values in normalized.values()
        for index in values.index
    })
    output = []
    for name, clean in normalized.items():
        mapped = {str(pd.Timestamp(index).date()): round(float(value), 5) for index, value in clean.items()}
        item = {
            "name": str(name), "type": "line", "showSymbol": False,
            "connectNulls": True,
            "data": [mapped.get(day) for day in categories],
        }
        if baseline is not None and not output:
            item["markLine"] = {
                "silent": True, "symbol": "none",
                "lineStyle": {"type": "dashed", "color": "#8B95A1"},
                "data": [{"yAxis": baseline, "name": f"기준 {baseline:g}"}],
            }
        if percent_axis:
            item["areaStyle"] = {"opacity": 0.07}
        output.append(item)
    y_axis = {"type": "value", "scale": not percent_axis}
    if percent_axis:
        y_axis.update({"name": "낙폭(%)", "max": 0, "axisLabel": {"formatter": "{value}%"}})
    return {
        "tooltip": {"trigger": "axis"},
        "legend": {"type": "scroll", "bottom": 0},
        "grid": {"left": 64, "right": 20, "top": 35, "bottom": 62},
        "xAxis": {"type": "category", "data": categories, "axisLabel": {"hideOverlap": True}},
        "yAxis": y_axis,
        "dataZoom": [{"type": "inside"}],
        "series": output,
    }


def _drawdowns(series: dict[str, pd.Series]) -> dict[str, pd.Series]:
    output = {}
    for name, raw in series.items():
        clean = pd.to_numeric(pd.Series(raw), errors="coerce").dropna()
        if not clean.empty and (clean > 0).all():
            output[f"{name} 낙폭"] = (clean / clean.cummax() - 1.0) * 100.0
    return output


def _data_table(frame: pd.DataFrame, *, pagination: int = 20) -> None:
    display = frame.copy()
    display.index.name = display.index.name or (
        "날짜" if isinstance(display.index, pd.DatetimeIndex) else "번호"
    )
    display = display.reset_index(drop=False)
    for column in display.columns:
        if pd.api.types.is_datetime64_any_dtype(display[column]):
            display[column] = display[column].dt.strftime("%Y-%m-%d")
        elif pd.api.types.is_float_dtype(display[column]):
            display[column] = display[column].round(4)
    display.columns = [str(column) for column in display.columns]
    ui.table(
        columns=[{"name": column, "label": column, "field": column, "sortable": True} for column in display.columns],
        rows=dataframe_records(display), pagination=pagination,
    ).props("flat bordered dense").classes("w-full account-table")


def _excel_bytes(series: dict[str, pd.Series], table: pd.DataFrame, *, table_sheet: str) -> bytes:
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        if series:
            pd.concat(series, axis=1).to_excel(writer, sheet_name="지수화 데이터", index_label="날짜")
        if not table.empty:
            table.to_excel(writer, sheet_name=table_sheet, index=False)
    return output.getvalue()


def _comparison_png(result) -> bytes:
    import matplotlib.pyplot as plt

    figure = plt.figure(figsize=(12, 10), dpi=160, facecolor="white")
    axis = figure.add_axes([0.08, 0.43, 0.84, 0.43])
    axis.axhline(100, color="#8B95A1", linestyle="--", linewidth=1)
    for name, values in result.series.items():
        axis.plot(values.index, values, linewidth=2, label=name)
    axis.set_title("Relative return comparison (base 100)", loc="left")
    axis.grid(alpha=.2)
    axis.legend()
    lines = ["RISK / RETURN SUMMARY"]
    for _, row in result.table.iterrows():
        lines.append(
            f"{row['종목']}: return {row['기간 수익률(%)']:+.2f}% | "
            f"CAGR {row['연환산 수익률(%)']:+.2f}% | MDD {row['MDD(%)']:.2f}% | "
            f"Sharpe {row['샤프지수']:.2f}"
        )
    figure.text(.08, .32, "\n".join(lines), fontsize=11, color="#333D4B", linespacing=1.6)
    figure.text(.08, .08, f"Period: {result.metrics.get('실제 분석기간', '-')}", fontsize=10, color="#6B7684")
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png", dpi=160, facecolor="white")
    plt.close(figure)
    return buffer.getvalue()


def _period_distribution(values: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    clean = pd.to_numeric(values, errors="coerce").dropna().to_numpy(dtype=float)
    lower = min(int(np.floor(clean.min())), -1)
    upper = max(int(np.ceil(clean.max())), 1)
    edges = np.arange(lower, upper + 1.000001, 1.0)
    return np.histogram(clean, bins=edges)


def _histogram_options(values: pd.Series) -> dict:
    counts, edges = _period_distribution(values)
    centers = (edges[:-1] + edges[1:]) / 2
    labels = [f"{left:.0f}~{right:.0f}%" for left, right in zip(edges[:-1], edges[1:])]
    data = [
        {"value": int(count), "itemStyle": {"color": "#F04452" if center < 0 else "#16A34A"}}
        for count, center in zip(counts, centers)
    ]
    return {
        "tooltip": {"trigger": "axis"},
        "grid": {"left": 55, "right": 18, "top": 25, "bottom": 76},
        "xAxis": {"type": "category", "data": labels, "axisLabel": {"rotate": 45, "fontSize": 10}},
        "yAxis": {"type": "value", "minInterval": 1, "name": "발생 횟수"},
        "dataZoom": [{"type": "inside"}, {"type": "slider", "height": 18, "bottom": 8}],
        "series": [{"name": "빈도", "type": "bar", "data": data}],
    }


def _heatmap_options(table: pd.DataFrame) -> dict:
    pivot = table.pivot(index="연도", columns="주기", values="수익률")
    order = [f"{month}월" for month in range(1, 13)]
    if set(pivot.columns).issubset({"1분기", "2분기", "3분기", "4분기"}):
        order = [f"{quarter}분기" for quarter in range(1, 5)]
    elif set(pivot.columns).issubset({"상반기", "하반기"}):
        order = ["상반기", "하반기"]
    elif set(pivot.columns).issubset({"연간"}):
        order = ["연간"]
    columns = [column for column in order if column in pivot.columns]
    pivot = pivot.reindex(columns=columns)
    scale = max(float(np.nanmax(np.abs(pivot.to_numpy(dtype=float)))), 1.0)
    years = [str(year) for year in pivot.index]
    data = []
    for y_index, year in enumerate(pivot.index):
        for x_index, column in enumerate(columns):
            value = pivot.loc[year, column]
            if pd.isna(value):
                continue
            ratio = min(abs(float(value)) / scale, 1.0)
            alpha = .16 + .72 * ratio
            rgb = "240,68,82" if value < 0 else "22,163,74"
            data.append({
                "value": [x_index, y_index, round(float(value), 2)],
                "itemStyle": {"color": f"rgba({rgb},{alpha:.2f})"},
                "label": {"show": True, "formatter": f"{value:.1f}", "fontSize": 12, "color": "#191F28"},
            })
    return {
        "tooltip": {"position": "top"},
        "grid": {"left": 62, "right": 12, "top": 20, "bottom": 48},
        "xAxis": {"type": "category", "data": columns, "splitArea": {"show": True}},
        "yAxis": {"type": "category", "data": years, "splitArea": {"show": True}},
        "series": [{"name": "수익률(%)", "type": "heatmap", "data": data}],
    }


def _periodic_png(result) -> bytes:
    import matplotlib.pyplot as plt

    values = result.table["수익률"]
    counts, edges = _period_distribution(values)
    pivot = result.table.pivot(index="연도", columns="주기", values="수익률")
    height = max(12.0, 8.0 + len(pivot) * .3)
    figure, axes = plt.subplots(3, 1, figsize=(13, height), dpi=150, gridspec_kw={"height_ratios": [2.5, 1.8, max(1.8, len(pivot) * .22)]})
    name, indexed = next(iter(result.series.items()))
    ticker_name = str(name).split(" · ", 1)[0]
    axes[0].plot(indexed.index, indexed, color="#3182F6", linewidth=2)
    axes[0].axhline(100, color="#8B95A1", linestyle="--", linewidth=1)
    axes[0].set_title(f"{ticker_name} (base 100)", loc="left")
    axes[0].grid(alpha=.2)
    centers = (edges[:-1] + edges[1:]) / 2
    axes[1].bar(centers, counts, width=.9, color=["#F04452" if center < 0 else "#16A34A" for center in centers])
    axes[1].axvline(0, color="#191F28", linewidth=1)
    axes[1].set_title("Periodic return distribution", loc="left")
    image = axes[2].imshow(pivot.to_numpy(dtype=float), cmap="RdYlGn", aspect="auto")
    period_labels = {
        **{f"{month}월": label for month, label in enumerate(
            ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun",
             "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        ) if month},
        "1분기": "Q1", "2분기": "Q2", "3분기": "Q3", "4분기": "Q4",
        "상반기": "H1", "하반기": "H2", "연간": "Year",
    }
    axes[2].set_xticks(
        np.arange(len(pivot.columns)),
        labels=[period_labels.get(str(column), str(column)) for column in pivot.columns],
    )
    axes[2].set_yticks(np.arange(len(pivot.index)), labels=pivot.index)
    axes[2].set_title("Year x period return (%)", loc="left")
    for row in range(len(pivot.index)):
        for column in range(len(pivot.columns)):
            value = pivot.iloc[row, column]
            if not pd.isna(value):
                axes[2].text(column, row, f"{value:.1f}", ha="center", va="center", fontsize=8)
    figure.colorbar(image, ax=axes[2], fraction=.018, pad=.02)
    figure.tight_layout(pad=2)
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png", dpi=150, facecolor="white")
    plt.close(figure)
    return buffer.getvalue()


def render_comparison_result(result) -> None:
    ui.label(result.title).classes("section-title")
    _metric_grid(result.metrics)
    drawdowns = _drawdowns(result.series)
    with ui.tabs().classes("dashboard-tabs w-full") as tabs:
        chart_tab = ui.tab("수익률 비교", icon="show_chart")
        mdd_tab = ui.tab("MDD", icon="trending_down")
        risk_tab = ui.tab("위험·수익 지표", icon="analytics")
        data_tab = ui.tab("지수화 데이터", icon="table_rows")
        download_tab = ui.tab("다운로드", icon="download")
    with ui.tab_panels(tabs, value=chart_tab).classes("dashboard-panels w-full"):
        with ui.tab_panel(chart_tab):
            ui.echart(_line_chart(result.series, baseline=100)).classes("w-full dashboard-chart")
        with ui.tab_panel(mdd_tab):
            ui.echart(_line_chart(drawdowns, percent_axis=True)).classes("w-full dashboard-chart")
        with ui.tab_panel(risk_tab):
            _data_table(result.table, pagination=10)
            ui.label("평균·분산·표준편차는 일간 수익률 기준이며, 연 변동성은 일간 표준편차를 연환산한 값입니다.").classes("status-text")
        with ui.tab_panel(data_tab):
            _data_table(pd.concat(result.series, axis=1), pagination=20)
        with ui.tab_panel(download_tab):
            excel = _excel_bytes(result.series, result.table, table_sheet="위험수익 요약")
            png = _comparison_png(result)
            with ui.row().classes("gap-3"):
                ui.button("Excel 다운로드", icon="download", on_click=lambda: ui.download(excel, "relative-return.xlsx"))
                ui.button("PNG 보고서", icon="image", on_click=lambda: ui.download(png, "relative-return-report.png"))


def render_periodic_result(result) -> None:
    ui.label(result.title).classes("section-title")
    _metric_grid(result.metrics)
    drawdowns = _drawdowns(result.series)
    with ui.tabs().classes("dashboard-tabs w-full") as tabs:
        chart_tab = ui.tab("가격 추이", icon="show_chart")
        distribution_tab = ui.tab("수익률 분포", icon="bar_chart")
        heatmap_tab = ui.tab("연도별 수익률", icon="calendar_month")
        mdd_tab = ui.tab("MDD", icon="trending_down")
        detail_tab = ui.tab("세부내역", icon="table_rows")
        download_tab = ui.tab("다운로드", icon="download")
    with ui.tab_panels(tabs, value=chart_tab).classes("dashboard-panels w-full"):
        with ui.tab_panel(chart_tab):
            ui.echart(_line_chart(result.series, baseline=100)).classes("w-full dashboard-chart")
        with ui.tab_panel(distribution_tab):
            ui.echart(_histogram_options(result.table["수익률"])).classes("w-full dashboard-chart")
            counts, edges = _period_distribution(result.table["수익률"])
            ranges = pd.DataFrame({
                "수익률 구간": [f"{left:.0f}% ~ {right:.0f}%" for left, right in zip(edges[:-1], edges[1:])],
                "발생 횟수": counts.astype(int),
            })
            with ui.expansion("수익률 구간별 빈도표", icon="table_rows").classes("w-full"):
                _data_table(ranges, pagination=20)
        with ui.tab_panel(heatmap_tab):
            ui.echart(_heatmap_options(result.table)).classes("w-full dashboard-chart")
            ui.label("초록색은 상승, 빨간색은 하락이며 색이 진할수록 절대 수익률이 큽니다.").classes("status-text")
        with ui.tab_panel(mdd_tab):
            ui.echart(_line_chart(drawdowns, percent_axis=True)).classes("w-full dashboard-chart")
        with ui.tab_panel(detail_tab):
            _data_table(result.table, pagination=20)
        with ui.tab_panel(download_tab):
            csv = result.table.to_csv(index=False).encode("utf-8-sig")
            excel = _excel_bytes(result.series, result.table, table_sheet="주기별 수익률")
            png = _periodic_png(result)
            with ui.row().classes("gap-3"):
                ui.button("CSV 다운로드", icon="download", on_click=lambda: ui.download(csv, "periodic-return.csv"))
                ui.button("Excel 다운로드", icon="download", on_click=lambda: ui.download(excel, "periodic-return.xlsx"))
                ui.button("PNG 보고서", icon="image", on_click=lambda: ui.download(png, "periodic-return-report.png"))


def render_specialized_result(result) -> bool:
    if result.title == "상대 수익률 비교":
        render_comparison_result(result)
        return True
    if result.title == "주기별 수익률 분석":
        render_periodic_result(result)
        return True
    return False
