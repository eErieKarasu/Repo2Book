# Repo2Book：PocketFlow 源码精通教材 · 产品样板

**这不是一本已经生成完成的 24 章教材**。它是一份可下载的 Repo2Book 产品原型交付物：包含 24 章教材规划、3 章较完整示例、源码证据索引、3 个教学示例脚本、两张 SVG 流程图，以及离线 HTML 阅读器。

- 原始仓库：[https://github.com/The-Pocket/PocketFlow](https://github.com/The-Pocket/PocketFlow)
- 固定 Commit：`f74d023f93607b8c3268133339a5e532a949898c`
- 教材语言：zh-CN；深度：deep
- 优先阅读：`site/index.html`（离线阅读器），或者 `book/00-全书目录.md`
- 示例章节：第 04、09、16 章
- 证据追踪：`data/source-index.json`
- 完整性与未完成项：`data/quality-report.json`

## 项目收录说明

2026-10-28 收录到 `examples/Repo2Book_PocketFlow_教材原型/`，作为 Repo2Book 的教材交付原型示例。

- 保留原型的 17 个内容文件，未收录 macOS 的 `.DS_Store`。
- 修正离线阅读器首页的三处 Markdown 相对链接，使其指向 `book/` 中的实际章节。
- 可直接打开[离线阅读器](site/index.html)；产品背景见[讨论记录](../../docs/conversation/01-GitHub项目学习文档思路.md)。
- 收录时核对内容文件、Python 语法、JSON 格式及本地链接；上游固定版本的运行集成验证仍未完成。

## 本次交付内容

```text
Repo2Book_PocketFlow_教材原型/
├── README.md
├── book/
│   ├── 00-全书目录.md
│   ├── 04-BaseNode-生命周期.md
│   ├── 09-Flow-调度器.md
│   └── 16-异步批处理.md
├── examples/
│   ├── 04-node-lifecycle.py
│   ├── 09-flow-routing.py
│   └── 16-async-parallel.py
├── assets/
│   ├── node-lifecycle.svg
│   └── flow-orchestration.svg
├── data/
│   ├── source-index.json
│   ├── manifest.json
│   └── quality-report.json
└── site/
    ├── index.html
    ├── 04.html
    ├── 09.html
    └── 16.html
```

## 学习示例环境

```bash
python -m pip install pocketflow
python examples/04-node-lifecycle.py
python examples/09-flow-routing.py
python examples/16-async-parallel.py
```

更严谨的复现实验应使用固定 Commit 的源码进行本地安装，而不是使用浮动的最新 PyPI 版本：

```bash
git clone https://github.com/The-Pocket/PocketFlow.git
cd PocketFlow
git checkout f74d023f93607b8c3268133339a5e532a949898c
python -m pip install -e .
```

`examples` 里的脚本完成了语法校验，但**由于构建环境无法访问或安装 GitHub 包，尚未在官方固定 Commit 的 PocketFlow 运行时实际执行**，不可将其当作已经通过集成测试的样例。

## 许可与素材

原始项目采用 MIT 许可证。此原型主要提供原创教材解释、原创练习代码和 GitHub 固定 Commit 源码链接，没有把上游核心源文件整体打包进来。发行正式教材时应核实许可证与归属信息。
