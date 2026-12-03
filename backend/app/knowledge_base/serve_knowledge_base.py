"""Serve an existing knowledge batch locally; no crawling, models, or CVE requests."""
from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT

import argparse
from functools import partial
from http.server import ThreadingHTTPServer

import json
from pathlib import Path
import sys

from backend.app.knowledge_base.query_service import startup_config as startup
# Compatibility import for existing HTTP handler consumers; no model or network work on import.
def __getattr__(name):
    if name == 'KnowledgeHandler':
        from backend.app.knowledge_base.query_service import handle_knowledge_requests as handle_knowledge_requests_module
        return handle_knowledge_requests_module.KnowledgeHandler
    raise AttributeError(name)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=None, help='Batch path; relative paths use the project root')
    parser.add_argument('--port', type=int, default=None, help='Backend port; overrides KB_API_PORT (default 8766)')
    parser.add_argument('--check', action='store_true', help='Validate paths and dependencies without starting a server')
    args = parser.parse_args()
    try:
        config = startup.resolve_startup(args.output_dir,args.port)
        try:
            import rdflib
        except ImportError as exc:
            raise ValueError('Missing dependency rdflib; install project requirements in .venv.') from exc
    except ValueError as exc:
        parser.error(str(exc))
    if args.check:
        print(json.dumps({**{key:str(value) if isinstance(value,Path) else value for key,value in config.items()},'python_executable':sys.executable,'check':'ok'},ensure_ascii=True))
        return 0
    try:
        taxonomy = json.loads((config['output_directory']/'taxonomy.json').read_text(encoding='utf-8'))
        from backend.app.knowledge_base.query_service import query_knowledge_graph as query_knowledge_graph_module
        store = query_knowledge_graph_module.KnowledgeStore(config['output_directory']/'knowledge.ttl',taxonomy)
        from backend.app.knowledge_base.query_service.handle_knowledge_requests import KnowledgeHandler as handler_class
        handler_class.store = store
        server = ThreadingHTTPServer(('127.0.0.1',config['port']),partial(handler_class,directory=str(config['static_directory'])))
    except (OSError,ValueError,KeyError) as exc:
        parser.error(f'Cannot load batch or bind local port: {exc}')
    print(f"Data source: {config['data_source']}; batch: {config['output_directory']}",flush=True)
    print(config['url'],flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0

if __name__ == '__main__':
    raise SystemExit(main())
