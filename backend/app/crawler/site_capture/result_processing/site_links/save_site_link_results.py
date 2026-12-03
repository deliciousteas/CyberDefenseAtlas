"""保存网站链接采集结果；由运行入口调用。"""
import json
import os
import tempfile

import yaml

from backend.app.crawler.site_capture.result_processing.site_links.build_site_link_results import build_site_link_results


def save_accessible_sites(accessible_sites, output_path):
    """保存可访问网址；结果格式可作为本程序的 YAML 输入。"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='\n',
                                         dir=output_path.parent, prefix='.accessible_sites_',
                                         suffix='.tmp', delete=False) as output_file:
            temp_path = output_file.name
            yaml.safe_dump({'sites': accessible_sites}, output_file,
                           allow_unicode=True, sort_keys=False)
        os.replace(temp_path, output_path)
    finally:
        if temp_path is not None and os.path.exists(temp_path):
            os.unlink(temp_path)


def save_site_link_results(records, reason, invalid_sites, output_path):
    """将采集结果写入 JSON。"""
    results = build_site_link_results(records, invalid_sites, reason)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"运行结束：{results['summary']}；输出: {output_path}", flush=True)
