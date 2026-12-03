"""Helpers for testing the real guided UI without network/model calls."""
from datetime import date
from pathlib import Path
from streamlit.testing.v1 import AppTest


def click(app, label):
    next(w for w in app.button if w.label == label).click().run()
    return app


def widget(app, kind, name):
    return next(w for w in getattr(app, kind) if w.key == "guided_field_" + name)


def new_app():
    return AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=15).run()


def form_project(stage="公开呈现", when=date(2027, 4, 15), description=""):
    app = new_app()
    widget(app, "text_area", "description").input(description)
    widget(app, "selectbox", "stage").select(stage).run()
    widget(app, "multiselect", "art_types").set_value(["戏剧"])
    if stage == "公开呈现":
        widget(app, "selectbox", "local").select("是")
    widget(app, "date_input", "event" if stage == "公开呈现" else "start").set_value(when)
    click(app, "下一步：申请人情况")
    widget(app, "selectbox", "kind").select("collective").run()
    widget(app, "selectbox", "majority" if stage == "公开呈现" else "citizen").select("是")
    if stage == "创作开发":
        widget(app, "selectbox", "record").select("是")
    widget(app, "selectbox", "school").select("否")
    click(app, "下一步：匹配与准备")
    widget(app, "date_input", "submit").set_value(date(2026, 12, 10)).run()
    return app
