import asyncio
import json
import logging
import os
import time
from datetime import datetime
from typing import Dict, List, Optional, Any

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from google.cloud import pubsub_v1
from pydantic import BaseModel
import redis
import uvicorn
from neo4j import GraphDatabase
import concurrent.futures

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="City Pulse Graph ETL", version="1.0.0")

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
INCIDENTS_TOPIC = os.getenv("INCIDENTS_TOPIC", "city-incidents")
INCIDENTS_EMBED_TOPIC = os.getenv("INCIDENTS_EMBED_TOPIC", "incidents-embed")

# Database configuration
MEMGRAPH_HOST = os.getenv("MEMGRAPH_HOST", "memgraph")
MEMGRAPH_PORT = int(os.getenv("MEMGRAPH_PORT", "7687"))
MEMGRAPH_USER = os.getenv("MEMGRAPH_USER", "admin")
MEMGRAPH_PASSWORD = os.getenv("MEMGRAPH_PASSWORD", "admin")

REDIS_HOST = os.getenv("REDIS_HOST", "redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))

# Global state
class ETLState:
    def __init__(self):
        self.is_running = False
        self.processed_count = 0
        self.error_count = 0
        self.start_time: Optional[datetime] = None
        
state = ETLState()

# Database connections
graph_driver = None
redis_client = None
subscriber = None

class ProcessingStats(BaseModel):
    is_running: bool
    processed_count: int
    error_count: int
    uptime_seconds: Optional[float] = None
    processing_rate: Optional[float] = None

def init_connections():
    """Initialize database connections"""
    global graph_driver, redis_client, subscriber
    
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
        
        # Initialize Pub/Sub subscriber
        subscriber = pubsub_v1.SubscriberClient()
        logger.info("Initialized Pub/Sub subscriber")
        
        return True
        
    except Exception as e:
        logger.error(f"Error initializing connections: {e}")
        return False

def create_graph_schema():
    """Create graph schema and indexes"""
    try:
        with graph_driver.session() as session:
            # Create indexes for better performance
            queries = [
                "CREATE INDEX ON :Incident(incident_id);",
                "CREATE INDEX ON :Location(name);",
                "CREATE INDEX ON :EventType(type);",
                "CREATE INDEX ON :Severity(level);",
                "CREATE INDEX ON :Incident(timestamp);",
                "CREATE INDEX ON :Incident(latitude, longitude);"
            ]
            
            for query in queries:
                try:
                    session.run(query)
                    logger.info(f"Executed: {query}")
                except Exception as e:
                    logger.info(f"Index may already exist: {query} - {e}")
                    
        logger.info("Graph schema initialized")
        
    except Exception as e:
        logger.error(f"Error creating graph schema: {e}")

def process_incident_to_graph(incident: Dict[str, Any]):
    """Process incident and create graph nodes and relationships"""
    try:
        with graph_driver.session() as session:
            # Create incident node
            incident_query = """
            MERGE (i:Incident {incident_id: $incident_id})
            SET i.timestamp = $timestamp,
                i.event_type = $event_type,
                i.severity = $severity,
                i.description = $description,
                i.location = $location,
                i.latitude = $latitude,
                i.longitude = $longitude,
                i.status = $status,
                i.priority = $priority,
                i.category = $category,
                i.subcategory = $subcategory,
                i.source = $source,
                i.reporter = $reporter,
                i.processed_at = $processed_at
            """
            
            # Create location node and relationship
            location_query = """
            MERGE (l:Location {name: $location})
            SET l.latitude = $latitude,
                l.longitude = $longitude
            WITH l
            MATCH (i:Incident {incident_id: $incident_id})
            MERGE (i)-[:OCCURRED_AT]->(l)
            """
            
            # Create event type node and relationship
            event_type_query = """
            MERGE (et:EventType {type: $event_type})
            WITH et
            MATCH (i:Incident {incident_id: $incident_id})
            MERGE (i)-[:HAS_TYPE]->(et)
            """
            
            # Create severity node and relationship
            severity_query = """
            MERGE (s:Severity {level: $severity})
            WITH s
            MATCH (i:Incident {incident_id: $incident_id})
            MERGE (i)-[:HAS_SEVERITY]->(s)
            """
            
            # Execute queries
            session.run(incident_query, {
                'incident_id': incident.get('incident_id', f"inc_{int(time.time())}"),
                'timestamp': incident.get('timestamp', datetime.utcnow().isoformat()),
                'event_type': incident.get('event_type', 'unknown'),
                'severity': incident.get('severity', 'medium'),
                'description': incident.get('description', ''),
                'location': incident.get('location', 'unknown'),
                'latitude': float(incident.get('latitude', 0.0)),
                'longitude': float(incident.get('longitude', 0.0)),
                'status': incident.get('status', 'open'),
                'priority': incident.get('priority', 'medium'),
                'category': incident.get('category', 'general'),
                'subcategory': incident.get('subcategory', ''),
                'source': incident.get('source', 'system'),
                'reporter': incident.get('reporter', 'anonymous'),
                'processed_at': datetime.utcnow().isoformat()
            })
            
            session.run(location_query, {
                'incident_id': incident.get('incident_id', f"inc_{int(time.time())}"),
                'location': incident.get('location', 'unknown'),
                'latitude': float(incident.get('latitude', 0.0)),
                'longitude': float(incident.get('longitude', 0.0))
            })
            
            session.run(event_type_query, {
                'incident_id': incident.get('incident_id', f"inc_{int(time.time())}"),
                'event_type': incident.get('event_type', 'unknown')
            })
            
            session.run(severity_query, {
                'incident_id': incident.get('incident_id', f"inc_{int(time.time())}"),
                'severity': incident.get('severity', 'medium')
            })
            
            # Create temporal relationships (incidents happening close in time)
            temporal_query = """
            MATCH (i1:Incident {incident_id: $incident_id})
            MATCH (i2:Incident)
            WHERE i2.incident_id <> $incident_id
            AND abs(duration.between(datetime(i1.timestamp), datetime(i2.timestamp)).seconds) < 3600
            AND distance(point({latitude: i1.latitude, longitude: i1.longitude}), 
                        point({latitude: i2.latitude, longitude: i2.longitude})) < 1000
            MERGE (i1)-[:TEMPORAL_NEARBY]->(i2)
            """
            
            session.run(temporal_query, {
                'incident_id': incident.get('incident_id', f"inc_{int(time.time())}")
            })
            
        logger.info(f"Processed incident {incident.get('incident_id')} to graph")
        
        # Cache in Redis for quick access
        cache_key = f"incident:{incident.get('incident_id')}"
        redis_client.setex(cache_key, 3600, json.dumps(incident))
        
        return True
        
    except Exception as e:
        logger.error(f"Error processing incident to graph: {e}")
        return False

def message_callback(message):
    """Callback function for processing Pub/Sub messages"""
    try:
        # Parse message
        incident_data = json.loads(message.data.decode('utf-8'))
        logger.info(f"Received incident: {incident_data.get('incident_id', 'unknown')}")
        
        # Process to graph
        success = process_incident_to_graph(incident_data)
        
        if success:
            state.processed_count += 1
            message.ack()
            logger.info(f"Successfully processed incident {incident_data.get('incident_id')}")
        else:
            state.error_count += 1
            message.nack()
            logger.error(f"Failed to process incident {incident_data.get('incident_id')}")
            
    except Exception as e:
        logger.error(f"Error in message callback: {e}")
        state.error_count += 1
        message.nack()

async def start_subscription():
    """Start Pub/Sub subscription"""
    global state
    
    try:
        subscription_path = subscriber.subscription_path(PROJECT_ID, f"{INCIDENTS_TOPIC}-graph-etl")
        topic_path = subscriber.topic_path(PROJECT_ID, INCIDENTS_TOPIC)
        
        # Create subscription if it doesn't exist
        try:
            subscriber.create_subscription(
                request={"name": subscription_path, "topic": topic_path}
            )
            logger.info(f"Created subscription: {subscription_path}")
        except Exception as e:
            logger.info(f"Subscription {subscription_path} already exists or error creating: {e}")
        
        # Configure flow control
        flow_control = pubsub_v1.types.FlowControl(max_messages=100)
        
        logger.info("Starting Pub/Sub subscription...")
        state.is_running = True
        state.start_time = datetime.utcnow()
        
        # Start pulling messages
        streaming_pull_future = subscriber.subscribe(
            subscription_path, 
            callback=message_callback,
            flow_control=flow_control
        )
        
        logger.info(f"Listening for messages on {subscription_path}")
        
        # Keep the subscription running
        with subscriber:
            try:
                streaming_pull_future.result()
            except KeyboardInterrupt:
                streaming_pull_future.cancel()
                logger.info("Subscription cancelled")
                
    except Exception as e:
        logger.error(f"Error in subscription: {e}")
        state.is_running = False

@app.on_event("startup")
async def startup_event():
    """Initialize the service"""
    logger.info("Starting City Pulse Graph ETL Service")
    
    # Initialize connections
    if not init_connections():
        logger.error("Failed to initialize connections")
        return
    
    # Create graph schema
    create_graph_schema()
    
    # Start subscription in background
    asyncio.create_task(start_subscription())
    
    logger.info("Graph ETL Service ready")

@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown"""
    global graph_driver, redis_client, subscriber
    
    state.is_running = False
    
    if graph_driver:
        graph_driver.close()
    
    if redis_client:
        redis_client.close()
    
    if subscriber:
        subscriber.close()
    
    logger.info("Graph ETL Service shutdown complete")

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    try:
        # Check Memgraph connection
        with graph_driver.session() as session:
            session.run("RETURN 1")
        
        # Check Redis connection
        redis_client.ping()
        
        return {
            "status": "healthy",
            "service": "graph-etl",
            "timestamp": datetime.utcnow().isoformat(),
            "connections": {
                "memgraph": "connected",
                "redis": "connected",
                "pubsub": "connected" if subscriber else "disconnected"
            }
        }
    except Exception as e:
        return {
            "status": "unhealthy",
            "service": "graph-etl",
            "timestamp": datetime.utcnow().isoformat(),
            "error": str(e)
        }

@app.get("/stats", response_model=ProcessingStats)
async def get_stats():
    """Get processing statistics"""
    uptime = None
    rate = None
    
    if state.start_time:
        uptime = (datetime.utcnow() - state.start_time).total_seconds()
        if uptime > 0:
            rate = state.processed_count / uptime
    
    return ProcessingStats(
        is_running=state.is_running,
        processed_count=state.processed_count,
        error_count=state.error_count,
        uptime_seconds=uptime,
        processing_rate=rate
    )

@app.get("/graph/stats")
async def get_graph_stats():
    """Get graph database statistics"""
    try:
        with graph_driver.session() as session:
            # Count nodes by type
            node_counts = {}
            node_types = ["Incident", "Location", "EventType", "Severity"]
            
            for node_type in node_types:
                result = session.run(f"MATCH (n:{node_type}) RETURN count(n) as count")
                node_counts[node_type] = result.single()["count"]
            
            # Count relationships
            rel_result = session.run("MATCH ()-[r]->() RETURN count(r) as count")
            relationship_count = rel_result.single()["count"]
            
            # Get recent incidents
            recent_result = session.run("""
                MATCH (i:Incident) 
                RETURN i.incident_id, i.timestamp, i.event_type, i.location
                ORDER BY i.processed_at DESC 
                LIMIT 5
            """)
            
            recent_incidents = []
            for record in recent_result:
                recent_incidents.append({
                    "incident_id": record["i.incident_id"],
                    "timestamp": record["i.timestamp"],
                    "event_type": record["i.event_type"],
                    "location": record["i.location"]
                })
            
            return {
                "node_counts": node_counts,
                "relationship_count": relationship_count,
                "total_nodes": sum(node_counts.values()),
                "recent_incidents": recent_incidents,
                "timestamp": datetime.utcnow().isoformat()
            }
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting graph stats: {e}")

@app.post("/process/manual")
async def manual_process(incident: Dict[str, Any]):
    """Manually process an incident"""
    try:
        success = process_incident_to_graph(incident)
        if success:
            state.processed_count += 1
            return {"status": "processed", "incident_id": incident.get("incident_id")}
        else:
            state.error_count += 1
            raise HTTPException(status_code=500, detail="Failed to process incident")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing incident: {e}")

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8083"))
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=port,
        reload=True,
        log_level="info"
    )
