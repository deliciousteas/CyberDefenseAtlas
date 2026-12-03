from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT

from backend.app.shared.project_paths import REPOSITORY_ROOT, CONFIG_DIRECTORY, SITE_REFERENCE_DIRECTORY
import json
import re
import sys
import time
import random
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urlparse

import requests


# 1. API 配置
BASE_DIR = SITE_REFERENCE_DIRECTORY/"data/company"
from backend.app.integrations.llm.deepseek_client import load_config, resolve_api_key

LLM_CONFIG = load_config()
DEEPSEEK_API_KEY = None

OUTPUT_DIR = BASE_DIR / "OCR_output"
INPUT_MD = OUTPUT_DIR / "all_company_names_merged.md"
OUTPUT_MD = OUTPUT_DIR / "all_company_websites.md"

API_URL = LLM_CONFIG["base_url"].rstrip("/") + "/chat/completions"
MODEL = LLM_CONFIG["model"]
REQUEST_TIMEOUT = LLM_CONFIG.get("timeout", 300)

HEADERS = {'Content-Type':'application/json'}


def initialize_llm_access():
    global DEEPSEEK_API_KEY
    if not DEEPSEEK_API_KEY:
        DEEPSEEK_API_KEY, _source, _errors = resolve_api_key(LLM_CONFIG)
        if not DEEPSEEK_API_KEY:
            raise ValueError('Configure DEEPSEEK_API_KEY or the project key file before verifying websites')
        HEADERS['Authorization'] = f'Bearer {DEEPSEEK_API_KEY}'



# 2. 运行配置
# None 表示处理全部企业
# 测试时可以设置为 5
MAX_COMPANIES = None
REQUEST_DELAY_SECONDS = 1.5
MAX_RETRIES = 3
MAX_WORKERS = 500  # 同时执行的企业核验任务上限


# 3. Prompt Template
PROMPT_TEMPLATE = """
<task>

<role>
你是一名网络安全行业研究员，
负责企业实体识别和官方网站核验。
你需要使用联网搜索获取真实的网页证据。
</role>

<goal>
根据输入的企业名称，识别对应的真实企业实体，
并查找该企业的官方网站。

需要区分企业名称、品牌名称、产品名称和母公司名称，
避免将相似名称的其他企业错误匹配。
</goal>

<constraints>

<constraint id="1">
必须使用联网搜索，不允许仅凭模型内部知识回答。
</constraint>

<constraint id="2">
优先查找企业官方网站。
可以结合企业 About Us、Company、Contact 等页面
判断域名归属。
</constraint>

<constraint id="3">
不得将 Wikipedia、LinkedIn、新闻媒体、
第三方企业目录和产品销售平台作为企业官方网站。
</constraint>

<constraint id="4">
必须保留用户输入的原始企业名称。
不得擅自修改或替换原始名称。
</constraint>

<constraint id="5">
如果输入名称是品牌名称，应识别其对应企业，
但不能未经证实就将母公司网站当作品牌官方网站。
</constraint>

<constraint id="6">
不得猜测企业网址。
如果无法确认官方网站，返回 Not Found。
</constraint>

<constraint id="7">
必须提供实际搜索结果中的证据。
不得编造来源、网页标题或网址。
</constraint>

<constraint id="8">
对于同名企业或存在多个候选实体的情况，
必须降低置信度，并说明歧义。
</constraint>

</constraints>

<confidence_rules>

<high_confidence score="2">
企业实体匹配明确，官方网站归属有可靠证据支持，
搜索结果与官方网站域名能够对应。
不需要人工核对。
</high_confidence>

<medium_confidence score="1">
企业实体或官方网站具有较高可能性，
但缺少充分的官方网站归属证据，
或存在部分名称歧义。
必须人工核对。
</medium_confidence>

<low_confidence score="0">
无法确认企业实体、官方网站，
或搜索结果存在明显冲突。
必须人工核对。
</low_confidence>

</confidence_rules>

<examples>

<example>
<input>Demo Vendor</input>

<output>
{
"company_name": "Demo Vendor",
"matched_entity": "Demo Vendor",
"official_website": "https://vendor.example.invalid/",
"evidence_summary": "官方网站及企业信息匹配。",
"status": "高置信度",
"reason": "企业实体和官方网站归属明确。"
}
</output>
</example>

<example>
<input>Ambiguous Security Company</input>

<output>
{
"company_name": "Ambiguous Security Company",
"matched_entity": "无法确认",
"official_website": "Not Found",
"evidence_summary": "存在多个候选企业，无法确认。",
"status": "低置信度",
"reason": "企业实体存在歧义。"
}
</output>
</example>

</examples>

<output_format>
仅返回一个合法的 JSON 对象。
不要使用 Markdown 代码块。
不要在 JSON 前后添加解释。

JSON 必须包含以下字段：

company_name
matched_entity
official_website
evidence_summary
status
reason

status 只能使用：
高置信度、中置信度、低置信度。

evidence_summary 最多100-120字符。
先给结论，再补充文本支撑理由，不要引入超链接、特殊格式，避免干扰markdown格式渲染。
要求句子语法上主谓宾清楚，句子避免主动用英文中的从句，句子长度控制在30-50个字，单词符合没有歧义的网络安全术语，没有主观情感用词，少用形容词和状语。
不要在 evidence_summary 中编造来源数量，程序会统计搜索引用。
由 Python 程序根据 status 统一计算。
</output_format>

</task>
"""


