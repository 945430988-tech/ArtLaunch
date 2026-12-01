import os
import importlib.util
from datetime import datetime

import streamlit as st

from matching import SINGAPORE_TIME
from workflow import assess, grants, make_plan, required_documents

st.set_page_config(page_title="ArtLaunch · 艺术资助规划", page_icon="🎭")
st.title("ArtLaunch")
st.write("为你的新加坡艺术项目寻找 NAC 资助，准备材料和申请时间表。")
st.caption("申请前自查 · 当前覆盖两项 NAC 资助的部分规则，材料状态由申请人自报。")
today = datetime.now(SINGAPORE_TIME).date()
choices = ["待确认", "是", "否"]
kinds = {"独立艺术家": "individual", "非正式艺术团体": "collective", "注册机构": "arts_organisation"}
tags = {"戏剧或文学": "theatre", "音乐录制": "music", "会议": "conference", "首次申请或被要求提供作品样本": "first", "自雇人士身份申请": "sep"}

idea = st.text_area("你想做什么项目？", placeholder="例如，我们是非正式剧团，计划明年4月15日在新加坡社区剧场公演原创戏剧。这是我们第一次申请。", max_chars=3000, key="idea")
with st.expander("第一次使用？复制一段示例"):
    st.code(f"我们是非正式剧团，多数成员是新加坡公民，非学校主办，也不属于课程。计划{today:%Y年%m月%d日}提交，2027年4月15日在新加坡社区剧场首演原创戏剧。首次申请。预算SGD5000。", language=None)
    st.caption("系统会自动填写项目基本信息。你可以直接修改字段；未确定的信息留空，并在字段旁查看识别依据。")
manual = st.toggle("逐项填写", help="打开后可使用完整表单。")
if manual:
    stage = st.radio("本次想资助哪个阶段？", ["公开呈现", "创作开发"], horizontal=True)
    left, right = st.columns(2)
    kind = kinds[left.selectbox("申请主体", list(kinds))]
    budget = right.number_input("项目总预算（新加坡元）", min_value=0, step=100, value=5000)
    submit = st.date_input("计划提交申请日期（新加坡时间）", value=today, min_value=today)
    when = st.date_input("首场公开活动日期" if stage == "公开呈现" else "开始创作日期", value=None)
    details = st.multiselect("适用的材料条件", list(tags)) if stage == "公开呈现" else []
    selected = [tags[d] for d in details]
    release = st.date_input("作品发行日期（首场公开活动请填发布会日期）", value=None) if "music" in selected else None
    identity = majority = registered = record = local = "待确认"
    if kind == "individual" or (kind == "collective" and stage == "创作开发"):
        identity = st.selectbox("主申请人是否为新加坡公民或永久居民？", choices)
    if kind == "collective" and stage == "公开呈现":
        majority = st.selectbox("团体是否过半成员为新加坡公民或永久居民？", choices)
    if kind == "arts_organisation":
        registered = st.selectbox("是否在 ACRA 或社团注册局登记？", choices)
    if stage == "创作开发":
        record = st.selectbox("申请人是否已有可展示的艺术创作实绩？", choices)
    else:
        local = st.selectbox("是否在新加坡公开呈现？", choices)
    school = st.selectbox("项目是否由学校主办或属于课程？", choices)
    catalog = sorted(grants(), key=lambda g: g["stage"] != stage)
    prepared = st.multiselect("哪些材料你已经准备好了？", required_documents(catalog[0], selected),
                              help="只勾选手头已有的材料。留空表示尚未确认。", key=f"prepared_{stage}")
    project = dict(idea=idea.strip(), stage=stage, kind=kind, budget=budget, submit=submit,
                   event=when if stage == "公开呈现" else None, start=when if stage == "创作开发" else None,
                   release=release, tags=selected, citizen=identity, majority=majority,
                   registered=registered, record=record, local=local, school=school, prepared_docs=prepared, as_of=today)
    if st.button("匹配资助", type="primary"):
        if project["idea"]:
            st.session_state.profile = project
            st.session_state.pop("notes", None)
        else:
            st.warning("请写一两句项目想法。")
    if project != st.session_state.get("profile"):
        st.stop()
else:
    from description_form import describe
    project = describe(idea.strip(), today, grants())
    stage = project["stage"]
    catalog = sorted(grants(), key=lambda g: g["stage"] != stage)

st.header("匹配结果")
for grant in catalog:
    result = assess(grant, project)
    with st.expander(f"{grant['name']}　·　{result['status']}", expanded=grant["stage"] == stage):
        st.write(grant["purpose"])
        st.markdown("#### 逐项资格初筛")
        st.markdown("| 审核项 | 结果 | 你的填写 | 判断依据 | 下一步 |\n|---|---|---|---|---|\n" +
                    "\n".join(f"| {r['label']} | {r['status']} | {r['evidence']} | [{r['rule']}]({r['source']}) | {r['action']} |"
                              for r in result["review"]))
        st.write(result["timing"])
        for item in result["missing"]:
            st.write("待确认 ·", item)
        st.caption(f"资料核对于 {grant['checked_on']} · [NAC 官方说明]({grant['source_url']}) · [完整条件]({grant['guidelines_url']})")
        if grant["stage"] == stage:
            st.markdown("#### 材料准备情况")
            st.markdown("| 材料 | 为何需要 | 自报进度 |\n|---|---|---|\n" +
                        "\n".join(f"| {d['label']} | [{d['rule']}]({d['source']}) | {d['status']} |"
                                  for d in result["documents"]))
        if grant["stage"] != stage:
            continue
        st.caption("还需复核：" + grant["manual_checks"])
        cycles = result["cycles"] if result["status"] not in {"条件不符", "日期不符"} else []
        cycle = st.selectbox("选择申请轮次", cycles, format_func=lambda c: c["apply_by"][:10] + " 截止") if cycles else None
        plan = make_plan(grant, project, result, cycle, today)
        st.markdown(plan[plan.rindex("\n## 材料清单"):])
        if os.getenv("OPENAI_API_KEY") and importlib.util.find_spec("crewai") and result["status"] in {"可准备申请", "需补充信息"}:
            if st.button("生成 AI 提案建议", help="将本次项目资料发送给配置的模型。"):
                try:
                    from agents import writing_notes
                    with st.spinner("正在整理针对这份提案的建议…"):
                        st.session_state.notes = (plan, writing_notes(grant, project, result, plan))
                except Exception:
                    st.warning("未能取得模型回复。你仍可下载已生成的申请计划。")
        notes = st.session_state.get("notes")
        if notes and notes[0] == plan:
            st.subheader("AI 提案建议")
            st.write(notes[1])
            plan += "\n\n## AI 提案建议\n\n" + notes[1]
        st.download_button("下载审核与准备计划（Markdown）", plan.encode("utf-8"), file_name=f"ArtLaunch-{grant['grant_id']}.md", mime="text/markdown")
