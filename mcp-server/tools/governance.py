"""Governance tools: policy compliance summaries."""
from typing import Any, List
import logging

import httpx

from auth import get_credential

logger = logging.getLogger(__name__)


def _get_token() -> str:
    cred = get_credential()
    access = cred.get_token("https://management.azure.com/.default")
    return access.token


def list_non_compliant_policies(subscription_id: str) -> List[dict[str, Any]]:
    """
    Summarize non-compliant policy assignments for a subscription using Policy Insights.
    """
    token = _get_token()
    url = (
        f"https://management.azure.com/subscriptions/{subscription_id}"
        "/providers/Microsoft.PolicyInsights/policyStates/latest/queryResults?api-version=2022-04-01"
    )
    # Kusto query: filter NonCompliant and summarize by policyAssignmentName
    query = """
PolicyResources
| where complianceState == 'NonCompliant'
| summarize nonCompliantResources = count() by policy = policyAssignmentName
"""
    body = {"query": query}
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    with httpx.Client() as client:
        r = client.post(url, json=body, headers=headers, timeout=30.0)
        r.raise_for_status()
        data = r.json()

    rows = data.get("value", []) or data.get("rows", []) or []
    cols = data.get("columns", [])

    # Support both table-shaped (columns/rows) and direct array-of-objects.
    if cols and rows and isinstance(rows[0], list):
        name_idx = None
        count_idx = None
        for idx, c in enumerate(cols):
            n = (c.get("name") if isinstance(c, dict) else None) or ""
            if n == "policy":
                name_idx = idx
            if n == "nonCompliantResources":
                count_idx = idx
        results: List[dict[str, Any]] = []
        for row in rows:
            policy_name = row[name_idx] if name_idx is not None and name_idx < len(row) else None
            count = row[count_idx] if count_idx is not None and count_idx < len(row) else None
            if policy_name is None:
                continue
            try:
                non_compliant = int(count) if count is not None else 0
            except Exception:
                non_compliant = 0
            results.append({"policy": policy_name, "nonCompliantResources": non_compliant})
        return results

    # Fallback if API returns array-of-objects with fields
    results = []
    for item in rows:
        policy_name = item.get("policy") or item.get("policyAssignmentName")
        count = item.get("nonCompliantResources") or item.get("count")
        if not policy_name:
            continue
        try:
            non_compliant = int(count) if count is not None else 0
        except Exception:
            non_compliant = 0
        results.append({"policy": policy_name, "nonCompliantResources": non_compliant})
    return results

