// Isolated UI regression: serves the real template/assets with synthetic stock data.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const root = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(root, 'templates/dashboards/sqe/estoque.html'), 'utf8');
const content = source.split('{% block content %}')[1].split('{% endblock %}')[0];
const scripts = source.split('{% block scripts %}')[1].split('{% endblock %}')[0];
const html = `<!doctype html><html data-theme="light"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<script src="https://cdn.tailwindcss.com"></script>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/daisyui@4.12.10/dist/full.min.css">
<link rel="stylesheet" href="https://fonts.googleapis.com/icon?family=Material+Icons">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.3/font/bootstrap-icons.css">
<style>body{font-family:Arial,sans-serif;margin:0}main{max-width:1500px;margin:auto}</style>
</head><body><main>${content}</main>${scripts}</body></html>`
  .replace(/\{\{ url_for\('static', filename='([^']+)'\) \}\}/g, '/static/$1')
  .replace(/\{\{ url_for\('main.sq_dashboards_estoque_data'\) \}\}/g, '/data')
  .replace(/\{\{ url_for\('main.sq_dashboards_estoque_export'\) \}\}/g, '/export');
const items = Array.from({length: 65}, (_, i) => ({id: i + 1, bqr: `CH-BQRC-${i + 1}-26`,
  origem: i % 2 ? 'NACIONAL' : 'REPOSICAO', part_number: `PN-${i}`, part_name: `Conjunto de montagem ${i}`,
  qtde: i + 1, aging_days: i * 2, aging_bucket: i > 30 ? '61 a 90 Dias' : '0 a 30 Dias',
  grupo_aging: "ID's", validacao: 'OK', status_ap: 'ENVIADO', status_label: 'Ativo',
  modelo: 'T1E', marca: 'Chery', coletado: 'SIM', data_coleta: '2026-09-01', endereco: 'A-01',
  control_group: 'reposicao_chery', entry_month: '2026-09'}));
let exportRequests = 0;
const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://localhost');
  if (url.pathname === '/data') { res.setHeader('Content-Type', 'application/json'); return res.end(JSON.stringify({items, generated_at:'2026-09-22 10:00'})); }
  if (url.pathname === '/export') { exportRequests++; return res.end('fixture'); }
  if (url.pathname.startsWith('/static/')) {
    const file = path.join(root, url.pathname);
    res.setHeader('Content-Type', file.endsWith('.css') ? 'text/css' : 'text/javascript');
    return res.end(fs.readFileSync(file));
  }
  res.setHeader('Content-Type', 'text/html'); res.end(html);
});
(async () => {
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  let browser;
  try {
    browser = await chromium.launch({channel:'chrome', headless:true});
    for (const width of [1440, 768, 390]) {
      const page = await browser.newPage({viewport:{width,height:1000}});
      const errors = [];
      page.on('pageerror', e => errors.push(e.message));
      await page.goto(`http://127.0.0.1:${server.address().port}`, {waitUntil:'networkidle'});
      await page.waitForFunction(() => document.querySelector('#estoque-card-total-ids').textContent === '65');
      assert.equal(await page.locator('.stock-metric:visible').count(), 4);
      assert.equal(await page.locator('.stock-critical-item').count(), 5);
      await page.locator('#estoque-view-critical').click();
      assert.equal(await page.locator('[data-carousel-dot="3"]').getAttribute('aria-selected'), 'true');
      assert.equal(await page.locator('[data-quick-filter="critical"]').getAttribute('aria-pressed'), 'true');
      await page.locator('#estoque-dashboard-clear-all').click();
      for (let index = 0; index < 4; index++) {
        await page.locator(`[data-carousel-dot="${index}"]`).click();
        assert.equal(await page.locator('[data-carousel-slide]:visible').count(), 1);
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), true, `Overflow: ${width}, slide ${index}`);
      }
      await page.locator('#estoque-page-next').click();
      assert.match(await page.locator('#estoque-page-info').innerText(), /2/);
      await page.locator('#estoque-table-search').fill('PN-64');
      await page.waitForFunction(() => document.querySelectorAll('#estoque-dashboard-tbody tr').length === 1);
      assert.match(await page.locator('#estoque-dashboard-tbody').innerText(), /PN-64/);
      await page.locator('#estoque-dashboard-export').click();
      await page.locator('#estoque-filter-panel-toggle').click();
      assert.equal(await page.locator('#estoque-filter-panel').isVisible(), true);
      await page.locator('#estoque-filter-origin').selectOption({label:'NACIONAL'});
      await page.locator('#estoque-dashboard-clear-all').click();
      await page.locator('#estoque-filter-panel-toggle').click();
      await page.locator('[data-carousel-dot="2"]').click();
      await page.locator('#estoque-control-month').fill('2026-09');
      await page.locator('#estoque-control-month').dispatchEvent('change');
      assert.equal(await page.locator('.stock-monthly-control').count(), 8);
      assert.match(await page.locator('#estoque-monthly-summary').innerText(), /2.145 entradas/);
      await page.locator('#estoque-month-prev').click();
      assert.match(await page.locator('#estoque-monthly-summary').innerText(), /0 entradas/);
      await page.locator('[data-carousel-dot="1"]').click();
      await page.waitForFunction(() => { const c = document.querySelector('#estoque-pareto-chart'); return c.width > 0 && c.height > 0; });
      await page.locator('[data-carousel-dot="1"]').focus();
      await page.keyboard.press('ArrowRight');
      assert.equal(await page.locator('[data-carousel-dot="2"]').getAttribute('aria-selected'), 'true');
      await page.keyboard.press('ArrowLeft');
      await page.waitForFunction(() => {
        const canvas = document.querySelector('#estoque-pareto-chart');
        return canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data.some((v, i) => i % 4 === 3 && v > 0);
      });
      await page.screenshot({path:path.join(process.env.TEMP || '/tmp', `qapp-stock-distribution-${width}.png`), fullPage:true});
      await page.locator('[data-carousel-dot="0"]').click();
      await page.waitForFunction(() => {
        const c = document.querySelector('#estoque-aging-chart');
        return c.width > 0 && c.height > 0 && c.getContext('2d').getImageData(0,0,c.width,c.height).data.some((v,i)=>i%4===3&&v>0);
      });
      await page.screenshot({path:path.join(process.env.TEMP || '/tmp', `qapp-stock-${width}.png`), fullPage:true});
      await page.route('**/data', route => route.fulfill({json:{items:[]}}));
      await page.locator('#estoque-dashboard-refresh').click();
      await page.waitForFunction(() => document.querySelector('#estoque-card-total-ids').textContent === '0');
      assert.match(await page.locator('#estoque-critical-list').innerText(), /Nenhum ID/);
      assert.equal(await page.locator('#estoque-view-critical').isDisabled(), true);
      await page.unroute('**/data');
      await page.route('**/data', route => route.fulfill({status:500,json:{error:'Falha simulada'}}));
      await page.locator('#estoque-dashboard-refresh').click();
      await page.waitForFunction(() => document.querySelector('#sqe-estoque-dashboard-root').dataset.loadState === 'error');
      assert.match(await page.locator('#estoque-dashboard-status').innerText(), /Falha simulada/);
      await page.unroute('**/data');
      await page.locator('#estoque-dashboard-refresh').click();
      await page.waitForFunction(() => document.querySelector('#estoque-card-total-ids').textContent === '65');
      assert.deepEqual(errors, []);
      await page.close();
    }
    assert.equal(exportRequests, 3);
    console.log('PASS: desktop/tablet/mobile, four views, critical drilldown, filters, monthly controls, pagination, search, export request, keyboard, charts, empty/error/retry and overflow.');
  } finally { await browser?.close(); server.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
