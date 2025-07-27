"""
City Pulse AI Insights Agent
Generates intelligent insights, predictions, and funny notifications using Gemini AI
"""

import os
import json
import logging
import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
import traceback
import random

import uvicorn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from google.cloud import firestore
from google.cloud import pubsub_v1
from neo4j import GraphDatabase
import vertexai
from vertexai.generative_models import GenerativeModel
import threading
import time

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Environment variables
PROJECT_ID = os.getenv("PROJECT_ID", "city-pulse-467118")
REGION = os.getenv("REGION", "us-central1")
ENVIRONMENT = os.getenv("ENVIRONMENT", "dev")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "YOUR_GEMINI_API_KEY_HERE")
MEMGRAPH_HOST = os.getenv("MEMGRAPH_HOST", "memgraph.memgraph.svc.cluster.local")
MEMGRAPH_PORT = int(os.getenv("MEMGRAPH_PORT", "7687"))
MEMGRAPH_USER = os.getenv("MEMGRAPH_USER", "memgraph")
MEMGRAPH_PASSWORD = os.getenv("MEMGRAPH_PASSWORD", "citypulse123")

# AI Model
CHAT_MODEL = "gemini-1.5-pro"

# Initialize services
app = FastAPI(title="City Pulse AI Insights Agent", version="1.0.0")
vertexai.init(project=PROJECT_ID, location=REGION)
firestore_client = firestore.Client(project=PROJECT_ID)
publisher = pubsub_v1.PublisherClient()

class InsightData(BaseModel):
    type: str  # 'alert', 'prediction', 'news', 'funny'
    title: str
    description: str
    confidence: float
    priority: str  # 'high', 'medium', 'low'
    category: str
    data: Dict[str, Any]
    timestamp: str

