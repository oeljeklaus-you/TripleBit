"""Strict decoding of the bounded active receipt ledger page."""
import json
import re

ACTIVE_RECEIPT_PAGE_MAX_BYTES = 65536
_VERSION = re.compile(r"[0-9]{1,20}-[0-9]{1,20}")
_REQUEST_ID = re.compile(r"[0-9a-f]{32}")


def parse_active_receipts(output, limit, after=None, version=None):
    def unique_fields(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate active receipt field")
            result[key] = value
        return result

    result = json.loads(output, object_pairs_hook=unique_fields)
    if (type(result) is not dict or result.keys() != {"scope", "receipt_usage", "receipts", "next_after"}
            or result["scope"] != "active_receipts"):
        raise ValueError("invalid active receipt scope")
    usage = result["receipt_usage"]
    if type(usage) is not dict or usage.keys() != {"version", "used", "limit", "remaining"}:
        raise ValueError("invalid active receipt usage")
    token = usage["version"]
    if not isinstance(token, str) or not _VERSION.fullmatch(token) or (version is not None and token != version):
        raise ValueError("invalid active receipt version")
    used, capacity, remaining = usage["used"], usage["limit"], usage["remaining"]
    if (not all(type(n) is int and 0 <= n < 2**64 for n in (used, capacity, remaining))
            or not capacity or remaining != max(capacity-used,0)):
        raise ValueError("invalid active receipt usage counters")
    rows, next_after = result["receipts"], result["next_after"]
    if (type(rows) is not list or len(rows) > min(limit, used)
            or (after is None and len(rows) != min(limit, used))):
        raise ValueError("invalid active receipt page size")
    prior = after
    for row in rows:
        if (type(row) is not dict or row.keys() != {"status","request_id","previous_version","committed_version","inserted","deleted"}
                or row["status"] != "committed"):
            raise ValueError("invalid active receipt row")
        key = row["request_id"]
        if not isinstance(key,str) or not _REQUEST_ID.fullmatch(key) or (prior is not None and key <= prior):
            raise ValueError("invalid active receipt order")
        prior = key
        versions = row["previous_version"], row["committed_version"]
        if (not all(isinstance(v,str) and _VERSION.fullmatch(v) for v in versions) or versions[0] == versions[1]
                or not all(type(row[n]) is int and 0 <= row[n] < 2**64 for n in ("inserted","deleted"))):
            raise ValueError("invalid active receipt effect")
    if next_after is not None:
        if not isinstance(next_after,str) or len(rows)!=limit or not rows or next_after!=prior or used<=len(rows):
            raise ValueError("invalid active receipt cursor")
    elif after is None and used>len(rows):
        raise ValueError("missing active receipt cursor")
    return result
