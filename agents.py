"""Three bounded agents; see pipeline.py for the structured hand-off contracts.

The orchestrator runs Research -> Matching -> user confirmation/selection ->
Planning. CrewAI executes model tasks; Python checks sources, eligibility,
scores and dates between tasks.
"""
from pipeline import research_agent, matching_agent, planning_agent

__all__ = ["research_agent", "matching_agent", "planning_agent"]
