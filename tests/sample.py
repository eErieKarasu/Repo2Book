"""Curated answers for offline regression; never loaded by the product."""

import json
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"
COMMIT = "f74d023f93607b8c3268133339a5e532a949898c"
PUBLIC = "https://github.com/The-Pocket/PocketFlow"
CORE = "pocketflow/__init__.py"
CASE = "09-flow-routing.py"


def qa(q, a):
    return {"question": q, "answer": a}


def point(title, body, *refs, conditional=False):
    return {
        "title": title,
        "kind": "条件推断" if conditional else "源码事实",
        "explanation": body,
        "refs": list(refs),
    }


def step(task, hint, snippet, expected):
    return {"task": task, "hint": hint, "snippet": snippet, "expected": expected}


TOPICS = [
    (
        "node",
        "节点协议",
        "core",
        "一次执行要经过它，调度器依赖它的返回值。",
        [],
        "计算得到 14，调用者为什么拿到 done？",
        "分清计算值、共享状态和下一步的信号。",
    ),
    (
        "flow",
        "分支调度",
        "core",
        "它把单次执行连接成能走不同分支的流程。",
        ["node"],
        "分数是 82，为什么最后返回 default？",
        "画出两轮调度，沿公开入口核对结果。",
    ),
    (
        "batch",
        "批处理",
        "important",
        "沿用同一协议，把单次计算扩展到一组输入。",
        ["node"],
        "三条数据会触发几次写回？",
        "辨认批处理的重复边界，预测中途失败的后果。",
    ),
]
SPANS = {
    "node": [("单节点的准备、执行和返回", 9, 16), ("重试循环包住 exec", 26, 34)],
    "flow": [
        ("沿用公开 run，节点返回 post", 12, 16),
        ("注册转移", 6, 8),
        ("运算符设置条件边", 17, 24),
        ("查找后继", 39, 45),
        ("保存最后一个动作，默认 post 将其交给调用方", 46, 51),
    ],
    "batch": [
        ("批量计算发生在 _exec", 36, 37),
        ("单项重试", 26, 34),
        ("外层只做一次准备和写回", 9, 16),
    ],
}


