from pathlib import Path
def read_device_evidence(device, input_path):
    """仅访问本次结果目录内的已保存正文；目录外引用直接拒绝。"""
    root = Path(input_path).resolve().parent
    evidence = []
    for source in device['sources']:
        text = source['description'] or ''
        relative_path = source.get('markdown_file')
        if relative_path:
            target = (root / relative_path).resolve()
            if not target.is_relative_to(root):
                raise ValueError('正文路径越过输入目录边界')
            if target.is_file():
                text = target.read_text(encoding='utf-8')
        evidence.append({'record_id': source['record_id'], 'url': source['url'], 'text': text})
    return evidence
