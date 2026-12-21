"""Bound Kling account-usage cache growth."""

from __future__ import annotations

from tools._kling import account


class _FakeClient:
    def __init__(self, index):
        self.base_url = "https://example.invalid"
        self.api_key = f"key-{index}"

    def get(self, _path, params=None):
        return {"data": {"ok": self.base_url, "params": params}}


def test_account_usage_cache_is_bounded():
    account.reset_account_usage_cache()
    try:
        for index in range(account._MAX_CACHE_ENTRIES + 10):
            account.get_account_costs(
                client=_FakeClient(index),
                min_interval_seconds=0,
                now=float(index),
            )
        assert len(account._CACHE) <= account._MAX_CACHE_ENTRIES
    finally:
        account.reset_account_usage_cache()
