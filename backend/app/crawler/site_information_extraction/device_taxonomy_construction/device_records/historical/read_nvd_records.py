"""仅解析历史 NVD 响应，不提供网络查询。"""
def parse_nvd_candidates(payload):
    candidates = []
    for entry in payload.get('vulnerabilities', []):
        cve = entry['cve']
        if cve.get('vulnStatus') == 'Rejected':
            continue
        candidates.append({
            'cve_id': cve['id'], 'association_status': 'candidate',
            'match_basis': 'vendor_product_keyword_search',
            'description': cve.get('descriptions', []),
            'affected': cve.get('configurations', []),
            'weaknesses': cve.get('weaknesses', []), 'metrics': cve.get('metrics', {}),
            'references': cve.get('references', []),
            'source': 'https://nvd.nist.gov/vuln/detail/' + cve['id'],
            'version_assessment': 'not_assessed', 'review_evidence': None})
    return candidates
