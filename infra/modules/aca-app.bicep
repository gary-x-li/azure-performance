@description('Name of the Container App')
param name string

@description('Azure region')
param location string = resourceGroup().location

@description('Resource ID of the Container Apps Environment')
param environmentId string

@description('Container image (e.g., myacr.azurecr.io/health-probe:latest)')
param image string

@description('Target port the container listens on')
param targetPort int = 8080

@description('Minimum number of replicas')
param minReplicas int = 1

@description('Maximum number of replicas')
param maxReplicas int = 1

@description('Workload profile name (leave empty for Consumption)')
param workloadProfileName string = ''

resource app 'Microsoft.App/containerApps@2024-03-01' = {
  name: name
  location: location
  properties: {
    environmentId: environmentId
    workloadProfileName: workloadProfileName != '' ? workloadProfileName : null
    configuration: {
      ingress: {
        external: true
        targetPort: targetPort
        transport: 'http'
      }
    }
    template: {
      containers: [
        {
          name: 'health-probe'
          image: image
          resources: {
            cpu: json('0.25')
            memory: '0.5Gi'
          }
          probes: [
            {
              type: 'Liveness'
              httpGet: {
                path: '/healthz'
                port: targetPort
              }
              initialDelaySeconds: 1
              periodSeconds: 5
            }
            {
              type: 'Readiness'
              httpGet: {
                path: '/healthz'
                port: targetPort
              }
              initialDelaySeconds: 1
              periodSeconds: 3
            }
          ]
        }
      ]
      scale: {
        minReplicas: minReplicas
        maxReplicas: maxReplicas
      }
    }
  }
}

@description('The FQDN of the Container App')
output fqdn string = app.properties.configuration.ingress.fqdn

@description('The resource ID of the Container App')
output id string = app.id

@description('The name of the Container App')
output appName string = app.name
