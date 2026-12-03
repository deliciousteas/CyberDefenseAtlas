"""Shared, side-effect-free path and port resolution for local startup."""
import os
from pathlib import Path
from backend.app.shared.project_rules import REPOSITORY_ROOT

NEW_BATCH = Path('backend/app/knowledge_base/results/graph_batches/demo')
HISTORICAL_BATCH = Path('backend/app/knowledge_base/results/legacy_demo')

def resolve_port(port=None):
    value = port if port is not None else os.environ.get('KB_API_PORT') or '8766'
    text = str(value).strip()
    if not text.isascii() or not text.isdecimal() or not 1 <= int(text) <= 65535:
        raise ValueError('Backend port must be an integer between 1 and 65535 (parameter or KB_API_PORT).')
    return int(text)

def resolve_startup(output_directory=None, port=None, repository_root=REPOSITORY_ROOT):
    root = Path(repository_root).resolve()
    resolved_port = resolve_port(port)
    if output_directory is not None:
        output = Path(output_directory)
        output = (root/output).resolve() if not output.is_absolute() else output.resolve()
        source = 'explicit'
    else:
        output = root/NEW_BATCH
        source = 'new'
        if not output.exists():
            output = root/HISTORICAL_BATCH
            source = 'historical'
    missing = [name for name in ('knowledge.ttl','taxonomy.json') if not (output/name).is_file()]
    if missing:
        raise ValueError(f'Knowledge batch is incomplete: {output}; missing {", ".join(missing)}. Build step 4 or specify --output-dir. No silent fallback is performed for an incomplete batch.')
    static = root/'frontend/dist'
    if not (static/'index.html').is_file():
        raise ValueError('Frontend build missing: frontend/dist/index.html. Run npm.cmd --prefix frontend ci --ignore-scripts and npm.cmd --prefix frontend run build from the project root.')
    return {'repository_root':root,'output_directory':output,'static_directory':static,'data_source':source,'port':resolved_port,'url':f'http://127.0.0.1:{resolved_port}'}
