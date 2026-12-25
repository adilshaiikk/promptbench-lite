import test from 'node:test';
import assert from 'node:assert/strict';
import { scoreCase, parseImportDataset, validateRegexPatterns } from '../src/evalUtils.js';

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
