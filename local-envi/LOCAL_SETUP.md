# City Pulse Local Development Environment

Complete local development setup for City Pulse real-time urban incident management system with Dockerized services and AI insights.

## 🏗️ Architecture Overview

The local environment replicates the complete cloud architecture using Docker containers and emulators:

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Frontend      │    │  WebSocket      │    │  RAG            │
│   React App     │◄──►│  Server         │◄──►│  Orchestrator   │
│   Port: 3000    │    │  Port: 8080     │    │  Port: 8081     │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         │                       ▼                       ▼
         │              ┌─────────────────┐    ┌─────────────────┐
         │              │  Pub/Sub        │    │  Memgraph       │
         │              │  Emulator       │    │  Graph DB       │
         │              │  Port: 8085     │    │  Port: 7687     │
         │              └─────────────────┘    └─────────────────┘
         │                       │                       │
         ▼                       ▼                       ▼
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│  AI Insights    │    │  Graph ETL      │    │  Data Feeder    │
│  Agent          │    │  Service        │    │  JSONL Stream   │
│  Port: 8082     │    │  Port: 8083     │    │  Port: 8084     │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         ▼                       ▼                       ▼
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│  Firestore      │    │  Redis Cache    │    │  Sample Data    │
│  Emulator       │    │  Port: 6379     │    │  10k Incidents  │
│  Port: 8086     │    └─────────────────┘    └─────────────────┘
└─────────────────┘
```

## 🚀 Quick Start

### Prerequisites

- **Docker Desktop** (latest version)
- **Docker Compose** (v2.0+)
- **Git** (for cloning)
- **Gemini API Key** ([Get one here](https://makersuite.google.com/app/apikey))

### One-Command Setup

```bash
# Clone and setup everything
git clone <your-repo>
cd city-pulse/local-envi
chmod +x scripts/*.sh
./scripts/setup-local-env.sh
```

This script will:
1. ✅ Check prerequisites
2. ✅ Copy all service files
3. ✅ Setup environment configuration
4. ✅ Copy sample data
5. ✅ Build Docker images
6. ✅ Start all services
7. ✅ Verify health checks

### Manual Setup (Alternative)

If you prefer step-by-step setup:

```bash
# 1. Setup environment
cp .env.template .env.local
# Edit .env.local and add your Gemini API key

# 2. Build services
docker-compose build

# 3. Start services
./scripts/start-all-services.sh
```

## 📁 Directory Structure

```
local-envi/
├── docker-compose.yml          # Complete service orchestration
├── .env.template              # Environment configuration template
├── .env.local                 # Your local environment (create from template)
│
├── frontend/                  # React frontend (copied from main)
│   ├── src/                   # Source code
│   ├── public/                # Static assets
│   ├── package.json           # Dependencies (with dev script)
│   ├── Dockerfile.local       # Local development container
│   └── tsconfig.json          # TypeScript configuration
│
├── services/                  # All backend services
│   ├── websocket-server/      # Real-time WebSocket service
│   ├── rag-orchestrator/      # AI query processing
│   ├── graph-etl/             # Graph database ETL
│   ├── ai-insights-agent/     # Gemini AI insights
│   └── data-feeder/           # JSONL data streaming service
│       ├── main.py            # FastAPI data feeder
│       ├── requirements.txt   # Python dependencies
│       └── Dockerfile         # Container definition
│
├── data/                      # Sample data
│   └── bengaluru_urban_incidents_10k.jsonl
│
├── scripts/                   # Management scripts
│   ├── setup-local-env.sh     # Complete environment setup
│   ├── start-all-services.sh  # Start all services
│   └── feed-sample-data.sh    # Manual data feeding
│
├── logs/                      # Service logs
└── LOCAL_SETUP.md            # This documentation
```

## 🔧 Service Configuration

### Infrastructure Services

| Service | Port | Purpose | Health Check |
|---------|------|---------|--------------|
| **Memgraph** | 7687, 7444 | Graph database | http://localhost:7444 |
| **Firestore Emulator** | 8086 | Document storage | Auto-configured |
| **Pub/Sub Emulator** | 8085 | Message queue | Auto-configured |
| **Redis** | 6379 | Caching layer | Auto-configured |

### Application Services

| Service | Port | Purpose | Health Check |
|---------|------|---------|--------------|
| **WebSocket Server** | 8080 | Real-time updates | http://localhost:8080/health |
| **RAG Orchestrator** | 8081 | AI query processing | http://localhost:8081/health |
| **AI Insights Agent** | 8082 | Gemini AI insights | http://localhost:8082/health |
| **Graph ETL** | 8083 | Data processing | http://localhost:8083/health |
| **Data Feeder** | 8084 | JSONL streaming | http://localhost:8084/health |
| **Frontend** | 3000 | React application | http://localhost:3000 |

## 🔑 Environment Configuration

### Required Variables

```bash
# Gemini AI (REQUIRED)
GEMINI_API_KEY=your_actual_api_key_here

# Project Configuration
PROJECT_ID=city-pulse-local
ENVIRONMENT=local
REGION=local
```

### Service URLs

```bash
# Frontend Configuration
REACT_APP_API_BASE_URL=http://localhost:8080
REACT_APP_WEBSOCKET_URL=ws://localhost:8080
REACT_APP_RAG_API_URL=http://localhost:8081
REACT_APP_AI_INSIGHTS_API_URL=http://localhost:8082
```

### Database Configuration

```bash
# Memgraph
MEMGRAPH_HOST=memgraph
MEMGRAPH_PORT=7687
MEMGRAPH_USER=memgraph
MEMGRAPH_PASSWORD=citypulse123

# Emulators
PUBSUB_EMULATOR_HOST=pubsub-emulator:8085
FIRESTORE_EMULATOR_HOST=firestore-emulator:8086
```

## 📊 Data Flow

### Local Data Pipeline

1. **Data Feeder** reads `bengaluru_urban_incidents_10k.jsonl`
2. **Streams incidents** to Pub/Sub emulator (every 5 seconds)
3. **Graph ETL** processes incidents and updates Memgraph
4. **RAG Orchestrator** queries graph data for AI processing
5. **AI Insights Agent** generates insights using Gemini AI
6. **WebSocket Server** broadcasts updates to frontend
7. **Frontend** displays real-time incidents and AI insights

### Data Feeder Controls

```bash
# Start data feeding
curl -X POST http://localhost:8084/start

# Stop data feeding
curl -X POST http://localhost:8084/stop

# Reset to beginning
curl -X POST http://localhost:8084/reset

# Check status
curl http://localhost:8084/stats
```

## 🛠️ Development Workflow

### Starting Development

```bash
# Start all services
./scripts/start-all-services.sh

# Or start specific services
docker-compose up -d memgraph firestore-emulator pubsub-emulator
docker-compose up -d websocket-server rag-orchestrator
docker-compose up -d frontend
```

### Viewing Logs

```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f frontend
docker-compose logs -f websocket-server
docker-compose logs -f ai-insights-agent
```

### Frontend Development

```bash
# For hot reloading, run frontend locally
cd frontend
npm install
npm run dev  # or npm start
```

### Service Development

```bash
# Rebuild specific service
docker-compose build websocket-server
docker-compose up -d websocket-server

# View service logs
docker-compose logs -f websocket-server
```

## 🔍 Monitoring & Debugging

### Health Checks

```bash
# Check all service health
curl http://localhost:8080/health  # WebSocket
curl http://localhost:8081/health  # RAG
curl http://localhost:8082/health  # AI Insights
curl http://localhost:8083/health  # Graph ETL
curl http://localhost:8084/health  # Data Feeder
```

### Service Status

```bash
# View running containers
docker-compose ps

# View resource usage
docker stats

# View networks
docker network ls
```

### Database Access

```bash
# Memgraph Lab (Graph visualization)
open http://localhost:7444

# Connect to Memgraph directly
docker exec -it citypulse-memgraph mgconsole
```

### Sample Queries

```cypher
// View all incidents
MATCH (i:Incident) RETURN i LIMIT 10;

// View incident types
MATCH (i:Incident) RETURN DISTINCT i.event_type;

// View incidents by severity
MATCH (i:Incident) WHERE i.severity = 'High' RETURN COUNT(i);
```

## 🚨 Troubleshooting

### Common Issues

#### 1. Port Already in Use
```bash
# Find process using port
lsof -i :3000
kill -9 <PID>

# Or use different ports in .env.local
```

#### 2. Docker Build Fails
```bash
# Clean Docker cache
docker system prune -a
docker-compose build --no-cache
```

#### 3. Services Not Starting
```bash
# Check Docker resources
docker system df
docker system prune

# Restart Docker Desktop
```

#### 4. Gemini API Errors
```bash
# Verify API key
curl -H "Authorization: Bearer $GEMINI_API_KEY" \
  https://generativelanguage.googleapis.com/v1/models
```

#### 5. Data Not Flowing
```bash
# Check data feeder status
curl http://localhost:8084/stats

# Restart data feeding
curl -X POST http://localhost:8084/reset
curl -X POST http://localhost:8084/start
```

### Log Analysis

```bash
# Search for errors
docker-compose logs | grep -i error

# Filter by service
docker-compose logs websocket-server | grep -i "websocket"

# Follow specific service logs
docker-compose logs -f --tail=100 ai-insights-agent
```

## 🔄 Data Management

### Sample Data

The system includes 10,000 Bengaluru urban incidents with:
- **29 fields** per incident
- **Geographic coordinates**
- **Event types** (traffic, utilities, safety, etc.)
- **Severity levels** (Low, Medium, High, Critical)
- **Timestamps** and metadata

### Data Reset

```bash
# Reset all data
docker-compose down -v  # Removes volumes
docker-compose up -d

# Reset just the data feeder
curl -X POST http://localhost:8084/reset
```

### Custom Data

Replace `data/bengaluru_urban_incidents_10k.jsonl` with your own JSONL file following the same schema.

## 🎯 Development Tips

### Hot Reloading

- **Frontend**: Automatic with React dev server
- **Backend**: Restart containers after code changes
- **Data**: Use data feeder API to control flow

### Performance Optimization

```bash
# Increase Docker resources
# Docker Desktop → Settings → Resources

# Optimize data feeding interval
# Edit FEED_INTERVAL in .env.local
```

### Testing AI Features

```bash
# Test RAG queries
curl -X POST http://localhost:8081/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What are the traffic incidents in Bangalore?"}'

# Test AI insights generation
curl -X POST http://localhost:8082/generate-insight \
  -H "Content-Type: application/json" \
  -d '{"type": "alert"}'
```

## 🔐 Security Notes

- **Local only**: All services run locally
- **No cloud dependencies**: Complete offline development
- **API keys**: Only Gemini API key required
- **Data privacy**: All data stays local

## 📚 Additional Resources

- **Memgraph Documentation**: https://memgraph.com/docs
- **Gemini API Documentation**: https://ai.google.dev/docs
- **Docker Compose Reference**: https://docs.docker.com/compose/
- **React Development**: https://react.dev/

## 🆘 Support

If you encounter issues:

1. **Check logs**: `docker-compose logs -f`
2. **Verify health**: Visit health check URLs
3. **Reset environment**: `docker-compose down -v && docker-compose up -d`
4. **Check prerequisites**: Ensure Docker is running

---

**Happy coding with City Pulse! 🚀**
