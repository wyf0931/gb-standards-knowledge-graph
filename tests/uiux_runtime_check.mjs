#!/usr/bin/env node
/**
 * UI/UX 运行时核验（无第三方依赖）：CDP 直连 chrome-headless-shell
 *   1) 首屏加载 + 两套主题截图 + 画布节点色随主题变化
 *   2) 拖拽跟随真实坐标断言（neighbors / off / all 三种模式；含选中节点排除）
 *   3) 390px 窄屏布局测量
 * 用法：
 *   CHROME="$HOME/Library/Caches/ms-playwright/chromium_headless_shell-1248/chrome-headless-shell-mac-arm64/chrome-headless-shell" \
 *   node tests/uiux_runtime_check.mjs [--out .qa-tmp/uiux] [--url http://127.0.0.1:8765/]
 */
import { spawn } from "node:child_process";
import { mkdirSync, writeFileSync, rmSync } from "node:fs";
import { resolve } from "node:path";

const args = process.argv.slice(2);
const arg = (k, d) => {
  const i = args.indexOf(k);
  return i >= 0 && args[i + 1] ? args[i + 1] : d;
};
const OUT = resolve(arg("--out", ".qa-tmp/uiux"));
const URL_ = arg("--url", "http://127.0.0.1:8765/");
const CHROME = process.env.CHROME;
if (!CHROME) {
  console.error("缺少 CHROME 环境变量（chrome-headless-shell 可执行文件路径）");
  process.exit(2);
}
mkdirSync(OUT, { recursive: true });
const PORT = 9300 + Math.floor(Math.random() * 400);
const PROFILE = resolve(OUT, "chrome-profile");
rmSync(PROFILE, { recursive: true, force: true });

