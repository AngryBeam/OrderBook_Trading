"""Helpers for parsing and applying StrategyConfig overrides."""

from __future__ import annotations

from dataclasses import fields, replace

from orderbook_trading.settings import StrategyConfig


def coerce_override_value(field_name: str, raw_value: str) -> object:
    field_map = {field.name: field for field in fields(StrategyConfig)}
    if field_name not in field_map:
        raise ValueError(f"Unknown StrategyConfig field: {field_name}")
    current_default = getattr(StrategyConfig(), field_name)
    if isinstance(current_default, bool):
        return raw_value.strip().lower() in {"1", "true", "yes", "on"}
    if isinstance(current_default, int) and not isinstance(current_default, bool):
        return int(raw_value)
    if isinstance(current_default, float):
        return float(raw_value)
    return raw_value


def parse_overrides(raw_overrides: list[str]) -> dict[str, object]:
    overrides: dict[str, object] = {}
    for raw in raw_overrides:
        if "=" not in raw:
            raise ValueError(f"Override must be field=value, got: {raw}")
        field_name, raw_value = raw.split("=", 1)
        overrides[field_name.strip()] = coerce_override_value(field_name.strip(), raw_value.strip())
    return overrides


def parse_profile_overrides(raw_profile_overrides: list[str]) -> dict[str, dict[str, object]]:
    parsed: dict[str, dict[str, object]] = {}
    for raw in raw_profile_overrides:
        if "=" not in raw or "." not in raw.split("=", 1)[0]:
            raise ValueError(f"Profile override must be profile.field=value, got: {raw}")
        left, raw_value = raw.split("=", 1)
        profile_name, field_name = left.split(".", 1)
        parsed.setdefault(profile_name.strip(), {})[field_name.strip()] = coerce_override_value(field_name.strip(), raw_value.strip())
    return parsed


def apply_config_overrides(
    cfg: StrategyConfig,
    *,
    global_overrides: dict[str, object],
    profile_overrides: dict[str, dict[str, object]],
) -> StrategyConfig:
    overrides = dict(global_overrides)
    overrides.update(profile_overrides.get(cfg.strategy_profile, {}))
    return replace(cfg, **overrides) if overrides else cfg


def format_override_args(
    *,
    global_overrides: dict[str, object],
    profile_overrides: dict[str, dict[str, object]],
) -> list[str]:
    args: list[str] = []
    for field_name, value in global_overrides.items():
        args.extend(["--override", f"{field_name}={value}"])
    for profile_name, overrides in profile_overrides.items():
        for field_name, value in overrides.items():
            args.extend(["--profile-override", f"{profile_name}.{field_name}={value}"])
    return args
