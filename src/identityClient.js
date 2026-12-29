const SESSION_KEY = 'pb-identity-session';
const PERSIST_KEY = 'pb-identity-persist';
const PKCE_VERIFIER_KEY = 'pb-identity-pkce-verifier';
const MIGRATED_FP_KEY = 'pb-identity-migrated-fp';
const MAX_AVATAR_BYTES = 2 * 1024 * 1024; // 2 MiB
const REFRESH_SKEW_SECONDS = 60;

function safeStorageGet(storage, key) {
  try {
    return storage?.getItem(key) ?? null;
  } catch {
    return null;
  }
}

function safeStorageSet(storage, key, value) {
  try {
    storage?.setItem(key, value);
    return true;
  } catch {
    return false;
  }
}

function safeStorageRemove(storage, key) {
  try {
    storage?.removeItem(key);
  } catch {
    // ignore storage errors in restricted environments
  }
}

export function getIdentityConfig(envOverride, globalOverride) {
  const metaEnv = envOverride ?? (typeof import.meta !== 'undefined' ? import.meta.env : undefined);
  const winCfg = globalOverride ?? (typeof window !== 'undefined' ? window.__NVM_IDENTITY_CONFIG__ : undefined);

  const rawUrl =
    metaEnv?.VITE_SUPABASE_URL ||
    winCfg?.supabaseUrl ||
    winCfg?.VITE_SUPABASE_URL ||
    winCfg?.url ||
    '';
  const rawKey =
    metaEnv?.VITE_SUPABASE_ANON_KEY ||
    winCfg?.supabaseAnonKey ||
    winCfg?.VITE_SUPABASE_ANON_KEY ||
    winCfg?.anonKey ||
    '';

  const url = String(rawUrl).trim().replace(/\/+$/, '');
  const anonKey = String(rawKey).trim();

  return {
    url,
    anonKey,
    configured: Boolean(url && anonKey)
  };
}

export function isIdentityConfigured(envOverride, globalOverride) {
  return getIdentityConfig(envOverride, globalOverride).configured;
}

function bytesToBase64Url(bytes) {
  let binary = '';
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  const b64 = typeof btoa === 'function'
    ? btoa(binary)
    : Buffer.from(bytes).toString('base64');
  return b64.replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/g, '');
}

export async function generatePkcePair() {
  const webCrypto = globalThis.crypto;
  if (!webCrypto?.getRandomValues || !webCrypto?.subtle) {
    throw new Error('Web Crypto API (crypto.subtle) is required for PKCE.');
  }
  const verifierBytes = new Uint8Array(32);
  webCrypto.getRandomValues(verifierBytes);
  const codeVerifier = bytesToBase64Url(verifierBytes);
  const digest = await webCrypto.subtle.digest(
    'SHA-256',
    new TextEncoder().encode(codeVerifier)
  );
  const codeChallenge = bytesToBase64Url(new Uint8Array(digest));
  return {
    codeVerifier,
    codeChallenge,
    method: 'S256'
  };
}

export function validateAvatarBytes(input, declaredMime = '') {
  const bytes = input instanceof Uint8Array
    ? input
    : input instanceof ArrayBuffer
      ? new Uint8Array(input)
      : null;

  if (!bytes || bytes.byteLength === 0) {
    throw new Error('Avatar file is empty.');
  }
  if (bytes.byteLength > MAX_AVATAR_BYTES) {
    throw new Error('Avatar exceeds the 2 MiB maximum file size.');
  }

  const mimeLower = String(declaredMime || '').toLowerCase();
  if (mimeLower.includes('svg')) {
    throw new Error('SVG avatars are not allowed.');
  }

  const headText = new TextDecoder('utf-8', { fatal: false })
    .decode(bytes.subarray(0, Math.min(256, bytes.byteLength)))
    .trimStart()
    .toLowerCase();
  if (headText.startsWith('<svg') || headText.startsWith('<?xml') || headText.includes('<svg')) {
    throw new Error('SVG avatars are not allowed.');
  }

  const isPng =
    bytes.length >= 8 &&
    bytes[0] === 0x89 &&
    bytes[1] === 0x50 &&
    bytes[2] === 0x4e &&
    bytes[3] === 0x47 &&
    bytes[4] === 0x0d &&
    bytes[5] === 0x0a &&
    bytes[6] === 0x1a &&
    bytes[7] === 0x0a;

  if (isPng) {
    return { valid: true, ext: 'png', mime: 'image/png' };
  }

  const isJpeg =
    bytes.length >= 3 &&
    bytes[0] === 0xff &&
    bytes[1] === 0xd8 &&
    bytes[2] === 0xff;

  if (isJpeg) {
    return { valid: true, ext: 'jpg', mime: 'image/jpeg' };
  }

  const isWebp =
    bytes.length >= 12 &&
    bytes[0] === 0x52 && // R
    bytes[1] === 0x49 && // I
    bytes[2] === 0x46 && // F
    bytes[3] === 0x46 && // F
    bytes[8] === 0x57 && // W
    bytes[9] === 0x45 && // E
    bytes[10] === 0x42 && // B
    bytes[11] === 0x50; // P

  if (isWebp) {
    return { valid: true, ext: 'webp', mime: 'image/webp' };
  }

  throw new Error('Unsupported avatar format. Only PNG, JPEG, and WebP images are allowed.');
}

