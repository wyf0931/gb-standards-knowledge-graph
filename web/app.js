"use strict";

/* 国家标准知识图谱前端：Cytoscape.js + 本地 SQLite 图 API */

/* 颜色一律引用 CSS 设计令牌（web/tokens.css 的 :root[data-theme]），
   切换主题时令牌变化，DOM 与 Cytoscape 画布同步更新，组件内无硬编码色值。 */
const TYPE_META = {
  standard: { label: "国家标准", color: "var(--node-standard)", shapeClass: "" },
  organization: { label: "机构（主管/归口）", color: "var(--node-organization)", shapeClass: "legend-shape-hexagon" },
  draft_unit: { label: "起草单位", color: "var(--node-draft-unit)", shapeClass: "" },
  person: { label: "起草人", color: "var(--node-person)", shapeClass: "" },
  ics: { label: "ICS 分类", color: "var(--node-ics)", shapeClass: "legend-shape-diamond" },
};

const EDGE_COLORS = {
  ADMINISTERED_BY: "var(--edge-administered-by)",
  OVERSEEN_BY: "var(--edge-overseen-by)",
  DRAFTED_BY_UNIT: "var(--edge-drafted-by-unit)",
  DRAFTED_BY_PERSON: "var(--edge-drafted-by-person)",
  CLASSIFIED_AS: "var(--edge-classified-as)",
  ICS_CHILD_OF: "var(--edge-ics-child-of)",
  ORG_ICS: "var(--edge-org-ics)",
  ORG_ORG: "var(--edge-org-org)",
};


const EDGE_LABELS = {
  ADMINISTERED_BY: "主管部门",
  OVERSEEN_BY: "归口单位",
  DRAFTED_BY_UNIT: "起草单位",
  DRAFTED_BY_PERSON: "起草人",
  CLASSIFIED_AS: "ICS 分类",
  ICS_CHILD_OF: "上级 ICS",
  ORG_ICS: "机构 × ICS 领域",
  ORG_ORG: "机构共同参与标准",
};

const PROP_LABELS = {
  std_code4: "标准号（核心键）",
  std_code3: "标准编号",
  name: "名称",
  en_name: "英文名称",
  issue_date: "发布日期",
  act_date: "实施日期",
  state: "状态",
  type: "标准类型",
  nature: "标准性质",
  ccs: "中国标准分类 (CCS)",
  ics: "ICS 号",
  plan_code: "计划号",
  org_scope: "归口范围",
  domain: "标准领域",
  roles: "机构角色",
  codes: "机构代码",
  cd_codes: "主管部门代码",
  ta_codes: "归口单位代码",
  standard_count: "关联标准数",
  subtree_standard_count: "含下级标准数",
  degree: "图连接度",
  person_id: "起草人哈希 ID",
  aliases: "姓名写法",
  code: "ICS 代码",
  level: "ICS 层级",
  parent: "上级 ICS 代码",
  root_code: "一级领域代码",
};

const PROP_ORDER = {
  standard: [
    "std_code4",
    "std_code3",
    "name",
    "en_name",
    "issue_date",
    "act_date",
    "state",
    "type",
    "nature",
    "ccs",
    "ics",
    "plan_code",
    "org_scope",
    "domain",
    "degree",
  ],
  organization: ["name", "roles", "codes", "cd_codes", "ta_codes", "standard_count", "degree"],
  draft_unit: ["name", "standard_count", "degree"],
  person: ["name", "person_id", "aliases", "standard_count", "degree"],
  ics: ["code", "name", "level", "parent", "root_code", "standard_count", "subtree_standard_count", "degree"],
};

const state = {
  mode: "overview", // overview | explore | idle
  overviewMode: "org-ics",
  selectedId: null,
  visibleTypes: new Set(Object.keys(TYPE_META)),
  stats: null,
  dataset: null, // 当前数据集 id（compulsory / recommended / guidance）
  datasets: [], // /api/datasets 返回的列表
};

let cy = null;
let loadSeq = 0;
let detailSeq = 0;
let searchSeq = 0;
let searchTimer = null;
let toastTimer = null;
let loadingTimer = null;

const el = {};
let canvasWrap = null;

/* ---------- 设计令牌 / 主题 ---------- */

const THEME_KEY = "gbkg.theme";
const FOLLOW_KEY = "gbkg.follow";
const FOLLOW_MODES = ["neighbors", "all", "off"];
const FOLLOW_MAX_FOLLOWERS = 8000; // 「全部可见」模式的成本护栏

const follow = {
  mode: "neighbors", // neighbors | all | off
  session: null, // 一次拖拽的预计算快照
  applying: false, // 重入守卫：批量 position 期间忽略其它事件
};

function readToken(name, fallback) {
  const value = getComputedStyle(document.documentElement)
    .getPropertyValue(name)
    .trim();
  return value || fallback;
}

/** Cytoscape 不能解析 CSS 变量，必须读出真实色值后再构建 style。 */
function readCyTokens() {
  return {
    canvas: readToken("--canvas", "#f8fafd"),
    accent: readToken("--accent", "#1a56db"),
    accentContrast: readToken("--accent-contrast", "#ffffff"),
    textStrong: readToken("--text-strong", "#101828"),
    textMuted: readToken("--text-muted", "#54657f"),
    nodeBorder: readToken("--node-border", "rgba(11,18,32,0.28)"),
    nodeLabel: readToken("--node-label", "#101828"),
    selectionRing: readToken("--selection-ring", "#0b1220"),
    edgeLabel: readToken("--edge-label", "#475569"),
    edge: {
      ADMINISTERED_BY: readToken("--edge-administered-by", "#b45309"),
      OVERSEEN_BY: readToken("--edge-overseen-by", "#c2410c"),
      DRAFTED_BY_UNIT: readToken("--edge-drafted-by-unit", "#047857"),
      DRAFTED_BY_PERSON: readToken("--edge-drafted-by-person", "#7e22ce"),
      CLASSIFIED_AS: readToken("--edge-classified-as", "#0e7490"),
      ICS_CHILD_OF: readToken("--edge-ics-child-of", "#64748b"),
      ORG_ICS: readToken("--edge-org-ics", "#0369a1"),
      ORG_ORG: readToken("--edge-org-org", "#be185d"),
    },
  };
}

function edgeClass(type) {
  return `edge-${String(type || "").toLowerCase()}`;
}

