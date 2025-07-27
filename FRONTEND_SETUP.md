# City Pulse Frontend Setup Guide

This guide will help you set up the complete City Pulse frontend with AI-powered insights.

## 🚀 Quick Start

### Prerequisites

1. **Node.js 16+** and npm
2. **Backend services** running (from previous deployment)
3. **Gemini API Key** from Google AI Studio

### Step 1: Install Frontend Dependencies

```bash
cd frontend
npm install
```

### Step 2: Configure Environment

```bash
# Copy environment template
cp .env .env.local

# Edit .env.local with your configuration
```

Update the `.env.local` file:

```env
# API Configuration
REACT_APP_API_BASE_URL=https://your-websocket-server-url
REACT_APP_RAG_API_URL=https://your-rag-orchestrator-url
REACT_APP_AI_INSIGHTS_API_URL=https://your-ai-insights-agent-url

# Gemini AI Configuration
REACT_APP_GEMINI_API_KEY=your_actual_gemini_api_key_here

# Environment
REACT_APP_ENVIRONMENT=dev
REACT_APP_PROJECT_ID=city-pulse-467118
```

### Step 3: Deploy AI Insights Agent

```powershell
# Deploy the AI insights service
.\scripts\deploy-ai-insights.ps1 -ProjectId "city-pulse-467118"
```

### Step 4: Start Frontend Development Server

```bash
cd frontend
npm start
```

The frontend will open at `http://localhost:3000`

## 🏗️ Architecture Overview

### Components

```
City Pulse Frontend
├── Dashboard (/)           # Real-time incident monitoring
├── AI Insights (/insights) # AI-generated insights and notifications
└── Analytics (/analytics)  # Data visualization and trends
```

### Real-time Features

- **Live Incident Updates** via WebSocket
- **AI Insights Notifications** (alerts, predictions, news, funny)
- **Connection Status** indicator
- **Auto-reconnection** on network issues

### AI Insights Types

1. **🚨 Alerts** - Critical situations requiring immediate attention
2. **📈 Predictions** - Future incident forecasts and trends
3. **📰 News** - Interesting urban trends and success stories
4. **😄 Funny** - Light-hearted observations about city life

## 🔧 Configuration

### API Endpoints

The frontend connects to three main services:

| Service | Default URL | Purpose |
|---------|-------------|---------|
| WebSocket Server | `localhost:8080` | Real-time updates |
| RAG Orchestrator | `localhost:8081` | AI query processing |
| AI Insights Agent | `localhost:8082` | Insight generation |

### Environment Variables

| Variable | Description | Example |
|----------|-------------|---------|
| `REACT_APP_GEMINI_API_KEY` | Google Gemini AI API key | `AIza...` |
| `REACT_APP_API_BASE_URL` | WebSocket server URL | `https://...` |
| `REACT_APP_RAG_API_URL` | RAG orchestrator URL | `https://...` |
| `REACT_APP_AI_INSIGHTS_API_URL` | AI insights agent URL | `https://...` |

## 🤖 AI Insights Integration

### How It Works

1. **Background Analysis** - AI agent analyzes graph data every 5 minutes
2. **Insight Generation** - Uses Gemini AI to create intelligent insights
3. **Real-time Delivery** - Insights broadcasted via Pub/Sub → WebSocket
4. **Frontend Display** - Insights appear in real-time with notifications

### System Prompts

The AI agent uses specialized prompts for each insight type:

- **Alerts**: Focus on urgent situations and safety-critical issues
- **Predictions**: Analyze patterns for future incident forecasting
- **News**: Highlight positive trends and interesting statistics
- **Funny**: Generate light-hearted, family-friendly observations

### Manual Generation

Users can manually trigger insight generation using the floating action buttons in the Insights page.

## 📊 Features

### Dashboard
- Real-time incident statistics
- Recent incidents list with severity indicators
- Latest AI insights preview
- Connection status monitoring

### AI Insights
- Browse all generated insights
- Filter by type (alert, prediction, news, funny)
- Search functionality
- Manual insight generation
- Confidence scores and priorities

### Analytics
- Interactive charts and visualizations
- Incident severity distribution
- Event type analysis
- AI insights statistics

## 🛠️ Development

### Local Development

```bash
# Start all services locally
npm run dev:all

# Or start individually
npm run dev:frontend
npm run dev:websocket
npm run dev:rag
npm run dev:insights
```

