"""基础配置：字典与编码规则。"""

from pydantic import BaseModel, ConfigDict, Field


class DictTypeIn(BaseModel):
    type_code: str = Field(min_length=1, max_length=32)
    type_name: str = Field(min_length=1, max_length=64)
    remark: str = Field(default="", max_length=255)
    status: int = 1


class DictTypeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type_code: str
    type_name: str
    remark: str
    status: int


class DictItemIn(BaseModel):
    type_code: str = Field(min_length=1, max_length=32)
    item_code: str = Field(min_length=1, max_length=32)
    item_name: str = Field(min_length=1, max_length=64)
    sort: int = 0
    status: int = 1


class DictItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type_code: str
    item_code: str
    item_name: str
    sort: int
    status: int


class CodeRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    biz_type: str
    biz_name: str
    prefix: str
    date_format: str
    seq_length: int
    current_seq: int
    seq_date: str


class CodeRuleIn(BaseModel):
    prefix: str = Field(min_length=1, max_length=16)
    date_format: str = Field(default="yyyyMMdd", max_length=16)
    seq_length: int = Field(default=3, ge=1, le=8)
