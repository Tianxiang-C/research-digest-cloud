"""Regression for YAML 1.1 sexagesimal clocks serialized by YAML 1.2 web UI."""
from pathlib import Path

import pytest
import yaml

from digest.settings import ConfigSafeLoader, load_config


def test_unquoted_ten_fifteen_and_other_clock_scalars_stay_strings(tmp_path):
    config = """settings:
  timezone: Asia/Shanghai
  scan_interval_hours: 24
  delivery_strategy: dual
  legacy_schedule_mode: global
  legacy_global_delivery:
    frequency: weekly
    weekday: sunday
    time: 12:15
  dual_delivery:
    daily_time: 09:15
    daily_max_records: 30
    weekly_weekday: sunday
    weekly_time: 10:15
    weekly_max_detailed_papers: 8
    weekly_lookback_days: 7
    brief_excerpt_chars: 120
  email_delivery:
    mode: per_subscription
    time: 11:30
subscriptions:
  - id: example-topic
    name: Example
    enabled: true
    mode: query
    query: body image
    delivery:
      frequency: weekly
      weekday: sunday
      time: 14:15
"""
    # PyYAML 1.1 silently converts 10:15 to a base-60 integer (615).
    assert yaml.safe_load(config)["settings"]["dual_delivery"]["weekly_time"] == 615
    path = tmp_path / "console-saved.yaml"
    path.write_text(config, encoding="utf-8")
    parsed = load_config(path)
    settings = parsed["settings"]
    assert settings["dual_delivery"]["daily_time"] == "09:15"
    assert settings["dual_delivery"]["weekly_time"] == "10:15"
    assert settings["legacy_global_delivery"]["time"] == "12:15"
    assert settings["email_delivery"]["time"] == "11:30"
    assert parsed["subscriptions"][0]["delivery"]["time"] == "14:15"
    assert settings["dual_delivery"]["daily_max_records"] == 30
    assert isinstance(settings["dual_delivery"]["daily_max_records"], int)
    # A custom loader for our config must not alter library/global YAML parsing.
    assert yaml.safe_load("clock: 10:15")["clock"] == 615


def test_bad_unquoted_clock_is_still_rejected_instead_of_coerced(tmp_path):
    text = """settings:
  delivery_strategy: dual
  dual_delivery:
    daily_time: 09:15
    weekly_time: 25:00
subscriptions: []
"""
    path = tmp_path / "bad-time.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError, match="dual_delivery.weekly_time"):
        load_config(path)


def test_actual_repository_configuration_is_parsable():
    config = load_config()
    assert config["settings"]["dual_delivery"]["weekly_time"].count(":") == 1
    assert config["settings"]["dual_delivery"]["daily_time"].count(":") == 1
