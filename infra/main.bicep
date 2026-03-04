@description('Azure region for all resources')
param location string

@description('Name for the Container Apps Environment')
param envName string

@description('Name for the Container App')
param appName string

@description('Container image reference')
param image string

@description('Use dedicated workload profile environment')
param useDedicatedEnvironment bool = false

@description('Minimum replicas')
param minReplicas int = 1

@description('Maximum replicas')
param maxReplicas int = 1

// Consumption environment
module consumptionEnv 'modules/aca-environment.bicep' = if (!useDedicatedEnvironment) {
  name: '${envName}-consumption'
  params: {
    name: envName
    location: location
  }
}

// Dedicated environment
module dedicatedEnv 'modules/aca-environment-dedicated.bicep' = if (useDedicatedEnvironment) {
  name: '${envName}-dedicated'
  params: {
    name: envName
    location: location
  }
}

// Container App
module app 'modules/aca-app.bicep' = {
  name: appName
  params: {
    name: appName
    location: location
    environmentId: useDedicatedEnvironment ? dedicatedEnv!.outputs.id : consumptionEnv!.outputs.id
    image: image
    minReplicas: minReplicas
    maxReplicas: maxReplicas
    workloadProfileName: useDedicatedEnvironment ? dedicatedEnv!.outputs.workloadProfile : ''
  }
}

@description('The FQDN of the deployed Container App')
output fqdn string = app.outputs.fqdn

@description('The name of the deployed Container App')
output appName string = app.outputs.appName
