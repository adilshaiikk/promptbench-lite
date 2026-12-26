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
