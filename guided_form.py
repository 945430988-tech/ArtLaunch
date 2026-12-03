"""Three-step intake with one durable draft shared by both input methods."""
from datetime import datetime
import streamlit as st
from intake import LABELS
from llm_intake import extract_project
from materials_form import preparation_checklist
from model_backend import enabled
from workflow import KIND_NAMES, required_documents
from workspace_ui import get_config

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
    if st.session_state.get("intake_serial", 0):
        # Re-extraction must remount inputs, including dates already shown blank.
        key += "_" + str(st.session_state.intake_serial)
    if key not in st.session_state and kind not in {"date", "number"}:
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
        value = st.number_input(label, min_value=0, value=state.get(name), step=100, **kwargs)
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
                   prepared_codes=state.get("prepared_codes", []), prepared_docs=state.get("prepared_docs", []), school=state.get("school"))
    if stage == "公开呈现":
        for tag in ("first", "sep"):
            project["tags"] = [t for t in project["tags"] if t != tag]
            if state.get(tag) == "是" or (tag not in state and tag in state.get("tags", [])):
                project["tags"].append(tag)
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
    st.session_state.pop("guided_validation", None)


def missing_fields(state, step, today):
    """Collect every missing answer for a step without deciding grant eligibility."""
    stage, kind = state.get("stage"), state.get("kind")
    required = []
    if step == 0:
        required = [("art_types", "艺术类型"), ("stage", "资助阶段"), ("submit", "计划提交申请日期")]
        if stage == "公开呈现":
            required += [("local", "是否在新加坡公开呈现"), ("event", "首场公开活动日期")]
            if "music" in state.get("tags", []):
                required.append(("release", "作品发行日期"))
        elif stage == "创作开发":
            required.append(("start", "开始创作日期"))
    else:
        required = [("kind", "申请主体"), ("school", "是否由学校主办或属于课程")]
        if kind == "individual" or (kind == "collective" and stage == "创作开发"):
            required.append(("citizen", "主申请人身份"))
        elif kind == "collective" and stage == "公开呈现":
            required.append(("majority", "成员身份比例"))
        elif kind == "arts_organisation" and stage == "公开呈现":
            required.append(("registered", "机构注册情况"))
        if stage == "创作开发":
            required.append(("record", "过往创作实绩"))
        elif stage == "公开呈现":
            required += [("first", "是否首次申请或被要求提供作品样本"), ("sep", "是否以自雇人士身份申请")]
    missing = [label for key, label in required if state.get(key) in (None, "", "待确认") or state.get(key) == []]
    if step == 0 and state.get("submit") and state["submit"] < today:
        missing.append("计划提交申请日期已过去，请修改")
    return missing


def advance(step, today):
    if missing_fields(draft(), step - 1, today):
        st.session_state.guided_validation = step - 1
    else:
        go(step)


def validation_notice(step, today):
    if st.session_state.get("guided_validation") == step:
        missing = missing_fields(draft(), step, today)
        if missing:
            st.warning("这一页还需填写：" + "；".join(missing) + "。填写完整后再继续。")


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
                for tag in ("first", "sep"):
                    if tag in result.tags:
                        state[tag] = "是"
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
            st.success("已识别并填入表单。请核对信息，并填写本页标注 * 的项目。")


def timing_guidance(stage, catalog, today):
    grant = next((g for g in catalog if g["stage"] == stage), None)
    if not grant:
        return
    with st.expander("填写日期前，先看申请时间要求", expanded=True):
        upcoming = [c for c in grant["cycles"] if datetime.fromisoformat(c["apply_by"]).date() >= today]
        if upcoming:
            first = upcoming[0]
            st.write(f"已收录的最近一轮：{first['apply_by'][:10]} 截止；{grant['date_label']}最早为 {first['earliest_event_date']}。")
            for c in upcoming[1:]:
                st.caption(f"后续轮次：{c['apply_by'][:10]} 截止，活动最早 {c['earliest_event_date']}。")
        else:
            st.info("已收录的轮次均已截止。仍可填写项目并核对条件；新轮次公布后才能确定提交安排。")
        st.caption("以上为已收录资料，提交分析时会再次核对官网。日期不符合也可以提交分析，查看具体原因。")
        st.markdown(f"[查看 NAC 官方时间要求]({grant['source_url']})")


def review_submission(today, catalog):
    state = draft()
    project = project_from_draft(state, today)
    grant = next((g for g in catalog if g["stage"] == project.get("stage")), catalog[0])
    project["prepared_docs"] = [doc for doc in project["prepared_docs"] if doc in required_documents(grant, project["tags"])]
    st.header("核对信息，一次提交分析")
    st.caption("下面汇总前两步的信息。提交后生成初筛结果、材料清单和准备计划；不会向 NAC 正式递交申请。")
    left, right = st.columns(2)
    with left:
        st.subheader("项目与时间")
        for label, value in [("项目名称", state.get("name") or "未填写"), ("艺术类型", "、".join(state.get("art_types", []))),
                             ("资助阶段", project.get("stage")), ("计划提交日", project.get("submit")),
                             ("首场公开活动" if project.get("stage") == "公开呈现" else "开始创作", project.get("event") or project.get("start")),
                             ("项目总预算", f"SGD {project['budget']:,}" if project.get("budget") is not None else "尚未估算（不影响资格初筛）")]:
            st.write(f"{label}：{value or '未填写'}")
        if project.get("release"):
            st.write("作品发行日期：" + str(project["release"]))
        st.button("修改项目基本情况", on_click=go, args=(0,))
    with right:
        st.subheader("申请人与材料情况")
        st.write("申请主体：" + KIND_NAMES.get(project.get("kind"), "未填写"))
        for key in ("local", "citizen", "majority", "registered", "record", "school"):
            if key in project:
                st.write(f"{LABELS[key]}：{project[key] or '未填写'}")
        if project.get("stage") == "公开呈现":
            st.write("首次申请或被要求提供作品样本：" + (state.get("first") or "未填写"))
            st.write("以自雇人士身份申请：" + (state.get("sep") or "未填写"))
        st.caption(f"已标记备齐 {len(project['prepared_docs'])} 项材料；未标记的会列入准备计划。")
        st.button("修改申请人情况", on_click=go, args=(1,))
    missing = missing_fields(state, 0, today) + missing_fields(state, 1, today)
    if missing:
        st.warning("提交前需补齐：" + "；".join(missing) + "。请通过上方修改按钮一次补齐相关信息。")
        return None
    return project, grant["grant_id"]


