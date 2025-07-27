# City Pulse Complete System Deployment Script
# Deploys all components in the correct order with proper verification

param(
    [Parameter(Mandatory=$true)]
    [string]$ProjectId,
    
    [Parameter(Mandatory=$false)]
    [string]$Environment = "dev",
    
    [Parameter(Mandatory=$false)]
    [string]$Region = "us-central1"
)

# Set error handling
$ErrorActionPreference = "Stop"

# Colors for output
function Write-ColorOutput($ForegroundColor) {
    $fc = $host.UI.RawUI.ForegroundColor
    $host.UI.RawUI.ForegroundColor = $ForegroundColor
    if ($args) {
        Write-Output $args
    }
    else {
        $input | Write-Output
    }
    $host.UI.RawUI.ForegroundColor = $fc
}

function Write-Step($Message) {
    Write-ColorOutput Yellow "STEP: $Message"
}

function Write-Success($Message) {
    Write-ColorOutput Green "SUCCESS: $Message"
}

function Write-Error($Message) {
    Write-ColorOutput Red "ERROR: $Message"
}

function Write-Info($Message) {
    Write-ColorOutput Cyan "INFO: $Message"
}

# Verify prerequisites
function Test-Prerequisites {
    Write-Step "Verifying prerequisites..."
    
    # Check if gcloud is installed
    try {
        $gcloudVersion = gcloud version 2>$null
        Write-Success "Google Cloud SDK is installed"
    }
    catch {
        Write-Error "Google Cloud SDK not found. Please install it first."
        exit 1
    }
    
    # Check if terraform is installed
    try {
        $terraformVersion = terraform version 2>$null
        Write-Success "Terraform is installed"
    }
    catch {
        Write-Error "Terraform not found. Please install it first."
        exit 1
    }
    
    # Check if kubectl is installed
    try {
        $kubectlVersion = kubectl version --client 2>$null
        Write-Success "kubectl is installed"
    }
    catch {
        Write-Error "kubectl not found. Please install it first."
        exit 1
    }
    
    # Check if docker is installed
    try {
        $dockerVersion = docker version 2>$null
        Write-Success "Docker is installed"
    }
    catch {
        Write-Error "Docker not found. Please install it first."
        exit 1
    }
}

# Set up authentication and project
function Set-GCloudAuth {
    Write-Step "Setting up Google Cloud authentication..."
    
    gcloud config set project $ProjectId
    gcloud auth application-default login --quiet
    
    Write-Success "Authentication configured for project: $ProjectId"
}

# Deploy infrastructure with Terraform
function Deploy-Infrastructure {
    Write-Step "Deploying infrastructure with Terraform..."
    
    Set-Location "terraform"
    
    # Initialize Terraform
    Write-Info "Initializing Terraform..."
    terraform init
    
    # Create terraform.tfvars
    Write-Info "Creating terraform.tfvars..."
    $tfvarsContent = "project_id = `"$ProjectId`"`nregion = `"$Region`"`nenvironment = `"$Environment`""
    Set-Content -Path "terraform.tfvars" -Value $tfvarsContent
    
    # Plan deployment
    Write-Info "Planning Terraform deployment..."
    terraform plan -var="project_id=$ProjectId" -out=tfplan
    
    # Apply deployment
    Write-Info "Applying Terraform deployment..."
    terraform apply -auto-approve tfplan
    
    Write-Success "Infrastructure deployed successfully"
    Set-Location ".."
}

# Build and push Docker images
function Build-PushImages {
    Write-Step "Building and pushing Docker images..."
    
    $services = @("graph-etl", "rag-orchestrator", "websocket-server")
    
    foreach ($service in $services) {
        Write-Info "Building $service..."
        
        Set-Location "services/$service"
        
        # Build image
        $imageName = "gcr.io/$ProjectId/citypulse-$service`:latest"
        docker build -t $imageName .
        
        # Push image
        docker push $imageName
        
        Write-Success "$service image built and pushed"
        Set-Location "../.."
    }
}

