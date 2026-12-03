from datetime import date, datetime
import unittest
from unittest.mock import patch

from guided_form import project_from_draft
from llm_intake import IntakeResult
from research import load_baseline
from ui_test_helpers import click, widget, new_app, form_project


TODAY = date(2026, 12, 4)


class GuidedFormTests(unittest.TestCase):
    def setUp(self):
        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 12, 4, 12, tzinfo=tz)
        baseline = load_baseline()
        for mocker in [patch("datetime.datetime", Clock),
                       patch("workspace_ui.get_config", return_value={"provider": "rules"}),
                       patch("guided_form.get_config", return_value={"provider": "rules"}),
                       patch("workspace_ui.obtain_research", return_value={"records": {gid: dict(status="current", issues=[], evidence=e) for gid, e in baseline.items()}, "discovered": [], "retrieved": "test"})]:
            mocker.start()
            self.addCleanup(mocker.stop)

    def test_default_form_and_unknown_fields_can_browse_without_model(self):
        with patch("guided_form.extract_project") as model:
            app = new_app()
            self.assertFalse(app.exception)
            self.assertFalse(app.toggle)
            self.assertIsNone(widget(app, "selectbox", "stage").value)
            self.assertFalse(app.date_input)
            self.assertFalse(app.number_input)
            click(app, "下一步：申请人情况")
            click(app, "下一步：匹配与准备")
            self.assertFalse(app.exception)
            self.assertEqual(len(app.get("download_button")), 0)
            self.assertFalse(any(h.value == "匹配结果" for h in app.header))
            self.assertTrue(any("尚需确认" in m.value for m in app.markdown))
            self.assertIsNone(widget(app, "date_input", "submit").value)
            model.assert_not_called()

    def test_complete_form_without_narrative_reaches_plan(self):
        app = form_project()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["guided_draft"]["description"], "")
        self.assertIsNone(widget(app, "number_input", "budget").value)
        self.assertFalse(any(h.value == "匹配结果" for h in app.header))
        self.assertFalse(any("prepared_" in (w.key or "") for w in app.checkbox))
        self.assertEqual(len(app.get("download_button")), 0)
        click(app, "检索官网并分析匹配")
        self.assertFalse(app.exception)
        self.assertTrue(any("可准备申请" in e.label for e in app.expander))
        self.assertTrue(any("你的计划提交日：2026-12-10" in m.value for m in app.markdown))
        self.assertEqual(len([w for w in app.checkbox if "prepared_" in (w.key or "")]), 4)
        self.assertEqual(len(app.get("download_button")), 2)
        app.run()
        self.assertTrue(any(h.value == "匹配结果" for h in app.header))

    def test_existing_description_is_preserved_when_loading_new_form(self):
        from streamlit.testing.v1 import AppTest
        from pathlib import Path
        app = AppTest.from_file(str(Path(__file__).with_name("app.py")))
        app.session_state["idea"] = "旧页面里尚未提取的项目想法"
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual(widget(app, "text_area", "description").value, "旧页面里尚未提取的项目想法")
        self.assertEqual(next(w for w in app.text_area if w.key == "guided_raw_description").value, "旧页面里尚未提取的项目想法")

    def test_unknown_dates_and_identity_then_complete_without_losing_answers(self):
        app = form_project(when=None)
        click(app, "修改申请人情况")
        widget(app, "selectbox", "majority").select(None)
        click(app, "下一步：匹配与准备")
        self.assertIsNone(widget(app, "date_input", "event").value)
        self.assertTrue(any("最早可安排在 2027-04-15" in m.value for m in app.markdown))
        click(app, "检索官网并分析匹配")
        self.assertTrue(any("需补充信息" in e.label for e in app.expander))
        widget(app, "date_input", "event").set_value(date(2027, 4, 20)).run()
        click(app, "修改申请人情况")
        widget(app, "selectbox", "majority").select("是")
        click(app, "下一步：匹配与准备")
        self.assertEqual(widget(app, "date_input", "event").value, date(2027, 4, 20))
        self.assertEqual(widget(app, "date_input", "submit").value, date(2026, 12, 10))
        self.assertTrue(any("可准备申请" in e.label for e in app.expander))

    def test_hidden_identity_and_stage_answers_do_not_leak(self):
        app = form_project()
        click(app, "修改申请人情况")
        widget(app, "selectbox", "kind").select("individual").run()
        self.assertFalse(any(w.key == "guided_field_majority" for w in app.selectbox))
        self.assertIsNone(widget(app, "selectbox", "citizen").value)
        project = project_from_draft(app.session_state["guided_draft"], TODAY)
        self.assertNotIn("majority", project)
        widget(app, "selectbox", "kind").select("collective").run()
        self.assertEqual(widget(app, "selectbox", "majority").value, "是")
        click(app, "上一步：项目基本情况")
        widget(app, "selectbox", "stage").select("创作开发").run()
        project = project_from_draft(app.session_state["guided_draft"], TODAY)
        self.assertNotIn("event", project)
        self.assertNotIn("majority", project)
        self.assertEqual(project["tags"], [])

    def test_school_exclusion_remains_blocked(self):
        app = form_project()
        click(app, "修改申请人情况")
        widget(app, "selectbox", "school").select("是")
        click(app, "下一步：匹配与准备")
        click(app, "检索官网并分析匹配")
        self.assertFalse(app.exception)
        self.assertTrue(any("条件不符" in e.label for e in app.expander))
        self.assertFalse(any("你的计划提交日：" in m.value for m in app.markdown))

    def test_optional_description_prefills_and_edits_do_not_recall_model(self):
        from test_llm_intake import paraphrased, IDEA
        data = paraphrased()
        data["fields"]["majority"] = dict(status="unknown", value=None, quote="", reason="待确认成员构成")
        with patch("guided_form.get_config", return_value={"provider": "openai", "api_key": "test", "model": "test"}), patch("llm_intake.call_model", return_value=data) as model:
            app = new_app()
            next(w for w in app.text_area if w.key == "guided_raw_description").input(IDEA)
            click(app, "识别并填入表单")
            self.assertFalse(app.exception)
            self.assertEqual(widget(app, "date_input", "event").value, date(2027, 4, 15))
            widget(app, "date_input", "event").set_value(date(2027, 4, 20))
            click(app, "下一步：申请人情况")
            self.assertIsNone(widget(app, "selectbox", "majority").value)
            widget(app, "selectbox", "majority").select("是")
            click(app, "下一步：匹配与准备")
            self.assertEqual(widget(app, "number_input", "budget").value, 5000)
            self.assertEqual(widget(app, "date_input", "event").value, date(2027, 4, 20))
            click(app, "检索官网并分析匹配")
            self.assertTrue(any("可准备申请" in e.label for e in app.expander))
            model.assert_called_once()

    def test_date_remount_sends_saved_value_to_browser(self):
        app = form_project(when=date(2027, 4, 20))
        event = widget(app, "date_input", "event")
        self.assertEqual(event.value, date(2027, 4, 20))
        self.assertEqual(list(event.proto.default), ["2027-04-20"])
        event.set_value(None).run()
        click(app, "修改项目基本情况")
        event = widget(app, "date_input", "event")
        self.assertIsNone(event.value)
        self.assertEqual(list(event.proto.default), [])

    def test_reextract_replaces_old_facts_instead_of_leaking_them(self):
        app = form_project()
        widget(app, "number_input", "budget").set_value(5000).run()
        click(app, "修改项目基本情况")
        with patch("guided_form.extract_project", return_value=IntakeResult({"stage": ("公开呈现", "首演")}, [], mode="model")):
            next(w for w in app.text_area if w.key == "guided_raw_description").input("想首演，其他还没定。")
            click(app, "识别并填入表单")
        self.assertIsNone(widget(app, "date_input", "event").value)
        click(app, "下一步：申请人情况")
        self.assertIsNone(widget(app, "selectbox", "kind").value)
        click(app, "下一步：匹配与准备")
        self.assertIsNone(widget(app, "number_input", "budget").value)
        self.assertIsNone(widget(app, "date_input", "submit").value)

    def test_material_progress_and_tags_survive_back_navigation(self):
        app = form_project()
        next(w for w in app.checkbox if w.label == "这是首次申请，或 NAC 已要求提供作品样本").check().run()
        click(app, "检索官网并分析匹配")
        next(w for w in app.checkbox if w.label == "完整剧本或手稿").check().run()
        click(app, "修改项目基本情况")
        click(app, "下一步：申请人情况")
        click(app, "下一步：匹配与准备")
        self.assertTrue(next(w for w in app.checkbox if w.label == "完整剧本或手稿").value)
        self.assertTrue(next(w for w in app.checkbox if w.label == "这是首次申请，或 NAC 已要求提供作品样本").value)
        next(w for w in app.checkbox if w.label == "项目包含音乐录制或专辑发行").check().run()
        self.assertIsNone(widget(app, "date_input", "release").value)
        self.assertTrue(any("需补充信息" in e.label for e in app.expander))


if __name__ == "__main__":
    unittest.main()
