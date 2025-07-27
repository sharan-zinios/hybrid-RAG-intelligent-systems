# City Pulse Frontend

Modern React TypeScript frontend for the City Pulse real-time urban incident management system with AI-powered insights.

## Features

- **Real-time Dashboard** - Live incident monitoring with WebSocket updates
- **AI Insights** - Intelligent alerts, predictions, news, and funny notifications
- **Analytics** - Interactive charts and statistics
- **Modern UI** - Material-UI with dark theme and animations
- **Responsive Design** - Works on desktop, tablet, and mobile

## Tech Stack

- **React 18** with TypeScript
- **Material-UI v5** for components and theming
- **Framer Motion** for animations
- **Recharts** for data visualization
- **React Query** for data fetching
- **WebSocket** for real-time updates
- **Axios** for API communication

## Quick Start

### Prerequisites

- Node.js 16+ and npm
- Backend services running (WebSocket server, RAG orchestrator, AI insights agent)

### Installation

```bash
# Install dependencies
npm install

# Set up environment variables
cp .env.example .env
# Edit .env with your configuration

# Start development server
npm start
```

The app will open at `http://localhost:3000`

### Environment Variables

Create a `.env` file with the following variables:

```env
# API Configuration
REACT_APP_API_BASE_URL=http://localhost:8080
REACT_APP_WEBSOCKET_URL=ws://localhost:8080
REACT_APP_RAG_API_URL=http://localhost:8081
REACT_APP_AI_INSIGHTS_API_URL=http://localhost:8082

# Gemini AI Configuration
REACT_APP_GEMINI_API_KEY=your_gemini_api_key_here

# Environment
REACT_APP_ENVIRONMENT=dev
REACT_APP_PROJECT_ID=city-pulse-467118
```

## Architecture

### Components Structure

```
src/
├── components/          # Reusable UI components
│   └── Navbar.tsx      # Navigation bar with connection status
├── contexts/           # React contexts
│   └── WebSocketContext.tsx  # WebSocket connection management
├── pages/              # Main application pages
│   ├── Dashboard.tsx   # Real-time incident dashboard
│   ├── Insights.tsx    # AI insights management
│   └── Analytics.tsx   # Data visualization
├── services/           # API and external services
│   └── api.ts         # Axios clients and API functions
└── App.tsx            # Main application component
```

### Real-time Updates

The frontend uses WebSocket connections to receive real-time updates:

- **Incident Updates** - New incidents, status changes
- **AI Insights** - Generated alerts, predictions, news, and funny notifications
- **System Messages** - Connection status, errors

### AI Insights Integration

The frontend integrates with the AI Insights Agent to:

- Display generated insights in real-time
- Allow manual insight generation
- Categorize insights by type (alert, prediction, news, funny)
- Show confidence scores and priorities

## Pages

### Dashboard (`/`)

- Real-time incident monitoring
- Key statistics and trends
- Recent incidents list
- Latest AI insights
- Connection status indicator

### AI Insights (`/insights`)

- Browse all AI-generated insights
- Filter by type (alerts, predictions, news, funny)
- Search functionality
- Manual insight generation
- Detailed insight information

### Analytics (`/analytics`)

- Incident severity distribution
- Event type analysis
- AI insights statistics
- Summary metrics
- Interactive charts

## Development

### Available Scripts

```bash
# Start development server
npm start

# Build for production
npm run build

# Run tests
npm test

# Lint code
npm run lint
```

### Code Style

- TypeScript strict mode enabled
- ESLint and Prettier configured
- Material-UI theme customization
- Responsive design patterns

## Deployment

### Production Build

```bash
# Create optimized production build
npm run build

# Serve static files
npm install -g serve
serve -s build -l 3000
```

### Docker Deployment

```dockerfile
FROM node:16-alpine as build
WORKDIR /app
COPY package*.json ./
RUN npm ci --only=production
COPY . .
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/build /usr/share/nginx/html
COPY nginx.conf /etc/nginx/nginx.conf
EXPOSE 80
CMD ["nginx", "-g", "daemon off;"]
```

## API Integration

The frontend communicates with three main services:

1. **WebSocket Server** (`localhost:8080`) - Real-time updates
2. **RAG Orchestrator** (`localhost:8081`) - AI query processing
3. **AI Insights Agent** (`localhost:8082`) - Insight generation

### WebSocket Events

```typescript
// Incident updates
{
  type: 'incident_update',
  data: { id, event_type, severity_level, location_name, ... }
}

// AI insights
{
  type: 'ai_insight',
  data: { type, title, description, confidence, priority, ... }
}

// System messages
{
  type: 'system_message',
  data: { message }
}
```

## Troubleshooting

### Common Issues

1. **WebSocket Connection Failed**
   - Check if WebSocket server is running on port 8080
   - Verify REACT_APP_WEBSOCKET_URL in .env

2. **API Errors**
   - Ensure backend services are running
   - Check API URLs in .env file
   - Verify CORS configuration on backend

3. **Build Errors**
   - Clear node_modules and reinstall: `rm -rf node_modules package-lock.json && npm install`
   - Check TypeScript errors: `npm run type-check`

### Performance

- Uses React.memo for component optimization
- Implements virtual scrolling for large lists
- Lazy loading for route-based code splitting
- Efficient WebSocket message handling

## Contributing

1. Follow TypeScript best practices
2. Use Material-UI components consistently
3. Implement responsive design
4. Add proper error handling
5. Write meaningful commit messages

## License

Part of the City Pulse urban incident management system.
