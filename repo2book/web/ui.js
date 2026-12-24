const paths = {
  desk: "M3 4h7v7H3z M14 4h7v5h-7z M3 15h7v5H3z M14 13h7v7h-7z",
  books: "M4 4v16M8 4v16m4-13v13m3-16 5 16",
  list: "M10 6h11m-11 6h11m-11 6h11M3 5l1.5 1.5L7 4m-4 8 1.5 1.5L7 11m-4 7h4",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M9 9a3 3 0 1 1 4.5 2.6Q12 12.4 12 14m0 3h.01",
  gear: "M10 3l.6-1h3l.8 2.4 2 .9 2.4-1.1 2 2.3-1 2.5.9 2 2 1v2.3l-2.3 1-.9 2 1 2.3-2.3 2-2.5-1-2 .9-.7 2H10l-.8-2.5-2-.8-2.5 1-2-2.4 1.2-2.3-.9-2-2.3-1v-2.6l2.4-1 .9-2-1.1-2.4L5.2 4l2.4 1 2.1-.9z M15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0",
  folder: "M3 5h7l2 2h9v12H3z M3 10h18",
  branch: "M6 4v11m0 0a3 3 0 1 0 0 6 3 3 0 1 0 0-6m3 3q9 0 9-9m0 0a3 3 0 1 0 0-6 3 3 0 1 0 0 6",
  link: "M10 13a4 4 0 0 0 6 0l4-4a4 4 0 0 0-6-6l-2 2m2 6a4 4 0 0 0-6 0l-4 4a4 4 0 0 0 6 6l2-2",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  back: "M20 12H4m6-6-6 6 6 6",
  tune: "M4 7h4m4 0h8M4 17h8m4 0h4M12 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0m4 10a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
  check: "m5 12 4.5 4.5L19 7",
  open: "M4 4q4-1 8 2 4-3 8-2v15q-4-1-8 2-4-3-8-2zM12 6v15",
  external: "M14 4h6v6m0-6-10 10m0-9H4v15h15v-6",
  right: "m9 6 6 6-6 6",
  down: "m6 9 6 6 6-6",
  up: "m6 15 6-6 6 6",
  close: "m6 6 12 12M18 6 6 18",
  add: "M4 12h16M12 4v16",
  download: "M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4",
  lock: "M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3m-4 5v2",
  layers: "m3 7 9-4 9 4-9 4zM3 12l9 4 9-4M3 17l9 4 9-4",
  archive: "M4 9v11h16V9M3 4h18v5H3zM10 13h4",
  github:
    "M12 1a11 11 0 0 0-3.5 21.43c.55.1.75-.24.75-.53v-2c-3.07.67-3.72-1.3-3.72-1.3-.5-1.26-1.22-1.6-1.22-1.6-1-.68.08-.67.08-.67 1.1.08 1.69 1.14 1.69 1.14.98 1.68 2.58 1.2 3.21.91.1-.71.38-1.2.7-1.47-2.45-.28-5.02-1.22-5.02-5.44 0-1.2.43-2.19 1.13-2.96-.11-.28-.49-1.4.11-2.92 0 0 .93-.3 3.04 1.13a10.5 10.5 0 0 1 5.51 0C16.85 5.3 17.78 5.6 17.78 5.6c.61 1.52.23 2.64.12 2.92.7.77 1.13 1.76 1.13 2.96 0 4.23-2.58 5.16-5.03 5.43.4.35.75 1.02.75 2.06v2.94c0 .3.2.64.76.53A11 11 0 0 0 12 1Z",
};
export function icon(name) {
  return `<svg class="symbol" aria-hidden="true" viewBox="0 0 24 24" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" ${name === "github" ? 'fill="currentColor"' : 'fill="none" stroke="currentColor"'}><path d="${paths[name]}"/></svg>`;
}
export const $ = (selector) => document.querySelector(selector);
export const esc = (text) =>
  String(text ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
export const depths = { quick: "快速认知", standard: "系统掌握", deep: "源码精读" };
export const levels = Object.keys(depths);
export const title = (s) => s[0].toUpperCase() + s.slice(1);
export const options = (items, current) =>
  items
    .map(
      ([key, text]) =>
        `<option value="${esc(key)}" ${key === current ? "selected" : ""}>${esc(text)}</option>`,
    )
    .join("");
export const modal = $("dialog");
export function popup(name, html) {
  modal.innerHTML = `<div class="row"><h2 id="modal-title">${esc(name)}</h2><button class="icon" aria-label="关闭" id="close">${icon("close")}</button></div>${html}<p role="alert" hidden></p>`;
  $("#close").onclick = () => modal.close();
  if (!modal.open) modal.showModal();
}
let hide;
export function toast(text) {
  const notice = $("#notice");
  notice.textContent = text;
  notice.hidden = false;
  clearTimeout(hide);
  hide = setTimeout(() => (notice.hidden = true), 4000);
}
export function error(err) {
  const node = modal.open ? $("dialog [role=alert]") : $("#page [role=alert]");
  if (!node) return toast(err.message);
  node.hidden = false;
  node.textContent = err.message;
  node.scrollIntoView({ block: "nearest" });
}
export async function api(cmd, data = {}) {
  const response = await fetch("/api/" + cmd, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Repo2Book": "1" },
    body: JSON.stringify(data),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error);
  return result;
}
export const budget = (n) =>
  `<label class="inline">本次模型调用上限 <input type="number" id="budget" value="${n}" min="1" max="10000" required> 次</label>`;
export function privacy(settings) {
  return `<p class="muted small">源码片段将发送至 ${esc(settings.base)}（${esc(settings.model)}）。调用可能产生费用。</p>`;
}
