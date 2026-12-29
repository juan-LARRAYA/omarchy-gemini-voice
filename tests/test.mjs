#!/usr/bin/env node
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { existsSync, mkdtempSync, mkdirSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import {
  HighPassFilter,
  analyzePcm16,
  buildSystemInstruction,
  executeTool,
  getToolDeclarations,
  loadConfig,
  readDesktopEntry,
  safeChildEnv,
  sanitizeAgentName,
  sanitizeLogText,
  sanitizeUiMarkup,
  toNumber,
  validateHerdrId,
  validateHttpUrl,
  validateApiKeyText,
  validateHyprAddress,
  wrapUntrusted,
} from "../bin/omarchy-gemini-voice.mjs";

const ROOT = dirname(dirname(fileURLToPath(import.meta.url)));

// 1. Audio HPF removes DC offset while preserving 440 Hz speech-band energy
{
  const hpf = new HighPassFilter(0.967);
  const n = 8000;
  const buf = Buffer.alloc(n * 2);
  const view = new Int16Array(buf.buffer, buf.byteOffset, n);
  for (let i = 0; i < n; i++) {
    view[i] = Math.round(2000 + 8000 * Math.sin((2 * Math.PI * 440 * i) / 16000));
  }
  const out = hpf.process(buf);
  const outView = new Int16Array(out.buffer, out.byteOffset, n);
  let dcSum = 0;
  let sqSum = 0;
  for (let i = 2000; i < n; i++) {
    dcSum += outView[i];
    sqSum += outView[i] * outView[i];
  }
  const dc = Math.abs(dcSum / (n - 2000));
  const rms = Math.sqrt(sqSum / (n - 2000));
  assert.ok(dc < 30, `expected DC < 30 after HPF, got ${dc}`);
  assert.ok(rms > 4500, `expected 440Hz RMS > 4500 after HPF, got ${rms}`);
  console.log("PASS hpf_dc_and_speech", { dc: Number(dc.toFixed(2)), rms: Math.round(rms) });
}

// 2. analyzePcm16 quiet floor vs speech
{
  assert.equal(analyzePcm16(Buffer.alloc(1600)), 0);
  const loud = Buffer.alloc(1600);
  const lv = new Int16Array(loud.buffer, loud.byteOffset, 800);
  for (let i = 0; i < 800; i++) lv[i] = Math.round(9000 * Math.sin((2 * Math.PI * 300 * i) / 16000));
  const lvl = analyzePcm16(loud);
  assert.ok(lvl > 0.3 && lvl <= 1);
  console.log("PASS analyze_pcm16", { lvl: Number(lvl.toFixed(3)) });
}

// 3. Security regressions: markup, Lua/ID/URL/SSRF/log/nonce/env sanitization
{
  const evilMarkup = '<img src="https://example.invalid/t.png"><b>hi</b>\u0007&';
  const cleaned = sanitizeUiMarkup(evilMarkup, 120);
  assert.ok(!cleaned.includes("<") && !cleaned.includes(">") && !cleaned.includes("\u0007"));

  assert.equal(validateHyprAddress("0x555eb2cd84e0"), "0x555eb2cd84e0");
  assert.equal(validateHyprAddress('0x1"); os.execute("id'), null);

  assert.equal(validateHerdrId("w2:p2V"), "w2:p2V");
  assert.equal(validateHerdrId("-flag"), null);
  assert.equal(validateHerdrId("w2:p2V; rm -rf /"), null);

  assert.equal(validateHttpUrl("https://omarchy.org").ok, true);
  assert.equal(validateHttpUrl("omarchy.org").ok, true);
  assert.equal(validateHttpUrl("file:///etc/passwd").ok, false);
  assert.equal(validateHttpUrl("javascript:alert(1)").ok, false);
  assert.equal(validateHttpUrl("http://127.0.0.1:8080/admin").ok, false);
  assert.equal(validateHttpUrl("http://localhost:3000").ok, false);
  assert.equal(validateHttpUrl("http://169.254.169.254/latest").ok, false);
  assert.equal(validateHttpUrl("https://example.com/\r\nInjected").ok, false);
  assert.equal(validateHttpUrl("http://127.0.0.1:8080", { allowLocal: true }).ok, true);

  const redacted = sanitizeLogText("wss://x?key=AIzaSySecret12345678901234567890");
  assert.ok(!redacted.includes("AIzaSySecret"));

  const prevEnv = process.env.GEMINI_API_KEY;
  process.env.GEMINI_API_KEY = "AIzaTestLeakCheck0000000000000";
  const childEnv = safeChildEnv();
  assert.equal(childEnv.GEMINI_API_KEY, undefined);
  assert.equal(childEnv.GOOGLE_API_KEY, undefined);
  if (prevEnv === undefined) delete process.env.GEMINI_API_KEY;
  else process.env.GEMINI_API_KEY = prevEnv;

  const framed = wrapUntrusted("CLIPBOARD", "hello");
  assert.match(framed, /--- BEGIN UNTRUSTED CLIPBOARD \([0-9a-f]{12}\) ---/);

  assert.equal(toNumber("4"), 4);
  assert.equal(toNumber("not-a-num"), null);
  assert.match(sanitizeAgentName("Investigar VPN!!", "agy"), /^[a-z][a-z0-9_-]{0,31}$/);
  console.log("PASS security_regressions");
}

// 4. Security regressions: tool guards (launch_app CLI block, opt-in gates, theme traversal, music SSRF)
{
  const safeCfg = { ...loadConfig(), allowShell: false, allowWorker: false, allowKeyboard: false, allowLocalUrls: false };

  assert.equal((await executeTool("open_url", { url: "file:///etc/passwd" }, { cfg: safeCfg })).ok, false);
  assert.equal((await executeTool("open_url", { url: "http://127.0.0.1:8080" }, { cfg: safeCfg })).ok, false);
  assert.equal((await executeTool("launch_app", { command: "foot; id" }, { cfg: safeCfg })).ok, false);
  assert.equal((await executeTool("launch_app", { command: "/usr/bin/python3" }, { cfg: safeCfg })).ok, false);
  assert.equal((await executeTool("launch_app", { command: "python3" }, { cfg: safeCfg })).ok, false);
  assert.equal((await executeTool("launch_app", { command: "rm -rf /tmp/x" }, { cfg: safeCfg })).ok, false);
  assert.equal((await executeTool("manage_window", { action: "focus", address: '0x1"); os.execute("id' }, { cfg: safeCfg })).ok, false);
  assert.equal((await executeTool("control_system", { theme: "../evil" }, { cfg: safeCfg })).ok, false);
  assert.equal((await executeTool("control_system", { theme: "--help" }, { cfg: safeCfg })).ok, false);
  assert.equal((await executeTool("run_shell", { command: "echo hi" }, { cfg: safeCfg })).ok, false);
  assert.equal((await executeTool("type_text", { text: "hi" }, { cfg: safeCfg })).ok, false);
  assert.equal((await executeTool("press_keys", { keys: "Return" }, { cfg: safeCfg })).ok, false);
  assert.equal((await executeTool("control_music", { action: "--exec" }, { cfg: safeCfg })).ok, false);
  assert.equal((await executeTool("control_music", { action: "play", query: "http://127.0.0.1:9000/a.mp3" }, { cfg: safeCfg })).ok, false);
  assert.equal((await executeTool("control_herdr", { action: "launch", agent: "shell" }, { cfg: safeCfg })).ok, false);
  const noScreenCfg = { ...safeCfg, allowScreenshots: false, allowClipboard: false };
  const shotBlocked = await executeTool("take_screenshot", {}, { cfg: noScreenCfg });
  assert.equal(shotBlocked.ok, false);
  assert.match(shotBlocked.error, /allowScreenshots/);
  const clipReadBlocked = await executeTool("clipboard", { action: "read" }, { cfg: noScreenCfg });
  assert.equal(clipReadBlocked.ok, false);
  assert.match(clipReadBlocked.error, /allowClipboard/);
  const clipWriteBlocked = await executeTool("clipboard", { action: "write", text: "secret" }, { cfg: noScreenCfg });
  assert.equal(clipWriteBlocked.ok, false);
  assert.match(clipWriteBlocked.error, /allowClipboard/);
  const mouseNoScreenCfg = { ...noScreenCfg, allowMouse: true };
  for (const action of ["click", "move"]) {
    const mouseBlocked = await executeTool("mouse", { action, monitor: "eDP-1", x: 500, y: 500 }, { cfg: mouseNoScreenCfg });
    assert.equal(mouseBlocked.ok, false);
    assert.match(mouseBlocked.error, /allowScreenshots/);
  }
  console.log("PASS tool_security_guards");
}

// 5. QML static UI safety & public portability check (zero hardcoded /home/<user>)
{
  const qml = readFileSync(join(ROOT, "BarWidget.qml"), "utf8");
  const textBlocks = qml.match(/Text\s*\{[\s\S]*?\}/g) || [];
  assert.ok(textBlocks.length >= 6);
  for (const blk of textBlocks) {
    assert.ok(blk.includes("textFormat: Text.PlainText"), `Text block missing Text.PlainText:\n${blk}`);
  }
  const homePathRe = /\/home\/[A-Za-z0-9._-]+\//;
  for (const rel of ["BarWidget.qml", "bin/omarchy-gemini-voice.mjs", "bin/omarchy-gemini-music.py", "README.md"]) {
    const src = readFileSync(join(ROOT, rel), "utf8");
    assert.ok(!homePathRe.test(src), `${rel} must not contain hardcoded /home/<user>/ paths`);
  }
  console.log("PASS qml_and_portability_checks", { textBlocks: textBlocks.length });
}

// 6. Python music SSRF unit test
{
  execFileSync(
    "python3",
    [
      "-c",
      `import importlib.util
spec = importlib.util.spec_from_file_location("m", "${join(ROOT, "bin/omarchy-gemini-music.py")}")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
assert m.is_safe_http_url("https://www.youtube.com/watch?v=abc")
assert not m.is_safe_http_url("http://127.0.0.1/test")
assert not m.is_safe_http_url("http://169.254.169.254/latest")
assert not m.is_safe_http_url("http://localhost:8080")
assert not m.is_safe_http_url("https://example.com/a\\r\\nb")
assert not m.is_safe_http_url("file:///etc/passwd")`,
    ],
    { encoding: "utf8" },
  );
  console.log("PASS music_ssrf_guards");
}

// 7. Declarations & i18n
{
  const cfg = { ...loadConfig(), allowShell: false, allowWorker: false, allowKeyboard: false, allowHerdr: true, allowScreenshots: true, allowClipboard: true };
  const names = new Set(getToolDeclarations(cfg).map((t) => t.name));
  assert.ok(names.has("control_herdr") && names.has("control_music") && names.has("switch_workspace") && names.has("take_screenshot") && names.has("clipboard"));
  assert.ok(!names.has("run_shell") && !names.has("run_agent_task") && !names.has("type_text"));
  const restricted = new Set(getToolDeclarations({ ...cfg, allowMouse: true, allowScreenshots: false, allowClipboard: false }).map((t) => t.name));
  assert.ok(!restricted.has("take_screenshot") && !restricted.has("clipboard") && !restricted.has("mouse"));
  const mouseWithScreen = new Set(getToolDeclarations({ ...cfg, allowMouse: true, allowScreenshots: true }).map((t) => t.name));
  assert.ok(mouseWithScreen.has("mouse") && mouseWithScreen.has("take_screenshot"));
  assert.ok(buildSystemInstruction({ ...cfg, language: "es" }).includes("SIEMPRE en español"));
  assert.ok(buildSystemInstruction({ ...cfg, language: "en" }).includes("natural, clear English"));
  console.log("PASS declarations_and_i18n", { safeDefaultTools: names.size });
}

// 8. Live safe execution checks (explicit opt-in cfg for run_shell, music status, Hyprland no-op)
{
  const optInCfg = { ...loadConfig(), allowShell: true };
  const sh = await executeTool("run_shell", { command: "echo ok-public-plugin" }, { cfg: optInCfg });
  assert.equal(sh.ok, true);
  assert.ok(sh.stdout.includes("ok-public-plugin"));

  const st = await executeTool("control_music", { action: "status" });
  assert.equal(st.ok, true);

  let hyprVerified = false;
  if (process.env.HYPRLAND_INSTANCE_SIGNATURE) {
    const activeWs = JSON.parse(execFileSync("hyprctl", ["activeworkspace", "-j"], { encoding: "utf8" }));
    const slot = ((activeWs.id - 1) % 10) + 1;
    const sw = await executeTool("switch_workspace", { workspace: String(slot) });
    assert.equal(sw.ok, true, `switch_workspace failed: ${sw.error || ""}`);
    hyprVerified = true;
  }
  console.log("PASS live_execution", { musicStatus: st.status, hyprVerified });
}

// 8b. launch_app allowlist (desktop entries) and config commands without an installer
{
  const tmp = mkdtempSync(join(tmpdir(), "gv-test-"));
  try {
    const apps = join(tmp, "applications");
    mkdirSync(apps);
    writeFileSync(join(apps, "gui.desktop"), "[Desktop Entry]\nType=Application\nName=Gui\nExec=gui %U\n");
    writeFileSync(join(apps, "tui.desktop"), "[Desktop Entry]\nType=Application\nTerminal=true\nExec=tui\n");
    writeFileSync(join(apps, "hidden.desktop"), "[Desktop Entry]\nType=Application\nHidden=true\nExec=hidden\n");
    writeFileSync(join(apps, "link.desktop"), "[Desktop Entry]\nType=Link\nURL=https://example.invalid\n");
    writeFileSync(join(apps, "fake.desktop"), "[Other Section]\nType=Application\nTerminal=true\n[Desktop Entry]\nType=Application\n");
    assert.deepEqual(readDesktopEntry("gui", [apps]), { terminal: false });
    assert.deepEqual(readDesktopEntry("TUI", [apps]), { terminal: true });
    assert.deepEqual(readDesktopEntry("fake", [apps]), { terminal: false });
    assert.equal(readDesktopEntry("hidden", [apps]), null);
    assert.equal(readDesktopEntry("link", [apps]), null);
    assert.equal(readDesktopEntry("missing", [apps]), null);

    const safeCfg = { ...loadConfig(), allowShell: false };
    for (const command of ["bash", "sh", "node", "python3", "rm", "curl", "env"]) {
      const r = await executeTool("launch_app", { command }, { cfg: safeCfg });
      assert.equal(r.ok, false, `launch_app must refuse ${command}`);
    }

    assert.equal(validateApiKeyText("  AIzaSyExample_Key-1234567890  "), "AIzaSyExample_Key-1234567890");
    assert.equal(validateApiKeyText("short"), null);
    assert.equal(validateApiKeyText("has spaces inside the key value here"), null);
    assert.equal(validateApiKeyText("x".repeat(20) + "\nsecond"), null);

    const engine = join(ROOT, "bin/omarchy-gemini-voice.mjs");
    const xdg = join(tmp, "config");
    const env = { ...process.env, XDG_CONFIG_HOME: xdg, GEMINI_API_KEY: "", GOOGLE_API_KEY: "" };
    const run = (args, input) => execFileSync("node", [engine, ...args], { env, input, encoding: "utf8", stdio: ["pipe", "pipe", "pipe"] });
    run(["set-key"], "AIzaSyExample_Key-1234567890\n");
    const keyFile = join(xdg, "omarchy-gemini-voice", "gemini-key");
    assert.equal(readFileSync(keyFile, "utf8"), "AIzaSyExample_Key-1234567890\n");
    assert.equal(statSync(keyFile).mode & 0o777, 0o600);
    assert.equal(statSync(join(xdg, "omarchy-gemini-voice")).mode & 0o777, 0o700);
    assert.throws(() => run(["set-key"], "bad key\n"));
    assert.equal(readFileSync(keyFile, "utf8"), "AIzaSyExample_Key-1234567890\n");

    run(["config", "allowShell", "true"]);
    run(["config", "allowScreenshots", "false"]);
    run(["config", "allowClipboard", "false"]);
    run(["config", "language", "es"]);
    assert.throws(() => run(["config", "allowShell", "yes"]));
    assert.throws(() => run(["config", "allowScreenshots", "no"]));
    assert.throws(() => run(["config", "allowClipboard", "0"]));
    assert.throws(() => run(["config", "unknownKey", "1"]));
    const cfgFile = join(xdg, "omarchy-gemini-voice", "config.json");
    assert.deepEqual(JSON.parse(readFileSync(cfgFile, "utf8")), {
      allowShell: true,
      allowScreenshots: false,
      allowClipboard: false,
      language: "es",
    });
    assert.equal(statSync(cfgFile).mode & 0o777, 0o600);
    const shown = JSON.parse(run(["config"]));
    assert.equal(shown.allowShell, true);
    assert.equal(shown.allowScreenshots, false);
    assert.equal(shown.allowClipboard, false);
    assert.equal(shown.language, "es");
    assert.equal(shown.allowMouse, false);
    // doctor exits 1 when a required dependency is missing (e.g. CI without PipeWire)
    const doctor = spawnSync("node", [engine, "doctor"], { env, encoding: "utf8" });
    assert.ok([0, 1].includes(doctor.status));
    assert.match(doctor.stdout, /API key: found/);

    // Warning when allowMouse is enabled without allowScreenshots (both orders)
    const mouseWarn = spawnSync("node", [engine, "config", "allowMouse", "true"], { env, encoding: "utf8" });
    assert.equal(mouseWarn.status, 0);
    assert.match(mouseWarn.stderr, /allowScreenshots/);
    const doctorMouseNoScreen = spawnSync("node", [engine, "doctor"], { env, encoding: "utf8" });
    assert.ok([0, 1].includes(doctorMouseNoScreen.status));
    assert.doesNotMatch(doctorMouseNoScreen.stdout, /Enabled tools:[^\n]*allowMouse/);
    assert.match(doctorMouseNoScreen.stdout, /Note:.*allowMouse.*allowScreenshots/);
    run(["config", "allowScreenshots", "true"]);
    const screenWarn = spawnSync("node", [engine, "config", "allowScreenshots", "false"], { env, encoding: "utf8" });
    assert.equal(screenWarn.status, 0);
    assert.match(screenWarn.stderr, /allowScreenshots/);

    // doctor empty fallback when all tool flags are false
    run(["config", "allowShell", "false"]);
    run(["config", "allowMouse", "false"]);
    run(["config", "allowHerdr", "false"]);
    const doctorNone = spawnSync("node", [engine, "doctor"], { env, encoding: "utf8" });
    assert.ok([0, 1].includes(doctorNone.status));
    assert.match(doctorNone.stdout, /Enabled tools: none\n/);
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
  console.log("PASS launch_allowlist_and_config_commands");
}

// 9. Omarchy plugin manifest & QML validation
{
  assert.ok(existsSync(join(ROOT, "manifest.json")));
  assert.ok(existsSync(join(ROOT, "i18n/en.json")));
  assert.ok(existsSync(join(ROOT, "i18n/es.json")));
  if (existsSync("/usr/share/omarchy/bin/omarchy")) {
    execFileSync("omarchy", ["plugin", "validate", ROOT], { encoding: "utf8" });
    console.log("PASS omarchy_plugin_validate");
  }
}

console.log("ALL OMARCHY-GEMINI-VOICE TESTS PASSED");
