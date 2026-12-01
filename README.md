# ArtLaunch

描述一个艺术项目，自动填写可编辑字段，得到有来源的资格初筛和申请准备计划。

面向新加坡独立艺术家与小型团体的中文原型，覆盖 NAC 的 General Presentation & Participation Grant 和 Creation Grant。默认流程无需模型密钥。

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

打开终端显示的网址。输入描述，点击「提取信息并初筛」，在固定字段中核对和修改自动识别的信息；留空字段保留待确认状态，结果随修改自动更新，然后下载 Markdown 报告。页面也提供逐项填写方式。

## 演示案例

在 2026 年 12 月 15 日之前，可使用下面的描述，将提交日换成自己的计划日期：

> 我们是非正式剧团，多数成员是新加坡公民，非学校主办，也不属于课程。计划2026年12月10日提交，2027年4月15日在新加坡社区剧场首演原创戏剧。首次申请。预算SGD5000。

删去成员身份，对应字段留空并提示需要确认。把首演改成 4 月 14 日，会指出日期不符。改成“四月中旬”，日期字段留空并提示需要确认。材料可逐项自报已准备；失败或资料不完整的初筛也可以下载。

## 实现结构

```mermaid
flowchart LR
    A[中文描述] --> B[提取字段和原文证据]
    B --> C[Python 规则初筛]
    C --> D[提示影响结果的待确认字段]
    D --> C
    C --> E[逐条结果和材料清单]
    E --> F[Markdown 申请计划]
    E --> G[可选 CrewAI 写作建议]
    G --> F
```

| 文件 | 作用 |
| --- | --- |
| intake.py | 中文模式提取，遇到冲突和模糊日期保留未知值 |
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

中文提取采用本地规则，适合明确表述的演示案例；复杂语义及其他语言可通过表单更正。项目资料仅保留在当前 Streamlit 会话，刷新或重启可能丢失，请下载报告保存。

## 可选 AI 建议

```bash
uv sync --extra ai
# 在启动环境设置 OPENAI_API_KEY 和可选 ARTLAUNCH_MODEL
uv run --extra ai streamlit run app.py
```

环境变量示例在 .env.example，程序不会自动读取 .env。点击「生成 AI 提案建议」才会发送该次项目、初筛结果和资助资料给模型服务。失败时仍可下载规则生成的报告。

真实外部模型调用需要使用者配置密钥。默认测试覆盖无密钥流程；AI 编排曾以本地模拟回复验证。

## 验证与发布

```bash
python -m unittest discover -v
python check_cycles.py
```

测试覆盖日期及时间边界、信息不足、否定与冲突、逐条审核和表单交互，固定案例时钟以确保可复现。GitHub Actions 在 push 和 PR 时运行测试。官网采集单独运行，需要联网。

可将仓库接入 Streamlit Community Cloud，入口选 app.py，Python 选 3.12。requirements.txt 提供基础运行依赖。GitHub 提供源码和测试；动态网页需要 Streamlit 服务。

工作流参考 [AI-Grant-Funding-Finder-Agent](https://github.com/najmarazzaq761/AI-Grant-Funding-Finder-Agent) 的三阶段设计，本项目应用代码独立编写。
