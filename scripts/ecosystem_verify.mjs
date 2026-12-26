import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const require = createRequire(import.meta.url);
const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const liteRoot = path.resolve(scriptDir, "..");
const workspaceRoot = path.resolve(liteRoot, "..");

const outArg = process.argv.find((a) => a.startsWith("--out="));
const outPath = outArg ? outArg.slice("--out=".length) : null;

async function runCheck(name, fn) {
  const start = performance.now();
  try {
    const details = await fn();
    return {
      module: name,
      status: "PASS",
      exitCode: 0,
      durationMs: +(performance.now() - start).toFixed(2),
      details,
      error: null
    };
  } catch (err) {
    return {
      module: name,
      status: "FAIL",
      exitCode: 1,
      durationMs: +(performance.now() - start).toFixed(2),
      details: null,
      error: err instanceof Error ? err.message : String(err)
    };
  }
}

const results = [];

// 1. PromptBench -> PromptBench Lite v1 contract
results.push(await runCheck("integration", async () => {
  const pbPath = path.join(workspaceRoot, "prompt-bench", "app.js");
  const evalUtilsUrl = pathToFileURL(path.join(liteRoot, "src", "evalUtils.js")).href;
  const pb = require(pbPath);
  const lite = await import(evalUtilsUrl);

  const res = pb.buildPromptBenchLitePayload({
    varsInput: '{"name":"World"}',
    systemA: "You are concise.",
    developerA: "",
    promptA: "Greet {{name}} in one sentence.",
    systemB: "",
    developerB: "",
    promptB: "Say hello to {{name}} politely."
  });
  assert.equal(res.error, null);
  assert.equal(res.payload.format, "promptbench-lite/v1");
  assert.equal(res.payload.version, 1);
  assert.equal(res.payload.cases.length, 2);

  const parsed = lite.parseImportPackage(JSON.stringify(res.payload), "promptbench-lite.json");
  assert.equal(parsed.cases.length, 2);
  assert.deepEqual(parsed.cases.map((c) => c.id), ["variant-a", "variant-b"]);
  assert.equal(parsed.metadata?.format, "promptbench-lite/v1");
  assert.throws(() => lite.parseImportPackage("{not valid json", "promptbench-lite.json"));
  return { cases: parsed.cases.length, keys: parsed.cases.map((c) => c.id) };
}));

// 2. NEURAL mathematical verification
results.push(await runCheck("neural", async () => {
  const nePath = path.join(workspaceRoot, "neural-viz", "neural-engine.js");
  const NE = require(nePath);
  const xor = NE.getDataset("xor", 42).samples;
  assert.equal(xor.length, 4);

  const netA = NE.createNetwork([2, 6, 1], "tanh", "sigmoid", NE.createRng(42));
  const netB = NE.createNetwork([2, 6, 1], "tanh", "sigmoid", NE.createRng(42));
  assert.deepEqual(NE.forward(netA, [0.5, -0.5]), NE.forward(netB, [0.5, -0.5]));

  const grad = NE.checkGradients(netA, xor);
  assert.ok(grad.passed, "Gradient check failed");

  for (let i = 0; i < 300; i++) NE.trainStep(netA, xor, 0.2);
  const acc = NE.computeAccuracy(netA, xor);
  const loss = NE.computeLoss(netA, xor);
  assert.ok(Number.isFinite(loss) && acc >= 0.75);
  return { deterministic: true, gradPassed: grad.passed, xorAcc: acc, loss: +loss.toFixed(4) };
}));

// 3. SIGNAL DSP verification
results.push(await runCheck("signal", async () => {
  const dspPath = path.join(workspaceRoot, "signal-rf", "dsp-engine.js");
  const DSP = require(dspPath);
  const N = 1024;
  const re = new Float64Array(N);
  const im = new Float64Array(N);
  for (let n = 0; n < N; n++) re[n] = Math.sin((2 * Math.PI * 64 * n) / N);
  DSP.fftRadix2(re, im);

  let peakBin = 0, peakMag = 0;
  for (let k = 0; k <= N / 2; k++) {
    const m = Math.hypot(re[k], im[k]);
    if (m > peakMag) { peakMag = m; peakBin = k; }
  }
  assert.equal(peakBin, 64);

  const impRe = new Float64Array([1, 0, 0, 0, 0, 0, 0, 0]);
  const impIm = new Float64Array(8);
  DSP.fftRadix2(impRe, impIm);
  let maxImpErr = 0;
  for (let k = 0; k < 8; k++) maxImpErr = Math.max(maxImpErr, Math.abs(impRe[k] - 1), Math.abs(impIm[k]));
  assert.ok(maxImpErr < 1e-12);

  const snr = DSP.computeSnrDb(new Float64Array([Math.sqrt(10)]), new Float64Array([1]));
  assert.ok(Math.abs(snr - 10) < 1e-9);
  assert.ok(Math.abs(DSP.clampToNyquist(100, 128) - 60.8) < 1e-9);
  assert.equal(DSP.clampToNyquist(100, 128, 1.0), 64);
  return { peakBin, maxImpErr: +maxImpErr.toExponential(2), snrDb: snr };
}));

const passed = results.filter((r) => r.status === "PASS").length;
const summary = {
  total: results.length,
  passed,
  failed: results.length - passed,
  overall: passed === results.length ? "PASS" : "FAIL",
  results
};

for (const r of results) {
  console.log(`[${r.status}] ${r.module} (${r.durationMs}ms, exit=${r.exitCode})`);
  if (r.error) console.error(`  ERROR: ${r.error}`);
}
console.log(`TOTAL: ${passed}/${results.length} PASS`);
console.log(`OVERALL: ${summary.overall}`);

if (outPath) {
  fs.writeFileSync(outPath, JSON.stringify(summary, null, 2), "utf8");
}

process.exit(passed === results.length ? 0 : 1);
