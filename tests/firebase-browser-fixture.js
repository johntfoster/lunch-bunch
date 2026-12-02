// Isolated browser fixture: never contacts Firebase or accepts real credentials.
(() => {
  const reviewer = { uid: 'fixture-reviewer', email: 'reviewer@example.test', displayName: 'Test Reviewer' };
  const group = { name: 'Fixture Demo Group', managers: [reviewer.email], restaurants: [{ id: 'taco', name: 'Test Tacos' }], settings: { votingCloseTime: '23:59', timezone: 'America/Chicago' } };
  const snapshot = { docs: [], size: 0, empty: true, forEach: () => {} };
  function ref(path = []) {
    return {
      collection: name => ref([...path, name]), doc: id => ref([...path, id]),
      where() { return this; }, orderBy() { return this; }, limit() { return this; },
      async set() { if (path[0] === 'users' && window.fixtureProfileFailure) throw { code: 'permission-denied' }; },
      async update() {},
      async get() {
        if (path.length % 2) return snapshot;
        return { exists: true, id: path.at(-1), data: () => path[0] === 'users' ? { selectedGroup: 'fixture-demo' } : path.length === 2 ? group : { email: reviewer.email } };
      },
      onSnapshot(callback) { let active = true; this.get().then(value => { if (active) callback(value); }); return () => { active = false; }; }
    };
  }
  let observer;
  const auth = {
    currentUser: null,
    getRedirectResult: async () => ({}),
    onAuthStateChanged(callback) { observer = callback; queueMicrotask(() => observer(null)); },
    async signInWithEmailAndPassword(email, password) {
      if (email !== reviewer.email || password !== 'fixture-password') throw { code: 'auth/invalid-credential' };
      this.currentUser = reviewer;
      await observer(reviewer);
      return { user: reviewer };
    },
    async signOut() { this.currentUser = null; await observer(null); }
  };
  const firestore = () => ref();
  firestore.FieldValue = { serverTimestamp: () => null, delete: () => null };
  window.firebase = { initializeApp() {}, firestore, auth: () => auth };
})();
