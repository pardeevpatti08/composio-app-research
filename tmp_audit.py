import json
import os
import re
from pathlib import Path
from collections import Counter

root = Path(r'C:/Users/parde/OneDrive/Desktop/Composio')
data = root / 'data'

with open(data / 'apps.json', encoding='utf-8') as f:
    apps_payload = json.load(f)
apps = apps_payload.get('apps', apps_payload if isinstance(apps_payload, list) else [])
print('APPS_COUNT', len(apps))

for name in ['pass1.json', 'pass2.json']:
    p = data / name
    with open(p, encoding='utf-8') as f:
        records = json.load(f)
    print(name, 'COUNT', len(records))
    required_fields = ['name','category','one_line_description','auth_methods','self_serve','gate_type','api_surface','buildability','evidence_url','confidence']
    missing = []
    bad_types = []
    empty_fields = []
    for idx, r in enumerate(records):
        if not isinstance(r, dict):
            missing.append((idx, 'not_dict'))
            continue
        for field in required_fields:
            if field not in r:
                missing.append((idx, field))
            elif field == 'auth_methods' and not isinstance(r[field], list):
                bad_types.append((idx, field, type(r[field]).__name__))
            elif field == 'self_serve' and not isinstance(r[field], bool):
                bad_types.append((idx, field, type(r[field]).__name__))
            elif field == 'api_surface' and not isinstance(r[field], dict):
                bad_types.append((idx, field, type(r[field]).__name__))
            elif field == 'buildability' and not isinstance(r[field], dict):
                bad_types.append((idx, field, type(r[field]).__name__))
            elif field == 'confidence' and not isinstance(r[field], (int, float)) and r[field] is not None:
                bad_types.append((idx, field, type(r[field]).__name__))
            elif field == 'evidence_url' and (not isinstance(r[field], str) or not r[field].strip()):
                empty_fields.append((idx, field, r.get(field)))
            elif field == 'name' and (not isinstance(r[field], str) or not r[field].strip()):
                empty_fields.append((idx, field, r.get(field)))
            elif field == 'category' and (not isinstance(r[field], str) or not r[field].strip()):
                empty_fields.append((idx, field, r.get(field)))
            elif field == 'one_line_description' and (not isinstance(r[field], str) or not r[field].strip()):
                empty_fields.append((idx, field, r.get(field)))
        if isinstance(r, dict):
            api_surface = r.get('api_surface') or {}
            buildability = r.get('buildability') or {}
            for sub in ['type','breadth_estimate','mcp_exists']:
                if sub not in api_surface:
                    missing.append((idx, f'api_surface.{sub}'))
            for sub in ['verdict','blocker']:
                if sub not in buildability:
                    missing.append((idx, f'buildability.{sub}'))
    print('MISSING_FIELDS', missing[:10], 'COUNT', len(missing))
    print('BAD_TYPES', bad_types[:10], 'COUNT', len(bad_types))
    print('EMPTY_FIELDS', empty_fields[:10], 'COUNT', len(empty_fields))

# accuracy delta cross-check
with open(data / 'verification_report.json', encoding='utf-8') as f:
    v1 = json.load(f)
with open(data / 'verification_report_pass2.json', encoding='utf-8') as f:
    v2 = json.load(f)
with open(data / 'accuracy_delta.json', encoding='utf-8') as f:
    delta = json.load(f)
print('SAMPLE_MATCH', delta.get('sample') == v1.get('sample'))
print('PASS1_ACC', v1.get('accuracy', {}).get('overall'))
print('PASS2_ACC', v2.get('accuracy', {}).get('overall'))
print('DELTA_ACC', delta.get('pass1_accuracy', {}).get('overall'), delta.get('pass2_accuracy', {}).get('overall'), delta.get('overall_delta'))

# patterns recompute
with open(data / 'pass2.json', encoding='utf-8') as f:
    records = json.load(f)
auth = Counter(m for r in records for m in r.get('auth_methods', []) if isinstance(m, str))
blockers = Counter(r.get('buildability', {}).get('blocker', 'unknown') for r in records)
category_counts = Counter(r.get('category', 'unknown') for r in records)
print('TOP_AUTH', auth.most_common(3))
print('TOP_BLOCKER', blockers.most_common(3))
print('TOP_CATEGORY', category_counts.most_common(3))

# verify evidence_url and names count
with open(data / 'pass2.json', encoding='utf-8') as f:
    records = json.load(f)
url_count = sum(1 for r in records if isinstance(r, dict) and isinstance(r.get('evidence_url'), str) and r.get('evidence_url','').strip())
print('EVIDENCE_URL_COUNT', url_count)
print('SAMPLE_URLS', [(r.get('name'), r.get('evidence_url')) for r in records[:5] if isinstance(r, dict)])