class AIInsightsAgent:
    def __init__(self):
        self.driver = None
        self.chat_model = None
        self.insights_collection = None
        self.websocket_topic = None
        self.last_analysis_time = datetime.utcnow()
        self.connect_to_services()
        
    def connect_to_services(self):
        """Connect to all required services"""
        try:
            # Connect to Memgraph
            uri = f"bolt://{MEMGRAPH_HOST}:{MEMGRAPH_PORT}"
            self.driver = GraphDatabase.driver(
                uri, 
                auth=(MEMGRAPH_USER, MEMGRAPH_PASSWORD),
                max_connection_lifetime=3600
            )
            
            # Test connection
            with self.driver.session() as session:
                session.run("RETURN 1 as test")
                logger.info("Successfully connected to Memgraph")
            
            # Initialize Gemini model
            self.chat_model = GenerativeModel(CHAT_MODEL)
            logger.info("Successfully initialized Gemini model")
            
            # Initialize Firestore collection for insights
            self.insights_collection = firestore_client.collection('ai_insights')
            
            # Initialize Pub/Sub topic for WebSocket updates
            self.websocket_topic = publisher.topic_path(PROJECT_ID, f"websocket-updates-{ENVIRONMENT}")
            
        except Exception as e:
            logger.error(f"Failed to connect to services: {e}")
            raise
    
    def get_system_prompt(self, analysis_type: str) -> str:
        """Get system prompt based on analysis type"""
        
        base_prompt = """You are an AI Urban Intelligence Analyst for City Pulse, a real-time urban incident management system. 
        You analyze urban incident data from Bengaluru city and generate intelligent insights.
        
        Your personality: Professional but engaging, data-driven, occasionally witty, and always helpful to city operations teams.
        
        IMPORTANT GUIDELINES:
        1. Always provide actionable insights based on real data patterns
        2. Include confidence scores (0.0-1.0) for predictions
        3. Categorize insights appropriately
        4. Be concise but informative
        5. Use local context (Bengaluru locations, traffic patterns, weather)
        """
        
        if analysis_type == "alert":
            return base_prompt + """
            
            TASK: Generate CRITICAL ALERTS for urgent situations requiring immediate attention.
            Focus on:
            - High-severity incidents clustering in specific areas
            - Unusual patterns that might indicate emergencies
            - Infrastructure failures affecting multiple locations
            - Safety-critical situations
            
            Format: Urgent, actionable alert with clear next steps.
            """
            
        elif analysis_type == "prediction":
            return base_prompt + """
            
            TASK: Generate PREDICTIVE INSIGHTS about likely future incidents.
            Focus on:
            - Traffic congestion predictions based on historical patterns
            - Infrastructure failure predictions
            - Weather-related incident forecasts
            - Event-based incident predictions
            
            Format: Clear prediction with timeframe, probability, and preventive measures.
            """
            
        elif analysis_type == "news":
            return base_prompt + """
            
            TASK: Generate NEWS-STYLE INSIGHTS about interesting urban trends.
            Focus on:
            - Positive trends in incident resolution
            - Interesting patterns in urban data
            - Comparative analysis (this week vs last week)
            - Success stories in city management
            
            Format: Engaging news-style summary with key statistics.
            """
            
        elif analysis_type == "funny":
            return base_prompt + """
            
            TASK: Generate LIGHT-HEARTED, FUNNY observations about urban life.
            Focus on:
            - Amusing patterns in incident data (like "pothole season")
            - Quirky urban phenomena
            - Humorous correlations (but still data-based)
            - Light-hearted city life observations
            
            Format: Witty, fun observation that brings a smile while being informative.
            KEEP IT PROFESSIONAL and FAMILY-FRIENDLY.
            """
        
        return base_prompt
    
    def query_graph_data(self, analysis_type: str) -> Dict[str, Any]:
        """Query graph database for relevant data based on analysis type"""
        try:
            with self.driver.session() as session:
                if analysis_type == "alert":
                    # Look for high-severity incidents and clusters
                    query = """
                    MATCH (i:Incident)
                    WHERE i.severity_level = 'high' 
                      AND i.timestamp > datetime() - duration('PT2H')
                    OPTIONAL MATCH (i)-[:NEARBY]-(nearby:Incident)
                    WHERE nearby.timestamp > datetime() - duration('PT2H')
                    RETURN i.id, i.event_type, i.location_name, i.description, 
                           i.severity_level, i.priority_score, i.timestamp,
                           count(nearby) as nearby_count
                    ORDER BY i.priority_score DESC, nearby_count DESC
                    LIMIT 20
                    """
                    
                elif analysis_type == "prediction":
                    # Look for patterns that might predict future incidents
                    query = """
                    MATCH (i:Incident)-[:IN_LOCATION]->(l:Location)
                    WHERE i.timestamp > datetime() - duration('P7D')
                    WITH l, count(i) as incident_count, 
                         collect(i.event_type) as event_types,
                         avg(i.actual_duration) as avg_duration
                    WHERE incident_count > 3
                    RETURN l.name, l.ward, incident_count, event_types, avg_duration
                    ORDER BY incident_count DESC
                    LIMIT 15
                    """
                    
                elif analysis_type == "news":
                    # Look for interesting trends and statistics
                    query = """
                    MATCH (i:Incident)
                    WHERE i.timestamp > datetime() - duration('P1D')
                    WITH i.event_type, count(i) as daily_count,
                         avg(i.actual_duration) as avg_resolution_time,
                         sum(CASE WHEN i.event_status = 'resolved' THEN 1 ELSE 0 END) as resolved_count
                    RETURN event_type, daily_count, avg_resolution_time, resolved_count,
                           (resolved_count * 100.0 / daily_count) as resolution_rate
                    ORDER BY daily_count DESC
                    LIMIT 10
                    """
                    
                else:  # funny
                    # Look for amusing patterns
                    query = """
                    MATCH (i:Incident)
                    WHERE i.timestamp > datetime() - duration('P3D')
                    WITH i.event_type, i.area_category, count(i) as count,
                         collect(DISTINCT i.location_name)[0..5] as sample_locations
                    WHERE count > 2
                    RETURN event_type, area_category, count, sample_locations
                    ORDER BY count DESC
                    LIMIT 10
                    """
                
                result = session.run(query)
                records = [record.data() for record in result]
                
                # Get additional context
                stats_query = """
                MATCH (i:Incident)
                WHERE i.timestamp > datetime() - duration('P1D')
                RETURN count(i) as total_incidents,
                       sum(CASE WHEN i.severity_level = 'high' THEN 1 ELSE 0 END) as high_severity,
                       sum(CASE WHEN i.event_status = 'resolved' THEN 1 ELSE 0 END) as resolved,
                       count(DISTINCT i.location_name) as affected_locations
                """
                
                stats_result = session.run(stats_query)
                stats = stats_result.single().data()
                
                return {
                    "main_data": records,
                    "stats": stats,
                    "analysis_type": analysis_type,
                    "timestamp": datetime.utcnow().isoformat()
                }
                
        except Exception as e:
            logger.error(f"Error querying graph data: {e}")
            return {"main_data": [], "stats": {}, "analysis_type": analysis_type}
    
    async def generate_insight(self, analysis_type: str) -> Optional[InsightData]:
        """Generate AI insight using Gemini"""
        try:
            # Get relevant data from graph
            graph_data = self.query_graph_data(analysis_type)
            
            if not graph_data["main_data"] and analysis_type != "funny":
                logger.info(f"No data available for {analysis_type} analysis")
                return None
            
            # Prepare context for AI
            context = f"""
            ANALYSIS TYPE: {analysis_type.upper()}
            
            CURRENT DATA:
            {json.dumps(graph_data, indent=2, default=str)}
            
            CITY CONTEXT: Bengaluru, India - Major tech hub with heavy traffic, monsoon seasons, and urban infrastructure challenges.
            
            Based on this data, provide a {analysis_type} insight following the guidelines in your system prompt.
            
            Respond in JSON format:
            {{
                "title": "Brief catchy title (max 60 chars)",
                "description": "Detailed insight (max 200 chars)",
                "confidence": 0.85,
                "priority": "high|medium|low",
                "category": "traffic|infrastructure|safety|weather|general",
                "key_data": {{
                    "relevant_stats": "key numbers or facts",
                    "locations": ["affected areas"],
                    "timeframe": "when this applies"
                }}
            }}
            """
            
            # Get system prompt
            system_prompt = self.get_system_prompt(analysis_type)
            
            # Generate insight using Gemini
            response = self.chat_model.generate_content(
                f"{system_prompt}\n\n{context}",
                generation_config={
                    "temperature": 0.7 if analysis_type == "funny" else 0.3,
                    "top_p": 0.8,
                    "max_output_tokens": 1024,
                }
            )
            
            # Parse response
            try:
                insight_json = json.loads(response.text)
                
                insight = InsightData(
                    type=analysis_type,
                    title=insight_json["title"],
                    description=insight_json["description"],
                    confidence=float(insight_json["confidence"]),
                    priority=insight_json["priority"],
                    category=insight_json["category"],
                    data=insight_json.get("key_data", {}),
                    timestamp=datetime.utcnow().isoformat()
                )
                
                return insight
                
            except json.JSONDecodeError:
                logger.error(f"Failed to parse AI response as JSON: {response.text}")
                return None
                
        except Exception as e:
            logger.error(f"Error generating {analysis_type} insight: {e}")
            logger.error(traceback.format_exc())
            return None
    
    async def store_insight(self, insight: InsightData):
        """Store insight in Firestore"""
        try:
            doc_ref = self.insights_collection.document()
            doc_ref.set(insight.dict())
            logger.info(f"Stored {insight.type} insight: {insight.title}")
        except Exception as e:
            logger.error(f"Error storing insight: {e}")
    
    async def broadcast_insight(self, insight: InsightData):
        """Broadcast insight via Pub/Sub to WebSocket clients"""
        try:
            message_data = {
                "type": "ai_insight",
                "data": insight.dict(),
                "timestamp": datetime.utcnow().isoformat()
            }
            
            message_json = json.dumps(message_data)
            future = publisher.publish(self.websocket_topic, message_json.encode('utf-8'))
            future.result()  # Wait for publish to complete
            
            logger.info(f"Broadcasted {insight.type} insight: {insight.title}")
            
        except Exception as e:
            logger.error(f"Error broadcasting insight: {e}")
    
    async def run_analysis_cycle(self):
        """Run a complete analysis cycle generating different types of insights"""
        try:
            logger.info("Starting AI analysis cycle...")
            
            # Generate different types of insights based on time and randomness
            current_hour = datetime.utcnow().hour
            
            # Always try to generate alerts for critical situations
            alert_insight = await self.generate_insight("alert")
            if alert_insight:
                await self.store_insight(alert_insight)
                await self.broadcast_insight(alert_insight)
            
            # Generate predictions during business hours
            if 8 <= current_hour <= 20:
                prediction_insight = await self.generate_insight("prediction")
                if prediction_insight:
                    await self.store_insight(prediction_insight)
                    await self.broadcast_insight(prediction_insight)
            
            # Generate news insights periodically
            if random.random() < 0.7:  # 70% chance
                news_insight = await self.generate_insight("news")
                if news_insight:
                    await self.store_insight(news_insight)
                    await self.broadcast_insight(news_insight)
            
            # Generate funny insights occasionally
            if random.random() < 0.3:  # 30% chance
                funny_insight = await self.generate_insight("funny")
                if funny_insight:
                    await self.store_insight(funny_insight)
                    await self.broadcast_insight(funny_insight)
            
            self.last_analysis_time = datetime.utcnow()
            logger.info("Completed AI analysis cycle")
            
        except Exception as e:
            logger.error(f"Error in analysis cycle: {e}")
            logger.error(traceback.format_exc())