# Deploy GKE cluster and Memgraph
function Deploy-GKEMemgraph {
    Write-Step "Deploying GKE cluster and Memgraph..."
    
    # Get GKE credentials
    Write-Info "Getting GKE cluster credentials..."
    gcloud container clusters get-credentials "citypulse-cluster-$Environment" --region=$Region
    
    # Deploy Memgraph
    Write-Info "Deploying Memgraph to GKE..."
    kubectl apply -f k8s/memgraph-namespace.yaml
    kubectl apply -f k8s/memgraph-deployment.yaml
    kubectl apply -f k8s/memgraph-service.yaml
    
    # Wait for Memgraph to be ready
    Write-Info "Waiting for Memgraph to be ready..."
    kubectl wait --for=condition=ready pod -l app=memgraph -n memgraph --timeout=300s
    
    Write-Success "Memgraph deployed and ready"
}

# Deploy Cloud Run services
function Deploy-CloudRunServices {
    Write-Step "Deploying Cloud Run services..."
    
    $services = @(
        @{name="graph-etl"; env=@{
            "PROJECT_ID"=$ProjectId;
            "REGION"=$Region;
            "ENVIRONMENT"=$Environment;
            "MEMGRAPH_HOST"="memgraph.memgraph.svc.cluster.local";
            "MEMGRAPH_PORT"="7687";
            "MEMGRAPH_USER"="memgraph";
            "MEMGRAPH_PASSWORD"="citypulse123"
        }},
        @{name="rag-orchestrator"; env=@{
            "PROJECT_ID"=$ProjectId;
            "REGION"=$Region;
            "ENVIRONMENT"=$Environment;
            "MEMGRAPH_HOST"="memgraph.memgraph.svc.cluster.local";
            "MEMGRAPH_PORT"="7687";
            "MEMGRAPH_USER"="memgraph";
            "MEMGRAPH_PASSWORD"="citypulse123"
        }},
        @{name="websocket-server"; env=@{
            "PROJECT_ID"=$ProjectId;
            "REGION"=$Region;
            "ENVIRONMENT"=$Environment
        }}
    )
    
    foreach ($service in $services) {
        Write-Info "Deploying $($service.name)..."
        
        $imageName = "gcr.io/$ProjectId/citypulse-$($service.name)`:latest"
        
        # Build environment variables string
        $envVars = @()
        foreach ($key in $service.env.Keys) {
            $envVars += "$key=$($service.env[$key])"
        }
        $envString = $envVars -join ","
        
        # Deploy to Cloud Run
        gcloud run deploy "citypulse-$($service.name)-$Environment" `
            --image=$imageName `
            --platform=managed `
            --region=$Region `
            --set-env-vars=$envString `
            --memory=1Gi `
            --cpu=1 `
            --max-instances=10 `
            --no-cpu-throttling `
            --startup-cpu-boost `
            --min-instances=1 `
            --allow-unauthenticated
        
        # Set IAM policy for public access (for testing)
        gcloud run services add-iam-policy-binding "citypulse-$($service.name)-$Environment" `
            --region=$Region `
            --member="allUsers" `
            --role="roles/run.invoker"
        
        Write-Success "$($service.name) deployed to Cloud Run"
    }
}

# Deploy Cloud Function
function Deploy-CloudFunction {
    Write-Step "Deploying Cloud Function..."
    
    Set-Location "functions/ingest-router"
    
    gcloud functions deploy "citypulse-ingest-router-$Environment" `
        --runtime=python311 `
        --trigger-topic="city-incidents-$Environment" `
        --entry-point=ingest_router `
        --memory=256MB `
        --region=$Region `
        --set-env-vars="PROJECT_ID=$ProjectId,ENVIRONMENT=$Environment"
    
    Write-Success "Cloud Function deployed"
    Set-Location "../.."
}

