import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  cleanRegexList,
  formatCount,
  formatRegexList,
  parseImportDataset,
  parseImportOutputs,
  parseImportPackage,
  parseRegexList,
  scoreCase,
  validateRegexPatterns
} from '../src/evalUtils.js';
import {
  computeWorkspaceFingerprint,
  createIdentityClient,
  generatePkcePair,
  getIdentityConfig,
  validateAvatarBytes
} from '../src/identityClient.js';

test('scoreCase returns score 0 when output is missing or whitespace', () => {
  const res = scoreCase({ id: 'c1', required: ['hello'], forbidden: [], regex: [], forbiddenRegex: [] }, '   ');
  assert.equal(res.missingOutput, true);
  assert.equal(res.score, 0);
  assert.equal(res.passed, false);
});

test('scoreCase treats maxChars: 0 as no upper limit', () => {
  const res = scoreCase({ id: 'c2', required: ['ok'], minChars: 1, maxChars: 0 }, 'ok this is fine');
  assert.equal(res.lengthOk, true);
  assert.equal(res.passed, true);
  assert.equal(res.score, 100);
});

test('parseImportDataset preserves commas and pipes in regex strings', () => {
  const payload = JSON.stringify([
    {
      id: 'rx-1',
      prompt: 'Check digits',
      regex: '\\d{1,3}|[A-Z]+',
      forbiddenRegex: 'foo|bar,baz'
    }
  ]);
  const cases = parseImportDataset(payload, 'cases.json');
  assert.deepEqual(cases[0].regex, ['\\d{1,3}|[A-Z]+']);
  assert.deepEqual(cases[0].forbiddenRegex, ['foo|bar,baz']);
  assert.deepEqual(validateRegexPatterns(cases[0].regex, 'regex'), []);
});

test('parseImportDataset handles JSONL with blank lines and UTF-8 BOM', () => {
  const jsonl = '\uFEFF{"id":"j1","prompt":"hi"}\n   \n{"id":"j2","prompt":"bye"}\n';
  const cases = parseImportDataset(jsonl, 'cases.jsonl');
  assert.equal(cases.length, 2);
  assert.equal(cases[0].id, 'j1');
  assert.equal(cases[1].id, 'j2');
});

test('parseImportOutputs handles case-insensitive JSONL extensions', () => {
  const jsonl = '\uFEFF{"id":"c1","output":"ok"}\n\n{"test_id":"c2","response":"fine"}\n';
  for (const filename of ['dataset.jsonl', 'dataset.JSONL', 'dataset.Jsonl']) {
    const res = parseImportOutputs(jsonl, filename);
    assert.equal(res.count, 2);
    assert.deepEqual(res.outputs, { c1: 'ok', c2: 'fine' });
  }
});

test('parseImportOutputs handles valid JSON formats', () => {
  const arr = JSON.stringify([{ id: 'a1', output: 'hello' }]);
  assert.deepEqual(parseImportOutputs(arr, 'outputs.json'), { outputs: { a1: 'hello' }, count: 1 });

  const wrapped = JSON.stringify({ records: [{ id: 'a2', text: 'world' }] });
  assert.deepEqual(parseImportOutputs(wrapped, 'outputs.JSON'), { outputs: { a2: 'world' }, count: 1 });
});

test('parseImportOutputs rejects malformed JSONL, empty files, and unsupported extensions', () => {
  assert.throws(() => parseImportOutputs('{"id":"c1","output":"ok"}\n{bad json', 'dataset.JSONL'), /Malformed JSONL on line 2/);
  assert.throws(() => parseImportOutputs('   \n  ', 'dataset.jsonl'), /Output file is empty/);
  assert.throws(() => parseImportOutputs('[{"id":"c1","output":"ok"}]', 'dataset.csv'), /Unsupported output file format/);
  assert.throws(() => parseImportOutputs('[{"id":"c1"}]', 'dataset.json'), /No valid \{id, output\} records found/);
});

