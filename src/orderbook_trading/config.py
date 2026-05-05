"""Project configuration helpers."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class HyperliquidCredentials:
    """Hyperliquid credentials loaded from the repo .env file or process env."""

    private_key: str
    account_address: str
    testnet: bool

    @property
    def redacted_account_address(self) -> str:
        if len(self.account_address) < 10:
            return self.account_address
        return f"{self.account_address[:6]}...{self.account_address[-4:]}"


@dataclass(frozen=True)
class BinanceCredentials:
    """Binance API credentials loaded from the repo .env file or process env."""

    api_key: str
    api_secret: str
    testnet: bool

    @property
    def redacted_api_key(self) -> str:
        if len(self.api_key) < 10:
            return self.api_key
        return f"{self.api_key[:6]}...{self.api_key[-4:]}"


def _load_env_file(env_path: str | Path = ".env") -> dict[str, str]:
    path = Path(env_path)
    if not path.exists():
        return {}

    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip("'").strip('"')
        values[key.strip()] = value
    return values


def load_hyperliquid_credentials(
    *,
    testnet: bool,
    env_path: str | Path = ".env",
) -> HyperliquidCredentials:
    """Load Hyperliquid credentials for mainnet or testnet."""

    file_values = _load_env_file(env_path)
    prefix = "HYPERLIQUID_TESTNET_" if testnet else "HYPERLIQUID_"
    private_key_key = f"{prefix}PRIVATE_KEY"
    account_address_key = f"{prefix}ACCOUNT_ADDRESS"

    private_key = os.environ.get(private_key_key) or file_values.get(private_key_key, "")
    account_address = os.environ.get(account_address_key) or file_values.get(account_address_key, "")

    if not private_key:
        raise ValueError(f"Missing {private_key_key} in environment or {env_path}")
    if not account_address:
        raise ValueError(f"Missing {account_address_key} in environment or {env_path}")

    return HyperliquidCredentials(
        private_key=private_key.strip(),
        account_address=account_address.strip(),
        testnet=testnet,
    )


def load_binance_credentials(
    *,
    testnet: bool,
    env_path: str | Path = ".env",
) -> BinanceCredentials:
    """Load Binance API credentials for mainnet or testnet."""

    file_values = _load_env_file(env_path)
    prefix = "BINANCE_TESTNET_" if testnet else "BINANCE_"
    api_key_key = f"{prefix}API_KEY"
    api_secret_key = f"{prefix}API_SECRET"

    api_key = os.environ.get(api_key_key) or file_values.get(api_key_key, "")
    api_secret = os.environ.get(api_secret_key) or file_values.get(api_secret_key, "")

    if not api_key:
        raise ValueError(f"Missing {api_key_key} in environment or {env_path}")
    if not api_secret:
        raise ValueError(f"Missing {api_secret_key} in environment or {env_path}")

    return BinanceCredentials(
        api_key=api_key.strip(),
        api_secret=api_secret.strip(),
        testnet=testnet,
    )
