# City Pulse Troubleshooting Script
# This script helps diagnose and fix common issues

Write-Host "🔍 City Pulse Troubleshooting Script" -ForegroundColor Cyan
Write-Host "=====================================" -ForegroundColor Cyan

# Check Docker status
Write-Host "`n1. Checking Docker Status..." -ForegroundColor Yellow
try {
    docker info | Out-Null
    Write-Host "✅ Docker is running" -ForegroundColor Green
} catch {
    Write-Host "❌ Docker is not running. Please start Docker Desktop." -ForegroundColor Red
    exit 1
}

# Check running containers
Write-Host "`n2. Checking Running Containers..." -ForegroundColor Yellow
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"

# Check all containers (including stopped)
Write-Host "`n3. Checking All Containers..." -ForegroundColor Yellow
docker ps -a --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"

# Check Docker Compose services
Write-Host "`n4. Checking Docker Compose Status..." -ForegroundColor Yellow
if (Test-Path "docker-compose.yml") {
    docker-compose ps
} else {
    Write-Host "❌ docker-compose.yml not found in current directory" -ForegroundColor Red
}

# Check logs for frontend service
Write-Host "`n5. Checking Frontend Logs (last 20 lines)..." -ForegroundColor Yellow
docker-compose logs --tail=20 frontend

# Check logs for websocket-server service
Write-Host "`n6. Checking WebSocket Server Logs (last 20 lines)..." -ForegroundColor Yellow
docker-compose logs --tail=20 websocket-server

# Test connectivity to services
Write-Host "`n7. Testing Service Connectivity..." -ForegroundColor Yellow

$services = @(
    @{name="Frontend"; url="http://localhost:3000"},
    @{name="WebSocket Server"; url="http://localhost:8080/health"},
    @{name="RAG Orchestrator"; url="http://localhost:8081/health"},
    @{name="AI Insights Agent"; url="http://localhost:8082/health"},
    @{name="Graph ETL"; url="http://localhost:8083/health"},
    @{name="Data Feeder"; url="http://localhost:8084/health"}
)

foreach ($service in $services) {
    try {
        $response = Invoke-WebRequest -Uri $service.url -Method GET -TimeoutSec 5 -ErrorAction Stop
        Write-Host "✅ $($service.name): $($response.StatusCode)" -ForegroundColor Green
    } catch {
        Write-Host "❌ $($service.name): Not responding" -ForegroundColor Red
    }
}

# Restart options
Write-Host "`n8. Restart Options:" -ForegroundColor Yellow
Write-Host "   To restart all services: docker-compose restart" -ForegroundColor White
Write-Host "   To restart frontend only: docker-compose restart frontend" -ForegroundColor White
Write-Host "   To rebuild and restart: docker-compose up --build -d" -ForegroundColor White
Write-Host "   To stop all services: docker-compose down" -ForegroundColor White

# Offer to restart frontend
$restart = Read-Host "`nWould you like to restart the frontend service? (y/n)"
if ($restart -eq "y" -or $restart -eq "Y") {
    Write-Host "🔄 Restarting frontend service..." -ForegroundColor Yellow
    docker-compose restart frontend
    
    Write-Host "⏳ Waiting for frontend to start..." -ForegroundColor Yellow
    Start-Sleep -Seconds 10
    
    try {
        $response = Invoke-WebRequest -Uri "http://localhost:3000" -Method GET -TimeoutSec 10 -ErrorAction Stop
        Write-Host "✅ Frontend is now responding!" -ForegroundColor Green
        Write-Host "🌐 Access the application at: http://localhost:3000" -ForegroundColor Cyan
    } catch {
        Write-Host "❌ Frontend is still not responding. Check the logs above for errors." -ForegroundColor Red
    }
}
