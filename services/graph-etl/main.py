"""
City Pulse Graph ETL Service
Processes incidents from Pub/Sub, creates embeddings, and builds graph relationships in Memgraph
"""

import os
import json
import logging
import asyncio
from datetime import datetime
from typing import Dict, List, Optional, Any
import traceback

import uvicorn
from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel
import numpy as np
from google.cloud import pubsub_v1
from google.cloud import aiplatform
from google.cloud import firestore
import neo4j
from neo4j import GraphDatabase
import geopy.distance
from sklearn.metrics.pairwise import cosine_similarity

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Environment variables
PROJECT_ID = os.getenv("PROJECT_ID", "city-pulse-467118")
REGION = os.getenv("REGION", "us-central1")
ENVIRONMENT = os.getenv("ENVIRONMENT", "dev")
MEMGRAPH_HOST = os.getenv("MEMGRAPH_HOST", "memgraph.memgraph.svc.cluster.local")
MEMGRAPH_PORT = int(os.getenv("MEMGRAPH_PORT", "7687"))
MEMGRAPH_USER = os.getenv("MEMGRAPH_USER", "memgraph")
MEMGRAPH_PASSWORD = os.getenv("MEMGRAPH_PASSWORD", "citypulse123")

# Pub/Sub configuration
SUBSCRIPTION_NAME = f"incidents-embed-sub-{ENVIRONMENT}"
EMBEDDING_MODEL = "textembedding-gecko@latest"

# Initialize clients
app = FastAPI(title="City Pulse Graph ETL", version="1.0.0")
subscriber = pubsub_v1.SubscriberClient()
firestore_client = firestore.Client(project=PROJECT_ID)

# Initialize Vertex AI
aiplatform.init(project=PROJECT_ID, location=REGION)

class IncidentData(BaseModel):
    id: str
    event_type: str
    sub_category: Optional[str]
    description: str
    keywords: List[str]
    language: str
    coordinates: List[float]
    location_name: str
    area_category: str
    ward_number: int
    pincode: str
    timestamp: str
    estimated_duration: int
    actual_duration: Optional[int]
    peak_hours: bool
    severity_level: str
    priority_score: float
    impact_radius: int
    source: str
    verified: float
    reporter_id: str
    verification_count: int
    media_type: str
    media_url: Optional[str]
    event_status: str
    assigned_department: str
    resolution_notes: Optional[str]
    weather_condition: str
    traffic_density: str

