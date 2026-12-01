# ArtLaunch

描述一个艺术项目，自动填写可编辑字段，得到有来源的资格初筛和申请准备计划。

面向新加坡独立艺术家与小型团体的中文原型，覆盖 NAC 的 General Presentation & Participation Grant 和 Creation Grant。配置 OpenAI API Key 后使用大模型提取；无密钥时明确显示基础规则模式。

## 快速运行

使用 Python 3.12，在项目根目录执行：

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

建议在 Python 虚拟环境中安装。也可以使用 uv：

```bash
uv sync --python 3.12
uv run streamlit run app.py
```

打开终端显示的网址。输入描述，点击「提取信息并初筛」，在固定字段中核对和修改自动识别的信息；留空字段保留待确认状态。页面会逐个询问影响当前审核的缺失字段，点击「确认并继续」即可补充。也可以直接修改固定字段，结果自动更新，然后下载 Markdown 报告。页面也提供逐项填写方式。

## 启用大模型提取

在 Streamlit Community Cloud 的应用 Settings → Secrets 中配置（不要将真实密钥提交到 GitHub）：

```toml
OPENAI_API_KEY = "你的 API Key"
ARTLAUNCH_INTAKE_MODEL = "gpt-4o-mini"
```

本地可设置同名环境变量，或放入被 Git 忽略的 `.streamlit/secrets.toml`。无需安装 CrewAI 或额外依赖即可进行模型提取。

点击提取时，仅将描述及新加坡当天日期发送到 OpenAI Chat Completions API，要求严格 JSON Schema 输出字段、原文依据与确定状态，并设置 `store=false`。这不等同于提供商的零数据保留承诺。项目资料仅在本应用当前会话保存，不跨用户缓存；后续确认与修改在本地规则流程中处理，不反复调用模型。

日期模糊、身份不明或相互矛盾时保留未知值。程序校验字段白名单、类型、日期有效性、原文片段及与明确规则提取的冲突。模型可能误解语义，结构校验不等于准确率保证；用户仍需核对。资格判定始终由 `workflow.py` / `matching.py` 完成，模型无权输出或改变审核结论。

未配置密钥、超时、额度不足或回复异常都会明确提示，并保留基础规则提取和手动填写，不显示为模型成功。

## 演示案例

在 2026 年 12 月 15 日之前，可使用下面的描述，将提交日换成自己的计划日期：

> 我们是非正式剧团，多数成员是新加坡公民，非学校主办，也不属于课程。计划2026年12月10日提交，2027年4月15日在新加坡社区剧场首演原创戏剧。首次申请。预算SGD5000。

删去成员身份，对应字段留空并提示需要确认。把首演改成 4 月 14 日，会指出日期不符。改成“四月中旬”，日期字段留空并提示需要确认。材料可逐项自报已准备；失败或资料不完整的初筛也可以下载。

## 实现结构

```mermaid
flowchart LR
    A[中文描述] --> B[大模型提取字段和原文证据]
    B --> C[Python 规则初筛]
    C --> D[逐项追问影响结果的待确认字段]
    D --> C
    C --> E[逐条结果和材料清单]
    E --> F[Markdown 申请计划]
    E --> G[可选 CrewAI 写作建议]
    G --> F
```

| 文件 | 作用 |
| --- | --- |
| intake.py | 中文模式提取，遇到冲突和模糊日期保留未知值 |
| llm_intake.py | 模型请求、严格输出协议、原文及字段校验、明确降级 |
| description_form.py | 展示自动填入的固定表单、原文依据及待确认字段 |
| workflow.py / matching.py | 按身份、项目阶段和日期计算结果并生成计划 |
| check_cycles.py | 抓取官方页面，核对轮次并保存资料快照 |
| agents.py | 可选 Research、Matching、Planning 三 Agent 写作流程 |
| data/nac_*.json | 人工整理的资助规则、来源、材料及轮次 |

## 资料与范围

- [General P&P 官方说明](https://www.nac.gov.sg/find-your-funding/projects/general-presentation-and-participation-grant/)
- [Creation 官方说明](https://www.nac.gov.sg/find-your-funding/projects/creation-grant/)

五个轮次于 **2026-12-01** 联网核对一致。规则和材料的人工整理日期见数据文件；轮次核对不等于重审整份指南。网页变化时需要复核 JSON，采集命令不会自动覆盖规则。

目前仅初筛部分明确条件。艺术质量、全部排除条件、文件真实性和最终资格需依据官方指南进一步核定。材料勾选表示申请人自报备齐。预算仅记录展示。Creation 已记录的 2026 年轮次已截止，页面会显示等待新轮次。

无密钥时的基础规则提取适合明确表述的演示案例，不代表大模型已启用。项目资料仅保留在当前 Streamlit 会话，刷新或重启可能丢失，请下载报告保存。

## 可选 AI 建议

```bash
uv sync --extra ai
# 在启动环境设置 OPENAI_API_KEY 和可选 ARTLAUNCH_MODEL
uv run --extra ai streamlit run app.py
```

环境变量示例在 .env.example，程序不会自动读取 .env。点击「生成 AI 提案建议」才会发送该次项目、初筛结果和资助资料给模型服务。失败时仍可下载规则生成的报告。

提取与写作建议使用独立模块；提取默认使用 `ARTLAUNCH_INTAKE_MODEL`，可选 CrewAI 写作使用 `ARTLAUNCH_MODEL`。

## 验证与发布

```bash
python -m unittest discover -v
python check_model.py
python check_cycles.py
```

默认测试覆盖日期及时间边界、信息不足、否定与冲突、逐条审核、模型响应校验、失败降级和追问交互。模型响应使用模拟数据；这些测试验证接入逻辑，不证明真实模型的改写理解准确率。GitHub Actions 在 push 和 PR 时运行离线测试。

`check_model.py` 使用三个合成案例检查真实模型的改写识别、缺失身份和模糊日期。需要先配置密钥，会产生 API 调用；无密钥时明确跳过并以状态 2 退出。官网采集单独运行，需要联网。

可将仓库接入 Streamlit Community Cloud，入口选 app.py，Python 选 3.12。requirements.txt 提供基础运行依赖。GitHub 提供源码和测试；动态网页需要 Streamlit 服务。

工作流参考 [AI-Grant-Funding-Finder-Agent](https://github.com/najmarazzaq761/AI-Grant-Funding-Finder-Agent) 的三阶段设计，本项目应用代码独立编写。