def guided_intake(today, catalog):
    step = st.session_state.setdefault("guided_step", 0)
    state = draft()
    if step == 0:
        st.header("先把项目情况说清楚")
        st.caption("标注「*」的为分析所需信息。请准备艺术类型、项目阶段、预计活动日期和提交日期；预算可先填估算值。")
        optional_description(today)
        left, right = st.columns(2)
        with left:
            field("name", "项目名称（选填）", "text")
        with right:
            field("art_types", "艺术类型 *（可多选）", "multi", ART_TYPES)
        stage = field("stage", "这次希望资助哪个阶段？ *", options=["公开呈现", "创作开发"],
                      help="公开呈现：演出、展览、发行等面向观众的活动；创作开发：写作、研究或开发原创作品。")
        if stage == "公开呈现":
            field("local", "是否计划在新加坡公开呈现？ *", help="用于筛选支持本地公开活动的资助；暂不需要具体场馆名称。")
        st.subheader("时间与预算")
        timing_guidance(stage, catalog, today)
        left, right = st.columns(2)
        with left:
            if stage == "公开呈现":
                field("event", "首场公开活动日期 *", "date", help="填写预计日期。音乐录制项目填写发布会日期。")
            elif stage == "创作开发":
                field("start", "开始创作日期 *", "date", help="填写预计开始日期。")
        with right:
            field("submit", "计划提交申请日期 *", "date", help="填写你预计提交申请的日期，不是官网截止日。")
        if stage == "公开呈现" and "music" in state.get("tags", []):
            field("release", "作品发行日期 *", "date", help="音乐录制项目还需核对发行日期与发布会日期的关系。")
        field("budget", "项目总预算（新加坡元，选填）", "number", help="填写整个项目的预计支出。尚未估算可留空，不影响规则资格初筛。")
        field("description", "项目简介（选填）", "area", help="介绍内容、目标观众和预期效果，可帮助模型提供更贴合的建议。")
        validation_notice(0, today)
        st.button("下一步：申请人情况", type="primary", on_click=advance, args=(1, today))
        return None
    if step == 1:
        st.header("一次核对申请人与材料情况")
        st.caption("标注「*」的为分析所需信息。这些回答决定申请条件和材料清单；不需要上传证件或正式申请文件。")
        kind = field("kind", "准备以谁的名义申请？ *", options=list(KIND_NAMES), help="个人、团体和注册机构的条件不同。")
        stage = state.get("stage")
        if kind == "individual" or (kind == "collective" and stage == "创作开发"):
            field("citizen", "主申请人是否为新加坡公民或永久居民？ *")
        elif kind == "collective" and stage == "公开呈现":
            field("majority", "成员中公民或永久居民合计是否超过一半？ *", help="按两类身份合计人数计算；例如六人中四人符合为「是」，三人为「否」。")
        elif kind == "arts_organisation" and stage == "公开呈现":
            field("registered", "机构是否在 ACRA 或社团注册局登记？ *")
        if stage == "创作开发":
            field("record", "申请人是否已有可展示的艺术创作实绩？ *")
        field("school", "项目是否由学校主办，或属于课程作业？ *", help="任一情况成立就选「是」。仅借用学校场地不等于学校主办。")
        if stage == "公开呈现":
            st.subheader("确认材料要求")
            st.caption("艺术类型已根据第一步带入，无需重复勾选。再确认下面两项，就能生成对应清单。")
            for tag in ("first", "sep"):
                if tag not in state and tag in state.get("tags", []):
                    state[tag] = "是"
            field("first", "这是首次申请，或 NAC 已要求提供作品样本吗？ *", help="任一情况成立选「是」，两项都不是选「否」。")
            field("sep", "本次是否以自雇人士身份申请？ *", help="若本次按自雇人士身份申请，将列出相关税务、CPF 和工作声明材料。")
        project = project_from_draft(state, today)
        grant = next((g for g in catalog if g["stage"] == stage), None)
        if grant and not missing_fields(state, 1, today):
            with st.expander("已有材料？一起记录准备进度（选填）"):
                prefix = f"plan_{st.session_state.get('intake_serial', 0)}_{grant['grant_id']}_"
                state["prepared_docs"] = preparation_checklist(grant, project["tags"], prefix, state.get("prepared_codes", []))
        validation_notice(1, today)
        left, right = st.columns(2)
        left.button("上一步：项目基本情况", on_click=go, args=(0,))
        right.button("下一步：核对与提交", type="primary", on_click=advance, args=(2, today))
        return None
    return review_submission(today, catalog)
