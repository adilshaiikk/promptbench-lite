export const sanitizeCsvCell = (value) => {
  const text = String(value ?? '');
  return /^[=+\-@\t\r]/.test(text) ? `'${text}` : text;
};

export const csvCell = (value) => `"${sanitizeCsvCell(value).replace(/"/g, '""')}"`;

export const validateRegexPatterns = (patterns, field) => {
  const errors = [];
  for (const pattern of patterns || []) {
    try {
      new RegExp(pattern);
    } catch (err) {
      errors.push({
        field,
        pattern,
        message: err?.message || 'Invalid regular expression'
      });
    }
  }
  return errors;
};

export const scoreCase = (c, out) => {
  const missingOutput = typeof out !== 'string' || !out.trim();
  const value = String(out ?? '');
  const lowered = value.toLocaleLowerCase();
  const req = c.required || [];
  const bad = c.forbidden || [];
  const patterns = c.regex || [];
  const blocked = c.forbiddenRegex || [];

  const missing = req.filter((x) => !lowered.includes(String(x).toLocaleLowerCase()));
  const hit = bad.filter((x) => lowered.includes(String(x).toLocaleLowerCase()));

  const regexErrors = [];
  const regexMissing = [];
  for (const pattern of patterns) {
    try {
      const re = new RegExp(pattern);
      if (!re.test(value)) regexMissing.push(pattern);
    } catch (err) {
      regexErrors.push({
        field: 'regex',
        pattern,
        message: err?.message || 'Invalid regular expression'
      });
    }
  }

  const regexHit = [];
  for (const pattern of blocked) {
    try {
      const re = new RegExp(pattern);
      if (re.test(value)) regexHit.push(pattern);
    } catch (err) {
      // Never treat an invalid forbiddenRegex as a matched pattern; surface the syntax error instead.
      regexErrors.push({
        field: 'forbiddenRegex',
        pattern,
        message: err?.message || 'Invalid regular expression'
      });
    }
  }

  const minChars = Number(c.minChars || 0);
  const maxChars = Number(c.maxChars || 0);
  const lengthOk = value.length >= minChars && (!maxChars || value.length <= maxChars);

  const checks =
    1 +
    req.length +
    bad.length +
    patterns.length +
    blocked.length +
    (minChars > 0 ? 1 : 0) +
    (maxChars > 0 ? 1 : 0);

  const fails =
    (missingOutput ? 1 : 0) +
    missing.length +
    hit.length +
    regexMissing.length +
    regexHit.length +
    regexErrors.length +
    (!lengthOk ? 1 : 0);

  const score = missingOutput ? 0 : Math.round((100 * (checks - fails)) / checks);
  return {
    id: c.id,
    missingOutput,
    missing,
    hit,
    regexMissing,
    regexHit,
    regexErrors,
    lengthOk,
    score,
    passed: fails === 0
  };
};

export const parseCsv = (text) => {
  const rows = [];
  let row = [];
  let cell = '';
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (ch === '"' && quoted && text[i + 1] === '"') {
      cell += '"';
      i++;
    } else if (ch === '"') {
      quoted = !quoted;
    } else if (ch === ',' && !quoted) {
      row.push(cell);
      cell = '';
    } else if ((ch.charCodeAt(0) === 10 || ch.charCodeAt(0) === 13) && !quoted) {
      if (ch.charCodeAt(0) === 13 && text.charCodeAt(i + 1) === 10) i++;
      row.push(cell);
      if (row.some((v) => v !== '')) rows.push(row);
      row = [];
      cell = '';
    } else {
      cell += ch;
    }
  }
  row.push(cell);
  if (row.some((v) => v !== '')) rows.push(row);
  const headers = (rows.shift() || []).map((v) => v.trim());
  return rows.map((values) => Object.fromEntries(headers.map((h, i) => [h, values[i] ?? ''])));
};

const toPhraseList = (value, { isRegex = false } = {}) => {
  if (Array.isArray(value)) return value.map((v) => String(v).trim()).filter(Boolean);
  if (typeof value === 'string') {
    if (isRegex) {
      const trimmed = value.trim();
      return trimmed ? [trimmed] : [];
    }
    const sep = value.includes('|') ? '|' : ',';
    return value.split(sep).map((v) => v.trim()).filter(Boolean);
  }
  return [];
};

