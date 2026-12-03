"""Three-step intake with one durable draft shared by both input methods."""
from datetime import datetime
import streamlit as st
from intake import LABELS
from llm_intake import extract_project
from materials_form import project_situations
from model_backend import enabled
from workflow import KIND_NAMES
from workspace_ui import get_config

STEPS = ["项目基本情况", "申请人情况", "匹配与准备"]
ART_TYPES = ["戏剧", "文学", "舞蹈", "音乐演出", "音乐录制或专辑发行", "视觉艺术／展览", "跨领域艺术", "艺术会议", "其他"]
ART_TAGS = {"戏剧": "theatre", "文学": "theatre", "音乐录制或专辑发行": "music", "艺术会议": "conference"}


def draft():
    if "guided_draft" not in st.session_state:
        legacy = st.session_state.get("intake", {})
        text = legacy.get("idea") or st.session_state.get("idea", "")
        st.session_state.guided_raw_description = text
        facts = {k: v[0] for k, v in legacy.get("facts", {}).items()}
        facts.update(legacy.get("edits", {}))
        tags = legacy.get("tags", [])
        st.session_state.guided_draft = {"name": "", "description": text,
            "art_types": [label for label, tag in ART_TAGS.items() if tag in tags and label != "文学"],
            "tags": tags, "prepared_codes": legacy.get("prepared_codes", []), **facts}
    return st.session_state.guided_draft


def save_field(name, key):
    state = draft()
    state[name] = st.session_state[key]
    if name == "art_types":
        state["tags"] = [t for t in state.get("tags", []) if t not in set(ART_TAGS.values())]
        state["tags"] += sorted({ART_TAGS[a] for a in state[name] if a in ART_TAGS})
        for tag in set(ART_TAGS.values()):
            st.session_state.pop("guided_situation_" + tag, None)


def field(name, label, kind="choice", options=None, help=None):
    state = draft()
    key = "guided_field_" + name
    if key not in st.session_state and kind != "date":
        st.session_state[key] = state.get(name, [] if kind == "multi" else "" if kind in {"text", "area"} else None)
    kwargs = dict(key=key, on_change=save_field, args=(name, key), help=help)
    fact = st.session_state.get("guided_extraction", {}).get("facts", {}).get(name)
    if fact:
        kwargs["help"] = (help or "请按实际情况填写。") + f"\n\n识别依据：{fact[1]}"
    if kind == "text":
        value = st.text_input(label, max_chars=200, **kwargs)
    elif kind == "area":
        value = st.text_area(label, max_chars=3000, **kwargs)
    elif kind == "date":
        # Supply the draft as the browser's initial value when this field is
        # remounted in another step; session state alone can render it empty.
        value = st.date_input(label, value=state.get(name), **kwargs)
    elif kind == "number":
        value = st.number_input(label, min_value=0, value=None, step=100, **kwargs)
    elif kind == "multi":
        value = st.multiselect(label, options, placeholder="选择艺术类型，也可以暂时留空", **kwargs)
    else:
        value = st.selectbox(label, [None] + list(options or ["是", "否"]),
                             format_func=lambda v: "暂未确定" if v is None else KIND_NAMES.get(v, v),
                             placeholder="暂未确定，或选择一项", **kwargs)
    state[name] = value
    return value


def project_from_draft(state, today):
    """Only active fields enter review; hidden answers remain in the draft."""
    stage, kind = state.get("stage"), state.get("kind")
    project = dict(stage=stage, kind=kind, budget=state.get("budget"), submit=state.get("submit"),
                   as_of=today, name=state.get("name", ""), art_types=state.get("art_types", []),
                   timing_note=state.get("timing_note", ""), tags=list(state.get("tags", [])),
                   prepared_codes=state.get("prepared_codes", []), prepared_docs=[], school=state.get("school"))
    if stage == "公开呈现":
        project.update(event=state.get("event"), local=state.get("local"))
        if "music" in project["tags"]:
            project["release"] = state.get("release")
    elif stage == "创作开发":
        project.update(start=state.get("start"), record=state.get("record"))
        project["tags"] = []
    if kind == "individual" or (kind == "collective" and stage == "创作开发"):
        project["citizen"] = state.get("citizen")
    elif kind == "collective" and stage == "公开呈现":
        project["majority"] = state.get("majority")
    elif kind == "arts_organisation":
        project["registered"] = state.get("registered")
    # Matching may quote the confirmed form even without a free-text narrative.
    lines = []
    if project["name"]:
        lines.append("项目名称：" + project["name"])
    if project["art_types"]:
        lines.append("艺术类型：" + "、".join(project["art_types"]))
    if state.get("description", "").strip():
        lines.append("项目简介：" + state["description"].strip())
    for key, label in LABELS.items():
        value = project.get(key)
        if value is not None:
            lines.append(f"{label}：{KIND_NAMES.get(value, value)}")
    if project["timing_note"]:
        lines.append("尚未确认的时间想法：" + project["timing_note"])
    project["idea"] = "\n".join(lines) or "项目情况尚待确认。"
    return project