function buildCyStyle() {
  const t = readCyTokens();
  // 标签字号下限走令牌层（--edge-label-fs），组件层不写死数字
  const edgeLabelFontSize = parseFloat(readToken("--edge-label-fs", "12")) || 12;
  // 节点标签字号同样走令牌层，下限 ≥12px（可读性）
  const nodeLabelFontSize = parseFloat(readToken("--node-label-fs", "12")) || 12;
  const edgeRules = Object.entries(t.edge).map(([type, color]) => ({
    selector: `edge.${edgeClass(type)}`,
    style: { "line-color": color, "target-arrow-color": color },
  }));

  return [
    {
      selector: "node",
      style: {
        "background-color": readToken("--node-standard", "#1d4ed8"),
        "border-width": 1.5,
        "border-color": t.nodeBorder,
        label: "data(label)",
        color: t.nodeLabel,
        "font-size": nodeLabelFontSize,
        "font-weight": 500,
        "text-valign": "bottom",
        "text-halign": "center",
        "text-margin-y": 4,
        "text-wrap": "wrap",
        "text-max-width": 120,
        "text-outline-color": t.canvas,
        "text-outline-width": 2.5,
        "min-zoomed-font-size": 9,
        width: "data(size)",
        height: "data(size)",
        "overlay-opacity": 0,
      },
    },
    {
      selector: "node.standard",
      style: {
        "background-color": readToken("--node-standard", "#1d4ed8"),
        shape: "round-rectangle",
      },
    },
    {
      selector: "node.organization",
      style: {
        "background-color": readToken("--node-organization", "#b45309"),
        shape: "hexagon",
      },
    },
    {
      selector: "node.draft_unit",
      style: {
        "background-color": readToken("--node-draft-unit", "#047857"),
        shape: "round-rectangle",
        label: "",
      },
    },
    {
      selector: "node.person",
      style: {
        "background-color": readToken("--node-person", "#6d28d9"),
        shape: "ellipse",
        label: "",
      },
    },
    {
      selector: "node.ics",
      style: {
        "background-color": readToken("--node-ics", "#0e7490"),
        shape: "diamond",
      },
    },
    { selector: "node.minor", style: { label: "" } },
    { selector: "node.minor.show-label", style: { label: "data(label)" } },
    {
      selector: "node.draft_unit.show-label, node.person.show-label",
      style: { label: "data(label)" },
    },
    {
      selector: "node:selected",
      style: {
        label: "data(label)",
        color: t.textStrong,
        "border-color": t.selectionRing,
        "border-width": 3,
        "overlay-color": t.accent,
        "overlay-opacity": 0.16,
        "overlay-padding": 6,
      },
    },
    {
      selector: "node:active, node.dragging",
      style: { "overlay-color": t.accent, "overlay-opacity": 0.22, "overlay-padding": 8 },
    },
    {
      selector: "edge",
      style: {
        width: "data(width)",
        "line-color": t.edge.ICS_CHILD_OF,
        "target-arrow-color": t.edge.ICS_CHILD_OF,
        "target-arrow-shape": "triangle",
        "arrow-scale": 0.6,
        "curve-style": "bezier",
        opacity: 0.62,
        label: "",
      },
    },
    ...edgeRules,
    {
      selector: "edge.labeled",
      style: {
        label: "data(label)",
        "font-size": edgeLabelFontSize,
        color: t.edgeLabel,
        "text-rotation": "autorotate",
        "text-outline-color": t.canvas,
        "text-outline-width": 2,
        opacity: 0.85,
        // 默认不显示边标签（消除 131/131 边全标的标签噪声）；
        // hover 节点 / 选中节点时由 .lit 类点亮，避免遮挡中心区。
        "text-opacity": 0,
      },
    },
    { selector: "edge.labeled.lit", style: { "text-opacity": 1 } },
    { selector: "edge:selected", style: { opacity: 1, width: 4, "text-opacity": 1 } },
    { selector: ".faded", style: { opacity: 0.25 } },
  ];
}

function storedTheme() {
  try {
    const value = localStorage.getItem(THEME_KEY);
    return value === "dark" || value === "light" ? value : null;
  } catch {
    return null;
  }
}

function currentTheme() {
  return document.documentElement.getAttribute("data-theme") === "dark"
    ? "dark"
    : "light";
}

function updateThemeToggle(theme) {
  if (!el.themeToggle) return;
  const isDark = theme === "dark";
  el.themeToggle.setAttribute("aria-pressed", isDark ? "true" : "false");
  el.themeToggle.setAttribute("aria-label", isDark ? "切换亮色主题" : "切换深色主题");
  el.themeToggle.title = isDark ? "当前：深色主题 · 点击切换为亮色" : "当前：亮色主题 · 点击切换为深色";
}

/** 主题切换：仅替换画布 style 与令牌，不触发布局，节点坐标保持不变。 */
function applyTheme(theme, opts) {
  const options = opts || {};
  const next = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", next);
  if (options.persist !== false) {
    try {
      localStorage.setItem(THEME_KEY, next);
    } catch {
      /* 隐私模式下忽略 */
    }
  }
  updateThemeToggle(next);
  if (cy) {
    cy.style(buildCyStyle());
    cy.style().update();
  }
}

function initTheme() {
  const theme = currentTheme();
  updateThemeToggle(theme);
  try {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const onChange = (evt) => {
      if (storedTheme()) return; // 用户显式选择后不再跟随系统
      applyTheme(evt.matches ? "dark" : "light", { persist: false });
    };
    if (typeof media.addEventListener === "function") {
      media.addEventListener("change", onChange);
    }
  } catch {
    /* 老浏览器忽略 */
  }
}

/* ---------- 拖拽跟随 ---------- */

function storedFollowMode() {
  try {
    const value = localStorage.getItem(FOLLOW_KEY);
    return FOLLOW_MODES.includes(value) ? value : "neighbors";
  } catch {
    return "neighbors";
  }
}

function updateFollowUI() {
  if (!el.followModes) return;
  el.followModes.querySelectorAll("button[data-follow]").forEach((btn) => {
    const on = btn.dataset.follow === follow.mode;
    btn.classList.toggle("active", on);
    btn.setAttribute("aria-pressed", on ? "true" : "false");
  });
}