test('parseImportPackage preserves promptbench-lite/v1 metadata, variables, and messages', () => {
  const payload = JSON.stringify({
    format: 'promptbench-lite/v1',
    version: 1,
    exportedAt: '2026-12-25T18:15:25.347Z',
    variables: { product: 'PromptBench Lite', tone: 'direct' },
    cases: [
      {
        id: 'variant-a',
        prompt: '[System]\nBe concise.\n\n[User]\nExplain PromptBench Lite in direct tone.',
        rawPrompt: '[System]\nBe concise.\n\n[User]\nExplain {{product}} in {{tone}} tone.',
        messages: { system: 'Be concise.', developer: '', user: 'Explain {{product}} in {{tone}} tone.' },
        checks: {},
        tags: ['promptbench', 'variant-a']
      }
    ],
    lastReport: { scoreA: 100, winner: 'Variant A' }
  });
  const { cases, metadata } = parseImportPackage(payload, 'promptbench-lite.json');
  assert.equal(cases.length, 1);
  assert.equal(cases[0].id, 'variant-a');
  assert.equal(cases[0].tag, 'promptbench, variant-a');
  assert.deepEqual(cases[0].tags, ['promptbench', 'variant-a']);
  assert.equal(cases[0].rawPrompt, '[System]\nBe concise.\n\n[User]\nExplain {{product}} in {{tone}} tone.');
  assert.deepEqual(cases[0].messages, { system: 'Be concise.', developer: '', user: 'Explain {{product}} in {{tone}} tone.' });
  assert.deepEqual(cases[0].variables, { product: 'PromptBench Lite', tone: 'direct' });
  assert.equal(metadata.format, 'promptbench-lite/v1');
  assert.deepEqual(metadata.lastReport, { scoreA: 100, winner: 'Variant A' });
});

test('parseImportDataset falls back to rawPrompt/messages and blocks __proto__ in variables', () => {
  const payload = JSON.stringify({
    format: 'promptbench-lite/v1',
    variables: JSON.parse('{"__proto__":{"polluted":true},"product":"Nova"}'),
    cases: [
      {
        id: 'variant-msg',
        messages: { system: 'Helpful', developer: '', user: 'Describe {{product}}' }
      }
    ]
  });
  const cases = parseImportDataset(payload, 'promptbench-lite.json');
  assert.equal(cases[0].prompt, '[System]\nHelpful\n\n[User]\nDescribe Nova');
  assert.equal(({}).polluted, undefined);
  assert.deepEqual(cases[0].variables, { product: 'Nova' });

  const legacy = JSON.stringify({
    format: 'promptbench-lite/v1',
    variables: { product: 'LegacyApp' },
    promptA: 'Test {{product}}',
    promptB: 'Alt {{product}}'
  });
  const legacyCases = parseImportDataset(legacy, 'legacy.json');
  assert.equal(legacyCases.length, 2);
  assert.equal(legacyCases[0].prompt, 'Test LegacyApp');
  assert.equal(legacyCases[0].rawPrompt, 'Test {{product}}');
});

test('formatCount handles singular and plural labels accurately', () => {
  assert.equal(formatCount(0, 'test case'), '0 test cases');
  assert.equal(formatCount(1, 'test case'), '1 test case');
  assert.equal(formatCount(2, 'test case'), '2 test cases');
  assert.equal(formatCount(1, 'prompt'), '1 prompt');
  assert.equal(formatCount(3, 'response'), '3 responses');
});

test('multi-regex helpers preserve multiple patterns with commas and pipes', () => {
  const patterns = ['\\d{1,3}|[A-Z]+', 'foo|bar,baz', '\\b\\w+\\b'];
  const serialized = formatRegexList(patterns);
  assert.equal(serialized, '\\d{1,3}|[A-Z]+\nfoo|bar,baz\n\\b\\w+\\b');
  assert.deepEqual(parseRegexList(`${serialized}\n   \n`), patterns);
  assert.deepEqual(cleanRegexList(['  ', ...patterns, '']), patterns);
});

