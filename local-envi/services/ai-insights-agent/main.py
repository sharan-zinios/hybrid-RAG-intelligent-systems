import asyncio
import json
import logging
import os
import random
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from google.cloud import pubsub_v1, firestore
from pydantic import BaseModel
import uvicorn
from neo4j import GraphDatabase
import google.generativeai as genai

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="City Pulse AI Insights Agent", version="1.0.0")

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configuration
PROJECT_ID = os.getenv("PROJECT_ID", "city-pulse-local")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
INSIGHT_GENERATION_INTERVAL = int(os.getenv("INSIGHT_GENERATION_INTERVAL", "300"))  # 5 minutes

# Database configuration
MEMGRAPH_HOST = os.getenv("MEMGRAPH_HOST", "memgraph")
MEMGRAPH_PORT = int(os.getenv("MEMGRAPH_PORT", "7687"))
MEMGRAPH_USER = os.getenv("MEMGRAPH_USER", "admin")
MEMGRAPH_PASSWORD = os.getenv("MEMGRAPH_PASSWORD", "admin")

# AI Configuration
GENERATION_MODEL = os.getenv("GENERATION_MODEL", "gemini-1.5-pro")
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "8192"))
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.7"))

# Global state
class InsightsState:
    def __init__(self):
        self.is_running = False
        self.insights_generated = 0
        self.start_time: Optional[datetime] = None
        self.last_generation: Optional[datetime] = None
        
state = InsightsState()

# Global connections
graph_driver = None
firestore_client = None
publisher = None

class InsightRequest(BaseModel):
    type: str  # alert, prediction, news, funny
    context: Optional[Dict[str, Any]] = None

class InsightResponse(BaseModel):
    id: str
    type: str
    title: str
    content: str
    confidence: float
    timestamp: str
    data_sources: List[Dict[str, Any]]

# AI System Prompts
INSIGHT_PROMPTS = {
    "alert": """
    You are an AI urban monitoring system analyzing real-time incident data from Bengaluru city.
    Generate a CRITICAL ALERT based on the incident patterns you observe.
    Focus on:
    - Immediate safety concerns
    - Traffic disruptions requiring urgent attention
    - Infrastructure failures
    - Emergency situations
    
    Be specific, actionable, and urgent in tone. Include location details and recommended actions.
    Keep the alert concise but informative (2-3 sentences).
    """,
    
    "prediction": """
    You are an AI urban analytics system analyzing incident patterns in Bengaluru city.
    Generate a PREDICTIVE INSIGHT about future incidents based on current patterns.
    Focus on:
    - Traffic congestion predictions
    - Infrastructure maintenance needs
    - Seasonal incident patterns
    - Resource allocation recommendations
    
    Be data-driven and include confidence levels. Explain the reasoning behind your prediction.
    Keep predictions realistic and actionable (3-4 sentences).
    """,
    
    "news": """
    You are an AI city reporter analyzing positive trends in Bengaluru's urban management.
    Generate a POSITIVE NEWS INSIGHT highlighting improvements or interesting statistics.
    Focus on:
    - Reduced incident rates in certain areas
    - Successful infrastructure improvements
    - Positive community responses
    - Interesting urban statistics
    
    Be optimistic and engaging. Include specific numbers and locations when possible.
    Keep the news brief but informative (2-3 sentences).
    """,
    
    "funny": """
    You are an AI with a sense of humor analyzing urban incidents in Bengaluru city.
    Generate a LIGHT-HEARTED, FAMILY-FRIENDLY observation about city life.
    Focus on:
    - Quirky incident patterns
    - Amusing (but harmless) urban situations
    - Interesting coincidences in the data
    - Light observations about city behavior
    
    Be witty but respectful. Avoid making fun of serious situations.
    Keep it brief and amusing (1-2 sentences).
    """
}

def init_connections():
    """Initialize database connections"""
    global graph_driver, firestore_client, publisher
    
    try:
        # Initialize Memgraph connection
        uri = f"bolt://{MEMGRAPH_HOST}:{MEMGRAPH_PORT}"
        graph_driver = GraphDatabase.driver(
            uri, 
            auth=(MEMGRAPH_USER, MEMGRAPH_PASSWORD)
        )
        logger.info(f"Connected to Memgraph at {uri}")
        
        # Initialize Firestore client
        firestore_client = firestore.Client(project=PROJECT_ID)
        logger.info("Connected to Firestore emulator")
        
        # Initialize Pub/Sub publisher
        publisher = pubsub_v1.PublisherClient()
        logger.info("Initialized Pub/Sub publisher")
        
        # Initialize Gemini AI
        if GEMINI_API_KEY:
            genai.configure(api_key=GEMINI_API_KEY)
            logger.info("Configured Gemini AI")
        else:
            logger.warning("GEMINI_API_KEY not provided - AI features will be limited")
        
        return True
        
    except Exception as e:
        logger.error(f"Error initializing connections: {e}")
        return False