function setFollowMode(mode, opts) {
  const options = opts || {};
  const next = FOLLOW_MODES.includes(mode) ? mode : "neighbors";
  if (next === follow.mode && options.force !== true) {
    updateFollowUI();
    return;
  }
  follow.mode = next;
  if (options.persist !== false) {
    try {
      localStorage.setItem(FOLLOW_KEY, next);
    } catch {
      /* 忽略 */
    }
  }
  updateFollowUI();
  const label = { neighbors: "一阶邻居", all: "全部可见", off: "关闭" }[next];
  setHint(`拖拽跟随：${label} · 拖动任意节点试试`);
}

/**
 * 计算一次拖拽的跟随集合（grab 时一次性预计算，drag 期间零遍历）。
 * - 排除已选中的节点：Cytoscape 原生会把选中集合一起拖动，避免位移叠加。
 * - 附带复合节点的父子元素（当前数据无复合节点，预留语义）。
 */
function collectFollowers(node) {
  if (follow.mode === "off") return cy.collection();
  const isCandidate = (ele) => ele.isNode() && !ele.same(node) && !ele.selected();

  if (follow.mode === "all") {
    const visible = cy.nodes(":visible");
    if (visible.length > FOLLOW_MAX_FOLLOWERS) {
      toast(
        `画布节点过多（${visible.length.toLocaleString()}），本次按「一阶邻居」跟随；可在左下角切换或先减少图层。`
      );
      return node.neighborhood("node").filter(isCandidate);
    }
    return visible.filter(isCandidate);
  }

  const neighborhood = node.neighborhood("node");
  const compound = node.parent().union(node.children());
  return neighborhood.union(compound).filter(isCandidate);
}

function endDragSession() {
  follow.session = null;
  follow.applying = false;
}

function onGrabNode(evt) {
  const node = evt.target;
  if (!node || !node.isNode || !node.isNode()) return;
  hideTooltip();
  if (follow.mode === "off") {
    follow.session = null;
    return;
  }
  const origin = node.position();
  const followers = collectFollowers(node);
  const starts = [];
  followers.forEach((ele) => {
    const pos = ele.position();
    starts.push({ ele, x: pos.x, y: pos.y });
  });
  node.addClass("dragging");
  follow.session = {
    node,
    originX: origin.x,
    originY: origin.y,
    starts,
    moved: false,
  };
}

function onDragNode(evt) {
  const session = follow.session;
  if (!session || follow.applying) return;
  const node = session.node;
  if (!node || (node.removed && node.removed())) return;
  if (evt.target.id() !== node.id()) return; // 只跟随本会话抓取的节点
  if (session.starts.length === 0) return;

  const pos = node.position();
  const dx = pos.x - session.originX;
  const dy = pos.y - session.originY;
  if (!session.moved && Math.abs(dx) < 0.4 && Math.abs(dy) < 0.4) return;
  session.moved = true;

  follow.applying = true;
  try {
    // batch：一帧内合并重绘，避免每个 position() 触发一次 render
    cy.batch(() => {
      for (let i = 0; i < session.starts.length; i++) {
        const item = session.starts[i];
        item.ele.position({ x: item.x + dx, y: item.y + dy });
      }
    });
  } finally {
    follow.applying = false;
  }
}

function onFreeNode(evt) {
  const session = follow.session;
  if (session && session.node && !session.node.removed()) {
    session.node.removeClass("dragging");
  }
  const target = evt && evt.target;
  if (target && target.removeClass) target.removeClass("dragging");
  endDragSession();
}

function num(value, fallback = 0) {
  const n = Number(value);
  return Number.isFinite(n) ? n : fallback;
}

function appendChildren(parent, children) {
  children.forEach((child) => {
    if (child === null || child === undefined || child === false) return;
    if (Array.isArray(child)) {
      appendChildren(parent, child);
    } else if (child instanceof Node) {
      parent.appendChild(child);
    } else {
      parent.appendChild(document.createTextNode(String(child)));
    }
  });
}

function h(tag, attrs, ...children) {
  const node = document.createElement(tag);
  if (attrs) {
    Object.entries(attrs).forEach(([key, value]) => {
      if (value === undefined || value === null || value === false) return;
      if (key === "class") {
        node.className = value;
      } else if (key === "text") {
        node.textContent = String(value);
      } else if (key === "dataset") {
        Object.assign(node.dataset, value);
      } else if (key === "style") {
        node.style.cssText = String(value);
      } else if (key === "checked") {
        node.checked = Boolean(value);
      } else {
        node.setAttribute(key, String(value));
      }
    });
  }
  appendChildren(node, children);
  return node;
}

function clearElement(node) {
  while (node.firstChild) {
    node.removeChild(node.firstChild);
  }
}

async function apiGet(path, params) {
  const url = new URL(path, window.location.origin);
  if (state.dataset) {
    url.searchParams.set("dataset", state.dataset);
  }
  if (params) {
    Object.entries(params).forEach(([key, value]) => {
      if (value !== undefined && value !== null && value !== "") {
        url.searchParams.set(key, String(value));
      }
    });
  }
  const resp = await fetch(url, { headers: { Accept: "application/json" } });
  let data = null;
  try {
    data = await resp.json();
  } catch {
    data = null;
  }
  if (!resp.ok) {
    throw new Error((data && data.error) || `请求失败 (HTTP ${resp.status})`);
  }
  return data;
}

function setLoading(show, text) {
  clearTimeout(loadingTimer);
  if (show) {
    el.loading.textContent = text || "加载中…";
    el.loading.classList.remove("hidden");
  } else {
    loadingTimer = setTimeout(() => el.loading.classList.add("hidden"), 420);
  }
}

function toast(message, isError = false) {
  clearTimeout(toastTimer);
  el.toast.textContent = message;
  el.toast.classList.toggle("error", Boolean(isError));
  el.toast.classList.remove("hidden");
  toastTimer = setTimeout(() => el.toast.classList.add("hidden"), 3600);
}

function setHint(text) {
  el.hint.textContent = text;
}

/* ---------- 图元素构造 ---------- */

function calcNodeSize(type, props) {
  const degree = num(props.degree);
  const count = num(props.standard_count);
  if (type === "standard") {
    return Math.min(44, Math.max(16, 14 + Math.sqrt(degree) * 2));
  }
  if (type === "organization") {
    return Math.min(46, Math.max(20, 16 + Math.sqrt(count) * 1.6));
  }
  if (type === "ics") {
    const subtree = num(props.subtree_standard_count, count);
    if (num(props.level, 1) === 1) {
      return Math.min(42, Math.max(16, 12 + Math.sqrt(subtree) * 1.8));
    }
    return Math.min(30, Math.max(12, 10 + Math.sqrt(count) * 1.1));
  }
  if (type === "draft_unit") {
    return Math.min(24, Math.max(9, 8 + Math.sqrt(count) * 1.4));
  }
  return Math.min(22, Math.max(8, 7 + Math.sqrt(count) * 1.3));
}

