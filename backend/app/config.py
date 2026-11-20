from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """运行配置，全部通过环境变量或 .env 注入，代码中不出现硬编码凭据。"""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite:///./wms.db"
    jwt_secret: str = "dev-only-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720

    # 路演应急开关：置为 false 时不校验令牌，直接以首个账号身份访问。
    # 仅用于本地演示，正式环境必须保持 true。
    auth_enabled: bool = True

    # /api/agent/execute 的共享令牌。留空表示不校验（内网联调期）；
    # 一旦填写，调用方必须带 X-Agent-Token 头，否则 401。
    agent_token: str = ""

    # 智能体写库存时的操作人展示名，落到单据 created_by 与流水 operator
    agent_operator: str = "智能助手"

    # Dify chatflow（拉取模式）。密钥只放 .env，不进仓库。
    dify_base_url: str = "http://192.1.80.109:33100"
    dify_api_key: str = ""
    dify_user: str = "wms-agent"
    dify_timeout: int = 120


settings = Settings()
