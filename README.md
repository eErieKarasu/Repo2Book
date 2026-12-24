# Repo2Book

从一个本地项目或 GitHub 公共仓库生成中文技术教材。先在学习指南中看一条执行路径，再沿章节中的结论回到对应版本的源码。可以先读 Quick，单独深入一个机制，之后再提高整本书的深度。

**直接阅读样本**　[Quick 快速认知](examples/PocketFlow-验收/quick/site/index.html)　·　[Standard 系统掌握](examples/PocketFlow-验收/standard/site/index.html)　·　[Deep 源码精读](examples/PocketFlow-验收/deep/site/index.html)　·　[调度章节 Markdown](examples/PocketFlow-验收/deep/book/02.md)

这三份书使用固定版本的 PocketFlow 与预先编写的教学、审稿应答。检索、引用核对、版本检查和导出均经过实际工作流。详见[验收记录](docs/acceptance.md)。

## 启动 Web 工作台

需要 macOS 或 Linux、Python 3.10 以上。请在项目根目录安装，已安装的环境可直接运行最后一行。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
repo2book web
```

浏览器打开 [http://127.0.0.1:17864/](http://127.0.0.1:17864/)。先点击下方任意一本示例教材即可阅读，无需密钥或前端构建。运行源码时也可以用 `python -m repo2book web`。

![Repo2Book 工作台，含仓库选择、教学深度和示例教材](docs/workbench.png)

1. 点右上角「模型设置」，填写支持 JSON 的 Chat Completions 兼容模型。首次启动使用下方的环境变量。网页修改仅在当前服务进程生效，重启后重新读取环境变量。测试连接会发送一次简短请求，不含源码。
2. 在「工作台」输入 GitHub 公共仓库地址，可选分支、标签或完整提交。也可切换「本地目录」浏览文件夹，或直接输入路径。相对路径从启动服务的目录算起。**生成时会向所选接口发送源码片段**，请在确认前检查接口和项目范围。
3. 选择深度，按需在「高级设置」限制本次请求次数。默认直接成书。打开「先编辑大纲」后，先生成可修改的章节和知识点，保存时会检查依赖，确认后继续写作。
4. 在「生成任务」查看阶段、模型调用次数和任务记录。可以关闭浏览器，保持终端服务运行。一次只运行一个生成或校验任务。暂停在下次模型请求前生效，已发出的请求可能仍会计费。预算耗尽、服务重启或配置修正后，在任务详情中继续。源码若有变化，请另建教材。
5. 在「我的书架」按项目名或路径搜索，打开详情可阅读、校验、升级全书、深化知识点或导出 ZIP。解压后打开 `site/index.html`，Markdown 在 `book/`。压缩包包含引用源码和审查数据，分享前请检查。归档仅从默认列表隐藏，可筛选「已归档」找回。

用 `Ctrl+C` 停止服务。默认书架是启动目录下的 `repo2book-library.r2b/`，再次启动时使用相同目录即可恢复。可用 `repo2book web --library ~/MyBooks.r2b --port 0` 指定新的空目录或已有工作台书架并自动选择端口，使用终端打印的地址访问。每本书有独立的 CLI 工作区，路径见详情页。工作台只列出通过它创建的任务，不自动扫描已有 CLI 项目。

工作台供个人在可信电脑上使用，仅监听 IPv4 回环地址，无用户账号。请勿在多人共享主机运行或通过反向代理、端口转发对外开放。网页版与命令行共用生成流程，详见[工作台验收记录](docs/acceptance.md#web)。

## 使用命令行生成

安装步骤同上，使用 CLI 时无需运行 Web 服务。运行 `repo2book --help` 可查看全部命令。

默认模型配置从当前进程环境读取。以下第一行适用于 macOS 默认的 zsh，输入不会回显或写进命令历史。

```zsh
read -rs 'REPO2BOOK_API_KEY?模型 API Key > '
export REPO2BOOK_API_KEY
repo2book generate https://github.com/The-Pocket/PocketFlow \
  --ref f74d023f93607b8c3268133339a5e532a949898c -o pocket.r2b