function briefSubtitle(type, props) {
  if (type === "standard") {
    return [props.issue_date || "日期未知", props.type, props.state].filter(Boolean).join(" · ");
  }
  if (type === "organization") {
    return `${(props.roles || []).join("/")} · ${num(props.standard_count)} 项标准`;
  }
  if (type === "ics") {
    const subtree = num(props.subtree_standard_count, num(props.standard_count));
    return `ICS ${props.code || ""} · 直接 ${num(props.standard_count)} 项 / 含下级 ${subtree} 项`;
  }
  return `参与 ${num(props.standard_count)} 项标准`;
}

function makeCyNode(node, overview) {
  const props = node.props || {};
  const minor =
    Boolean(overview) &&
    node.type === "organization" &&
    num(props.standard_count) < 25;
  return {
    group: "nodes",
    data: {
      id: node.id,
      label: node.label,
      type: node.type,
      degree: num(props.degree),
      standard_count: num(props.standard_count),
      size: calcNodeSize(node.type, props),
      subtitle: briefSubtitle(node.type, props),
    },
    classes: `${node.type}${minor ? " minor" : ""}`,
  };
}

function edgeWidth(edge) {
  const weight = num(edge.props && edge.props.weight);
  if (weight > 0) {
    return Math.min(8, 1.2 + Math.log2(weight + 1) * 1.35);
  }
  return 1.2;
}

function makeCyEdge(edge, overview) {
  const weight = num(edge.props && edge.props.weight);
  const showLabel = Boolean(overview && weight >= 3);
  return {
    group: "edges",
    data: {
      id: edge.id,
      source: edge.source,
      target: edge.target,
      type: edge.type,
      color: EDGE_COLORS[edge.type] || "var(--text-muted)",
      width: edgeWidth(edge),
      label: showLabel ? String(weight) : "",
    },
    classes: `edge-${String(edge.type).toLowerCase()}${showLabel ? " labeled" : ""}`,
  };
}

function mergeElements(nodes, edges, opts) {
  const options = opts || {};
  const replace = Boolean(options.replace);
  const overview = Boolean(options.overview);
  const centerId = options.centerId || null;
  const anchorId = options.anchorId || null;

  if (replace) {
    cy.elements().remove();
  }

  const existingNodeIds = new Set(cy.nodes().map((n) => n.id()));
  const existingEdgeIds = new Set(cy.edges().map((e) => e.id()));
  const incomingNodes = nodes || [];
  const incomingEdges = edges || [];
  const allNodeIds = new Set(existingNodeIds);
  incomingNodes.forEach((n) => allNodeIds.add(n.id));

  const newNodes = incomingNodes
    .filter((n) => !existingNodeIds.has(n.id))
    .map((n) => makeCyNode(n, overview));
  const newEdges = incomingEdges
    .filter(
      (e) =>
        !existingEdgeIds.has(e.id) &&
        allNodeIds.has(e.source) &&
        allNodeIds.has(e.target)
    )
    .map((e) => makeCyEdge(e, overview));

  // 预设初始位置，帮助力导向布局保留心理地图并加快收敛
  const preset = new Map();
  if (replace && centerId) {
    const others = newNodes.filter((n) => n.data.id !== centerId);
    preset.set(centerId, { x: 0, y: 0 });
    others.forEach((n, i) => {
      const angle = (i / Math.max(1, others.length)) * Math.PI * 2;
      const radius = 130 + (i % 7) * 24;
      preset.set(n.data.id, {
        x: Math.cos(angle) * radius,
        y: Math.sin(angle) * radius,
      });
    });
  } else if (!replace && anchorId) {
    const anchor = cy.getElementById(anchorId);
    if (anchor && anchor.length) {
      const pos = anchor.position();
      newNodes.forEach((n, i) => {
        const angle = (i / Math.max(1, newNodes.length)) * Math.PI * 2;
        const radius = 80 + (i % 6) * 20;
        preset.set(n.data.id, {
          x: pos.x + Math.cos(angle) * radius,
          y: pos.y + Math.sin(angle) * radius,
        });
      });
    }
  } else if (replace) {
    // 全景图：用黄金角螺旋给出初始散点，避免所有节点从同一点开始导致边告警
    newNodes.forEach((n, i) => {
      const angle = i * 2.3999632297;
      const radius = 90 + Math.sqrt(i) * 58;
      preset.set(n.data.id, {
        x: Math.cos(angle) * radius,
        y: Math.sin(angle) * radius,
      });
    });
  }

  const added = cy.add([...newNodes, ...newEdges]);
  if (preset.size > 0) {
    preset.forEach((pos, id) => {
      const node = cy.getElementById(id);
      if (node && node.length) {
        node.position(pos);
      }
    });
  }

  return {
    addedNodes: newNodes.length,
    addedEdges: newEdges.length,
    added,
  };
}

function runLayout(opts) {
  const options = opts || {};
  const overview = Boolean(options.overview);
  if (cy.elements().length === 0) {
    return;
  }
  const layout = cy.layout({
    name: "cose",
    animate: true,
    animationDuration: 480,
    animationEasing: "ease-out",
    randomize: Boolean(options.randomize),
    fit: options.fit !== false,
    padding: 45,
    nodeOverlap: 16,
    idealEdgeLength: (edge) => (edge.hasClass("labeled") ? 135 : 82),
    nodeRepulsion: (node) => (node.data("type") === "standard" ? 9000 : 6500),
    edgeElasticity: 100,
    nestingFactor: 1.2,
    gravity: overview ? 1.3 : 0.75,
    numIter: overview ? 800 : 600,
    initialTemp: 180,
    coolingFactor: 0.95,
    minTemp: 1,
    componentSpacing: 100,
  });
  layout.run();
}

function applyTypeVisibility() {
  const visible = state.visibleTypes;
  cy.nodes().forEach((node) => {
    node.style("display", visible.has(node.data("type")) ? "element" : "none");
  });
  cy.edges().forEach((edge) => {
    const show =
      visible.has(edge.source().data("type")) &&
      visible.has(edge.target().data("type"));
    edge.style("display", show ? "element" : "none");
  });
}

