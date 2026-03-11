// Cost Management export to storage account (scheduled export)
// Use for governance/automation; not invoked by get_cost_by_tag.
targetScope = 'subscription'

param exportName string = 'monthly-cost-export'
param storageAccountResourceId string
param containerName string = 'cost-exports'
param location string = 'eastus'

resource export 'Microsoft.CostManagement/exports@2023-11-01' = {
  name: exportName
  location: location
  properties: {
    schedule: {
      status: 'Active'
      recurrence: 'Monthly'
      recurrencePeriod: {
        from: '2024-01-01T00:00:00Z'
        to: '2030-12-31T23:59:59Z'
      }
    }
    format: 'Csv'
    deliveryInfo: {
      destination: {
        resourceId: storageAccountResourceId
        container: containerName
        rootFolderPath: 'cost-exports'
      }
    }
    definition: {
      type: 'ActualCost'
      timeframe: 'MonthToDate'
      dataSet: {
        granularity: 'Monthly'
        configuration: {
          columns: [
            'Date'
            'MeterId'
            'ResourceId'
            'ResourceLocation'
            'Quantity'
            'UnitOfMeasure'
            'ExtendedCost'
            'Tags'
          ]
        }
      }
    }
  }
}

output exportId string = export.id
