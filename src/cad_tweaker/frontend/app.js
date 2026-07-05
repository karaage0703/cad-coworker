// cad-coworker frontend entry point.
// T4.4 — スクリプト一覧の取得 + 選択時の params ロード（コントロール生成と viewer は後段）。
import { renderControls } from "/controls.js";

const state = {
  scriptId: null,
  paramSpecs: [],
  values: {},
  ws: null,
  pendingRequestId: 0,
};

const $select = document.getElementById("script-select");
const $status = document.getElementById("status");
const $controls = document.getElementById("controls");
const $errorBanner = document.getElementById("error-banner");

function setStatus(text, level = "") {
  $status.textContent = text;
  $status.className = "status " + level;
}

function showErrorBanner(message) {
  $errorBanner.textContent = message;
  $errorBanner.hidden = false;
}

function hideErrorBanner() {
  $errorBanner.hidden = true;
}

function humanizeBuildError(message) {
  // "BuildTimeoutError: build exceeded 30.0s" 等の整形
  if (/BuildTimeout/.test(message)) {
    const m = message.match(/exceeded\s+([\d.]+)s/);
    const sec = m ? m[1] : "30";
    return `ビルドが ${sec} 秒で打ち切られました`;
  }
  return message;
}

async function fetchJson(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${r.status} ${r.statusText}`);
  return r.json();
}

async function loadScripts() {
  setStatus("loading scripts...", "busy");
  try {
    const scripts = await fetchJson("/api/scripts");
    $select.innerHTML = "";
    if (!scripts.length) {
      const opt = document.createElement("option");
      opt.textContent = "(no scripts found)";
      opt.disabled = true;
      $select.appendChild(opt);
      setStatus("no scripts in directory", "error");
      return;
    }
    for (const s of scripts) {
      const opt = document.createElement("option");
      opt.value = s.id;
      opt.textContent = s.error ? `${s.name} (error)` : s.name;
      $select.appendChild(opt);
    }
    setStatus(`${scripts.length} script(s) loaded`, "ok");
    await selectScript(scripts[0].id);
  } catch (e) {
    setStatus(`failed to list scripts: ${e.message}`, "error");
  }
}

async function selectScript(scriptId) {
  setStatus(`loading params: ${scriptId}`, "busy");
  hideErrorBanner();
  state.scriptId = scriptId;
  try {
    const body = await fetchJson(`/api/scripts/${encodeURIComponent(scriptId)}/params`);
    if (body.info.error) {
      setStatus("parse error", "error");
      showErrorBanner(`パースエラー:\n${body.info.error}`);
      $controls.innerHTML = `<p style="color:#ff7676">${body.info.error}</p>`;
      return;
    }
    state.paramSpecs = body.params;
    state.values = Object.fromEntries(body.params.map((p) => [p.name, p.value]));
    renderControls($controls, body.params, onParamChange);
    setStatus(`params: ${body.params.length}`, "ok");
    requestBuild("draft");
  } catch (e) {
    setStatus(`failed to load params: ${e.message}`, "error");
  }
}

// T5.1 / T5.2 — throttle + trailing + 2 段品質
//
// trailing-only debounce だとドラッグを止めないと一度も発火しないため、
// throttle（最低 DRAFT_THROTTLE_MS 間隔で leading + trailing）に変更している。
// 過剰送信は worker の stale 破棄（queue maxsize=1）で吸収される。
const DRAFT_THROTTLE_MS = 80;
let lastDraftFireAt = 0;
let draftTrailingTimer = null;

function scheduleDraft() {
  const now = Date.now();
  const since = now - lastDraftFireAt;
  if (since >= DRAFT_THROTTLE_MS) {
    if (draftTrailingTimer !== null) {
      clearTimeout(draftTrailingTimer);
      draftTrailingTimer = null;
    }
    lastDraftFireAt = now;
    requestBuild("draft");
  } else {
    if (draftTrailingTimer !== null) clearTimeout(draftTrailingTimer);
    draftTrailingTimer = setTimeout(() => {
      draftTrailingTimer = null;
      lastDraftFireAt = Date.now();
      requestBuild("draft");
    }, DRAFT_THROTTLE_MS - since);
  }
}

function flushHigh() {
  if (draftTrailingTimer !== null) {
    clearTimeout(draftTrailingTimer);
    draftTrailingTimer = null;
  }
  lastDraftFireAt = Date.now();
  requestBuild("high");
}

function onParamChange(name, value, opts = {}) {
  state.values[name] = value;
  if (opts.final) {
    flushHigh();
  } else {
    scheduleDraft();
  }
}

function requestBuild(quality) {
  if (!state.ws || state.ws.readyState !== WebSocket.OPEN) return;
  const reqId = `r${++state.pendingRequestId}`;
  const payload = {
    type: "build",
    request_id: reqId,
    script_id: state.scriptId,
    params: state.values,
    quality,
  };
  state.ws.send(JSON.stringify(payload));
}

function connectWs() {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  const ws = new WebSocket(`${proto}//${location.host}/ws/build`);
  state.ws = ws;
  ws.addEventListener("open", () => {
    setStatus("ws connected", "ok");
  });
  ws.addEventListener("close", () => {
    setStatus("ws disconnected", "error");
    state.ws = null;
    // 簡易再接続
    setTimeout(connectWs, 1000);
  });
  ws.addEventListener("message", (ev) => {
    let msg;
    try {
      msg = JSON.parse(ev.data);
    } catch {
      return;
    }
    handleWsMessage(msg);
  });
}

