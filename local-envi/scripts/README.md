# City Pulse Setup Scripts

This directory contains setup scripts for the City Pulse local development environment.

## Scripts

### `setup-local-env.sh` (Linux/macOS)
Bash script for setting up the local environment on Linux and macOS systems.

**Usage:**
```bash
chmod +x scripts/setup-local-env.sh
./scripts/setup-local-env.sh
```

### `setup-local-env.ps1` (Windows)
PowerShell script for setting up the local environment on Windows systems.

**Usage:**
```powershell
# Run from PowerShell as Administrator
.\scripts\setup-local-env.ps1

# Skip API key validation (for CI/CD)
.\scripts\setup-local-env.ps1 -SkipApiKeyCheck
```

## What the Scripts Do

1. **Environment Validation**
   - Check if Docker and Docker Compose are installed and running
   - Verify system requirements

2. **Configuration Setup**
   - Create `.env.local` from `.env.template` if it doesn't exist
   - Validate that `GEMINI_API_KEY` is configured
   - Create necessary directories

3. **Service Deployment**
   - Build and start all Docker services using `docker-compose`
   - Wait for services to initialize
   - Perform health checks on all services

4. **Status Report**
   - Display service URLs and ports
   - Show management commands
   - Provide troubleshooting information

## Prerequisites

- Docker Desktop installed and running
- Docker Compose available
- Gemini API key (get from [Google AI Studio](https://makersuite.google.com/app/apikey))

## Post-Setup

After running the setup script:

1. **Access the Frontend**: http://localhost:3000
2. **Start Data Feeding**: `curl -X POST http://localhost:8084/start`
3. **Monitor Services**: `docker-compose logs -f`

For detailed usage instructions, see the main `LOCAL_SETUP.md` file.
