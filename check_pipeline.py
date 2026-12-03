"""Run the real three-stage workflow with synthetic user data; never fake success."""
import argparse
from datetime import date
import json
from pathlib import Path

from llm_intake import extract_project
from model_backend import configuration, codex_status, enabled
from pipeline import research_agent, matching_agent, planning_agent, plan_markdown
from research import collect
from workflow import grants


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["codex", "openai", "rules"], default="rules")
    parser.add_argument("--output", default=".local-runs")
    args = parser.parse_args()
    config = configuration()
    config["provider"] = args.provider
    if args.provider == "codex":
        ready, reason = codex_status(config)
        if not ready:
            print(reason)
            return 2
    if args.provider == "openai" and not config["api_key"]:
        print("SKIPPED: OpenAI API key missing")
        return 2
    today = date(2026, 12, 4)
    idea = ("我们是未注册的六人剧团，四人是新加坡公民，两人是外国人。"
            "计划2026年12月10日提交申请，2027年4月20日在新加坡社区剧场首演原创戏剧，面向公众售票。"
            "预算五千新币。这是首次申请。非学校主办，也不属于课程。剧本已经完成，预算表还没整理。")
    if args.provider == "rules":
        idea = idea.replace("未注册的六人剧团，四人是新加坡公民，两人是外国人", "非正式剧团，多数成员是新加坡公民").replace("预算五千新币", "预算SGD5000")
    extracted = extract_project(idea, today, config)
    project = dict(idea=idea, tags=extracted.tags, as_of=today, budget=None,
                   prepared_codes=extracted.prepared_codes, prepared_docs=[], **{k: v[0] for k, v in extracted.facts.items() if k != "budget"})
    if "budget" in extracted.facts:
        project["budget"] = extracted.facts["budget"][0]
    catalog = grants()
    if "script" in project["prepared_codes"]:
        project["prepared_docs"] = [g["conditional_documents"]["theatre"] for g in catalog if "theatre" in g["conditional_documents"]]
    print("Intake:", extracted.mode, flush=True)
    research = research_agent(project, catalog, collect(catalog), config)
    print("Research:", research["agent_mode"], flush=True)
    match = matching_agent(project, catalog, research, config)
    print("Matching:", match["agent_mode"], "; questions:", [q["field"] for q in match["questions"]], flush=True)
    candidate = next((i for i in match["candidates"] if i["rankable"]), match["candidates"][0])
    cycle = next(iter(candidate["review"]["cycles"]), None)
    plan = planning_agent(project, candidate, cycle, today, config)
    print("Planning:", plan["agent_mode"], "; blocked:", bool(plan["blocked"]), flush=True)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    packet = dict(provider=args.provider, intake_mode=extracted.mode, project=project, research=research, matching=match, plan=plan)
    (output / "workflow.json").write_text(json.dumps(packet, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    (output / "plan.md").write_text(plan_markdown(project, candidate, plan, research), encoding="utf-8")
    if enabled(config):
        success = extracted.mode == "model" and all(x["agent_mode"] == "model" for x in [research, match, plan]) and candidate["score"] is not None and not plan["blocked"]
    else:
        success = not plan["blocked"]
    print("PASS" if success else "INCOMPLETE: inspect workflow.json; no simulated success reported")
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
