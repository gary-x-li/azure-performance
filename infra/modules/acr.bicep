@description('Name of the Azure Container Registry')
param name string

@description('Azure region for the registry')
param location string = resourceGroup().location

@description('SKU for the registry')
@allowed(['Basic', 'Standard', 'Premium'])
param sku string = 'Standard'

resource acr 'Microsoft.ContainerRegistry/registries@2023-11-01-preview' = {
  name: name
  location: location
  sku: {
    name: sku
  }
  properties: {
    adminUserEnabled: false
    anonymousPullEnabled: true
  }
}

@description('The login server of the ACR')
output loginServer string = acr.properties.loginServer

@description('The resource ID of the ACR')
output id string = acr.id

@description('The name of the ACR')
output acrName string = acr.name
