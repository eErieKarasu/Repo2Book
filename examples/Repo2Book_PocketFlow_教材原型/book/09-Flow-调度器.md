# 第 09 章：Flow._orch——约 100 行框架里的核心调度器

> 状态：示例章节（较完整）；版本：`f74d023f93607b8c3268133339a5e532a949898c`；主要证据：[`Flow` 源码第 39–51 行](https://github.com/The-Pocket/PocketFlow/blob/f74d023f93607b8c3268133339a5e532a949898c/pocketflow/__init__.py#L39-L51)。

**学习目标**：从实际输入预测一条 Flow 的执行顺序、共享状态变化、最终返回值；能够解释 `copy.copy`、`get_next_node` 和 `params` 的作用；认识无限循环及状态泄漏风险。

## 9.1 为什么说 Flow 才是调度引擎

`Node` 只知道如何执行自己，`Flow` 则负责选择下一个节点。与基于列表顺序执行的 Pipeline 不同，PocketFlow 通过当前节点 `post()` 返回的 Action，从 `successors` 字典选择后继。因此同一张图能够描述顺序执行、条件分支和循环。详见 [官方 Flow 文档](https://the-pocket.github.io/PocketFlow/core_abstraction/flow.html)。

## 9.2 执行主循环：拆解成六步

以下为**源码行为的教学性改写**，不是上游原文复制：

1. 从 `start_node` 创建一个浅拷贝，作为本轮执行起点。
2. 准备参数字典：传入的 `params` 若为真值就优先使用，否则以 Flow 自身参数展开创建字典。
3. 只要当前节点存在，就给它设置参数。
4. 调用 `curr._run(shared)`，获得本次 `post` 的 Action。
5. 通过 `curr.successors` 查找 Action 对应的后继，再浅拷贝下一个节点。
6. 直到找不到后继，返回最后一个 Action。

```mermaid
flowchart TD
    A[Flow.run shared] --> B[Flow._run]
    B --> C[Flow._orch]
    C --> D[复制 start_node]
    D --> E{curr 是否存在}
    E -->|是| F[设置 params]
    F --> G[当前 Node._run shared]
    G --> H[取得 Action]
    H --> I[get_next_node]
    I --> J[复制后继]
    J --> E
    E -->|否| K[返回 last_action]
```

**重要差异**：这是单线程顺序调度循环，不是线程池、分布式调度器，也不会自动追踪调用历史。框架本身没有在 `_orch` 中设置最大步数限制。

## 9.3 用一条可复现的分支流程追踪运行轨迹

```python
from pocketflow import Node, Flow

class Decide(Node):
    def prep(self, shared):
        return shared["score"]

    def post(self, shared, prep_res, exec_res):
        shared["trace"].append("decide")
        return "pass" if prep_res >= 60 else "fail"

class Finish(Node):
    def __init__(self, label):
        super().__init__()
        self.label = label

    def post(self, shared, prep_res, exec_res):
        shared["trace"].append(self.label)
        return "default"

decide = Decide()
passed, failed = Finish("passed"), Finish("failed")
decide - "pass" >> passed
decide - "fail" >> failed

flow = Flow(start=decide)
shared = {"score": 82, "trace": []}
result = flow.run(shared)
assert shared["trace"] == ["decide", "passed"]
assert result == "default"
```

这里有两个容易误判的点。

- `Decide.post()` 返回 `pass`，是**中间节点**的路由 Action，并不必然是整条 Flow 的返回值。
- `Flow` 默认 `post()` 会原样返回 `_orch` 得到的**最后一个 Action**；因此上述运行返回的是 `Finish.post()` 的 `default`，而非 `pass`。

## 9.4 三个隐藏边界

**边界一：Action 未命中**。如果节点有 `successors`，但当前 Action 没有匹配，`get_next_node()` 会发出警告并结束。没有配置后继时则自然结束。见 [`Flow.get_next_node`](https://github.com/The-Pocket/PocketFlow/blob/f74d023f93607b8c3268133339a5e532a949898c/pocketflow/__init__.py#L42-L45)。

**边界二：Action 的真值语义**。当前源码使用 `action or 'default'`，这意味着 `None` 和空字符串等假值会走 `default`。如果业务确实要把空字符串用作独立 Action，这一实现无法按预期区分。

**边界三：`copy.copy` 是浅拷贝**。每次得到的是节点对象的浅拷贝；`successors` 等内部可变对象并不会自动深拷贝。因为共享状态还显式传入每一个节点，不能据此推断多个任务天然隔离，也不应该将它视为并发安全保证。

## 9.5 设计取舍：为什么不直接写 for 循环

采用 Action 图后，节点可以根据运行结果选择后继，而不是事先固定列表顺序；循环可以自然地表示“继续搜索直到可以回答”这样的 Agent 行为。但它也把终止责任交给用户逻辑：若 Action 永远将节点路由回自身，Flow 可以无限运行。

在生产环境的增强版本中，可以增加 `max_steps`、trace hook 和取消信号。但它们是建议扩展，而不是本版本 `_orch` 已经内置的功能。

## 9.6 练习

1. 将 `score` 改为 35，预测 `trace` 和 `flow.run` 返回值。
2. 为 `Decide` 加一个 `retry` 自环，并在 `shared` 中维护次数，保证最多循环 3 次。
3. 设计一个测试：当 Action 不存在时，确保 Flow 不执行任何未链接的节点；检查应记录的警告。

**参考答案 1**：`['decide', 'failed']`，返回 `default`。

**参考答案 2 的关键点**：计数保存在 `shared` 或合适的外部存储中；超过阈值时返回可终止的 Action，并确保不存在无限自环。详见下一章的循环分析。