# 4. 读取企业名称
def load_company_names():
    """读取企业名称。"""
    if not INPUT_MD.is_file():
        raise FileNotFoundError(
            f"企业名称文件不存在: {INPUT_MD}"
        )

    content = INPUT_MD.read_text(encoding="utf-8-sig")

    company_names = []
    seen = set()

    for line in content.splitlines():
        line = line.strip()

        if not line or not line.startswith("|"):
            continue

        cells = [
            cell.strip()
            for cell in line.strip("|").split("|")
        ]

        if not cells:
            continue

        name = cells[0]

        if name.lower() == "company name":
            continue

        if re.fullmatch(r"[-: ]+", name):
            continue

        name = re.sub(r"\s+", " ", name).strip()

        if not name or name in seen:
            continue

        seen.add(name)
        company_names.append(name)

    return company_names


# 5. 构建用户 Prompt
def build_user_prompt(company_name):
    """将企业名称填入 Prompt。"""
    return f"""
<input>
<company_name>{company_name}</company_name>
</input>

<instruction>
请对上述企业逐个进行独立的联网搜索。

检索企业名称的官方网站网址，
可能存在2种情况：
情况1：企业名称正确，检索企业名称直接匹配到官方网站网址。
情况2：企业名称部分字符正确，存在歧义，请模糊匹配，约束条件为该企业一定是在网络安全领域。

请严格遵循系统 Prompt 中的约束条件和置信度规则。
</instruction>
"""


# 6. 调用 DeepSeek 联网搜索
def call_deepseek(company_name):
    initialize_llm_access()
    """调用 DeepSeek Flash 和服务端联网搜索工具。"""
    payload = {
        "model": MODEL,

        # 开启深度思考搜索
        "thinking": {
            "type": "enabled"
        },

        # 只启用联网搜索，不启用 URL Reading
        "tools": [
            {
                "type": "deepseek_web_search"
            }
        ],

        "messages": [
            {
                "role": "system",
                "content": PROMPT_TEMPLATE
            },
            {
                "role": "user",
                "content": build_user_prompt(company_name)
            }
        ],

        "max_tokens": 2000,
        "stream": False
    }

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = requests.post(
                API_URL,
                headers=HEADERS,
                json=payload,
                timeout=REQUEST_TIMEOUT
            )
        except (requests.Timeout, requests.ConnectionError, requests.exceptions.ChunkedEncodingError) as exc:
            category = "超时" if isinstance(exc, requests.Timeout) else "连接中断或连接错误"
            print(f"[{company_name}] {category} ({attempt}/{MAX_RETRIES})", flush=True)
            if attempt == MAX_RETRIES:
                raise
            time.sleep(2 ** attempt + random.uniform(0, 1))
            continue

        if response.status_code in (429, 500, 502, 503, 504):
            if attempt == MAX_RETRIES:
                response.raise_for_status()

            wait_seconds = round(2 ** attempt + random.uniform(0, 1), 1)

            print(
                f"[{company_name}] HTTP {response.status_code}；{wait_seconds} 秒后重试。"
            )

            time.sleep(wait_seconds)
            continue

        response.raise_for_status()

        data = response.json()

        if "error" in data:
            raise RuntimeError(
                f"DeepSeek API Error: {data['error']}"
            )

        choice = data["choices"][0]
        message = choice["message"]
        # 保留结束原因，供 JSON 解析失败时排查截断等问题。
        message["_finish_reason"] = choice.get("finish_reason")
        return message

    raise RuntimeError("DeepSeek API 调用失败")


