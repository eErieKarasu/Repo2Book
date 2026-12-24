"""Role-specific contexts. Only research can interact with the snapshot."""

from .model import Stop
from .schema import Findings, Lesson, Panorama, Plan, Query, Review, parse
from .storage import Problem, digest, read, write

TEACH = (
    "读者能读变量、函数、控制流。以真实问题引出机制，先全景再细节。"
    "quick 用最小例子讲清协作，standard 逐步跟踪输入、关键代码、状态、公开返回值和取舍，"
    "deep 加入边界、异常、逐步重建、改造和对照验证。"
)
RESEARCH = (
    '沿真实入口、测试和调用链研究。若需工具，只返回 {"queries":[...]}，一次 1 至 5 个。'
    '工具样例 {"op":"list","path":""} 列目录，{"op":"find","query":"*.go"} 找路径，'
    '{"op":"search","query":"run","path":""} 搜字面文本，前三者可加 offset 翻页。'
    '{"op":"read","path":"相对文件名","start":1,"end":40} 读行，闭区间，最多 80 行。'
    "检索结果只提供线索，必须回读上下文。回答有据或达到停止条件后直接按 output_schema 给出最终结果，不包裹。"
    "读取结果左侧是原文件行号。未确认的非关键细节写入 gaps。关键问题缺证时只返回 "
    '{"blocked":"缺少的具体证据"}。final_only 为 true 时必须立刻结束，不再发起工具请求。'
)
OVERVIEW = (
    "找出用途、一条代表性执行路径和知识地图。route 给出 2 至 8 个短标签，依次说明一个输入怎样被处理。"
    "按主路径的必要性将机制分为 core、important、support、peripheral，reason 说明原因，entry 是确切文件路径，"
    "每个 core 入口都要先 read。优先提炼少量有教学意义的概念，合并循环依赖，id 取稳定英文短名。"
)
INQUIRY = (
    "逐项回答 question。查清公开入口如何接收和返回结果、内部变换和适用条件。"
    "只为实际从 read 得到的行或已给出的证据填写 spans，范围宜短且连续，可多处并证，总共不超过 18 个片段。"
    "同一条路径上的中间值与公开返回值要分开，注意默认实现、可覆写环节、异常和反例。"
)
PLANNER = (
    "根据知识地图设计有主线的教材。只用 required_ids，每项恰好一次。"
    "先讲前提，再讲使用它的机制，互相依赖的知识放在同一章。每章标题是具体问题，goal 给出可检验的学习目标。"
    "quick 合并相邻概念，standard 拆解关键机制，deep 按重建任务分章。外围内容尽量合并为导航。"
    "升级时保留未受影响的 question 和术语。仅输出 output_schema 定义的对象。"
)
WRITE = (
    "编写本章指定知识点的完整教学小节，回应 question。不要重复前置章节，foundation 只补眼前所需，"
    "严格沿用地图术语，不写硬编码章号。所有文本用纯文本，可用反引号标记标识符。代码字段只写代码。"
    "逐条把关键结论放入 points，每条 refs 使用 evidence 中对应的一个或多个 E 编号，覆盖所有必要的证据链。"
    "源码事实写可定位的实现，条件推断写清前提。教学示例自包含，给具体输入，prediction 逐步推演预期输出及原因。"
    "quiz 必须有参考答案，further 是可选扩展方向。standard 和 deep 至少两条 points，"
    "interview 给面试追问与答案，exploration 指向未展开模块的独立实验与判断方法。"
    "deep 的 steps 至少两步，每步给任务、提示、部分关键代码与预期行为，improvement 提出改造并给对照实验与判据。"
    '仅输出 output_schema 定义的对象。若缺少必要事实可仅返回 {"questions":["具体补查问题"]}。'
)
AUDIT = (
    "你是独立技术审稿人。逐项对照原始代码和目标，检查解释是否得到完整支持、例子能否推导出预期结果、"
    "是否遗漏入口、分支、返回链、默认行为与覆写边界，是否冒充实测或臆测动机。"
    "逐项核对全书术语表、前提、教学深度、练习答案及本章与全景的一致性。checked_refs 仅列正文实际使用并核对的 E 编号。"
    "任一错误或缺证都要 passed=false。文字修订写入 issues，必须另查源码的具体问题写入 questions。"
    "仅输出 output_schema 定义的审查对象。"
)


