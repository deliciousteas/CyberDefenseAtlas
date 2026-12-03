"""类别唯一、能力非空，直接依据与推断采用不同校验规则。"""
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,model_validator


class Evidence(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    record_id: str
    quote: str=Field(min_length=4)


def validate_basis(basis,confidence,evidence,prefix='category_'):
    if basis=='inferred' and confidence!='低':
        raise ValueError(f'{prefix}basis=inferred 时，{prefix}confidence 必须为低；请纠正此字段，不得将推断改标为直接依据')
    if basis=='direct_evidence' and evidence is None:
        raise ValueError('直接依据必须附原文证据')


class CapabilitySuggestion(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    capability_id: str=Field(min_length=1)
    confidence: Literal['高','中','低']
    basis: Literal['direct_evidence','inferred']
    reason: str=Field(min_length=1)
    evidence: Evidence | None=None

    @model_validator(mode='after')
    def check_basis(self):
        validate_basis(self.basis,self.confidence,self.evidence,prefix='')
        return self


class ClassificationSuggestion(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    category_id: str=Field(min_length=1)
    category_confidence: Literal['高','中','低']
    category_basis: Literal['direct_evidence','inferred']
    category_evidence: Evidence | None=None
    reason: str=Field(min_length=1)
    capabilities: list[CapabilitySuggestion]=Field(min_length=1)
    # Historical model interface; never used to overwrite the acquired form.
    device_form: Literal['software','hardware'] | None=None

    @model_validator(mode='after')
    def check_basis(self):
        validate_basis(self.category_basis,self.category_confidence,self.category_evidence)
        return self


def validate_suggestion(result,evidence,taxonomy):
    classes={c['id'] for c in taxonomy['classes'] if c['level']==2}
    capabilities={c['id'] for c in taxonomy['capabilities']}
    sources={e['record_id']:e['text'] for e in evidence}
    if result.category_id not in classes:raise ValueError('历史类别不存在')
    seen=set()
    for item in result.capabilities:
        if item.capability_id not in capabilities or item.capability_id in seen:raise ValueError('历史能力不存在或重复')
        seen.add(item.capability_id)
    for item in [result.category_evidence,*[c.evidence for c in result.capabilities]]:
        if item is not None and item.quote not in sources.get(item.record_id,''):raise ValueError('历史引文无法定位')
    return result
