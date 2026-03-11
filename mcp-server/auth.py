"""
Azure authentication: service principal (env vars) or DefaultAzureCredential (az login / managed identity).
"""
import os
import logging
from azure.identity import DefaultAzureCredential, EnvironmentCredential

logger = logging.getLogger(__name__)

def get_credential():
    """Return Azure credential. Prefer env vars (service principal) then DefaultAzureCredential."""
    tenant = os.environ.get("AZURE_TENANT_ID")
    client_id = os.environ.get("AZURE_CLIENT_ID")
    client_secret = os.environ.get("AZURE_CLIENT_SECRET")
    if tenant and client_id and client_secret:
        logger.info("Using EnvironmentCredential (service principal)")
        return EnvironmentCredential()
    return DefaultAzureCredential()