function highlightNode(id) {
  if (!cy) return;
  cy.elements().unselect();
  cy.edges(".lit").removeClass("lit");
  const node = cy.getElementById(id);
  if (node && node.length) {
    node.select();
    // 选中节点的关联边才亮出标签（默认隐藏，避免标签噪声）
    node.connectedEdges(".labeled").addClass("lit");
  }
  markActiveResult(id);
}

function markActiveResult(id) {
  if (!el.searchResults) return;
  el.searchResults.querySelectorAll(".result-item").forEach((item) => {
    item.classList.toggle("is-active", Boolean(id) && item.dataset.id === id);
  });
}

/* ---------- 视图与详情 ---------- */

function updateViewButtons() {
  const ics = state.mode === "overview" && state.overviewMode === "org-ics";
  const org = state.mode === "overview" && state.overviewMode === "org";
  el.btnOverviewOrgIcs.classList.toggle("active", ics);
  el.btnOverviewOrgIcs.setAttribute("aria-pressed", ics ? "true" : "false");
  el.btnOverviewOrgOrg.classList.toggle("active", org);
  el.btnOverviewOrgOrg.setAttribute("aria-pressed", org ? "true" : "false");
}

function showDetailEmpty() {
  el.detailContent.classList.add("hidden");
  clearElement(el.detailContent);
  el.detailEmpty.classList.remove("hidden");
}

function formatPropValue(value) {
  if (Array.isArray(value)) {
    return value.join(" / ");
  }
  if (value && typeof value === "object") {
    return JSON.stringify(value);
  }
  return String(value);
}

function renderDetail(node) {
  const color = (TYPE_META[node.type] && TYPE_META[node.type].color) || "var(--text-muted)";
  const props = node.props || {};
  const order = PROP_ORDER[node.type] || Object.keys(props);
  const rows = order
    .filter((key) => {
      const value = props[key];
      if (value === undefined || value === null || value === "") return false;
      if (Array.isArray(value) && value.length === 0) return false;
      return true;
    })
    .map((key) => ({ key, value: props[key] }));

  const propTable = h("div", { class: "ui-props" });
  if (rows.length === 0) {
    propTable.appendChild(h("div", { class: "ui-text-muted ui-text-sm", text: "无" }));
  } else {
    rows.forEach(({ key, value }) => {
      propTable.appendChild(
        h("div", { class: "ui-props__key", text: PROP_LABELS[key] || key })
      );
      propTable.appendChild(
        h("div", { class: "ui-props__val", text: formatPropValue(value) })
      );
    });
  }

  const relations = node.relations || [];
  const relationTotal = relations.reduce((sum, rel) => sum + num(rel.count), 0);
  const relationWrap = h("div", {});
  if (relations.length === 0) {
    relationWrap.appendChild(h("div", { class: "ui-text-muted ui-text-sm", text: "暂无关联关系" }));
  } else {
    relations.forEach((rel) => {
      const edgeColor = EDGE_COLORS[rel.edge_type] || "var(--text-muted)";
      const neighbors = rel.neighbors || [];
      const dir = rel.direction === "out" ? "→" : "←";
      const head = h(
        "div",
        { class: "ui-relations__head" },
        h("span", { class: "legend-line", style: `background:${edgeColor}` }),
        `${rel.edge_label} `,
        h("span", { class: "ui-row__meta", text: `${dir} ${rel.neighbor_type_label}` }),
        h("span", { class: "ui-count", text: String(rel.count) })
      );
      const chips = h("div", { class: "ui-wrap" });
      neighbors.forEach((nb) => {
        const nbColor =
          (TYPE_META[nb.type] && TYPE_META[nb.type].color) || "var(--text-muted)";
        chips.appendChild(
          h(
            "button",
            {
              class: "ui-chip ui-chip--action",
              dataset: { action: "neighbor", id: nb.id },
              title: nb.subtitle || "",
            },
            h("span", { class: "ui-dot", style: `--c:${nbColor}` }),
            nb.label
          )
        );
      });
      const group = h("div", { class: "ui-section" }, head, chips);
      if (rel.count > neighbors.length) {
        group.appendChild(
          h("div", {
            class: "ui-note",
            text: `仅显示前 ${neighbors.length} 个，共 ${rel.count} 个；可在画布中双击本节点展开更多。`,
          })
        );
      }
      relationWrap.appendChild(group);
    });
  }

  const actions = h(
    "div",
    { class: "ui-actions" },
    h("button", {
      class: "ui-btn ui-btn--primary",
      dataset: { action: "focus", id: node.id },
      text: "以该节点为中心展开",
    }),
    state.mode === "explore"
      ? h("button", {
          dataset: { action: "merge", id: node.id },
          text: "合并展开邻居",
        })
      : null
  );

  clearElement(el.detailContent);
  el.detailContent.appendChild(
    h(
      "div",
      { class: "ui-card detail-header" },
      h("span", {
        class: "ui-badge detail-type",
        style: `--c:${color}`,
        text: node.type_label || node.type,
      }),
      h("h2", { text: node.label }),
      h("div", { class: "ui-text-muted ui-text-xs ui-mono", text: node.id }),
      h("div", {
        class: "ui-text-muted ui-text-sm",
        style: "margin-top:6px",
        text: node.subtitle || "",
      })
    )
  );
  el.detailContent.appendChild(actions);
  el.detailContent.appendChild(
    h("div", { class: "ui-card detail-section" }, h("h3", { text: "属性" }), propTable)
  );
  el.detailContent.appendChild(
    h(
      "div",
      { class: "ui-card detail-section" },
      h("h3", { text: `关联关系（${relationTotal}）` }),
      relationWrap
    )
  );
}

async function showNodeDetail(id) {
  state.selectedId = id;
  const token = ++detailSeq;
  el.detailEmpty.classList.add("hidden");
  el.detailContent.classList.remove("hidden");
  clearElement(el.detailContent);
  el.detailContent.appendChild(
    h("div", { class: "ui-empty", text: "加载节点详情…" })
  );
  try {
    const data = await apiGet("/api/node", { id });
    if (token !== detailSeq) return;
    renderDetail(data);
  } catch (err) {
    if (token !== detailSeq) return;
    clearElement(el.detailContent);
    el.detailContent.appendChild(
      h("div", {
        class: "ui-empty",
        text: `加载失败：${err.message}`,
      })
    );
  }
}

