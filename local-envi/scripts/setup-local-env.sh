#!/bin/bash

# City Pulse Local Environment Setup Script
# This script sets up the complete local development environment

set -e

echo "🚀 Setting up City Pulse Local Development Environment..."

# Check if Docker is running
if ! docker info > /dev/null 2>&1; then
    echo "❌ Docker is not running. Please start Docker and try again."
    exit 1
fi

# Check if Docker Compose is available
if ! command -v docker-compose &> /dev/null; then
    echo "❌ Docker Compose is not installed. Please install Docker Compose and try again."
    exit 1
fi

# Create .env.local from template if it doesn't exist
if [ ! -f .env.local ]; then
    if [ -f .env.template ]; then
        echo "📋 Creating .env.local from template..."
        cp .env.template .env.local
        echo "⚠️  Please edit .env.local and add your GEMINI_API_KEY"
        echo "⚠️  You can get a Gemini API key from: https://makersuite.google.com/app/apikey"
    else
        echo "❌ .env.template not found. Please ensure you're in the correct directory."
        exit 1
    fi
fi

# Check if GEMINI_API_KEY is set
if ! grep -q "GEMINI_API_KEY=.*[^[:space:]]" .env.local; then
    echo "⚠️  GEMINI_API_KEY is not set in .env.local"
    echo "⚠️  Please add your Gemini API key to .env.local before continuing"
    echo "⚠️  You can get a key from: https://makersuite.google.com/app/apikey"
    read -p "Press Enter to continue anyway, or Ctrl+C to exit and set the API key..."
fi

# Create data directory if it doesn't exist
if [ ! -d "data" ]; then
    echo "📁 Creating data directory..."
    mkdir -p data
fi

# Check if dataset exists
if [ ! -f "datsets/bengaluru_urban_incidents_10k.jsonl" ]; then
    echo "⚠️  Dataset file not found at datsets/bengaluru_urban_incidents_10k.jsonl"
    echo "⚠️  The data feeder service may not work properly without this file"
fi

echo "🔧 Building and starting services..."

# Build and start all services
docker-compose --env-file .env.local up --build -d

echo "⏳ Waiting for services to start..."
sleep 10

# Check service health
echo "🔍 Checking service health..."

services=("memgraph:7687" "redis:6379" "pubsub-emulator:8085" "firestore-emulator:8086" "data-feeder:8084" "graph-etl:8083" "rag-orchestrator:8081" "ai-insights-agent:8082" "websocket-server:8080" "frontend:3000")

for service in "${services[@]}"; do
    IFS=':' read -r name port <<< "$service"
    if curl -f -s "http://localhost:$port/health" > /dev/null 2>&1 || curl -f -s "http://localhost:$port" > /dev/null 2>&1; then
        echo "✅ $name is healthy"
    else
        echo "⚠️  $name may not be ready yet (port $port)"
    fi
done

echo ""
echo "🎉 City Pulse Local Environment Setup Complete!"
echo ""
echo "📊 Service URLs:"
echo "   Frontend:          http://localhost:3000"
echo "   WebSocket Server:  http://localhost:8080"
echo "   RAG Orchestrator:  http://localhost:8081"
echo "   AI Insights Agent: http://localhost:8082"
echo "   Graph ETL:         http://localhost:8083"
echo "   Data Feeder:       http://localhost:8084"
echo "   Pub/Sub Emulator:  http://localhost:8085"
echo "   Firestore Emulator: http://localhost:8086"
echo "   Memgraph:          bolt://localhost:7687"
echo "   Redis:             redis://localhost:6379"
echo ""
echo "🔧 Management Commands:"
echo "   Start data feeding:  curl -X POST http://localhost:8084/start"
echo "   Stop data feeding:   curl -X POST http://localhost:8084/stop"
echo "   Reset data:          curl -X POST http://localhost:8084/reset"
echo "   View logs:           docker-compose logs -f [service-name]"
echo "   Stop all services:   docker-compose down"
echo ""
echo "📖 For detailed usage instructions, see LOCAL_SETUP.md"
