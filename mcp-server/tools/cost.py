"""Azure Cost Management: get cost by tag and timeframe."""
import logging
from typing import Any, Optional
from datetime import datetime, timedelta
import httpx
from auth import get_credential

logger = logging.getLogger(__name__)

def _get_token() -> str:
    cred = get_credential()
    access = cred.get_token("https://management.azure.com/.default")
    return access.token


def get_cost_by_tag(
    subscription_id: str,
    tag_key: Optional[str] = None,
    tag_value: Optional[str] = None,
    timeframe: str = "Last30Days",
) -> dict[str, Any]:
    """
    Query Azure Cost Management for a subscription, optionally scoped by tag.
    timeframe: Last30Days | ThisMonth | Custom (use start/end in addition).
    """
    scope = f"/subscriptions/{subscription_id}"
    token = _get_token()
    now = datetime.utcnow()
    if timeframe == "Last30Days":
        end = now
        start = now - timedelta(days=30)
    elif timeframe == "ThisMonth":
        start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        end = now
    else:
        start = now - timedelta(days=30)
        end = now
    body = {
        "type": "ActualCost",
        "timeframe": "Custom",
        "timePeriod": {
            "from": start.strftime("%Y-%m-%dT00:00:00Z"),
            "to": end.strftime("%Y-%m-%dT23:59:59Z"),
        },
        "dataset": {
            "granularity": "Daily",
            "aggregation": {"totalCost": {"name": "Cost", "function": "Sum"}},
            "grouping": [{"type": "Dimension", "name": "ResourceId"}],
        },
    }
    if tag_key:
        tag_filter = {"name": "Tag", "operator": "In", "values": [tag_key]}
        if tag_value:
            tag_filter["values"] = [f"{tag_key}|{tag_value}"]
        body["dataset"]["filter"] = {"tags": tag_filter}
    url = f"https://management.azure.com{scope}/providers/Microsoft.CostManagement/query?api-version=2023-11-01"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    with httpx.Client() as client:
        r = client.post(url, json=body, headers=headers, timeout=30.0)
        r.raise_for_status()
        data = r.json()
    rows = data.get("properties", {}).get("rows", [])
    total = 0.0
    for row in rows:
        if len(row) >= 2 and row[1] is not None:
            total += float(row[1])
    return {
        "subscriptionId": subscription_id,
        "timeframe": timeframe,
        "tagKey": tag_key,
        "tagValue": tag_value,
        "totalCost": round(total, 2),
        "currency": "USD",
        "rowCount": len(rows),
    }
