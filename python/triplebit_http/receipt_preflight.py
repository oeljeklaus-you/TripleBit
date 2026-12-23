"""Strict read-only receipt integrity preflight response."""
from dataclasses import dataclass
import json

@dataclass(frozen=True)
class ReceiptPreflight:
    version: str
    used: int
    limit: int
    remaining: int
    verified_pages: int
    verified_inline: int
    permanent_reader_lock: bool
    rotation_authorized: bool = False


def parse_receipt_preflight(output, version):
    def unique_fields(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate receipt preflight field")
            result[key] = value
        return result
    result = json.loads(output, object_pairs_hook=unique_fields)
    expected = {"receipt_usage", "verified_pages", "verified_inline",
                "permanent_reader_lock", "rotation_authorized"}
    if type(result) is not dict or result.keys() != expected:
        raise ValueError("invalid receipt preflight")
    usage = result["receipt_usage"]
    if (type(usage) is not dict or usage.keys() != {"version", "used", "limit", "remaining"}
            or usage["version"] != version or result["rotation_authorized"] is not False
            or type(result["permanent_reader_lock"]) is not bool):
        raise ValueError("invalid receipt preflight")
    counts = (usage["used"], usage["limit"], usage["remaining"],
              result["verified_pages"], result["verified_inline"])
    if not all(type(n) is int and 0 <= n < 2**64 for n in counts):
        raise ValueError("invalid receipt preflight counts")
    if (usage["limit"] == 0 or usage["remaining"] != max(0,usage["limit"]-usage["used"])
            or result["verified_inline"] > usage["used"] or result["verified_pages"] > usage["used"]):
        raise ValueError("inconsistent receipt preflight counts")
    return result
