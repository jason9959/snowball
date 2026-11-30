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

test.describe('offline calculation and result lifecycle', () => {
  test.skip(Boolean(process.env.SMOKE_BASE_URL), 'fixed fixtures are available on the local test server only');

  test('periodic return renders price, MDD, and restores the result', async ({ page }) => {
    await page.goto('/functions/periodic_returns', { waitUntil: 'domcontentloaded' });
    await page.getByRole('button', { name: /계산 실행/ }).click();
    await expect(page.getByText('계산이 완료되었습니다.', { exact: true })).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText('주기별 수익률 분석', { exact: true }).last()).toBeVisible();

    const priceTab = page.getByRole('tab', { name: /가격 추이/ });
    const mddTab = page.getByRole('tab', { name: /^MDD/ });
    await expect(priceTab).toBeVisible();
    await expect(mddTab).toBeVisible();
    await expect(page.locator('.dashboard-chart canvas, .dashboard-chart svg').first()).toBeVisible();

    await mddTab.click();
    await expect(mddTab).toHaveAttribute('aria-selected', 'true');
    await expect(page.locator('.q-tab-panel:not([style*="display: none"]) .dashboard-chart canvas, .q-tab-panel:not([style*="display: none"]) .dashboard-chart svg').first()).toBeVisible();

    await page.reload({ waitUntil: 'domcontentloaded' });
    await expect(page.getByText('직전 계산 결과를 복원했습니다.', { exact: true })).toBeVisible();
    await expect(page.getByRole('tab', { name: /가격 추이/ })).toBeVisible();
    await expect(page.getByRole('tab', { name: /^MDD/ })).toBeVisible();
  });
});