repo2book verify pocket.r2b
```

完成后在浏览器中打开 `pocket.r2b/current/site/index.html`。也可用 `python -m repo2book` 代替 `repo2book`。

| 配置 | 用途 |
| --- | --- |
| `REPO2BOOK_BASE_URL` | 默认 `https://api.openai.com/v1`，程序追加 `/chat/completions`。支持 HTTPS 与本机 HTTP |
| `REPO2BOOK_MODEL` | 默认 `gpt-4.1-mini`，可改为接口实际提供的模型 ID |
| `REPO2BOOK_API_KEY` | 指定接口的 Bearer 密钥。本地免鉴权服务可省略。仅默认接口会回退读取 `OPENAI_API_KEY` |
| `REPO2BOOK_JSON_MODE` | 默认请求 `json_object`。接口不支持此参数时设为 `0`，模型仍需返回 JSON |
| `--budget N` | 单次命令最多 N 次模型请求，默认 180。重试和修订计入，续做保留历史计数。没有单价时只记录用量 |

**源码隐私**　模型会收到仓库路径、说明、检索结果、源码片段与章节上下文。先确认所选接口可以接收这些材料。凭据过滤只能识别部分模式。处理内部项目时建议使用已配置好的本机模型，切换接口前清除不适用于新接口的密钥。例如，在本地服务已就绪的情况下运行

```bash
unset REPO2BOOK_API_KEY
export REPO2BOOK_BASE_URL=http://127.0.0.1:11434/v1
export REPO2BOOK_MODEL='替换为本机模型的实际名称'
repo2book generate ./tests/fixtures/mixed -o mixed.r2b
```

## 选择教学深度

| 档位 | 读者要做的事 |
| --- | --- |
| `quick` | 看全景图，跟随最小示例解释组件协作 |
| `standard`（默认） | 对照关键源码，解释状态变化，完成面试追问与独立探索 |
| `deep` | 按需求、提示和局部代码重建核心机制，设计改造与对照实验 |

核心和重要机制跟随全书。辅助内容在 Deep 时升至 Standard，外围保留 Quick 与源码入口。单独指定的专题可到任意更深档位。已有深度在升级中保留。Deep 的直接前提至少达到 Standard。

## 先改大纲，再写正文

```bash
repo2book plan ./tests/fixtures/pocketflow --depth quick -o study.r2b
# 编辑 study.r2b/plan.json 后继续
repo2book resume study.r2b --confirm
```

`generate --plan` 与 `plan` 等价。暂停时没有正文。先看 `knowledge.json` 中各知识点的 `id`、`reason`、`entry` 和 `requires`。在 `plan.json` 中移动或删除章节和专题，调整标题、目标、问题与深度。一章的结构如下，实际 ID 以当次知识地图为准。

```json
{
  "chapters": [
    {
      "title": "分数如何决定下一步？",
      "goal": "沿节点调用和调度循环解释公开返回值。",
      "topics": [
        {"id": "node", "depth": "standard", "question": "一次执行怎样把结果交给调用方？"},
        {"id": "flow", "depth": "deep", "question": "如何实现带步数上限的分支调度？"}
      ]
    }
  ]
}
```

同一 ID 只出现一次，前提放在本章或更早的章节。互相依赖的主题可合并到一章。核对失败会指出冲突并保留修改，修正后重新确认。原始大纲在 `initial-plan.json`，确认后的目标保存在任务目录，续做不会重新读取后改的草稿。

## 深化、升级与恢复

```bash
# 将 flow 换成学习指南中实际列出的知识点 ID
repo2book deepen study.r2b flow --depth deep
repo2book upgrade study.r2b --depth standard
repo2book upgrade study.r2b --depth deep
repo2book verify study.r2b
```

`deepen` 默认 Deep。最初从 Plan 移除的专题也能按 ID 恢复，系统会一并补齐其缺失的前提。全书升级会重新规划，按专题复用已审查内容。目标已达到时直接返回当前书，不消耗模型调用。

中断或预算耗尽时，执行 `repo2book resume study.r2b --budget 80` 或重跑原命令。接口失败可先修复配置。每章有一次额外补查或修订机会，仍未达标就记录缺口。只有整章通过才对读者展示。

| 工作区路径 | 内容 |
| --- | --- |
| `current/site/index.html` · `current/book/index.md` | 当前可交付版本的离线入口和 Markdown 指南 |
| `current/data/` | 源码索引、知识地图、计划、质量报告、审查数据和文件清单 |
| `partial/` | 未完成任务中已通过的章节，不会替换上次完整版本 |
| `quality-report.json` · `verification.json` | 最近生成任务与显式离线校验的结果。历史成书报告保存在各版本中 |
| `snapshot.json` · `jobs/` · `versions/` | 输入清单与排除原因、任务断点与用量、独立版本 |
| `pin.json` · `source.tar.gz` | 仅 GitHub 输入使用，保存固定提交和原始归档 |

