# City Pulse Local Environment Setup Script (Windows)
# This script sets up the complete local development environment on Windows

param(
    [switch]$SkipApiKeyCheck
)

Write-Host "🚀 Setting up City Pulse Local Development Environment..." -ForegroundColor Green

# Check if Docker is running
try {
    docker info | Out-Null
    Write-Host "✅ Docker is running" -ForegroundColor Green
} catch {
    Write-Host "❌ Docker is not running. Please start Docker Desktop and try again." -ForegroundColor Red
    exit 1
}

# Check if Docker Compose is available
try {
    docker-compose --version | Out-Null
    Write-Host "✅ Docker Compose is available" -ForegroundColor Green
} catch {
    Write-Host "❌ Docker Compose is not installed. Please install Docker Compose and try again." -ForegroundColor Red
    exit 1
}

# Create .env.local from template if it doesn't exist
if (-not (Test-Path ".env.local")) {
    if (Test-Path ".env.template") {
        Write-Host "📋 Creating .env.local from template..." -ForegroundColor Yellow
        Copy-Item ".env.template" ".env.local"
        Write-Host "⚠️  Please edit .env.local and add your GEMINI_API_KEY" -ForegroundColor Yellow
        Write-Host "⚠️  You can get a Gemini API key from: https://makersuite.google.com/app/apikey" -ForegroundColor Yellow
    } else {
        Write-Host "❌ .env.template not found. Please ensure you're in the correct directory." -ForegroundColor Red
        exit 1
    }
}

# Check if GEMINI_API_KEY is set
if (-not $SkipApiKeyCheck) {
    $envContent = Get-Content ".env.local" -Raw
    if (-not ($envContent -match "GEMINI_API_KEY=.+")) {
        Write-Host "⚠️  GEMINI_API_KEY is not set in .env.local" -ForegroundColor Yellow
        Write-Host "⚠️  Please add your Gemini API key to .env.local before continuing" -ForegroundColor Yellow
        Write-Host "⚠️  You can get a key from: https://makersuite.google.com/app/apikey" -ForegroundColor Yellow
        $continue = Read-Host "Press Enter to continue anyway, or Ctrl+C to exit and set the API key"
    }
}

# Create data directory if it doesn't exist
if (-not (Test-Path "data")) {
    Write-Host "📁 Creating data directory..." -ForegroundColor Yellow
    New-Item -ItemType Directory -Path "data" | Out-Null
}

# Check if dataset exists
if (-not (Test-Path "datsets\bengaluru_urban_incidents_10k.jsonl")) {
    Write-Host "⚠️  Dataset file not found at datsets\bengaluru_urban_incidents_10k.jsonl" -ForegroundColor Yellow
    Write-Host "⚠️  The data feeder service may not work properly without this file" -ForegroundColor Yellow
}

Write-Host "🔧 Building and starting services..." -ForegroundColor Green

# Build and start all services
docker-compose --env-file .env.local up --build -d

Write-Host "⏳ Waiting for services to start..." -ForegroundColor Yellow
Start-Sleep -Seconds 10

# Check service health
Write-Host "🔍 Checking service health..." -ForegroundColor Yellow

$services = @(
    @{name="memgraph"; port=7687},
    @{name="redis"; port=6379},
    @{name="pubsub-emulator"; port=8085},
    @{name="firestore-emulator"; port=8086},
    @{name="data-feeder"; port=8084},
    @{name="graph-etl"; port=8083},
    @{name="rag-orchestrator"; port=8081},
    @{name="ai-insights-agent"; port=8082},
    @{name="websocket-server"; port=8080},
    @{name="frontend"; port=3000}
)

foreach ($service in $services) {
    try {
        $response = Invoke-WebRequest -Uri "http://localhost:$($service.port)/health" -Method GET -TimeoutSec 5 -ErrorAction Stop
        Write-Host "✅ $($service.name) is healthy" -ForegroundColor Green
    } catch {
        try {
            $response = Invoke-WebRequest -Uri "http://localhost:$($service.port)" -Method GET -TimeoutSec 5 -ErrorAction Stop
            Write-Host "✅ $($service.name) is responding" -ForegroundColor Green
        } catch {
            Write-Host "⚠️  $($service.name) may not be ready yet (port $($service.port))" -ForegroundColor Yellow
        }
    }
}

Write-Host ""
Write-Host "🎉 City Pulse Local Environment Setup Complete!" -ForegroundColor Green
Write-Host ""
Write-Host "📊 Service URLs:" -ForegroundColor Cyan
Write-Host "   Frontend:          http://localhost:3000" -ForegroundColor White
Write-Host "   WebSocket Server:  http://localhost:8080" -ForegroundColor White
Write-Host "   RAG Orchestrator:  http://localhost:8081" -ForegroundColor White
Write-Host "   AI Insights Agent: http://localhost:8082" -ForegroundColor White
Write-Host "   Graph ETL:         http://localhost:8083" -ForegroundColor White
Write-Host "   Data Feeder:       http://localhost:8084" -ForegroundColor White
Write-Host "   Pub/Sub Emulator:  http://localhost:8085" -ForegroundColor White
Write-Host "   Firestore Emulator: http://localhost:8086" -ForegroundColor White
Write-Host "   Memgraph:          bolt://localhost:7687" -ForegroundColor White
Write-Host "   Redis:             redis://localhost:6379" -ForegroundColor White
Write-Host ""
Write-Host "🔧 Management Commands:" -ForegroundColor Cyan
Write-Host "   Start data feeding:  Invoke-RestMethod -Uri 'http://localhost:8084/start' -Method POST" -ForegroundColor White
Write-Host "   Stop data feeding:   Invoke-RestMethod -Uri 'http://localhost:8084/stop' -Method POST" -ForegroundColor White
Write-Host "   Reset data:          Invoke-RestMethod -Uri 'http://localhost:8084/reset' -Method POST" -ForegroundColor White
Write-Host "   View logs:           docker-compose logs -f [service-name]" -ForegroundColor White
Write-Host "   Stop all services:   docker-compose down" -ForegroundColor White
Write-Host ""
Write-Host "📖 For detailed usage instructions, see LOCAL_SETUP.md" -ForegroundColor Cyan
