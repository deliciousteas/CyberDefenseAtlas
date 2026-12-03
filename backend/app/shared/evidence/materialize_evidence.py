import hashlib
from pathlib import Path

def materialize_evidence(devices, input_path, output_dir):
    root = Path(input_path).resolve().parent
    output = output_dir.resolve()
    for device in devices:
        for source in device['sources']:
            relative = source.get('markdown_file')
            if not relative:
                continue
            path = (root / relative).resolve()
            if not path.is_relative_to(root):
                raise ValueError('正文路径越过输入目录')
            if not path.is_file():
                raise FileNotFoundError(path)
            destination = output / 'evidence' / (hashlib.sha256((device['device_id'] + source['record_id']).encode()).hexdigest() + '.md')
            destination.parent.mkdir(exist_ok=True)
            destination.write_bytes(path.read_bytes())
            source.setdefault('original_markdown_file', relative)
            source['markdown_file'] = destination.relative_to(output).as_posix()
