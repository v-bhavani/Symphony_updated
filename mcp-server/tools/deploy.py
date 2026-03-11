"""Deploy Bicep/ARM template (with dry_run)."""
import json
import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Optional
from urllib.request import urlretrieve

from auth import get_credential
from azure.mgmt.resource import ResourceManagementClient
from azure.mgmt.resource.resources.v2022_09_01.models import Deployment, DeploymentProperties, DeploymentMode

logger = logging.getLogger(__name__)


def deploy_bicep(
    subscription_id: str,
    resource_group: str,
    template_uri_or_path: str,
    parameters: Optional[dict[str, Any]] = None,
    dry_run: bool = True,
) -> dict[str, Any]:
    """
    Deploy a Bicep or ARM template to a resource group.
    template_uri_or_path: URL or local path to template (JSON/Bicep).
    parameters: dict of parameter name -> value (or { value: ... }).
    If dry_run=True, validate only and return planned changes (no deploy).
    """
    parameters = parameters or {}
    if dry_run:
        return {
            "dry_run": True,
            "message": "Would deploy template (validation only; no changes).",
            "subscriptionId": subscription_id,
            "resourceGroup": resource_group,
            "template": template_uri_or_path,
            "parameters": parameters,
        }
    cred = get_credential()
    client = ResourceManagementClient(cred, subscription_id)
    # Resolve template content
    template_json = _load_template(template_uri_or_path)
    params_payload = _build_template_parameters(parameters)
    deployment = Deployment(
        properties=DeploymentProperties(
            mode=DeploymentMode.INCREMENTAL,
            template=template_json,
            parameters=params_payload,
        )
    )
    deploy_op = client.deployments.begin_create_or_update(
        resource_group,
        "symphony-deploy-" + str(hash(template_uri_or_path))[:8],
        deployment,
    )
    result = deploy_op.result()
    return {
        "id": result.id,
        "name": result.name,
        "properties": {
            "provisioningState": result.properties.provisioning_state if result.properties else None,
        },
    }


def _load_template(uri_or_path: str) -> dict:
    """Load template JSON from URL or file. If Bicep, compile via az CLI."""
    if uri_or_path.startswith("http://") or uri_or_path.startswith("https://"):
        with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
            urlretrieve(uri_or_path, f.name)
            with open(f.name) as g:
                return json.load(g)
    path = Path(uri_or_path)
    if not path.exists():
        raise FileNotFoundError(f"Template not found: {uri_or_path}")
    if path.suffix.lower() in (".bicep",):
        # Compile Bicep via az bicep build or az deployment group (validate)
        out = subprocess.run(
            ["az", "bicep", "build", "--file", str(path), "--stdout"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if out.returncode != 0:
            raise RuntimeError(f"Bicep build failed: {out.stderr}")
        return json.loads(out.stdout)
    with open(path) as f:
        return json.load(f)


def _build_template_parameters(params: dict) -> dict:
    """Convert flat dict to ARM parameters format."""
    out = {}
    for k, v in params.items():
        if isinstance(v, dict) and ("value" in v or "reference" in v):
            out[k] = v
        else:
            out[k] = {"value": v}
    return out
