
"""清除已有规整批次中的 platform 形态，保留审计并重新导出本体。"""
from pathlib import Path as _BootstrapPath
import sys as _bootstrap_sys
_bootstrap_root = next(parent for parent in _BootstrapPath(__file__).resolve().parents if (parent/'backend/app/shared/project_paths.py').is_file() and (parent/'frontend/package.json').is_file())
if str(_bootstrap_root) not in _bootstrap_sys.path:
    _bootstrap_sys.path.insert(0, str(_bootstrap_root))
from backend.app.shared.project_paths import REPOSITORY_ROOT

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from backend.app.knowledge_base.ontology.build_ontology_graph import build_graph
from backend.app.shared.json_storage import write_json


def migrate_directory(directory):
    path = directory / 'devices.json'
    devices = json.loads(path.read_text(encoding='utf-8'))
    changes = []
    for device in devices:
        if device.get('device_form') == 'platform':
            changes.append({'device_id': device['device_id'], 'field': 'device_form',
                            'previous_value': 'platform', 'new_value': None,
                            'reason': '设备形态仅允许软件或硬件，已有证据未经形态专门审核'})
            device['device_form'] = None
    if changes:
        write_json(path, devices)
        audit_path = directory / 'device_form_migration.json'
        audit = json.loads(audit_path.read_text(encoding='utf-8')) if audit_path.exists() else []
        audit.append({'migrated_at': datetime.now(timezone.utc).isoformat(), 'changes': changes})
        write_json(audit_path, audit)
        taxonomy = json.loads((directory / 'taxonomy.json').read_text(encoding='utf-8'))
        graph = build_graph(taxonomy, devices)
        graph.serialize(directory / 'knowledge.ttl', format='turtle')
        report_path = directory / 'report.json'
        if report_path.exists():
            report = json.loads(report_path.read_text(encoding='utf-8'))
            report['triples'] = len(graph)
            write_json(report_path, report)
    return len(changes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directories', nargs='+', type=Path)
    args = parser.parse_args()
    for directory in args.directories:
        print(f'{directory.name}: {migrate_directory(directory)} records cleared')


if __name__ == '__main__':
    main()
