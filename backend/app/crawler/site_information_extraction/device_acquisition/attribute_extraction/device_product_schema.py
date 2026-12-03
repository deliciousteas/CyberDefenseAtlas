"""模型只返回业务属性与置信度；程序补充身份和来源。"""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator
from uuid import UUID

class DeviceProduct(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1)
    device_form: Literal['软件', '硬件']
    region: Literal['美国', '台湾']
    vendor: str = Field(min_length=1)
    device_specs: str = Field(min_length=1)
    confidence: Literal['高', '中', '低']

    @field_validator('name', 'vendor', 'device_specs')
    @classmethod
    def meaningful_text(cls, value):
        value = value.strip()
        if value.casefold() in ('', '未知', '未找到', 'unknown', 'not found', 'null'):
            raise ValueError('必填字段缺少有效值')
        return value

class ProductExtraction(BaseModel):
    model_config = ConfigDict(extra='forbid')
    products: list[DeviceProduct]
    rejected_products: list['RejectedProduct'] = Field(default_factory=list)


class RejectedProduct(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1)
    missing_fields: list[Literal['name','device_form','region','vendor','device_specs']] = Field(min_length=1)
    reason: str = Field(min_length=1)


class DeviceSource(BaseModel):
    model_config = ConfigDict(extra='allow')
    url: str = Field(min_length=1)
    markdown_file: str = Field(min_length=1)


class DeviceMetadata(BaseModel):
    model_config = ConfigDict(extra='allow')
    device_id: UUID
    confidence: Literal['高','中','低']
    sources: list[DeviceSource] = Field(min_length=1)
    region_evidence: dict
    cve_search: 'CveSearchSummary'


class CveSearchSummary(BaseModel):
    model_config = ConfigDict(extra='forbid')
    status: Literal['matched','not_matched']


class AcquiredDevice(BaseModel):
    """Validate the device-centric disk record; no page or classification wrapper."""
    model_config = ConfigDict(extra='forbid')
    name: str
    device_form: Literal['软件','硬件']
    region: Literal['美国','台湾']
    vendor: str
    device_specs: str
    metadata: DeviceMetadata
    cve: list[dict] | None = None

    @field_validator('name','vendor','device_specs')
    @classmethod
    def meaningful_text(cls,value):
        return DeviceProduct.meaningful_text(value)


ProductExtraction.model_rebuild()
DeviceMetadata.model_rebuild()
AcquiredDevice.model_rebuild()