def get_graph_insights_data() -> Dict[str, Any]:
    """Retrieve data from graph database for insights generation"""
    try:
        with graph_driver.session() as session:
            # Get recent incidents (last 24 hours)
            recent_incidents_query = """
            MATCH (i:Incident)
            WHERE datetime(i.timestamp) > datetime() - duration('P1D')
            OPTIONAL MATCH (i)-[:OCCURRED_AT]->(l:Location)
            OPTIONAL MATCH (i)-[:HAS_TYPE]->(et:EventType)
            OPTIONAL MATCH (i)-[:HAS_SEVERITY]->(s:Severity)
            RETURN i, l, et, s
            ORDER BY i.timestamp DESC
            LIMIT 50
            """
            
            recent_result = session.run(recent_incidents_query)
            recent_incidents = []
            
            for record in recent_result:
                incident_data = dict(record['i']) if record['i'] else {}
                if record['l']:
                    incident_data['location_details'] = dict(record['l'])
                if record['et']:
                    incident_data['event_type_details'] = dict(record['et'])
                if record['s']:
                    incident_data['severity_details'] = dict(record['s'])
                recent_incidents.append(incident_data)
            
            # Get statistics
            stats_query = """
            MATCH (i:Incident)
            OPTIONAL MATCH (i)-[:HAS_TYPE]->(et:EventType)
            OPTIONAL MATCH (i)-[:HAS_SEVERITY]->(s:Severity)
            OPTIONAL MATCH (i)-[:OCCURRED_AT]->(l:Location)
            RETURN 
                count(i) as total_incidents,
                collect(DISTINCT et.type) as event_types,
                collect(DISTINCT s.level) as severity_levels,
                collect(DISTINCT l.name) as locations
            """
            
            stats_result = session.run(stats_query)
            stats = stats_result.single()
            
            # Get hotspots
            hotspots_query = """
            MATCH (i:Incident)-[:OCCURRED_AT]->(l:Location)
            RETURN l.name as location, count(i) as incident_count
            ORDER BY incident_count DESC
            LIMIT 10
            """
            
            hotspots_result = session.run(hotspots_query)
            hotspots = [{'location': record['location'], 'count': record['incident_count']} 
                       for record in hotspots_result]
            
            # Get trends (compare last 24h vs previous 24h)
            trends_query = """
            MATCH (i:Incident)
            WHERE datetime(i.timestamp) > datetime() - duration('P2D')
            WITH i,
                 CASE 
                   WHEN datetime(i.timestamp) > datetime() - duration('P1D') THEN 'recent'
                   ELSE 'previous'
                 END as period
            OPTIONAL MATCH (i)-[:HAS_TYPE]->(et:EventType)
            RETURN period, et.type as event_type, count(i) as count
            ORDER BY period, count DESC
            """
            
            trends_result = session.run(trends_query)
            trends = {}
            for record in trends_result:
                period = record['period']
                if period not in trends:
                    trends[period] = []
                trends[period].append({
                    'event_type': record['event_type'],
                    'count': record['count']
                })
            
            return {
                'recent_incidents': recent_incidents,
                'statistics': {
                    'total_incidents': stats['total_incidents'],
                    'event_types': [et for et in stats['event_types'] if et],
                    'severity_levels': [sl for sl in stats['severity_levels'] if sl],
                    'locations': [loc for loc in stats['locations'] if loc]
                },
                'hotspots': hotspots,
                'trends': trends,
                'timestamp': datetime.utcnow().isoformat()
            }
            
    except Exception as e:
        logger.error(f"Error retrieving graph insights data: {e}")
        return {
            'recent_incidents': [],
            'statistics': {},
            'hotspots': [],
            'trends': {},
            'timestamp': datetime.utcnow().isoformat()
        }

