"""公开分类结构与设备 JSON 一一对应。"""
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,model_validator

class Evidence(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    source_url: str=Field(min_length=1,description='引文所在网页的 URL')
    quote: str=Field(min_length=4,description='逐字摘录正文，禁止翻译或引用摘要')

class Judgement(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    confidence: Literal['高','中','低']=Field(description='判断确定程度，推断必须为低，不是效果评分')
    classification_reason: str=Field(min_length=1,description='自然语言说明依据、推断及局限，不规定开头')
    evidence: Evidence | None=None

    @model_validator(mode='after')
    def require_evidence(self):
        if self.confidence in ('高','中') and self.evidence is None:
            raise ValueError('中、高置信度必须提供原文引文；缺少直接依据时使用低置信度并说明推断')
        return self

class DeviceCategory(Judgement):
    first_devices_class: str=Field(min_length=1,description='词表中的完整一级类别中文名称')
    second_devices_class: str=Field(min_length=1,description='词表中的完整二级类别中文名称，须属于一级类别')

class DefenseCapability(Judgement):
    capability_name: str=Field(min_length=1,description='已有能力词表中的完整中文名称')

class ClassificationSuggestion(BaseModel):
    model_config=ConfigDict(extra='forbid')
    category: DeviceCategory
    capability: list[DefenseCapability]=Field(min_length=1,description='一项或多项不重复的防御能力')