async function focusNode(id, replace = true) {
  if (!cy || !id) return;
  const seq = ++loadSeq;
  setLoading(true, "加载节点及邻居…");
  try {
    const data = await apiGet("/api/expand", { id, limit: 160 });
    if (seq !== loadSeq) return;
    state.mode = "explore";
    state.overviewMode = null;
    updateViewButtons();
    mergeElements(data.nodes, data.edges, { replace, overview: false, centerId: id });
    applyTypeVisibility();
    highlightNode(id);
    runLayout({ randomize: !replace, fit: true, overview: false });
    showNodeDetail(id);
    setHint(
      `已加载 ${cy.nodes().length} 个节点 / ${cy.edges().length} 条关系 · ` +
        `双击节点合并展开其邻居 · 点击节点查看详情`
    );
    if (data.truncated) {
      toast(
        `该节点共有 ${data.total_incident} 条关联，当前优先展示前 ${Math.max(0, data.nodes.length - 1)} 个邻居。`
      );
    }
  } catch (err) {
    if (seq === loadSeq) {
      toast(err.message, true);
    }
  } finally {
    if (seq === loadSeq) {
      setLoading(false);
    }
  }
}

async function expandNode(id) {
  if (!cy || !id) return;
  const seq = ++loadSeq;
  try {
    const data = await apiGet("/api/expand", { id, limit: 160 });
    if (seq !== loadSeq) return;
    const result = mergeElements(data.nodes, data.edges, {
      replace: false,
      overview: false,
      anchorId: id,
    });
    applyTypeVisibility();
    highlightNode(id);
    if (result.addedNodes > 0) {
      runLayout({ randomize: false, fit: false, overview: false });
    }
    showNodeDetail(id);
    if (result.addedNodes === 0) {
      toast("该节点的邻居已全部在画布中");
    } else {
      toast(
        `已合并 ${result.addedNodes} 个节点、${result.addedEdges} 条关系（当前共 ${cy.nodes().length} 个节点）`
      );
    }
    if (data.truncated) {
      toast(
        `该节点共有 ${data.total_incident} 条关联，仅合并前 ${Math.max(0, data.nodes.length - 1)} 个邻居。`
      );
    }
  } catch (err) {
    if (seq === loadSeq) {
      toast(err.message, true);
    }
  }
}

async function loadOverview(mode) {
  if (!cy) return;
  const seq = ++loadSeq;
  setLoading(true, "加载全景网络…");
  try {
    const data = await apiGet("/api/overview", {
      mode,
      min_weight: 3,
      limit: mode === "org" ? 180 : 260,
    });
    if (seq !== loadSeq) return;
    state.mode = "overview";
    state.overviewMode = mode;
    state.selectedId = null;
    updateViewButtons();
    mergeElements(data.nodes, data.edges, { replace: true, overview: true });
    applyTypeVisibility();
    runLayout({ randomize: false, fit: true, overview: true });
    showDetailEmpty();
    setHint(
      `${data.note} · 当前 ${cy.nodes().length} 个节点 / ${cy.edges().length} 条边`
    );
  } catch (err) {
    if (seq === loadSeq) {
      toast(err.message, true);
    }
  } finally {
    if (seq === loadSeq) {
      setLoading(false);
    }
  }
}

/* ---------- 搜索 / 统计 / 侧栏 ---------- */

function renderSearchResults(items) {
  clearElement(el.searchResults);
  if (!items || items.length === 0) {
    el.searchResults.appendChild(
      h("div", {
        class: "ui-text-muted ui-text-sm",
        text: "未找到匹配节点，换个关键词试试。",
      })
    );
    return;
  }
  items.forEach((item) => {
    const color = (TYPE_META[item.type] && TYPE_META[item.type].color) || "var(--text-muted)";
    el.searchResults.appendChild(
      h(
        "button",
        { class: "ui-list-item result-item", dataset: { id: item.id } },
        h(
          "div",
          { class: "ui-list-item__head" },
          h("span", {
            class: "ui-badge",
            style: `--c:${color}`,
            text: item.type_label || item.type,
          }),
          h("span", { class: "ui-list-item__label", text: item.label })
        ),
        h("div", { class: "ui-list-item__sub", text: item.subtitle || "" })
      )
    );
  });
}

async function doSearch() {
  const q = el.searchInput.value.trim();
  const type = el.typeFilter.value;
  const seq = ++searchSeq;
  if (!q && !type) {
    clearElement(el.searchResults);
    el.searchResults.appendChild(
      h("div", {
        class: "ui-text-muted ui-text-sm",
        text: "输入关键词搜索，或选择类型查看热门节点。",
      })
    );
    return;
  }
  try {
    const data = await apiGet("/api/search", { q, type, limit: 30 });
    if (seq !== searchSeq) return;
    renderSearchResults(data.items || []);
  } catch (err) {
    if (seq !== searchSeq) return;
    clearElement(el.searchResults);
    el.searchResults.appendChild(
      h("div", { class: "ui-text-muted ui-text-sm", text: `搜索失败：${err.message}` })
    );
  }
}

function renderToggles(stats) {
  const counts = stats.node_counts || {};
  clearElement(el.typeToggles);
  Object.entries(TYPE_META).forEach(([type, meta]) => {
    const input = h("input", { type: "checkbox", dataset: { type } });
    input.checked = true;
    el.typeToggles.appendChild(
      h(
        "label",
        { class: "ui-row ui-row--hover" },
        input,
        h("span", { class: "ui-dot", style: `--c:${meta.color}` }),
        h("span", { class: "ui-row__label", text: meta.label }),
        h("span", { class: "ui-row__meta", text: num(counts[type]).toLocaleString() })
      )
    );
  });
}

function renderLegend(stats) {
  const counts = stats.node_counts || {};
  clearElement(el.legendNodes);
  Object.entries(TYPE_META).forEach(([type, meta]) => {
    el.legendNodes.appendChild(
      h(
        "div",
        { class: "ui-row" },
        h("span", {
          class: `legend-swatch ${meta.shapeClass}`,
          style: `background:${meta.color}`,
        }),
        h("span", { text: meta.label }),
        h("span", {
          class: "ui-row__meta",
          style: "margin-left:auto",
          text: num(counts[type]).toLocaleString(),
        })
      )
    );
  });
  clearElement(el.legendEdges);
  Object.entries(EDGE_LABELS).forEach(([type, label]) => {
    el.legendEdges.appendChild(
      h(
        "div",
        { class: "ui-row" },
        h("span", {
          class: "legend-line",
          style: `background:${EDGE_COLORS[type] || "var(--text-muted)"}`,
        }),
        h("span", { text: label })
      )
    );
  });
}