function handleWsMessage(msg) {
  switch (msg.type) {
    case "accepted":
      // 何もしない（必要なら spinner）
      break;
    case "result": {
      const ms = msg.elapsed_ms ?? 0;
      const hit = msg.cache_hit ? " (cache)" : "";
      setStatus(`build ok: ${ms}ms${hit}`, "ok");
      hideErrorBanner();
      window.dispatchEvent(new CustomEvent("cad-mesh", { detail: msg.mesh }));
      break;
    }
    case "cancelled":
      // stale 破棄。何もしない（次の result を待つ）
      break;
    case "error": {
      const msgText = humanizeBuildError(msg.message ?? "build failed");
      setStatus("build error", "error");
      const detail = msg.traceback ? `${msgText}\n\n${msg.traceback}` : msgText;
      showErrorBanner(detail);
      break;
    }
  }
}

$select.addEventListener("change", (e) => selectScript(e.target.value));

const $exportBtn = document.getElementById("export-stl");
const $downloadLink = document.getElementById("download-link");

async function exportStl() {
  if (!state.scriptId) return;
  $exportBtn.disabled = true;
  $downloadLink.hidden = true;
  setStatus("exporting STL...", "busy");
  try {
    const r = await fetch("/api/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        script_id: state.scriptId,
        params: state.values,
        format: "stl",
      }),
    });
    if (!r.ok) {
      const txt = await r.text();
      throw new Error(`${r.status}: ${txt.slice(0, 200)}`);
    }
    const body = await r.json();
    $downloadLink.href = body.download_url;
    $downloadLink.download = body.filename;
    $downloadLink.textContent = `${body.filename} (${(body.size / 1024).toFixed(1)}KB)`;
    $downloadLink.hidden = false;
    setStatus(`STL ready: ${body.size}B`, "ok");
  } catch (e) {
    setStatus(`export failed: ${e.message}`, "error");
  } finally {
    $exportBtn.disabled = false;
  }
}

$exportBtn.addEventListener("click", exportStl);

const $saveBtn = document.getElementById("save-params");

async function saveParams() {
  if (!state.scriptId) return;
  $saveBtn.disabled = true;
  setStatus("saving params...", "busy");
  try {
    const r = await fetch("/api/save", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        script_id: state.scriptId,
        params: state.values,
      }),
    });
    if (!r.ok) {
      const txt = await r.text();
      throw new Error(`${r.status}: ${txt.slice(0, 200)}`);
    }
    const body = await r.json();
    setStatus(`saved: ${body.updated.length} param(s) → ${body.script_id}.py`, "ok");
  } catch (e) {
    setStatus(`save failed: ${e.message}`, "error");
  } finally {
    $saveBtn.disabled = false;
  }
}

$saveBtn.addEventListener("click", saveParams);

connectWs();
loadScripts();
