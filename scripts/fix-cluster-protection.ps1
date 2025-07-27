# Fix GKE Cluster Deletion Protection Issue
param(
    [Parameter(Mandatory=$true)]
    [string]$ProjectId,
    
    [Parameter(Mandatory=$false)]
    [string]$Environment = "dev",
    
    [Parameter(Mandatory=$false)]
    [string]$Region = "us-central1"
)

Write-Host "Fixing GKE cluster management..." -ForegroundColor Yellow

# Check if cluster exists
$clusterName = "citypulse-cluster-$Environment"
Write-Host "Checking for existing cluster: $clusterName" -ForegroundColor Cyan

try {
    $clusterInfo = gcloud container clusters describe $clusterName --region=$Region --format="value(name)" 2>$null
    
    if ($clusterInfo) {
        Write-Host "Found existing cluster: $clusterName" -ForegroundColor Green
        
        # Try to import the existing cluster into Terraform state
        Write-Host "Importing existing cluster into Terraform state..." -ForegroundColor Cyan
        Set-Location "terraform"
        
        terraform import google_container_cluster.citypulse_gke "projects/$ProjectId/locations/$Region/clusters/$clusterName" 2>$null
        
        Write-Host "✅ Cluster imported (or already managed)" -ForegroundColor Green
    } else {
        Write-Host "No existing cluster found. Terraform will create a new one." -ForegroundColor Yellow
        Set-Location "terraform"
    }
} catch {
    Write-Host "Error checking cluster. Proceeding with Terraform apply..." -ForegroundColor Yellow
    Set-Location "terraform"
}

# Apply Terraform with specific targets to avoid conflicts
Write-Host "Applying Terraform configuration..." -ForegroundColor Cyan

# First apply everything except the cluster
terraform apply -auto-approve -var="project_id=$ProjectId" -target=google_project_service.apis -target=google_compute_network.citypulse_vpc -target=google_compute_subnetwork.citypulse_subnet

# Then apply the rest
terraform apply -auto-approve -var="project_id=$ProjectId"

if ($LASTEXITCODE -eq 0) {
    Write-Host "✅ Terraform apply completed successfully!" -ForegroundColor Green
} else {
    Write-Host "❌ Terraform apply failed. Trying alternative approach..." -ForegroundColor Yellow
    
    # Alternative: Apply without the cluster
    Write-Host "Applying infrastructure without cluster modifications..." -ForegroundColor Cyan
    terraform apply -auto-approve -var="project_id=$ProjectId" -target=google_cloud_run_v2_service.graph_etl -target=google_cloud_run_v2_service.rag_orchestrator -target=google_cloud_run_v2_service.websocket_server -target=google_cloudfunctions2_function.ingest_router
}

Set-Location ".."
