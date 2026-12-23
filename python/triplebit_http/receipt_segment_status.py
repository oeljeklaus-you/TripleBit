"""Strict receipt-only status for one reviewed catalog; never authorizes rotation."""
from dataclasses import dataclass
import json
import re

@dataclass(frozen=True)
class ReceiptSegmentStatus:
    version: str
    used: int
    limit: int
    remaining: int
    segment_ids: tuple[str, ...]
    segments_used: int
    segments_limit: int
    segments_remaining: int
    archived_receipts: int
    entries_per_segment_limit: int


def parse_receipt_segment_status(output, version):
    def unique_fields(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate receipt segment status field")
            result[key] = value
        return result
    result = json.loads(output, object_pairs_hook=unique_fields)
    if type(result) is not dict or result.keys() != {"receipt_usage","segment_ids","cold_usage"}:
        raise ValueError("invalid receipt segment status")
    usage, ids, cold = result["receipt_usage"], result["segment_ids"], result["cold_usage"]
    if (type(usage) is not dict or usage.keys() != {"version","used","limit","remaining"}
            or usage["version"] != version or type(ids) is not list
            or len(ids)>64 or any(not isinstance(i,str) or not re.fullmatch(r"[0-9a-f]{64}",i) for i in ids)
            or len(set(ids)) != len(ids) or type(cold) is not dict
            or cold.keys() != {"segments_used","segments_limit","segments_remaining","archived_receipts","entries_per_segment_limit"}):
        raise ValueError("invalid receipt segment status")
    counts = [usage[k] for k in ("used","limit","remaining")] + list(cold.values())
    if not all(type(n) is int and 0 <= n < 2**64 for n in counts):
        raise ValueError("invalid receipt segment counts")
    if (not usage["limit"] or usage["remaining"] != max(0,usage["limit"]-usage["used"])
            or cold["segments_limit"] != 64 or cold["entries_per_segment_limit"] != 4096
            or cold["segments_used"] != len(ids) or cold["segments_remaining"] != 64-len(ids)
            or not len(ids) <= cold["archived_receipts"] <= 4096*len(ids)):
        raise ValueError("inconsistent receipt segment counts")
    return result