# 7. 提取搜索证据
def collect_search_sources(message):
    """提取 DeepSeek 实际返回的搜索引用。"""
    sources = []
    seen_urls = set()

    def add_source(url, title=""):
        if not url or url in seen_urls:
            return

        seen_urls.add(url)

        sources.append({
            "url": url,
            "title": title or url
        })

    # 7.1 提取最终回答的引用
    for annotation in message.get("annotations", []):
        if annotation.get("type") != "url_citation":
            continue

        citation = annotation.get("url_citation", {})

        add_source(
            citation.get("url"),
            citation.get("title", "")
        )

    # 7.2 提取服务端搜索过程中的真实来源
    for step in message.get("server_tool_calls", []):
        for call in step.get("calls", []):
            if call.get("type") != "deepseek_web_search":
                continue

            for source in call.get("sources", []):
                add_source(
                    source.get("url"),
                    source.get("title", "")
                )

            page = call.get("page", {})

            if page:
                add_source(
                    page.get("url"),
                    page.get("title", "")
                )

    return sources[:5]


# 8. 解析模型 JSON
def parse_model_json(content):
    """解析模型返回的 JSON 对象。"""
    if not content:
        raise ValueError("模型没有返回文本内容")

    content = content.strip()

    # 兼容意外出现的 Markdown 代码块
    content = re.sub(
        r"^```(?:json)?\s*",
        "",
        content
    )

    content = re.sub(
        r"\s*```$",
        "",
        content
    )

    start = content.find("{")
    end = content.rfind("}")

    if start == -1 or end == -1:
        raise ValueError("模型输出中没有找到 JSON 对象")

    return json.loads(content[start:end + 1])


# 9. 置信度校验
STATUS_SCORE = {
    "高置信度": 2,
    "中置信度": 1,
    "低置信度": 0,
}


def get_domain(url):
    """获取 URL 的域名。"""
    try:
        parsed = urlparse(url)
        domain = (parsed.hostname or "").lower()
        return domain.removeprefix("www.")
    except Exception:
        return ""


def same_domain(url1, url2):
    """判断两个 URL 是否属于同一域名体系。"""
    domain1 = get_domain(url1)
    domain2 = get_domain(url2)

    if not domain1 or not domain2:
        return False

    return (
        domain1 == domain2
        or domain1.endswith("." + domain2)
        or domain2.endswith("." + domain1)
    )


def normalize_website(value):
    """验证并规范化官方网站 URL。"""
    if not isinstance(value, str):
        return "Not Found"

    value = value.strip().rstrip(".,;")

    if value.lower() in {
        "",
        "not found",
        "none",
        "null",
        "n/a",
        "无法确认",
        "未找到",
    }:
        return "Not Found"

    if not value.startswith(("http://", "https://")):
        value = "https://" + value

    parsed = urlparse(value)

    if not parsed.hostname or "." not in parsed.hostname:
        return "Not Found"

    return value


