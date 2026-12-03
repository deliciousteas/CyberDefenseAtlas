from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT

from backend.app.shared.project_paths import REPOSITORY_ROOT, CONFIG_DIRECTORY, SITE_REFERENCE_DIRECTORY

import html
import json
import re
from html.parser import HTMLParser
from pathlib import Path


# ==========================================
# 1. 路径配置
# ==========================================

BASE_DIR = SITE_REFERENCE_DIRECTORY/"data/company"
OUTPUT_DIR = BASE_DIR / "OCR_output"

INPUT_DIRS = [
    OUTPUT_DIR / "input_1_TW_cypherspace_33卡片",
    OUTPUT_DIR / "input_2_USA_CYBERscape_900张卡片",
]

OUTPUT_MD = OUTPUT_DIR / "all_company_names_merged.md"

# ==========================================
# 2. 文本清洗
# ==========================================

def normalize_company_name(value):
    """清洗企业名称，保留原始名称语义。"""

    if not isinstance(value, str):
        return None

    value = html.unescape(value)
    value = re.sub(r"\s+", " ", value).strip()

    # 去除 Markdown 列表标记
    value = re.sub(r"^[-*+]\s+", "", value)
    value = re.sub(r"^\d+[.)]\s+", "", value)

    # 去除行首行尾的 Markdown 代码标记
    value = value.strip("`").strip()

    if not value:
        return None

    if value.lower().startswith("<img"):
        return None

    if value.startswith("!["):
        return None

    # 排除 Markdown 标题和表格分隔线
    if value.startswith("#"):
        return None

    if re.fullmatch(r"[-:| ]+", value):
        return None

    if value.lower() in {
        "company name",
        "company names",
        "source folder",
        "source file",
    }:
        return None

    return value


# ==========================================
# 3. HTML 文本解析
# ==========================================

