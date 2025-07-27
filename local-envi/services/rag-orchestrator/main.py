import asyncio
import json
import logging
import os
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import redis
import uvicorn
from neo4j import GraphDatabase
import google.generativeai as genai

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="City Pulse RAG Orchestrator", version="1.0.0")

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

# Database configuration
MEMGRAPH_HOST = os.getenv("MEMGRAPH_HOST", "memgraph")
MEMGRAPH_PORT = int(os.getenv("MEMGRAPH_PORT", "7687"))
MEMGRAPH_USER = os.getenv("MEMGRAPH_USER", "admin")
MEMGRAPH_PASSWORD = os.getenv("MEMGRAPH_PASSWORD", "admin")

REDIS_HOST = os.getenv("REDIS_HOST", "redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))

# AI Configuration
GENERATION_MODEL = os.getenv("GENERATION_MODEL", "gemini-1.5-pro")
MAX_TOKENS = int(os.getenv("MAX_TOKENS", "8192"))
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.7"))

# Global connections
graph_driver = None
redis_client = None

class QueryRequest(BaseModel):
    query: str
    context: Optional[Dict[str, Any]] = None
    max_results: Optional[int] = 10
    include_similar: Optional[bool] = True

class QueryResponse(BaseModel):
    query: str
    answer: str
    confidence: float
    sources: List[Dict[str, Any]]
    graph_data: Dict[str, Any]
    processing_time: float
    timestamp: str

def init_connections():
    """Initialize database connections"""
    global graph_driver, redis_client
    
    try:
        # Initialize Memgraph connection
        uri = f"bolt://{MEMGRAPH_HOST}:{MEMGRAPH_PORT}"
        graph_driver = GraphDatabase.driver(
            uri, 
            auth=(MEMGRAPH_USER, MEMGRAPH_PASSWORD)
        )
        logger.info(f"Connected to Memgraph at {uri}")
        
        # Initialize Redis connection
        redis_client = redis.Redis(
            host=REDIS_HOST,
            port=REDIS_PORT,
            decode_responses=True
        )
        redis_client.ping()
        logger.info(f"Connected to Redis at {REDIS_HOST}:{REDIS_PORT}")
        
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

def get_graph_context(query: str, max_results: int = 10) -> Dict[str, Any]:
    """Retrieve relevant graph data based on query"""
    try:
        with graph_driver.session() as session:
            # Extract keywords from query for better matching
            query_lower = query.lower()
            
            # Define search patterns based on common query types
            search_queries = []
            
            # Location-based queries
            if any(word in query_lower for word in ['where', 'location', 'area', 'place', 'near']):
                search_queries.append("""
                    MATCH (i:Incident)-[:OCCURRED_AT]->(l:Location)
                    WHERE toLower(l.name) CONTAINS $keyword OR toLower(i.location) CONTAINS $keyword
                    RETURN i, l
                    ORDER BY i.timestamp DESC
                    LIMIT $limit
                """)
            
            # Event type queries
            if any(word in query_lower for word in ['traffic', 'accident', 'emergency', 'incident', 'type']):
                search_queries.append("""
                    MATCH (i:Incident)-[:HAS_TYPE]->(et:EventType)
                    WHERE toLower(et.type) CONTAINS $keyword OR toLower(i.event_type) CONTAINS $keyword
                    RETURN i, et
                    ORDER BY i.timestamp DESC
                    LIMIT $limit
                """)
            
            # Severity-based queries
            if any(word in query_lower for word in ['severe', 'critical', 'high', 'urgent', 'emergency']):
                search_queries.append("""
                    MATCH (i:Incident)-[:HAS_SEVERITY]->(s:Severity)
                    WHERE toLower(s.level) CONTAINS $keyword OR toLower(i.severity) CONTAINS $keyword
                    RETURN i, s
                    ORDER BY i.timestamp DESC
                    LIMIT $limit
                """)
            
            # Time-based queries
            if any(word in query_lower for word in ['recent', 'today', 'yesterday', 'latest', 'current']):
                search_queries.append("""
                    MATCH (i:Incident)
                    WHERE datetime(i.timestamp) > datetime() - duration('P1D')
                    RETURN i
                    ORDER BY i.timestamp DESC
                    LIMIT $limit
                """)
            
            # Default comprehensive search
            if not search_queries:
                search_queries.append("""
                    MATCH (i:Incident)
                    OPTIONAL MATCH (i)-[:OCCURRED_AT]->(l:Location)
                    OPTIONAL MATCH (i)-[:HAS_TYPE]->(et:EventType)
                    OPTIONAL MATCH (i)-[:HAS_SEVERITY]->(s:Severity)
                    RETURN i, l, et, s
                    ORDER BY i.timestamp DESC
                    LIMIT $limit
                """)
            
            # Execute queries and collect results
            all_results = []
            keywords = [word for word in query_lower.split() if len(word) > 2]
            
            for search_query in search_queries:
                for keyword in keywords:
                    try:
                        result = session.run(search_query, {
                            'keyword': keyword,
                            'limit': max_results
                        })
                        
                        for record in result:
                            incident_data = {}
                            if 'i' in record and record['i']:
                                incident = record['i']
                                incident_data = dict(incident)
                                
                                # Add related entities
                                if 'l' in record and record['l']:
                                    incident_data['location_details'] = dict(record['l'])
                                if 'et' in record and record['et']:
                                    incident_data['event_type_details'] = dict(record['et'])
                                if 's' in record and record['s']:
                                    incident_data['severity_details'] = dict(record['s'])
                                
                                all_results.append(incident_data)
                                
                    except Exception as e:
                        logger.warning(f"Error executing search query: {e}")
                        continue
            
            # Remove duplicates based on incident_id
            unique_results = {}
            for result in all_results:
                incident_id = result.get('incident_id')
                if incident_id and incident_id not in unique_results:
                    unique_results[incident_id] = result
            
            # Get summary statistics
            stats_query = """
                MATCH (i:Incident)
                OPTIONAL MATCH (i)-[:HAS_TYPE]->(et:EventType)
                OPTIONAL MATCH (i)-[:HAS_SEVERITY]->(s:Severity)
                RETURN 
                    count(i) as total_incidents,
                    collect(DISTINCT et.type) as event_types,
                    collect(DISTINCT s.level) as severity_levels,
                    min(i.timestamp) as earliest_incident,
                    max(i.timestamp) as latest_incident
            """
            
            stats_result = session.run(stats_query)
            stats = stats_result.single()
            
            return {
                'incidents': list(unique_results.values())[:max_results],
                'total_found': len(unique_results),
                'statistics': {
                    'total_incidents': stats['total_incidents'],
                    'event_types': [et for et in stats['event_types'] if et],
                    'severity_levels': [sl for sl in stats['severity_levels'] if sl],
                    'earliest_incident': stats['earliest_incident'],
                    'latest_incident': stats['latest_incident']
                }
            }
            
    except Exception as e:
        logger.error(f"Error retrieving graph context: {e}")
        return {'incidents': [], 'total_found': 0, 'statistics': {}}

def generate_ai_response(query: str, graph_context: Dict[str, Any]) -> Dict[str, Any]:
    """Generate AI response using Gemini with graph context"""
    try:
        if not GEMINI_API_KEY:
            return {
                'answer': 'AI features are not available - GEMINI_API_KEY not configured',
                'confidence': 0.0
            }
        
        # Prepare context for AI
        context_text = f"""
        You are an AI assistant for the City Pulse urban incident management system. 
        You have access to real-time urban incident data from Bengaluru city.
        
        Query: {query}
        
        Available Data:
        - Total incidents in database: {graph_context.get('statistics', {}).get('total_incidents', 0)}
        - Event types available: {', '.join(graph_context.get('statistics', {}).get('event_types', []))}
        - Severity levels: {', '.join(graph_context.get('statistics', {}).get('severity_levels', []))}
        
        Recent Incidents:
        """
        
        # Add incident details
        for i, incident in enumerate(graph_context.get('incidents', [])[:5]):
            context_text += f"""
        {i+1}. Incident ID: {incident.get('incident_id', 'N/A')}
           Type: {incident.get('event_type', 'N/A')}
           Location: {incident.get('location', 'N/A')}
           Severity: {incident.get('severity', 'N/A')}
           Description: {incident.get('description', 'N/A')[:100]}...
           Timestamp: {incident.get('timestamp', 'N/A')}
        """
        
        context_text += """
        
        Please provide a helpful, accurate response based on this data. 
        If the query asks for specific information not available in the data, 
        clearly state what information is missing.
        Include relevant statistics and insights when appropriate.
        """
        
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
        
        # Calculate confidence based on data availability
        confidence = 0.9 if graph_context.get('total_found', 0) > 0 else 0.3
        
        return {
            'answer': response.text,
            'confidence': confidence
        }
        
    except Exception as e:
        logger.error(f"Error generating AI response: {e}")
        return {
            'answer': f'Error generating response: {str(e)}',
            'confidence': 0.0
        }

@app.on_event("startup")
async def startup_event():
    """Initialize the service"""
    logger.info("Starting City Pulse RAG Orchestrator")
    
    # Initialize connections
    if not init_connections():
        logger.error("Failed to initialize connections")
        return
    
    logger.info("RAG Orchestrator ready")

@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown"""
    global graph_driver, redis_client
    
    if graph_driver:
        graph_driver.close()
    
    if redis_client:
        redis_client.close()
    
    logger.info("RAG Orchestrator shutdown complete")

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    try:
        # Check Memgraph connection
        with graph_driver.session() as session:
            session.run("RETURN 1")
        
        # Check Redis connection
        redis_client.ping()
        
        # Check AI availability
        ai_status = "available" if GEMINI_API_KEY else "unavailable"
        
        return {
            "status": "healthy",
            "service": "rag-orchestrator",
            "timestamp": datetime.utcnow().isoformat(),
            "connections": {
                "memgraph": "connected",
                "redis": "connected",
                "gemini_ai": ai_status
            }
        }
    except Exception as e:
        return {
            "status": "unhealthy",
            "service": "rag-orchestrator",
            "timestamp": datetime.utcnow().isoformat(),
            "error": str(e)
        }

@app.post("/query", response_model=QueryResponse)
async def process_query(request: QueryRequest):
    """Process a query using RAG (Retrieval-Augmented Generation)"""
    start_time = time.time()
    
    try:
        # Check cache first
        cache_key = f"query:{hash(request.query)}"
        cached_result = redis_client.get(cache_key)
        
        if cached_result:
            logger.info(f"Returning cached result for query: {request.query}")
            cached_data = json.loads(cached_result)
            cached_data['processing_time'] = time.time() - start_time
            return QueryResponse(**cached_data)
        
        # Retrieve relevant graph data
        logger.info(f"Processing query: {request.query}")
        graph_context = get_graph_context(request.query, request.max_results)
        
        # Generate AI response
        ai_response = generate_ai_response(request.query, graph_context)
        
        # Prepare sources
        sources = []
        for incident in graph_context.get('incidents', []):
            sources.append({
                'incident_id': incident.get('incident_id'),
                'type': 'incident',
                'relevance': 0.8,  # Could be calculated based on similarity
                'data': incident
            })
        
        # Prepare response
        response_data = {
            'query': request.query,
            'answer': ai_response['answer'],
            'confidence': ai_response['confidence'],
            'sources': sources,
            'graph_data': graph_context,
            'processing_time': time.time() - start_time,
            'timestamp': datetime.utcnow().isoformat()
        }
        
        # Cache the result (expire in 5 minutes)
        redis_client.setex(cache_key, 300, json.dumps(response_data))
        
        return QueryResponse(**response_data)
        
    except Exception as e:
        logger.error(f"Error processing query: {e}")
        raise HTTPException(status_code=500, detail=f"Error processing query: {e}")

@app.get("/insights/summary")
async def get_insights_summary():
    """Get summary insights from the graph data"""
    try:
        with graph_driver.session() as session:
            # Get overall statistics
            stats_query = """
            MATCH (i:Incident)
            OPTIONAL MATCH (i)-[:HAS_TYPE]->(et:EventType)
            OPTIONAL MATCH (i)-[:HAS_SEVERITY]->(s:Severity)
            OPTIONAL MATCH (i)-[:OCCURRED_AT]->(l:Location)
            RETURN 
                count(i) as total_incidents,
                count(DISTINCT et.type) as unique_event_types,
                count(DISTINCT s.level) as unique_severity_levels,
                count(DISTINCT l.name) as unique_locations,
                collect(DISTINCT et.type) as event_types,
                collect(DISTINCT s.level) as severity_levels
            """
            
            stats_result = session.run(stats_query)
            stats = stats_result.single()
            
            # Get recent trends
            trends_query = """
            MATCH (i:Incident)
            WHERE datetime(i.timestamp) > datetime() - duration('P7D')
            OPTIONAL MATCH (i)-[:HAS_TYPE]->(et:EventType)
            RETURN et.type as event_type, count(i) as count
            ORDER BY count DESC
            LIMIT 10
            """
            
            trends_result = session.run(trends_query)
            trends = [{'event_type': record['event_type'], 'count': record['count']} 
                     for record in trends_result]
            
            # Get hotspots
            hotspots_query = """
            MATCH (i:Incident)-[:OCCURRED_AT]->(l:Location)
            RETURN l.name as location, count(i) as incident_count,
                   avg(l.latitude) as avg_lat, avg(l.longitude) as avg_lng
            ORDER BY incident_count DESC
            LIMIT 10
            """
            
            hotspots_result = session.run(hotspots_query)
            hotspots = []
            for record in hotspots_result:
                hotspots.append({
                    'location': record['location'],
                    'incident_count': record['incident_count'],
                    'coordinates': {
                        'latitude': record['avg_lat'],
                        'longitude': record['avg_lng']
                    }
                })
            
            return {
                'summary': {
                    'total_incidents': stats['total_incidents'],
                    'unique_event_types': stats['unique_event_types'],
                    'unique_severity_levels': stats['unique_severity_levels'],
                    'unique_locations': stats['unique_locations'],
                    'event_types': [et for et in stats['event_types'] if et],
                    'severity_levels': [sl for sl in stats['severity_levels'] if sl]
                },
                'recent_trends': trends,
                'hotspots': hotspots,
                'timestamp': datetime.utcnow().isoformat()
            }
            
    except Exception as e:
        logger.error(f"Error getting insights summary: {e}")
        raise HTTPException(status_code=500, detail=f"Error getting insights: {e}")

@app.get("/graph/query")
async def execute_graph_query(
    cypher: str = Query(..., description="Cypher query to execute"),
    limit: int = Query(100, description="Maximum number of results")
):
    """Execute a custom Cypher query on the graph database"""
    try:
        # Security: Only allow read queries
        cypher_lower = cypher.lower().strip()
        if any(keyword in cypher_lower for keyword in ['create', 'delete', 'set', 'remove', 'merge']):
            raise HTTPException(status_code=400, detail="Only read queries are allowed")
        
        # Add limit if not present
        if 'limit' not in cypher_lower:
            cypher += f" LIMIT {limit}"
        
        with graph_driver.session() as session:
            result = session.run(cypher)
            
            records = []
            for record in result:
                record_dict = {}
                for key in record.keys():
                    value = record[key]
                    # Convert Neo4j objects to dictionaries
                    if hasattr(value, '_properties'):
                        record_dict[key] = dict(value)
                    else:
                        record_dict[key] = value
                records.append(record_dict)
            
            return {
                'query': cypher,
                'results': records,
                'count': len(records),
                'timestamp': datetime.utcnow().isoformat()
            }
            
    except Exception as e:
        logger.error(f"Error executing graph query: {e}")
        raise HTTPException(status_code=500, detail=f"Error executing query: {e}")

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8081"))
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=port,
        reload=True,
        log_level="info"
    )
