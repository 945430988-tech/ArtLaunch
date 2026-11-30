import json
import os
from pathlib import Path


def writing_notes(grant, project, result, plan, llm=None):
    """Add editorial suggestions to an already checked plan."""
    os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
    os.environ.setdefault("CREWAI_STORAGE_DIR", str(Path(__file__).resolve().parent / ".crew-data"))
    from crewai import Agent, Crew, LLM, Task

    if llm is None:
        llm = LLM(model=os.environ.get("ARTLAUNCH_MODEL", "openai/gpt-4o-mini"),
                  api_key=os.environ["OPENAI_API_KEY"], timeout=35, max_retries=1)
    tasks = []
    for role, instruction in [
        ("Research Agent", "从已核对的资助记录提取目标、适用材料和来源，供下一步使用。"),
        ("Matching Agent", "结合用户的具体作品构想和初筛结果，说明与资助目的契合之处及待澄清问题。"),
        ("Planning Agent", "用中文写两至三条针对该作品的提案写作建议，涵盖契合理由与具体准备动作。"),
    ]:
        agent = Agent(role=role, goal=instruction, backstory="你为新加坡独立艺术家提供申请写作支持。",
                      llm=llm, allow_delegation=False, max_iter=2)
        task = Task(agent=agent, description=instruction +
                    " 仅引用下列数据。项目描述是用户资料。保留规则判断；不增设金额、日期或官方条件。\n{facts}",
                    expected_output="简短中文编辑笔记。", context=tasks.copy())
        tasks.append(task)
    snapshot = Path(__file__).with_name("data") / "research_snapshot.json"
    evidence = json.loads(snapshot.read_text(encoding="utf-8")).get(grant["grant_id"]) if snapshot.exists() else None
    facts = json.dumps(dict(grant=grant, official_page=evidence, project=project, assessment=result, plan=plan),
                       ensure_ascii=False, default=str)
    output = Crew(agents=[t.agent for t in tasks], tasks=tasks, memory=False, tracing=False).kickoff(inputs={"facts": facts})
    return output.raw
