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

    def test_missing_project_fields_are_listed_together_before_advancing(self):
        with patch("guided_form.extract_project") as model, patch("workspace_ui.obtain_research") as research:
            app = new_app()
            click(app, "下一步：申请人情况")
            self.assertEqual(app.session_state["guided_step"], 0)
            warning = " ".join(w.value for w in app.warning)
            for label in ("艺术类型", "资助阶段", "计划提交申请日期"):
                self.assertIn(label, warning)
            self.assertFalse(any(b.label == "检索官网并分析匹配" for b in app.button))
            model.assert_not_called()
            research.assert_not_called()

    def test_complete_form_reaches_results_with_no_more_input(self):
        app = form_project()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["guided_step"], 2)
        self.assertFalse(app.date_input)
        self.assertFalse(app.number_input)
        self.assertFalse(app.checkbox)
        self.assertFalse(app.selectbox)
        self.assertFalse(any(h.value == "匹配结果" for h in app.header))
        self.assertIsNone(app.session_state["guided_draft"].get("budget"))
        click(app, "检索官网并分析匹配")
        self.assertFalse(app.exception)
        self.assertTrue(any("可准备申请" in e.label for e in app.expander))
        self.assertFalse(any("尚需确认" in m.value for m in app.markdown))
        self.assertFalse(app.checkbox)
        self.assertEqual(len(app.get("download_button")), 2)
        self.assertTrue(any("你的计划提交日：2026-12-10" in m.value for m in app.markdown))
        app.run()
        self.assertTrue(any(h.value == "匹配结果" for h in app.header))

    def test_missing_identity_and_material_answers_are_batched(self):
        app = form_project()
        click(app, "修改申请人情况")
        for name in ("majority", "first", "sep"):
            widget(app, "selectbox", name).select(None)
        click(app, "下一步：核对与提交")
        self.assertEqual(app.session_state["guided_step"], 1)
        warning = " ".join(w.value for w in app.warning)
        for label in ("成员身份比例", "作品样本", "自雇人士"):
            self.assertIn(label, warning)
        for name in ("majority", "first", "sep"):
            widget(app, "selectbox", name).select("是")
        click(app, "下一步：核对与提交")
        click(app, "检索官网并分析匹配")
        self.assertFalse(app.exception)
        self.assertTrue(any("待准备 · " in m.value and "CPF" in m.value for m in app.markdown))
        self.assertTrue(any("待准备 · " in m.value and "作品样本" in m.value for m in app.markdown))

    def test_music_requires_release_date_on_first_step(self):
        app = form_project()
        click(app, "修改项目基本情况")
        widget(app, "multiselect", "art_types").set_value(["音乐录制或专辑发行"]).run()
        self.assertIsNone(widget(app, "date_input", "release").value)
        click(app, "下一步：申请人情况")
        self.assertEqual(app.session_state["guided_step"], 0)
        self.assertTrue(any("作品发行日期" in w.value for w in app.warning))
        widget(app, "date_input", "release").set_value(date(2027, 4, 20))
        click(app, "下一步：申请人情况")
        click(app, "下一步：核对与提交")
        click(app, "检索官网并分析匹配")
        self.assertTrue(any("可准备申请" in e.label for e in app.expander))
        self.assertFalse(any("尚需确认" in m.value for m in app.markdown))

    def test_existing_description_is_preserved(self):
        from streamlit.testing.v1 import AppTest
        from pathlib import Path
        app = AppTest.from_file(str(Path(__file__).with_name("app.py")))
        app.session_state["idea"] = "旧页面里尚未提取的项目想法"
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual(widget(app, "text_area", "description").value, "旧页面里尚未提取的项目想法")

    def test_hidden_identity_and_stage_answers_do_not_leak(self):
        app = form_project()
        click(app, "修改申请人情况")
        widget(app, "selectbox", "kind").select("individual").run()
        self.assertFalse(any(w.key == "guided_field_majority" for w in app.selectbox))
        self.assertIsNone(widget(app, "selectbox", "citizen").value)
        self.assertNotIn("majority", project_from_draft(app.session_state["guided_draft"], TODAY))
        widget(app, "selectbox", "kind").select("collective").run()
        self.assertEqual(widget(app, "selectbox", "majority").value, "是")
        click(app, "上一步：项目基本情况")
        widget(app, "selectbox", "stage").select("创作开发").run()
        project = project_from_draft(app.session_state["guided_draft"], TODAY)
        self.assertNotIn("event", project)
        self.assertNotIn("majority", project)
        self.assertEqual(project["tags"], [])

    def test_school_exclusion_is_submittable_and_explained(self):
        app = form_project()
        click(app, "修改申请人情况")
        widget(app, "selectbox", "school").select("是")
        click(app, "下一步：核对与提交")
        click(app, "检索官网并分析匹配")
        self.assertFalse(app.exception)
        self.assertTrue(any("条件不符" in e.label for e in app.expander))
        self.assertFalse(any("你的计划提交日：" in m.value for m in app.markdown))

    def test_optional_description_edits_do_not_recall_model(self):
        from test_llm_intake import paraphrased, IDEA
        data = paraphrased()
        data["fields"]["majority"] = dict(status="unknown", value=None, quote="", reason="待确认成员构成")
        with patch("guided_form.get_config", return_value={"provider": "openai", "api_key": "test", "model": "test"}), patch("llm_intake.call_model", return_value=data) as model:
            app = new_app()
            next(w for w in app.text_area if w.key == "guided_raw_description").input(IDEA)
            click(app, "识别并填入表单")
            self.assertEqual(widget(app, "date_input", "event").value, date(2027, 4, 15))
            self.assertEqual(widget(app, "number_input", "budget").value, 5000)
            self.assertEqual(list(widget(app, "date_input", "submit").proto.default), ["2026-12-10"])
            self.assertTrue(widget(app, "date_input", "submit").key.endswith("_1"))
            widget(app, "multiselect", "art_types").set_value(["戏剧"])
            widget(app, "date_input", "event").set_value(date(2027, 4, 20))
            click(app, "下一步：申请人情况")
            self.assertIsNone(widget(app, "selectbox", "majority").value)
            widget(app, "selectbox", "majority").select("是")
            widget(app, "selectbox", "first").select("是")
            widget(app, "selectbox", "sep").select("否")
            click(app, "下一步：核对与提交")
            click(app, "检索官网并分析匹配")
            self.assertTrue(any("可准备申请" in e.label for e in app.expander))
            model.assert_called_once()

    def test_dates_remount_and_clear_without_stale_answers(self):
        app = form_project(when=date(2027, 4, 20))
        click(app, "修改项目基本情况")
        event = widget(app, "date_input", "event")
        self.assertEqual(event.value, date(2027, 4, 20))
        self.assertEqual(list(event.proto.default), ["2027-04-20"])
        event.set_value(None).run()
        click(app, "下一步：申请人情况")
        self.assertEqual(app.session_state["guided_step"], 0)
        self.assertIsNone(widget(app, "date_input", "event").value)
        self.assertTrue(any("首场公开活动日期" in w.value for w in app.warning))

    def test_reextract_clears_old_answers(self):
        app = form_project()
        click(app, "修改项目基本情况")
        widget(app, "number_input", "budget").set_value(5000).run()
        with patch("guided_form.extract_project", return_value=IntakeResult({"stage": ("公开呈现", "首演")}, [], mode="model")):
            next(w for w in app.text_area if w.key == "guided_raw_description").input("想首演，其他还没定。")
            click(app, "识别并填入表单")
        self.assertIsNone(widget(app, "date_input", "event").value)
        self.assertIsNone(widget(app, "number_input", "budget").value)
        self.assertIsNone(widget(app, "date_input", "submit").value)
        click(app, "下一步：申请人情况")
        self.assertEqual(app.session_state["guided_step"], 0)

    def test_materials_are_collected_before_submission_and_not_reasked(self):
        app = form_project()
        click(app, "修改申请人情况")
        widget(app, "selectbox", "first").select("是").run()
        next(w for w in app.checkbox if w.label == "完整剧本或手稿").check().run()
        click(app, "上一步：项目基本情况")
        click(app, "下一步：申请人情况")
        self.assertTrue(next(w for w in app.checkbox if w.label == "完整剧本或手稿").value)
        click(app, "下一步：核对与提交")
        click(app, "检索官网并分析匹配")
        self.assertFalse(app.checkbox)
        self.assertTrue(any("✓ 已备齐 · " in m.value and "剧本" in m.value for m in app.markdown))
        tables = " ".join(m.value for m in app.markdown if m.value.startswith("|"))
        self.assertNotIn("准备：戏剧", tables)

    def test_legacy_incomplete_confirmation_is_gated_before_network_calls(self):
        from streamlit.testing.v1 import AppTest
        from pathlib import Path
        with patch("workspace_ui.obtain_research") as research:
            app = AppTest.from_file(str(Path(__file__).with_name("app.py")))
            app.session_state["guided_step"] = 2
            app.session_state["guided_draft"] = {"stage": "公开呈现", "kind": "collective", "tags": []}
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(any("提交前需补齐" in w.value for w in app.warning))
            self.assertFalse(any(b.label == "检索官网并分析匹配" for b in app.button))
            research.assert_not_called()


if __name__ == "__main__":
    unittest.main()