test('App.jsx and styles.css implement error notices, nav accessibility, multi-regex editing, and local mode docs', () => {
  const appSource = readFileSync(new URL('../src/App.jsx', import.meta.url), 'utf8');
  const cssSource = readFileSync(new URL('../src/styles.css', import.meta.url), 'utf8');

  // 1. Error notices use alert semantics, error icon, and dedicated error styling
  assert.match(appSource, /role=\{notice\.tone==='error'\?'alert':'status'\}/);
  assert.match(appSource, /aria-live=\{notice\.tone==='error'\?'assertive':'polite'\}/);
  assert.match(appSource, /<AlertCircle/);
  assert.match(appSource, /showError\('Import failed: '/);
  assert.match(appSource, /showError\('Output import failed: '/);
  assert.match(appSource, /showError\('Restore failed: '/);
  assert.match(cssSource, /\.notice\.error\{/);

  // 2. All six sidebar navigation buttons have aria-label and title
  assert.match(appSource, /aria-label=\{n\}\s+title=\{n\}/);

  // 3. Edit modal supports multi-regex without [0] truncation
  assert.equal(/\(edit\.(?:regex|forbiddenRegex)\|\|\[\]\)\[0\]/.test(appSource), false);
  assert.match(appSource, /formatRegexList\(edit\.regex\)/);
  assert.match(appSource, /formatRegexList\(edit\.forbiddenRegex\)/);
  assert.match(appSource, /cleanRegexList\(edit\.regex\)/);
  assert.match(appSource, /cleanRegexList\(edit\.forbiddenRegex\)/);

  // 4. Local mode explanation covers localStorage, Streamlit, and CLI
  assert.match(appSource, /localStorage/);
  assert.match(appSource, /Streamlit/);
  assert.match(appSource, /CLI/);

  // 5. Test case editor modal has dialog semantics, Escape handling, and focus management
  assert.match(appSource, /role="dialog"/);
  assert.match(appSource, /aria-modal="true"/);
  assert.match(appSource, /aria-labelledby="case-modal-title"/);
  assert.match(appSource, /id="case-modal-title"/);
  assert.match(appSource, /aria-label="Close test case editor"/);
  assert.match(appSource, /e\.key==='Escape'/);
  assert.match(appSource, /e\.key!=='Tab'/);
  assert.match(appSource, /modalTriggerRef/);

  // 6. Local mode popover handles Escape, outside click, aria-expanded, and trigger focus restoration
  assert.match(appSource, /localInfoWrapRef/);
  assert.match(appSource, /localInfoBtnRef/);
  assert.match(appSource, /aria-expanded=\{showLocalInfo\}/);
  assert.match(appSource, /addEventListener\('mousedown',onPointerDown\)/);
  assert.match(appSource, /localInfoBtnRef\.current\?\.focus\(\)/);
});

function createMemoryStorage(initial = {}) {
  const map = new Map(Object.entries(initial));
  return {
    getItem: k => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => { map.set(k, String(v)); },
    removeItem: k => { map.delete(k); },
    dump: () => Object.fromEntries(map.entries())
  };
}

test('getIdentityConfig falls back gracefully when unconfigured and reads env/window config', () => {
  assert.deepEqual(getIdentityConfig({}, {}), { url: '', anonKey: '', configured: false });
  assert.deepEqual(
    getIdentityConfig({ VITE_SUPABASE_URL: 'https://demo.supabase.co/', VITE_SUPABASE_ANON_KEY: 'anon-123' }, {}),
    { url: 'https://demo.supabase.co', anonKey: 'anon-123', configured: true }
  );
  assert.deepEqual(
    getIdentityConfig({}, { supabaseUrl: 'https://win.supabase.co/', supabaseAnonKey: 'win-key' }),
    { url: 'https://win.supabase.co', anonKey: 'win-key', configured: true }
  );
});

test('PKCE verifier/challenge and ?code= exchange use S256 and grant_type=pkce', async () => {
  const pair = await generatePkcePair();
  assert.equal(pair.method, 'S256');
  assert.ok(pair.codeVerifier.length >= 43);
  assert.ok(pair.codeChallenge.length >= 43);
  assert.notEqual(pair.codeVerifier, pair.codeChallenge);

  const sessionStorage = createMemoryStorage();
  const localStorage = createMemoryStorage();
  const calls = [];
  const client = createIdentityClient({
    config: { url: 'https://demo.supabase.co', anonKey: 'anon-key', configured: true },
    sessionStorage,
    localStorage,
    fetch: async (url, init) => {
      calls.push({ url, init });
      return new Response(
        JSON.stringify({
          access_token: 'tok-pkce',
          refresh_token: 'ref-pkce',
          expires_in: 3600,
          user: { id: 'u1', email: 'a@b.com' }
        }),
        { status: 200 }
      );
    }
  });

  const authUrl = await client.startOAuthPkce('github', { redirectTo: 'https://app.example/cb' });
  assert.match(authUrl, /code_challenge_method=S256/);
  assert.ok(sessionStorage.getItem('pb-identity-pkce-verifier'));

  const cbRes = await client.handlePkceCallback('https://app.example/cb?code=auth-code-123&state=xyz');
  assert.equal(cbRes.handled, true);
  assert.equal(cbRes.session.access_token, 'tok-pkce');
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, 'https://demo.supabase.co/auth/v1/token?grant_type=pkce');
  const sentBody = JSON.parse(calls[0].init.body);
  assert.equal(sentBody.auth_code, 'auth-code-123');
  assert.ok(sentBody.code_verifier);
});

test('sessionStorage is default and localStorage is opt-in, and signOut supports local/global scopes', async () => {
  const sessionStorage = createMemoryStorage();
  const localStorage = createMemoryStorage();
  const logoutUrls = [];
  const client = createIdentityClient({
    config: { url: 'https://demo.supabase.co', anonKey: 'anon-key', configured: true },
    sessionStorage,
    localStorage,
    fetch: async (url) => {
      if (url.includes('/auth/v1/logout')) {
        logoutUrls.push(url);
        return new Response(null, { status: 204 });
      }
      return new Response(
        JSON.stringify({ access_token: 'tok-1', refresh_token: 'ref-1', expires_in: 3600, user: { id: 'u1' } }),
        { status: 200 }
      );
    }
  });

  await client.signInWithPassword({ email: 'u@example.com', password: 'secret', rememberMe: false });
  assert.ok(sessionStorage.getItem('pb-identity-session'));
  assert.equal(localStorage.getItem('pb-identity-session'), null);
  await client.signOut('local');
  assert.equal(logoutUrls[0], 'https://demo.supabase.co/auth/v1/logout?scope=local');
  assert.equal(sessionStorage.getItem('pb-identity-session'), null);

  await client.signInWithPassword({ email: 'u@example.com', password: 'secret', rememberMe: true });
  assert.ok(localStorage.getItem('pb-identity-session'));
  assert.equal(sessionStorage.getItem('pb-identity-session'), null);
  await client.signOut('global');
  assert.equal(logoutUrls[1], 'https://demo.supabase.co/auth/v1/logout?scope=global');
  assert.equal(localStorage.getItem('pb-identity-session'), null);
});

test('validateAvatarBytes accepts PNG/JPEG/WebP magic bytes and rejects SVG, fake MIME, and >2 MiB', () => {
  const png = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0x00]);
  assert.deepEqual(validateAvatarBytes(png, 'image/png'), { valid: true, ext: 'png', mime: 'image/png' });

  const jpg = new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0x00]);
  assert.deepEqual(validateAvatarBytes(jpg, 'image/jpeg'), { valid: true, ext: 'jpg', mime: 'image/jpeg' });

  const webp = new Uint8Array([0x52, 0x49, 0x46, 0x46, 0x00, 0x00, 0x00, 0x00, 0x57, 0x45, 0x42, 0x50]);
  assert.deepEqual(validateAvatarBytes(webp, 'image/webp'), { valid: true, ext: 'webp', mime: 'image/webp' });

  const svg = new TextEncoder().encode('<svg xmlns="http://www.w3.org/2000/svg"></svg>');
  assert.throws(() => validateAvatarBytes(svg, 'image/png'), /SVG avatars are not allowed/);
  assert.throws(() => validateAvatarBytes(png, 'image/svg+xml'), /SVG avatars are not allowed/);

  const fakePng = new Uint8Array([0x47, 0x49, 0x46, 0x38, 0x39, 0x61]); // GIF89a
  assert.throws(() => validateAvatarBytes(fakePng, 'image/png'), /Unsupported avatar format/);

  const oversized = new Uint8Array(2 * 1024 * 1024 + 1);
  oversized.set(png);
  assert.throws(() => validateAvatarBytes(oversized, 'image/png'), /2 MiB/);
});

