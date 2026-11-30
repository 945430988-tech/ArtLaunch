import streamlit as st

from intake import DATES, LABELS, OPTIONS, QUESTIONS, extract, pending
from workflow import KIND_NAMES


def input_for(field, key, today=None):
    if field == "budget":
        return st.number_input("项目总预算（新加坡元）", min_value=0, value=None, step=100, key=key)
    if field in DATES:
        return st.date_input(QUESTIONS[field], value=None, min_value=today if field == "submit" else None, key=key)
    return st.selectbox(QUESTIONS[field], OPTIONS.get(field, ["是", "否"]), index=None,
                        format_func=lambda v: KIND_NAMES.get(v, v), key=key)


def describe(idea, today, catalog):
    if st.button("提取信息并初筛", type="primary"):
        if not idea.strip():
            st.warning("请先写一两句项目想法。")
            st.stop()
        facts, tags = extract(idea, today)
        st.session_state.intake = dict(idea=idea, facts=facts, tags=tags, edits={}, skipped=[],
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
    st.subheader("从描述中读到的信息")
    if not state["facts"] and not state["edits"]:
        st.caption("还没有可直接用于审核的信息。")
    for k in LABELS:
        if k in state["edits"]:
            v = state["edits"][k]
            st.text(f"{LABELS[k]}：{KIND_NAMES.get(v, v)}（你已确认）")
        elif k in state["facts"]:
            v, quote = state["facts"][k]
            st.text(f"{LABELS[k]}：{KIND_NAMES.get(v, v)}　原文「{quote}」")
    if project.get("submit") and project["submit"] < today:
        st.info("描述中的提交日已过去，未来轮次将按新的计划提交日审核。")
        project["submit"] = None
    with st.expander("更正信息或补充材料情况"):
        field = st.selectbox("要更正哪一项？", list(LABELS), index=None,
                             format_func=LABELS.get, key=prefix+"edit")
        if field:
            value = input_for(field, prefix+"edit_"+field, today)
            if st.button("保存更正", disabled=value is None):
                state["edits"][field] = value
                if field in {"stage", "kind"}:
                    state["skipped"] = []
                st.rerun()
            if st.button("清除此项，重新确认"):
                state["edits"].pop(field, None)
                state["facts"].pop(field, None)
                state["skipped"] = [k for k in state["skipped"] if k != field]
                st.rerun()
        tag_names = {"theatre":"戏剧或文学", "first":"首次申请或被要求提供样本", "music":"音乐录制",
                     "conference":"会议", "sep":"以自雇人士身份申请"}
        project["tags"] = st.multiselect("适用的材料条件", list(tag_names), default=state["tags"],
                                         format_func=tag_names.get, key=prefix+"tags")
        if project.get("stage"):
            from workflow import required_documents
            grant = next(g for g in catalog if g["stage"] == project["stage"])
            project["prepared_docs"] = st.multiselect("已经备齐的材料", required_documents(grant, project["tags"]),
                                                       key=prefix+"docs_"+grant["grant_id"])
    pending_fields = [f for f in pending(project, catalog, today) if f not in state["skipped"]]
    if pending_fields:
        field = pending_fields[0]
        st.subheader("还需要确认")
        value = input_for(field, prefix+"ask_"+field, today)
        left, right = st.columns(2)
        if left.button("确认回答", type="primary", disabled=value is None):
            state["edits"][field] = value
            st.rerun()
        if field != "stage" and right.button("暂时不清楚"):
            state["skipped"].append(field)
            st.rerun()
        st.stop()
    return project
