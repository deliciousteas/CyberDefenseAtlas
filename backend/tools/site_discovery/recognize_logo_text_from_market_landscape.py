from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT

from backend.app.shared.project_paths import REPOSITORY_ROOT, CONFIG_DIRECTORY, SITE_REFERENCE_DIRECTORY

import json
import time
import html
from pathlib import Path
from html.parser import HTMLParser

import requests


# ==========================================
# 1. API 配置
# ==========================================

JOB_URL = "https://paddleocr.aistudio-app.com/api/v2/ocr/jobs"
MODEL = "PaddleOCR-VL-1.6"

CURRENT_DIR = SITE_REFERENCE_DIRECTORY/"data/company"

# backend/app/config
CONFIG_DIR = CONFIG_DIRECTORY

# API Key
KEY_PATH = CONFIG_DIR / "paddleOCR_config" / "paddleOCR.key"

def load_ocr_headers():
    if not KEY_PATH.is_file():
        raise FileNotFoundError(f'OCR key file not found: {KEY_PATH}')
    token = KEY_PATH.read_text(encoding='utf-8-sig').strip()
    if not token:
        raise ValueError('OCR key file is empty')
    return {'Authorization': f'Bearer {token}'}


OPTIONAL_PAYLOAD = {
    "useDocOrientationClassify": False,
    "useDocUnwarping": False,
    "useChartRecognition": False,
}


# ==========================================
# 2. 输入与输出配置
# ==========================================

# 两个输入文件夹
INPUT_DIRS = [
    CURRENT_DIR/'TW_company/TW_cypherspace_33卡片',
    CURRENT_DIR/'USA_company/USA_CYBERscape_900张卡片',
]

# 每个文件夹最多测试 5 张
# 设置为 None 表示处理该文件夹下全部 PNG
MAX_TEST_IMAGES_PER_DIR = None

# 输出目录
OUTPUT_DIR = CURRENT_DIR / "output"

POLL_INTERVAL = 5
MAX_WAIT_SECONDS = 300


# ==========================================
# 3. 获取两个文件夹中的 PNG
# ==========================================

def collect_images():
    """分别获取两个文件夹中按文件名排序的 PNG 图片。"""

    image_tasks = []

    for dir_index, input_dir in enumerate(INPUT_DIRS, start=1):

        if not input_dir.is_dir():
            print(f"文件夹不存在，跳过: {input_dir}")
            continue

        images = sorted(
            [
                p for p in input_dir.iterdir()
                if p.is_file() and p.suffix.lower() == ".png"
            ],
            key=lambda p: p.name
        )

        if MAX_TEST_IMAGES_PER_DIR is not None:
            images = images[:MAX_TEST_IMAGES_PER_DIR]

        for image_path in images:
            image_tasks.append(
                (dir_index, input_dir, image_path)
            )

        print(
            f"输入目录 {dir_index}: {input_dir.name}, "
            f"图片数量: {len(images)}"
        )

    return image_tasks


# ==========================================
# 4. 提交 OCR 任务
# ==========================================

def submit_ocr_job(image_path):
    """上传单张 PNG 图片，获取 jobId。"""

    data = {
        "model": MODEL,
        "optionalPayload": json.dumps(OPTIONAL_PAYLOAD)
    }

    with open(image_path, "rb") as f:
        response = requests.post(
            JOB_URL,
            headers=load_ocr_headers(),
            data=data,
            files={
                "file": (
                    image_path.name,
                    f,
                    "image/png"
                )
            },
            timeout=60
        )

    if response.status_code != 200:
        raise RuntimeError(
            f"任务提交失败: HTTP {response.status_code}, "
            f"{response.text[:1000]}"
        )

    response_data = response.json()
    job_id = response_data["data"]["jobId"]

    print(f"任务提交成功: {job_id}")

    return job_id


# ==========================================
# 5. 轮询 OCR 任务
# ==========================================

def wait_for_result(job_id):
    """等待 OCR 完成，返回 JSONL 下载地址。"""

    start_time = time.monotonic()

    while time.monotonic() - start_time < MAX_WAIT_SECONDS:

        response = requests.get(
            f"{JOB_URL}/{job_id}",
            headers=load_ocr_headers(),
            timeout=30
        )

        response.raise_for_status()

        data = response.json()["data"]
        state = data["state"]

        if state == "done":
            return data["resultUrl"]["jsonUrl"]

        elif state == "failed":
            raise RuntimeError(
                data.get("errorMsg", "未知 OCR 错误")
            )

        elif state in ("pending", "running"):
            print(f"任务状态: {state}")

        else:
            raise RuntimeError(f"未知任务状态: {state}")

        time.sleep(POLL_INTERVAL)

    raise TimeoutError(f"OCR 任务超时: {job_id}")


# ==========================================
# 6. 提取 parsing_res_list
# ==========================================

def find_parsing_res_list(obj):
    """递归查找 parsing_res_list。"""

    if isinstance(obj, dict):

        if isinstance(obj.get("parsing_res_list"), list):
            return obj["parsing_res_list"]

        for value in obj.values():
            result = find_parsing_res_list(value)

            if result is not None:
                return result

    elif isinstance(obj, list):

        for item in obj:
            result = find_parsing_res_list(item)

            if result is not None:
                return result

    return None


# ==========================================
# 7. 从 HTML 的 td 标签提取文本
# ==========================================

