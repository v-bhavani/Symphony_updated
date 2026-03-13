"""Azure Cost Management: get cost by tag and timeframe."""
import logging
from typing import Any, Optional
from datetime import datetime, timedelta
import httpx
from auth import get_credential

logger = logging.getLogger(__name__)

USD_TO_INR = 83.0


def _get_token() -> str:
    cred = get_credential()
    access = cred.get_token("https://management.azure.com/.default")
    return access.token


def _time_window(timeframe: str) -> tuple[datetime, datetime]:
    now = datetime.utcnow()
    tf = (timeframe or "").strip()
    if tf == "Last7Days":
        end = now
        start = now - timedelta(days=7)
        return start, end
    if tf == "Last30Days":
        end = now
        start = now - timedelta(days=30)
        return start, end
    if tf == "ThisMonth":
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        end = now
        return start, end
    # default
    end = now
    start = now - timedelta(days=30)
    return start, end


def _grouping_for(group_by: Optional[str], tag_key: Optional[str]) -> list[dict[str, str]]:
    gb = (group_by or "").strip()
    if gb == "ResourceId":
        return [{"type": "Dimension", "name": "ResourceId"}]
    if gb == "ServiceName":
        return [{"type": "Dimension", "name": "ServiceName"}]
    if gb == "Tag":
        # Best-effort: group by a specific tag key if provided; otherwise fall back.
        if tag_key:
            return [{"type": "TagKey", "name": tag_key}]
        return [{"type": "Dimension", "name": "ResourceId"}]
    # default (resource is typically most useful)
    return [{"type": "Dimension", "name": "ResourceId"}]

##
def _query_cost(
    *,
    subscription_id: str,
    scope: Optional[str] = None,
    timeframe: str = "Last30Days",
    group_by: Optional[str] = None,
    tag_key: Optional[str] = None,
    tag_value: Optional[str] = None,
    top_n: Optional[int] = None,
) -> dict[str, Any]:
    token = _get_token()
    effective_scope = scope or f"/subscriptions/{subscription_id}"
    start, end = _time_window(timeframe)

    body: dict[str, Any] = {
        "type": "ActualCost",
        "timeframe": "Custom",
        "timePeriod": {
            "from": start.strftime("%Y-%m-%dT00:00:00Z"),
            "to": end.strftime("%Y-%m-%dT23:59:59Z"),
        },
        "dataset": {
            "granularity": "Daily",
            "aggregation": {"totalCost": {"name": "Cost", "function": "Sum"}},
            "grouping": _grouping_for(group_by, tag_key),
        },
    }

    if tag_key and tag_value:
        # Azure Cost Management query supports filtering by tags.
        body["dataset"]["filter"] = {
            "tags": {
                "name": tag_key,
                "operator": "In",
                "values": [tag_value],
            }
        }

    url = f"https://management.azure.com{effective_scope}/providers/Microsoft.CostManagement/query?api-version=2023-11-01"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}

    logger.info(
        "Cost query: scope=%s timeframe=%s group_by=%s tag=%s",
        effective_scope,
        timeframe,
        group_by,
        f"{tag_key}={tag_value}" if tag_key and tag_value else None,
    )
    logger.info("Cost query request body: %s", body)

    with httpx.Client() as client:
        r = client.post(url, json=body, headers=headers, timeout=30.0)
        r.raise_for_status()
        data = r.json()

    props = data.get("properties", {}) or {}
    rows = props.get("rows", []) or []
    cols = props.get("columns", []) or []

    cost_idx = None
    currency_idx = None
    for idx, c in enumerate(cols):
        name = (c.get("name") if isinstance(c, dict) else None) or ""
        lower = name.lower()
        if cost_idx is None and lower in ("cost", "totalcost", "pretaxcost"):
            cost_idx = idx
        if currency_idx is None and lower == "currency":
            currency_idx = idx
    if cost_idx is None:
        cost_idx = 0

    # Determine currency reported by Azure (e.g., "USD" or "INR").
    azure_currency = "USD"
    if rows and currency_idx is not None and currency_idx < len(rows[0]):
        cur = rows[0][currency_idx]
        if isinstance(cur, str) and cur:
            azure_currency = cur

    # Best-effort: grouping dimension column
    group_idx = None
    if cols:
        for idx, c in enumerate(cols):
            name = (c.get("name") if isinstance(c, dict) else None) or ""
            if name in ("ResourceId", "ServiceName") or (group_by == "Tag" and name.lower().startswith("tag")):
                group_idx = idx
                break
        if group_idx is None and len(cols) > 1:
            group_idx = 0

    total_amount = 0.0
    breakdown: dict[str, float] = {}
    for row in rows:
        try:
            v = row[cost_idx]
            if v is None:
                continue
            amount = float(v)
            total_amount += amount
            if group_idx is not None and group_idx < len(row):
                k = row[group_idx]
                key = str(k) if k is not None else "Unknown"
                breakdown[key] = breakdown.get(key, 0.0) + amount
        except Exception:
            continue

    total_amount = round(total_amount, 2)

    top_items = None
    if breakdown:
        items = sorted(breakdown.items(), key=lambda kv: kv[1], reverse=True)
        if isinstance(top_n, int) and top_n > 0:
            items = items[:top_n]
        top_items = [{"name": k, "cost": round(v, 2)} for k, v in items]

    result: dict[str, Any] = {
        "subscriptionId": subscription_id,
        "scope": effective_scope,
        "timeframe": timeframe,
        "groupBy": group_by or "ResourceId",
        "tagKey": tag_key,
        "tagValue": tag_value,
        "currency": azure_currency,
        "totalCost": total_amount,
        "rowCount": len(rows),
        "breakdown": top_items,
        "raw": {"columns": cols, "rows": rows},
    }

    if azure_currency.upper() == "USD":
        result["totalCostINR"] = round(total_amount * USD_TO_INR, 2)

    return result


def list_cost(
    subscription_id: str,
    scope: Optional[str] = None,
    timeframe: str = "Last30Days",
    group_by: Optional[str] = None,
    top_n: Optional[int] = None,
) -> dict[str, Any]:
    """Cost query without tag filter."""
    return _query_cost(
        subscription_id=subscription_id,
        scope=scope,
        timeframe=timeframe,
        group_by=group_by,
        top_n=top_n,
        tag_key=None,
        tag_value=None,
    )


def get_cost_by_tag(
    subscription_id: str,
    tag_key: Optional[str] = None,
    tag_value: Optional[str] = None,
    timeframe: str = "Last30Days",
    scope: Optional[str] = None,
    group_by: Optional[str] = None,
    top_n: Optional[int] = None,
) -> dict[str, Any]:
    """Cost query with optional tag filter (best results when both key & value are provided)."""
    return _query_cost(
        subscription_id=subscription_id,
        scope=scope,
        timeframe=timeframe,
        group_by=group_by,
        top_n=top_n,
        tag_key=tag_key,
        tag_value=tag_value,
    )