def lesson(key, depth, local):
    full = depth != "quick"
    if key == "node":
        points = [
            point(
                "一次调用里有三个结果",
                "从 run 进入 _run。prep 的返回值 p 交给 _exec，计算结果 e 和 p 一起传进 post。调用者收到 post 的返回值。即使 exec 得到了正确的数字，若沿用空的 post，调用者仍只会拿到 None。",
                "E1",
            )
        ]
        if full:
            points.append(
                point(
                    "失败时，哪部分会再做一次",
                    "Node 把重试循环放在 _exec 内部。max_retries 为 1 时只有一次尝试。最后一次仍抛出 Exception 才交给 exec_fallback，默认会重新抛出。prep 和 post 均在这个循环外面。",
                    "E1",
                    "E2",
                )
            )
        return {
            "intuition": "把一次任务想成去窗口办事。先取材料，再计算，最后把结果存进档案并告诉下一位该做什么。档案里写的数字和交给下一位的口信可以完全不同。",
            "foundation": "函数可以修改传入的字典，同时通过 return 交回另一个值。试着分别记下这两条信息。",
            "points": points,
            "language": "python",
            "example": """from pocketflow import Node

class Double(Node):
    def prep(self, shared):
        return shared["n"]
    def exec(self, n):
        return n * 2
    def post(self, shared, n, result):
        shared["answer"] = result
        return "done"

state = {"n": 7}
signal = Double().run(state)
print(state["answer"], signal)""",
            "prediction": "输入 7，prep 取出 7，exec 计算出 14。post 写入 answer 后返回 done。预期打印 14 done。",
            "quiz": qa(
                "删掉 post 的 return，字典里的值还在吗？",
                "还在。写回已经发生，signal 则变成 None。",
            ),
            "interview": qa(
                "如果 prep 读不到 n，增加重试次数有用吗？", "没有。异常出现在调用 _exec 之前。"
            )
            if full
            else None,
            "exploration": qa(
                "如何定位失败恢复的入口？",
                "从 Node._exec 追到 exec_fallback。令第一次 exec 失败、第二次成功，分别记录 prep 和 exec 的次数，预期为 1 和 2。",
            )
            if full
            else None,
            "steps": [
                step(
                    "串起准备和计算",
                    "让计算只接收准备好的值。",
                    "p = self.prep(shared)\ne = self.exec(p)",
                    "传入 n=7 时，p 是 7，e 是 14。",
                ),
                step(
                    "把写回与返回分开",
                    "让 post 决定调用者能看见什么。",
                    "return self.post(shared, p, e)",
                    "同时断言 answer 等于 14、调用结果等于 done。精简版还没有重试。",
                ),
            ]
            if depth == "deep"
            else [],
            "improvement": qa(
                "怎样为临时失败增加有界重试？",
                "仅在计算外层增加最多两次的循环。用总失败和先失败后成功作对照，两者都应只准备一次，前者不写回，后者写回一次。",
            )
            if depth == "deep"
            else None,
            "further": "观察带副作用的 exec。若第一次写入成功、返回前却失败，第二次执行怎样避免重复写入？",
            "summary": "沿着 p、e、post 的返回值分别追踪，就能解释一次任务怎样把数据留给后续步骤。",
        }
    if key == "flow":
        points = [
            point(
                "先画边，再走边",
                "减号把节点和动作名交给条件转移对象，右移运算符再调用 next，把动作名和目标节点写进 successors。运行时，get_next_node 用当前动作查这张表。",
                "E2",
                "E3",
                "E4",
            ),
            point(
                "把最后一轮的动作交回调用者",
                "第一轮的 pass 选择 passed。第二轮 Finish 返回 default，覆盖 last_action。终点没有后继，_orch 交出最后的 default。公开 run 调用 Flow._run，后者把这个结果交给默认 Flow.post 原样返回。子类若覆写 post，公开结果就可能不同。",
                "E1",
                "E4",
                "E5",
                *(["E6"] if local else []),
                conditional=True,
            ),
        ]
        if full:
            points.insert(
                1,
                point(
                    "谁保留数据，谁推动流程",
                    "Flow 从起点的浅拷贝开始。每轮把同一个参数字典交给当前节点，调用节点的 _run，再浅拷贝选出的后继。各轮都收到同一个 shared，因此第二轮可以继续向 trace 追加内容。浅拷贝不会自动复制所有嵌套对象。",
                    "E1",
                    "E5",
                ),
            )
            points.append(
                point(
                    "路由的默认值与返回的原值",
                    "查表时使用 action or 'default'。若末节点返回空字符串且没有后继，查表使用 default，last_action 里却仍然是空字符串。此时默认 Flow.post 会交回空字符串。有后继表但键未命中时会发出警告。",
                    "E4",
                    "E5",
                    conditional=True,
                )
            )
        return {
            "intuition": "先用手指沿着路径走一遍。审批通过时，你要去办结窗口。到达窗口后，还得听窗口报出的最后一个结果。把这两次口信分开记，就不会把分支名称误当成整个流程的结果。",
            "foundation": "字典的 get 在找不到键时默认返回 None。循环变量换成 None 后，下一轮的条件为假。",
            "points": points,
            "language": "python",
            "example": (FIXTURES / "pocketflow" / CASE).read_text(encoding="utf-8"),
            "prediction": "82 ≥ 60，第一次写入 decide，沿 pass 到达 passed。终点写入 passed 后返回 default。预期 trace 为 ['decide', 'passed']，flow.run(shared) 为 'default'。",
            "quiz": qa(
                "把分数改成 35，路径和结果如何变化？",
                "走 fail，路径变成 ['decide', 'failed']。两个终点都返回 default，公开结果保持不变。同步修改路径断言。",
            ),
            "interview": qa(
                "若删除 pass 这条边却保留 fail，82 会怎样？",
                "有后继表却没有 pass 键，查找会警告并结束。最后一次动作仍为 pass，默认 Flow 会返回它。",
            )
            if full
            else None,
            "exploration": qa(
                "怎样验证节点副本和共享状态能否隔离？",
                "从 _orch 的 copy.copy 进入。给模板节点加列表，在 post 中分别修改列表、实例标量和 shared。对照模板和副本，检查列表与共享字典能否观察到写入。",
            )
            if full
            else None,
            "steps": [
                step(
                    "只实现单步路由",
                    "先接收一个已经返回的动作。区分查表用的键与实际动作。",
                    "key = action or 'default'\nnext_node = current.successors.get(key)",
                    "pass 找到 passed。不存在的键得到 None。此处暂未实现原版的警告。",
                ),
                step(
                    "写出调度循环",
                    "从起点开始，记住最后一次动作。循环体里要更新当前节点。",
                    "last = None\nwhile current:\n    last = current._run(shared)\n    current = choose(current, last)\nreturn last",
                    "输入 82 和 35，走两条不同的路径，均在两步后返回 default。空起点返回 None。精简版略去了参数注入和浅拷贝。",
                ),
                step(
                    "恢复公开返回约定",
                    "把调度结果交给可覆写的收尾函数。",
                    "prepared = self.prep(shared)\nlast = self.dispatch(shared)\nreturn self.post(shared, prepared, last)",
                    "用默认 post 时返回 default，换成返回 trace 的实现后应得到路径。",
                ),
            ]
            if depth == "deep"
            else [],
            "improvement": qa(
                "怎样让自环有上限，同时允许恰好两步的流程正常结束？",
                "在每次执行节点前检查已执行次数，达到上限且仍有节点才抛出超限异常。执行成功后计数加一。设上限为 2，对照正常两步、一直自环和空起点，分别预期正常返回、恰好运行两次后报错、一次也不运行。不要直接运行无保护的自环。",
            )
            if depth == "deep"
            else None,
            "further": "沿 BatchFlow._run 找出传给 post 的第三个参数，检查能否直接套用单次 Flow 的返回规则。",
            "summary": "节点的动作决定下一站。循环只保留最后一次动作，默认收尾逻辑再把它交回给公开调用者。",
        }
    return {
        "intuition": "一张清单只领一次，逐项加工，最后一次性交回整张结果。哪一步重复执行，决定了重试会重做多少工作。",
        "foundation": "列表推导式按输入次序求值。每一项产生的值依次进入新列表。",
        "points": [
            point(
                "替换一个环节就能处理一批输入",
                "BatchNode 覆写 _exec，逐项调用父类的 _exec，外层仍只调用一次 prep 和一次 post。输入为空时，推导式得到空列表。",
                "E1",
                "E3",
            ),
            point(
                "失败的影响范围",
                "若第二项用尽尝试且默认回退重新抛错，列表无法构造完成，第三项不会开始，外层 post 也不会运行。第一项若有副作用，代码没有提供回滚。",
                "E1",
                "E2",
                "E3",
                conditional=True,
            ),
        ],
        "language": "python",
        "example": """from pocketflow import BatchNode

class Squares(BatchNode):
    def prep(self, s): return s["xs"]
    def exec(self, x): return x * x
    def post(self, s, xs, ys):
        s["writes"] += 1
        return ys

s = {"xs": [2, 3, 4], "writes": 0}
print(Squares().run(s), s["writes"])""",
        "prediction": "三个输入顺序得到 4、9、16。写回只做一次，预期打印 [4, 9, 16] 1。",
        "quiz": qa(
            "输入空列表时，writes 是多少？",
            "仍然是 1。计算不产生元素，结果列表为空，收尾照常进行。",
        ),
        "interview": qa(
            "第二项临时失败，第一项会重做吗？",
            "单项重试留在父类的 _exec 内部，第一项不会因这次重试重新计算。",
        )
        if full
        else None,
        "exploration": qa(
            "怎样比较两种异步批处理？",
            "在同一入口文件里查找 AsyncBatchNode 与 AsyncParallelBatchNode，记录每项开始和完成的时刻，用慢任务排在前面的输入对照重叠情况。",
        )
        if full
        else None,
        "steps": [
            step(
                "保留外层协议",
                "单独准备一个项目列表。",
                "items = self.prep(shared) or []",
                "空输入应得到空列表。",
            ),
            step(
                "逐项复用单次执行",
                "将父类的尝试策略封装为 run_one。",
                "results = [run_one(x) for x in items]",
                "用 2、3、4 检查结果次序，再统一传给 post。",
            ),
        ]
        if depth == "deep"
        else [],
        "improvement": qa(
            "怎样保留失败项的位置？",
            "为每项保存成功值或错误标记。让第二项总是抛错，对照原版的中止和改造版三个位置都可见的输出。",
        )
        if depth == "deep"
        else None,
        "further": "进一步比较批量节点和批量工作流，画出各自重复的调用边界。",
        "summary": "看清重复的是 _exec 里的单项计算，就能预测尝试次数、最终列表以及写回次数。",
    }