class GraphETLProcessor:
    def __init__(self):
        self.driver = None
        self.embedding_cache = {}
        self.connect_to_memgraph()
    
    def connect_to_memgraph(self):
        """Connect to Memgraph database"""
        try:
            uri = f"bolt://{MEMGRAPH_HOST}:{MEMGRAPH_PORT}"
            self.driver = GraphDatabase.driver(
                uri, 
                auth=(MEMGRAPH_USER, MEMGRAPH_PASSWORD),
                max_connection_lifetime=3600,
                max_connection_pool_size=50,
                connection_acquisition_timeout=60
            )
            
            # Test connection
            with self.driver.session() as session:
                result = session.run("RETURN 1 as test")
                logger.info("Successfully connected to Memgraph")
                
        except Exception as e:
            logger.error(f"Failed to connect to Memgraph: {e}")
            raise
    
    async def get_embedding(self, text: str) -> List[float]:
        """Get text embedding from Vertex AI"""
        try:
            # Check cache first
            if text in self.embedding_cache:
                return self.embedding_cache[text]
            
            from vertexai.language_models import TextEmbeddingModel
            
            model = TextEmbeddingModel.from_pretrained(EMBEDDING_MODEL)
            embeddings = model.get_embeddings([text])
            
            if embeddings and len(embeddings) > 0:
                embedding_vector = embeddings[0].values
                self.embedding_cache[text] = embedding_vector
                return embedding_vector
            else:
                logger.warning(f"No embedding returned for text: {text[:100]}...")
                return [0.0] * 768  # Return zero vector as fallback
                
        except Exception as e:
            logger.error(f"Error getting embedding: {e}")
            return [0.0] * 768  # Return zero vector as fallback
    
    def create_incident_node(self, session, incident: IncidentData, embedding: List[float]):
        """Create incident node in graph"""
        query = """
        MERGE (i:Incident {id: $id})
        SET i.event_type = $event_type,
            i.sub_category = $sub_category,
            i.description = $description,
            i.keywords = $keywords,
            i.language = $language,
            i.coordinates = $coordinates,
            i.location_name = $location_name,
            i.area_category = $area_category,
            i.ward_number = $ward_number,
            i.pincode = $pincode,
            i.timestamp = datetime($timestamp),
            i.estimated_duration = $estimated_duration,
            i.actual_duration = $actual_duration,
            i.peak_hours = $peak_hours,
            i.severity_level = $severity_level,
            i.priority_score = $priority_score,
            i.impact_radius = $impact_radius,
            i.source = $source,
            i.verified = $verified,
            i.reporter_id = $reporter_id,
            i.verification_count = $verification_count,
            i.media_type = $media_type,
            i.media_url = $media_url,
            i.event_status = $event_status,
            i.assigned_department = $assigned_department,
            i.resolution_notes = $resolution_notes,
            i.weather_condition = $weather_condition,
            i.traffic_density = $traffic_density,
            i.embedding = $embedding,
            i.updated_at = datetime()
        RETURN i
        """
        
        result = session.run(query, {
            "id": incident.id,
            "event_type": incident.event_type,
            "sub_category": incident.sub_category,
            "description": incident.description,
            "keywords": incident.keywords,
            "language": incident.language,
            "coordinates": incident.coordinates,
            "location_name": incident.location_name,
            "area_category": incident.area_category,
            "ward_number": incident.ward_number,
            "pincode": incident.pincode,
            "timestamp": incident.timestamp,
            "estimated_duration": incident.estimated_duration,
            "actual_duration": incident.actual_duration,
            "peak_hours": incident.peak_hours,
            "severity_level": incident.severity_level,
            "priority_score": incident.priority_score,
            "impact_radius": incident.impact_radius,
            "source": incident.source,
            "verified": incident.verified,
            "reporter_id": incident.reporter_id,
            "verification_count": incident.verification_count,
            "media_type": incident.media_type,
            "media_url": incident.media_url,
            "event_status": incident.event_status,
            "assigned_department": incident.assigned_department,
            "resolution_notes": incident.resolution_notes,
            "weather_condition": incident.weather_condition,
            "traffic_density": incident.traffic_density,
            "embedding": embedding
        })
        
        return result.single()
    
    def create_location_node(self, session, incident: IncidentData):
        """Create location node and relationship"""
        query = """
        MERGE (l:Location {name: $location_name, pincode: $pincode})
        SET l.ward_number = $ward_number,
            l.coordinates = $coordinates,
            l.area_category = $area_category
        WITH l
        MATCH (i:Incident {id: $incident_id})
        MERGE (i)-[:IN_LOCATION]->(l)
        RETURN l
        """
        
        result = session.run(query, {
            "location_name": incident.location_name,
            "pincode": incident.pincode,
            "ward_number": incident.ward_number,
            "coordinates": incident.coordinates,
            "area_category": incident.area_category,
            "incident_id": incident.id
        })
        
        return result.single()
    
    def create_keyword_relationships(self, session, incident: IncidentData):
        """Create keyword nodes and relationships"""
        for keyword in incident.keywords:
            query = """
            MERGE (k:Keyword {word: $keyword})
            WITH k
            MATCH (i:Incident {id: $incident_id})
            MERGE (i)-[:HAS_KEYWORD]->(k)
            """
            
            session.run(query, {
                "keyword": keyword.lower(),
                "incident_id": incident.id
            })
    
    def create_similarity_relationships(self, session, incident: IncidentData, embedding: List[float]):
        """Create similarity relationships with existing incidents"""
        # Find incidents with similar embeddings (cosine similarity >= 0.8)
        query = """
        MATCH (other:Incident)
        WHERE other.id <> $incident_id 
        AND other.embedding IS NOT NULL
        RETURN other.id, other.embedding, other.event_type, other.area_category
        LIMIT 1000
        """
        
        result = session.run(query, {"incident_id": incident.id})
        
        for record in result:
            other_embedding = record["other.embedding"]
            if other_embedding and len(other_embedding) == len(embedding):
                try:
                    similarity = cosine_similarity([embedding], [other_embedding])[0][0]
                    
                    if similarity >= 0.8:
                        # Create similarity relationship
                        sim_query = """
                        MATCH (i1:Incident {id: $id1})
                        MATCH (i2:Incident {id: $id2})
                        MERGE (i1)-[r:SIMILAR]-(i2)
                        SET r.score = $similarity,
                            r.created_at = datetime()
                        """
                        
                        session.run(sim_query, {
                            "id1": incident.id,
                            "id2": record["other.id"],
                            "similarity": float(similarity)
                        })
                        
                except Exception as e:
                    logger.warning(f"Error calculating similarity: {e}")
                    continue
    
    def create_spatial_relationships(self, session, incident: IncidentData):
        """Create spatial relationships with nearby incidents"""
        query = """
        MATCH (other:Incident)
        WHERE other.id <> $incident_id 
        AND other.coordinates IS NOT NULL
        RETURN other.id, other.coordinates
        """
        
        result = session.run(query, {"incident_id": incident.id})
        incident_coords = tuple(incident.coordinates)
        
        for record in result:
            other_coords = tuple(record["other.coordinates"])
            
            try:
                distance_m = geopy.distance.geodesic(incident_coords, other_coords).meters
                
                if distance_m <= 500:  # Within 500 meters
                    spatial_query = """
                    MATCH (i1:Incident {id: $id1})
                    MATCH (i2:Incident {id: $id2})
                    MERGE (i1)-[r:NEARBY]-(i2)
                    SET r.distance_m = $distance,
                        r.created_at = datetime()
                    """
                    
                    session.run(spatial_query, {
                        "id1": incident.id,
                        "id2": record["other.id"],
                        "distance": float(distance_m)
                    })
                    
            except Exception as e:
                logger.warning(f"Error calculating distance: {e}")
                continue
    
    async def process_incident(self, incident_data: Dict[str, Any]):
        """Process a single incident and update graph"""
        try:
            # Validate and parse incident data
            incident = IncidentData(**incident_data)
            logger.info(f"Processing incident: {incident.id}")
            
            # Get embedding for description + keywords + location
            text_for_embedding = f"{incident.description} {' '.join(incident.keywords)} {incident.location_name}"
            embedding = await self.get_embedding(text_for_embedding)
            
            # Process in graph database
            with self.driver.session() as session:
                with session.begin_transaction() as tx:
                    # Create incident node
                    self.create_incident_node(tx, incident, embedding)
                    
                    # Create location node and relationship
                    self.create_location_node(tx, incident)
                    
                    # Create keyword relationships
                    self.create_keyword_relationships(tx, incident)
                    
                    # Create similarity relationships
                    self.create_similarity_relationships(tx, incident, embedding)
                    
                    # Create spatial relationships
                    self.create_spatial_relationships(tx, incident)
                    
                    tx.commit()
            
            logger.info(f"Successfully processed incident: {incident.id}")
            return True
            
        except Exception as e:
            logger.error(f"Error processing incident: {e}")
            logger.error(traceback.format_exc())
            return False

