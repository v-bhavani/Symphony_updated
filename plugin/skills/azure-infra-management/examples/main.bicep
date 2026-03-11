// Preferred pattern: resource group–scoped deployment
// Use with deploy_bicep tool: template as file path or URI, parameters as JSON.
targetScope = 'resourceGroup'

@description('Base name for resources (e.g. myapp)')
param baseName string

@description('Azure region')
param location string = resourceGroup().location

var storageAccountName = 'st${take(replace(baseName, '-', ''), 20)}${uniqueString(resourceGroup().id)}'

resource storage 'Microsoft.Storage/storageAccounts@2023-01-01' = {
  name: storageAccountName
  location: location
  sku: { name: 'Standard_LRS', tier: 'Standard' }
  kind: 'StorageV2'
  properties: {
    supportsHttpsTrafficOnly: true
    minimumTlsVersion: 'TLS1_2'
  }
}

output storageAccountName string = storage.name
output storageAccountId string = storage.id
