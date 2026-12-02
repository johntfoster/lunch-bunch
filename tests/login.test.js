const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const html = fs.readFileSync(require('node:path').join(__dirname, '../src/index.html'), 'utf8');
const authCode = html.slice(html.indexOf('let authAttempt = 0;'), html.indexOf('\nasync function handleApproval'));
const emailCode = html.slice(html.indexOf('async function emailPasswordSignIn()'), html.indexOf('\nasync function appleSignIn()'));
function startup(options = {}) {
  const nodes = {};
  const calls = { updates: [], voting: 0, groupSelect: 0, optional: 0 };
  let screen;
  let callback;
  const userRef = {
    set: async () => { if (options.writeError) throw { code: options.writeError }; },
    get: async () => ({ data: () => ({ selectedGroup: options.savedGroup }) }),
    update: async data => calls.updates.push(data)
  };
  const groupRef = {
    get: async () => { if (options.groupError) throw { code: options.groupError }; return { exists: options.groupExists !== false, data: () => ({ managers: [] }) }; },
    collection: name => ({ doc: () => ({ get: async () => ({ exists: name === 'members' ? !!options.member : !!options.pending }) }) })
  };
  const context = vm.createContext({
    currentUser: null, currentGroup: null,
    document: { getElementById: id => nodes[id] ||= {} },
    db: { collection: name => ({ doc: () => name === 'users' ? userRef : groupRef }) },
    firebase: { firestore: { FieldValue: { serverTimestamp: () => 'timestamp', delete: () => 'delete' } } },
    auth: { onAuthStateChanged: fn => callback = fn },
    navigateToScreen: id => screen = id, stopGroupListeners: () => {},
    loadVotingScreen: async () => { calls.voting++; },
    initGroupSelectScreen: async () => { calls.groupSelect++; },
    showPendingState: () => {},
    loadNotifPrefs: () => { calls.optional++; }, initPushNotifications: () => {}, loadPaywallPackages: () => {},
    window: { location: { search: '' } }, URLSearchParams, console: { error: () => {} },
    setTimeout, clearTimeout, showToast: () => {}
  });
  vm.runInContext(authCode, context);
  return { context, nodes, calls, get screen() { return screen; }, run: user => callback(user) };
}
const user = { uid: 'reviewer-id', email: 'reviewer@example.test' };

test('profile permission failure gives retry/sign-out instead of stuck login', async () => {
  const app = startup({ writeError: 'permission-denied' });
  await app.run(user);
  assert.equal(app.screen, 'authScreen');
  assert.equal(app.nodes.authRetry.hidden, false);
  assert.match(app.nodes.authStatus.textContent, /could not open/);
});

test('network failure preserves selected group and offers retry', async () => {
  const app = startup({ savedGroup: 'demo', groupError: 'unavailable' });
  await app.run(user);
  assert.equal(app.screen, 'authScreen');
  assert.equal(app.calls.updates.length, 0);
  assert.equal(app.nodes.authRetry.hidden, false);
});

test('existing reviewer membership opens voting without approval', async () => {
  const app = startup({ savedGroup: 'demo', member: true });
  await app.run(user);
  assert.equal(app.calls.voting, 1);
  assert.equal(app.context.currentGroup, 'demo');
  assert.equal(app.calls.optional, 1);
});

test('confirmed stale group is cleared and group selector opens', async () => {
  const app = startup({ savedGroup: 'removed', groupExists: false });
  await app.run(user);
  assert.equal(app.screen, 'groupScreen');
  assert.equal(app.calls.updates.length, 1);
  assert.equal(app.calls.groupSelect, 1);
});

test('logout invalidates pending profile startup', async () => {
  const app = startup();
  const signedIn = app.run(user);
  await app.run(null);
  await signedIn;
  assert.equal(app.screen, 'loginScreen');
  assert.equal(app.calls.groupSelect, 0);
  assert.equal(app.context.currentUser, null);
});

test('startup operations time out and can be retried', async () => {
  const app = startup();
  app.context.setTimeout = fn => setTimeout(fn, 1);
  await assert.rejects(vm.runInContext('withStartupTimeout(new Promise(() => {}))', app.context), /Connection timed out/);
});

test('email login prevents duplicate requests and exposes persistent network error', async () => {
  const nodes = {
    emailSignInAddress: { value: '  reviewer@example.test ' },
    emailSignInPassword: { value: 'not-a-real-password' },
    emailSignInSubmit: { disabled: false }, emailSignInError: {}
  };
  let reject;
  let count = 0;
  const context = vm.createContext({ document: { getElementById: id => nodes[id] }, console: { error: () => {} }, auth: {
    signInWithEmailAndPassword: (email) => { count++; assert.equal(email, 'reviewer@example.test'); return new Promise((_, fail) => reject = fail); }
  } });
  vm.runInContext(emailCode, context);
  const first = vm.runInContext('emailPasswordSignIn()', context);
  await vm.runInContext('emailPasswordSignIn()', context);
  assert.equal(count, 1);
  reject({ code: 'auth/network-request-failed' });
  await first;
  assert.match(nodes.emailSignInError.textContent, /Unable to connect/);
  assert.equal(nodes.emailSignInSubmit.disabled, false);
});

test('all inline app JavaScript parses', () => {
  for (const match of html.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/g)) new vm.Script(match[1]);
});

test('ordinary reviewer member can open an older group without writing manager settings', async () => {
  let writes = 0;
  let opened = false;
  const context = vm.createContext({
    currentUser: user, currentGroup: 'demo', groupSettings: {}, votingStatusInterval: null,
    document: { getElementById: () => ({}) },
    db: { collection: () => ({ doc: () => ({
      get: async () => ({ exists: true, data: () => ({ restaurants: [], managers: ['manager@example.test'] }) }),
      update: async () => { writes++; throw new Error('permission-denied'); }
    }) }) },
    navigateToScreen: () => {}, getCSTDateString: () => '2026-12-02', formatDate: x => x,
    isManager: () => false, loadWinCounts: async () => {},
    switchTab: () => { opened = true; }, listenToBallots: () => {}, listenToMembership: () => {},
    updateVotingStatus: () => {}, setInterval: () => {}
  });
  vm.runInContext(html.slice(html.indexOf('async function loadVotingScreen('), html.indexOf('// Listen for membership changes')), context);
  await vm.runInContext('loadVotingScreen()', context);
  assert.equal(writes, 0);
  assert.equal(opened, true);
});


test('session cleanup stops all group listeners and status timer', () => {
  const calls = [];
  const context = vm.createContext({
    ballotUnsubscribe: () => calls.push('ballots'), extrasUnsubscribe: () => calls.push('extras'),
    membershipUnsubscribe: () => calls.push('membership'), votingStatusInterval: 42,
    clearInterval: id => calls.push(id)
  });
  vm.runInContext(html.slice(html.indexOf('function stopGroupListeners()'), html.indexOf('function logout()')), context);
  vm.runInContext('stopGroupListeners(); stopGroupListeners();', context);
  assert.deepEqual(calls, ['ballots', 'extras', 'membership', 42]);
  assert.equal(context.membershipUnsubscribe, null);
});
