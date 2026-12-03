"""Shared presentation for the intake and results, without changing review rules."""
import streamlit as st


def page_header():
    st.html("""
    <style>
    :root { --al-ink:#203c38; --al-muted:#64736c; --al-line:#dce4de; }
    .stApp { background:#f5f4ee; }
    [data-testid="stHeader"] { background:rgba(245,244,238,.94); }
    [data-testid="stMainBlockContainer"] { max-width:1020px; padding:3.8rem 2rem 3rem; }
    [data-testid="stMain"] { color:var(--al-ink); }
    h1,h2,h3,h4 { color:var(--al-ink); letter-spacing:-.035em; }
    h2 { font-size:1.6rem!important; padding-top:.25rem!important; }
    h3 { font-size:1.2rem!important; }
    [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p { color:var(--al-muted)!important; }
    [data-testid="stCaptionContainer"] { opacity:1!important; }
    [data-testid="stWidgetLabel"] p { font-weight:550; color:#364b43; }
    .st-key-intake_card { background:#fffefa; border:1px solid #e0e5dc;
        border-radius:22px; padding:30px 34px; box-shadow:0 8px 30px #283d3010; }
    .st-key-intake_card [data-testid="stVerticalBlock"] { gap:1.1rem; }
    [data-testid="stTextInput"] input, [data-testid="stTextArea"] textarea,
    [data-testid="stNumberInput"] input { font-size:.95rem; }
    [data-baseweb="input"], [data-baseweb="textarea"], [data-baseweb="select"] > div {
        background:#f7f8f3!important; border-radius:10px!important; }
    [data-testid="stExpander"] { border-color:var(--al-line); border-radius:12px; background:#ffffff70; }
    [data-testid="stExpander"] summary { padding:.8rem 1rem; }
    [data-testid="stButton"] button, [data-testid="stDownloadButton"] button {
        border-radius:10px; min-height:44px; font-weight:600; padding:.6rem 1.1rem;
        transition:background .15s,box-shadow .15s; }
    [data-testid="stButton"] button[kind="primary"] { background:#235b4b; border-color:#235b4b; color:white; }
    [data-testid="stButton"] button[kind="primary"]:hover { background:#194638; box-shadow:0 3px 10px #235b4b25; }
    button:focus-visible, input:focus-visible, textarea:focus-visible { outline:2px solid #397961!important; outline-offset:3px; }
    [data-testid="stAlert"] { border-radius:12px; }
    [data-testid="stMarkdownContainer"] table { font-size:.92rem; }
    [data-testid="stMarkdownContainer"] th { background:#edf2eb; }
    .al-masthead { display:flex; justify-content:space-between; align-items:center; padding-bottom:22px; border-bottom:1px solid #dce1d6; }
    .al-brand { display:flex; align-items:center; gap:10px; font-size:22px; font-weight:750; letter-spacing:-1px; }
    .al-mark { background:#235b4b; color:#fff; border-radius:10px 10px 2px 10px; display:grid; place-items:center; width:34px; height:34px; font-size:22px; }
    .al-location { font-size:12px; letter-spacing:.12em; color:#627368; }
    .al-hero { display:grid; grid-template-columns:1fr 210px; align-items:center; gap:24px; padding:32px 0 26px; }
    .al-eyebrow { color:#557564; font-size:12px; font-weight:600; letter-spacing:.16em; margin:0 0 12px; }
    .al-hero h1 { font-size:clamp(30px,4.5vw,44px); line-height:1.3; font-weight:750; margin:0 0 16px; padding:0; }
    .al-hero h1 span { color:#32735b; }
    .al-hero p.al-intro { font-size:15px; line-height:1.8; color:#627166; margin:0; max-width:490px; }
    .al-art { height:180px; position:relative; overflow:hidden; }
    .al-art .arch { position:absolute; width:114px; height:152px; right:38px; top:10px; background:#b8ccae; border-radius:70px 70px 5px 5px; transform:rotate(12deg); }
    .al-art .sheet { position:absolute; left:5px; top:42px; width:112px; height:126px; background:#fbecd3; border:1px solid #d5bfa0; border-radius:6px; transform:rotate(-12deg); }
    .al-art .sheet:before { content:''; position:absolute; left:18px; top:24px; width:66px; height:3px; background:#bca780; box-shadow:0 14px #d4c3a5,0 28px #d4c3a5; }
    .al-art .circle { position:absolute; right:10px; top:15px; height:59px; width:59px; border-radius:50%; background:#ca7958; }
    .al-art .spark { position:absolute; right:18px; bottom:4px; color:#235b4b; font-size:66px; line-height:1; }
    .al-steps { display:flex; list-style:none; gap:12px; margin:0 0 8px!important; padding:0!important; }
    .al-step { flex:1; display:flex; align-items:center; gap:12px; padding:14px 16px; border-radius:12px; color:#707d71; border:1px solid transparent; }
    .al-step.active { background:#e7eddf; border-color:#d7e1ce; color:#235b4b; }
    .al-step.done { color:#365c46; }
    .al-step-num { flex-shrink:0; width:29px; height:29px; display:grid; place-items:center; border:1px solid #c7d1c3; border-radius:50%; font-size:12px; }
    .al-step.active .al-step-num,.al-step.done .al-step-num { background:#235b4b; color:white; border-color:#235b4b; }
    .al-step-label { font-size:14px; font-weight:600; }
    .al-step-sub { display:block; margin-top:3px; font-size:11px; font-weight:400; }
    .al-footer { color:#6c776b; font-size:12px; line-height:1.8; padding:22px 5px 0; }
    @media(max-width:640px) {
        [data-testid="stMainBlockContainer"] { padding:3.3rem 1rem 2rem; }
        .al-masthead { padding-bottom:14px; }
        .al-brand { font-size:20px; }
        .al-location { font-size:10px; letter-spacing:.04em; }
        .al-hero { grid-template-columns:1fr; padding:24px 0 18px; gap:0; }
        .al-art { display:none; }
        .al-hero h1 { font-size:32px; }
        .al-hero p.al-intro { font-size:14px; }
        .al-steps { gap:4px; }
        .al-step { padding:10px 5px; flex-direction:column; gap:7px; text-align:center; }
        .al-step-label { font-size:12px; }
        .al-step-sub { display:none; }
        .st-key-intake_card { padding:20px 16px; border-radius:16px; }
        h2 { font-size:1.35rem!important; }
    }
    </style>
    <div class="al-masthead"><div class="al-brand"><span class="al-mark" aria-hidden="true">↗</span>ArtLaunch</div><span class="al-location">艺术资助 · SINGAPORE</span></div>
    <section class="al-hero">
      <div><p class="al-eyebrow">给创作一个开始，也给计划一个方向</p>
      <h1>让好作品，<br><span>找到下一步。</span></h1>
      <p class="al-intro">寻找适合你的新加坡艺术资助。<br>从项目情况出发，一步步厘清申请条件、材料与时间安排。</p></div>
      <div class="al-art" aria-hidden="true"><div class="arch"></div><div class="sheet"></div><div class="circle"></div><div class="spark">✳</div></div>
    </section>
    """)
    if st.session_state.get("guided_step", 0) > 0:
        st.html("<style>.al-hero { display:none; }</style>")


def step_navigation(step):
    labels = [("项目基本情况", "介绍你的创作"), ("申请人情况", "核对适用条件"), ("匹配与准备", "找到下一步行动")]
    items = []
    for index, (label, subtitle) in enumerate(labels):
        state = "active" if index == step else "done" if index < step else ""
        number = "✓" if index < step else f"0{index + 1}"
        current = ' aria-current="step"' if index == step else ""
        items.append(f'<li class="al-step {state}"{current}><span class="al-step-num">{number}</span><span class="al-step-label">{label}<span class="al-step-sub">{subtitle}</span></span></li>')
    st.html('<nav aria-label="填写进度"><ol class="al-steps">' + "".join(items) + '</ol></nav>')


def page_footer():
    st.html('<footer class="al-footer">ArtLaunch · 艺术资助申请前自查与准备工具<br>目前覆盖两项 NAC 资助的部分规则；最终申请资格以官方指南与 NAC 审核为准。</footer>')
