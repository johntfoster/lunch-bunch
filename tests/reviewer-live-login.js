// Manual protected live demo check. Never run with real customer credentials.
// No votes, purchases, approval requests, screenshots, traces or emails are made.
const { chromium } = require('playwright-core');
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
let stage = 'configuration';
(async () => {
  const managerPassword = process.env.ASC_REVIEWER_PASSWORD;
  const memberPassword = process.env.ASC_REVIEWER_MEMBER_PASSWORD;
  assert.ok(managerPassword && memberPassword);
  const root = path.resolve('src');
  const server = http.createServer((req, res) => {
    const filename = path.resolve(root, '.' + new URL(req.url, 'http://localhost').pathname.replace(/\/$/, '/index.html'));
    if (!filename.startsWith(root + path.sep)) { res.writeHead(403); return res.end(); }
    const types = { '.html': 'text/html', '.png': 'image/png', '.js': 'text/javascript', '.css': 'text/css' };
    fs.readFile(filename, (error, content) => {
      res.writeHead(error ? 404 : 200, { 'Content-Type': types[path.extname(filename)] || 'application/octet-stream' });
      res.end(error ? '' : content);
    });
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  let browser;
  try {
    browser = await chromium.launch({ executablePath: process.env.CHROME_PATH, headless: true, args: ['--no-sandbox'] });
    for (const role of [
      { label: 'manager', email: 'lunchbunchappreview@gmail.com', password: managerPassword, manager: true, viewport: { width: 375, height: 812 } },
      { label: 'member', email: 'lunchbunchappreview+member@gmail.com', password: memberPassword, manager: false, viewport: { width: 834, height: 1194 } }
    ]) {
      const context = await browser.newContext({ viewport: role.viewport });
      const page = await context.newPage();
      page.setDefaultTimeout(30000);
      const pageErrors = [];
      page.on('pageerror', () => pageErrors.push(true));
      stage = role.label + '_login';
      await page.goto(`http://127.0.0.1:${server.address().port}/`);
      await page.locator('#loginScreen.active').waitFor();
      await page.locator('#emailSignInToggle').click();
      await page.locator('#emailSignInAddress').fill(role.email);
      await page.locator('#emailSignInPassword').fill(role.password);
      await page.locator('#emailSignInPassword').press('Enter');
      await page.locator('#votingScreen.active').waitFor({ timeout: 60000 });
      assert.equal(await page.locator('#groupNameDisplay').textContent(), 'App Review Demo');
      stage = role.label + '_settings';
      await page.evaluate(() => openSettings());
      await page.locator('#settingsOverlay.show').waitFor();
      assert.equal(await page.locator('#managerSettings').isVisible(), role.manager);
      assert.equal(await page.evaluate(() => isManager()), role.manager);
      await page.evaluate(() => closeSettings());
      stage = role.label + '_logout';
      await page.evaluate(() => logout());
      await page.locator('#loginScreen.active').waitFor();
      stage = role.label + '_relogin';
      // Fresh app context proved the first login; this additionally checks re-login.
      if (!await page.locator('#emailSignInAddress').isVisible()) await page.locator('#emailSignInToggle').click();
      await page.locator('#emailSignInAddress').fill(role.email);
      await page.locator('#emailSignInPassword').fill(role.password);
      await page.locator('#emailSignInPassword').press('Enter');
      await page.locator('#votingScreen.active').waitFor({ timeout: 60000 });
      assert.equal(await page.locator('#groupNameDisplay').textContent(), 'App Review Demo');
      assert.equal(pageErrors.length, 0);
      await page.evaluate(() => logout());
      await page.locator('#loginScreen.active').waitFor();
      await context.close();
      console.log(JSON.stringify({ role: role.label, live_email_login: true, correct_demo: true, expected_settings_role: true, logout_relogin: true, no_page_errors: true }));
    }
  } finally {
    if (browser) await browser.close();
    await new Promise(resolve => server.close(resolve));
  }
})().catch(() => {
  // Raw browser errors can contain private input values; report only a fixed stage.
  console.error(JSON.stringify({ live_browser_acceptance: false, stage }));
  process.exitCode = 1;
});
