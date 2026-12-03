"""User-facing research, comparison, selection and planning flow."""
from datetime import datetime
import json

import streamlit as st

from materials_form import preparation_checklist
from model_backend import configuration, enabled
from pipeline import (research_agent, matching_agent, review_candidates, clarification_queue,
                      planning_agent, plan_markdown, fingerprint, DIMENSIONS)
from research import collect, load_baseline
from workflow import required_documents


def show_table(rows):
    if not rows:
        return
    def cell(value):
        return str(value if value is not None else "待确认").replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")
    columns = list(rows[0])
    st.markdown("| " + " | ".join(columns) + " |\n|" + "|".join("---" for _ in columns) + "|\n" +
                "\n".join("| " + " | ".join(cell(row.get(c)) for c in columns) + " |" for row in rows))


@st.cache_data(ttl=3600, show_spinner=False)
def obtain_research(catalog):
    # Only public official evidence is shared; project/model outputs are session-local.
    return collect(catalog)


def get_config():
    try:
        return configuration(st.secrets)
    except FileNotFoundError:
        return configuration()


def review_card(row, actionable=False):
    labels = {"符合": "已符合", "不符合": "暂不符合", "信息不足": "待确认", "无可选轮次": "等待新轮次"}
    with st.container(border=True):
        st.markdown(f"**{row['label']}** · {labels.get(row['status'], row['status'])}")
        st.write("你的填写：" + row["evidence"])
        st.write("资助要求：" + row["rule"])
        if actionable:
            st.info("下一步：" + row["action"])


def show_review(result, grant, project):
    """Prioritize the decision; do not ask for irrelevant facts on a blocked grant."""
    rows = result["review"]
    failed = [r for r in rows if r["status"] == "不符合"]
    pending = [r for r in rows if r["status"] == "信息不足"]
    direction = next((r for r in failed if r["label"] == "项目方向"), None)
    if failed:
        st.markdown("#### 不匹配原因")
    if direction:
        st.warning("暂不匹配：资助阶段不同")
        st.write(f"你选择的是「{project.get('stage')}」，这项资助支持「{grant['stage']}」。建议先查看与你的项目阶段相符的资助。")
        st.caption("目前无需为这项资助补填其他信息。若项目阶段填错，可在上方修改项目基本情况。")
        focus, actionable = failed, False
    elif failed:
        st.warning(f"有 {len(failed)} 项条件暂不符合")
        if result["status"] == "日期不符":
            st.write(result["timing"])
        st.caption("先核对下方不符合项。其他缺失信息暂不影响当前结论，无需急着补填。")
        focus, actionable = failed, True
    elif result["status"] == "方向相符 · 等待新轮次":
        st.info("方向相符，目前没有可申请的已收录轮次")
        st.write("可以先准备可复用材料，关注官网公布的新轮次。其他待确认信息留到申请前补充。")
        focus, actionable = [], False
    elif pending:
        st.info("待确认：" + "；".join(r["label"] for r in pending))
        st.caption("这些信息尚未填写完整，暂时无法判断是否匹配。可回到上方表单补充。")
        focus, actionable = [], False
    else:
        st.success("暂未发现不匹配项，可继续准备申请。")
        st.caption("可继续查看材料清单和准备计划。这里只核对部分明确条件，最终资格仍由 NAC 审核。")
        focus, actionable = [], False
    for row in focus:
        review_card(row, actionable)


