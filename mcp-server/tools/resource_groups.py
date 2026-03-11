"""Create or update resource group; delete (with dry_run)."""
import logging
from typing import Any, Optional

from azure.mgmt.resource import ResourceManagementClient
from azure.mgmt.resource.resources.v2022_09_01.models import ResourceGroup

from auth import get_credential

logger = logging.getLogger(__name__)


def create_resource_group(
    subscription_id: str,
    name: str,
    location: str,
    dry_run: bool = True,
    tags: Optional[dict[str, str]] = None,
) -> dict[str, Any]:
    """Create or update a resource group. If dry_run=True, no changes are made."""
    if dry_run:
        return {
            "dry_run": True,
            "message": "Would create or update resource group.",
            "subscriptionId": subscription_id,
            "name": name,
            "location": location,
            "tags": tags or {},
        }
    cred = get_credential()
    client = ResourceManagementClient(cred, subscription_id)
    params = ResourceGroup(location=location, tags=tags or {})
    rg = client.resource_groups.create_or_update(name, params)
    return {
        "id": rg.id,
        "name": rg.name,
        "location": rg.location,
        "tags": rg.tags or {},
    }