def go(step):
    st.session_state.guided_step = step


def optional_description(today):
    with st.expander("用一段话快速填写（可选）"):
        st.write("也可以先说说想法，让系统填写能确定的内容，再逐步核对。")
        st.caption("没说清楚的信息会留空；重新识别会替换当前表单。")
        text = st.text_area("简单描述你的项目", max_chars=3000, key="guided_raw_description",
                            placeholder="例如：我们几个朋友想在新加坡做一场原创话剧演出，明年四月左右。")
        config = get_config()
        st.caption("识别时会调用已配置的模型；表单的选择与修改不会调用模型。" if enabled(config) else "当前使用基础规则提取，复杂说法可以在表单中补充。")
        if st.button("识别并填入表单"):
            if not text.strip():
                st.warning("请先写一点项目想法，或直接填写下方表单。")
            else:
                with st.spinner("正在识别可以确定的信息…"):
                    result = extract_project(text.strip(), today, config)
                state = {"name": "", "description": text.strip(), "art_types": [], "tags": result.tags,
                         "prepared_codes": result.prepared_codes, **{k: v[0] for k, v in result.facts.items()}}
                for tag, label in [("theatre", "戏剧"), ("music", "音乐录制或专辑发行"), ("conference", "艺术会议")]:
                    if tag in result.tags:
                        state["art_types"].append(label)
                st.session_state.guided_draft = state
                st.session_state.guided_extraction = dict(facts=result.facts, reasons=result.reasons, mode=result.mode, notice=result.notice)
                for key in list(st.session_state):
                    if key.startswith(("guided_field_", "guided_situation_")):
                        del st.session_state[key]
                st.session_state.intake_serial = st.session_state.get("intake_serial", 0) + 1
                st.rerun()
    extraction = st.session_state.get("guided_extraction")
    if extraction:
        if extraction["notice"]:
            st.info(extraction["notice"])
        else:
            st.success("已识别并填入表单。请按三个步骤核对，不确定的可以暂时留空。")


def final_details(today, catalog):
    state = draft()
    stage = state.get("stage")
    options = [g for g in catalog if not stage or g["stage"] == stage]
    by_id = {g["grant_id"]: g for g in options}
    selection_key = "selected_grant_" + (stage or "未确定")
    selected = st.selectbox("先选择想了解的资助", list(by_id), key=selection_key, format_func=lambda k: by_id[k]["name"])
    grant = by_id[selected]
    st.write(grant["purpose"])
    st.caption("这里按项目阶段列出已收录资助，不表示已通过审核。你可以先了解时间限制，再决定项目安排。")
    if stage == "公开呈现":
        with st.expander("补充材料相关情况（可后补）"):
            state["tags"] = project_situations("guided_", state.get("tags", []))
    with st.expander("查看已收录的申请轮次与时间要求", expanded=not state.get("event" if grant["stage"] == "公开呈现" else "start")):
        upcoming = [c for c in grant["cycles"] if datetime.fromisoformat(c["apply_by"]).date() >= today]
        if upcoming:
            for c in upcoming:
                st.write(f"提交截止：{c['apply_by'][:10]}；{grant['date_label']}最早可安排在 {c['earliest_event_date']}。")
        else:
            st.info("目前收录的轮次已截止，可以先了解条件与准备材料，关注官网的新轮次。")
        st.caption("这是已收录资料；点击下方「检索官网并分析匹配」后才会核对最新官网。")
        st.markdown(f"[查看 NAC 官方项目页]({grant['source_url']})")
    if stage == "公开呈现":
        field("event", "首场公开活动日期（可后补）", "date", help="若仍未确定，可以先看上方时间要求。音乐录制项目填写发布会日期。")
        if "music" in state.get("tags", []):
            field("release", "作品发行日期（可后补）", "date")
    elif stage == "创作开发":
        field("start", "开始创作日期（可后补）", "date")
    field("submit", "计划提交申请日期（可后补）", "date", help="不是官方截止日。填写你希望提交的日期，系统据此安排准备任务；暂不填写也可浏览初筛。")
    field("budget", "项目总预算（新加坡元，可后补）", "number", help="填写整个项目的预计支出，不是申请资助金额。尚未估算可以留空。")
    if state.get("submit") and state["submit"] < today:
        st.warning("计划提交日已过去，请更新后再生成正式时间表。")
    return project_from_draft(state, today), selected


