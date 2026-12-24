import test from 'node:test';
import assert from 'node:assert/strict';
import {
  csvCell,
  fetchWithRetry,
  parseImportDataset,
  sanitizeCsvCell,
  scoreCase,
  validateRegexPatterns
} from '../src/evalUtils.js';

test('scoreCase surfaces invalid forbiddenRegex instead of returning true match', () => {
  const result = scoreCase(
    {
      id: 'case-1',
      prompt: 'Test',
      required: [],
      forbidden: [],
      regex: [],
      forbiddenRegex: ['['],
      minChars: 0,
      maxChars: 0
    },
    'A completely normal output.'
  );

  assert.equal(result.passed, false);
  assert.deepEqual(result.regexHit, []);
  assert.equal(result.regexErrors.length, 1);
  assert.equal(result.regexErrors[0].field, 'forbiddenRegex');
  assert.equal(result.regexErrors[0].pattern, '[');
  assert.equal(validateRegexPatterns(['['], 'forbiddenRegex').length, 1);
  assert.equal(validateRegexPatterns(['\\bsecret\\b'], 'forbiddenRegex').length, 0);
});

test('sanitizeCsvCell prefixes spreadsheet formula triggers', () => {
  for (const ch of ['=', '+', '-', '@', '\t', '\r']) {
    assert.equal(sanitizeCsvCell(`${ch}CMD()`), `'${ch}CMD()`);
    assert.equal(csvCell(`${ch}CMD()`), `"'${ch}CMD()"`);
  }
  assert.equal(sanitizeCsvCell('safe value'), 'safe value');
  assert.equal(csvCell('a "b" c'), '"a ""b"" c"');
});

test('parseImportDataset supports promptbench-lite/v1 cases and legacy payloads', () => {
  const v1 = JSON.stringify({
    format: 'promptbench-lite/v1',
    version: 1,
    cases: [
      {
        id: 'variant-a',
        prompt: 'Pitch Aether OS',
        checks: { must_contain: ['Aether'], min_chars: 10 },
        tags: ['promptbench', 'variant-a']
      }
    ]
  });
  const parsed = parseImportDataset(v1, 'promptbench-lite.json');
  assert.equal(parsed.length, 1);
  assert.equal(parsed[0].id, 'variant-a');
  assert.deepEqual(parsed[0].required, ['Aether']);
  assert.equal(parsed[0].minChars, 10);

  const legacy = JSON.stringify({
    format: 'promptbench-lite/v1',
    promptA: 'Hello {{name}}',
    promptB: 'Bye {{name}}',
    variables: '{"name":"Ada"}'
  });
  const parsedLegacy = parseImportDataset(legacy, 'legacy.json');
  assert.deepEqual(parsedLegacy.map((c) => c.prompt), ['Hello Ada', 'Bye Ada']);

  const withBom = parseImportDataset(`\uFEFF${v1}`, 'bom.json');
  assert.equal(withBom[0].id, 'variant-a');

  assert.throws(
    () => parseImportDataset('id,prompt,minChars\na,Hello,notanumber\n', 'bad.csv'),
    /non-negative integer/
  );
  assert.throws(
    () => parseImportDataset('id,prompt,minChars\na,Hello,-5\n', 'neg.csv'),
    /non-negative integer/
  );
});

test('fetchWithRetry retries transient 503/AbortError and stops on permanent 401', async () => {
  let calls = 0;
  const res = await fetchWithRetry(
    'https://example.test/api',
    { method: 'POST' },
    {
      timeoutMs: 500,
      maxAttempts: 3,
      baseDelayMs: 1,
      sleep: async () => {},
      fetchImpl: async () => {
        calls++;
        if (calls === 1) {
          return { ok: false, status: 503, headers: { get: () => null } };
        }
        return { ok: true, status: 200, json: async () => ({ ok: true }) };
      }
    }
  );
  assert.equal(res.status, 200);
  assert.equal(calls, 2);

  let authCalls = 0;
  await assert.rejects(
    () =>
      fetchWithRetry(
        'https://example.test/api',
        { method: 'POST' },
        {
          maxAttempts: 3,
          sleep: async () => {},
          fetchImpl: async () => {
            authCalls++;
            return { ok: false, status: 401, headers: { get: () => null } };
          }
        }
      ),
    /HTTP 401/
  );
  assert.equal(authCalls, 1);

  let timeoutCalls = 0;
  await assert.rejects(
    () =>
      fetchWithRetry(
        'https://example.test/api',
        { method: 'POST' },
        {
          timeoutMs: 10,
          maxAttempts: 2,
          baseDelayMs: 1,
          sleep: async () => {},
          fetchImpl: async (_url, { signal }) => {
            timeoutCalls++;
            return await new Promise((_resolve, reject) => {
              signal.addEventListener('abort', () => {
                const err = new Error('Aborted');
                err.name = 'AbortError';
                reject(err);
              });
            });
          }
        }
      ),
    /timed out/i
  );
  assert.equal(timeoutCalls, 2);
});
