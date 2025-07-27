# Deploy AI Insights Agent to Cloud Run
param(
    [Parameter(Mandatory=$true)]
    [string]$ProjectId,
    
    [Parameter(Mandatory=$false)]
    [string]$Region = "us-central1",
    
    [Parameter(Mandatory=$false)]
    [string]$Environment = "dev"
)

Write-Host "🤖 Deploying AI Insights Agent..." -ForegroundColor Cyan

# Set project
gcloud config set project $ProjectId

# Build and push Docker image
$imageName = "gcr.io/$ProjectId/citypulse-ai-insights-agent:latest"

Write-Host "📦 Building Docker image..." -ForegroundColor Yellow
Set-Location "services/ai-insights-agent"

docker build -t $imageName .
if ($LASTEXITCODE -ne 0) {
    Write-Host "❌ Docker build failed" -ForegroundColor Red
    exit 1
}

Write-Host "🚀 Pushing Docker image..." -ForegroundColor Yellow
docker push $imageName
if ($LASTEXITCODE -ne 0) {
    Write-Host "❌ Docker push failed" -ForegroundColor Red
    exit 1
}

# Deploy to Cloud Run
Write-Host "☁️ Deploying to Cloud Run..." -ForegroundColor Yellow

gcloud run deploy citypulse-ai-insights-agent `
    --image=$imageName `
    --platform=managed `
    --region=$Region `
    --allow-unauthenticated `
    --memory=1Gi `
    --cpu=1 `
    --min-instances=0 `
    --max-instances=10 `
    --timeout=300 `
    --concurrency=10 `
    --port=8080 `
    --set-env-vars="PROJECT_ID=$ProjectId,ENVIRONMENT=$Environment,REGION=$Region" `
    --no-cpu-throttling `
    --startup-cpu-boost

if ($LASTEXITCODE -ne 0) {
    Write-Host "❌ Cloud Run deployment failed" -ForegroundColor Red
    exit 1
}

# Create Pub/Sub topic for WebSocket updates if it doesn't exist
Write-Host "📡 Setting up Pub/Sub topic..." -ForegroundColor Yellow

$topicName = "websocket-updates-$Environment"
gcloud pubsub topics create $topicName 2>$null
if ($LASTEXITCODE -eq 0) {
    Write-Host "✅ Created Pub/Sub topic: $topicName" -ForegroundColor Green
} else {
    Write-Host "ℹ️ Pub/Sub topic already exists: $topicName" -ForegroundColor Blue
}

# Create subscription for WebSocket server
$subscriptionName = "websocket-updates-sub-$Environment"
gcloud pubsub subscriptions create $subscriptionName --topic=$topicName 2>$null
if ($LASTEXITCODE -eq 0) {
    Write-Host "✅ Created Pub/Sub subscription: $subscriptionName" -ForegroundColor Green
} else {
    Write-Host "ℹ️ Pub/Sub subscription already exists: $subscriptionName" -ForegroundColor Blue
}

# Get service URL
$serviceUrl = gcloud run services describe citypulse-ai-insights-agent --region=$Region --format="value(status.url)"

Write-Host "🎉 AI Insights Agent deployed successfully!" -ForegroundColor Green
Write-Host "📍 Service URL: $serviceUrl" -ForegroundColor Cyan
Write-Host "🔍 Health check: $serviceUrl/health" -ForegroundColor Cyan

# Test health endpoint
Write-Host "🏥 Testing health endpoint..." -ForegroundColor Yellow
try {
    $response = Invoke-RestMethod -Uri "$serviceUrl/health" -Method Get -TimeoutSec 30
    Write-Host "✅ Health check passed: $($response.status)" -ForegroundColor Green
} catch {
    Write-Host "⚠️ Health check failed: $($_.Exception.Message)" -ForegroundColor Yellow
    Write-Host "   Service may still be starting up..." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "📋 Next Steps:" -ForegroundColor Cyan
Write-Host "1. Add your Gemini API key to the environment variables" -ForegroundColor White
Write-Host "2. Update WebSocket server to use the new Pub/Sub topic" -ForegroundColor White
Write-Host "3. Test insight generation: POST $serviceUrl/generate-insight/funny" -ForegroundColor White

Set-Location "../.."
