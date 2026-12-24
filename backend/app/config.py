import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


def _sanitize_proxy_env() -> None:
    """清理 NO_PROXY 中的 IPv6 项。

    openai/httpx 解析 NO_PROXY 时遇到 ``[::1]`` 会报 ``Invalid port: ':1]'``。
    DeepSeek 与 Ollama 均为直连，去掉 IPv6 项不影响正常访问。
    """
    for var in ("NO_PROXY", "no_proxy"):
        val = os.environ.get(var)
        if val:
            cleaned = [
                p.strip()
                for p in val.split(",")
                if p.strip() and p.strip() not in ("[::1]", "::1")
            ]
            os.environ[var] = ",".join(cleaned)


_sanitize_proxy_env()


class Settings(BaseSettings):
    app_name: str = "Plot Lens"
    data_dir: Path = BASE_DIR / "data"
    database_url: str = f"sqlite:///{BASE_DIR / 'data' / 'plot_lens.db'}"

    # 模型默认值（前端可在运行时覆盖）
    default_provider: str = "deepseek"
    default_base_url: str = "https://api.deepseek.com"
    default_model: str = "deepseek-flash"

    model_config = SettingsConfigDict(
        env_prefix="PLOTLENS_",
        env_file=str(BASE_DIR / ".env"),
        extra="ignore",
    )

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)


settings = Settings()