const interpolateVars = (template, variables) => {
  if (!variables || typeof variables !== 'object') return template;
  return String(template).replace(/\{\{(\w+)\}\}/g, (_, k) =>
    Object.prototype.hasOwnProperty.call(variables, k) ? String(variables[k]) : `{{${k}}}`
  );
};

export const extractImportRows = (payload) => {
  if (Array.isArray(payload)) return payload;
  if (!payload || typeof payload !== 'object') {
    throw Error('Dataset must contain an array of cases or a promptbench-lite/v1 object.');
  }
  if (Array.isArray(payload.cases)) return payload.cases;
  if (Array.isArray(payload.test_cases)) return payload.test_cases;

  if (payload.format === 'promptbench-lite/v1') {
    let vars = payload.variables || {};
    if (typeof vars === 'string') {
      try {
        vars = JSON.parse(vars);
      } catch {
        vars = {};
      }
    }
    const legacy = [];
    for (const [id, key] of [
      ['variant-a', 'promptA'],
      ['variant-b', 'promptB']
    ]) {
      if (typeof payload[key] === 'string' && payload[key].trim()) {
        legacy.push({
          id,
          prompt: interpolateVars(payload[key], vars),
          checks: {},
          tags: ['promptbench', id]
        });
      }
    }
    return legacy;
  }

  if (typeof payload.id === 'string' && typeof payload.prompt === 'string') {
    return [payload];
  }
  throw Error('Dataset must contain an array of cases or a promptbench-lite/v1 object.');
};

const firstDefined = (...values) => {
  for (const v of values) {
    if (v !== undefined && v !== null && v !== '') return v;
  }
  return undefined;
};

const parseNonNegInt = (value, field, caseId) => {
  if (value === undefined || value === null || value === '') return 0;
  if (typeof value === 'boolean') {
    throw Error(`Case "${caseId}": ${field} must be a non-negative integer.`);
  }
  const num = Number(value);
  if (!Number.isInteger(num) || num < 0) {
    throw Error(`Case "${caseId}": ${field} must be a non-negative integer.`);
  }
  return num;
};

export const parseImportDataset = (text, filename = 'cases.json') => {
  const cleanText = String(text ?? '').replace(/^\uFEFF/, '');
  const lower = String(filename || '').toLowerCase();
  let rows;
  if (lower.endsWith('.jsonl')) {
    rows = cleanText.trim().split(/\r?\n/).filter((line) => line.trim()).map((line) => JSON.parse(line));
  } else if (lower.endsWith('.json')) {
    rows = extractImportRows(JSON.parse(cleanText));
  } else {
    rows = parseCsv(cleanText);
  }

  if (!Array.isArray(rows)) {
    throw Error('Dataset must contain an array of cases.');
  }

  const cases = rows
    .map((c, i) => {
      if (!c || typeof c !== 'object') return null;
      const checks = c.checks && typeof c.checks === 'object' ? c.checks : {};
      const id = String(c.id || c.test_id || `case-${i + 1}`).trim();
      const prompt = String(c.prompt || c.input || '');
      const required = toPhraseList(
        firstDefined(c.required, c.must_contain, checks.must_contain, c['required phrases'], c.required_phrases)
      );
      const forbidden = toPhraseList(
        firstDefined(c.forbidden, c.must_not_contain, checks.must_not_contain, c['forbidden phrases'], c.forbidden_phrases)
      );
      const regex = toPhraseList(firstDefined(c.regex, c.matches_regex, checks.matches_regex), { isRegex: true });
      const forbiddenRegex = toPhraseList(
        firstDefined(c.forbiddenRegex, c.must_not_match_regex, checks.must_not_match_regex),
        { isRegex: true }
      );
      const minChars = parseNonNegInt(
        firstDefined(c.minChars, c.min_chars, checks.min_chars, c['minimum characters'], c['min chars']),
        'minChars',
        id
      );
      const maxChars = parseNonNegInt(
        firstDefined(c.maxChars, c.max_chars, checks.max_chars),
        'maxChars',
        id
      );
      const tag = String(
        c.tag || c.category || (Array.isArray(c.tags) && c.tags.length ? c.tags.join(', ') : 'Imported')
      );
      return { id, prompt, required, forbidden, regex, forbiddenRegex, minChars, maxChars, tag };
    })
    .filter((c) => c && c.id && c.prompt.trim());

  if (!cases.length) throw Error('No valid rows. Each case needs an id and prompt.');
  if (new Set(cases.map((c) => c.id)).size !== cases.length) {
    throw Error('Dataset contains duplicate test IDs.');
  }
  return cases;
};

