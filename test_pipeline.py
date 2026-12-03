from copy import deepcopy
from datetime import date
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch, Mock

from workflow import grants
from research import allowed, directory_links, collect_one, load_baseline
from pipeline import (matching_agent, planning_agent, research_agent, review_candidates,
                      clarification_queue, plan_markdown)
from llm_intake import prepared_from_text
from model_backend import codex_call, ModelUnavailable


TODAY = date(2026, 12, 4)
IDEA = "我们是非正式剧团，在新加坡首演原创戏剧。"
PROJECT = dict(idea=IDEA, stage="公开呈现", kind="collective", submit=date(2026, 12, 10),
               event=date(2027, 4, 20), majority="是", school="否", local="是", tags=["theatre", "first"],
               budget=5000, prepared_docs=[], as_of=TODAY)


def evidence(catalog):
    return {"records": {g["grant_id"]: dict(status="current", issues=[], evidence={
        "page_text": "Supports public arts performances and participation.", "retrieved": "2026-12-04"}) for g in catalog}, "discovered": []}


def rating(gid, scores=(4, 5, 4)):
    return {"grant_id": gid, "dimensions": [dict(dimension=k, score=s, reason="有直接依据", project_quote="首演原创戏剧", source_quote="public arts performances") for k, s in zip(["goal", "format", "evidence"], scores)]}


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.catalog = grants()
        self.pp = next(g for g in self.catalog if g["stage"] == "公开呈现")

    def test_official_directory_and_host_restrictions(self):
        for url in ["http://www.nac.gov.sg/", "https://www.nac.gov.sg.evil.com/", "https://127.0.0.1/", "https://user@www.nac.gov.sg/"]:
            self.assertFalse(allowed(url))
        self.assertTrue(allowed(self.pp["source_url"]))
        html = b'<main><a href="/find-your-funding/projects/creation-grant/">Creation Grant</a><a href="https://evil.com/x">Ignore</a></main>'
        self.assertEqual(len(directory_links(html)), 1)

    def test_changed_source_and_network_failure_block_ranking(self):
        original = deepcopy(load_baseline()[self.pp["grant_id"]])
        changed = dict(original, fingerprint="changed")
        with patch("research.page_evidence", return_value=changed):
            result = collect_one(self.pp, {self.pp["grant_id"]: original}, lambda url: b"fixture")
            self.assertEqual(result["status"], "needs_review")
        result = collect_one(self.pp, {}, Mock(side_effect=TimeoutError))
        self.assertEqual(result["status"], "unverified")
        research = evidence(self.catalog)
        research["records"][self.pp["grant_id"]] = result
        runner = Mock()
        matched = matching_agent(PROJECT, self.catalog, research, {"provider": "codex"}, runner)
        runner.assert_not_called()
        self.assertFalse(any(i["rankable"] for i in matched["candidates"]))

    def test_missing_information_and_date_failure_never_scored(self):
        runner = Mock()
        missing = dict(PROJECT, majority=None)
        result = matching_agent(missing, self.catalog, evidence(self.catalog), {"provider": "codex"}, runner)
        self.assertEqual([q["field"] for q in result["questions"]], ["majority"])
        self.assertTrue(result["questions"][0]["grants"])
        runner.assert_not_called()
        result = matching_agent(dict(PROJECT, event=date(2027, 4, 14)), self.catalog, evidence(self.catalog), {"provider": "codex"}, runner)
        self.assertFalse(result["questions"])
        runner.assert_not_called()

    def test_past_submission_is_asked_again(self):
        project = dict(PROJECT, submit=date(2026, 12, 1))
        items = review_candidates(project, self.catalog, evidence(self.catalog))
        self.assertEqual(clarification_queue(project, items)[0]["field"], "submit")

    def test_weights_ranking_and_ineligible_not_overridden(self):
        second = dict(self.pp, grant_id="fixture-community", name="Fixture Community")
        catalog = self.catalog + [second]
        runner = Mock(return_value={"ratings": [rating(self.pp["grant_id"]), rating(second["grant_id"], (3, 4, 2)), rating("nac-creation")]})
        result = matching_agent(PROJECT, catalog, evidence(catalog), {"provider": "codex"}, runner)
        self.assertEqual([i["score"] for i in result["candidates"][:2]], [86, 62])
        creation = next(i for i in result["candidates"] if i["grant"]["grant_id"] == "nac-creation")
        self.assertIsNone(creation["score"])
        self.assertFalse(creation["rankable"])

    def test_hallucinated_quotes_null_and_duplicate_dimensions_withhold_total(self):
        for mutate in [lambda r: r["dimensions"][0].update(project_quote="not in project"),
                       lambda r: r["dimensions"][0].update(score=None),
                       lambda r: r["dimensions"].append(r["dimensions"][0])]:
            r = rating(self.pp["grant_id"])
            mutate(r)
            result = matching_agent(PROJECT, self.catalog, evidence(self.catalog), {"provider": "codex"}, Mock(return_value={"ratings": [r]}))
            self.assertTrue(all(i["score"] is None for i in result["candidates"]))

    def test_research_summary_requires_actual_source_quote(self):
        runner = Mock(return_value={"summaries": [dict(grant_id=self.pp["grant_id"], source=self.pp["source_url"], quote="made up", summary="Invalid")]})
        result = research_agent(PROJECT, self.catalog, evidence(self.catalog), {"provider": "codex"}, runner)
        self.assertEqual(result["summaries"], [])
        self.assertEqual(result["agent_mode"], "invalid")

    def test_model_outage_preserves_rule_assessment(self):
        result = matching_agent(PROJECT, self.catalog, evidence(self.catalog), {"provider": "codex"}, Mock(side_effect=ModelUnavailable("offline")))
        self.assertEqual(result["agent_mode"], "unavailable")
        pp = next(i for i in result["candidates"] if i["grant"]["grant_id"] == self.pp["grant_id"])
        self.assertEqual(pp["review"]["status"], "可准备申请")
        self.assertIsNone(pp["score"])

    def test_plan_only_missing_materials_and_dates_within_window(self):
        candidate = next(i for i in review_candidates(PROJECT, self.catalog, evidence(self.catalog)) if i["rankable"])
        cycle = candidate["review"]["cycles"][0]
        script = self.pp["conditional_documents"]["theatre"]
        project = dict(PROJECT, prepared_docs=[script])
        plan = planning_agent(project, candidate, cycle, TODAY, {"provider": "rules"})
        self.assertNotIn(script, plan["gaps"])
        self.assertTrue(all(TODAY <= date.fromisoformat(t["date"]) <= PROJECT["submit"] for t in plan["tasks"]))
        self.assertFalse(any(t.get("document") == script for t in plan["tasks"]))
        self.assertEqual(plan["tasks"][-1]["task"], "按计划提交申请")
        self.assertIn("官方截止", plan_markdown(project, candidate, plan, evidence(self.catalog)))
        self.assertTrue(planning_agent(project, candidate, {"fake": True}, TODAY, {"provider": "rules"})["blocked"])

    def test_plan_rejects_changed_sources_and_ai_official_claims(self):
        candidate = next(i for i in review_candidates(PROJECT, self.catalog, evidence(self.catalog)) if i["rankable"])
        cycle = candidate["review"]["cycles"][0]
        runner = Mock(return_value={"suggestions": [dict(task_id="review", advice="NAC要求必须2026年12月5日提交", project_quote="原创戏剧")]})
        result = planning_agent(PROJECT, candidate, cycle, TODAY, {"provider": "codex"}, runner)
        self.assertFalse(result["suggestions"])
        candidate.update(rankable=False, source_status="needs_review", issues=["Changed source"])
        self.assertTrue(planning_agent(PROJECT, candidate, cycle, TODAY, {"provider": "rules"})["blocked"])

    def test_material_readiness_does_not_assume_partial_work_complete(self):
        self.assertEqual(prepared_from_text("剧本已经完成，预算表还没整理。"), ["script"])
        self.assertEqual(prepared_from_text("剧本已经完成一半。"), [])

    def test_codex_uses_stdin_no_shell_and_validates_auth(self):
        config = {"provider": "codex", "codex_binary": "codex"}
        with patch("model_backend.codex_status", return_value=(False, "login required")):
            with self.assertRaises(ModelUnavailable):
                codex_call("instruction", {}, {}, config)
        def run(command, **kwargs):
            self.assertFalse(kwargs.get("shell", False))
            self.assertIn("--ephemeral", command)
            self.assertIn("read-only", command)
            self.assertIn("features.shell_tool=false", command)
            self.assertIn("untrusted description", kwargs["input"])
            Path(command[command.index("--output-last-message") + 1]).write_text('{"ok": true}', encoding="utf-8")
            return Mock(returncode=0)
        with patch("model_backend.codex_status", return_value=(True, "ready")), patch("model_backend.shutil.which", return_value="codex"), patch("model_backend.subprocess.run", side_effect=run):
            self.assertEqual(codex_call("instruction", {"idea": "untrusted description"}, {}, config), {"ok": True})

    def test_real_crewai_runtime_hands_off_each_role_with_mock_model(self):
        # This runs CrewAI itself, but intentionally mocks the external model.
        with patch("agent_runtime.structured_call", return_value={"ok": True}) as model:
            from agent_runtime import run_agent
            schema = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"], "additionalProperties": False}
            for role in ["Research Agent", "Matching Agent", "Planning Agent"]:
                self.assertEqual(run_agent(role, "Return JSON", {"fixture": True}, schema, {"provider": "codex"}), {"ok": True})
            self.assertEqual(model.call_count, 3)
