---
name: azure-infra-management
description: "List and manage Azure subscriptions, resource groups, and resources; deploy Bicep or ARM templates with dry-run support. Use for: list subscriptions/RGs/resources, show resource details, create/update/delete resource groups, deploy Bicep. Prefer read-only unless user explicitly asks for changes; always support dry_run for mutating operations."
license: MIT
metadata:
  version: "1.0.0"
---

# Azure Infrastructure Management

## Purpose

Enable agents to discover and manage Azure core resources: subscriptions, resource groups, and resources. Supports read-only discovery and optional mutating operations (create/update/delete resource groups, deploy Bicep) with **dry-run** and safety checks.

## Capabilities

- **Read-only**: List subscriptions; list resource groups; list resources (optional filter by tag); get resource details.
- **Mutating (with dry_run)**: Create or update resource group; delete resource group; deploy Bicep template (parameters and dry-run).

## Assumptions

- Azure credentials are available (service principal env vars or `az login`).
- Subscription ID is provided by the user or from default subscription.
- For deployments, template (Bicep/ARM) is provided as URI or path; parameters are JSON.

## Safety constraints

1. **Prefer read-only**: Use `list_subscriptions`, `list_resource_groups`, `list_resources`, `get_resource` unless the user explicitly asks to create, update, delete, or deploy.
2. **Always support dry_run**: For `create_resource_group`, `deploy_bicep`, and any delete/update, pass `dry_run: true` when the user says "dry run", "preview", or "what would happen", or when the client is in dry-run mode.
3. **No destructive default**: Do not delete or overwrite resources without explicit user intent.
4. **Confirm scope**: When creating or deploying, confirm subscription and resource group with the user if ambiguous.

## Example prompts

- "List all subscriptions I have access to."
- "List resource groups in subscription X."
- "List all AKS clusters in prod subscriptions with tag env=prod."
- "Show details for resource /subscriptions/.../resourceGroups/myRG/providers/Microsoft.Compute/virtualMachines/myVM."
- "Create a resource group named rg-app-prod in eastus in subscription X (dry run)."
- "Deploy the Bicep template at https://... to resource group rg-app in subscription X with dry_run."

## MCP tools

| Tool | Purpose |
|------|---------|
| `list_subscriptions` | List subscriptions (optional filter). |
| `list_resource_groups` | List resource groups in a subscription. |
| `list_resources` | List resources in subscription; optional tag filter. |
| `get_resource` | Get full details of a resource by ID. |
| `create_resource_group` | Create or update RG (dry_run supported). |
| `deploy_bicep` | Deploy Bicep/ARM template (dry_run supported). |

## Using associated scripts

- **examples/main.bicep**: Reference Bicep for a simple RG + storage account; use as template for `deploy_bicep`.
- **examples/rg-and-storage.azcli**: Azure CLI equivalent; use for local validation or one-off runs.
- **scripts/** (if present): Helper scripts for validation or pre/post steps; invoke per SKILL instructions.

## References

- [Azure Resource Manager](https://learn.microsoft.com/azure/azure-resource-manager/)
- [Bicep](https://learn.microsoft.com/azure/azure-resource-manager/bicep/)
