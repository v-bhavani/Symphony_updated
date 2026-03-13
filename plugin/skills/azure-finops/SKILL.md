---
name: azure-finops
description: "Query Azure Cost Management by tag, timeframe, and scope. Use for: cost by tag, cost breakdown, budget and export patterns. Read-only; no mutating operations. WHEN: 'cost by tag', 'spend for env=prod', 'cost for subscription', 'FinOps', 'cost breakdown'."
license: MIT
metadata:
  version: "1.0.0"
---

# Azure FinOps

## Purpose

Enable agents to answer cost and spend questions using Azure Cost Management: query costs by tag (e.g. `env=prod`), subscription, and timeframe. Read-only; no budget create/update in this skill (use governance for policy-based patterns).

## Capabilities

- **Read-only**: Get cost by tag (tag_key, tag_value), subscription, and timeframe (e.g. last 30 days, current month).
- **Scopes**: Subscription or resource group level.
- **Output**: Cost totals and optional breakdown (e.g. by resource or meter).

## Assumptions

- Cost Management API is available and the principal has Reader (or Cost Management Reader) on the scope.
- Subscription ID is provided; tag key/value are optional for filtered queries.
- Timeframe is a string like `Last30Days`, `ThisMonth`, or custom date range.

## Safety constraints

1. **Read-only only**: This skill does not create, update, or delete budgets or exports; only query costs.
2. **Respect scope**: Do not assume cross-tenant or cross-subscription unless the user specifies.
3. **Tag hygiene**: Prefer tagged resources for accurate cost-by-tag; warn if no tags when user asks by tag.

## Example prompts

- "What was the cost for subscription X last 30 days?"
- "Get cost by tag env=prod for subscription X this month."
- "Show me cost breakdown by resource for RG my-rg in subscription X."
- "FinOps: list cost by tag team=platform in subscription X for the last 30 days."

## MCP tools

| Tool | Purpose |
|------|---------|
| `get_cost_by_tag` | Get cost for a scope filtered by tag key/value and timeframe. |
| `list_cost` | List cost for subscription (or RG) for a timeframe (with aggregation, breakdown, and top-N support). |
| `list_unattached_disks` | Find managed disks not attached to any VM (optimization opportunity). |
| `list_unused_public_ips` | Find public IP addresses that are not in use. |
| `list_unused_nsg` | Find Network Security Groups that are not associated with any NIC or subnet. |
| `list_old_snapshots` | Find old VM snapshots that may be safe to delete. |
| `list_idle_vms` | Find virtual machines that appear idle (deallocated or stopped). |
| `get_azure_advisor_recommendations` | Get Azure Advisor recommendations (Cost, Security, Reliability). |

## Using associated scripts

- **examples/cost-export.bicep**: Reference for Cost Management export (storage); use for governance/automation, not invoked by this skill.
- **examples/cost-query.azcli**: Azure CLI cost query examples; use for ad-hoc or validation.

## References

- [Azure Cost Management](https://learn.microsoft.com/azure/cost-management-billing/)
- [Cost Management REST API](https://learn.microsoft.com/rest/api/cost-management/)
