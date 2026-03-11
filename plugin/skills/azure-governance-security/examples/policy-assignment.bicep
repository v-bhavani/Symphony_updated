// Assign a built-in policy (e.g. require tag) at subscription scope
// Use with deploy or assign_policy tool; dry_run when previewing.
targetScope = 'subscription'

@description('Display name for the policy assignment')
param assignmentName string = 'require-tag-env'

@description('Policy definition ID (built-in or custom)')
param policyDefinitionId string = '/providers/Microsoft.Authorization/policyDefinitions/871b6d14-10aa-478d-ba08-0ff4d6980437' // Require a tag and its value

@description('Tag name to enforce (e.g. env)')
param tagName string = 'env'

@description('Tag value to enforce (e.g. prod)')
param tagValue string = 'prod'

resource assignment 'Microsoft.Authorization/policyAssignments@2022-06-01' = {
  name: assignmentName
  location: 'eastus'
  properties: {
    displayName: assignmentName
    policyDefinitionId: policyDefinitionId
    parameters: {
      tagName: { value: tagName }
      tagValue: { value: tagValue }
    }
  }
}

output assignmentId string = assignment.id