function renderQuickLinks(stats) {
  const top = stats.top || {};
  const items = [
    ...(top.organizations || []).slice(0, 6),
    ...(top.ics_level1 || []).slice(0, 6),
  ];
  clearElement(el.quickLinks);
  items.forEach((item) => {
    const color = (TYPE_META[item.type] && TYPE_META[item.type].color) || "var(--text-muted)";
    el.quickLinks.appendChild(
      h(
        "button",
        { class: "ui-chip ui-chip--action", dataset: { id: item.id }, title: item.subtitle || "" },
        h("span", { class: "ui-dot", style: `--c:${color}` }),
        item.label
      )
    );
  });
}

function renderStats(stats) {
  state.stats = stats;
  const nc = stats.node_counts || {};
  const pills = [
    ["标准", nc.standard],
    ["机构", nc.organization],
    ["起草单位", nc.draft_unit],
    ["起草人", nc.person],
    ["ICS", nc.ics],
  ];
  clearElement(el.headerStats);
  // v2：顶栏统计是纯数据读数（.ui-stat），不再是有边框的胶囊
  pills.forEach(([name, count]) => {
    el.headerStats.appendChild(
      h(
        "span",
        { class: "ui-stat" },
        h("b", { text: num(count).toLocaleString() }),
        name
      )
    );
  });
  const built = (stats.meta && stats.meta.built_at) || "—";
  const subtitle = stats.dataset_subtitle || stats.dataset_label || "";
  el.subtitle.textContent = subtitle
    ? `${subtitle} · 图数据库构建于 ${built}`
    : `图数据库构建于 ${built}`;
  renderToggles(stats);
  renderLegend(stats);
  renderQuickLinks(stats);
  renderDatasetTabs();
}

function renderDatasetTabs() {
  if (!el.datasetTabs) return;
  clearElement(el.datasetTabs);
  state.datasets.forEach((ds) => {
    const count = ds.counts && ds.counts.standards;
    const btn = h(
      "button",
      {
        class: `ui-segmented__item dataset-tab${ds.id === state.dataset ? " active" : ""}`,
        type: "button",
        title: ds.available
          ? `${ds.subtitle || ds.label}${ds.built_at ? ` · 构建于 ${ds.built_at}` : ""}`
          : "该数据集尚未构建图数据库",
        disabled: !ds.available,
      },
      ds.label,
      count ? h("span", { class: "ui-segmented__count", text: num(count).toLocaleString() }) : null
    );
    btn.addEventListener("click", () => switchDataset(ds.id));
    el.datasetTabs.appendChild(btn);
  });
}

async function switchDataset(name) {
  if (!name || name === state.dataset) return;
  const target = state.datasets.find((ds) => ds.id === name);
  if (target && !target.available) {
    toast(`数据集 ${target.label} 尚未构建图数据库`, true);
    return;
  }
  state.dataset = name;
  loadSeq += 1;
  detailSeq += 1;
  searchSeq += 1;
  if (cy) cy.elements().remove();
  state.mode = "idle";
  state.overviewMode = null;
  state.selectedId = null;
  state.visibleTypes = new Set(Object.keys(TYPE_META));
  el.searchInput.value = "";
  clearElement(el.searchResults);
  el.searchResults.appendChild(
    h("div", {
      class: "ui-text-muted ui-text-sm",
      text: "输入关键词搜索，或选择类型查看热门节点。",
    })
  );
  showDetailEmpty();
  updateViewButtons();
  renderDatasetTabs();
  try {
    const stats = await apiGet("/api/stats");
    renderStats(stats);
  } catch (err) {
    toast(`加载统计信息失败：${err.message}`, true);
  }
  await loadOverview("org-ics");
}

/* ---------- Cytoscape 初始化与事件 ---------- */

function initCytoscape() {
  if (typeof cytoscape === "undefined") {
    clearElement(el.cy);
    el.cy.appendChild(
      h("div", {
        class: "ui-fatal",
        text: "未能加载 Cytoscape.js（web/vendor/cytoscape.min.js），请检查本地文件。",
      })
    );
    return false;
  }

  cy = cytoscape({
    container: el.cy,
    minZoom: 0.1,
    maxZoom: 4,
    style: buildCyStyle(),
  });

  cy.on("mouseover", "node", (evt) => {
    const node = evt.target;
    node.addClass("show-label");
    node.connectedEdges(".labeled").addClass("lit");
    showTooltip(node);
  });
  cy.on("mouseout", "node", (evt) => {
    const node = evt.target;
    node.removeClass("show-label");
    node.connectedEdges(".labeled").removeClass("lit");
    hideTooltip();
  });
  cy.on("pan zoom", hideTooltip);
  cy.on("tap", "node", (evt) => {
    const id = evt.target.id();
    highlightNode(id);
    showNodeDetail(id);
  });
  cy.on("dblclick", "node", (evt) => {
    const id = evt.target.id();
    if (state.mode === "overview") {
      focusNode(id, true);
    } else {
      expandNode(id);
    }
  });

  // 拖拽跟随：grab 一次性预计算 → drag 按 delta 批量平移 → free 清理
  cy.on("grab", "node", onGrabNode);
  cy.on("drag", "node", onDragNode);
  cy.on("free", "node", onFreeNode);
  cy.on("layoutstart", endDragSession);
  cy.on("remove", endDragSession);
  return true;
}

function showTooltip(node) {
  const data = node.data();
  const meta = TYPE_META[data.type] || { label: data.type, color: "#94a3b8" };
  clearElement(el.tooltip);
  el.tooltip.appendChild(
    h("span", { class: "ui-badge", style: `--c:${meta.color}`, text: meta.label })
  );
  el.tooltip.appendChild(h("div", { class: "ui-tooltip__label", text: data.label }));
  el.tooltip.appendChild(
    h("div", { class: "ui-tooltip__sub", text: data.subtitle || "" })
  );
  el.tooltip.classList.remove("hidden");

  const pos = node.renderedPosition();
  const width = canvasWrap.clientWidth;
  const height = canvasWrap.clientHeight;
  const tipW = el.tooltip.offsetWidth;
  const tipH = el.tooltip.offsetHeight;
  let left = pos.x + 14;
  let top = pos.y + 14;
  if (left + tipW > width - 8) left = Math.max(8, pos.x - tipW - 14);
  if (top + tipH > height - 8) top = Math.max(8, pos.y - tipH - 14);
  el.tooltip.style.left = `${left}px`;
  el.tooltip.style.top = `${top}px`;
}