test('migrateLocalBatch sends idempotent fingerprint and preserves pb-workspace on error', async () => {
  const workspace = { project: 'Demo', cases: [{ id: 'c1', prompt: 'Hi' }], outputs: { c1: 'Hello' }, runs: [] };
  const fp1 = await computeWorkspaceFingerprint(workspace);
  const fp2 = await computeWorkspaceFingerprint(workspace);
  assert.equal(fp1, fp2);

  const localStorage = createMemoryStorage({ 'pb-workspace': JSON.stringify(workspace) });
  const sessionStorage = createMemoryStorage({
    'pb-identity-session': JSON.stringify({
      access_token: 'tok',
      refresh_token: 'ref',
      expires_at: Math.floor(Date.now() / 1000) + 3600,
      user: { id: 'u1' }
    })
  });

  let shouldFail = true;
  let rpcPayload = null;
  const client = createIdentityClient({
    config: { url: 'https://demo.supabase.co', anonKey: 'anon-key', configured: true },
    sessionStorage,
    localStorage,
    fetch: async (url, init) => {
      if (url.endsWith('/rest/v1/rpc/migrate_local_batch')) {
        rpcPayload = JSON.parse(init.body);
        if (shouldFail) {
          return new Response(JSON.stringify({ message: 'RPC temporary failure' }), { status: 500 });
        }
        return new Response(JSON.stringify({ status: 'ok', migrated: true }), { status: 200 });
      }
      return new Response('{}', { status: 200 });
    }
  });

  await assert.rejects(() => client.migrateLocalBatch(workspace), /RPC temporary failure/);
  assert.equal(client.getLastMigratedFingerprint(), null);
  assert.ok(localStorage.getItem('pb-workspace'));

  shouldFail = false;
  const res = await client.migrateLocalBatch(workspace);
  assert.equal(res.fingerprint, fp1);
  assert.equal(rpcPayload.p_product, 'promptbench-lite');
  assert.equal(rpcPayload.p_fingerprint, fp1);
  assert.equal(client.getLastMigratedFingerprint(), fp1);
  assert.ok(localStorage.getItem('pb-workspace'));
});

