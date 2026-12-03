from datetime import date
from pathlib import Path
import unittest

from streamlit.testing.v1 import AppTest

from intake import LABELS, extract, pending
from workflow import assess, grants


TODAY = date(2026, 11, 12)
IDEA = ("我们是非正式剧团，多数成员是新加坡公民，非学校主办，也不属于课程。"
        "计划2026年12月1日提交，2027年4月15日在新加坡社区剧场首演原创戏剧。首次申请。")


def profile(text):
    facts, tags = extract(text, TODAY)
    return dict(idea=text, as_of=TODAY, tags=tags, **{k: v for k, (v, _) in facts.items()})


class IntakeTests(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        import datetime
        class FixedClock(datetime.datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 11, 12, 12, tzinfo=tz)
        clock = patch("datetime.datetime", FixedClock)
        clock.start()
        self.addCleanup(clock.stop)

    def test_negation_conflict_and_partial_school_claim(self):
        for text, key in [
            ("主申请人是新加坡公民。主申请人不是新加坡公民。", "citizen"),
            ("与学校无关。", "school"),
            ("我们不会在2027年4月15日首演。", "event"),
            ("原定2027年4月15日首演。可能2027年4月20日首演。", "event"),
            ("不是4名成员中3人是新加坡公民。", "majority"),
        ]:
            with self.subTest(text=text):
                self.assertNotIn(key, profile(text))
        self.assertNotIn("majority", profile("不过半成员是新加坡公民。"))
        self.assertEqual(profile("不过半成员是新加坡公民或永久居民。")["majority"], "否")
        self.assertEqual(profile("非学校主办，也不属于课程。")["school"], "否")
        self.assertEqual(profile("成员过半是新加坡公民。")["majority"], "是")

    def test_timezones_and_deadline_boundary(self):
        from datetime import datetime, timezone
        from matching import find_matching_cycles
        self.assertEqual(len(find_matching_cycles(datetime(2026,12,15,15,59,tzinfo=timezone.utc), date(2027,4,15))), 1)
        self.assertFalse(find_matching_cycles(datetime(2026,12,15,16,tzinfo=timezone.utc), date(2027,4,15)))

    def test_complete_missing_ambiguous_and_blocked(self):
        catalog = grants()
        for text, questions in [
            (IDEA, []),
            (IDEA.replace("多数成员是新加坡公民，", ""), ["majority"]),
            (IDEA.replace("2027年4月15日", "明年四月中旬"), ["event"]),
            (IDEA.replace("多数成员是新加坡公民，", "").replace("4月15日", "4月14日"), []),
            ("我们想开始创作一部新剧本。", []),
        ]:
            with self.subTest(text=text):
                self.assertEqual(pending(profile(text), catalog, TODAY), questions)
        self.assertEqual(profile(IDEA)["event"], date(2027, 4, 15))
        self.assertNotIn("majority", profile("我们在新加坡公演，成员身份不确定。"))
        self.assertNotIn("stage", profile("我们不是要公演。"))
        self.assertNotIn("event", profile("可能2027年4月15日首演。"))
        self.assertNotIn("majority", profile("4名成员中2人是新加坡公民"))
        self.assertNotIn("majority", profile("4名成员中2人是新加坡永久居民"))
        self.assertEqual(profile("4名成员中2人是新加坡公民或永久居民")["majority"], "否")
        self.assertEqual(profile("4名成员中3人是新加坡公民")["majority"], "是")

    def test_answer_one_question_in_browser(self):
        app = AppTest.from_file(str(Path(__file__).with_name("app.py"))).run()
        app.text_area[0].input(IDEA.replace("多数成员是新加坡公民，", ""))
        app.button[0].click().run()
        self.assertFalse(app.exception)
        majority = next(w for w in app.selectbox if w.label == LABELS["majority"])
        self.assertIsNone(majority.value)
        self.assertTrue(any("待确认字段：" in w.value and LABELS["majority"] in w.value for w in app.info))
        self.assertEqual(next(w for w in app.date_input if w.label == LABELS["event"]).value, date(2027, 4, 15))
        self.assertTrue(any("需补充信息" in e.label for e in app.expander))
        majority.select("是").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("可准备申请" in e.label for e in app.expander))
        self.assertEqual(len(app.get("download_button")), 2)

    def test_fixed_fields_edit_clear_and_reextract(self):
        app = AppTest.from_file(str(Path(__file__).with_name("app.py"))).run()
        app.text_area[0].input(IDEA + "预算SGD5000。")
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(next(w for w in app.number_input if w.label == LABELS["budget"]).value, 5000)
        next(w for w in app.date_input if w.label == LABELS["event"]).set_value(date(2027, 4, 14)).run()
        self.assertTrue(any("日期不符" in e.label for e in app.expander))
        next(w for w in app.date_input if w.label == LABELS["event"]).set_value(None).run()
        self.assertFalse(app.exception)
        self.assertTrue(any("需补充信息" in e.label for e in app.expander))
        next(w for w in app.selectbox if w.label == LABELS["kind"]).select("individual").run()
        self.assertIsNone(next(w for w in app.selectbox if w.label == LABELS["citizen"]).value)
        self.assertFalse(any(w.label == LABELS["majority"] for w in app.selectbox))
        next(w for w in app.selectbox if w.label == LABELS["kind"]).select("collective").run()
        self.assertEqual(next(w for w in app.selectbox if w.label == LABELS["majority"]).value, "是")
        self.assertIsNone(next(w for w in app.date_input if w.label == LABELS["event"]).value)
        app.text_area[0].input(IDEA.replace("多数成员是新加坡公民，", "").replace("2027年4月15日", "明年四月中旬"))
        app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertIsNone(next(w for w in app.date_input if w.label == LABELS["event"]).value)
        self.assertIsNone(next(w for w in app.selectbox if w.label == LABELS["majority"]).value)
        self.assertIsNone(next(w for w in app.number_input if w.label == LABELS["budget"]).value)

    def test_skipped_submission_date_is_not_a_confirmed_cycle(self):
        draft = profile(IDEA.replace("计划2026年12月1日提交，", ""))
        self.assertEqual(pending(draft, grants(), TODAY), ["submit"])
        pp = next(g for g in grants() if g["stage"] == "公开呈现")
        result = assess(pp, draft)
        self.assertEqual(result["status"], "需补充信息")
        self.assertFalse(result["cycles"])