同一工作区同一时间只运行一个写入任务。保留整个目录可续做。分享时只复制 `current/` 实际指向的版本目录，注意其中包含所引用的源码。不要编辑工作目录中的检查点。可编辑的读者副本应另存。命令成功或正常等待确认时退出码为 0，部分完成为 3，失败为 1，参数错误为 2。

## 版本和范围

- GitHub 地址使用 `https://github.com/owner/repo`。用 `--ref` 选分支、标签或完整提交，默认 HEAD。首次解析后始终沿用固定提交。GitHub 匿名 API 配额用尽时，程序会尝试从公开归档头读取完整提交号。若仍失败，可在配额重置后继续，或指定 40 位提交号新建任务以跳过 API 解析。GitHub 工作区会缓存原始归档，包含分析时跳过的内容。
- 本地输入包括未提交的文本修改。生成和复核时都按相对路径和实际内容核对快照。本地源码变化或需要换提交时，用新的 `-o` 目录生成，保留旧书。
- 不运行被分析项目。工具只读 UTF-8 普通文件，跳过链接、版本元数据、常见依赖和构建目录、凭据、二进制与大文件。单文件上限 1 MiB，总文本 48 MiB，最多 30000 个文本文件。归档下载上限 100 MiB，展开规模上限 512 MiB。超出总量可选较小的本地子目录。
- 行号和片段可核对，运行行为仍是静态推断。报告列出覆盖范围与缺口。模型审稿可能漏掉技术错误，关键结论应回到索引逐项检查。

## 开发验证

```bash
python -m pip install -e '.[dev]'
python -m pytest -q
ruff check repo2book tests
python -m tests.preview preview-output
python -m build --wheel
```

预览命令在新目录中从本地夹具导出三档教材，不使用模型或网络。测试中的 HTTP 服务仅在回环地址临时监听。真实模型验收、样本归属和已知边界见[验收记录](docs/acceptance.md)。

## 产品讨论与决策

[决策台账](docs/decisions/README.md)按编号记录每项选择的时间、理由、影响与讨论出处。[问题索引](docs/decisions/README.md#open)汇总六组 MVP 设计问题及其结论。

- [01 · GitHub 项目学习文档思路](docs/conversation/01-GitHub项目学习文档思路.md)：产品定位、输入输出、技术架构、MVP 与 PocketFlow 教材设计。
- [02 · Repo2Book 产品需求与 MVP 设计](docs/conversation/02-Repo2Book产品需求与MVP设计.md)记录三档教学、知识补充、渐进式升级、生成模式、分层覆盖与复现教程的交付边界。
- [03 · Repo2Book 技术架构](docs/conversation/03-Repo2Book技术架构.md)给出 MVP 设计基线，涵盖工作流与 Agent 分工、教学规划、证据校验、交付和升级恢复。

## 原型示例

### Repo2Book · PocketFlow 教材原型

位于 [`examples/Repo2Book_PocketFlow_教材原型/`](examples/Repo2Book_PocketFlow_教材原型/README.md)，用于展示 `deep` 深度、中文输出的教材交付形式。

- [离线阅读器](examples/Repo2Book_PocketFlow_教材原型/site/index.html)：在本地浏览器中打开该 HTML 文件即可阅读。
- [全书目录](examples/Repo2Book_PocketFlow_教材原型/book/00-全书目录.md)：六篇、24 章规划。
- [第 04 章：BaseNode 生命周期](examples/Repo2Book_PocketFlow_教材原型/book/04-BaseNode-生命周期.md)。
- [第 09 章：Flow 调度器](examples/Repo2Book_PocketFlow_教材原型/book/09-Flow-调度器.md)。
- [第 16 章：异步批处理](examples/Repo2Book_PocketFlow_教材原型/book/16-异步批处理.md)。
- [质量报告](examples/Repo2Book_PocketFlow_教材原型/data/quality-report.json)：验证状态及未完成项。

原型包含 3 章正文、3 个 Python 教学示例、2 张 SVG 图和源码索引。其余 21 章正文与 PDF / EPUB 尚未生成，示例尚未在固定上游 Commit 环境中完成集成测试。运行示例的环境准备见[原型说明](examples/Repo2Book_PocketFlow_教材原型/README.md#学习示例环境)。
