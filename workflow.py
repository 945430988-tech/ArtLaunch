import json
from datetime import datetime, time, timedelta

from matching import GRANT_FILE, SINGAPORE_TIME, matching_cycles


def grants():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(GRANT_FILE.parent.glob("nac_*.json"))]


KIND_NAMES = {"individual": "个人", "collective": "非正式艺术团体", "arts_organisation": "注册机构"}


def required_documents(grant, tags):
    return grant["documents"] + [
        doc for tag, doc in grant["conditional_documents"].items() if tag in tags
    ]


def assess(grant, project):
    pp = grant["grant_id"] == "nac-pp-general"
    rows = []
    supported = grant["applicant_types"]
    kind = project.get("kind")

    def add(label, status, evidence, rule, action, source="guidelines_url", fields=()):
        rows.append(dict(label=label, status=status, evidence=evidence, rule=rule,
                         action=action, source=grant[source], fields=fields))

    def answer(label, key, expected, rule, verb):
        value = project.get(key)
        known = value in ("是", "否")
        state = ("符合" if value == expected else "不符合") if known else "信息不足"
        add(label, state, value if known else "未确认", rule,
            "无需补充此项" if state == "符合" else verb, fields=(key,))

    stage = project.get("stage")
    add("项目方向", ("符合" if stage == grant["stage"] else "不符合") if stage else "信息不足",
        stage or "未填写", grant["purpose"], "确认本次申请支持的项目阶段", "source_url", ("stage",))
    add("申请主体", ("符合" if kind in supported else "不符合") if kind else "信息不足",
        KIND_NAMES.get(kind, "未确认"), "接受：" + "、".join(KIND_NAMES[k] for k in supported),
        "按本次实际申请主体核对", fields=("kind",))
    if kind == "individual" or (not pp and kind == "collective"):
        answer("主申请人是否为公民或永久居民", "citizen", "是", "主申请人须为新加坡公民或永久居民", "核对主申请人身份")
    if pp and kind == "collective":
        answer("团体成员是否过半为公民或永久居民", "majority", "是", "新加坡公民或永久居民须超过成员半数", "确认成员构成并补填")
    if pp and kind == "arts_organisation":
        answer("机构是否已登记", "registered", "是", "须在 ACRA 或社团注册局登记", "核对登记情况")
    if not pp:
        answer("是否有创作实绩", "record", "是", "须有艺术创作实绩", "核对过往创作经历")
    if pp:
        answer("是否在新加坡公开呈现", "local", "是", "支持在新加坡的公众呈现", "核对呈现地点及形式")
    answer("是否由学校主办或属于课程", "school", "否", "学校主办或课程项目不符合条件", "核对主办方和课程关系")

    failed = [r for r in rows if r["status"] == "不符合"]
    event = project.get("event" if pp else "start")
    date_label = grant["date_label"]
    if pp and "music" in project["tags"]:
        date_label = "发行与发布会的较早日期"
        release = project.get("release")
        event = min(event, release) if event and release else None
    submit_date = project.get("submit")
    reference = submit_date or project.get("as_of") or datetime.now(SINGAPORE_TIME).date()
    submit = datetime.combine(reference, time.min, SINGAPORE_TIME)
    future = sorted((c for c in grant["cycles"] if datetime.fromisoformat(c["apply_by"]) >= submit),
                    key=lambda c: c["apply_by"])
    matches = matching_cycles(grant, submit, event) if event else []
    threshold = min((c["earliest_event_date"] for c in future), default=None)
    past_submission = bool(submit_date and project.get("as_of") and submit_date < project["as_of"])
    if past_submission:
        date_state, timing = "信息不足", "计划提交日已过去，请更新后重新审核。"
        action = "更新计划提交日期"
    elif not future:
        date_state, timing = "无可选轮次", "计划提交日之前，已公布轮次均已截止。"
        action = "关注 NAC 的新轮次"
    elif event is None:
        date_state, timing = "信息不足", f"请补充{date_label}。"
        action = timing
    elif not matches:
        date_state, timing = "不符合", f"{date_label} {event} 早于最早允许日期 {threshold}。"
        action = "核对活动安排或查看其他资助"
    else:
        date_state, timing = "符合", f"{date_label} {event} 符合 {len(matches)} 个轮次的要求。"
        action = "核对所选轮次"
    basis = f"计划提交 {submit_date}" if submit_date else f"暂按 {reference} 初筛，提交日未确定"
    add(date_label, date_state, f"{basis}；{date_label} {event or '未确认'}",
        (f"在截止日前（含当天）提交；可选轮次最早允许 {threshold} 当天开始。" if future else timing),
        action, "source_url", ("event", "release") if pp and "music" in project["tags"] else ("event" if pp else "start",))
    if not submit_date and future and not failed and date_state != "不符合":
        add("计划提交日", "信息不足", "未提供", "提交日期会影响可选轮次", "确认计划提交日期", "source_url", ("submit",))
    missing = [r["action"] for r in rows if r["status"] == "信息不足"]
    if failed:
        status = "条件不符"
    elif past_submission:
        status = "需补充信息"
    elif not future:
        status = "方向相符 · 等待新轮次"
    elif date_state == "不符合":
        status = "日期不符"
    elif missing:
        status = "需补充信息"
    else:
        status = "可准备申请"

    ready = set(project.get("prepared_docs", []))
    documents = []
    for doc in required_documents(grant, project["tags"]):
        prepared = doc in ready
        documents.append(dict(label=doc, status="自报已准备" if prepared else "待确认备齐",
                              rule="通用必交材料" if doc in grant["documents"] else "按所选项目情况需提供",
                              source=grant["source_url"]))
    return dict(status=status, reasons=[r["rule"] for r in failed], missing=missing,
                timing=timing, cycles=matches if submit_date and not past_submission else [], review=rows, documents=documents)


