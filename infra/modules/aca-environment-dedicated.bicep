@description('Name of the Container Apps Environment')
param name string

@description('Azure region')
param location string = resourceGroup().location

@description('Workload profile name')
param workloadProfileName string = 'dedicated-d4'

@description('Workload profile type (e.g., D4, D8, D16, E4)')
param workloadProfileType string = 'D4'

@description('Minimum node count for the workload profile')
param workloadProfileMinCount int = 1

@description('Maximum node count for the workload profile')
param workloadProfileMaxCount int = 3

@description('Log Analytics workspace customer ID')
param logAnalyticsCustomerId string = ''

@description('Log Analytics workspace shared key')
@secure()
param logAnalyticsSharedKey string = ''

resource environment 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: name
  location: location
  properties: {
    appLogsConfiguration: logAnalyticsCustomerId != '' ? {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: logAnalyticsCustomerId
        sharedKey: logAnalyticsSharedKey
      }
    } : null
    workloadProfiles: [
      {
        name: 'Consumption'
        workloadProfileType: 'Consumption'
      }
      {
        name: workloadProfileName
        workloadProfileType: workloadProfileType
        minimumCount: workloadProfileMinCount
        maximumCount: workloadProfileMaxCount
      }
    ]
  }
}

@description('The resource ID of the environment')
output id string = environment.id

@description('The default domain of the environment')
output defaultDomain string = environment.properties.defaultDomain

@description('The workload profile name to use for apps')
output workloadProfile string = workloadProfileName