def render(project, catalog, today, selected_grant=None):
    config = get_config()
    st.header("提交分析，查看申请方案")
    st.write("资料核对无误后，点击下方按钮。系统会核对官网，生成匹配结果、材料清单和准备时间表。")
    st.caption("已整理两项 NAC 资助的部分规则；其他官网项目可检索查看，尚未核对的项目不参与评分。")
    if enabled(config):
        st.caption("开始分析会将项目资料和官方公开资料发送给配置的模型，用于资助摘要、匹配分析和准备建议。")
    else:
        st.info("当前为规则模式：官网检索、资格初筛和材料计划可用；连接模型后启用语义评分与个性化建议。")
    matching_project = {k: v for k, v in project.items() if k != "prepared_docs"}
    profile_id = fingerprint(matching_project)
    left, right = st.columns([2, 1])
    start = left.button("检索官网并分析匹配", type="primary")
    fresh = right.button("重新核对官网", help="跳过一小时内的公共资料缓存，重新读取官网。")
    if fresh:
        obtain_research.clear()
    if start or fresh:
        with st.status("正在核对资料与匹配条件…", expanded=True) as status:
            st.write("1. 读取 NAC 项目目录、项目页与指南，核对版本。")
            public = obtain_research(catalog)
            evidence = research_agent(matching_project, catalog, public, config)
            st.write("2. 检查资格、日期与缺失信息；符合条件后再分析契合度。")
            match = matching_agent(matching_project, catalog, evidence, config)
            st.session_state.research_run = dict(profile_id=profile_id, evidence=evidence, match=match)
            status.update(label="资料核对与初筛已完成", state="complete", expanded=False)
    run = st.session_state.get("research_run")
    if run:
        research = run["evidence"]
    else:
        baseline = load_baseline()
        research = dict(records={g["grant_id"]: dict(status="unchecked", issues=["尚未核对本次官方资料。"], evidence=baseline.get(g["grant_id"], {})) for g in catalog}, discovered=[])
    same = run and run["profile_id"] == profile_id
    if same:
        match = run["match"]
    else:
        items = review_candidates(project, catalog, research)
        match = dict(candidates=items, questions=clarification_queue(project, items), warnings=[], agent_mode="rules")
        if run:
            st.info("项目资料已修改，下面的规则初筛已更新。请重新分析匹配以更新模型评分。")
    if match["questions"]:
        st.write("尚需确认：" + "；".join(q["question"] for q in match["questions"]))
    for message in match["warnings"]:
        st.warning(message)

    # Keep the initial page focused on inputs and the explicit analysis action.
    # Material preparation, reports and results become available after analysis.
    if not run:
        return

    st.header("匹配结果")
    for item in match["candidates"]:
        grant, result = item["grant"], item["review"]
        with st.expander(f"{grant['name']}　·　{result['status']}", expanded=grant["stage"] == project["stage"]):
            source = research["records"].get(grant["grant_id"], {})
            status = {"current": "本次核对的网页条件、材料、轮次及指南与资料基线一致", "needs_review": "官方资料有变化，需人工复核", "unverified": "本次官网核对未完成", "unchecked": "尚未核对本次官网资料"}.get(item["source_status"], "待核对")
            st.caption(status + "。规则仍只覆盖部分条件。")
            for issue in item["issues"]:
                st.warning(issue)
            show_review(result, grant, project)
            for summary in research.get("summaries", []):
                if summary["grant_id"] == grant["grant_id"]:
                    st.write(summary["summary"])
                    st.caption("官方原文：" + summary["quote"])
            if item["score"] is not None:
                st.metric("推荐契合度（不是获批概率）", f"{item['score']:.0f} / 100")
            elif not item["rankable"]:
                st.caption("暂不评分：需先满足已核对条件、补齐关键信息并核对官方资料。")
            else:
                st.caption("资格初筛可继续；尚无可验证的模型总分，不按分数排名。")
            if item["dimensions"]:
                show_table([{"维度": d["label"], "权重": str(d["weight"]) + "%", "得分（0—5）": d["score"], "依据": d["reason"]} for d in item["dimensions"]])
                for d in item["dimensions"]:
                    st.caption(f"{d['label']} · 项目原文：{d.get('project_quote', '')}；官方原文：{d.get('source_quote', '')}")
            st.caption("规则整理日期：" + grant["checked_on"] + "；本次资料读取：" + source.get("evidence", {}).get("retrieved", "未核对"))
            st.markdown(f"[NAC 项目页]({grant['source_url']}) · [完整申请指南]({grant['guidelines_url']})")
            st.caption("还需复核：" + grant["manual_checks"])
    with st.expander("推荐分如何计算？"):
        st.write("先检查硬性条件，再分析契合度。目标契合占 50%，形式契合占 30%，描述证据占 20%；各维度 0—5 分，由程序加权为百分制。任一维度没有可核验依据就不生成总分。")
        st.caption("这是平台推荐标准，不是 NAC 评审标准或获批概率。当前候选少时不强行制造多个推荐。")
    if research.get("discovered"):
        with st.expander("官网检索到的其他资助"):
            st.caption("以下项目尚未整理成审核规则，仅提供官方入口，不进行资格确认或评分。")
            for found in research["discovered"]:
                if not found["supported"]:
                    st.markdown(f"[{found['name']}]({found['url']})")

    st.header("你的申请准备方案")
    options = {i["grant"]["grant_id"]: i for i in match["candidates"]}
    ids = list(options)
    preferred = next((gid for gid in ids if options[gid]["grant"]["stage"] == project["stage"]), ids[0])
    selection_key = "selected_grant_" + (project.get("stage") or "未确定")
    selected = selected_grant or st.selectbox("你想准备哪项资助？", ids, index=ids.index(preferred), key=selection_key,
                            format_func=lambda gid: options[gid]["grant"]["name"])
    candidate = options[selected]
    grant = candidate["grant"]
    prefix = f"plan_{st.session_state.get('intake_serial', 0)}_{selected}_"
    if selected_grant:
        prepared = project.get("prepared_docs", [])
        st.subheader("申请材料清单")
        st.caption("已根据前两步的信息生成。未标记备齐的材料已安排进下方准备计划，无需再次填写。")
        for doc in required_documents(grant, project.get("tags", [])):
            st.write(("✓ 已备齐 · " if doc in prepared else "待准备 · ") + doc)
    else:
        prepared = preparation_checklist(grant, project.get("tags", []), prefix, project.get("prepared_codes", []))
    planning_project = dict(project, prepared_docs=prepared)
    cycles = candidate["review"]["cycles"] if candidate["rankable"] else []
    cycle = st.selectbox("选择申请轮次", cycles, format_func=lambda c: c["apply_by"][:10] + " 截止", key=prefix + "cycle") if cycles else None
    plan = planning_agent(planning_project, candidate, cycle, today, {"provider": "rules"})
    plan_id = fingerprint([planning_project, candidate, cycle, research.get("retrieved")])
    if enabled(config) and not plan["blocked"] and st.button("补充 AI 准备建议", key=prefix + "ai"):
        with st.spinner("正在结合你的作品生成准备建议…"):
            plan = planning_agent(planning_project, candidate, cycle, today, config)
            st.session_state.planning_run = dict(id=plan_id, plan=plan)
    previous = st.session_state.get("planning_run", {})
    if previous.get("id") == plan_id:
        plan = previous["plan"]
    st.subheader("申请行动计划")
    if plan["blocked"]:
        for message in plan["blocked"]:
            st.info(message)
        st.caption("当前可以整理可复用材料；确认条件和轮次后才安排正式提交时间表。")
    else:
        st.write("官方截止（新加坡时间）：" + plan["deadline"])
        st.write("你的计划提交日：" + plan["target"])
        show_table([{"建议日期": t["date"], "准备事项": t["task"]} for t in plan["tasks"]])
    if plan.get("time_warning"):
        st.warning(plan["time_warning"])
    if plan["suggestions"]:
        st.write("AI 准备建议（非官方要求）")
        for suggestion in plan["suggestions"]:
            st.write("• " + suggestion["advice"])
    elif plan["agent_mode"] in {"invalid", "unavailable"}:
        st.warning("未取得可验证的 AI 准备建议，已保留规则生成的计划。")
    report = plan_markdown(planning_project, candidate, plan, research)
    st.download_button("下载审核与准备计划（Markdown）", report.encode(), file_name=f"ArtLaunch-{selected}.md", mime="text/markdown")
    with st.expander("本次处理记录"):
        modes = {"rules": "规则处理 / 未调用模型", "model": "模型调用已完成", "invalid": "模型输出未通过校验", "unavailable": "模型调用不可用"}
        st.write("资料收集：" + modes.get(research.get("agent_mode", "rules"), "未执行"))
        st.write("匹配分析：" + modes.get(match["agent_mode"], "未执行"))
        st.write("申请规划：" + modes.get(plan["agent_mode"], "未执行"))
        st.caption("个人资料与模型输出仅保留在当前会话；官方公开资料最多缓存一小时。")
        st.download_button("下载本次处理记录（JSON）", json.dumps(dict(project=planning_project, research=research, matching=match, plan=plan), ensure_ascii=False, default=str).encode(), file_name="ArtLaunch-run.json", mime="application/json")
