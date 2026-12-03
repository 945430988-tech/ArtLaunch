"""CrewAI agents with bounded structured providers, no delegation or memory."""
import json
import os
from pathlib import Path
from typing import Any

from model_backend import ModelUnavailable, structured_call


def run_agent(role, instruction, packet, schema, config):
    os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
    os.environ.setdefault("OTEL_SDK_DISABLED", "true")
    os.environ.setdefault("CREWAI_STORAGE_DIR", str(Path(__file__).with_name(".crew-data")))
    from crewai import Agent, BaseLLM, Crew, Task
    from pydantic import Field

    class StructuredProvider(BaseLLM):
        backend: dict = Field(default_factory=dict, exclude=True)
        output_schema: dict = Field(default_factory=dict)
        task_instruction: str = ""
        task_packet: dict = Field(default_factory=dict)

        def call(self, messages, tools=None, callbacks=None, available_functions=None,
                 from_task=None, from_agent=None, response_model=None, **kwargs):
            # The approved structured packet, not model-generated tool calls,
            # defines the entire data boundary for this task.
            answer = structured_call(self.task_instruction, self.task_packet,
                                     self.output_schema, self.backend, "artlaunch_agent")
            return "Final Answer: " + json.dumps(answer, ensure_ascii=False)

        def supports_stop_words(self):
            return False

    llm = StructuredProvider(model="artlaunch/structured", backend=config,
                             output_schema=schema, task_instruction=instruction, task_packet=packet)
    agent = Agent(role=role, goal=instruction, backstory="你只依据给定资料协助艺术资助申请。",
                  llm=llm, allow_delegation=False, max_iter=1, max_retry_limit=0, verbose=False)
    task = Task(description="完成指定职责，直接返回规定的 JSON 对象。不要使用工具或额外添加文字。",
                expected_output="符合输出协议且有依据的 JSON 对象。", agent=agent)
    try:
        output = Crew(agents=[agent], tasks=[task], memory=False, tracing=False, verbose=False).kickoff()
        return json.loads(output.raw.removeprefix("Final Answer:").strip())
    except ModelUnavailable:
        raise
    except Exception:
        raise ModelUnavailable(f"{role} 未返回可校验结果；本次保留规则结果。") from None