def normalize_result(company_name, raw_result, sources):
    """统一企业核验结果及置信度。"""
    website = normalize_website(
        raw_result.get("official_website")
    )

    matched_entity = str(
        raw_result.get("matched_entity", "")
    ).strip()

    evidence_summary = str(
        raw_result.get("evidence_summary", "")
    ).strip()

    reason = str(
        raw_result.get("reason", "")
    ).strip()

    status = str(
        raw_result.get("status", "低置信度")
    ).strip()

    # 只允许三种置信度标签
    if status not in STATUS_SCORE:
        status = "低置信度"

    score = STATUS_SCORE[status]

    # 无法确认官网，直接判定为低置信度
    if website == "Not Found":
        score = 0
    # 高置信度必须有实际搜索来源
    elif score == 2:
        if not sources:
            score = 1
            reason += "；缺少可核验的搜索引用。"
        else:
            # 至少有一个搜索来源与官方网站域名匹配
            matched_source = any(
                same_domain(website, source["url"])
                for source in sources
            )

            if not matched_source:
                score = 1
                reason += "；搜索引用未能直接匹配官方网站域名。"

    # 根据分数重新确定标签
    score_to_status = {
        2: "高置信度",
        1: "中置信度",
        0: "低置信度",
    }

    status = score_to_status[score]

    return {
        "company_name": company_name,
        "matched_entity": matched_entity or "无法确认",
        "official_website": website,
        "evidence_summary": evidence_summary,
        "evidence_sources": sources,
        "status": status,
        "score": score,
        "manual_review": score < 2,
        "reason": reason,
    }


# 10. 核验单个企业

"""
任务初始化： 读取企业名称列表，创建线程池，将企业核验任务提交至线程池。

并发执行： Worker Thread 独立执行企业核验任务，利用 Prompt Template 引导 DeepSeek 联网搜索，返回企业实体、官方网站及核验依据。

结果汇总： Main Thread 收集任务结果，处理异常并标记置信度，按照原始输入顺序汇总保存为 Markdown 文件。

"""
def verify_company(company_name):
    """核验企业；模型未返回合法 JSON 时重新请求。"""
    print(f"\n开始核验: {company_name}")

    for attempt in range(1, MAX_RETRIES + 1):
        message = call_deepseek(company_name)
        sources = collect_search_sources(message)
        search_calls = sum(
            1
            for step in message.get("server_tool_calls", [])
            for call in step.get("calls", [])
            if call.get("type") == "deepseek_web_search"
        )

        try:
            raw_result = parse_model_json(message.get("content", ""))
            break
        except (ValueError, json.JSONDecodeError) as e:
            print(f"模型 JSON 解析失败 ({attempt}/{MAX_RETRIES}): {e}")
            print(f"模型结束原因: {message.get('_finish_reason')}")
            print(f"模型原始文本: {message.get('content')!r}")
            print(f"服务端搜索调用数: {search_calls}；提取到的来源数: {len(sources)}")

            if attempt < MAX_RETRIES:
                print("重新请求模型，重试企业核验。")
                time.sleep(REQUEST_DELAY_SECONDS)
                continue

            raw_result = {
                "matched_entity": "无法确认",
                "official_website": "Not Found",
                "evidence_summary": "模型多次未返回有效 JSON。",
                "status": "低置信度",
                "reason": "需要人工检查模型原始回答。"
            }

    result = normalize_result(company_name, raw_result, sources)
    print(f"核验结果: {result['status']} ({result['score']})")
    return result


# ==========================================
# 11. Markdown 输出
def escape_markdown(value):
    """避免表格内容破坏 Markdown 结构。"""
    return str(value).replace("|", "\\|").replace("\n", " ").strip()