# Test system connectivity
function Test-SystemConnectivity {
    Write-Step "Testing system connectivity..."
    
    # Test Memgraph connectivity
    Write-Info "Testing Memgraph connectivity..."
    $memgraphPod = kubectl get pods -n memgraph -l app=memgraph -o jsonpath="{.items[0].metadata.name}"
    if ($memgraphPod) {
        Write-Success "Memgraph pod is running: $memgraphPod"
    }
    else {
        Write-Error "Memgraph pod not found"
    }
    
    # Test Cloud Run services
    Write-Info "Testing Cloud Run services..."
    $services = @("graph-etl", "rag-orchestrator", "websocket-server")
    
    foreach ($service in $services) {
        $serviceUrl = gcloud run services describe "citypulse-$service-$Environment" --region=$Region --format="value(status.url)" 2>$null
        if ($serviceUrl) {
            try {
                $response = Invoke-RestMethod -Uri "$serviceUrl/health" -Method Get -TimeoutSec 10
                Write-Success "$service is healthy: $($response.status)"
            }
            catch {
                Write-Error "$service health check failed: $($_.Exception.Message)"
            }
        }
    }
}

# Load sample data
function Load-SampleData {
    Write-Step "Loading sample data..."
    
    Write-Info "Running historical data processing script..."
    python scripts/process_historical_data.py --project-id $ProjectId --environment $Environment
    
    Write-Success "Sample data loaded"
}

# Run comprehensive tests
function Run-Tests {
    Write-Step "Running comprehensive system tests..."
    
    # Test 1: Pub/Sub message flow
    Write-Info "Testing Pub/Sub message flow..."
    $testMessage = @{
        id = "TEST_$(Get-Date -Format 'yyyyMMddHHmmss')"
        event_type = "test_event"
        description = "Automated test message"
        coordinates = @(12.9716, 77.5946)
        location_name = "Test Location, Bengaluru"
        severity_level = "low"
        timestamp = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ssZ")
    } | ConvertTo-Json -Compress
    
    gcloud pubsub topics publish "city-incidents-$Environment" --message="$testMessage"
    Write-Success "Test message published to Pub/Sub"
    
    # Wait for processing
    Write-Info "Waiting for message processing..."
    Start-Sleep -Seconds 10
    
    # Test 2: RAG query
    Write-Info "Testing RAG query endpoint..."
    $ragUrl = gcloud run services describe "citypulse-rag-orchestrator-$Environment" --region=$Region --format="value(status.url)"
    if ($ragUrl) {
        try {
            $queryData = @{
                query = "What are the most common traffic incidents in Bengaluru?"
                max_incidents = 50
            } | ConvertTo-Json
            
            $response = Invoke-RestMethod -Uri "$ragUrl/query" -Method Post -Body $queryData -ContentType "application/json" -TimeoutSec 30
            Write-Success "RAG query successful. Response time: $($response.response_time_ms)ms"
        }
        catch {
            Write-Error "RAG query test failed: $($_.Exception.Message)"
        }
    }
    
    # Test 3: WebSocket connection
    Write-Info "WebSocket server is available for testing at the Cloud Run URL"
    $wsUrl = gcloud run services describe "citypulse-websocket-server-$Environment" --region=$Region --format="value(status.url)"
    Write-Success "WebSocket server URL: $wsUrl"
}