def guided_intake(today, catalog):
    step = st.session_state.setdefault("guided_step", 0)
    state = draft()
    st.caption(f"第 {step + 1} 步，共 3 步 · {STEPS[step]}")
    st.progress((step + 1) / 3)
    st.write("① 项目基本情况 → ② 申请人情况 → ③ 匹配与准备")
    if step == 0:
        st.header("先介绍你的项目")
        st.write("以选择和填写为主，不用先写一份申请书。暂未确定的信息可以以后补充。")
        optional_description(today)
        field("name", "项目名称（选填）", "text")
        field("art_types", "艺术类型（可多选）", "multi", ART_TYPES)
        stage = field("stage", "这次希望资助哪个阶段？", options=["公开呈现", "创作开发"],
                      help="公开呈现：演出、展览、发行等面向观众的活动；创作开发：写作、研究或开发原创作品。可以暂未确定。")
        if stage == "公开呈现":
            field("local", "是否计划在新加坡公开呈现？", help="用于筛选支持本地公开活动的资助，具体场馆可以以后决定。")
            field("event", "首场公开活动日期（可后补）", "date", help="尚未定日子就留空，第三步可以先查看资助的时间要求。音乐录制项目填写发布会日期。")
        elif stage == "创作开发":
            field("start", "开始创作日期（可后补）", "date")
        field("timing_note", "大概的时间想法（选填）", "text", help="例如：明年四月左右。这里的内容只用于说明想法，不会被当作确定日期。")
        field("description", "项目简介（选填）", "area", help="可以简单说说内容、目标观众和希望达成的效果，帮助 AI 提供更贴合的建议。不填也能继续。")
        st.button("下一步：申请人情况", type="primary", on_click=go, args=(1,))
        return None
    if step == 1:
        st.header("谁来申请这项资助？")
        st.caption("只显示与你所选主体有关的问题。身份尚未确定时，选择「暂未确定」即可继续浏览。")
        kind = field("kind", "准备以谁的名义申请？", options=list(KIND_NAMES), help="个人申请人与团体、注册机构需要核对的条件不同。")
        stage = state.get("stage")
        if kind == "individual" or (kind == "collective" and stage == "创作开发"):
            field("citizen", "主申请人是否为新加坡公民或永久居民？", help="用于核对主申请人的身份条件，不需要填写证件号码。")
        elif kind == "collective" and stage == "公开呈现":
            field("majority", "成员中公民或永久居民合计是否超过一半？", help="按两类身份合计人数计算。例如六人中四人符合为「是」，合计三人为「否」；其余成员身份不清楚时选「暂未确定」。")
        elif kind == "arts_organisation":
            field("registered", "机构是否在 ACRA 或社团注册局登记？", help="用于核对机构申请条件。")
        if stage == "创作开发":
            field("record", "申请人是否已有可展示的艺术创作实绩？", help="例如已有完成或展示的艺术作品。")
        if not stage:
            st.info("项目阶段尚未确定，相关身份问题会在你选择阶段后显示；仍可先浏览资助。")
        field("school", "项目是否由学校主办，或属于课程作业？", help="任一情况成立就选「是」。仅借用学校场地不等于由学校主办。")
        left, right = st.columns(2)
        left.button("上一步：项目基本情况", on_click=go, args=(0,))
        right.button("下一步：匹配与准备", type="primary", on_click=go, args=(2,))
        return None
    st.header("查看资助，安排下一步")
    left, right = st.columns(2)
    left.button("修改项目基本情况", on_click=go, args=(0,))
    right.button("修改申请人情况", on_click=go, args=(1,))
    with st.expander("核对已填写的信息"):
        st.text(project_from_draft(state, today)["idea"])
        st.caption("未填写的信息保留待确认；不会自动假定为符合或不符合。")
    return final_details(today, catalog)