def make_plan(grant, project, result, cycle, today):
    lines = [f"# {grant['name']} · 申请审核与准备计划", "",
             "此报告按已记录的部分官方规则初筛，最终资格及材料内容须由 NAC 核定。",
             "", project["idea"], "",
             (f"项目预算：S${project['budget']:,}（用户估算）" if project.get("budget") is not None else "项目预算：未提供"), f"初筛结果：{result['status']}",
             grant["purpose"], result["timing"], *result["reasons"],
             "", "## 逐项审核", "",
             *[f"- {r['label']} · {r['status']}。填写：{r['evidence']}。[{r['rule']}]({r['source']})。{r['action']}。"
               for r in result["review"]],
             "", "## 材料清单", "",
             *[f"- [{'x' if d['status'] == '自报已准备' else ' '}] {d['label']}（{d['status']}）" for d in result["documents"]]]
    if result["missing"]:
        lines += ["", "## 需确认的信息", "", *["- " + r for r in result["missing"]]]
    lines += ["", "## 下一步", ""]
    if cycle and result["status"] in {"可准备申请", "需补充信息"}:
        deadline = datetime.fromisoformat(cycle["apply_by"])
        target = min(project["submit"], deadline.date())
        lines += [f"官方截止：{deadline:%Y-%m-%d %H:%M}（新加坡时间）。",
                  f"计划提交：{target}。以下为平台建议日期。", ""]
        for days, task in [(14, "确认资格并完成项目提案初稿"), (7, "整理预算和作品材料"), (1, "核对附件并准备提交")]:
            lines.append(f"- {max(today, target - timedelta(days=days))} · {task}")
    elif result["status"] in {"条件不符", "日期不符"}:
        lines.append("先处理上述不符合项，调整申请资料或项目安排后重新审核。")
    elif result["status"] == "需补充信息":
        lines.append("补充上述待确认信息后重新审核，再选择申请轮次。")
    else:
        lines.append("先整理可复用的提案、预算和作品材料，关注官方轮次更新。")
    lines += ["", grant["manual_checks"], "", f"资料核对日期：{grant['checked_on']}",
              f"[NAC 项目页]({grant['source_url']}) · [申请指南]({grant['guidelines_url']}) · [申请入口]({grant['apply_url']})"]
    return "\n".join(lines)