class TDTextParser(HTMLParser):
    """只提取 td 标签内部的文本。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)

        self.td_depth = 0
        self.current_text = []
        self.cells = []

    def handle_starttag(self, tag, attrs):

        if tag.lower() == "td":

            if self.td_depth == 0:
                self.current_text = []

            self.td_depth += 1

    def handle_endtag(self, tag):

        if tag.lower() == "td" and self.td_depth > 0:

            self.td_depth -= 1

            if self.td_depth == 0:

                text = " ".join(
                    "".join(self.current_text).split()
                )

                if text:
                    self.cells.append(text)

                self.current_text = []

    def handle_data(self, data):

        if self.td_depth > 0:
            self.current_text.append(data)


def extract_company_names(block_content):
    """提取 td 标签中的企业名称。"""

    if not isinstance(block_content, str):
        return []

    content = html.unescape(block_content)

    parser = TDTextParser()
    parser.feed(content)
    parser.close()

    return parser.cells


# ==========================================
# 8. 下载并解析 OCR 结果
# ==========================================

def download_ocr_result(jsonl_url):
    """下载 JSONL，提取 parsing_res_list.block_content。"""

    response = requests.get(
        jsonl_url,
        timeout=60
    )

    response.raise_for_status()

    raw_jsonl = response.text

    parsing_results = []

    for line in raw_jsonl.splitlines():

        if not line.strip():
            continue

        record = json.loads(line)

        parsing_res_list = find_parsing_res_list(record)

        if parsing_res_list is None:
            continue

        for item in parsing_res_list:

            if not isinstance(item, dict):
                continue

            block_content = item.get("block_content")

            if isinstance(block_content, str):
                parsing_results.append({
                    "block_content": block_content
                })

    if not parsing_results:
        raise ValueError(
            "没有找到有效的 parsing_res_list.block_content"
        )

    return parsing_results


# ==========================================
# 9. 保存单张图片结果
# ==========================================

def save_result(
    dir_index,
    input_dir,
    image_path,
    parsing_results
):
    """保存单张图片的 JSON 和 Markdown。"""

    # 按输入目录区分，避免不同文件夹中同名图片覆盖
    source_dir = OUTPUT_DIR / (
        f"input_{dir_index}_{input_dir.name}"
    )

    result_dir = source_dir / image_path.stem

    result_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    # 9.1 保存 JSON
    json_data = {
        "source_image": image_path.name,
        "model": MODEL,
        "parsing_res_list": parsing_results
    }

    json_path = result_dir / "result.json"

    json_path.write_text(
        json.dumps(
            json_data,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    # 9.2 提取企业名称
    company_names = []

    for item in parsing_results:

        names = extract_company_names(
            item["block_content"]
        )

        company_names.extend(names)

    # 9.3 保存 Markdown
    md_path = result_dir / "result.md"

    if company_names:

        markdown = "\n".join(
            f"- {name}" for name in company_names
        )

        md_path.write_text(
            markdown,
            encoding="utf-8"
        )

        print(f"企业名称数量: {len(company_names)}")

    else:

        if md_path.exists():
            md_path.unlink()

        print("没有提取到有效企业名称，跳过 Markdown 文件")

    print(f"JSON 已保存: {json_path}")

    return md_path if company_names else None


# ==========================================
# 10. 汇总所有 Markdown
# ==========================================

def merge_markdown(md_files):
    """将所有单张图片的 Markdown 汇总为一个文件。"""

    sections = []

    for source_name, md_path in md_files:

        if not md_path.is_file():
            continue

        content = md_path.read_text(
            encoding="utf-8"
        ).strip()

        # 忽略空 Markdown
        if not content:
            continue

        sections.append(
            f"## {source_name}\n\n{content}"
        )

    if not sections:

        print("没有有效的 Markdown 内容，跳过汇总文件")
        return

    # 汇总文件
    summary_path = OUTPUT_DIR / "all_company_names.md"

    summary_content = (
        "# 企业名称识别汇总\n\n"
        + "\n\n".join(sections)
    )

    summary_path.write_text(
        summary_content,
        encoding="utf-8"
    )

    print("\n汇总文件生成成功")
    print(f"汇总图片数量: {len(sections)}")
    print(f"汇总文件路径: {summary_path}")


# ==========================================
# 11. 主函数
# ==========================================

def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    image_tasks = collect_images()

    print(f"\n本次待处理图片总数: {len(image_tasks)}")

    # 保存每张图片的 Markdown 路径及来源
    md_files = []

    for index, (
        dir_index,
        input_dir,
        image_path
    ) in enumerate(image_tasks, start=1):

        print(
            f"\n[{index}/{len(image_tasks)}] "
            f"{input_dir.name}/{image_path.name}"
        )

        try:

            # 提交 OCR 任务
            job_id = submit_ocr_job(image_path)

            # 等待任务完成
            jsonl_url = wait_for_result(job_id)

            # 下载并解析 JSONL
            parsing_results = download_ocr_result(
                jsonl_url
            )

            # 保存 JSON 和 Markdown
            md_path = save_result(
                dir_index,
                input_dir,
                image_path,
                parsing_results
            )

            if md_path is not None:

                source_name = (
                    f"{input_dir.name}/{image_path.name}"
                )

                md_files.append(
                    (source_name, md_path)
                )

            print(f"处理完成: {image_path.name}")

        except Exception as e:

            print(
                f"处理失败: {image_path.name}, "
                f"原因: {e}"
            )

    # 汇总所有 Markdown
    merge_markdown(md_files)

    print("\n全部测试结束")
    print(f"结果目录: {OUTPUT_DIR}")


if __name__ == "__main__":
    import argparse
    argparse.ArgumentParser(description=__doc__).parse_args()
    main()