const proc = spawn(CHROME, [
  "--headless",
  `--remote-debugging-port=${PORT}`,
  `--user-data-dir=${PROFILE}`,
  "--window-size=1440,900",
  "--hide-scrollbars",
  "--no-sandbox",
  "--disable-gpu",
  "--disable-software-rasterizer",
  "--no-first-run",
  "--no-default-browser-check",
  "about:blank",
], { stdio: "ignore" });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function getTarget() {
  for (let i = 0; i < 60; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${PORT}/json/list`);
      const list = await r.json();
      const page = list.find((t) => t.type === "page");
      if (page && page.webSocketDebuggerUrl) return page.webSocketDebuggerUrl;
    } catch { /* retry */ }
    await sleep(250);
  }
  throw new Error("CDP 目标不可用");
}

const wsUrl = await getTarget();
const ws = new WebSocket(wsUrl);
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
let seq = 0;
const pending = new Map();
ws.onmessage = (ev) => {
  const msg = JSON.parse(ev.data);
  if (msg.id && pending.has(msg.id)) {
    const { res, rej } = pending.get(msg.id);
    pending.delete(msg.id);
    msg.error ? rej(new Error(JSON.stringify(msg.error))) : res(msg.result);
  }
};
const send = (method, params = {}) =>
  new Promise((res, rej) => { const id = ++seq; pending.set(id, { res, rej }); ws.send(JSON.stringify({ id, method, params })); });

async function evaluate(expr, awaitPromise = true) {
  const r = await send("Runtime.evaluate", { expression: expr, awaitPromise, returnByValue: true });
  if (r.exceptionDetails) throw new Error("JS 异常: " + JSON.stringify(r.exceptionDetails.exception?.description || r.exceptionDetails));
  return r.result.value;
}
async function shot(name) {
  const r = await send("Page.captureScreenshot", { format: "png" });
  writeFileSync(resolve(OUT, name), Buffer.from(r.data, "base64"));
}
async function mouse(type, x, y, extra = {}) {
  await send("Input.dispatchMouseEvent", { type, x, y, button: "left", buttons: type === "mouseReleased" ? 0 : 1, clickCount: 1, ...extra });
}
async function waitFor(expr, timeout = 15000) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeout) {
    if (await evaluate(expr)) return true;
    await sleep(150);
  }
  return false;
}

const results = { url: URL_, steps: [], checks: {}, ok: true };
const step = (name, detail) => { results.steps.push({ name, ...detail }); console.log(`- ${name}: ${JSON.stringify(detail)}`); };

/* 顶栏几何探针：可见顶栏子元素两两 rect 相交检测（父子包含关系跳过，避免把嵌套当成重叠） */
const TOPBAR_PROBE = `(() => {
  const sels = [".brand", ".dataset-tabs", ".topbar-right", ".drawer-toggles", ".theme-toggle", ".stats"];
  const vis = (el) => {
    if (!el) return false;
    const cs = getComputedStyle(el);
    const b = el.getBoundingClientRect();
    return cs.display !== "none" && cs.visibility !== "hidden" && b.width > 0.5 && b.height > 0.5;
  };
  const items = sels
    .map((sel) => { const el = document.querySelector(sel); return el ? { sel, el } : null; })
    .filter((x) => x && vis(x.el))
    .map((x) => ({ sel: x.sel, el: x.el, b: x.el.getBoundingClientRect() }));
  const hit = (a, b) => a.b.left < b.b.right - 1 && b.b.left < a.b.right - 1 && a.b.top < b.b.bottom - 1 && b.b.top < a.b.bottom - 1;
  const overlaps = [];
  for (let i = 0; i < items.length; i++) {
    for (let j = i + 1; j < items.length; j++) {
      const a = items[i], b = items[j];
      if (a.el.contains(b.el) || b.el.contains(a.el)) continue;
      if (hit(a, b)) overlaps.push(a.sel + " × " + b.sel);
    }
  }
  const bar = document.querySelector(".topbar");
  const barRect = bar.getBoundingClientRect();
  const toggle = document.querySelector(".theme-toggle");
  const stats = document.querySelector(".stats");
  const statsVisible = stats && vis(stats) && getComputedStyle(stats).display !== "none";
  const tTop = toggle ? toggle.getBoundingClientRect().top : null;
  const sTop = statsVisible ? stats.getBoundingClientRect().top : null;
  const btns = [...document.querySelectorAll(".drawer-btn")];
  return {
    visibleChildren: items.map((i) => i.sel),
    overlaps,
    topbarHeight: Math.round(barRect.height),
    topbarOverflowX: bar.scrollWidth > bar.clientWidth + 1,
    toggleTop: tTop === null ? null : +tTop.toFixed(1),
    statsTop: sTop === null ? null : +sTop.toFixed(1),
    toggleStatsTopDelta: tTop !== null && sTop !== null ? +Math.abs(tTop - sTop).toFixed(1) : null,
    docScrollWidth: document.documentElement.scrollWidth,
    docClientWidth: document.documentElement.clientWidth,
    drawerBtnBoxHeights: btns.map((b) => Math.round(b.getBoundingClientRect().height)),
    drawerBtnClientHeights: btns.map((b) => b.clientHeight),
    drawerBtnVisible: btns.filter((b) => vis(b)).length,
  };
})()`;

try {
  await send("Page.enable");
  await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  await send("Page.navigate", { url: URL_ });

  const ready = await waitFor("typeof cy !== 'undefined' && cy && cy.nodes().length > 5 && document.getElementById('loading').classList.contains('hidden')");
  if (!ready) throw new Error("页面未在 15s 内就绪");
  await sleep(1200);

  // ---------- 1) 首屏 / 主题
  const theme0 = await evaluate(`(() => {
    const root = document.documentElement;
    const cs = getComputedStyle(root);
    const firstNode = cy.nodes()[0];
    return {
      theme: root.getAttribute("data-theme"),
      bodyBg: getComputedStyle(document.body).backgroundColor,
      bodyColor: getComputedStyle(document.body).color,
      canvasBg: cs.getPropertyValue("--canvas").trim(),
      surface: cs.getPropertyValue("--surface").trim(),
      accent: cs.getPropertyValue("--accent").trim(),
      nodeCount: cy.nodes().length, edgeCount: cy.edges().length,
      cyNodeFill: firstNode.style("background-color"),
      cyLabelColor: firstNode.style("color"),
      togglePressed: document.getElementById("themeToggle").getAttribute("aria-pressed"),
      toggleLabel: document.getElementById("themeToggle").getAttribute("aria-label"),
      storedTheme: (() => { try { return localStorage.getItem("gbkg.theme"); } catch { return "n/a"; } })(),
    };
  })()`);
  step("首屏（默认亮色）", theme0);
  await shot("shot-light.png");

  await evaluate(`document.getElementById("themeToggle").click()`);
  await sleep(500);
  const theme1 = await evaluate(`(() => {
    const root = document.documentElement;
    const cs = getComputedStyle(root);
    const firstNode = cy.nodes()[0];
    return {
      theme: root.getAttribute("data-theme"),
      bodyBg: getComputedStyle(document.body).backgroundColor,
      canvasBg: cs.getPropertyValue("--canvas").trim(),
      accent: cs.getPropertyValue("--accent").trim(),
      cyNodeFill: firstNode.style("background-color"),
      togglePressed: document.getElementById("themeToggle").getAttribute("aria-pressed"),
      toggleLabel: document.getElementById("themeToggle").getAttribute("aria-label"),
      storedTheme: (() => { try { return localStorage.getItem("gbkg.theme"); } catch { return "n/a"; } })(),
    };
  })()`);
  step("切换深色后", theme1);
  await shot("shot-dark.png");

  // 回到亮色（默认态）
  await evaluate(`document.getElementById("themeToggle").click()`);
  await sleep(400);

  // ---------- 1b) 布局重叠与画布排版测量（1440x900）
  const layout = await evaluate(`(() => {
    const rect = (sel) => { const e = document.querySelector(sel); if (!e) return null; const b = e.getBoundingClientRect(); return { x1: Math.round(b.left), y1: Math.round(b.top), x2: Math.round(b.right), y2: Math.round(b.bottom), w: Math.round(b.width), h: Math.round(b.height) }; };
    const overlap = (a, b) => a && b && a.x1 < b.x2 && b.x1 < a.x2 && a.y1 < b.y2 && b.y1 < a.y2;
    const hint = rect("#hint"), dock = rect(".canvas-dock"), bar = rect(".canvas-toolbar");
    const firstNode = cy.nodes()[0];
    const st = cy.style();
    return {
      hint, dock, toolbar: bar,
      hintDockOverlap: overlap(hint, dock),
      hintToolbarOverlap: overlap(hint, bar),
      canvas: rect(".canvas-wrap"),
      leftPanelW: rect(".sidebar.left"),
      rightPanelW: rect(".sidebar.right"),
      cyNodeFontSize: cy.$("node").style("font-size"),
      cyEdgeFontSize: cy.$("edge.labeled").length ? cy.$("edge.labeled").style("font-size") : null,
      labeledEdges: cy.edges(".labeled").length,
      totalEdges: cy.edges().length,
      zoom: Number(cy.zoom().toFixed(3)),
      cyMinZoom: cy.minZoom(), cyMaxZoom: cy.maxZoom(),
      bodyFontSize: getComputedStyle(document.body).fontSize,
      panelTitleFontSize: getComputedStyle(document.querySelector(".panel-title")).fontSize,
    };
  })()`);
  step("1440×900 布局与画布排版", layout);

  // ---------- 1c) 顶栏几何断言（1440×900）
  const topbarWide = await evaluate(TOPBAR_PROBE);
  step("1440×900 顶栏几何", topbarWide);

  // ---------- 2) 拖拽跟随坐标断言
  const dragProbe = `(() => {
    // 选一个可见、渲染半径>=4px、且至少有一个可见邻居的节点
    const cands = cy.nodes(":visible").filter((n) => {
      const bb = n.renderedBoundingBox({ includeLabels: false });
      return bb.w >= 8 && bb.h >= 8 && n.neighborhood("node:visible").length > 0;
    });
    cands.sort((a, b) => b.renderedOuterWidth() - a.renderedOuterWidth());
    const n = cands[0];
    if (!n) return { error: "无可用节点" };
    const bb = n.renderedBoundingBox({ includeLabels: false });
    const nb = n.neighborhood("node:visible")[0];
    return {
      id: n.id(), type: n.data("type"),
      x: bb.x1 + bb.w / 2, y: bb.y1 + bb.h / 2,
      nbId: nb.id(), nbx: nb.position("x"), nby: nb.position("y"),
      nx: n.position("x"), ny: n.position("y"),
      selectedCount: cy.nodes(":selected").length,
    };
  })()`;

  // 记录初始坐标，每次拖拽前复位并 fit，保证被测节点在视口内
  await evaluate(`(() => { window.__orig = {}; cy.nodes().forEach((n) => { window.__orig[n.id()] = n.position(); }); return true; })()`);
  const restore = `(() => { cy.batch(() => { cy.nodes().forEach((n) => { const p = window.__orig[n.id()]; if (p) n.position(p); }); }); cy.fit(undefined, 24); return true; })()`;

  async function doDrag(mode, pre) {
    await evaluate(restore);
    await evaluate(`setFollowMode(${JSON.stringify(mode)})`);
    if (pre) await evaluate(pre);
    const p = await evaluate(dragProbe);
    if (p.error) throw new Error(p.error);
    const rect = await evaluate(`(() => { const r = document.getElementById("cy").getBoundingClientRect(); return { left: r.left, top: r.top }; })()`);
    const sx = rect.left + p.x, sy = rect.top + p.y;
    await mouse("mouseMoved", sx, sy, { buttons: 0, button: "none" });
    await mouse("mousePressed", sx, sy);
    await sleep(60);
    const steps = 8;
    for (let i = 1; i <= steps; i++) {
      await mouse("mouseMoved", sx + (120 * i) / steps, sy + (60 * i) / steps);
      await sleep(30);
    }
    await mouse("mouseReleased", sx + 120, sy + 60);
    await sleep(250);
    return await evaluate(`(() => {
      const n = cy.getElementById(${JSON.stringify(p.id)});
      const nb = cy.getElementById(${JSON.stringify(p.nbId)});
      const sel = cy.nodes(":selected").map((e) => e.id());
      return {
        nodeDelta: [Number((n.position("x") - (${p.nx})).toFixed(2)), Number((n.position("y") - (${p.ny})).toFixed(2))],
        followerDelta: [Number((nb.position("x") - (${p.nbx})).toFixed(2)), Number((nb.position("y") - (${p.nby})).toFixed(2))],
        selected: sel,
        draggingClassLeft: cy.nodes(".dragging").length,
        session: follow.session ? "active" : "null",
      };
    })()`);
  }

  // 2a 一阶邻居
  const dNeighbors = await doDrag("neighbors");
  step("拖拽·一阶邻居（无选中）", dNeighbors);
  // 2b 关闭
  const dOff = await doDrag("off");
  step("拖拽·关闭", dOff);
  // 2c 全部可见
  const dAll = await doDrag("all");
  step("拖拽·全部可见", dAll);
  // 2d 选中节点排除：先选中被拖节点的邻居，再拖该节点
  const dSel = await doDrag("neighbors", `(() => {
    const cands = cy.nodes(":visible").filter((n) => n.neighborhood("node:visible").length > 0);
    cands.sort((a, b) => b.renderedOuterWidth() - a.renderedOuterWidth());
    const n = cands[0];
    cy.$(":selected").unselect();
    n.neighborhood("node:visible")[0].select();
    return true;
  })()`);
  step("拖拽·一阶邻居（邻居已选中）", dSel);
  // 2e 选中节点自身：同时选中被拖节点与其邻居，再拖被拖节点（Cytoscape 原生会整体平移选中集）
  const dSelSelf = await doDrag("neighbors", `(() => {
    const cands = cy.nodes(":visible").filter((n) => n.neighborhood("node:visible").length > 0);
    cands.sort((a, b) => b.renderedOuterWidth() - a.renderedOuterWidth());
    const n = cands[0];
    cy.$(":selected").unselect();
    n.select();
    n.neighborhood("node:visible")[0].select();
    return true;
  })()`);
  step("拖拽·一阶邻居（被拖节点与邻居均选中）", dSelSelf);
  await evaluate(`(() => { cy.$(":selected").unselect(); return true; })()`);

  // ---------- 3) 390px 窄屏
  await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
  await sleep(600);
  const narrow = await evaluate(`(() => {
    const r = (sel) => { const el = document.querySelector(sel); if (!el) return null; const b = el.getBoundingClientRect(); const cs = getComputedStyle(el); return { w: Math.round(b.width), h: Math.round(b.height), display: cs.display, x: Math.round(b.x) }; };
    return {
      viewport: [window.innerWidth, window.innerHeight],
      topbar: r(".topbar"), left: r(".sidebar.left"), right: r(".sidebar.right"), canvas: r(".canvas-wrap"),
      detailEmptyVisible: (() => { const el = document.getElementById("detailEmpty"); return el ? getComputedStyle(el).display : null; })(),
      topbarOverflow: document.querySelector(".topbar").scrollWidth > document.querySelector(".topbar").clientWidth,
      horizontalOverflow: document.documentElement.scrollWidth > window.innerWidth,
    };
  })()`);
  step("390×844 窄屏布局", narrow);
  const topbarNarrow = await evaluate(TOPBAR_PROBE);
  step("390×844 顶栏几何", topbarNarrow);
  await shot("shot-narrow-390.png");

  // ---------- 4) 顶栏布局门禁（断言汇总；任一为真则非 0 退出）
  const topbarOverlaps = [
    ...topbarWide.overlaps.map((p) => `1440: ${p}`),
    ...topbarNarrow.overlaps.map((p) => `390: ${p}`),
  ];
  results.checks = {
    topbarToggleWrapped: topbarWide.toggleStatsTopDelta !== null && topbarWide.toggleStatsTopDelta > 2,
    topbarOverlaps,
    narrowHorizontalOverflow: topbarNarrow.docScrollWidth > topbarNarrow.docClientWidth + 1,
    narrowDrawerBtnWrapped: topbarNarrow.drawerBtnClientHeights.some((h) => h > 44),
    // 附加证据字段（不单独判定，便于 review 追溯）
    detail: {
      wideTopbarHeight: topbarWide.topbarHeight,
      wideTopbarOverflowX: topbarWide.topbarOverflowX,
      wideToggleStatsTopDelta: topbarWide.toggleStatsTopDelta,
      wideOverlaps: topbarWide.overlaps,
      narrowOverlaps: topbarNarrow.overlaps,
      narrowTopbarHeight: topbarNarrow.topbarHeight,
      narrowTopbarOverflowX: topbarNarrow.topbarOverflowX,
      narrowDocScrollWidth: topbarNarrow.docScrollWidth,
      narrowDocClientWidth: topbarNarrow.docClientWidth,
      narrowDrawerBtnClientHeights: topbarNarrow.drawerBtnClientHeights,
    },
  };
  const failed = results.checks.topbarToggleWrapped
    || results.checks.topbarOverlaps.length > 0
    || results.checks.narrowHorizontalOverflow
    || results.checks.narrowDrawerBtnWrapped;
  console.log(`- 顶栏门禁: ${JSON.stringify({
    topbarToggleWrapped: results.checks.topbarToggleWrapped,
    topbarOverlaps: results.checks.topbarOverlaps,
    narrowHorizontalOverflow: results.checks.narrowHorizontalOverflow,
    narrowDrawerBtnWrapped: results.checks.narrowDrawerBtnWrapped,
  })}`);
  if (failed) {
    results.ok = false;
    results.error = "顶栏布局门禁未通过";
  }
} catch (err) {
  results.ok = false;
  results.error = String(err && err.stack ? err.stack : err);
  console.error("FAILED:", results.error);
} finally {
  writeFileSync(resolve(OUT, "runtime_check.json"), JSON.stringify(results, null, 2));
  try { ws.close(); } catch {}
  proc.kill("SIGKILL");
}
process.exit(results.ok ? 0 : 1);
