"""默认读取虚构演示词表；真实使用时显式提供自有词表。"""
import hashlib
import re
from pathlib import Path

from backend.app.shared.project_rules import REPOSITORY_ROOT


from backend.app.shared.identifiers import stable_id

DEFAULT_TAXONOMY_PATH = REPOSITORY_ROOT / 'examples/demo/taxonomy.md'

def load_taxonomy(path=None):
    path = Path(path) if path is not None else DEFAULT_TAXONOMY_PATH
    if not path.is_absolute():
        path = REPOSITORY_ROOT / path
    path = path.resolve()
    content = path.read_text(encoding='utf-8-sig')
    required_sections = ('#### 一级分类', '#### 二级分类', '#### 设备实例归类规则', '**防御能力词表**')
    if any(section not in content for section in required_sections):
        raise ValueError(f'{path.name} 词表解析失败：缺少分类或防御能力词表章节')
    category_text = content.split('#### 一级分类', 1)[1].split('#### 设备实例归类规则', 1)[0]
    level = 1
    parent = None
    classes = []
    for line in category_text.splitlines():
        if line.startswith('#### 二级分类'):
            level = 2
        if line.startswith('**'):
            label = line.strip('* ')
            match = next((item for item in classes if item['name'] == label and item['level'] == 1), None)
            if match is None:
                raise ValueError(f'{path.name} 词表解析失败：二级分类引用未知一级类别 {label}')
            parent = match['id']
        if not line.startswith('|'):
            continue
        cells = [cell.strip() for cell in line.strip('|').split('|')]
        if len(cells) < 2 or not cells[0].endswith('设备'):
            continue
        classes.append({'id': stable_id('class_', cells[0]), 'name': cells[0],
                        'definition': cells[1], 'level': level, 'parent_id': parent})
    capability_text = re.split(r'^#{1,3}\s+', content.split('**防御能力词表**', 1)[1], maxsplit=1, flags=re.MULTILINE)[0]
    capabilities = []
    group = None
    for line in capability_text.splitlines():
        if line.startswith('**') and line.endswith('**'):
            label = line.strip('* ')
            match = next((item for item in classes if item['name'] == label), None)
            group = match['id'] if match else None
        if line.startswith('|'):
            cells = [cell.strip() for cell in line.strip('|').split('|')]
            if len(cells) < 2 or '（' not in cells[0]:
                continue
            name = cells[0].split('（', 1)[0]
            capabilities.append({'id': stable_id('capability_', name), 'name': name,
                                 'definition': cells[1], 'group_id': group,
                                 'reference_terms': re.findall(r'（(.*?)）', cells[0])})
    if (len(classes) != 32 or len({item['id'] for item in classes}) != 32
            or sum(item['level'] == 1 for item in classes) != 6
            or sum(item['level'] == 2 for item in classes) != 26 or not capabilities):
        raise ValueError(f'{path.name} 词表解析失败：必须包含 6 个一级类、26 个二级类和能力词表')
    source = path.relative_to(REPOSITORY_ROOT).as_posix() if path.is_relative_to(REPOSITORY_ROOT) else path.as_posix()
    return {'version': hashlib.sha256(content.encode('utf-8')).hexdigest(),
            'source': source, 'classes': classes, 'capabilities': capabilities}
