"""Environment-backed configuration with safe defaults."""
from dataclasses import dataclass
import os
from pathlib import Path
import tomllib

@dataclass(frozen=True)
class Settings:
    environment: str = "development"
    standalone: bool = True
    network_default: str = "deny"
    default_permission: str = "suggest"
    max_retries: int = 2
    require_citations: bool = True

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            environment=os.getenv("EDITH_ENV", "development"),
            network_default=os.getenv("EDITH_NETWORK_MODE", "deny-by-default").removesuffix("-by-default"),
            default_permission=os.getenv("EDITH_DEFAULT_PERMISSION", "suggest"),
            max_retries=max(0, int(os.getenv("EDITH_MAX_RETRIES", "2"))),
        )

    @classmethod
    def from_toml(cls, path: str | Path) -> "Settings":
        data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
        runtime = data.get("runtime", {})
        sandbox = data.get("sandbox", {})
        permissions = data.get("permissions", {})
        web = data.get("web", {})
        return cls(environment=runtime.get("environment", "development"),
                   standalone=runtime.get("standalone", True),
                   network_default=sandbox.get("network_default", "deny"),
                   default_permission=permissions.get("default_level", "suggest"),
                   max_retries=2, require_citations=web.get("require_citations", True))