class Curated:
    name = "offline-fixture/curated-pocketflow"

    def __init__(self, local=True):
        self.calls = []
        self.local = local

    def __call__(self, messages):
        assert len(messages) == 2
        data = json.loads(messages[1]["content"])
        self.calls.append(data["task"])
        return json.dumps(self.reply(data), ensure_ascii=False), {}

    def reply(self, data):
        task = data["task"]
        if task in ("overview", "research") and not data["tool_results"]:
            queries = [{"op": "read", "path": CORE, "start": 1, "end": 57}]
            if self.local:
                queries.append({"op": "read", "path": CASE, "start": 1, "end": 33})
            return {"queries": queries}
        if task == "overview":
            return {
                "overview": "用一份成绩单读懂 PocketFlow。跟着 82 分从判断节点走到终点，观察数据存在哪里、动作怎样选择分支、调用者最后拿到什么。再把一个输入换成一组输入，找出真正重复的那一段。",
                "route": ["输入分数 82", "判断节点", "沿 pass 转移", "写入路径", "返回 default"],
                "topics": [
                    {"id": k, "name": n, "tier": t, "reason": r, "requires": d, "entry": CORE}
                    for k, n, t, r, d, _, _ in TOPICS
                ],
                "gaps": [
                    "这是一份验收样本。教学与审稿应答为预先编写，检索、证据定位、校验和导出由程序实际完成。",
                    "本次只研究同步节点、分支调度与批处理，未审查异步实现及全部示例。",
                ],
            }
        if task == "plan":
            chapters = [
                {
                    "title": q,
                    "goal": g,
                    "topics": [{"id": k, "depth": data["depth"], "question": q}],
                }
                for k, _, _, _, _, q, g in TOPICS
            ]
            if data["depth"] == "quick":
                a, b, c = chapters
                chapters = [
                    {
                        "title": "从一份成绩单看节点与流程",
                        "goal": "区分数据、分支名称和最终结果。",
                        "topics": a["topics"] + b["topics"],
                    },
                    c,
                ]
            return {"chapters": chapters}
        if task == "research":
            k = data["context"]["target"]["id"]
            facts = [
                {"claim": q, "spans": [{"path": CORE, "start": a, "end": b}]}
                for q, a, b in SPANS[k]
            ]
            if self.local and k == "flow":
                facts.append(
                    {
                        "claim": "教学用例的分数、后继和断言",
                        "spans": [{"path": CASE, "start": 4, "end": 32}],
                    }
                )
            return {"findings": facts}
        if task == "write":
            return lesson(data["target"]["id"], data["target"]["depth"], self.local)
        if task == "review":
            return {
                "passed": True,
                "checked_refs": sorted({r for p in data["draft"]["points"] for r in p["refs"]}),
                "issues": [],
            }
        raise AssertionError(task)