# Global processor instance
processor = GraphETLProcessor()

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    try:
        # Test Memgraph connection
        with processor.driver.session() as session:
            session.run("RETURN 1")
        
        return {
            "status": "healthy",
            "timestamp": datetime.utcnow().isoformat(),
            "memgraph": "connected"
        }
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Service unhealthy: {e}")

@app.post("/process-incident")
async def process_incident_endpoint(incident: IncidentData, background_tasks: BackgroundTasks):
    """Process incident endpoint for direct API calls"""
    background_tasks.add_task(processor.process_incident, incident.dict())
    return {"message": "Incident processing started", "incident_id": incident.id}

@app.get("/stats")
async def get_stats():
    """Get graph statistics"""
    try:
        with processor.driver.session() as session:
            # Get node counts
            incident_count = session.run("MATCH (i:Incident) RETURN count(i) as count").single()["count"]
            location_count = session.run("MATCH (l:Location) RETURN count(l) as count").single()["count"]
            keyword_count = session.run("MATCH (k:Keyword) RETURN count(k) as count").single()["count"]
            
            # Get relationship counts
            similar_count = session.run("MATCH ()-[r:SIMILAR]-() RETURN count(r) as count").single()["count"]
            nearby_count = session.run("MATCH ()-[r:NEARBY]-() RETURN count(r) as count").single()["count"]
            
            return {
                "nodes": {
                    "incidents": incident_count,
                    "locations": location_count,
                    "keywords": keyword_count
                },
                "relationships": {
                    "similar": similar_count,
                    "nearby": nearby_count
                },
                "timestamp": datetime.utcnow().isoformat()
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting stats: {e}")

def callback(message):
    """Pub/Sub message callback"""
    try:
        data = json.loads(message.data.decode('utf-8'))
        
        # Process incident asynchronously
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        success = loop.run_until_complete(processor.process_incident(data))
        loop.close()
        
        if success:
            message.ack()
            logger.info(f"Successfully processed and acked message")
        else:
            message.nack()
            logger.error(f"Failed to process message, nacked")
            
    except Exception as e:
        logger.error(f"Error in callback: {e}")
        message.nack()

@app.on_event("startup")
async def startup_event():
    """Start Pub/Sub subscriber on startup"""
    subscription_path = subscriber.subscription_path(PROJECT_ID, SUBSCRIPTION_NAME)
    
    # Configure flow control
    flow_control = pubsub_v1.types.FlowControl(max_messages=100)
    
    logger.info(f"Starting subscriber for: {subscription_path}")
    
    # Start subscriber in background thread
    import threading
    def start_subscriber():
        try:
            streaming_pull_future = subscriber.subscribe(
                subscription_path, 
                callback=callback,
                flow_control=flow_control
            )
            logger.info("Subscriber started successfully")
            
            try:
                streaming_pull_future.result()
            except KeyboardInterrupt:
                streaming_pull_future.cancel()
                logger.info("Subscriber cancelled")
                
        except Exception as e:
            logger.error(f"Error starting subscriber: {e}")
    
    subscriber_thread = threading.Thread(target=start_subscriber, daemon=True)
    subscriber_thread.start()

@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown"""
    if processor.driver:
        processor.driver.close()
    subscriber.close()

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8080")),
        log_level="info"
    )
