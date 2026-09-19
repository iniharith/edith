"""Environment-backed configuration with safe defaults."""
from dataclasses import dataclass
import os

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
