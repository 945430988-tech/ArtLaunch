from datetime import datetime
import streamlit as st
from guided_form import guided_intake
from matching import SINGAPORE_TIME
from workflow import grants
from workspace_ui import render

st.set_page_config(page_title="ArtLaunch · 艺术资助规划", page_icon="🎭")
st.title("ArtLaunch")
st.write("一步步填写项目，寻找新加坡艺术资助，整理申请材料和时间表。")
st.caption("申请前自查 · 当前覆盖两项 NAC 资助的部分规则，最终资格由 NAC 核定。")
today = datetime.now(SINGAPORE_TIME).date()
catalog = grants()
result = guided_intake(today, catalog)
if result is None:
    st.stop()
project, selected = result
render(project, sorted(catalog, key=lambda g: g["stage"] != project.get("stage")), today, selected_grant=selected)
