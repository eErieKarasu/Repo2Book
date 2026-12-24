# Repo2Book 1.0 验收记录

2026-12-24 · [产品与架构基线](conversation/03-Repo2Book技术架构.md) · [实施决策](decisions/README.md#d-025) · [使用说明](../README.md)

本轮在 macOS、Python 3.14.2 上验证了程序、安装包和样本。**真实模型的端到端生成质量尚未验证。** 当前环境没有提供模型密钥或可用的本地模型。教学与审查使用可复查的[固定应答](../tests/sample.py)，跨语言测试使用[临时回环 HTTP 接口](../tests/test_model.py)。生产命令未接线到这些应答。最终验收由用户决定。

## 可以直接读的三份教材

同一份成绩单案例贯穿三档。下载到本地时保留整份目录，以免丢失正文、图示和索引。

| 档位 | 入口 | 对照重点 |
| --- | --- | --- |
| Quick | [导读](../examples/PocketFlow-验收/quick/site/index.html) · [成绩单](../examples/PocketFlow-验收/quick/book/01.md) | 节点和流程合讲，先借执行图和示例区分动作、数据与返回值 |
| Standard | [导读](../examples/PocketFlow-验收/standard/site/index.html) · [调度](../examples/PocketFlow-验收/standard/book/02.md) | 拆章追踪状态、两次动作与公开结果，解释缺边与浅拷贝 |
| Deep | [导读](../examples/PocketFlow-验收/deep/site/index.html) · [调度](../examples/PocketFlow-验收/deep/book/02.md) · [源码](../examples/PocketFlow-验收/deep/book/sources.md) · [报告](../examples/PocketFlow-验收/deep/data/quality-report.json) | 分步实现查表、循环与结果处理，给自环加上限并比较三个边界 |

样书固定在 [The-Pocket/PocketFlow 的指定提交](https://github.com/The-Pocket/PocketFlow/tree/f74d023f93607b8c3268133339a5e532a949898c)，收录 464 个文本文件，三档只直接引用其中的同步核心实现。原型中的[成绩单示例](../examples/Repo2Book_PocketFlow_教材原型/examples/09-flow-routing.py)作为教学输入，未冒充上游示例。未执行上游项目或书中的程序。每份样书附上游 MIT 许可，仓库中的[原型](../examples/Repo2Book_PocketFlow_教材原型/README.md)保持原状。

## 按预先约定的问题核查

对照[固定源码副本](../tests/fixtures/pocketflow/pocketflow/__init__.py)及[案例](../tests/fixtures/pocketflow/09-flow-routing.py)逐段复核，以下是静态推演。

| 问题 | 证据 | 核对结论 |
| --- | --- | --- |
| 节点计算值如何变成一个动作？ | 核心 L9–16，案例 L4–10 | 调用顺序为 prep、_exec、post，节点交出 post 的结果。案例读取 82，记录 decide，返回 pass |
| pass 如何选中通过分支？ | 核心 L6–8、L17–24、L42–45，案例 L23–29 | 条件连接将目标登记进 successors。查表选择 passed，35 分时选择 failed |
| 什么使流程结束？ | 核心 L46–49，案例 L13–20、L30–32 | 终点写入标签，返回 default 并覆盖先前动作。找不到下一节点时循环退出，留下最后的 default |
| 为什么公开 run 也得到 default？ | 核心 L14–16、L39、L50–51 | 继承的 run 调用实际对象的 _run，Flow 把调度结果传给默认 post，后者原样交回。覆写 post 可以改变公开结果 |
| 空动作、缺边和自环有哪些区别？ | 核心 L42–49 | 假值只在查表时替换为 default。非空后继表发生未命中时警告。持续自环没有内建步数上限。书中的上限是改造练习 |
| 批处理会重复写回吗？ | 核心 L13、L26–37 | BatchNode 逐项复用父类计算，正常完成后统一执行一次 post。未处理的中途异常会阻止收尾 |
| 混合工程怎样连接两端？ | [TypeScript L1–5](../tests/fixtures/mixed/client/score.ts) · [Go L4–10](../tests/fixtures/mixed/server/main.go) | 客户端拼接 /grade 和 score，后端按整数转换并以 60 为通过边界。小数会触发错误分支 |

## 自动化与安装验证

- 37 项测试通过。对应文件为[工作流](../tests/test_workflow.py)、[输入与证据](../tests/test_source.py)、[模型与接口](../tests/test_model.py)。Ruff 检查通过。上游样本保持原始行号，不参与格式化。
- Plan 等待确认时没有正文。把依赖放到后章会指出冲突并保留规划。移除一个必要引用、删除图示或篡改正文后，离线复核失败并给出文件或缺口。
- Quick → 局部 Flow Deep → 全书 Standard 时将调用预算限制为 3，旧版仍可读。重跑后复用 Flow 和节点内容，完成批处理。重复深化不会再调用模型。最终升级为 Deep 仍保留 Flow。
- 回环 HTTP 接口收到 9 次请求，核对了角色上下文、路由、请求头、JSON 模式、用量累计以及两种语言的片段。测试返回的 token 数仅用于检查累计逻辑。
- 直接访问 GitHub 验证了默认分支解析、固定提交下载及源码范围。对照原始归档检查核心文件，SHA-256 为 `644d4b1547b4f1eab6339689e4f1d7331e52fc941694022ffa181362d24bb300`。
- 从独立虚拟环境安装 wheel，在仓库外用固定应答生成 Standard 书并通过 `verify`。无头 Chrome 在 1350 和 390 像素宽度下打开 Deep 导读、全部章节与索引，检查页面宽度、图示加载、跳转和控制台错误。

## 复核入口

已安装开发依赖的环境可运行下列命令。默认预览使用本地核心文件、许可和成绩单示例，快照 ID 是本地内容摘要。若要复现本目录的上游版本标识，给预览命令追加 `--archive` 及该固定提交的 GitHub tar.gz 路径。预览命令拒绝覆盖已有目录。

```bash
python -m pytest -q
python -m tests.preview preview-output
```

真实接口检查需先按[配置说明](../README.md#安装与首次生成)设置模型，会向相应接口传输材料，并可能产生服务费用。下面两条命令分别使用最小混合工程与含固定成绩单的本地样本。

```bash
repo2book generate tests/fixtures/mixed -o real-mixed.r2b
repo2book generate tests/fixtures/pocketflow --depth deep -o real-pocket.r2b
```

针对真实模型，仍需对照上表逐条复查，特别关注中间动作与公开返回值、条件推断、实际阅读范围和实验判据。程序的完成状态表示约定的结构检查与审稿流程通过，不能保证模型给出的每个解释都正确。

<a id="web"></a>

## 1.1.0 · Web 工作台验收记录

2026-12-24 · [使用说明](../README.md#启动-web-工作台) · [实施决策](decisions/README.md#d-033) · [自动化测试](../tests/test_web.py)

在 macOS 和 Python 3.14.2 上执行。仓库原有测试与新增工作台测试共 44 项通过。使用本机回环测试接口和预编应答验证流程，未使用付费模型。真实模型的教学质量和真实移动设备仍未验证。

| 检查 | 结果 |
| --- | --- |
| 安装 | 从源代码分发包构建 wheel，安装到临时目录后使用其中的工作台资源与三档样书 |
| 页面 | Chrome 检查 320 至 1440 像素宽的布局，查看[桌面截图](workbench.png)。样书、Markdown、章节、图示、源码索引及质量报告可访问 |
| 浏览器操作 | 从「本地目录」选择 PocketFlow 夹具，测试连接，规划，移章触发冲突，再修正、改标题、保存、确认、暂停、继续、阅读、下载 ZIP、深化专题、升级全书、离线校验和归档 |
| 持久化 | 测试预算耗尽后保留通过的章节、升级中断后保留完整旧书、重建书架后继续，以及拒绝过期草稿 |
| 访问范围 | 测试跨来源请求、错误主机、非阅读资源、路径越界和密钥切换。模拟 GitHub 首次下载失败与重试，检查固定提交 |
| 公开仓库 | 另用安装包实际下载上文 PocketFlow 固定提交，收录 464 个文本文件。工作台后端使用预编应答完成 Standard 三章和引用校验 |

复查时从项目根目录运行以下命令。HTTP 测试需要允许监听本机回环端口。

```bash
python -m pip install -e '.[dev]'
python -m pytest -q
ruff check repo2book tests
python -m build
repo2book web
```

可在浏览器先阅读三个示例，随后用自己的模型选择 `tests/fixtures/pocketflow`，开启「先编辑大纲」。核对保存后重载的标题、书中引用与源码是否一致，解压 ZIP 后离线打开 `site/index.html`。教材只声明静态分析结果，未运行输入项目。

### GitHub 限流修复复测

2026-12-24 15:41 · [D-034](decisions/README.md#d-034) · 新增 6 项回归用例后共 50 项通过。实际复现匿名 API 解析 HEAD 时剩余配额为零，改用公开归档头固定提交，并按该提交下载归档。原任务收录 165 个文本文件，断网条件下可用同一缓存复核，未调用模型。另覆盖 429、带斜杠的 ref、归档头损坏、无效或不完整的提交号和普通权限拒绝。