def collect(snap, found, reads):
    """A fact may rely on several spans, all previously read, never search hits."""
    evidence = {}
    claims = []
    for finding in found.findings:
        ids = []
        for span in finding.spans:
            if not any(
                x["path"] == span.path and x["start"] <= span.start <= span.end <= x["end"]
                for x in reads
            ):
                raise Problem(f"必须先 read 再引用：{span.path} L{span.start}–{span.end}")
            ev = snap.evidence(span.path, span.start, span.end)
            label = next((k for k, v in evidence.items() if v == ev), f"E{len(evidence) + 1}")
            evidence[label] = ev
            ids.append(label)
        claims.append({"claim": finding.claim, "refs": ids})
    if len(evidence) > 18 or sum(len(e["text"]) for e in evidence.values()) > 28000:
        raise Problem("请缩短引用，证据最多 18 段、28000 字符。")
    return {"claims": claims, "evidence": evidence, "gaps": found.gaps}


def numbered(result):
    """Show the model exact coordinates without modifying the stored evidence."""
    lines = result["text"].split("\n")
    return {
        **result,
        "text": "\n".join(f"{i} | {line}" for i, line in enumerate(lines, result["start"])),
    }


def research(rt, snap, task=None, previous=None):
    global_run = task is None
    model = Panorama if global_run else Findings
    intro = snap.intro() if global_run else {}
    material = {
        "task": "overview" if global_run else "research",
        "output_schema": model.model_json_schema(),
        "context": task or intro,
        "previous": previous,
        "tool_results": [],
    }
    reads = intro.get("examples", []) + list((previous or {}).get("evidence", {}).values())
    if global_run:
        intro["examples"] = [numbered(r) for r in intro["examples"]]
    seen = set()
    idle = 0
    for turn in range(10):
        material["final_only"] = idle >= 2 or turn >= 8 or rt.remaining <= 1
        try:
            response = rt.ask("研究员", RESEARCH + (OVERVIEW if global_run else INQUIRY), material)
        except Stop:
            raise
        except Problem as exc:
            if material["final_only"] or "correction" in material:
                raise
            material["correction"] = str(exc)
            continue
        if response.get("blocked"):
            raise Problem("关键证据不足：" + str(response["blocked"])[:500])
        if "queries" not in response:
            try:
                final = parse(model, response)
                if not global_run:
                    return collect(snap, final, reads)
                final.check(snap)
                missing = {t.entry for t in final.topics if t.tier == "core"} - {
                    r["path"] for r in reads
                }
                if missing:
                    raise Problem("请先 read 核心入口：" + "、".join(sorted(missing)))
                return final
            except Problem as exc:
                if material["final_only"] or "correction" in material:
                    raise
                material["correction"] = str(exc)
                continue
        if not rt.remaining:
            raise Stop("模型调用预算已用完，尚未完成研究。可用 resume 继续。")
        if material["final_only"]:
            raise Problem("探索已停止，未返回有效结论。请检查证据范围或模型预算。")
        queries = response["queries"]
        if not isinstance(queries, list) or not 1 <= len(queries) <= 5:
            raise Problem("每轮应有 1 至 5 个只读工具请求。")
        before = len(seen)
        for query in queries:
            try:
                request = parse(Query, query)
                result = snap.tool(**request.model_dump())
                token = digest(result)
                if token not in seen and (result.get("hits") or result.get("text")):
                    seen.add(token)
                    if request.op == "read":
                        reads.append(result)
                        result = numbered(result)
                else:
                    result = {"note": "已返回相同内容或没有命中"}
            except Problem as exc:
                result = {"error": str(exc)}
            material["tool_results"].append({"request": query, "result": result})
        idle = idle + 1 if before == len(seen) else 0
        # Bound repeated contexts. Preserve every read span for final checks.
        results = material["tool_results"]
        while len(results) > 1 and sum(len(str(x)) for x in results) > 42000:
            results.pop(0)
    raise Problem("未能在探索上限内建立证据。")


