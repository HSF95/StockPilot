"""出入参模型。

约定：
- *In 为请求体，必填字段不设默认值，可选字段给安全默认值；
- *Out 为响应体，金额与数量一律用 float 输出，前端拿到即为数字，
  避免 Decimal 在 JSON 中被序列化成字符串导致图表算不了；
- 所有 *Out 都开启 from_attributes，可直接 validate ORM 对象。
"""

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int


class IdsIn(BaseModel):
    ids: list[int] = Field(min_length=1)


class StatusIn(BaseModel):
    status: int = Field(ge=0, le=1)
