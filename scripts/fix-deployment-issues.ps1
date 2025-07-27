# Fix City Pulse Deployment Issues
param(
    [Parameter(Mandatory=$true)]
    [string]$ProjectId,
    
    [Parameter(Mandatory=$false)]
    [string]$Environment = "dev",
    
    [Parameter(Mandatory=$false)]
    [string]$Region = "us-central1"
)

Write-Host "Fixing City Pulse deployment issues..." -ForegroundColor Yellow

# 1. Fix GKE and Memgraph deployment
Write-Host "1. Getting GKE cluster credentials..." -ForegroundColor Cyan
gcloud container clusters get-credentials "citypulse-cluster-$Environment" --region=$Region

Write-Host "2. Deploying Memgraph to GKE..." -ForegroundColor Cyan
kubectl apply -f k8s/memgraph-namespace.yaml
kubectl apply -f k8s/memgraph-deployment.yaml
kubectl apply -f k8s/memgraph-service.yaml

Write-Host "3. Waiting for Memgraph to be ready..." -ForegroundColor Cyan
kubectl wait --for=condition=ready pod -l app=memgraph -n memgraph --timeout=300s

# 2. Fix Cloud Run IAM permissions
Write-Host "4. Fixing Cloud Run IAM permissions..." -ForegroundColor Cyan
$services = @("graph-etl", "rag-orchestrator", "websocket-server")

foreach ($service in $services) {
    Write-Host "   Setting public access for $service..." -ForegroundColor Gray
    gcloud run services add-iam-policy-binding "citypulse-$service-$Environment" `
        --region=$Region `
        --member="allUsers" `
        --role="roles/run.invoker"
}

# 3. Test the services
Write-Host "5. Testing service health endpoints..." -ForegroundColor Cyan
foreach ($service in $services) {
    $serviceUrl = gcloud run services describe "citypulse-$service-$Environment" --region=$Region --format="value(status.url)"
    if ($serviceUrl) {
        Write-Host "   Testing $service at $serviceUrl/health" -ForegroundColor Gray
        try {
            $response = Invoke-RestMethod -Uri "$serviceUrl/health" -Method Get -TimeoutSec 10
            Write-Host "   ✅ $service is healthy: $($response.status)" -ForegroundColor Green
        }
        catch {
            Write-Host "   ❌ $service health check failed: $($_.Exception.Message)" -ForegroundColor Red
        }
    }
}

# 4. Check Memgraph pods
Write-Host "6. Checking Memgraph deployment..." -ForegroundColor Cyan
$memgraphPods = kubectl get pods -n memgraph -l app=memgraph -o jsonpath="{.items[*].metadata.name}"
if ($memgraphPods) {
    Write-Host "   ✅ Memgraph pods running: $memgraphPods" -ForegroundColor Green
    kubectl get pods -n memgraph
} else {
    Write-Host "   ❌ No Memgraph pods found" -ForegroundColor Red
    kubectl describe pods -n memgraph
}

Write-Host "Deployment fixes completed!" -ForegroundColor Yellow
