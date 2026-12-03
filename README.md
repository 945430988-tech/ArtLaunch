# ArtLaunch

面向新加坡独立艺术家和小型团体的资助申请前自查与准备工具。

项目与时间 → 申请人与材料 → 核对与提交。默认使用分步骤表单，不要求先写项目描述；第一步提供可折叠的自然语言快速填写入口，识别结果回填同一份表单。

第一步收集艺术类型、阶段、活动与提交日期，并提前展示已收录轮次；项目名称、预算和简介可选。第二步收集适用的身份条件、影响材料清单的情况，并可一次记录已备材料。点击下一步时会集中提示当前页缺项；第三步只展示汇总并提交分析，不再重复询问日期或材料准备进度。完整填写不等于符合资助条件；明确不符合的回答仍可提交查看原因。切换步骤保留草稿，隐藏的无关答案不参与审核，修改项目后旧模型评分失效。

点击“检索官网并分析匹配”后才展示匹配结果和申请计划。审核区域只展开不匹配原因；信息缺失单独提示“待确认”，通过的条件不再逐条展示。完整审核记录仍可下载。

## 当前覆盖与边界

- 两项已人工整理的资助：General Presentation & Participation、Creation。仅初筛部分明确条件，不能代替完整指南或 NAC 最终审核。
- Research 读取 NAC 项目目录，发现其他入口；未建立审核规则的项目只展示官方链接，不确认资格或评分。
- 核对项目页条件、材料列表、轮次与 PDF 指南。官网变化或读取失败时，暂停确认推荐和正式提交时间表，不自动改写规则。
- Matching 先执行规则。资料核对通过、信息足够且硬性条件初筛通过的候选才进入模型契合度分析。
- 平台评分标准：目标契合 50%、形式契合 30%、描述证据 20%，每维 0—5 分，程序加权。任一维缺失可核验原文则不生成总分。分数不是官方标准或获批概率。
- Planning 从确定的材料与日期约束生成任务。已备材料不重复安排；AI 仅补充准备建议，不修改必交材料或官方截止日。
- 当前公开呈现的可评分项目可能只有一项，不制造虚构资助凑排名。Creation 已记录轮次截止时会显示等待新轮次。

## 运行

建议 Python 3.12：

```bash
uv sync --frozen
uv run streamlit run app.py
```

也可安装 requirements.txt 后执行 python -m streamlit run app.py。CrewAI 与 PDF 读取包含在基础依赖中，无模型时仍可用规则模式。

### 本机使用 Codex

安装并登录 Codex CLI，运行 codex login。在被 Git 忽略的 .streamlit/secrets.toml 中设置：

```toml
ARTLAUNCH_PROVIDER = "codex"
# 可选：本机 Codex 可访问的模型；不填使用 CLI 默认模型
# ARTLAUNCH_CODEX_MODEL = "..."
```

适配使用 codex exec 的结构化输出、临时目录、只读模式、临时会话，并禁用 shell 工具和 Apps。应用不读取或复制 Codex 凭据。需要本机 CLI 已安装、已登录且能访问模型。

**本机 Codex 不是当前聊天提供的公网接口。** Streamlit Cloud 运行在另一台服务器，不能直接使用电脑上的登录。公网没有模型配置时明确显示规则模式。

### 公网使用 OpenAI API

在 Streamlit Community Cloud 的 Settings → Secrets 配置：

```toml
ARTLAUNCH_PROVIDER = "openai"
OPENAI_API_KEY = "你的 API Key"
ARTLAUNCH_INTAKE_MODEL = "gpt-4o-mini"
```

不要提交真实密钥。也支持同名环境变量；.env 不会自动加载。未配置、超时、拒绝或格式错误时明确降级，不伪造模型成功或评分。

## 架构与职责

```mermaid
flowchart TD
    U[项目基本情况表单] --> F[申请人情况与相关字段]
    N[可选: 描述项目] --> I[模型或规则提取字段与依据]
    I --> U
    F --> C[确认资料并点击分析匹配]
    C --> R[Research: 官网目录/项目页/PDF核对与摘要]
    R --> M[Matching: 规则初筛与带证据的契合度分析]
    M --> Q{信息是否足够}
    Q -->|否| F
    Q -->|是| S[选择资助和轮次]
    S --> D[确认已备材料]
    D --> P[Planning: 材料缺口/建议时间表/准备建议]
    P --> O[Markdown计划与JSON处理记录]
```

三个 Agent 用 CrewAI Agent / Task / Crew 执行有输出协议的任务。为支持中间追问和用户选择，各阶段分别调用并显式交接结构化数据，不让 Agent 自由讨论或代替规则做决定。网页读取、规则、加权和排期是 Python 工具，在模型任务前后执行。模型层支持本机 Codex 和 OpenAI API；规则模式不显示已完成语义评分。

| 文件 | 职责 |
|---|---|
| app.py / guided_form.py | 三步表单、共享草稿、可选自然语言回填与条件字段 |
| workspace_ui.py / intake.py | 官网核对与结果页面、待确认问题、基础提取 |
| llm_intake.py | 模型提取、原文校验、已备材料识别 |
| model_backend.py | OpenAI / 本机 Codex 调用、认证与超时 |
| agent_runtime.py / agents.py | CrewAI 执行与三 Agent 入口 |
| research.py | 官方目录、项目页与 PDF 读取、版本比较 |
| pipeline.py | 阶段交接、评分校验、材料与日期规划 |
| workflow.py / matching.py | 逐项资格和日期规则 |
| materials_form.py | 项目情况和材料自报进度 |
| data/nac_*.json | 人工整理的部分审核规则与轮次 |
| data/source_baseline.json | 官方公开资料比较基线，不含用户资料或密钥 |

## 更新与数据边界

公共资料缓存一小时，可点“重新核对官网”。个人资料与模型结果只在当前会话保存，不跨用户缓存。修改项目后旧评分失效，需重新分析；材料修改后旧 AI 准备建议也失效。

仅读取允许列表中的 NAC 和政府指南域名，限制响应大小、超时并校验重定向。网页和描述是数据，不是执行指令。结构校验无法保证所有语义正确，用户仍需核对。

官网读取时间与规则人工整理时间分开显示。基线相同只代表监测范围内资料未变，不代表已覆盖全部资格。更改基线前应人工审阅变化；命令不能代替规则审阅：

```bash
python research.py
python check_cycles.py
# 人工审阅变化并更新规则后，才执行：
python research.py --capture-baseline
```

## 测试与部署

```bash
python -m unittest discover -v
# 真实官网 + 合成项目，不调用模型
python check_pipeline.py --provider rules
# 真实本机 Codex：提取、Research、Matching、Planning
python check_pipeline.py --provider codex
# 改写、身份缺失、模糊日期、合计恰好半数的真实提取检查
python check_model.py --provider codex
# 或调用配置的 OpenAI API
python check_pipeline.py --provider openai
```

离线测试包括真实 CrewAI 编排配合模拟模型，以及来源变化、失败降级、追问、评分证据、日期和页面状态。**模拟回复测试不能证明真实模型理解准确。** 联调脚本遇到登录缺失、评分失败或待确认信息会报告未完成，不伪造成功。合成报告保存到被 Git 忽略的 .local-runs/。

公网使用 GitHub main、app.py、Python 3.12 和 uv.lock。GitHub Actions 运行离线测试；真实官网与模型测试单独执行。

工作流参考 [AI-Grant-Funding-Finder-Agent](https://github.com/najmarazzaq761/AI-Grant-Funding-Finder-Agent)，应用代码独立编写。