### Testing

```bash
# Run frontend tests
cd frontend
npm test

# Test API connections
npm run test:api

# Test WebSocket connection
npm run test:websocket
```

### Building for Production

```bash
# Create optimized build
cd frontend
npm run build

# Serve locally
npm install -g serve
serve -s build -l 3000
```

## 🚀 Deployment

### Frontend Deployment Options

#### Option 1: Firebase Hosting

```bash
# Install Firebase CLI
npm install -g firebase-tools

# Initialize Firebase
firebase init hosting

# Deploy
npm run build
firebase deploy
```

#### Option 2: Cloud Run (Static)

```dockerfile
# Dockerfile for frontend
FROM nginx:alpine
COPY build /usr/share/nginx/html
COPY nginx.conf /etc/nginx/nginx.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
```

#### Option 3: Vercel/Netlify

```bash
# Deploy to Vercel
npm install -g vercel
vercel --prod

# Or deploy to Netlify
npm install -g netlify-cli
netlify deploy --prod --dir=build
```

### Environment-specific Deployments

```bash
# Development
REACT_APP_ENVIRONMENT=dev npm run build

# Staging
REACT_APP_ENVIRONMENT=staging npm run build

# Production
REACT_APP_ENVIRONMENT=prod npm run build
```

## 🔍 Troubleshooting

### Common Issues

#### 1. WebSocket Connection Failed
```
Error: WebSocket connection failed
```
**Solution:**
- Check if WebSocket server is running
- Verify `REACT_APP_API_BASE_URL` in .env
- Check CORS configuration on backend

#### 2. AI Insights Not Appearing
```
No insights generated
```
**Solution:**
- Verify Gemini API key is set correctly
- Check AI Insights Agent deployment
- Ensure Pub/Sub topics are created
- Check Memgraph connection

#### 3. API Errors
```
Network Error or 500 Internal Server Error
```
**Solution:**
- Ensure all backend services are running
- Check service URLs in .env
- Verify authentication and permissions

### Debug Mode

Enable debug mode for detailed logging:

```env
REACT_APP_DEBUG=true
REACT_APP_LOG_LEVEL=debug
```

### Health Checks

Test service connectivity:

```bash
# Check WebSocket server
curl https://your-websocket-url/health

# Check RAG orchestrator
curl https://your-rag-url/health

# Check AI insights agent
curl https://your-insights-url/health
```

## 📱 Mobile Responsiveness

The frontend is fully responsive and works on:
- Desktop (1920px+)
- Laptop (1024px+)
- Tablet (768px+)
- Mobile (320px+)

## 🎨 Customization

### Theme Customization

Edit `src/index.tsx` to customize the Material-UI theme:

```typescript
const theme = createTheme({
  palette: {
    mode: 'dark', // or 'light'
    primary: {
      main: '#2196f3', // Your brand color
    },
    // ... other customizations
  },
});
```

### Adding New Insight Types

1. Update AI agent prompts in `services/ai-insights-agent/main.py`
2. Add new insight type to frontend in `src/pages/Insights.tsx`
3. Update WebSocket message handling in `src/contexts/WebSocketContext.tsx`

## 📈 Performance

### Optimization Features

- React.memo for component optimization
- Lazy loading for routes
- Virtual scrolling for large lists
- Efficient WebSocket message handling
- Image optimization and compression

### Monitoring

- Real-time connection status
- API response time tracking
- Error boundary implementation
- Performance metrics collection

## 🔐 Security

### Best Practices Implemented

- Environment variable protection
- API key security
- CORS configuration
- Input sanitization
- XSS protection

### Security Checklist

- [ ] Gemini API key stored securely
- [ ] HTTPS enabled in production
- [ ] CORS properly configured
- [ ] No sensitive data in client-side code
- [ ] Regular dependency updates

## 📞 Support

For issues and questions:

1. Check the troubleshooting section above
2. Review the console logs for errors
3. Test individual service health endpoints
4. Verify environment configuration

## 🎯 Next Steps

After successful setup:

1. **Add your Gemini API key** to enable AI insights
2. **Customize the theme** to match your brand
3. **Configure monitoring** and alerting
4. **Set up CI/CD** for automated deployments
5. **Scale services** based on usage patterns

---

**Congratulations!** 🎉 You now have a fully functional City Pulse frontend with AI-powered insights!