# Generate deployment summary
function Generate-DeploymentSummary {
    Write-Step "Generating deployment summary..."
    
    $summaryLines = @()
    $summaryLines += "CITY PULSE DEPLOYMENT COMPLETE!"
    $summaryLines += ""
    $summaryLines += "Project: $ProjectId"
    $summaryLines += "Environment: $Environment"
    $summaryLines += "Region: $Region"
    $summaryLines += "Deployment Time: $(Get-Date)"
    $summaryLines += ""
    $summaryLines += "DEPLOYED COMPONENTS:"
    $summaryLines += "Infrastructure (Terraform)"
    $summaryLines += "   - VPC Network and Subnets"
    $summaryLines += "   - Pub/Sub Topics and Subscriptions"
    $summaryLines += "   - Firestore Database"
    $summaryLines += "   - BigQuery Dataset"
    $summaryLines += "   - Cloud Storage Buckets"
    $summaryLines += "   - Vertex AI Resources"
    $summaryLines += ""
    $summaryLines += "GKE Autopilot Cluster"
    $summaryLines += "   - Memgraph Graph Database"
    $summaryLines += ""
    $summaryLines += "Cloud Run Services"
    $summaryLines += "   - Graph ETL Service"
    $summaryLines += "   - RAG Orchestrator Service"
    $summaryLines += "   - WebSocket Server"
    $summaryLines += ""
    $summaryLines += "Cloud Function"
    $summaryLines += "   - Ingest Router"
    $summaryLines += ""
    $summaryLines += "SERVICE URLS:"

    # Get service URLs
    $services = @("graph-etl", "rag-orchestrator", "websocket-server")
    foreach ($service in $services) {
        $serviceUrl = gcloud run services describe "citypulse-$service-$Environment" --region=$Region --format="value(status.url)" 2>$null
        if ($serviceUrl) {
            $summaryLines += "- $service - $serviceUrl"
        }
    }
    
    $summaryLines += ""
    $summaryLines += "TESTING ENDPOINTS:"
    $summaryLines += "- Health Check - [SERVICE_URL]/health"
    $summaryLines += "- Stats - [SERVICE_URL]/stats"
    $summaryLines += "- RAG Query - [RAG_URL]/query (POST)"
    $summaryLines += "- WebSocket - [WS_URL]/ws/{client_id}"
    $summaryLines += ""
    $summaryLines += "NEXT STEPS:"
    $summaryLines += "1. Test the system using the provided endpoints"
    $summaryLines += "2. Load historical data - python scripts/process_historical_data.py"
    $summaryLines += "3. Set up monitoring and alerting"
    $summaryLines += "4. Configure frontend application"
    $summaryLines += "5. Set up CI/CD pipelines"
    $summaryLines += ""
    $summaryLines += "TROUBLESHOOTING:"
    $summaryLines += "- Check logs - gcloud logging read ""resource.type=cloud_run_revision"""
    $summaryLines += "- Monitor services - gcloud run services list"
    $summaryLines += "- Check Kubernetes - kubectl get pods -n memgraph"
    $summaryLines += ""
    $summaryLines += "For detailed documentation, see Plan.MD and DEPLOYMENT_STRATEGY.md"

    $summaryText = $summaryLines -join "`r`n"
    Write-ColorOutput Green $summaryText
    
    # Save summary to file
    $summaryText | Out-File -FilePath "deployment-summary-$(Get-Date -Format 'yyyyMMdd-HHmmss').txt" -Encoding UTF8
}

# Main deployment function
function Start-Deployment {
    Write-ColorOutput Magenta "CITY PULSE COMPLETE SYSTEM DEPLOYMENT"
    Write-ColorOutput Magenta "Real-time Urban Incident Management with Graph-RAG"

    try {
        Test-Prerequisites
        Set-GCloudAuth
        Deploy-Infrastructure
        Build-PushImages
        Deploy-GKEMemgraph
        Deploy-CloudRunServices
        Deploy-CloudFunction
        
        # Wait a bit for services to stabilize
        Write-Info "Waiting for services to stabilize..."
        Start-Sleep -Seconds 30
        
        Test-SystemConnectivity
        Load-SampleData
        Run-Tests
        Generate-DeploymentSummary
        
        Write-ColorOutput Green "DEPLOYMENT COMPLETED SUCCESSFULLY!"
    }
    catch {
        Write-Error "Deployment failed: $($_.Exception.Message)"
        Write-Error "Stack trace: $($_.ScriptStackTrace)"
        exit 1
    }
}

# Execute deployment
Start-Deployment
