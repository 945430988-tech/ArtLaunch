"""Opt-in live model smoke check using synthetic descriptions only."""
import argparse
from dataclasses import asdict
from datetime import date
import json
from pathlib import Path
import tomllib

from llm_intake import configuration, extract_project
from model_backend import codex_status, enabled


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["openai", "codex"])
    parser.add_argument("--output", default=".local-runs/model-cases.json")
    args = parser.parse_args()
    path = Path(__file__).with_name(".streamlit") / "secrets.toml"
    secrets = tomllib.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    config = configuration(secrets)
    if args.provider:
        config["provider"] = args.provider
    if config["provider"] == "codex":
        ready, reason = codex_status(config)
        if not ready:
            print(reason)
            return 2
    elif not enabled(config) or not config["api_key"]:
        print("SKIPPED: no model configured; no live model request was made.")
        return 2
    cases = [
        ("paraphrase", "这次用没注册的剧团名义申请，六个伙伴里四位拿新加坡护照。"
         "我们预计一共花五千新币。打算2026年12月10日递交申请，"
         "2027年4月15日在新加坡首次公开上演原创戏剧。既不是学校办的，也不是课程作业。",
         {"kind": "collective", "majority": "是", "budget": 5000, "event": date(2027, 4, 15), "school": "否"}, []),
        ("missing_identity", "我们是非正式剧团，准备2027年4月15日在新加坡公开演出。预算SGD5000。",
         {"event": date(2027, 4, 15), "budget": 5000}, ["majority", "citizen", "school", "submit"]),
        ("vague_date", "我们是非正式剧团，六名成员中三人是新加坡公民。打算明年四月中旬在新加坡首演。",
         {}, ["event", "majority"]),
        ("exact_half_combined", "这次以非正式团体名义申请。六名成员中新加坡公民或永久居民合计三人，其余三人既不是新加坡公民也不是永久居民。",
         {"majority": "否", "kind": "collective"}, []),
    ]
    failed = False
    records = []
    for label, idea, expected, unknown in cases:
        result = extract_project(idea, date(2026, 12, 4), config)
        values = {k: v for k, (v, _) in result.facts.items()}
        issues = [k for k, v in expected.items() if values.get(k) != v] + [k for k in unknown if k in values]
        passed = result.mode == "model" and not issues
        failed |= not passed
        records.append(dict(case=label, description=idea, passed=passed, unexpected_fields=issues, result=asdict(result)))
        print(f"{'PASS' if passed else 'FAIL'}: {label}; mode={result.mode}; unexpected_fields={issues}")
        if result.notice:
            print(result.notice)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(records, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