def generate_insight(insight_type: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """Generate an insight using Gemini AI"""
    try:
        if not GEMINI_API_KEY:
            return {
                'title': 'AI Unavailable',
                'content': 'AI insights are not available - GEMINI_API_KEY not configured',
                'confidence': 0.0
            }
        
        # Prepare context for AI
        context_text = f"""
        {INSIGHT_PROMPTS.get(insight_type, INSIGHT_PROMPTS['news'])}
        
        Current Data Analysis:
        - Total incidents in system: {data.get('statistics', {}).get('total_incidents', 0)}
        - Recent incidents (24h): {len(data.get('recent_incidents', []))}
        - Event types: {', '.join(data.get('statistics', {}).get('event_types', []))}
        - Top incident locations: {', '.join([h['location'] for h in data.get('hotspots', [])[:5]])}
        
        Recent Incident Sample:
        """
        
        # Add sample incidents
        for i, incident in enumerate(data.get('recent_incidents', [])[:3]):
            context_text += f"""
        {i+1}. {incident.get('event_type', 'Unknown')} at {incident.get('location', 'Unknown location')}
           Severity: {incident.get('severity', 'Unknown')}
           Time: {incident.get('timestamp', 'Unknown')}
        """
        
        # Add trends if available
        if data.get('trends'):
            context_text += "\nTrend Analysis:\n"
            recent_trends = data['trends'].get('recent', [])
            if recent_trends:
                context_text += f"Recent top incidents: {', '.join([f'{t['event_type']} ({t['count']})' for t in recent_trends[:3]])}\n"
        
        context_text += f"\nGenerate a {insight_type} insight based on this data."
        
        # Generate response using Gemini
        model = genai.GenerativeModel(GENERATION_MODEL)
        
        generation_config = genai.types.GenerationConfig(
            max_output_tokens=MAX_TOKENS,
            temperature=TEMPERATURE,
        )
        
        response = model.generate_content(
            context_text,
            generation_config=generation_config
        )
        
        # Extract title and content
        content = response.text.strip()
        lines = content.split('\n')
        
        # Try to extract title from first line if it looks like a title
        if len(lines) > 1 and len(lines[0]) < 100 and ':' not in lines[0]:
            title = lines[0].strip()
            content = '\n'.join(lines[1:]).strip()
        else:
            # Generate a title based on insight type
            title_prompts = {
                'alert': '🚨 Critical Alert',
                'prediction': '🔮 Prediction',
                'news': '📰 Good News',
                'funny': '😄 City Quirk'
            }
            title = title_prompts.get(insight_type, '💡 Insight')
        
        # Calculate confidence based on data availability
        confidence = min(0.9, 0.3 + (len(data.get('recent_incidents', [])) * 0.01))
        
        return {
            'title': title,
            'content': content,
            'confidence': confidence
        }
        
    except Exception as e:
        logger.error(f"Error generating insight: {e}")
        return {
            'title': f'Error generating {insight_type} insight',
            'content': f'Unable to generate insight: {str(e)}',
            'confidence': 0.0
        }

def save_insight_to_firestore(insight: Dict[str, Any]) -> str:
    """Save insight to Firestore"""
    try:
        doc_ref = firestore_client.collection('insights').document()
        doc_ref.set(insight)
        logger.info(f"Saved insight {doc_ref.id} to Firestore")
        return doc_ref.id
    except Exception as e:
        logger.error(f"Error saving insight to Firestore: {e}")
        return ""

def publish_insight_update(insight: Dict[str, Any]):
    """Publish insight update to Pub/Sub"""
    try:
        topic_path = publisher.topic_path(PROJECT_ID, "insights-updates")
        
        # Create topic if it doesn't exist
        try:
            publisher.create_topic(request={"name": topic_path})
        except Exception:
            pass  # Topic already exists
        
        message_data = json.dumps(insight).encode('utf-8')
        future = publisher.publish(topic_path, message_data)
        message_id = future.result()
        
        logger.info(f"Published insight update with message ID: {message_id}")
        
    except Exception as e:
        logger.error(f"Error publishing insight update: {e}")

async def generate_insights_loop():
    """Background task to generate insights periodically"""
    global state
    
    logger.info("Starting insights generation loop")
    state.start_time = datetime.utcnow()
    
    while state.is_running:
        try:
            # Get data from graph database
            data = get_graph_insights_data()
            
            # Generate different types of insights randomly
            insight_types = ['alert', 'prediction', 'news', 'funny']
            insight_type = random.choice(insight_types)
            
            logger.info(f"Generating {insight_type} insight...")
            
            # Generate insight
            ai_result = generate_insight(insight_type, data)
            
            # Create insight object
            insight = {
                'id': f"insight_{int(time.time())}_{insight_type}",
                'type': insight_type,
                'title': ai_result['title'],
                'content': ai_result['content'],
                'confidence': ai_result['confidence'],
                'timestamp': datetime.utcnow().isoformat(),
                'data_sources': [
                    {
                        'type': 'graph_database',
                        'incidents_analyzed': len(data.get('recent_incidents', [])),
                        'total_incidents': data.get('statistics', {}).get('total_incidents', 0)
                    }
                ]
            }
            
            # Save to Firestore
            firestore_id = save_insight_to_firestore(insight)
            if firestore_id:
                insight['firestore_id'] = firestore_id
            
            # Publish update
            publish_insight_update(insight)
            
            # Update state
            state.insights_generated += 1
            state.last_generation = datetime.utcnow()
            
            logger.info(f"Generated {insight_type} insight: {ai_result['title']}")
            
            # Wait for next interval
            await asyncio.sleep(INSIGHT_GENERATION_INTERVAL)
            
        except Exception as e:
            logger.error(f"Error in insights generation loop: {e}")
            await asyncio.sleep(60)  # Wait 1 minute before retry
            
    logger.info("Insights generation loop stopped")

@app.on_event("startup")
async def startup_event():
    """Initialize the service"""
    logger.info("Starting City Pulse AI Insights Agent")
    
    # Initialize connections
    if not init_connections():
        logger.error("Failed to initialize connections")
        return
    
    # Start insights generation loop
    state.is_running = True
    asyncio.create_task(generate_insights_loop())
    
    logger.info("AI Insights Agent ready")

@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown"""
    global graph_driver, firestore_client, publisher
    
    state.is_running = False
    
    if graph_driver:
        graph_driver.close()
    
    if publisher:
        publisher.close()
    
    logger.info("AI Insights Agent shutdown complete")

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    try:
        # Check Memgraph connection
        with graph_driver.session() as session:
            session.run("RETURN 1")
        
        # Check Firestore connection
        firestore_client.collection('test').limit(1).get()
        
        # Check AI availability
        ai_status = "available" if GEMINI_API_KEY else "unavailable"
        
        return {
            "status": "healthy",
            "service": "ai-insights-agent",
            "timestamp": datetime.utcnow().isoformat(),
            "connections": {
                "memgraph": "connected",
                "firestore": "connected",
                "pubsub": "connected",
                "gemini_ai": ai_status
            },
            "insights_generated": state.insights_generated,
            "is_generating": state.is_running
        }
    except Exception as e:
        return {
            "status": "unhealthy",
            "service": "ai-insights-agent",
            "timestamp": datetime.utcnow().isoformat(),
            "error": str(e)
        }

@app.get("/stats")
async def get_stats():
    """Get insights generation statistics"""
    uptime = None
    generation_rate = None
    
    if state.start_time:
        uptime = (datetime.utcnow() - state.start_time).total_seconds()
        if uptime > 0:
            generation_rate = state.insights_generated / (uptime / 3600)  # per hour
    
    return {
        'is_running': state.is_running,
        'insights_generated': state.insights_generated,
        'uptime_seconds': uptime,
        'generation_rate_per_hour': generation_rate,
        'last_generation': state.last_generation.isoformat() if state.last_generation else None,
        'next_generation_in': INSIGHT_GENERATION_INTERVAL if state.is_running else None
    }

@app.post("/generate-insight", response_model=InsightResponse)
async def generate_manual_insight(request: InsightRequest):
    """Manually generate an insight"""
    try:
        # Get data from graph database
        data = get_graph_insights_data()
        
        # Generate insight
        ai_result = generate_insight(request.type, data)
        
        # Create insight object
        insight = {
            'id': f"manual_{int(time.time())}_{request.type}",
            'type': request.type,
            'title': ai_result['title'],
            'content': ai_result['content'],
            'confidence': ai_result['confidence'],
            'timestamp': datetime.utcnow().isoformat(),
            'data_sources': [
                {
                    'type': 'graph_database',
                    'incidents_analyzed': len(data.get('recent_incidents', [])),
                    'total_incidents': data.get('statistics', {}).get('total_incidents', 0)
                }
            ]
        }
        
        # Save to Firestore
        firestore_id = save_insight_to_firestore(insight)
        if firestore_id:
            insight['firestore_id'] = firestore_id
        
        # Publish update
        publish_insight_update(insight)
        
        return InsightResponse(**insight)
        
    except Exception as e:
        logger.error(f"Error generating manual insight: {e}")
        raise HTTPException(status_code=500, detail=f"Error generating insight: {e}")

@app.get("/insights")
async def get_recent_insights(limit: int = 10):
    """Get recent insights from Firestore"""
    try:
        insights_ref = firestore_client.collection('insights')
        query = insights_ref.order_by('timestamp', direction=firestore.Query.DESCENDING).limit(limit)
        docs = query.stream()
        
        insights = []
        for doc in docs:
            insight_data = doc.to_dict()
            insight_data['firestore_id'] = doc.id
            insights.append(insight_data)
        
        return {
            'insights': insights,
            'count': len(insights),
            'timestamp': datetime.utcnow().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error getting recent insights: {e}")
        raise HTTPException(status_code=500, detail=f"Error getting insights: {e}")

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8082"))
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=port,
        reload=True,
        log_level="info"
    )
