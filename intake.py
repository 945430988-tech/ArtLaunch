"""Conservative Chinese intake. Every extracted value carries its supporting text."""
import re
from datetime import date

from workflow import KIND_NAMES, assess


QUESTIONS = {
    "stage": "这次申请要支持公开呈现，还是创作开发？",
    "kind": "这次以个人、非正式团体还是注册机构名义申请？",
    "submit": "计划哪天提交申请？",
    "event": "首场公开活动（录音项目为发布会）是哪一天？",
    "start": "计划哪一天开始创作？",
    "release": "录音作品计划哪一天发行？",
    "majority": "成员中，新加坡公民或永久居民是否超过一半？",
    "citizen": "主申请人是否为新加坡公民或永久居民？",
    "registered": "机构是否在 ACRA 或社团注册局登记？",
    "record": "申请人是否已有可展示的艺术创作实绩？",
    "local": "项目是否在新加坡公开呈现？",
    "school": "项目是否由学校主办或属于课程？",
}
LABELS = dict(zip(QUESTIONS, ["资助阶段", "申请主体", "计划提交", "首场活动", "开始创作", "发行日期",
                              "团体成员过半为公民或永久居民", "主申请人公民或永久居民身份", "机构登记",
                              "创作实绩", "在新加坡呈现", "学校主办或课程项目"]))
OPTIONS = {"stage": ["公开呈现", "创作开发"], "kind": list(KIND_NAMES)}
LABELS["budget"] = "项目预算（新加坡元）"
DATES = {"submit", "event", "release", "start"}
MARKERS = {"submit": r"提交|递交|递件|交申请", "event": r"首演|公演|首场|开展览|举办展览|发布会",
           "release": r"发行", "start": r"开始创作|开始写作|动笔"}
DATE_PATTERN = re.compile(r"(?:(\d{4})[-年/.]|(今年|明年|后年))(\d{1,2})[-月/.](\d{1,2})(?:日|号)?(?!\d)")
LOCAL_ID = r"(?:新加坡(?:公民(?:或|和|及)(?:新加坡)?(?:永久居民|PR)|公民|人|永久居民|PR)|本地公民)"


def combined_local_identity(text):
    return "公民" in text and bool(re.search(r"永久居民|PR", text, re.I))
RULES = {
    "stage": [("公开呈现", r"公演|首演|公开演出|公开呈现|举办展览|录制.{0,4}(?:专辑|音乐)"),
              ("创作开发", r"创作开发|开始创作|开发.{0,5}(?:新作|剧本)|创作.{0,3}(?:新作|新剧本)")],
    "kind": [("collective", r"非正式(?:艺术)?(?:剧团|团体|小组)|未注册的?(?:剧团|艺术团体)|以团体名义"),
             ("individual", r"以个人名义|我是(?:一名|一个)?独立艺术家|个人申请人"),
             ("arts_organisation", r"以(?:已)?注册机构名义|我们是(?:一家)?(?:已)?注册(?:艺术)?机构")],
    "majority": [("否", rf"(?:不过半|不到一半|不足半数|只有一半)(?:的)?(?:成员)?(?:为|是){LOCAL_ID}"),
                 ("是", rf"(?:过半|超过一半|大多数|多数|全部|所有)(?:的)?(?:成员|团员)?(?:均|都)?(?:为|是){LOCAL_ID}|(?:成员|团员)(?:中)?(?:有)?(?:过半|超过一半|多数)(?:为|是){LOCAL_ID}")],
    "citizen": [("否", rf"(?:我|主申请人)(?:本人)?(?:不是|并非){LOCAL_ID}"),
                ("是", rf"(?:我|主申请人)(?:本人)?是{LOCAL_ID}")],
    "registered": [("是", r"(?:已|已经)在(?:ACRA|社团注册局)登记")],
    "record": [("是", r"(?:已有|具有)(?:可展示的)?(?:艺术)?创作实绩")],
    "local": [("是", r"在新加坡(?:的)?(?:本地|社区|学校|艺术|露天|小型|剧场|剧院|中心|舞台|广场|礼堂|公园|首次|举办|进行)*(?:公演|首演|公开演出|公开呈现|举办展览|演出)"),
              ("否", r"在(?:海外|国外|新加坡境外)[^，。；！？,\n]{0,8}(?:演出|公演|首演)")],
    "school": [("否", r"(?:与学校(?:及|和)课程无关|(?:非|不是|不由|并非)学校主办[，、,\s]*(?:也|且)?(?:不属于|非|不是)课程)"),
               ("是", r"(?:由学校主办|学校主办|属于(?:学校)?课程)")],
}
TAGS = {"theatre": r"戏剧|剧本|话剧|文学", "music": r"音乐录制|录制专辑|录制音乐",
        "conference": r"举办会议", "first": r"首次申请|第一次申请", "sep": r"以自雇人士身份申请"}


