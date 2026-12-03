from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT

from backend.app.shared.project_paths import REPOSITORY_ROOT, CONFIG_DIRECTORY, SITE_REFERENCE_DIRECTORY
"""从高、中置信度的公司官网结果生成网站卡片。"""

import os
import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

import yaml


CONFIG_DIR = SITE_REFERENCE_DIRECTORY
GOV_MD = CONFIG_DIR / 'data/government and military/all_gov_mil_company_websites.md'
COMPANY_MD = CONFIG_DIR / 'data/company/OCR_output/all_company_websites.md'
SITES_YAML = CONFIG_DIR / 'sites.yaml'


def split_markdown_row(line):
    """按未转义的竖线拆分表格行，保留单元格中的转义竖线。"""
    cells, chars, index = [], [], 1
    while index < len(line):
        char = line[index]
        if char == '\\' and index + 1 < len(line) and line[index + 1] == '|':
            chars.append('|')
            index += 2
            continue
        if char == '|':
            cells.append(''.join(chars).strip())
            chars = []
        else:
            chars.append(char)
        index += 1
    if chars:
        cells.append(''.join(chars).strip())
    return cells


def read_markdown_table(path):
    """根据表头读取公司名称、网址和置信度等字段。"""
    required = {'Company Name', 'Official Website', 'Status (Score)'}
    header = None
    rows = []
    for number, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1):
        line = line.strip()
        if not line.startswith('|'):
            continue
        cells = split_markdown_row(line)
        if header is None:
            if required.issubset(cells):
                header = cells
            continue
        if all(re.fullmatch(r':?-{3,}:?', cell) for cell in cells):
            continue
        if len(cells) != len(header):
            raise ValueError(f'{path.name} 第 {number} 行有 {len(cells)} 列，预期 {len(header)} 列')
        rows.append(dict(zip(header, cells)))
    if header is None:
        raise ValueError(f'{path.name} 找不到必需的表头')
    return rows


def build_cards():
    """筛选高、中置信度并直接复制公司名称与网址。"""
    cards = []
    for path in (GOV_MD, COMPANY_MD):
        for row in read_markdown_table(path):
            if not re.fullmatch(r'(高置信度\s*\(\s*2\s*\)|中置信度\s*\(\s*1\s*\))', row['Status (Score)']):
                continue

            # 公司结果表没有地区字段，统一填 USA；政府表按来源路径判断。
            region = 'USA'
            if path == GOV_MD:
                source = row.get('Source Files', '')
                usa = re.search(r'(?<![A-Za-z])USA(?![A-Za-z])', source, re.I)
                tw = re.search(r'(?<![A-Za-z])TW(?![A-Za-z])', source, re.I)
                if not usa and tw:
                    region = 'TW'
                elif not usa and not tw:
                    raise ValueError(f"政府和来源缺少地区标记: {row['Company Name']}")

            cards.append({
                'name': row['Company Name'],
                'url': row['Official Website'],
                'site_type': 'Enterprise',
                'region': region,
                'status': 'unknown',
                'checked_at': None,
            })
    return cards


def main():
    """生成 YAML，备份原文件后写入；不在生成过程中清空原文件。"""
    cards = build_cards()
    if not cards:
        raise ValueError('没有可写入的公司记录，保留原 sites.yaml')
    data = {'sites': cards}
    content = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=120)
    if yaml.safe_load(content) != data:
        raise ValueError('YAML 校验失败，保留原 sites.yaml')

    if SITES_YAML.exists() and SITES_YAML.stat().st_size:
        backup = SITES_YAML.with_name(f'sites.backup-{datetime.now():%Y%m%d-%H%M%S-%f}.yaml')
        shutil.copy2(SITES_YAML, backup)
        print(f'原文件备份: {backup}')

    temp = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', newline='\n', dir=SITES_YAML.parent, prefix='.sites_', suffix='.tmp', delete=False) as file:
            temp = Path(file.name)
            file.write(content)
        os.replace(temp, SITES_YAML)
    finally:
        if temp is not None and temp.exists():
            temp.unlink()
    print(f'已写入 {len(cards)} 条网站记录: {SITES_YAML}')


if __name__ == '__main__':
    import argparse
    argparse.ArgumentParser(description=__doc__).parse_args()
    main()