export const parseImportOutputs = (text, filename = 'outputs.json') => {
  const cleanText = String(text ?? '').replace(/^\uFEFF/, '');
  const lower = String(filename || '').trim().toLowerCase();
  const isJsonl = lower.endsWith('.jsonl');
  const isJson = lower.endsWith('.json');
  if (!isJsonl && !isJson) {
    throw Error('Unsupported output file format. Use .json or .jsonl.');
  }
  if (!cleanText.trim()) {
    throw Error('Output file is empty.');
  }

  let rows;
  if (isJsonl) {
    const lines = cleanText.trim().split(/\r?\n/).filter((line) => line.trim());
    rows = lines.map((line, index) => {
      try {
        return JSON.parse(line);
      } catch (err) {
        throw Error(`Malformed JSONL on line ${index + 1}: ${err?.message || 'Invalid JSON'}`);
      }
    });
  } else {
    const parsed = JSON.parse(cleanText);
    rows = Array.isArray(parsed) ? parsed : (parsed?.outputs || parsed?.records || []);
    if (!Array.isArray(rows)) {
      throw Error('Output file must contain an array of {id, output} records.');
    }
  }

  const outputs = {};
  let count = 0;
  for (const row of rows) {
    if (!row || typeof row !== 'object') continue;
    const id = String(row.id || row.test_id || '').trim();
    const output = row.output ?? row.response ?? row.text;
    if (id && typeof output === 'string') {
      outputs[id] = output;
      count++;
    }
  }
  if (!count) {
    throw Error('No valid {id, output} records found.');
  }
  return { outputs, count };
};

const RETRYABLE_STATUSES = new Set([429, 500, 502, 503, 504]);

const parseRetryAfterMs = (headerValue) => {
  if (!headerValue) return null;
  const seconds = Number(headerValue);
  if (Number.isFinite(seconds) && seconds >= 0) {
    return Math.min(seconds * 1000, 30000);
  }
  return null;
};

export const fetchWithRetry = async (
  url,
  options = {},
  {
    timeoutMs = 25000,
    maxAttempts = 3,
    baseDelayMs = 1000,
    fetchImpl = fetch,
    sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
  } = {}
) => {
  let lastError = null;
  for (let attempt = 0; attempt < maxAttempts; attempt++) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const response = await fetchImpl(url, { ...options, signal: controller.signal });
      clearTimeout(timer);
      if (response.ok) return response;

      if (!RETRYABLE_STATUSES.has(response.status) || attempt + 1 >= maxAttempts) {
        if (response.status === 429) {
          throw Error('Free model rate limit reached. Wait a minute and retry.');
        }
        throw Error(`Free model service returned HTTP ${response.status}`);
      }

      const retryAfterHeader =
        typeof response.headers?.get === 'function' ? response.headers.get('Retry-After') : null;
      const delayMs = parseRetryAfterMs(retryAfterHeader) ?? Math.min(baseDelayMs * 2 ** attempt, 30000);
      await sleep(delayMs);
    } catch (err) {
      clearTimeout(timer);
      if (err?.name === 'AbortError') {
        lastError = Error(`Request timed out after ${Math.round(timeoutMs / 1000)}s`);
      } else if (err?.message && (err.message.startsWith('Free model') || err.message.startsWith('Request timed out'))) {
        throw err;
      } else {
        lastError = err instanceof Error ? err : Error(String(err));
      }
      if (attempt + 1 >= maxAttempts) {
        throw lastError;
      }
      await sleep(Math.min(baseDelayMs * 2 ** attempt, 30000));
    }
  }
  throw lastError || Error('Request failed');
};
