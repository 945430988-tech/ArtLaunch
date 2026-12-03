"""Bounded structured calls through OpenAI or a locally logged-in Codex CLI."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError


class ModelUnavailable(Exception):
    pass


def configuration(secrets=None):
    secrets = secrets or {}
    def setting(name, default=""):
        return os.getenv(name) or secrets.get(name, default)
    key = setting("OPENAI_API_KEY")
    provider = setting("ARTLAUNCH_PROVIDER", "openai" if key else "rules")
    if provider not in {"rules", "openai", "codex"}:
        provider = "rules"
    return dict(provider=provider, api_key=key,
                model=setting("ARTLAUNCH_INTAKE_MODEL", "gpt-4o-mini"),
                codex_model=setting("ARTLAUNCH_CODEX_MODEL"),
                codex_binary=setting("ARTLAUNCH_CODEX_BINARY", "codex"))


def enabled(config):
    return config.get("provider", "openai" if config.get("api_key") else "rules") != "rules"


def structured_call(instructions, data, schema, config, name="artlaunch"):
    if config.get("provider") == "codex":
        return codex_call(instructions, data, schema, config)
    if not config.get("api_key"):
        raise ModelUnavailable("尚未配置可用模型。")
    payload = {"model": config["model"], "messages": [
        {"role": "system", "content": instructions},
        {"role": "user", "content": json.dumps(data, ensure_ascii=False, default=str)}],
        "response_format": {"type": "json_schema", "json_schema": {"name": name, "strict": True, "schema": schema}},
        "max_completion_tokens": 6000, "store": False}
    request = Request("https://api.openai.com/v1/chat/completions", data=json.dumps(payload).encode(),
                      headers={"Authorization": "Bearer " + config["api_key"], "Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=40) as response:
            raw = response.read(200_001)
        if len(raw) > 200_000:
            raise ModelUnavailable("模型回复过长，请缩短描述后重试。")
        choice = json.loads(raw)["choices"][0]
        if choice.get("finish_reason") != "stop" or choice["message"].get("refusal"):
            raise ModelUnavailable("模型没有返回完整结果，请稍后重试。")
        return json.loads(choice["message"]["content"])
    except HTTPError as exc:
        raise ModelUnavailable({401: "模型密钥无效。", 429: "模型额度不足或请求过于频繁。"}.get(exc.code, "模型服务暂时不可用。")) from None
    except (URLError, OSError, TimeoutError):
        raise ModelUnavailable("模型连接超时或不可用。") from None
    except (ValueError, KeyError, TypeError, IndexError):
        raise ModelUnavailable("模型回复格式不完整。") from None


def codex_status(config):
    binary = shutil.which(config.get("codex_binary", "codex"))
    if not binary:
        return False, "当前运行环境未安装 Codex 命令行；本机模式无法直接用于 Streamlit 公网服务器。"
    try:
        check = subprocess.run([binary, "login", "status"], capture_output=True, timeout=10)
        return (True, "本机 Codex 已登录") if check.returncode == 0 else (False, "本机 Codex 尚未登录，请先运行 codex login。")
    except (OSError, subprocess.TimeoutExpired):
        return False, "无法确认本机 Codex 登录状态。"


def codex_call(instructions, data, schema, config):
    ready, reason = codex_status(config)
    if not ready:
        raise ModelUnavailable(reason)
    # No shell interpolation, user/project config, filesystem tools or shared session.
    # Auth remains with the CLI; credentials are never read or copied by this app.
    with tempfile.TemporaryDirectory(prefix="artlaunch-model-") as temp:
        root = Path(temp)
        schema_file, output_file = root / "schema.json", root / "answer.json"
        schema_file.write_text(json.dumps(schema), encoding="utf-8")
        command = [shutil.which(config.get("codex_binary", "codex")), "exec", "--ignore-user-config",
                   "--ephemeral", "--skip-git-repo-check", "--sandbox", "read-only",
                   "-c", "features.shell_tool=false", "-c", "features.apps=false", "-c", "web_search=\"disabled\"",
                   "--output-schema", str(schema_file), "--output-last-message", str(output_file), "--cd", temp]
        if config.get("codex_model"):
            command += ["--model", config["codex_model"]]
        command += ["-"]
        prompt = instructions + "\n只依据下面的数据返回JSON，不调用工具，不读取任何本地文件。\n" + json.dumps(data, ensure_ascii=False, default=str)
        try:
            run = subprocess.run(command, input=prompt, encoding="utf-8", errors="replace",
                                 capture_output=True, timeout=120)
            if run.returncode or not output_file.exists():
                raise ModelUnavailable("Codex 未完成调用，请检查本机登录、额度或网络。")
            if output_file.stat().st_size > 200_000:
                raise ModelUnavailable("Codex 回复过长。")
            return json.loads(output_file.read_text(encoding="utf-8"))
        except (OSError, subprocess.TimeoutExpired, ValueError):
            raise ModelUnavailable("Codex 调用超时或回复无效。") from None
