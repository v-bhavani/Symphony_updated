---
name: azure-governance-security
description: "List Azure Policy assignments and policy definitions; optionally apply or assign policies with dry-run. Use for: list policy assignments, compliance state, assign policy to scope. Prefer read-only; for assign/create use dry_run unless user confirms. WHEN: 'policy assignments', 'governance', 'compliance', 'list policies', 'assign policy'."
license: MIT
metadata:
  version: "1.0.0"
---

# Azure Governance & Security

## Purpose

Enable agents to inspect Azure Policy assignments and definitions (read-only) and to scaffold or apply policy assignments with **dry-run** and safety checks. Complements RBAC and security best practices.

## Capabilities

- **Read-only**: List policy assignments at subscription or resource group scope; get assignment details; list policy definitions (built-in or custom).
- **Mutating (with dry_run)**: Assign a policy to a scope (subscription or RG); when `dry_run: true`, return the planned assignment payload without applying.

## Assumptions

- Azure credentials have at least Reader on the scope; for assignments, Policy Contributor (or equivalent) is required.
- Policy definition ID or name is provided when assigning.
- Scope is subscription ID or resource group (subscription + RG name).

## Safety constraints

1. **Prefer read-only**: Use `list_policy_assignments` and `get_policy_assignment` unless the user explicitly asks to assign or create a policy.
2. **Dry-run for assign**: For `assign_policy`, always support `dry_run: true`; use it when the user says "dry run", "preview", or when client is in dry-run mode.
3. **No delete by default**: Do not remove policy assignments without explicit user request.
4. **Scope confirmation**: Confirm subscription and RG when assigning to avoid wrong scope.

## Example prompts

- "List all policy assignments in subscription X."
- "Show policy assignments for resource group rg-prod."
- "What's the compliance state for subscription X?"
- "Assign policy 'Require tag env' to subscription X (dry run)."
- "List built-in policy definitions related to storage."

## MCP tools

| Tool | Purpose |
|------|---------|
| `list_policy_assignments` | List policy assignments at subscription or RG scope. |
| `get_policy_assignment` | Get a single policy assignment by ID. |
| `list_policy_definitions` | List policy definitions (built-in or custom). |
| `assign_policy` | Assign a policy to a scope (dry_run supported). |
| `list_non_compliant_policies` | Summarize non-compliant policies for a subscription using Policy Insights. |

## Using associated scripts

- **examples/policy-assignment.bicep**: Reference for policy assignment as Bicep; use with deploy or as template.
- **examples/list-policies.azcli**: Azure CLI commands to list assignments; use for validation.

## References

- [Azure Policy](https://learn.microsoft.com/azure/governance/policy/)
- [Policy REST API](https://learn.microsoft.com/rest/api/policy/)
