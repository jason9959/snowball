import { expect, test } from '@playwright/test';

const snowballRoutes = [
  ['/', 'Snowball 기능'],
  ['/backtest', '백테스팅'],
  ['/mix-backtest', '포트폴리오 혼합 백테스트'],
  ['/accounts', '투자 계좌 현황'],
  ['/split-trading', '분할매수'],
  ['/infinite-split-trading', '분할 무한매수'],
  ['/multi-split-trading', '다종목 분할매수'],
  ['/multi-infinite-split-trading', '다종목 분할 무한매수'],
];

const functionRoutes = [
  ['return_comparison', '1. 상대 수익률 비교'],
  ['periodic_returns', '2. 주기별 수익률 분석'],
  ['portfolio_backtest', '3. 정적 포트폴리오 백테스트'],
  ['dynamic_portfolio', '4. 동적 포트폴리오 백테스트'],
  ['allocation_sweep', '5. 비율별 리밸런싱 분석'],
  ['monte_carlo_normal', '6. 정규분포 몬테카를로'],
  ['monte_carlo_bootstrap', '7. Bootstrap 몬테카를로'],
  ['inflation_compass', '8. 인플레이션 나침반'],
  ['dollar_compass', '9. 달러 환율 나침반'],
  ['financial_dashboard', '10. 기업 재무 대시보드'],
  ['moving_average', '11. 이동평균 투자전략'],
  ['laoer_infinite', '12. 라오어 무한매수법'],
  ['real_estate_vs_stock', '13. 부동산 vs 주식 투자'],
  ['fear_greed_rebalance', '14. 공포·탐욕 지수 리밸런싱'],
  ['reb_statistics', '15. 한국부동산원 부동산 통계'],
];

function browserErrors(page) {
  const errors = [];
  page.on('pageerror', error => errors.push(`pageerror: ${error.message}`));
  page.on('console', message => {
    if (message.type() === 'error') errors.push(`console: ${message.text()}`);
  });
  page.on('response', response => {
    if (response.status() >= 500) {
      errors.push(`http ${response.status()}: ${response.url()}`);
    }
  });
  return errors;
}

async function expectHealthyPage(page, route, heading) {
  const errors = browserErrors(page);
  const response = await page.goto(route, { waitUntil: 'domcontentloaded' });
  expect(response, `${route} did not return a document response`).not.toBeNull();
  expect(response.status(), `${route} returned ${response.status()}`).toBeLessThan(500);
  await expect(page.getByText(heading, { exact: true }).first()).toBeVisible();
  await expect(page.locator('body')).not.toContainText('Server error');
  await expect(page.locator('body')).not.toContainText('Type is not JSON serializable');
  await page.waitForTimeout(500);
  expect(errors, `${route} browser errors:\n${errors.join('\n')}`).toEqual([]);
}

test.describe('Snowball routes', () => {
  for (const [route, heading] of snowballRoutes) {
    test(`${route} opens without browser or server errors`, async ({ page }) => {
      await expectHealthyPage(page, route, heading);
    });
  }
});

test.describe('Functions routes', () => {
  for (const [feature, heading] of functionRoutes) {
    test(`${feature} opens with its calculation form`, async ({ page }) => {
      await expectHealthyPage(page, `/functions/${feature}`, heading);
      await expect(page.getByRole('button', { name: /계산 실행/ })).toBeVisible();
    });
  }
});

test('unknown Functions feature shows a controlled empty state', async ({ page }) => {
  const response = await page.goto('/functions/not-a-feature', { waitUntil: 'domcontentloaded' });
  expect(response.status()).toBeLessThan(500);
  await expect(page.getByText('알 수 없는 기능입니다.', { exact: true })).toBeVisible();
});

test('Snowball 1 exposes BIL cash replacement for defense cash switch', async ({ page }) => {
  await page.goto('/backtest', { waitUntil: 'domcontentloaded' });
  await page.getByText('전략 조건 편집', { exact: true }).click();
  const defenseMode = page.getByLabel('선택 방식').nth(1);
  await defenseMode.click();
  await page.getByRole('option', { name: '상대 & 절대 모멘텀 + 현금 스위치', exact: true }).click();
  await expect(page.getByText('투자자산과 동일 모멘텀 사용', { exact: true })).toBeVisible();
  await expect(page.getByText('현금을 BIL로 대체', { exact: true })).toBeVisible();
});

