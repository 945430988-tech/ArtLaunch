from datetime import date, datetime
from pathlib import Path
import unittest

from streamlit.testing.v1 import AppTest

from matching import SINGAPORE_TIME


class DemoTests(unittest.TestCase):
    def run_project(self, idea, stage, when):
        app = AppTest.from_file(str(Path(__file__).with_name("app.py"))).run()
        app.toggle[0].set_value(True).run()
        app.text_area[0].input(idea)
        app.radio[0].set_value(stage).run()
        app.selectbox[0].select("非正式艺术团体").run()
        app.date_input[0].set_value(date(2026, 12, 1))
        app.date_input[1].set_value(when)
        for field in app.selectbox[1:]:
            field.select("否" if "学校" in field.label else "是")
        app.button[0].click().run()
        self.assertFalse(app.exception)
        next(b for b in app.button if b.label == "检索官网并分析匹配").click().run()
        self.assertFalse(app.exception)
        return app

    def setUp(self):
        # Freeze the app's SGT clock so archived rounds remain reproducible.
        from unittest.mock import patch
        class DemoClock(datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime(2026, 11, 11, 12, tzinfo=SINGAPORE_TIME)
        clock = patch("datetime.datetime", DemoClock)
        clock.start()
        self.addCleanup(clock.stop)
        from research import load_baseline
        baseline = load_baseline()
        research = patch("workspace_ui.obtain_research", return_value={"records": {gid: dict(status="current", issues=[], evidence=e) for gid, e in baseline.items()}, "discovered": [], "retrieved": "test"})
        research.start()
        self.addCleanup(research.stop)

    def test_public_show(self):
        app = self.run_project("把已完成的戏剧带到社区公演", "公开呈现", date(2027, 4, 15))
        self.assertTrue(any("可准备申请" in e.label for e in app.expander))
        self.assertEqual(len(app.get("download_button")), 2)
        self.assertTrue(any("官方截止（新加坡时间）：2026-12-15" in m.value for m in app.markdown))

    def test_creation(self):
        app = self.run_project("开发新的原创剧本", "创作开发", date(2027, 4, 15))
        self.assertTrue(any("等待新轮次" in e.label for e in app.expander))
        self.assertTrue(any("至少两份" in c.label for c in app.checkbox))
        self.assertFalse(any("官方截止：" in m.value for m in app.markdown))
        self.assertEqual(len(app.get("download_button")), 2)

    def test_show_too_early(self):
        app = self.run_project("社区展演", "公开呈现", date(2027, 4, 14))
        self.assertTrue(any("日期不符" in e.label for e in app.expander))
        self.assertTrue(any("早于" in m.value and "2027-04-15" in m.value for m in app.markdown))
        self.assertEqual(len(app.get("download_button")), 2)

    def test_only_changed_answer_changes_its_review_row(self):
        app = self.run_project("首次申请的非正式剧团在社区公开演出", "公开呈现", date(2027, 4, 15))
        next(w for w in app.checkbox if w.label == "项目包含戏剧或文学作品").check()
        next(w for w in app.checkbox if w.label == "这是首次申请，或 NAC 已要求提供作品样本").check().run()
        app.button[0].click().run()
        for w in app.checkbox:
            if w.key and "prepared_" in w.key:
                w.check()
        app.run()
        self.assertFalse(app.exception)
        def visible_rows(prefix):
            table = next(m.value for m in app.markdown if m.value.startswith("| " + prefix))
            return {parts[0]: parts[1:] for row in table.splitlines()[2:]
                    if (parts := [cell.strip() for cell in row.strip("|").split("|")])}
        baseline = visible_rows("审核项")
        def prepared_values():
            return {w.label: w.value for w in app.checkbox if w.key and "prepared_" in w.key}
        docs = prepared_values()
        self.assertEqual(len(docs), 5)
        self.assertTrue(all(docs.values()))
        self.assertTrue(all(r[0] == "符合" for r in baseline.values()))
        for day, majority, label, expected, overall in [
            (14, "是", "首场公开活动", "不符合", "日期不符"),
            (15, "待确认", "团体成员是否过半为公民或永久居民", "信息不足", "需补充信息"),
        ]:
            app.date_input[1].set_value(date(2027, 4, day))
            next(f for f in app.selectbox if "过半" in f.label).select(majority)
            app.button[0].click().run()
            self.assertFalse(app.exception)
            current = visible_rows("审核项")
            self.assertEqual({k for k in baseline if current[k] != baseline[k]}, {label})
            self.assertEqual(current[label][0], expected)
            self.assertEqual(prepared_values(), docs)
            self.assertTrue(any(overall in e.label for e in app.expander))


if __name__ == "__main__":
    unittest.main()
