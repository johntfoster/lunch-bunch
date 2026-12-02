// Browser-only layout/accessibility check; no Firebase, production data or credentials.
const { chromium } = require('playwright-core');
const fs = require('node:fs');
const assert = require('node:assert/strict');
(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.CHROME_PATH || '/usr/bin/google-chrome',
    headless: true, args: ['--no-sandbox']
  });
  try {
    for (const viewport of [{ width: 320, height: 568 }, { width: 375, height: 400 }, { width: 667, height: 375 }, { width: 1024, height: 768 }]) {
      const page = await browser.newPage({ viewport });
      // Strip scripts and external fonts: this test intentionally measures the shipped HTML/CSS only.
      const html = fs.readFileSync('src/index.html', 'utf8')
        .replace(/<script\b[^>]*>[\s\S]*?<\/script>/g, '')
        .replace(/^.*@import.*$/gm, '');
      await page.setContent(html);
      await page.evaluate(() => {
        document.querySelectorAll('.screen').forEach(el => el.classList.remove('active'));
        document.querySelector('#loginScreen').classList.add('active');
        document.querySelector('#emailSignInForm').classList.add('active');
      });
      const metrics = await page.locator('#loginScreen').evaluate(el => ({
        screenTop: el.getBoundingClientRect().top,
        logoTop: document.querySelector('.login-logo').getBoundingClientRect().top,
        scrollWidth: el.scrollWidth, clientWidth: el.clientWidth
      }));
      assert.ok(metrics.logoTop >= metrics.screenTop, `unreachable login header: ${JSON.stringify(viewport)}`);
      assert.ok(metrics.scrollWidth <= metrics.clientWidth, 'horizontal overflow');
      for (const selector of ['.login-btn-apple', '.login-btn-google', '#emailSignInAddress', '#emailSignInPassword', '#emailSignInSubmit']) {
        await page.locator(selector).scrollIntoViewIfNeeded();
        const visible = await page.locator(selector).evaluate(el => {
          const rect = el.getBoundingClientRect();
          const screen = document.querySelector('#loginScreen').getBoundingClientRect();
          return rect.top >= screen.top && rect.bottom <= screen.bottom;
        });
        assert.ok(visible, `unreachable ${selector} at ${JSON.stringify(viewport)}`);
      }
      assert.equal(await page.locator('#emailSignInForm').evaluate(el => el.tagName), 'FORM');
      assert.equal(await page.locator('#emailSignInError').getAttribute('role'), 'alert');
      if (viewport.width === 375) await page.screenshot({ path: process.env.LOGIN_SCREENSHOT || '/tmp/lunch-bunch-login-375x400.png' });
      console.log(`PASS login controls reachable at ${viewport.width}×${viewport.height}`);
      await page.close();
    }
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
