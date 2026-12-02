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
      if (viewport.width === 375) {
        await page.screenshot({ path: process.env.LOGIN_SCREENSHOT || '/tmp/lunch-bunch-login-375x400.png' });
        const source = fs.readFileSync('src/index.html', 'utf8');
        await page.evaluate(() => {
          window.emailRequests = 0;
          window.auth = { signInWithEmailAndPassword: async () => {
            window.emailRequests++;
            throw { code: 'auth/network-request-failed' };
          } };
        });
        await page.addScriptTag({ content: source.slice(source.indexOf('async function emailPasswordSignIn()'), source.indexOf('\nasync function appleSignIn()')) });
        await page.locator('#emailSignInAddress').fill('reviewer@example.test');
        await page.locator('#emailSignInPassword').fill('not-a-real-password');
        await page.locator('#emailSignInPassword').press('Enter');
        await page.waitForFunction(() => document.querySelector('#emailSignInError').textContent.includes('Unable to connect'));
        assert.equal(await page.evaluate(() => window.emailRequests), 1);
        assert.equal(await page.locator('#emailSignInSubmit').isEnabled(), true);
        console.log('PASS email keyboard submit and persistent network feedback in browser');
      }
      console.log(`PASS login controls reachable at ${viewport.width}×${viewport.height}`);
      await page.close();
    }
    // Execute the entire shipped app against a local SDK fixture, not production.
    const app = await browser.newPage({ viewport: { width: 375, height: 812 } });
    const errors = [];
    app.on('pageerror', error => errors.push(error.message));
    const fixture = fs.readFileSync('tests/firebase-browser-fixture.js', 'utf8');
    let injected = false;
    const appHtml = fs.readFileSync('src/index.html', 'utf8').replace(/^.*@import.*$/gm, '')
      .replace(/<script src="https:\/\/www\.gstatic\.com[^>]+><\/script>/g, () => {
        if (injected) return '';
        injected = true;
        return '<script>' + fixture + '</script>';
      });
    await app.setContent(appHtml);
    await app.waitForSelector('#loginScreen.active');
    await app.locator('#emailSignInToggle').click();
    await app.locator('#emailSignInAddress').fill('reviewer@example.test');
    await app.locator('#emailSignInPassword').fill('fixture-password');
    await app.locator('#emailSignInPassword').press('Enter');
    await app.waitForSelector('#votingScreen.active');
    assert.equal(await app.locator('#groupNameDisplay').textContent(), 'Fixture Demo Group');
    await app.evaluate(() => logout());
    await app.waitForSelector('#loginScreen.active');
    await app.evaluate(() => { window.fixtureProfileFailure = true; });
    await app.locator('#emailSignInPassword').fill('fixture-password');
    await app.locator('#emailSignInSubmit').click();
    await app.waitForSelector('#authScreen.active #authRetry:visible');
    assert.match(await app.locator('#authStatus').textContent(), /could not open/);
    await app.evaluate(() => { window.fixtureProfileFailure = false; });
    await app.locator('#authRetry').click();
    await app.waitForSelector('#votingScreen.active');
    assert.deepEqual(errors, []);
    console.log('PASS full app fixture: reviewer voting, sign-out, profile failure and retry; no page errors');
    await app.close();
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode = 1; });