test('index.html CSP and App.jsx Account modal meet security and accessibility requirements', () => {
  const htmlSource = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
  const appSource = readFileSync(new URL('../src/App.jsx', import.meta.url), 'utf8');

  assert.match(htmlSource, /http-equiv="Content-Security-Policy"/);
  assert.match(htmlSource, /script-src 'self'/);
  assert.match(htmlSource, /https:\/\/\*\.supabase\.co/);
  assert.match(htmlSource, /https:\/\/text\.pollinations\.ai/);

  assert.match(appSource, /aria-labelledby="account-modal-title"/);
  assert.match(appSource, /id="account-modal-title"/);
  assert.match(appSource, /Keep me signed in on this device/);
  assert.match(appSource, /pb_lite_workspaces|saveCloudWorkspace/);
  assert.match(appSource, /localStorage\[&quot;pb-workspace&quot;\]/);
});

test('Phase 3 identity hardening: resendConfirmation 429, updateEmail, deleteAvatar retryable cleanup, deleteAccount, and UI controls', async () => {
  const sessionStore = new Map();
  sessionStore.set('pb-identity-session', JSON.stringify({
    access_token: 'tok-1',
    refresh_token: 'ref-1',
    expires_at: Math.floor(Date.now() / 1000) + 3600,
    user: { id: 'u-p3', email: 'p3@example.com' }
  }));
  const mem = (m) => ({ getItem: k => m.get(k) ?? null, setItem: (k, v) => m.set(k, String(v)), removeItem: k => m.delete(k) });

  let delAttempts = 0;
  let edgeCalled = false;
  const client = createIdentityClient({
    globalConfig: { supabaseUrl: 'https://test.supabase.co', supabaseAnonKey: 'anon-key' },
    sessionStorage: mem(sessionStore),
    localStorage: mem(new Map()),
    fetch: async (url, init) => {
      if (url.includes('/auth/v1/resend')) {
        return new Response(JSON.stringify({ msg: 'rate limit' }), { status: 429, headers: { 'content-type': 'application/json' } });
      }
      if (url.includes('/auth/v1/user') && init?.method === 'PUT') {
        return new Response(JSON.stringify({ id: 'u-p3', email: 'new@example.com' }), { status: 200, headers: { 'content-type': 'application/json' } });
      }
      if (url.includes('/storage/v1/object/list/avatars')) {
        return new Response(JSON.stringify([{ name: 'avatar.png' }]), { status: 200, headers: { 'content-type': 'application/json' } });
      }
      if (url.includes('/storage/v1/object/avatars/') && init?.method === 'DELETE') {
        delAttempts += 1;
        if (delAttempts === 1) {
          return new Response(JSON.stringify({ message: 'storage error' }), { status: 500, headers: { 'content-type': 'application/json' } });
        }
        return new Response('{}', { status: 200, headers: { 'content-type': 'application/json' } });
      }
      if (url.includes('/rest/v1/profiles') && init?.method === 'PATCH') {
        return new Response('[]', { status: 200, headers: { 'content-type': 'application/json' } });
      }
      if (url.includes('/functions/v1/delete-account')) {
        edgeCalled = true;
        return new Response(JSON.stringify({ ok: true, deletedUserId: 'u-p3' }), { status: 200, headers: { 'content-type': 'application/json' } });
      }
      return new Response('{}', { status: 200, headers: { 'content-type': 'application/json' } });
    }
  });

  await assert.rejects(() => client.resendConfirmation('p3@example.com'), err => err.status === 429 && err.retryable === true);
  const updated = await client.updateEmail('new@example.com');
  assert.equal(updated.email, 'new@example.com');

  await assert.rejects(() => client.deleteAvatar('u-p3'), err => err.retryable === true && err.stage === 'storage_cleanup');
  const delRes = await client.deleteAccount();
  assert.equal(delRes.ok, true);
  assert.equal(edgeCalled, true);
  assert.equal(client.getSession(), null);

  const appSource = readFileSync(new URL('../src/App.jsx', import.meta.url), 'utf8');
  assert.match(appSource, /Resend confirmation/);
  assert.match(appSource, /Remove avatar/);
  assert.match(appSource, /Update email/);
  assert.match(appSource, /Export my data/);
  assert.match(appSource, /Delete account/);
});
