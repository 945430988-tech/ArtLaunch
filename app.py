from datetime import datetime
import streamlit as st
from guided_form import guided_intake
from matching import SINGAPORE_TIME
from workflow import grants
from workspace_ui import render
from visual_design import page_header, step_navigation, page_footer

st.set_page_config(page_title="ArtLaunch · 艺术资助规划", page_icon="🎭")
page_header()
step_navigation(st.session_state.get("guided_step", 0))
today = datetime.now(SINGAPORE_TIME).date()
catalog = grants()
with st.container(key="intake_card"):
    result = guided_intake(today, catalog)
if result is None:
    page_footer()
    st.stop()
project, selected = result
render(project, sorted(catalog, key=lambda g: g["stage"] != project.get("stage")), today, selected_grant=selected)
page_footer()