export async function computeWorkspaceFingerprint(workspace) {
  const canonical = JSON.stringify({
    project: workspace?.project || '',
    cases: Array.isArray(workspace?.cases) ? workspace.cases : [],
    outputs: workspace?.outputs && typeof workspace.outputs === 'object' ? workspace.outputs : {},
    runs: Array.isArray(workspace?.runs) ? workspace.runs : []
  });

  if (globalThis.crypto?.subtle) {
    const digest = await globalThis.crypto.subtle.digest(
      'SHA-256',
      new TextEncoder().encode(canonical)
    );
    return Array.from(new Uint8Array(digest))
      .map(b => b.toString(16).padStart(2, '0'))
      .join('');
  }

  let hash = 2166136261;
  for (let i = 0; i < canonical.length; i += 1) {
    hash ^= canonical.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  return 'fnv1a-' + (hash >>> 0).toString(16).padStart(8, '0');
}

export function createIdentityClient(options = {}) {
  const fetchImpl = options.fetch || globalThis.fetch;
  const sessionStore = options.sessionStorage ?? (typeof window !== 'undefined' ? window.sessionStorage : null);
  const localStore = options.localStorage ?? (typeof window !== 'undefined' ? window.localStorage : null);
  const getConfig = () => options.config || getIdentityConfig(options.env, options.globalConfig);

  let memorySession = null;
  let memoryPersist = false;
  let refreshPromise = null;

  function readStoredSession() {
    const persistFlag =
      safeStorageGet(localStore, PERSIST_KEY) === '1' ||
      Boolean(safeStorageGet(localStore, SESSION_KEY));

    const raw = persistFlag
      ? safeStorageGet(localStore, SESSION_KEY)
      : safeStorageGet(sessionStore, SESSION_KEY);

    if (!raw) return { session: memorySession, persist: memoryPersist };
    try {
      const parsed = JSON.parse(raw);
      return { session: parsed, persist: persistFlag };
    } catch {
      return { session: null, persist: false };
    }
  }

  function writeStoredSession(session, persist = false) {
    memorySession = session || null;
    memoryPersist = Boolean(persist);

    safeStorageRemove(sessionStore, SESSION_KEY);
    safeStorageRemove(localStore, SESSION_KEY);
    safeStorageRemove(localStore, PERSIST_KEY);

    if (!session) return;
    const serialized = JSON.stringify(session);
    if (persist) {
      safeStorageSet(localStore, PERSIST_KEY, '1');
      safeStorageSet(localStore, SESSION_KEY, serialized);
    } else {
      safeStorageSet(sessionStore, SESSION_KEY, serialized);
    }
  }

  function clearStoredSession() {
    memorySession = null;
    memoryPersist = false;
    safeStorageRemove(sessionStore, SESSION_KEY);
    safeStorageRemove(localStore, SESSION_KEY);
    safeStorageRemove(localStore, PERSIST_KEY);
    safeStorageRemove(sessionStore, PKCE_VERIFIER_KEY);
  }

  function normalizeSession(payload, previousSession = null) {
    if (!payload?.access_token) return null;
    const expiresIn = Number(payload.expires_in || 3600);
    const expiresAt = payload.expires_at
      ? Number(payload.expires_at)
      : Math.floor(Date.now() / 1000) + expiresIn;
    return {
      access_token: payload.access_token,
      refresh_token: payload.refresh_token || previousSession?.refresh_token || '',
      token_type: payload.token_type || 'bearer',
      expires_in: expiresIn,
      expires_at: expiresAt,
      user: payload.user || previousSession?.user || null
    };
  }

  function isSessionExpiringSoon(session) {
    if (!session?.expires_at) return false;
    return Math.floor(Date.now() / 1000) >= session.expires_at - REFRESH_SKEW_SECONDS;
  }

  async function request(path, { method = 'GET', body, headers = {}, authToken } = {}) {
    const cfg = getConfig();
    if (!cfg.configured) {
      throw new Error('Cloud identity is not configured in this environment.');
    }
    const reqHeaders = {
      apikey: cfg.anonKey,
      ...headers
    };
    if (authToken) {
      reqHeaders.Authorization = `Bearer ${authToken}`;
    }
    let payloadBody = body;
    if (body !== undefined && !(body instanceof Uint8Array) && !(body instanceof Blob) && typeof body !== 'string') {
      reqHeaders['Content-Type'] = reqHeaders['Content-Type'] || 'application/json';
      payloadBody = JSON.stringify(body);
    }

    const res = await fetchImpl(`${cfg.url}${path}`, {
      method,
      headers: reqHeaders,
      body: payloadBody
    });

    const text = await res.text();
    let json = null;
    if (text) {
      try {
        json = JSON.parse(text);
      } catch {
        json = { message: text };
      }
    }

    if (!res.ok) {
      const msg =
        json?.error_description ||
        json?.msg ||
        json?.message ||
        json?.error ||
        `Request failed (${res.status})`;
      const err = new Error(msg);
      err.status = res.status;
      err.payload = json;
      throw err;
    }

    return json;
  }

  async function refreshSession(overrideRefreshToken, overridePersist) {
    if (refreshPromise) return refreshPromise;
    refreshPromise = (async () => {
      const stored = readStoredSession();
      const refreshToken = overrideRefreshToken || stored.session?.refresh_token;
      const persist = overridePersist !== undefined ? overridePersist : stored.persist;
      if (!refreshToken) {
        clearStoredSession();
        return { session: null, expired: true };
      }
      try {
        const data = await request('/auth/v1/token?grant_type=refresh_token', {
          method: 'POST',
          body: { refresh_token: refreshToken }
        });
        const next = normalizeSession(data, stored.session);
        if (!next) {
          clearStoredSession();
          return { session: null, expired: true };
        }
        writeStoredSession(next, persist);
        return { session: next, expired: false };
      } catch {
        clearStoredSession();
        return { session: null, expired: true };
      } finally {
        refreshPromise = null;
      }
    })();
    return refreshPromise;
  }

  async function getValidSession() {
    const { session } = readStoredSession();
    if (!session) return { session: null, expired: false };
    if (isSessionExpiringSoon(session)) {
      return refreshSession(session.refresh_token);
    }
    return { session, expired: false };
  }

  async function authedRequest(path, opts = {}) {
    const { session, expired } = await getValidSession();
    if (!session) {
      const err = new Error(expired ? 'Session expired. Please sign in again.' : 'Not signed in.');
      err.expired = expired;
      err.status = 401;
      throw err;
    }
    try {
      return await request(path, { ...opts, authToken: session.access_token });
    } catch (err) {
      if (err.status === 401 && session.refresh_token) {
        const refreshed = await refreshSession(session.refresh_token);
        if (refreshed.session) {
          return request(path, { ...opts, authToken: refreshed.session.access_token });
        }
        const expErr = new Error('Session expired. Please sign in again.');
        expErr.expired = true;
        expErr.status = 401;
        throw expErr;
      }
      throw err;
    }
  }

  async function startOAuthPkce(provider, { redirectTo, rememberMe = false } = {}) {
    const cfg = getConfig();
    if (!cfg.configured) {
      throw new Error('Cloud identity is not configured.');
    }
    const { codeVerifier, codeChallenge } = await generatePkcePair();
    safeStorageSet(sessionStore, PKCE_VERIFIER_KEY, codeVerifier);
    if (rememberMe) {
      safeStorageSet(localStore, PERSIST_KEY, '1');
    } else {
      safeStorageRemove(localStore, PERSIST_KEY);
    }
    const targetRedirect = redirectTo || (typeof window !== 'undefined' ? `${window.location.origin}${window.location.pathname}` : '');
    const params = new URLSearchParams({
      provider,
      redirect_to: targetRedirect,
      code_challenge: codeChallenge,
      code_challenge_method: 'S256'
    });
    return `${cfg.url}/auth/v1/authorize?${params.toString()}`;
  }

  async function handlePkceCallback(urlString) {
    const currentUrl = urlString || (typeof window !== 'undefined' ? window.location.href : '');
    if (!currentUrl) return { session: null, handled: false };

    const parsed = new URL(currentUrl, 'https://localhost');
    const code = parsed.searchParams.get('code');
    const authError = parsed.searchParams.get('error_description') || parsed.searchParams.get('error');
    const hasHashToken = parsed.hash && /access_token=|refresh_token=/.test(parsed.hash);

    if (typeof window !== 'undefined' && (code || authError || hasHashToken)) {
      parsed.searchParams.delete('code');
      parsed.searchParams.delete('state');
      parsed.searchParams.delete('error');
      parsed.searchParams.delete('error_description');
      parsed.hash = '';
      const clean = `${parsed.pathname}${parsed.search}`;
      window.history.replaceState({}, document.title, clean || '/');
    }

    if (authError) {
      throw new Error(authError);
    }
    if (!code) {
      return { session: null, handled: false };
    }

    const codeVerifier = safeStorageGet(sessionStore, PKCE_VERIFIER_KEY);
    safeStorageRemove(sessionStore, PKCE_VERIFIER_KEY);
    if (!codeVerifier) {
      throw new Error('Missing PKCE code verifier. Please start sign-in again.');
    }

    const data = await request('/auth/v1/token?grant_type=pkce', {
      method: 'POST',
      body: { auth_code: code, code_verifier: codeVerifier }
    });

    const persist = safeStorageGet(localStore, PERSIST_KEY) === '1';
    const session = normalizeSession(data);
    if (!session) {
      throw new Error('PKCE token exchange did not return a valid session.');
    }
    writeStoredSession(session, persist);
    return { session, handled: true };
  }

  async function restoreSession() {
    const cb = await handlePkceCallback().catch(err => ({ error: err }));
    if (cb?.error) {
      return { session: null, expired: false, error: cb.error.message };
    }
    if (cb?.handled && cb.session) {
      return { session: cb.session, expired: false };
    }
    return getValidSession();
  }

  function rethrowEmailRateLimit(err, message) {
    if (err?.status === 429) {
      const rateErr = new Error(message);
      rateErr.status = 429;
      rateErr.retryable = true;
      throw rateErr;
    }
    throw err;
  }

  async function signUp({ email, password, metadata = {}, emailRedirectTo } = {}) {
    const body = { email, password, data: metadata };
    if (emailRedirectTo) body.email_redirect_to = emailRedirectTo;
    let data;
    try {
      data = await request('/auth/v1/signup', { method: 'POST', body });
    } catch (err) {
      rethrowEmailRateLimit(err, 'Email rate limit exceeded. Please wait before creating another account or requesting a verification email.');
    }
    const session = data?.access_token ? normalizeSession(data) : null;
    if (session) {
      writeStoredSession(session, false);
    }
    return {
      user: data?.user || session?.user || null,
      session,
      needsEmailVerification: !session
    };
  }

  async function signInWithPassword({ email, password, rememberMe = false } = {}) {
    const data = await request('/auth/v1/token?grant_type=password', {
      method: 'POST',
      body: { email, password }
    });
    const session = normalizeSession(data);
    if (!session) {
      throw new Error('Sign-in did not return an access token.');
    }
    writeStoredSession(session, Boolean(rememberMe));
    return session;
  }

  async function signOut(scope = 'local') {
    const normalizedScope = scope === 'global' ? 'global' : 'local';
    const { session } = readStoredSession();
    try {
      if (session?.access_token && getConfig().configured) {
        await request(`/auth/v1/logout?scope=${normalizedScope}`, {
          method: 'POST',
          authToken: session.access_token
        });
      }
    } finally {
      clearStoredSession();
    }
    return { scope: normalizedScope };
  }

  async function resetPasswordForEmail(email, { redirectTo } = {}) {
    const body = { email };
    if (redirectTo) body.redirect_to = redirectTo;
    try {
      await request('/auth/v1/recover', { method: 'POST', body });
    } catch (err) {
      rethrowEmailRateLimit(err, 'Email rate limit exceeded. Please wait before requesting another password reset link.');
    }
    return true;
  }

  async function resendConfirmation(email, { emailRedirectTo } = {}) {
    const body = { type: 'signup', email: String(email || '').trim() };
    if (emailRedirectTo) body.options = { email_redirect_to: emailRedirectTo };
    try {
      await request('/auth/v1/resend', { method: 'POST', body });
      return { ok: true };
    } catch (err) {
      rethrowEmailRateLimit(err, 'Email rate limit exceeded. Please wait before requesting another confirmation email.');
    }
  }

  async function updatePassword(newPassword) {
    const data = await authedRequest('/auth/v1/user', {
      method: 'PUT',
      body: { password: newPassword }
    });
    const { session, persist } = readStoredSession();
    if (session && data) {
      writeStoredSession({ ...session, user: data }, persist);
    }
    return data;
  }

  async function updateEmail(newEmail, { emailRedirectTo } = {}) {
    const body = { email: String(newEmail || '').trim() };
    if (emailRedirectTo) body.email_redirect_to = emailRedirectTo;
    const data = await authedRequest('/auth/v1/user', {
      method: 'PUT',
      body
    });
    return data;
  }

  async function getProfile(uid) {
    const rows = await authedRequest(`/rest/v1/profiles?id=eq.${encodeURIComponent(uid)}&select=*`);
    const row = Array.isArray(rows) ? rows[0] || null : null;
    return row ? { ...row, avatar_url: row.avatar_path || row.avatar_url || null } : null;
  }

  async function upsertProfile(uid, profile) {
    const avatarPath = profile.avatar_path ?? profile.avatar_url ?? null;
    const rows = await authedRequest('/rest/v1/profiles?on_conflict=id', {
      method: 'POST',
      headers: { Prefer: 'resolution=merge-duplicates,return=representation' },
      body: {
        id: uid,
        username: profile.username ?? null,
        display_name: profile.display_name ?? null,
        bio: profile.bio ?? null,
        avatar_path: avatarPath,
        updated_at: new Date().toISOString()
      }
    });
    const row = Array.isArray(rows) ? rows[0] || null : rows;
    return row ? { ...row, avatar_url: row.avatar_path || row.avatar_url || null } : null;
  }

  async function getPreferences(uid) {
    const rows = await authedRequest(`/rest/v1/user_preferences?user_id=eq.${encodeURIComponent(uid)}&select=*`);
    return Array.isArray(rows) ? rows[0] || null : null;
  }

  async function upsertPreferences(uid, preferences) {
    const rows = await authedRequest('/rest/v1/user_preferences?on_conflict=user_id', {
      method: 'POST',
      headers: { Prefer: 'resolution=merge-duplicates,return=representation' },
      body: {
        user_id: uid,
        ...preferences,
        updated_at: new Date().toISOString()
      }
    });
    return Array.isArray(rows) ? rows[0] || null : rows;
  }

  async function getAvatarSignedUrl(path, expiresIn = 3600) {
    const cfg = getConfig();
    const cleanPath = String(path || '').replace(/^\/+/, '');
    const res = await authedRequest(`/storage/v1/object/sign/avatars/${cleanPath}`, {
      method: 'POST',
      body: { expiresIn }
    });
    const signed = res?.signedURL || res?.signedUrl || '';
    if (!signed) return '';
    if (signed.startsWith('http://') || signed.startsWith('https://')) return signed;
    const prefix = signed.startsWith('/storage/v1') ? '' : '/storage/v1';
    return `${cfg.url}${prefix}${signed.startsWith('/') ? '' : '/'}${signed}`;
  }

  async function uploadAvatar(uid, fileOrBytes, declaredMime = '') {
    let bytes;
    let mime = declaredMime;
    if (fileOrBytes && typeof fileOrBytes.arrayBuffer === 'function') {
      mime = fileOrBytes.type || mime;
      bytes = new Uint8Array(await fileOrBytes.arrayBuffer());
    } else if (fileOrBytes instanceof Uint8Array) {
      bytes = fileOrBytes;
    } else if (fileOrBytes instanceof ArrayBuffer) {
      bytes = new Uint8Array(fileOrBytes);
    } else {
      throw new Error('Invalid avatar input.');
    }

    const { ext, mime: verifiedMime } = validateAvatarBytes(bytes, mime);
    const objectPath = `${uid}/avatar.${ext}`;
    await authedRequest(`/storage/v1/object/avatars/${objectPath}`, {
      method: 'POST',
      headers: {
        'Content-Type': verifiedMime,
        'x-upsert': 'true'
      },
      body: bytes
    });

    const signedUrl = await getAvatarSignedUrl(objectPath);
    return { path: objectPath, signedUrl, mime: verifiedMime };
  }

  async function deleteAvatar(uid, objectPath) {
    const targets = [];
    if (objectPath) {
      targets.push(String(objectPath).replace(/^\/+/, '').replace(/^avatars\//, ''));
    } else {
      const listed = await authedRequest('/storage/v1/object/list/avatars', {
        method: 'POST',
        body: { prefix: `${uid}/`, limit: 100, offset: 0 }
      });
      if (Array.isArray(listed)) {
        for (const item of listed) {
          if (item?.name) targets.push(`${uid}/${item.name}`);
        }
      }
    }

    for (const relPath of targets) {
      try {
        await authedRequest(`/storage/v1/object/avatars/${relPath}`, { method: 'DELETE' });
      } catch (err) {
        if (err?.status !== 404) {
          const cleanupErr = new Error(`Avatar storage cleanup failed (${err?.message || 'unknown error'}). Retryable.`);
          cleanupErr.retryable = true;
          cleanupErr.stage = 'storage_cleanup';
          throw cleanupErr;
        }
      }
    }

    await authedRequest(`/rest/v1/profiles?id=eq.${encodeURIComponent(uid)}`, {
      method: 'PATCH',
      body: { avatar_path: null, updated_at: new Date().toISOString() }
    });
    return { ok: true, deletedPaths: targets };
  }

  async function deleteAccount() {
    const { session } = await restoreSession();
    const uid = session?.user?.id;
    if (!uid) {
      throw new Error('Authentication required to delete account.');
    }
    await deleteAvatar(uid);
    await authedRequest('/functions/v1/delete-account', {
      method: 'POST',
      body: { confirm: true }
    });
    clearStoredSession();
    return { ok: true, deletedUserId: uid };
  }

  async function migrateLocalBatch(workspace, explicitFingerprint) {
    const fingerprint = explicitFingerprint || (await computeWorkspaceFingerprint(workspace));
    const payload = {
      project: workspace?.project || 'My first evaluation',
      cases: Array.isArray(workspace?.cases) ? workspace.cases : [],
      outputs: workspace?.outputs && typeof workspace.outputs === 'object' ? workspace.outputs : {},
      runs: Array.isArray(workspace?.runs) ? workspace.runs : []
    };
    const result = await authedRequest('/rest/v1/rpc/migrate_local_batch', {
      method: 'POST',
      body: {
        p_product: 'promptbench-lite',
        p_fingerprint: fingerprint,
        p_payload: payload
      }
    });
    safeStorageSet(localStore, MIGRATED_FP_KEY, fingerprint);
    return { result, fingerprint };
  }

  function getLastMigratedFingerprint() {
    return safeStorageGet(localStore, MIGRATED_FP_KEY);
  }

  async function loadCloudWorkspace(uid) {
    const workspaces = await authedRequest(
      `/rest/v1/pb_lite_workspaces?user_id=eq.${encodeURIComponent(uid)}&order=updated_at.desc&limit=1&select=*`
    );
    const ws = Array.isArray(workspaces) ? workspaces[0] : null;
    if (!ws) return null;

    const [cases, runs] = await Promise.all([
      authedRequest(
        `/rest/v1/pb_lite_test_cases?workspace_id=eq.${encodeURIComponent(ws.id)}&order=created_at.asc&select=*`
      ),
      authedRequest(
        `/rest/v1/pb_lite_evaluation_runs?workspace_id=eq.${encodeURIComponent(ws.id)}&order=created_at.desc&limit=50&select=*`
      )
    ]);

    return {
      workspaceId: ws.id,
      project: ws.name || 'Cloud workspace',
      outputs: {},
      cases: (Array.isArray(cases) ? cases : []).map(c => {
        const checks = c.checks_json && typeof c.checks_json === 'object' ? c.checks_json : {};
        const tags = Array.isArray(c.tags_json) ? c.tags_json : [];
        return {
          id: c.case_key || c.id,
          prompt: c.prompt || '',
          rawPrompt: c.raw_prompt || undefined,
          messages: c.messages_json || undefined,
          variables: c.variables_json || undefined,
          required: Array.isArray(checks.required) ? checks.required : [],
          forbidden: Array.isArray(checks.forbidden) ? checks.forbidden : [],
          regex: Array.isArray(checks.regex) ? checks.regex : [],
          forbiddenRegex: Array.isArray(checks.forbiddenRegex) ? checks.forbiddenRegex : [],
          minChars: Number(checks.minChars || 0),
          maxChars: Number(checks.maxChars || 0),
          tag: tags[0] || 'General'
        };
      }),
      runs: (Array.isArray(runs) ? runs : []).map(r => {
        const summary = r.summary_json && typeof r.summary_json === 'object' ? r.summary_json : {};
        return {
          id: r.id,
          name: r.run_name || 'Evaluation run',
          date: summary.date || r.created_at,
          avg: Number(summary.avg || 0),
          passed: Number(summary.passed || 0),
          failed: Number(summary.failed || 0),
          total: Number(summary.total || 0),
          results: Array.isArray(r.results_json) ? r.results_json : []
        };
      })
    };
  }

  async function saveCloudWorkspace(uid, workspace) {
    const existing = await authedRequest(
      `/rest/v1/pb_lite_workspaces?user_id=eq.${encodeURIComponent(uid)}&order=updated_at.desc&limit=1&select=id`
    );
    const existingId = Array.isArray(existing) && existing[0]?.id ? existing[0].id : undefined;

    const wsRows = await authedRequest('/rest/v1/pb_lite_workspaces?on_conflict=id', {
      method: 'POST',
      headers: { Prefer: 'resolution=merge-duplicates,return=representation' },
      body: {
        ...(existingId ? { id: existingId } : {}),
        user_id: uid,
        name: workspace.project || 'My first evaluation',
        updated_at: new Date().toISOString()
      }
    });
    const ws = Array.isArray(wsRows) ? wsRows[0] : wsRows;
    const workspaceId = ws?.id || existingId;
    if (!workspaceId) {
      throw new Error('Failed to resolve cloud workspace ID.');
    }

    await authedRequest(
      `/rest/v1/pb_lite_test_cases?workspace_id=eq.${encodeURIComponent(workspaceId)}`,
      { method: 'DELETE' }
    );
    if (Array.isArray(workspace.cases) && workspace.cases.length > 0) {
      await authedRequest('/rest/v1/pb_lite_test_cases', {
        method: 'POST',
        body: workspace.cases.map(c => ({
          workspace_id: workspaceId,
          user_id: uid,
          case_key: c.id,
          prompt: c.prompt,
          raw_prompt: c.rawPrompt || null,
          messages_json: c.messages || null,
          variables_json: c.variables || null,
          checks_json: {
            required: c.required || [],
            forbidden: c.forbidden || [],
            regex: c.regex || [],
            forbiddenRegex: c.forbiddenRegex || [],
            minChars: Number(c.minChars || 0),
            maxChars: Number(c.maxChars || 0)
          },
          tags_json: [c.tag || 'General']
        }))
      });
    }

    await authedRequest(
      `/rest/v1/pb_lite_evaluation_runs?workspace_id=eq.${encodeURIComponent(workspaceId)}`,
      { method: 'DELETE' }
    );
    if (Array.isArray(workspace.runs) && workspace.runs.length > 0) {
      await authedRequest('/rest/v1/pb_lite_evaluation_runs', {
        method: 'POST',
        body: workspace.runs.slice(0, 50).map(r => ({
          workspace_id: workspaceId,
          user_id: uid,
          run_name: r.name || 'Evaluation run',
          summary_json: {
            avg: Number(r.avg || 0),
            passed: Number(r.passed || 0),
            failed: Number(r.failed || 0),
            total: Number(r.total || 0),
            date: r.date
          },
          results_json: Array.isArray(r.results) ? r.results : []
        }))
      });
    }

    return { workspaceId };
  }

  return {
    getConfig,
    isConfigured: () => getConfig().configured,
    getSession: () => readStoredSession().session,
    isPersistentSession: () => readStoredSession().persist,
    restoreSession,
    refreshSession,
    startOAuthPkce,
    handlePkceCallback,
    signUp,
    signInWithPassword,
    signOut,
    resetPasswordForEmail,
    resendConfirmation,
    updatePassword,
    updateEmail,
    getProfile,
    upsertProfile,
    getPreferences,
    upsertPreferences,
    uploadAvatar,
    getAvatarSignedUrl,
    deleteAvatar,
    deleteAccount,
    migrateLocalBatch,
    getLastMigratedFingerprint,
    loadCloudWorkspace,
    saveCloudWorkspace
  };
}

export const identityClient = createIdentityClient();