def extract(idea, today):
    found = {}
    uncertain = set()
    def remember(key, value, quote):
        if key in found and found[key][0] != value:
            uncertain.add(key)
        found[key] = (value, quote)

    clauses = [s.strip() for s in re.split(r"[，,。；;！!？?\n]", idea) if s.strip()]
    for m in re.finditer(r"(?:项目|总)?预算(?:是|为|约)?\s*(?:S\$|SGD)\s*(\d+(?:,\d{3})*)(?![\d.,万千kK])", idea, re.I):
        remember("budget", int(m[1].replace(",", "")), m.group())
    for key, rules in RULES.items():
        # Paired school exclusions may span a comma. Other claims stay clause-local.
        parts = (re.split(r"[。；;！!？?\n]|[，,](?!\s*(?:也|且)?(?:不属于|非|不是)课程)", idea)
                 if key == "school" else clauses)
        for clause in parts:
            negative_spans = []
            for value, pattern in rules:
                for m in re.finditer(pattern, clause, re.I):
                    if any(start <= m.start() < end for start, end in negative_spans):
                        continue
                    before = clause[:m.start()]
                    if re.search(r"(?:是否|不确定|未确认|待确认|可能|不打算|暂不|并非|不是|没有|不由|非|不|未)(?:打算|准备|计划|想|要|在|由|是)?$", before.strip()):
                        uncertain.add(key)
                        continue
                    if re.search(r"是否|不确定|待确认|尚未确定|可能|或者|还是|原定|取消|改期|不再|不会", clause):
                        uncertain.add(key)
                        continue
                    if re.match(r"(?:吗|待确认|尚未确定)", clause[m.end():]):
                        uncertain.add(key)
                        continue
                    # A minority of citizens alone does not rule out additional PRs.
                    if key == "majority" and value == "否" and not combined_local_identity(m.group()):
                        continue
                    remember(key, value, m.group())
                    if value == "否":
                        negative_spans.append(m.span())
    for clause in clauses:
        ratio = re.search(r"(\d+)(?:名|位|个|人)(?:成员|团员)?(?:中|里|当中)?\s*(?:其中)?(?:有)?(\d+)(?:名|位|个|人)(?:成员)?(?:为|是)" + LOCAL_ID, clause)
        if ratio and not re.search(r"可能|不确定|是否|约|不是|并非|不属|没有", clause):
            total, local = map(int, ratio.groups())
            if 0 < total and local <= total:
                if 2 * local > total or combined_local_identity(ratio.group()):
                    remember("majority", "是" if 2 * local > total else "否", ratio.group())
        keys = [key for key, marker in MARKERS.items() if re.search(marker, clause)]
        dates = list(DATE_PATTERN.finditer(clause))
        if len(dates) > 1 or re.search(r"原定|暂定|可能|待定|左右|大约|改期|取消|不是|尚未|不确定|不会|不再|未计划|或", clause):
            uncertain.update(keys)
            continue
        if not dates:
            continue
        if len(keys) == 1:
            y, rel, month, day = dates[0].groups()
            try:
                when = date(int(y) if y else today.year + ["今年","明年","后年"].index(rel), int(month), int(day))
            except ValueError:
                continue
            remember(keys[0], when, clause)
    tags = [k for k, pat in TAGS.items() if any(re.search(pat, c) and
            not re.search(r"不是|并非|取消|不做|不确定|是否|尚未|非首次|非第一次", c) for c in clauses)]
    return {k: v for k, v in found.items() if k not in uncertain}, tags


def pending(project, catalog, today):
    """Use the same checks as the report; stop when a round is ruled out."""
    if not project.get("stage"):
        return ["stage"]
    grant = next(g for g in catalog if g["stage"] == project["stage"])
    preview = dict(project, submit=project.get("submit") or today)
    result = assess(grant, preview)
    if result["status"] in {"条件不符", "日期不符", "方向相符 · 等待新轮次"}:
        return []
    if project.get("submit") and project["submit"] < today:
        return ["submit"]
    fields = [key for row in result["review"] if row["status"] == "信息不足"
              for key in row["fields"] if not project.get(key)]
    priority = ["event", "start", "release", "kind"]
    return ([] if project.get("submit") else ["submit"]) + sorted(fields, key=lambda k: priority.index(k) if k in priority else len(priority))
