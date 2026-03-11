#!/usr/bin/env bash
# Optional: validate resource group name and location before create.
# Usage: ./validate-rg.sh <name> <location>
set -e
NAME="${1:-}"
LOCATION="${2:-}"
if [ -z "$NAME" ] || [ -z "$LOCATION" ]; then
  echo "Usage: $0 <resource-group-name> <location>"
  exit 1
fi
# Basic naming convention: alphanumeric, hyphens, underscores, max 90 chars
if [ ${#NAME} -gt 90 ]; then
  echo "Error: name longer than 90 characters"
  exit 1
fi
echo "Would create RG: $NAME in $LOCATION (run via MCP create_resource_group for actual create)"