function hideTooltip() {
  el.tooltip.classList.add("hidden");
}

/* ---------- 事件绑定与启动 ---------- */

function bindStaticEvents() {
  if (el.themeToggle) {
    el.themeToggle.addEventListener("click", () => {
      applyTheme(currentTheme() === "dark" ? "light" : "dark");
    });
  }

  if (el.followModes) {
    el.followModes.addEventListener("click", (evt) => {
      const btn = evt.target.closest("button[data-follow]");
      if (btn) setFollowMode(btn.dataset.follow);
    });
  }

  el.searchBtn.addEventListener("click", () => {
    clearTimeout(searchTimer);
    doSearch();
  });
  el.searchInput.addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(doSearch, 260);
  });
  el.searchInput.addEventListener("keydown", (evt) => {
    if (evt.key === "Enter") {
      clearTimeout(searchTimer);
      doSearch();
    }
  });
  el.typeFilter.addEventListener("change", () => {
    clearTimeout(searchTimer);
    doSearch();
  });

  el.searchResults.addEventListener("click", (evt) => {
    const item = evt.target.closest(".result-item");
    if (item && item.dataset.id) {
      focusNode(item.dataset.id, true);
    }
  });

  el.quickLinks.addEventListener("click", (evt) => {
    const item = evt.target.closest(".quick-link");
    if (item && item.dataset.id) {
      focusNode(item.dataset.id, true);
    }
  });

  el.typeToggles.addEventListener("change", (evt) => {
    const input = evt.target;
    if (!input || !input.matches || !input.matches("input[data-type]")) return;
    const type = input.dataset.type;
    if (input.checked) {
      state.visibleTypes.add(type);
    } else {
      state.visibleTypes.delete(type);
    }
    applyTypeVisibility();
  });

  el.detailContent.addEventListener("click", (evt) => {
    const btn = evt.target.closest("button[data-action]");
    if (!btn) return;
    const action = btn.dataset.action;
    const id = btn.dataset.id;
    if (!id) return;
    if (action === "focus") {
      focusNode(id, true);
    } else if (action === "merge") {
      expandNode(id);
    } else if (action === "neighbor") {
      const existing = cy ? cy.getElementById(id) : null;
      if (existing && existing.length) {
        highlightNode(id);
        cy.animate(
          { center: { eles: existing }, zoom: Math.max(cy.zoom(), 0.9) },
          { duration: 280 }
        );
        showNodeDetail(id);
      } else {
        focusNode(id, true);
      }
    }
  });

  el.btnOverviewOrgIcs.addEventListener("click", () => loadOverview("org-ics"));
  el.btnOverviewOrgOrg.addEventListener("click", () => loadOverview("org"));
  el.btnFit.addEventListener("click", () => {
    if (cy && cy.elements().length) cy.fit(cy.elements(), 50);
  });
  el.btnClear.addEventListener("click", () => {
    if (!cy) return;
    loadSeq += 1;
    detailSeq += 1;
    cy.elements().remove();
    state.mode = "idle";
    state.overviewMode = null;
    state.selectedId = null;
    updateViewButtons();
    showDetailEmpty();
    setHint("画布已清空 · 从左侧搜索或点击视图按钮重新加载");
  });

  window.addEventListener("resize", () => {
    if (cy) cy.resize();
  });
  document.addEventListener("keydown", (evt) => {
    if (evt.key === "Escape") hideTooltip();
  });
}

async function init() {
  el.cy = document.getElementById("cy");
  el.loading = document.getElementById("loading");
  el.hint = document.getElementById("hint");
  el.tooltip = document.getElementById("tooltip");
  el.toast = document.getElementById("toast");
  el.searchInput = document.getElementById("searchInput");
  el.searchBtn = document.getElementById("searchBtn");
  el.typeFilter = document.getElementById("typeFilter");
  el.searchResults = document.getElementById("searchResults");
  el.btnOverviewOrgIcs = document.getElementById("btnOverviewOrgIcs");
  el.btnOverviewOrgOrg = document.getElementById("btnOverviewOrgOrg");
  el.btnFit = document.getElementById("btnFit");
  el.btnClear = document.getElementById("btnClear");
  el.quickLinks = document.getElementById("quickLinks");
  el.typeToggles = document.getElementById("typeToggles");
  el.legendNodes = document.getElementById("legendNodes");
  el.legendEdges = document.getElementById("legendEdges");
  el.detailEmpty = document.getElementById("detailEmpty");
  el.detailContent = document.getElementById("detailContent");
  el.headerStats = document.getElementById("headerStats");
  el.subtitle = document.getElementById("subtitle");
  el.datasetTabs = document.getElementById("datasetTabs");
  el.themeToggle = document.getElementById("themeToggle");
  el.followModes = document.getElementById("followModes");
  canvasWrap = el.cy.parentElement;

  initTheme();
  setFollowMode(storedFollowMode(), { force: true, persist: false });

  if (!initCytoscape()) return;
  bindStaticEvents();
  updateViewButtons();

  try {
    const meta = await apiGet("/api/datasets");
    state.datasets = meta.datasets || [];
    const fallback = state.datasets.find((ds) => ds.available);
    const preferred = state.datasets.find((ds) => ds.id === meta.default);
    state.dataset = (preferred && preferred.available && preferred.id) ||
      (fallback && fallback.id) ||
      null;
    renderDatasetTabs();
  } catch (err) {
    toast(`加载数据集列表失败：${err.message}`, true);
  }

  try {
    const stats = await apiGet("/api/stats");
    renderStats(stats);
  } catch (err) {
    toast(`加载统计信息失败：${err.message}`, true);
  }

  await loadOverview("org-ics");
}

window.GBGraph = {
  getCy: () => cy,
  state,
  applyTheme,
  currentTheme,
  setFollowMode,
  getFollowMode: () => follow.mode,
  getFollowSession: () => follow,
  focusNode,
  expandNode,
  loadOverview,
  showNodeDetail,
  switchDataset,
};

init();
