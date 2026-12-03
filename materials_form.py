"""Plain-language project details and a self-reported preparation checklist."""
from hashlib import sha256

import streamlit as st

from workflow import required_documents


SITUATIONS = {
    "theatre": ("项目包含戏剧或文学作品", "清单会增加完整剧本或手稿。"),
    "music": ("项目包含音乐录制或专辑发行", "清单会增加三首拟发行作品的样带。"),
    "conference": ("项目是一场会议", "清单会增加详细议程、讲者和主题。"),
    "first": ("这是首次申请，或 NAC 已要求提供作品样本", "清单会增加作品样本。"),
    "sep": ("我以自雇人士身份申请", "清单会增加税务记录、近六个月 CPF 记录和无全职工作声明。"),
}
DOCUMENT_LABELS = {
    "theatre": "完整剧本或手稿",
    "music": "三首拟发行作品的样带",
    "conference": "会议议程、讲者和主题",
    "first": "作品样本",
    "sep": "税务记录、CPF 记录和无全职工作声明",
}
BASE_HELP = {
    "项目提案（官方模板）": "说明你想做什么、如何实施以及希望达到的效果，按官方模板整理。",
    "预算表（官方模板）": "整理项目预计收入和支出，按官方模板填写。",
    "项目核心成员简历": "整理项目核心成员的经历与相关艺术经验。",
    "核心成员简历": "整理核心成员的经历与相关艺术经验。",
    "至少两份相关过往作品样本": "整理至少两份与本次申请相关的过往作品。",
    "创作参考，例如构想稿、草图或试写": "整理已有的创作想法，例如构想稿、草图或试写。",
}


def project_situations(prefix, selected=(), automatic=False):
    st.subheader("补充项目情况")
    st.write("勾选符合本次申请的情况，系统会据此补充材料清单。")
    if automatic:
        st.caption("已根据描述预选部分项目，请核对。尚不确定的可以暂不勾选，相关材料可能尚未列出。")
    else:
        st.caption("可多选。尚不确定的可以暂不勾选，相关材料可能尚未列出。")
    chosen = []
    for tag, (label, help_text) in SITUATIONS.items():
        key = prefix + "situation_" + tag
        if key not in st.session_state:
            st.session_state[key] = tag in selected
        if st.checkbox(label, key=key, help=help_text):
            chosen.append(tag)
    return chosen


def preparation_checklist(grant, tags, prefix, prepared_codes=()):
    st.subheader("你已准备好哪些材料？")
    st.write("下面是根据当前项目情况整理的清单。手头已有完整材料的，请勾选。")
    st.caption("可以跳过，稍后再准备。未勾选表示尚未确认备齐；这里仅记录准备进度，无需上传文件。")
    docs = required_documents(grant, tags)
    conditional = {doc: tag for tag, doc in grant["conditional_documents"].items()}
    memo = st.session_state.setdefault(prefix + "prepared_memory", {})
    ready = []
    def extracted_ready(doc):
        terms = {"proposal": "提案", "budget": "预算表", "cv": "简历", "script": "剧本", "samples": "作品样本", "creative": "创作参考"}
        return any(terms.get(code, "__unknown__") in doc for code in prepared_codes)
    def remember(doc, key):
        memo[doc] = st.session_state[key]
    with st.container(border=True):
        for doc in docs:
            tag = conditional.get(doc)
            label = DOCUMENT_LABELS.get(tag, doc)
            key = prefix + "prepared_" + sha256(doc.encode()).hexdigest()[:16]
            checked = st.checkbox(label, value=memo.get(doc, extracted_ready(doc)), key=key,
                                  on_change=remember, args=(doc, key))
            memo[doc] = checked
            if checked:
                ready.append(doc)
            if tag:
                st.caption(f"根据你填写的「{SITUATIONS[tag][0]}」：{doc}")
            else:
                st.caption("本项资助的基础材料。" + BASE_HELP.get(doc, ""))
    st.caption(f"已标记准备好 {len(ready)} / {len(docs)} 项。勾选仅代表你自报备齐，材料内容仍需按官方指南核对。")
    st.markdown(f"[查看官方材料要求与模板入口]({grant['source_url']})")
    return ready
