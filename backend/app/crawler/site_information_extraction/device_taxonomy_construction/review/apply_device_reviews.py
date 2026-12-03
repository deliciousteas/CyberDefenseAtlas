"""校验并应用人工审核清单；流水线调用，审核文件不自动生成结论。"""
import copy


def apply_reviews(devices, reviews, taxonomy, evidence_by_id, strict_v3=False,strict_v4=False):
    reviewed_devices = copy.deepcopy(devices)
    indexed = {device['device_id']: device for device in reviewed_devices}
    classes = {item['id'] for item in taxonomy['classes'] if item['level'] == 2}
    capabilities = {item['id'] for item in taxonomy['capabilities']}
    for review in reviews:
        device = indexed[review['device_id']]
        if strict_v4 or 'classification' in review:
            from backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.classification_schema import ClassificationSuggestion
            from backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.classify_device_evidence import validate_suggestion
            from backend.app.shared.device_records.classification_formats import readable_to_internal
            if review.get('status')=='待审核':continue
            if review.get('status')!='已审核' or not review.get('reviewer') or not review.get('reviewed_at'):
                raise ValueError('已审核结论必须记录中文状态、审核人和时间')
            result=validate_suggestion(ClassificationSuggestion.model_validate(review.get('classification')),evidence_by_id[device['device_id']],taxonomy)
            device.update(readable_to_internal(result.model_dump(),taxonomy))
            device.update(review_status='approved',classification_status='reviewed',review={k:review[k] for k in ('reviewer','reviewed_at')})
            continue
        if not review.get('reviewer') or not review.get('reviewed_at'):
            raise ValueError('审核必须记录 reviewer 和 reviewed_at')
        source_texts = {item['record_id']: item['text'] for item in evidence_by_id[device['device_id']]}

        if strict_v3 or 'category_confidence' in device or 'category_confidence' in review:
            from backend.app.crawler.site_information_extraction.device_taxonomy_construction.category_and_capability.legacy_classification_schema import ClassificationSuggestion,validate_suggestion
            # New batches use the same rules for suggestions and review overrides.
            result=validate_suggestion(ClassificationSuggestion.model_validate({
                'category_id':review.get('category_id'),
                'category_confidence':review.get('category_confidence'),
                'category_basis':review.get('category_basis'),
                'category_evidence':review.get('category_evidence'),
                'reason':review.get('classification_reason'),
                'capabilities':review.get('capabilities',[])}),evidence_by_id[device['device_id']],taxonomy)
            device.update(result.model_dump(exclude={'reason','device_form'}))
            device['classification_reason']=result.reason

        def verify(evidence):
            if not evidence or len(evidence.get('quote', '')) < 4:
                raise ValueError('审核缺少原文证据')
            if evidence['quote'] not in source_texts.get(evidence['record_id'], ''):
                raise ValueError('审核证据不在原始正文中')

        category_id = review.get('category_id')
        if category_id:
            if category_id not in classes:
                raise ValueError('审核类别不存在或不是二级类')
            if 'category_confidence' not in device:verify(review.get('category_evidence'))
        for item in review.get('capabilities', []):
            if item['capability_id'] not in capabilities:
                raise ValueError('审核能力不存在')
            if 'category_confidence' not in device:verify(item['evidence'])
        if len({item['capability_id'] for item in review.get('capabilities', [])}) != len(review.get('capabilities', [])):
            raise ValueError('审核能力重复')
        device['category_id'] = category_id
        device['category_evidence'] = review.get('category_evidence') if category_id else None
        device['capabilities'] = copy.deepcopy(review.get('capabilities', []))
        device['review_status'] = 'approved'
        device['classification_status'] = 'reviewed'
        device['review'] = {key: review[key] for key in ('reviewer', 'reviewed_at')}
        for decision in review.get('vulnerabilities', []):
            candidate = next(item for item in device['vulnerabilities'] if item['cve_id'] == decision['cve_id'])
            if decision['association_status'] not in ('confirmed', 'rejected', 'candidate'):
                raise ValueError('无效漏洞关联状态')
            if not decision.get('source_url') or not decision.get('quote'):
                raise ValueError('漏洞审核必须保留证据来源及原文')
            if 'product_matches' in candidate and 'cve_description' in candidate:
                device.setdefault('metadata', {}).setdefault('cve_reviews', {})[decision['cve_id']] = copy.deepcopy(decision)
            else:
                candidate['association_status'] = decision['association_status']
                candidate['review_evidence'] = decision
    devices[:] = reviewed_devices
    return devices
