"""Offline contract/UI tests. Mock responses do not measure model accuracy."""
from datetime import date
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from streamlit.testing.v1 import AppTest

from intake import LABELS, TAGS
from llm_intake import (configuration, call_model, extract_project, validate_response,
                        ModelUnavailable)


TODAY = date(2026, 12, 2)
IDEA = ("这次用没注册的剧团名义申请，六个伙伴里四位拿新加坡护照。"
        "我们预计一共花五千新币。打算2026年12月10日递交申请，"
        "2027年4月15日在新加坡首次公开上演原创戏剧。既不是学校办的，也不是课程作业。")


def response(**fields):
    def unknown():
        return dict(status="unknown", value=None, quote="", reason="未说明，请确认。")
    data = {"fields": {k: unknown() for k in LABELS}, "tags": {k: unknown() for k in TAGS}}
    for k, (value, quote) in fields.items():
        data["fields"][k] = dict(status="known", value=value, quote=quote, reason="原文明确。")
    return data


def paraphrased():
    return response(stage=("公开呈现", "首次公开上演原创戏剧"),
                    kind=("collective", "这次用没注册的剧团名义申请"),
                    majority=("是", "六个伙伴里四位拿新加坡护照"),
                    budget=(5000, "我们预计一共花五千新币"),
                    submit=("2026-12-10", "2026年12月10日递交申请"),
                    event=("2027-04-15", "2027年4月15日在新加坡首次公开上演原创戏剧"),
                    local=("是", "在新加坡首次公开上演原创戏剧"),
                    school=("否", "既不是学校办的，也不是课程作业"))


class ModelIntakeTests(unittest.TestCase):
    def setUp(self):
        from datetime import datetime
        class FixedClock(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 12, 2, 12, tzinfo=tz)
        clock = patch("datetime.datetime", FixedClock)
        clock.start()
        self.addCleanup(clock.stop)

    def test_paraphrase_contract_and_original_evidence(self):
        result = validate_response(paraphrased(), IDEA, TODAY)
        self.assertEqual(result.facts["budget"][0], 5000)
        self.assertEqual(result.facts["majority"][0], "是")
        self.assertEqual(result.facts["event"][0], date(2027, 4, 15))
        self.assertTrue(all(quote in IDEA for _, quote in result.facts.values()))
        self.assertNotIn("citizen", result.facts)
        self.assertEqual(result.tags, [])

    def test_unknown_ambiguous_and_conflicting_claims_stay_empty(self):
        data = response(event=("2027-04-15", "明年四月中旬"),
                        majority=("是", "6名成员中3人是新加坡公民或永久居民"))
        result = validate_response(data, "明年四月中旬。6名成员中3人是新加坡公民或永久居民。", TODAY)
        self.assertNotIn("event", result.facts)
        self.assertNotIn("majority", result.facts)
        data["fields"]["event"] = dict(status="uncertain", value=None, quote="两天都可能", reason="请确定具体日期。")
        self.assertNotIn("event", validate_response(data, "两天都可能", TODAY).facts)
        for quote in ["2027年4月", "April 2027", "4月15日", "明年四月中旬"]:
            data = response(event=("2027-04-15", quote))
            self.assertNotIn("event", validate_response(data, quote, TODAY).facts)
        for quote in ["明年四月十五日", "April 15, 2027", "15 April 2027", "2027-04-15"]:
            data = response(event=("2027-04-15", quote))
            self.assertEqual(validate_response(data, quote, TODAY).facts["event"][0], date(2027, 4, 15))

    def test_invalid_values_evidence_and_unrequested_keys_rejected(self):
        data = response(budget=(-10, "预算为负"), school=("no", "学校"),
                        event=("2027-02-30", "2027年2月30日"), citizen=("是", "编造的原文"))
        data["fields"]["approval"] = {"value": "通过审核"}
        data["tags"]["first"] = dict(status="known", value=True, quote="编造", reason="")
        self.assertFalse(validate_response(data, "预算为负。学校。2027年2月30日", TODAY).facts)
        self.assertFalse(validate_response(data, "预算为负。学校。2027年2月30日", TODAY).tags)
        with self.assertRaises(ModelUnavailable):
            validate_response([], IDEA, TODAY)

    def test_api_contract_and_refusal(self):
        wire = {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(paraphrased())}}]}
        with patch("llm_intake.urlopen") as open_mock:
            handle = open_mock.return_value.__enter__.return_value
            handle.read.return_value = json.dumps(wire).encode()
            result = call_model(IDEA, TODAY, {"api_key": "test-only", "model": "gpt-4o-mini"})
            self.assertEqual(result, paraphrased())
            request = open_mock.call_args.args[0]
            body = json.loads(request.data)
            self.assertTrue(body["response_format"]["json_schema"]["strict"])
            self.assertFalse(body["store"])
            self.assertEqual(json.loads(body["messages"][1]["content"])["description"], IDEA)
            self.assertEqual(open_mock.call_args.kwargs["timeout"], 40)
            wire["choices"][0]["message"] = {"refusal": "refused", "content": None}
            handle.read.return_value = json.dumps(wire).encode()
            with self.assertRaises(ModelUnavailable):
                call_model(IDEA, TODAY, {"api_key": "test-only", "model": "gpt-4o-mini"})

    def test_missing_key_timeout_http_error_and_malformed_output(self):
        with patch("llm_intake.call_model") as model:
            result = extract_project(IDEA, TODAY, {"api_key": ""})
            self.assertEqual(result.mode, "rules")
            model.assert_not_called()
        for error in [TimeoutError(), HTTPError("https://api.openai.com", 401, "secret-body", {}, None)]:
            with patch("llm_intake.urlopen", side_effect=error):
                result = extract_project(IDEA, TODAY, {"api_key": "never-show-key", "model": "gpt-4o-mini"})
                self.assertEqual(result.mode, "fallback")
                self.assertNotIn("never-show-key", result.notice)
                self.assertNotIn("secret-body", result.notice)
        with patch("llm_intake.call_model", return_value={"unexpected": True}):
            self.assertEqual(extract_project(IDEA, TODAY, {"api_key": "test"}).mode, "fallback")
        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(configuration({"OPENAI_API_KEY": "test-secret"})["api_key"], "test-secret")

    def test_ui_followup_overrides_without_another_model_call(self):
        data = paraphrased()
        data["fields"]["majority"] = dict(status="uncertain", value=None, quote="", reason="请确认成员身份比例。")
        with patch("description_form.configuration", return_value={"api_key": "test", "model": "gpt-4o-mini"}), \
             patch("llm_intake.call_model", return_value=data) as model:
            app = AppTest.from_file(str(Path(__file__).with_name("app.py"))).run()
            app.text_area[0].input(IDEA)
            app.button[0].click().run()
            self.assertFalse(app.exception)
            self.assertEqual(next(w for w in app.number_input if w.label == LABELS["budget"]).value, 5000)
            self.assertTrue(any("还需要你确认" == h.value for h in app.subheader))
            next(w for w in app.selectbox if w.label == "补充回答").select("是").run()
            next(w for w in app.button if w.label == "确认并继续").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(next(w for w in app.selectbox if w.label == LABELS["majority"]).value, "是")
            self.assertFalse(any("还需要你确认" == h.value for h in app.subheader))
            self.assertTrue(any("可准备申请" in e.label for e in app.expander))
            next(w for w in app.selectbox if w.label == LABELS["majority"]).select("否").run()
            self.assertTrue(any("条件不符" in e.label for e in app.expander))
            self.assertEqual(model.call_count, 1)


if __name__ == "__main__":
    unittest.main()
