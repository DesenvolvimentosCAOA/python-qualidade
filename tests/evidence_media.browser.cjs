// Run with node and a Playwright module path as the first argument.
const { chromium } = require(process.argv[2] || 'playwright');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

const script = fs.readFileSync(path.join(__dirname, '../static/js/evidence_media.js'));
const png = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Y9Zl1sAAAAASUVORK5CYII=', 'base64');
let active = 0, peak = 0, images = 0, videos = 0, aborted = 0;
const server = http.createServer((req, res) => {
  if (req.url === '/loader.js') { res.setHeader('Content-Type', 'text/javascript'); res.end(script); return; }
  if (req.url.startsWith('/image')) {
    images++; active++; peak = Math.max(peak, active);
    let done = false;
    res.on('close', () => { active--; if (!done) aborted++; });
    setTimeout(() => { done = true; res.setHeader('Content-Type', 'image/png'); res.end(png); }, 350);
    return;
  }
  if (req.url.startsWith('/video')) { videos++; res.setHeader('Content-Type', 'video/mp4'); res.end('test-video'); return; }
  res.setHeader('Content-Type', 'text/html');
  res.end(`<!doctype html><style>.hidden{display:none}img,video{width:80px;height:80px}.media{position:relative;display:inline-block}button{position:absolute;inset:0}</style>
    <div id="gallery" class="hidden">
      ${Array.from({length:8}, (_, i) => `<img data-evidence-src="/image${i}" alt="image ${i}">`).join('')}
      <div class="media"><video data-evidence-src="/video1" controls preload="none"></video><button data-evidence-play>Play</button></div>
      <div style="height:2400px"></div><img id="far" data-evidence-src="/image-far">
    </div><script src="/loader.js"></script>`);
});

(async () => {
  let browser;
  try {
    await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
    browser = await chromium.launch({ channel: 'chrome', headless: true });
    const page = await browser.newPage({ viewport: { width: 1280, height: 720 } });
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(`http://127.0.0.1:${server.address().port}`);
    await page.waitForTimeout(450);
    assert.equal(images, 0, 'hidden gallery must not fetch images');
    assert.equal(videos, 0, 'videos must not preload');
    await page.locator('#gallery').evaluate(node => node.classList.remove('hidden'));
    await page.waitForFunction(() => document.querySelectorAll('img[src^="blob:"]').length === 8);
    assert.equal(images, 8, 'offscreen image must remain unloaded');
    assert.ok(peak <= 2, `image concurrency was ${peak}`);
    assert.equal(videos, 0);
    await page.locator('[data-evidence-play]').click();
    await page.waitForFunction(() => document.querySelector('video').hasAttribute('src'));
    await page.waitForTimeout(250);
    assert.ok(videos > 0, 'click must request the video');
    await page.locator('#gallery').evaluate(node => node.classList.add('hidden'));
    await page.waitForFunction(() => !document.querySelector('video').hasAttribute('src'));
    await page.locator('#gallery').evaluate(node => node.classList.remove('hidden'));
    await page.locator('#far').scrollIntoViewIfNeeded();
    await page.waitForTimeout(100);
    await page.locator('#gallery').evaluate(node => node.replaceChildren());
    await page.waitForTimeout(450);
    assert.ok(aborted > 0, 'removing gallery must cancel pending images');
    assert.deepEqual(errors, []);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.reload();
    const before = images;
    await page.waitForTimeout(400);
    assert.equal(images, before, 'mobile hidden gallery must remain idle');
    await page.locator('#gallery').evaluate(node => node.classList.remove('hidden'));
    await page.waitForFunction(() => document.querySelectorAll('img[src^="blob:"]').length === 8);
    assert.ok(peak <= 2);
    console.log(JSON.stringify({ result: 'PASS', peakImageRequests: peak, videosOnlyAfterClick: true, cancelledImages: aborted, desktopAndMobile: true }));
  } finally {
    if (browser) await browser.close();
    server.closeAllConnections();
    await new Promise(resolve => server.close(resolve));
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