class BlockContentParser(HTMLParser):
    """提取 HTML 中的 td 文本，同时支持普通文本。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)

        self.has_td = False
        self.td_depth = 0

        self.current_cell = []
        self.td_cells = []
        self.all_text = []

    def handle_starttag(self, tag, attrs):

        tag = tag.lower()

        if tag == "td":

            self.has_td = True

            if self.td_depth == 0:
                self.current_cell = []

            self.td_depth += 1

    def handle_endtag(self, tag):

        if tag.lower() == "td" and self.td_depth > 0:

            self.td_depth -= 1

            if self.td_depth == 0:

                cell_text = "".join(
                    self.current_cell
                ).strip()

                if cell_text:
                    self.td_cells.append(cell_text)

                self.current_cell = []

    def handle_data(self, data):

        self.all_text.append(data)

        if self.td_depth > 0:
            self.current_cell.append(data)

    def get_text(self):
        """优先返回 td 内部文本。"""

        if self.has_td:
            return self.td_cells

        plain_text = " ".join(self.all_text)

        return [plain_text] if plain_text.strip() else []


def extract_block_content(block_content):
    """提取 block_content 中的有效企业名称。"""

    if not isinstance(block_content, str):
        return []

    content = block_content.strip()

    if not content:
        return []

    # 过滤纯图片内容
    if content.lower().startswith("<img"):
        return []

    parser = BlockContentParser()
    parser.feed(content)
    parser.close()

    names = []

    for text in parser.get_text():

        name = normalize_company_name(text)

        if name:
            names.append(name)

    return names


# ==========================================
# 4. Markdown 提取
# ==========================================

def extract_markdown_names(md_path):
    """优先从 result.md 中提取企业名称。"""

    content = md_path.read_text(
        encoding="utf-8-sig"
    )

    names = []

    for line in content.splitlines():

        line = line.strip()

        if not line:
            continue

        # 过滤 Markdown 图片
        if line.startswith("!["):
            continue

        # 过滤 HTML 图片
        if line.lower().startswith("<img"):
            continue

        # 处理 Markdown 表格
        if line.startswith("|"):

            cells = [
                cell.strip()
                for cell in line.strip("|").split("|")
            ]

            if not cells:
                continue

            # 企业名称位于第一列
            line = cells[0]

        name = normalize_company_name(line)

        if name:
            names.append(name)

    return names


# ==========================================
# 5. JSON 结构解析
# ==========================================

def find_parsing_res_lists(obj):
    """递归查找 parsing_res_list 字段。"""

    if isinstance(obj, dict):

        for key, value in obj.items():

            if key == "parsing_res_list" and isinstance(value, list):
                yield value

            else:
                yield from find_parsing_res_lists(value)

    elif isinstance(obj, list):

        for item in obj:
            yield from find_parsing_res_lists(item)


def extract_json_names(json_path):
    """从 JSON 的 parsing_res_list.block_content 提取名称。"""

    data = json.loads(
        json_path.read_text(encoding="utf-8-sig")
    )

    names = []

    for parsing_res_list in find_parsing_res_lists(data):

        for item in parsing_res_list:

            if not isinstance(item, dict):
                continue

            block_content = item.get("block_content")

            names.extend(
                extract_block_content(block_content)
            )

    return names


# ==========================================
# 6. 遍历 OCR 结果目录
# ==========================================

def collect_result_directories(input_dir):
    """递归获取包含 result.md 或 result.json 的目录。"""

    result_dirs = set()

    for filename in ("result.md", "result.json"):

        for path in input_dir.rglob(filename):
            result_dirs.add(path.parent)

    return sorted(result_dirs)


def extract_from_result_dir(result_dir, input_dir):
    """MD 优先，JSON 兜底。"""

    md_path = result_dir / "result.md"
    json_path = result_dir / "result.json"

    names = []
    source_file = None

    # 优先读取 MD
    if md_path.is_file():

        names = extract_markdown_names(md_path)

        if names:
            source_file = md_path

    # MD 不存在、为空或未提取到名称时读取 JSON
    if not names and json_path.is_file():

        names = extract_json_names(json_path)

        if names:
            source_file = json_path

    if not names:
        return []

    records = []

    for name in names:

        records.append({
            "company_name": name,
            "source_folder": input_dir.name,
            "source_file": source_file.relative_to(
                OUTPUT_DIR
            ).as_posix(),
        })

    return records


# ==========================================
# 7. 汇总与完全匹配去重
# ==========================================

def extract_all_company_names():

    all_records = []
    seen_names = set()

    for input_dir in INPUT_DIRS:

        if not input_dir.is_dir():
            raise FileNotFoundError(
                f"OCR 输入目录不存在: {input_dir}"
            )

        result_dirs = collect_result_directories(
            input_dir
        )

        print(
            f"\n处理目录: {input_dir.name}"
        )

        print(
            f"发现 OCR 结果文件夹: {len(result_dirs)}"
        )

        for result_dir in result_dirs:

            records = extract_from_result_dir(
                result_dir,
                input_dir
            )

            for record in records:

                name = record["company_name"]

                # 完全匹配去重，保留首次出现记录
                if name in seen_names:
                    continue

                seen_names.add(name)
                all_records.append(record)

    return all_records


# ==========================================
# 8. 输出 Markdown
# ==========================================

def save_company_names(records):

    lines = [
        "# Company Names",
        "",
        f"Total Companies: {len(records)}",
        "",
        "| Company Name | Source Folder | Source File |",
        "|---|---|---|",
    ]

    for record in records:

        name = record["company_name"].replace("|", "\\|")
        folder = record["source_folder"].replace("|", "\\|")
        source = record["source_file"].replace("|", "\\|")

        lines.append(
            f"| {name} | {folder} | {source} |"
        )

    OUTPUT_MD.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8"
    )

    print("\n企业名称提取完成")
    print(f"唯一企业数量: {len(records)}")
    print(f"输出文件: {OUTPUT_MD}")


# ==========================================
# 9. Main
# ==========================================

def main():

    records = extract_all_company_names()

    save_company_names(records)


if __name__ == "__main__":
    import argparse
    argparse.ArgumentParser(description=__doc__).parse_args()
    main()
