# 第 04 章：BaseNode——三个阶段如何构成执行协议

> 状态：示例章节（较完整）；源码版本：`f74d023f93607b8c3268133339a5e532a949898c`。这一章讲核心机制，不是整本教材已完成的声明。

**学习目标**：能够解释 `prep → exec → post` 的输入输出；区分数据处理结果与控制流 Action；解释单节点 `run()` 与流程级运行之间的差别。

**前置知识**：Python 类和方法覆写、字典可变性、函数返回值。

## 4.1 直觉模型：Node 不是普通函数

PocketFlow 把一个工作单元拆成三个相互衔接的阶段。

1. `prep(shared)`：根据共享状态准备本次执行所需数据，返回 `prep_res`。
2. `exec(prep_res)`：执行核心计算，返回 `exec_res`。它的接口不直接接收 `shared`。
3. `post(shared, prep_res, exec_res)`：写回结果、做清理，并返回决定后续流向的 Action。

`prep_res` 和 `exec_res` 是**数据结果**，但 `post()` 的最终返回值是**控制信号**。不能把它们混为一谈。

核心依据：[`BaseNode` 的方法定义和 `_run()`](https://github.com/The-Pocket/PocketFlow/blob/f74d023f93607b8c3268133339a5e532a949898c/pocketflow/__init__.py#L3-L16)。官方的节点说明也把三阶段作为框架最小抽象。 

## 4.2 阅读源码时要关注的不是语法，而是调用顺序

真正决定 Node 生命周期的是 `BaseNode._run()`，它先执行 `prep`，将结果交给 `_exec`，再把两个中间结果交给 `post`。

调用结构：

```mermaid
flowchart TD
    S[shared] --> P[prep]
    P -->|prep_res| E[_exec → exec]
    E -->|exec_res| O[post]
    S --> O
    O -->|Action| F[Flow 的路由判断]
```

`_exec` 是可以被子类覆写的扩展点。`BaseNode` 的默认版本直接委托给 `exec`；`Node` 则在这一层增加异常捕获和重试，所以不需要改变 `prep` 或 `post` 协议。对应 [`BaseNode._exec` 与 `Node._exec`](https://github.com/The-Pocket/PocketFlow/blob/f74d023f93607b8c3268133339a5e532a949898c/pocketflow/__init__.py#L12-L34)。

## 4.3 独立编写一个节点（不依赖 LLM）

下面是教学代码，不是直接复制仓库已有业务实现；可以在安装 PocketFlow 后运行。

```python
from pocketflow import Node

class Double(Node):
    def prep(self, shared):
        return shared["number"]

    def exec(self, value):
        return value * 2

    def post(self, shared, prep_res, exec_res):
        shared["result"] = exec_res
        return "done"

shared = {"number": 7}
node = Double()
assert node.run(shared) == "done"
assert shared["result"] == 14
```

分阶段追踪：

| 阶段 | 输入 | 返回 / 写入 |
|---|---|---|
| `prep` | `shared = {'number': 7}` | `7` |
| `exec` | `7` | `14` |
| `post` | `shared, 7, 14` | 写入 `shared['result'] = 14`，返回 `done` |
| `run` | `shared` | 返回 `done` |

特别注意：`run()` 只会运行当前节点，即使此前调用 `node >> other` 连接了后继，也**不会自动执行后继**。运行整条链应使用 `Flow(start=node).run(shared)`。见 [`BaseNode.run`](https://github.com/The-Pocket/PocketFlow/blob/f74d023f93607b8c3268133339a5e532a949898c/pocketflow/__init__.py#L14-L16) 和 [官方 Flow 文档](https://the-pocket.github.io/PocketFlow/core_abstraction/flow.html)。

## 4.4 为什么要把三个阶段拆开

三阶段设计把读写共享状态的时机与核心计算隔离开，降低了重试带来的重复副作用风险。不过这更多是接口约定，而非强制安全隔离：开发者依然可以在自己的 `exec()` 中访问外部全局变量，或执行有副作用的网络请求。

当第 05 章引入重试后，我们会看到：只有 `_exec` 被重复调用，`prep` 和 `post` 不会随着每次重试自动重新执行。因此，一个会修改外部业务状态的 `exec()` 需要额外的幂等性保证。

## 4.5 容易忽略的事实

- `BaseNode.prep/exec/post` 默认方法只是空实现，不会自动报“未实现”错误；需要由业务子类正确覆写。
- `post()` 不返回值时，Python 的返回值是 `None`；在 `Flow.get_next_node()` 中它会通过 `action or 'default'` 被映射到默认分支。
- `shared` 是调用方传入的对象，不是框架自动创建的数据库或持久化层。多个节点通常共享同一个字典引用。
- 在仅运行一个节点的语境下，`run()` 的返回值不是 `exec_res`，而是 `post()` 返回的 Action。

## 4.6 练习与参考答案

**练习 A**：把 `Double.post()` 的最后一行改成不写 `return`，调用 `node.run(shared)` 返回什么？

**答案**：返回 `None`。如果将节点放入 `Flow` 中并存在默认后继，则路由器按默认 Action 寻找后继。

**练习 B**：为 `Double` 增加一个统计 `exec()` 调用次数的计数器；如果 `prep()` 抛异常，会进入 Node 的重试逻辑吗？

**答案**：不会。`Node._exec()` 只包围 `exec()` 调用，`prep()` 在 `_exec()` 之前执行。

**本章检查点**：无需查看源码，能够画出三阶段协议，并正确区分 `exec_res` 与 `post` Action，即达到本章最低掌握标准。
