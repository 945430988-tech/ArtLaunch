from datetime import date, datetime
import unittest
from unittest.mock import patch

from research import load_baseline
from ui_test_helpers import click, widget, form_project


class DemoTests(unittest.TestCase):
    def run_project(self, idea, stage, when):
        app = form_project(stage, when, idea)
        self.assertFalse(app.exception)
        click(app, "检索官网并分析匹配")
        self.assertFalse(app.exception)
        return app

    def setUp(self):
        class DemoClock(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 12, 4, 12, tzinfo=tz)
        baseline = load_baseline()
        for mocker in [patch("datetime.datetime", DemoClock),
                       patch("workspace_ui.get_config", return_value={"provider": "rules"}),
                       patch("guided_form.get_config", return_value={"provider": "rules"}),
                       patch("workspace_ui.obtain_research", return_value={"records": {gid: dict(status="current", issues=[], evidence=e) for gid, e in baseline.items()}, "discovered": [], "retrieved": "test"})]:
            mocker.start()
            self.addCleanup(mocker.stop)

    def test_public_show(self):
        app = self.run_project("把已完成的戏剧带到社区公演", "公开呈现", date(2027, 4, 15))
        self.assertTrue(any("可准备申请" in e.label for e in app.expander))
        self.assertEqual(len(app.get("download_button")), 2)
        self.assertTrue(any("官方截止（新加坡时间）：2026-12-15" in m.value for m in app.markdown))
        self.assertTrue(any("暂未发现不匹配项" in m.value for m in app.success))
        self.assertFalse(any("已符合的条件" in e.label or "其余核对项" in e.label for e in app.expander))
        self.assertFalse(any(m.value.startswith("| 审核项") for m in app.markdown))
        creation = next(e for e in app.expander if e.label.startswith("Creation Grant"))
        self.assertTrue(any("目前无需为这项资助补填" in c.value for c in creation.caption))
        self.assertFalse(any(m.value.startswith("下一步：") for m in creation.info))

    def test_creation(self):
        app = self.run_project("开发新的原创剧本", "创作开发", date(2027, 4, 15))
        self.assertTrue(any("等待新轮次" in e.label for e in app.expander))
        self.assertTrue(any("至少两份" in c.label for c in app.checkbox))
        self.assertFalse(any("官方截止（新加坡时间）：" in m.value for m in app.markdown))
        self.assertEqual(len(app.get("download_button")), 2)

    def test_show_too_early(self):
        app = self.run_project("社区展演", "公开呈现", date(2027, 4, 14))
        self.assertTrue(any("日期不符" in e.label for e in app.expander))
        self.assertTrue(any("早于" in m.value and "2027-04-15" in m.value for m in app.markdown))
        self.assertEqual(len(app.get("download_button")), 2)

    def test_only_changed_answer_changes_its_review_row(self):
        app = self.run_project("首次申请的非正式剧团在社区公开演出", "公开呈现", date(2027, 4, 15))
        next(w for w in app.checkbox if w.label == "这是首次申请，或 NAC 已要求提供作品样本").check().run()
        for w in app.checkbox:
            if w.key and "prepared_" in w.key:
                w.check()
        app.run()
        def visible_rows():
            from guided_form import project_from_draft
            from workflow import assess, grants
            project = project_from_draft(app.session_state["guided_draft"], date(2026, 12, 4))
            grant = next(g for g in grants() if g["stage"] == "公开呈现")
            return {r["label"]: [r["status"], r["evidence"], r["rule"], r["action"]]
                    for r in assess(grant, project)["review"]}
        def prepared_values():
            return {w.label: w.value for w in app.checkbox if w.key and "prepared_" in w.key}
        baseline, docs = visible_rows(), prepared_values()
        self.assertEqual(len(docs), 5)
        self.assertTrue(all(docs.values()))
        self.assertTrue(all(r[0] == "符合" for r in baseline.values()))
        for day, majority, label, expected, overall in [
            (14, "是", "首场公开活动", "不符合", "日期不符"),
            (15, None, "团体成员是否过半为公民或永久居民", "信息不足", "需补充信息"),
        ]:
            widget(app, "date_input", "event").set_value(date(2027, 4, day)).run()
            click(app, "修改申请人情况")
            widget(app, "selectbox", "majority").select(majority)
            click(app, "下一步：匹配与准备")
            self.assertFalse(app.exception)
            current = visible_rows()
            self.assertEqual({k for k in baseline if current[k] != baseline[k]}, {label})
            self.assertEqual(current[label][0], expected)
            self.assertEqual(prepared_values(), docs)
            self.assertTrue(any(overall in e.label for e in app.expander))


if __name__ == "__main__":
    unittest.main()