def arrange(rt, panorama, depth, prior=None):
    required = list(prior.targets if prior else panorama.by_id)
    data = {
        "task": "plan",
        "depth": depth,
        "panorama": panorama.model_dump(),
        "required_ids": required,
        "previous": prior.model_dump() if prior else None,
        "output_schema": Plan.model_json_schema(),
    }
    for attempt in range(2):
        try:
            plan = parse(Plan, rt.ask("规划师", TEACH + PLANNER, data)).check(panorama, required)
            extra = plan.targets.keys() - set(required)
            if extra:
                raise Problem("升级时请保持读者选定的范围，移除：" + "、".join(sorted(extra)))
            return plan
        except Stop:
            raise
        except Problem as exc:
            if attempt:
                raise
            data["correction"] = str(exc)


def validate_unit(snap, target, unit):
    if unit["target"] != target.model_dump():
        raise Problem(f"{target.id} 的知识点目标与大纲不符。")
    sources = unit["research"]["evidence"]
    for ev in sources.values():
        snap.check(ev)
    lesson = parse(Lesson, unit["lesson"])
    lesson.check(target.depth, sources)
    parse(Review, unit["review"]).check(lesson)
    return lesson


def teach(rt, snap, folder, context, target, previous=None, *, allow_revision=True):
    """Checkpoint verified research, drafts and accepted units independently."""
    folder.mkdir(parents=True, exist_ok=True)
    staged = read(folder / "progress.json", {})
    dossier = staged.get("research")
    if dossier:
        for ev in dossier["evidence"].values():
            snap.check(ev)
    draft = staged.get("draft")
    feedback = staged.get("feedback")
    for attempt in range(staged.get("attempt", 0), 2):
        try:
            if dossier is None or staged.get("recheck"):
                dossier = research(rt, snap, {**context, "feedback": feedback}, dossier or previous)
                staged.update(research=dossier, recheck=False)
                write(folder / "progress.json", staged)
            if not draft:
                draft = rt.ask(
                    "教师",
                    TEACH + WRITE,
                    {
                        "task": "write",
                        **context,
                        "research": dossier,
                        "feedback": feedback,
                        "output_schema": Lesson.model_json_schema(),
                    },
                )
                staged["draft"] = draft
                write(folder / "progress.json", staged)
            if draft.get("questions"):
                staged["recheck"] = True
                raise Problem("写作要求补查：" + str(draft["questions"])[:1000])
            lesson = parse(Lesson, draft)
            lesson.check(target.depth, dossier["evidence"])
            review = parse(
                Review,
                rt.ask(
                    "审稿人",
                    TEACH + AUDIT,
                    {
                        "task": "review",
                        **context,
                        "draft": draft,
                        "evidence": dossier["evidence"],
                        "gaps": dossier["gaps"],
                        "output_schema": Review.model_json_schema(),
                    },
                ),
            )
            staged["recheck"] = bool(review.questions)
            review.check(lesson)
            result = {
                "target": target.model_dump(),
                "research": dossier,
                "lesson": lesson.model_dump(),
                "review": review.model_dump(),
                "revised": bool(attempt),
            }
            validate_unit(snap, target, result)
            return result
        except Stop:
            raise
        except Problem as exc:
            if attempt or not allow_revision:
                # A later explicit resume gets a fresh correction opportunity.
                write(
                    folder / "progress.json",
                    {
                        "feedback": str(exc),
                        "research": dossier,
                        "recheck": staged.get("recheck", False),
                    },
                )
                raise
            feedback = {"problem": str(exc), "draft": draft}
            staged.update(attempt=1, feedback=feedback, draft=None)
            write(folder / "progress.json", staged)
            draft = None
