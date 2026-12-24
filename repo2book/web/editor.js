import { $, esc, icon, depths, options, api, error, toast, budget, privacy } from "./ui.js";

let dirty = false;
export const hasEdits = () => dirty;
export const resetEditor = () => {
  dirty = false;
};

function control(action, label, symbol, disabled = false) {
  return `<button type="button" class="icon" data-edit="${action}" title="${label}" aria-label="${label}" ${disabled ? "disabled" : ""}>${icon(symbol)}</button>`;
}
export function editor(job, settings, run) {
  const host = $("#editor");
  const info = new Map(job.knowledge.topics.map((t) => [t.id, t]));
  const targets = new Map(job.plan.chapters.flatMap((c) => c.topics.map((t) => [t.id, t])));
  let chapters = job.plan.chapters;
  const folded = new Set(chapters.slice(1));
  host.innerHTML = `<div class="row"><h2>编辑大纲</h2><button id="add">${icon("add")}新增章节</button></div>
    <p class="muted">${esc(job.knowledge.overview)}</p>
    <p class="muted small">前置知识点应放在同一章或更早的章节。保存时，源码精读的直接前提会自动提升到至少「系统掌握」。</p>
    <form id="plan-form"><div id="chapters"></div>
    <div id="privacy">${privacy(settings)}</div>
    <div class="panel row confirm">${budget(job.budget)}
    <div class="buttons"><button value="save">保存大纲</button>
      <button class="primary" value="confirm">确认并生成 ${icon("arrow")}</button></div></div>
    <p role="alert" hidden></p></form>`;
  function topic(t, i, k) {
    const meta = info.get(t.id);
    return `<div class="topic" data-topic="${k}">
      <div class="row"><h3>${esc(meta.name)} <small>${esc(t.id)}</small></h3>
      ${control("omit", "移除知识点", "close")}</div>
      <p class="small muted">${esc(meta.reason)} · ${esc(meta.entry)}
      ${meta.requires.length ? " · 依赖 " + meta.requires.map((d) => esc(info.get(d).name) + " (" + d + ")").join("、") : ""}</p>
      <label>引导问题<input required maxlength="4000" name="question" value="${esc(t.question)}"></label>
      <div class="buttons"><label class="inline">深度<select name="depth">${options(Object.entries(depths), t.depth)}</select></label>
        <label class="inline">移至<select name="move">${options(
          chapters.map((_, n) => [n, "第 " + (n + 1) + " 章"]),
          i,
        )}</select></label></div>
    </div>`;
  }
  function draw() {
    const used = new Set(chapters.flatMap((ch) => ch.topics.map((t) => t.id)));
    const unused = [...info.values()].filter((t) => !used.has(t.id));
    $("#chapters").innerHTML = chapters
      .map(
        (ch, i) => `<section class="panel chapter" data-chapter="${i}">
      <div class="row"><button type="button" class="fold" data-edit="fold" aria-expanded="${!folded.has(ch)}">
        ${icon(folded.has(ch) ? "right" : "down")}<span>第 ${i + 1} 章</span><b>${esc(ch.title) || "新章节"}</b></button><div class="order">
        ${control("up", "上移章节", "up", !i)}${control("down", "下移章节", "down", i === chapters.length - 1)}
        ${control("remove", "移除章节", "close", chapters.length === 1)}</div></div>
      <div class="fields" ${folded.has(ch) ? "hidden" : ""}><label>章节标题<input required maxlength="4000" name="title" value="${esc(ch.title)}"></label>
      <label>学习目标<textarea required maxlength="4000" rows="2" name="goal">${esc(ch.goal)}</textarea></label>
      ${ch.topics.map((t, k) => topic(t, i, k)).join("") || '<p class="warning">请添加知识点，或移除空章节。</p>'}
      ${unused.length ? `<select name="restore" aria-label="添加知识点">${options([["", "＋ 添加知识点"], ...unused.map((t) => [t.id, t.name])], "")}</select>` : ""}
      </div></section>`,
      )
      .join("");
  }
  draw();
  $("#add").onclick = () => {
    if (chapters.length >= 40) return toast("最多 40 章");
    chapters.push({ title: "", goal: "", topics: [] });
    dirty = true;
    draw();
    $(".chapter:last-child [name=title]").focus();
  };
  $("#chapters").onclick = (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    const i = Number(b.closest(".chapter").dataset.chapter);
    const action = b.dataset.edit;
    if (action === "fold") {
      if (folded.has(chapters[i])) folded.delete(chapters[i]);
      else folded.add(chapters[i]);
      draw();
      document.querySelectorAll(".fold")[i].focus({ preventScroll: true });
      return;
    }
    if (action === "remove") {
      if (!confirm("移除此章节？其中的知识点可重新添加。")) return;
      chapters.splice(i, 1);
    } else if (action === "omit") {
      chapters[i].topics.splice(Number(b.closest(".topic").dataset.topic), 1);
    } else {
      const n = i + (action === "up" ? -1 : 1);
      [chapters[i], chapters[n]] = [chapters[n], chapters[i]];
    }
    dirty = true;
    draw();
  };
  $("#chapters").oninput = (e) => {
    const { name, value } = e.target;
    const chapter = chapters[e.target.closest(".chapter").dataset.chapter];
    const k = e.target.closest(".topic")?.dataset.topic;
    dirty = true;
    if (name === "restore" && value) {
      const t = targets.get(value) || { id: value, depth: job.depth, question: info.get(value).reason };
      targets.set(value, t);
      chapter.topics.push(t);
      draw();
    } else if (name === "move") {
      chapters[Number(value)].topics.push(...chapter.topics.splice(k, 1));
      draw();
    } else if (k != null) chapter.topics[k][name] = value;
    else {
      chapter[name] = value;
      if (name === "title")
        e.target.closest(".chapter").querySelector("b").textContent = value || "新章节";
    }
  };
  $("#chapters").addEventListener(
    "invalid",
    (e) => {
      const el = e.target.closest(".chapter");
      folded.delete(chapters[el.dataset.chapter]);
      el.querySelector(".fields").hidden = false;
      el.querySelector(".fold").setAttribute("aria-expanded", "true");
    },
    true,
  );
  $("#plan-form").onsubmit = async (e) => {
    e.preventDefault();
    const data = { id: job.id, draft: job.draft, plan: { chapters } };
    $("#editor [role=alert]").hidden = true;
    const empty = chapters.findIndex((ch) => !ch.topics.length);
    if (empty >= 0)
      return error(new Error("第 " + (empty + 1) + " 章没有知识点，请添加知识点或移除该章。"));
    if (e.submitter?.value === "confirm")
      return run({ ...data, action: "confirm", budget: Number($("#budget").value) });
    try {
      const result = await api("save", data);
      job.draft = result.draft;
      result.plan.chapters.forEach((ch, i) => Object.assign(chapters[i], ch));
      for (const ch of chapters) for (const t of ch.topics) targets.set(t.id, t);
      dirty = false;
      draw();
      toast("大纲已保存");
    } catch (err) {
      error(err);
    }
  };
}