# Global agent instance
agent = AIInsightsAgent()

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    try:
        # Test Memgraph connection
        with agent.driver.session() as session:
            session.run("RETURN 1")
        
        return {
            "status": "healthy",
            "timestamp": datetime.utcnow().isoformat(),
            "memgraph": "connected",
            "gemini": "initialized",
            "last_analysis": agent.last_analysis_time.isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Service unhealthy: {e}")

@app.post("/generate-insight/{insight_type}")
async def generate_insight_endpoint(insight_type: str):
    """Manually trigger insight generation"""
    if insight_type not in ["alert", "prediction", "news", "funny"]:
        raise HTTPException(status_code=400, detail="Invalid insight type")
    
    try:
        insight = await agent.generate_insight(insight_type)
        if insight:
            await agent.store_insight(insight)
            await agent.broadcast_insight(insight)
            return {"message": f"Generated {insight_type} insight", "insight": insight.dict()}
        else:
            return {"message": f"No {insight_type} insight generated - insufficient data"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating insight: {e}")

@app.get("/insights")
async def get_recent_insights(limit: int = 20):
    """Get recent insights from Firestore"""
    try:
        docs = agent.insights_collection.order_by("timestamp", direction=firestore.Query.DESCENDING).limit(limit).stream()
        insights = [doc.to_dict() for doc in docs]
        return {"insights": insights}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error fetching insights: {e}")

def start_background_analysis():
    """Start background analysis loop"""
    async def analysis_loop():
        while True:
            try:
                await agent.run_analysis_cycle()
                # Wait 5 minutes between analysis cycles
                await asyncio.sleep(300)
            except Exception as e:
                logger.error(f"Error in background analysis: {e}")
                await asyncio.sleep(60)  # Wait 1 minute on error
    
    # Run in background thread
    def run_async_loop():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(analysis_loop())
    
    thread = threading.Thread(target=run_async_loop, daemon=True)
    thread.start()
    logger.info("Started background AI analysis loop")

@app.on_event("startup")
async def startup_event():
    """Start background analysis on startup"""
    start_background_analysis()

@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown"""
    if agent.driver:
        agent.driver.close()

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8080")),
        log_level="info"
    )
