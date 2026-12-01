import streamlit as st

from intake import DATES, LABELS, OPTIONS, QUESTIONS, extract, pending
from workflow import KIND_NAMES, required_documents


def describe(idea, today, catalog):
    if st.button("提取信息并初筛", type="primary"):
        if not idea.strip():
            st.warning("请先写一两句项目想法。")
            st.stop()
        facts, tags = extract(idea, today)
        st.session_state.intake = dict(idea=idea, facts=facts, tags=tags, edits={},
                                       revision=st.session_state.get("intake_serial", 0) + 1)
        st.session_state.intake_serial = st.session_state.intake["revision"]
        st.session_state.pop("notes", None)
    state = st.session_state.get("intake")
    if not state or state["idea"] != idea:
        st.stop()
    prefix = f"intake_{state['revision']}_"
    project = dict(idea=idea, budget=None, as_of=today, tags=state["tags"])
    project.update({k: v for k, (v, quote) in state["facts"].items()})
    project.update(state["edits"])

    st.subheader("项目基本信息")
    st.caption("已将描述中能确定的信息自动填入。留空表示待确认，可直接修改；修改后审核结果自动更新。字段旁的问号可查看识别依据。")

    def field(name):
        key = prefix + "field_" + name
        if key not in st.session_state:
            st.session_state[key] = project.get(name)
        fact = state["facts"].get(name)
        help_text = QUESTIONS.get(name, "填写项目总预算，不是申请资助金额。")
        if fact:
            help_text += f"\n\n识别依据：原文「{fact[1]}」"
        if name in DATES:
            value = st.date_input(LABELS[name], value=None, key=key, help=help_text)
        elif name == "budget":
            value = st.number_input(LABELS[name], min_value=0, value=None, step=100,
                                    key=key, help=help_text)
        else:
            value = st.selectbox(LABELS[name], OPTIONS.get(name, ["是", "否"]), index=None,
                                 placeholder="待确认", format_func=lambda v: KIND_NAMES.get(v, v),
                                 key=key, help=help_text)
        project[name] = value
        state["edits"][name] = value

    def row(*names):
        for column, name in zip(st.columns(len(names)), names):
            with column:
                field(name)

    row("stage", "kind")
    row("submit", "budget")
    stage, kind = project.get("stage"), project.get("kind")
    if stage == "公开呈现":
        row("event", "local")
    elif stage == "创作开发":
        row("start", "record")
    identity = ("registered" if kind == "arts_organisation" else
                "majority" if kind == "collective" and stage == "公开呈现" else
                "citizen" if kind == "individual" or (kind == "collective" and stage == "创作开发") else None)
    row(*([identity, "school"] if identity else ["school"]))

    if project.get("submit") and project["submit"] < today:
        st.warning("计划提交日期已过去，请在上方修改；该日期不会用于确认未来申请轮次。")

    tag_names = {"theatre": "戏剧或文学", "first": "首次申请或被要求提供样本", "music": "音乐录制",
                 "conference": "会议", "sep": "以自雇人士身份申请"}
    if stage == "公开呈现":
        project["tags"] = st.multiselect("适用的材料条件", list(tag_names), default=state["tags"],
                                         format_func=tag_names.get, key=prefix + "tags")
        state["tags"] = project["tags"]
        if "music" in project["tags"]:
            field("release")
    else:
        project["tags"] = []
    if not stage:
        st.info("请先在「资助阶段」中选择本次申请的方向，其余字段可以暂时留空。")
        st.stop()
    grant = next(g for g in catalog if g["stage"] == stage)
    with st.expander("材料准备情况（可选）"):
        project["prepared_docs"] = st.multiselect("已经备齐的材料", required_documents(grant, project["tags"]),
                                                   key=prefix + "docs_" + grant["grant_id"])
    missing = list(dict.fromkeys(pending(project, catalog, today)))
    if missing:
        st.info("影响当前审核结果的待确认字段：" + "、".join(LABELS[k] for k in missing) + "。请在上方补充，也可以先查看下方初筛。")
    return project