def format_evidence(result):
    """生成结论先行、包含量化依据和来源链接的核验说明。"""
    company_name = escape_markdown(result["company_name"])
    matched_entity = escape_markdown(result["matched_entity"])
    website = result["official_website"]
    sources = result["evidence_sources"]

    matching_source_count = sum(
        same_domain(website, source.get("url", ""))
        for source in sources
    ) if website != "Not Found" else 0

    if website == "Not Found":
        conclusion = f"结论：未确认 {company_name} 的官方网站。"
    elif result["status"] == "中置信度":
        conclusion = (
            f"结论：{matched_entity} 可能对应 "
            f"{escape_markdown(website)}，需人工核验。"
        )
    else:
        conclusion = (
            f"结论：确认 {matched_entity} 的官网为 "
            f"{escape_markdown(website)}。"
        )

    parts = [
        conclusion,
        (
            f"量化依据：{matching_source_count}/{len(sources)} "
            "条搜索引用与官网域名一致。"
        ),
    ]

    summary = escape_markdown(result["evidence_summary"])
    if summary:
        if len(summary) > 120:
            summary = summary[:117].rstrip(" ，,；;：:") + "..."
        parts.append(f"关键证据：{summary}")

    source_links = []
    for source in sources:
        title = escape_markdown(source.get("title") or source["url"])
        url = source["url"].replace(")", "%29")
        source_links.append(f"[{title}]({url})")

    if source_links:
        parts.append("来源：" + "、".join(source_links))

    return "<br>".join(parts)


def save_results(results):
    """保存企业官网核验 Markdown 表格。"""
    lines = [
        "# Company Official Website Verification",
        "",
        f"Total Companies: {len(results)}",
        "",
        "高置信度无需人工核对；中、低置信度需要人工核对。",
        "",
        "| Company Name | Matched Entity | Official Website | Verification Evidence | Status (Score) | need manual review |",
        "|---|---|---|---|---|---|",
    ]

    for result in results:
        name = escape_markdown(
            result["company_name"]
        )

        entity = escape_markdown(
            result["matched_entity"]
        )

        website = escape_markdown(
            result["official_website"]
        )

        evidence = format_evidence(result)
        status_score = f"{result['status']}({result['score']})"

        manual_review = (
            "Yes" if result["manual_review"] else "No"
        )

        lines.append(
            f"| {name} | {entity} | {website} | "
            f"{evidence} | {status_score} | "
            f"{manual_review} |"
        )

    OUTPUT_MD.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8"
    )


# 12. Main
def main():
    """并发核验企业，由主线程按输入顺序保存结果。"""
    company_names = load_company_names()
    if MAX_COMPANIES is not None:
        company_names = company_names[:MAX_COMPANIES]
    if not company_names:
        raise ValueError("没有读取到企业名称")

    total = len(company_names)
    results = {}
    errors = Counter()
    started = time.monotonic()
    print(f"待核验企业数量: {total}；最大并发: {MAX_WORKERS}", flush=True)

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {executor.submit(verify_company, name): (i, name)
                   for i, name in enumerate(company_names)}
        for future in as_completed(futures):
            index, name = futures[future]
            try:
                result = future.result()
                if result.get("evidence_summary") == "模型多次未返回有效 JSON。":
                    errors["JSON 解析失败"] += 1
            except Exception as exc:
                if isinstance(exc, requests.Timeout):
                    category = "超时"
                elif isinstance(exc, requests.ConnectionError):
                    category = "连接错误"
                elif isinstance(exc, requests.HTTPError):
                    status = exc.response.status_code if exc.response is not None else "未知"
                    category = f"HTTP {status}"
                else:
                    category = type(exc).__name__
                errors[category] += 1
                print(f"[失败] {name}: {category}；{exc}", flush=True)
                result = normalize_result(name, {
                    "matched_entity": "无法确认",
                    "official_website": "Not Found",
                    "evidence_summary": f"请求失败：{category}。",
                    "status": "低置信度",
                    "reason": "请求失败，需要重新核验。"
                }, [])

            results[index] = result
            # 仅主线程写文件；保留原始顺序，逐条保存。
            save_results([results[i] for i in sorted(results)])
            elapsed = time.monotonic() - started
            print(f"[进度 {len(results)}/{total}] {name} | "
                  f"{result['status']} | {result['official_website']} | "
                  f"耗时 {elapsed:.1f} 秒", flush=True)

    print(f"\n全部企业核验结束；耗时 {time.monotonic() - started:.1f} 秒", flush=True)
    print(f"错误统计: {dict(errors) if errors else '无最终失败'}", flush=True)
    print(f"输出文件: {OUTPUT_MD}", flush=True)


if __name__ == "__main__":
    import argparse
    argparse.ArgumentParser(description=__doc__).parse_args()
    main()
