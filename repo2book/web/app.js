import {
  $,
  esc,
  icon,
  title,
  depths,
  levels,
  options,
  api,
  popup,
  modal,
  toast,
  error,
  budget,
  privacy,
} from "./ui.js";
import { printArt, volume } from "./art.js";
import { editor, hasEdits, resetEditor } from "./editor.js";

const page = $("#page");
const status = {
  running: "生成中",
  planned: "待确认大纲",
  completed: "已完成",
  failed: "未完成",
  partial: "部分完成",
  paused: "已暂停",
};
const source = {
  kind: "github",
  github: "",
  local: "",
  ref: "",
  depth: "standard",
  budget: 180,
  pause: false,
};
let state,
  timer,
  serial = 0,
  route = "",
  filter = "",
  query = "";
const when = (iso) =>
  new Date(iso).toLocaleString("zh-CN", {
    month: "numeric",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
const badge = (job) =>
  `<span class="badge ${job.status}">${job.stopping ? "暂停中" : status[job.status]}</span>`;
const url = (id, version) => `/books/${id}/${version}/`;
const read = (id, version, label = "开始阅读") =>
  `<a class="button primary" href="${url(id, version)}site/index.html" target="_blank" rel="noopener">${icon("open")}${label}</a>`;
const download = (id, version) =>
  `<a class="button" href="${url(id, version)}export.zip" title="含引用源码、Markdown、网页和质量报告">${icon("download")}导出 ZIP</a>`;

document
  .querySelectorAll("[data-icon]")
  .forEach((el) => el.insertAdjacentHTML("afterbegin", icon(el.dataset.icon)));
modal.addEventListener("close", () => modal.replaceChildren());
$("#settings").onclick = () => settings();
$("#help").onclick = () =>
  popup(
    "使用指南",
    `
  <h3>先看看生成效果</h3><p>首页的 PocketFlow 示例教材可直接阅读。三档使用同一份源码和预编的教学应答，方便比较深度。</p>
  <h3>生成第一本书</h3><p>在「模型设置」填写兼容 Chat Completions 的接口，选择 GitHub 公共仓库或本地目录。源码片段会发送至所选模型，请确认有权分享。</p>
  <h3>控制范围和用量</h3><p>开启「先编辑大纲」可在写作前调整知识点。高级设置可限制单次任务的请求次数，达到上限后可以续做。</p>
  <h3>阅读与升级</h3><p>生成期间可以关闭网页，请保持本机服务运行。任务详情中可继续、校验或升级。解压导出的 ZIP 后打开 site/index.html 即可离线阅读，分享前请检查其中的源码。</p>
  <p class="muted">本地书架 · ${esc(state?.library)}</p>`,
  );

function signals() {
  const { ready, model, base } = state.settings;
  $("#signal").className = ready ? "ready" : "";
  $("#settings").title = ready ? model + " · " + base : "尚未配置模型";
  $("#active").hidden = !state.items.some((job) => job.status === "running");
}
function settings(after) {
  const s = state.settings;
  popup(
    "模型设置",
    `<form id="config">
    <p class="muted">使用支持 JSON 的 Chat Completions 兼容接口。设置仅在本次服务运行期间有效。</p>
    <label>Base URL<input required name="base" type="url" value="${esc(s.base)}"></label>
    <label>模型名称<input required name="model" value="${esc(s.model)}" placeholder="模型 ID"></label>
    <label>API Key<input type="password" name="key" autocomplete="off" placeholder="${s.has_key ? "已配置，留空保留当前密钥" : "本地免鉴权接口可留空"}"></label>
    <label class="inline" ${s.has_key ? "" : "hidden"}><input type="checkbox" name="clearKey"> 清除已保存的密钥</label>
    <label class="inline"><input type="checkbox" name="json" ${s.json_mode ? "checked" : ""}> 请求 JSON 模式</label>
    <p class="muted small">切换地址不会沿用旧密钥。测试连接会发出一次简短的模型请求，不含源码。</p>
    <div class="row"><button type="button" id="test">测试连接</button>
      <button class="primary">${after ? "保存并返回" : "保存设置"}</button></div></form>`,
  );
  const form = $("#config"),
    f = form.elements;
  form.oninput = () => {
    $("#test").textContent = "测试连接";
  };
  f.base.oninput = () => {
    const same = f.base.value.trim().replace(/\/+$/, "") === s.base;
    f.key.value = "";
    f.key.disabled = false;
    f.clearKey.checked = false;
    f.key.placeholder =
      same && s.has_key ? "已配置，留空保留当前密钥" : "请输入该接口的密钥，免鉴权可留空";
    f.clearKey.parentElement.hidden = !(same && s.has_key);
  };
  f.clearKey.onchange = () => {
    f.key.disabled = f.clearKey.checked;
  };
  function config() {
    return {
      revision: s.revision,
      key: f.clearKey.checked ? "" : f.key.value || null,
      base: f.base.value.trim(),
      json_mode: f.json.checked,
      model: f.model.value.trim(),
    };
  }
  $("#test").onclick = async (e) => {
    const btn = e.currentTarget;
    if (!form.reportValidity()) return;
    btn.disabled = true;
    btn.textContent = "连接中…";
    $("dialog [role=alert]").hidden = true;
    try {
      await api("test", config());
      if (btn.textContent === "连接中…") btn.textContent = "连接成功";
    } catch (err) {
      if (btn.isConnected) error(err);
      btn.textContent = "重新测试";
    } finally {
      btn.disabled = false;
    }
  };
  form.onsubmit = async (e) => {
    e.preventDefault();
    try {
      state.settings = await api("settings", config());
      signals();
      modal.close();
      toast(
        !state.settings.ready
          ? "已清除密钥，请重新配置模型。"
          : after
            ? "设置已保存，请确认后再次提交。"
            : "模型设置已保存",
      );
      if ($("#privacy")) $("#privacy").innerHTML = privacy(state.settings);
    } catch (err) {
      error(err);
    }
  };
}

async function folders(path = "") {
  try {
    const data = await api("folders", { path });
    popup(
      "选择本地目录",
      `<div class="row"><button id="parent">${icon("up")}上一级</button><button id="home-dir">用户目录</button></div>
      <p class="path">${esc(data.path)}</p><div class="folders">
      ${data.folders.map((f) => `<button>${icon("folder")}${esc(f)}${icon("right")}</button>`).join("") || '<p class="muted">没有可见的子目录</p>'}
      </div><button class="primary" id="choose">选择此目录</button>`,
    );
    $("#parent").onclick = () => folders(data.parent);
    $("#home-dir").onclick = () => folders(data.home);
    document
      .querySelectorAll(".folders button")
      .forEach((el, i) => (el.onclick = () => folders(data.path + "/" + data.folders[i])));
    $("#choose").onclick = () => {
      source.local = $("#source").value = data.path;
      modal.close();
    };
  } catch (err) {
    error(err);
  }
}

function cover(d) {
  return `<div class="cover ${d}" aria-hidden="true"><canvas data-print="${levels.indexOf(d) + 1}"></canvas><b>${title(d)}</b><span>REPO2BOOK</span></div>`;
}
function samples() {
  return `<section class="samples"><div class="row"><h2>示例教材</h2>
    <a href="#shelf" class="muted">我的书架 ${icon("right")}</a></div>
    <div class="grid">${state.samples
      .map(
        ({
          id,
          count,
        }) => `<a class="sample" target="_blank" rel="noopener" href="${url(id, "sample")}site/index.html">
    ${cover(id)}<div><h3>PocketFlow</h3><p>${title(id)} · ${depths[id]}</p><small>共 ${count} 章</small></div>${icon("external")}</a>`,
      )
      .join("")}</div></section>`;
}

function home() {
  const git = source.kind === "github";
  const hints = ["看懂全貌与核心流程", "掌握关键机制与源码", "逐步复现与改造实验"];
  const unfinished = state.items.find((j) => !j.archived && j.status !== "completed");
  page.innerHTML = `
    <div class="hero"><canvas data-print="0" aria-hidden="true"></canvas>
      <h1>新建教材</h1><p>从代码仓库生成可追溯到源码的中文教材。</p></div>
    <form id="create" class="panel">
      <div class="tabs"><button type="button" aria-pressed="${git}" data-kind="github">${icon("github")}GitHub 仓库</button>
        <button type="button" aria-pressed="${!git}" data-kind="local">${icon("folder")}本地目录</button></div>
      <div class="source">
        <label class="field">${icon(git ? "link" : "folder")}<input id="source" aria-label="${git ? "GitHub 仓库地址" : "本地目录路径"}" required type="${git ? "url" : "text"}" placeholder="${git ? "https://github.com/owner/repository" : "输入本地项目路径，或点击浏览选择目录"}" value="${esc(source[source.kind])}"></label>
        ${git ? `<label class="field ref">${icon("branch")}<input aria-label="分支、标签或提交" id="ref" value="${esc(source.ref)}" placeholder="分支或标签（可选）"></label>` : '<button type="button" id="browse">浏览目录</button>'}
      </div>
      <fieldset><legend>学习深度</legend>
        <div class="grid choices">${levels
          .map(
            (d, i) => `<label>
          <input type="radio" name="depth" value="${d}" ${source.depth === d ? "checked" : ""}>${volume(i)}
          <span><strong>${depths[d]}</strong> <em>${title(d)}</em><small>${hints[i]}</small></span>
          <span class="tick">${icon("check")}</span></label>`,
          )
          .join("")}</div>
      </fieldset>
      <div class="actions">
        <label class="inline switch"><input type="checkbox" id="plan" ${source.pause ? "checked" : ""}>先编辑大纲</label>
        <button type="button" class="flat" aria-expanded="false" id="advanced">${icon("tune")}高级设置</button>
        <button class="primary start">${source.pause ? "生成大纲" : "开始生成"} ${icon("arrow")}</button>
      </div>
      <div id="limits" hidden>${budget(source.budget)}<p class="muted small">研究、写作、审稿和重试共用本次上限，耗尽后可在生成任务中继续。</p></div>
      <p role="alert" hidden></p>
    </form>
    ${unfinished ? `<a class="resume" href="#task/${unfinished.id}">${badge(unfinished)}<b>${esc(unfinished.title)}</b>查看任务 ${icon("right")}</a>` : ""}
    ${samples()}`;

  printArt();
  document.querySelectorAll("[data-kind]").forEach(
    (el) =>
      (el.onclick = () => {
        source.kind = el.dataset.kind;
        home();
        $("#source").focus();
      }),
  );
  $("#source").oninput = (e) => (source[source.kind] = e.target.value);
  if (git) $("#ref").oninput = (e) => (source.ref = e.target.value);
  else $("#browse").onclick = () => folders();
  $(".choices").onchange = (e) => (source.depth = e.target.value);
  $("#plan").onchange = (e) => {
    source.pause = e.target.checked;
    $(".start").innerHTML = (source.pause ? "生成大纲" : "开始生成") + icon("arrow");
  };
  $("#advanced").onclick = (e) => {
    $("#limits").hidden = !$("#limits").hidden;
    e.currentTarget.setAttribute("aria-expanded", !$("#limits").hidden);
  };
  $("#budget").oninput = (e) => (source.budget = Number(e.target.value));
  $("#budget").oninvalid = () => {
    $("#limits").hidden = false;
    $("#advanced").setAttribute("aria-expanded", "true");
  };
  $("#create").onsubmit = (e) => {
    e.preventDefault();
    const text = source[source.kind].trim();
    if (git && !/^https:\/\/github\.com\/[\w.-]+\/[\w.-]+\/?$/.test(text))
      return error(new Error("请输入 GitHub 公共仓库地址，如 https://github.com/The-Pocket/PocketFlow"));
    if (!text) return error(new Error("请填写项目路径。"));
    if (!state.settings.ready) return settings(true);
    popup(
      source.pause ? "确认生成大纲" : "确认生成教材",
      `<h3>${esc(text)}</h3>
      <p>${depths[source.depth]} · 本次最多 ${source.budget} 次模型请求</p>
      <p>${source.pause ? "规划完成后等待你编辑并确认大纲。" : "工作台会自动规划、写作、审稿并导出教材。"}</p>
      ${privacy(state.settings)}
      <div class="row"><button id="change">修改模型</button><button id="submit" class="primary">确认生成 ${icon("arrow")}</button></div>`,
    );
    $("#change").onclick = () => settings(true);
    $("#submit").onclick = () =>
      run({
        action: "generate",
        source: text,
        kind: source.kind,
        ref: git ? source.ref : "",
        depth: source.depth,
        pause: source.pause,
        budget: source.budget,
      });
  };
}

function library(shelf) {
  const filters = shelf
    ? [["", "全部教材"], ...Object.entries(depths)]
    : [["", "全部任务"], ...Object.entries(status)];
  page.innerHTML = `<div class="row heading"><h1>${shelf ? "我的书架" : "生成任务"}</h1><a href="#home" class="button primary">${icon("add")}新建教材</a></div>
    <div class="row filters"><input type="search" aria-label="搜索项目" placeholder="搜索项目或路径" value="${esc(query)}">
    <select aria-label="筛选">${options([...filters, ["archive", "已归档"]], filter)}</select></div>
    <div id="entries"></div><div id="examples"></div>`;
  $(".filters input").oninput = (e) => {
    query = e.target.value;
    entries(shelf);
  };
  $(".filters select").onchange = (e) => {
    filter = e.target.value;
    entries(shelf);
  };
  entries(shelf);
}
function entries(shelf) {
  const matches = (j) => j.spec.source.toLowerCase().includes(query.trim().toLowerCase());
  const items = state.items.filter(
    (j) =>
      matches(j) &&
      (filter === "archive"
        ? j.archived
        : !j.archived && (!filter || filter === (shelf ? (j.current || j.partial)?.depth : j.status))) &&
      (!shelf || j.current || j.partial),
  );
  $("#entries").innerHTML =
    items
      .map((j) => {
        const d = j.current?.depth || j.partial?.depth || j.depth;
        return `<div class="entry row">
      ${shelf ? cover(d) : icon(j.spec.kind === "github" ? "github" : "folder")}
      <a class="grow" href="#task/${j.id}"><h3>${esc(j.title)}</h3>
      <small>${esc(j.spec.source)} · ${depths[d]} · ${when(j.time)}</small></a>
      ${badge(j)}
      ${shelf ? read(j.id, j.current ? "current" : "partial", j.current ? "阅读" : "试读") : ""}
      <a class="button" href="#task/${j.id}">${j.status === "planned" ? "编辑大纲" : "查看详情"} ${icon("right")}</a>
    </div>`;
      })
      .join("") ||
    `<div class="empty">${icon(shelf ? "books" : "list")}<h3>${query || filter ? "没有符合条件的结果" : shelf ? "还没有生成的教材" : "还没有生成任务"}</h3>
    ${query || filter ? "" : '<a href="#home">从一个仓库开始 →</a>'}</div>`;
  $("#examples").innerHTML =
    shelf && !filter && !query
      ? `<h2>示例教材</h2>${state.samples
          .map(
            (s) => `<div class="entry row">
    ${cover(s.id)}<div class="grow"><h3>PocketFlow · ${title(s.id)}</h3><small>${depths[s.id]} · ${s.count} 章 · 预编应答</small></div>
    ${read(s.id, "sample", "阅读")}${download(s.id, "sample")}</div>`,
          )
          .join("")}`
      : "";
  printArt();
}

let submitting = false;
async function run(args) {
  if (submitting) return;
  if (args.action !== "verify" && !state.settings.ready) return settings(true);
  submitting = true;
  try {
    const result = await api("run", { revision: state.settings.revision, ...args });
    resetEditor();
    modal.close();
    if (location.hash === "#task/" + result.id) {
      window.scrollTo(0, 0);
      await render();
    } else location.hash = "#task/" + result.id;
  } catch (err) {
    error(err);
  } finally {
    submitting = false;
  }
}

function chooseAction(job, action) {
  const { id, current, knowledge } = job;
  if (action === "verify") return run({ id, action });
  if (!state.settings.ready) return settings(true);
  const increase = action === "upgrade";
  const focus = action === "deepen";
  const topics = knowledge?.topics.filter((t) => current?.covered[t.id] !== "deep") || [];
  popup(
    { upgrade: "升级全书", deepen: "深化知识点", resume: "继续生成" }[action],
    `
    <form id="continue">
    ${focus ? `<label>知识点<select id="topic">${options(topics.map((t) => [t.id, t.name + " · " + (depths[current.covered[t.id]] || "尚未收录")]))}</select></label>` : ""}
    ${increase || focus ? '<label>目标深度<select id="depth"></select></label><p class="muted">已深入的知识点会保留。通过校验后才会切换到新版本。</p>' : ""}
    ${budget(job.budget)}${privacy(state.settings)}
    <button class="primary">确认并继续 ${icon("arrow")}</button></form>`,
  );
  function depthsForTopic() {
    const from = increase ? current.depth : current.covered[$("#topic").value] || "quick";
    $("#depth").innerHTML = options(
      levels.slice(levels.indexOf(from) + 1).map((d) => [d, depths[d]]),
      focus ? "deep" : null,
    );
  }
  if (increase || focus) depthsForTopic();
  if (focus) $("#topic").onchange = depthsForTopic;
  $("#continue").onsubmit = (e) => {
    e.preventDefault();
    run({
      id,
      action,
      budget: Number($("#budget").value),
      topic: $("#topic")?.value,
      depth: $("#depth")?.value,
    });
  };
}

const stages = {
  snapshot: "源码快照",
  overview: "分析项目",
  plan: "规划大纲",
  chapters: "写作与审稿",
  export: "导出校验",
};
function logText(text) {
  const changes = { new: "新写", revised: "已修订", reused: "沿用原文", resumed: "从检查点恢复" };
  return text.replace(
    / · (quick|standard|deep) · (new|revised|reused|resumed)$/,
    (_, depth, change) => " · " + depths[depth] + " · " + changes[change],
  );
}
function progress(j) {
  const current = j.status === "completed" ? 5 : Object.keys(stages).indexOf(j.stage);
  return `<section class="panel progress">
    <ol>${Object.values(stages)
      .map(
        (label, i) =>
          `<li class="${i < current ? "done" : i === current ? "now" : ""}"><span>${i < current ? icon("check") : i + 1}</span>${label}</li>`,
      )
      .join("")}</ol>
    <div class="row"><h3>任务记录</h3><small>${esc(j.model) || "离线校验"} · 本次调用 ${j.calls} / ${j.budget}</small></div>
    <div class="log">${
      j.log
        .slice()
        .reverse()
        .map(
          ([time, text]) =>
            `<p><time>${new Date(time).toLocaleTimeString("zh-CN", { hour12: false })}</time>${esc(logText(text))}</p>`,
        )
        .join("") || "正在准备工作区…"
    }</div>
    ${j.error ? `<p class="warning">${esc(j.error)}</p>` : ""}
    ${j.stopping ? "<p>当前请求结束后，将在下次模型调用前暂停。</p>" : ""}
  </section>`;
}
function detail(j) {
  const { id, current, status: mode, knowledge } = j;
  const done = mode === "completed";
  const button = (action, label, style = "") =>
    `<button data-action="${action}" class="${style}">${label}</button>`;
  page.innerHTML = `<a class="back" href="#tasks">${icon("back")}生成任务</a>
    <div class="row"><h1>${esc(j.title)}</h1><div class="buttons">${badge(j)}
    ${mode !== "running" ? `<button id="archive" class="flat">${icon("archive")}${j.archived ? "移出归档" : "归档"}</button>` : ""}</div></div>
    <p class="muted">${esc(j.spec.source)} ${esc(j.spec.ref)} · ${depths[j.depth]}</p>
    <div class="buttons">
    ${mode === "running" && j.model ? `<button id="pause" ${j.stopping ? "disabled" : ""}>暂停任务</button>` : ""}
    ${["paused", "failed", "partial"].includes(mode) ? button(j.request[0] === "verify" ? "verify" : "resume", "继续任务", "primary") : ""}
    ${current ? read(id, "current", done ? "开始阅读" : "阅读已发布版本") + download(id, "current") : ""}
    ${done && current?.depth !== "deep" ? button("upgrade", "升级全书") : ""}
    ${done && knowledge?.topics.some((t) => current.covered[t.id] !== "deep") ? button("deepen", "深化知识点") : ""}
    ${done ? button("verify", "离线校验") : ""}
    </div>
    ${j.partial ? `<div class="row partial">已通过 ${j.partial.count} 章 ${read(id, "partial", "阅读部分章节")}${download(id, "partial")}</div>` : ""}
    <div id="editor"></div>
    ${progress(j)}
    ${
      current
        ? `<section class="panel report">
      <div class="row"><h2>已发布版本</h2><small>${esc(current.version.slice(0, 12))}</small></div>
      <p>${depths[current.depth]} · ${current.plan.length} 章 · 已覆盖 ${Object.keys(current.covered).length} 个知识点 · 引用 ${current.scope.cited_files.length} 个源文件</p>
      ${j.verification ? `<p>上次离线校验 · ${when(j.verification.time)} · ${j.verification.status === "passed" ? "通过" : "未通过"}</p>` : ""}
      <details><summary>目录与质量报告</summary><ol>${current.plan.map((t) => `<li>${esc(t)}</li>`).join("")}</ol>
      <h3>未验证与覆盖缺口</h3><ul>${current.unverified.map((t) => `<li>${esc(t)}</li>`).join("")}</ul></details></section>`
        : ""
    }
    <p class="muted path">工作区 · ${esc(j.folder)}</p>`;
  if (mode === "planned") editor(j, state.settings, run);
  document
    .querySelectorAll("[data-action]")
    .forEach((b) => (b.onclick = () => chooseAction(j, b.dataset.action)));
  if ($("#pause"))
    $("#pause").onclick = () =>
      api("pause", { id })
        .then(() => render())
        .catch(error);
  if ($("#archive"))
    $("#archive").onclick = async () => {
      try {
        await api("archive", { id });
        toast(j.archived ? "已移出归档" : "已归档，工作区文件会保留");
        location.hash = "#tasks";
      } catch (err) {
        error(err);
      }
    };
}

async function render(poll = false) {
  clearTimeout(timer);
  const next = location.hash || "#home";
  if (next !== route) {
    if (hasEdits() && !confirm("大纲有未保存的修改，确定离开吗？")) {
      history.replaceState(null, "", route);
      return;
    }
    resetEditor();
    route = next;
    filter = query = "";
    window.scrollTo(0, 0);
  }
  const token = ++serial;
  try {
    const data = await api("list");
    if (serial !== token) return;
    state = data;
    signals();
    const tab = route.startsWith("#task") ? "#tasks" : route;
    document
      .querySelectorAll("nav a")
      .forEach((a) =>
        a.getAttribute("href") === tab
          ? a.setAttribute("aria-current", "page")
          : a.removeAttribute("aria-current"),
      );
    document.title = ($("nav [aria-current]")?.textContent || "工作台") + " · Repo2Book";
    let watch = false;
    if (/^#task\/[a-f0-9]{32}$/.test(route)) {
      const job = await api("detail", { id: route.slice(6) });
      if (serial !== token) return;
      watch = job.status === "running";
      detail(job);
    } else if (tab === "#shelf" || tab === "#tasks") {
      if (poll && $("#entries")) entries(tab === "#shelf");
      else library(tab === "#shelf");
      watch = state.items.some((j) => j.status === "running");
    } else home();
    if (watch) timer = setTimeout(() => render(true), 1200);
  } catch (err) {
    if (serial !== token) return;
    page.innerHTML = `<div class="empty"><h3>无法载入工作台</h3><p>${esc(err.message)}</p><button id="retry">重新连接</button></div>`;
    $("#retry").onclick = () => render();
  }
}
window.addEventListener("hashchange", () => render());
window.addEventListener("beforeunload", (e) => {
  if (hasEdits()) {
    e.preventDefault();
    e.returnValue = true;
  }
});
render();
