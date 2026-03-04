@description('Name of the Container Apps Environment')
param name string

@description('Azure region')
param location string = resourceGroup().location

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
  }
}

@description('The resource ID of the environment')
output id string = environment.id

@description('The default domain of the environment')
output defaultDomain string = environment.properties.defaultDomain