test.describe('offline calculation and result lifecycle', () => {
  test.skip(Boolean(process.env.SMOKE_BASE_URL), 'fixed fixtures are available on the local test server only');

  test('Snowball results switch between return, MDD, monthly, and rebalance panels', async ({ page }) => {
    await page.goto('/__smoke__/backtest-result', { waitUntil: 'domcontentloaded' });
    const returnsTab = page.getByRole('tab', { name: '수익률 차트', exact: true });
    await expect(returnsTab).toHaveAttribute('aria-selected', 'true');
    await expect(page.locator('.dashboard-chart canvas, .dashboard-chart svg').first()).toBeVisible();
    const mddTab = page.getByRole('tab', { name: 'MDD', exact: true });
    await mddTab.click();
    await expect(mddTab).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByText('MDD(최대 낙폭) 추이', { exact: true })).toBeVisible();
    await expect(page.locator('.dashboard-chart canvas, .dashboard-chart svg').first()).toBeVisible();

    const monthlyTab = page.getByRole('tab', { name: '월별 수익률', exact: true });
    await monthlyTab.click();
    await expect(monthlyTab).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByText('월별 수익률 분포', { exact: true })).toBeVisible();

    const historyTab = page.getByRole('tab', { name: '리밸런싱', exact: true });
    await historyTab.click();
    await expect(historyTab).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByRole('columnheader', { name: '선택된 종목', exact: true })).toBeVisible();

    const decisionsTab = page.getByRole('tab', { name: '판단 원시값', exact: true });
    await decisionsTab.click();
    await expect(page.getByText('판단 원시값이 없습니다.', { exact: true })).toBeVisible();

    const dataTab = page.getByRole('tab', { name: '데이터', exact: true });
    await dataTab.click();
    await expect(page.getByText('이번 실행에 사용된 데이터 버전', { exact: true })).toBeVisible();

    const settingsTab = page.getByRole('tab', { name: '적용 설정', exact: true });
    await settingsTab.click();
    await expect(page.locator('.snapshot-code')).toContainText('fixture');
  });

  async function runCalculation(page, expectedTitle, timeout = 30_000) {
    await page.getByRole('button', { name: /계산 실행/ }).click();
    await expect(page.getByText('계산이 완료되었습니다.', { exact: true })).toBeVisible({ timeout });
    await expect(page.getByText(expectedTitle, { exact: true }).last()).toBeVisible();
  }

  async function expectRestoredResult(page, expectedTitle) {
    await page.reload({ waitUntil: 'domcontentloaded' });
    await expect(page.getByText('직전 계산 결과를 복원했습니다.', { exact: true })).toBeVisible();
    await expect(page.getByText(expectedTitle, { exact: true }).last()).toBeVisible();
  }

  async function addTicker(page, pickerLabel, ticker) {
    await page.getByLabel(`${pickerLabel} 검색`).fill(ticker);
    await expect(page.getByText('1개 후보를 찾았습니다.', { exact: true })).toBeVisible();
    await page.getByRole('button', { name: /^추가$/ }).click();
    await expect(page.getByText(new RegExp(`^${ticker}을 추가했습니다`))).toBeVisible();
    await expect(page.locator('.ticker-list-label').filter({ hasText: ticker })).toBeVisible();
  }

  async function expectChartAndMdd(page, chartName = /^차트$/) {
    const chartTab = page.getByRole('tab', { name: chartName });
    const mddTab = page.getByRole('tab', { name: /^MDD/ });
    await expect(chartTab).toBeVisible();
    await expect(mddTab).toBeVisible();
    await expect(page.locator('.dashboard-chart canvas, .dashboard-chart svg').first()).toBeVisible();
    await mddTab.click();
    await expect(mddTab).toHaveAttribute('aria-selected', 'true');
    await expect(page.locator('.q-tab-panel:not([style*="display: none"]) .dashboard-chart canvas, .q-tab-panel:not([style*="display: none"]) .dashboard-chart svg').first()).toBeVisible();
  }

  test('relative return compares multiple selected tickers and restores the result', async ({ page }) => {
    await page.goto('/functions/return_comparison', { waitUntil: 'domcontentloaded' });
    await addTicker(page, '비교 종목', 'SPY');
    await addTicker(page, '비교 종목', 'QQQ');
    await runCalculation(page, '상대 수익률 비교');

    await expect(page.getByText('2개', { exact: true })).toBeVisible();
    await expect(page.locator('.dashboard-chart canvas, .dashboard-chart svg').first()).toBeVisible();
    await expectRestoredResult(page, '상대 수익률 비교');
  });

  test('periodic return renders price, MDD, and restores the result', async ({ page }) => {
    await page.goto('/functions/periodic_returns', { waitUntil: 'domcontentloaded' });
    await runCalculation(page, '주기별 수익률 분석');

    const priceTab = page.getByRole('tab', { name: /가격 추이/ });
    const mddTab = page.getByRole('tab', { name: /^MDD/ });
    await expect(priceTab).toBeVisible();
    await expect(mddTab).toBeVisible();
    await expect(page.locator('.dashboard-chart canvas, .dashboard-chart svg').first()).toBeVisible();

    await mddTab.click();
    await expect(mddTab).toHaveAttribute('aria-selected', 'true');
    await expect(page.locator('.q-tab-panel:not([style*="display: none"]) .dashboard-chart canvas, .q-tab-panel:not([style*="display: none"]) .dashboard-chart svg').first()).toBeVisible();

    await expectRestoredResult(page, '주기별 수익률 분석');
    await expect(page.getByRole('tab', { name: /가격 추이/ })).toBeVisible();
    await expect(page.getByRole('tab', { name: /^MDD/ })).toBeVisible();
  });

  test('allocation sweep calculates every combination and restores its table', async ({ page }) => {
    await page.goto('/functions/allocation_sweep', { waitUntil: 'domcontentloaded' });
    await runCalculation(page, '비율별 리밸런싱 분석', 45_000);

    await expect(page.getByText('11개', { exact: true })).toBeVisible();
    const detailTab = page.getByRole('tab', { name: /세부내역/ });
    await detailTab.click();
    await expect(detailTab).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByRole('columnheader', { name: 'SPY 비율', exact: true })).toBeVisible();
    await expect(page.getByRole('columnheader', { name: 'IEF 비율', exact: true })).toBeVisible();

    await expectRestoredResult(page, '비율별 리밸런싱 분석');
    await expect(page.getByText('11개', { exact: true })).toBeVisible();
  });

  test('static portfolio uses weights and VOO benchmark, then restores charts', async ({ page }) => {
    await page.goto('/functions/portfolio_backtest', { waitUntil: 'domcontentloaded' });
    await addTicker(page, '포트폴리오 자산', 'SPY');
    await addTicker(page, '포트폴리오 자산', 'QQQ');
    const weights = page.getByLabel('비중(%)');
    await weights.nth(0).fill('50');
    await weights.nth(1).fill('50');
    await runCalculation(page, '정적 포트폴리오', 45_000);

    await expect(page.getByText('VOO', { exact: true }).last()).toBeVisible();
    await expectChartAndMdd(page);
    await expectRestoredResult(page, '정적 포트폴리오');
    await expect(page.getByRole('tab', { name: /^MDD/ })).toBeVisible();
  });

  for (const [feature, expectedTitle] of [
    ['monte_carlo_normal', '정규분포 몬테카를로'],
    ['monte_carlo_bootstrap', 'Bootstrap 몬테카를로'],
  ]) {
    test(`${feature} renders simulation paths, MDD, and restores the result`, async ({ page }) => {
      await page.goto(`/functions/${feature}`, { waitUntil: 'domcontentloaded' });
      await page.getByLabel('시뮬레이션 수').fill('100');
      await runCalculation(page, expectedTitle, 45_000);

      await expectChartAndMdd(page);

      await expectRestoredResult(page, expectedTitle);
      await expect(page.getByRole('tab', { name: /^차트$/ })).toBeVisible();
      await expect(page.getByRole('tab', { name: /^MDD$/ })).toBeVisible();
    });
  }
});
