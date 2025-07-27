"""
City Pulse RAG Orchestrator Service
Handles hybrid Graph-RAG queries using Vertex AI and Memgraph
"""

import os
import json
import logging
import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
import traceback

import uvicorn
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel
import numpy as np
from google.cloud import aiplatform
from neo4j import GraphDatabase
import vertexai
from vertexai.language_models import TextEmbeddingModel, ChatModel
from vertexai.generative_models import GenerativeModel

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

# AI Models
EMBEDDING_MODEL = "textembedding-gecko@latest"
CHAT_MODEL = "gemini-1.5-pro"

# Initialize FastAPI
app = FastAPI(title="City Pulse RAG Orchestrator", version="1.0.0")

# Initialize Vertex AI
vertexai.init(project=PROJECT_ID, location=REGION)

class QueryRequest(BaseModel):
    query: str
    max_incidents: Optional[int] = 200
    expand_hops: Optional[int] = 2
    similarity_threshold: Optional[float] = 0.7
    spatial_radius_m: Optional[int] = 1000

class PredictionResponse(BaseModel):
    prediction: str
    confidence: float
    reasoning: str
    context_incidents: List[Dict[str, Any]]
    graph_insights: Dict[str, Any]
    response_time_ms: int

class RAGOrchestrator:
    def __init__(self):
        self.driver = None
        self.embedding_model = None
        self.chat_model = None
        self.embedding_cache = {}
        self.connect_to_services()
    
    def connect_to_services(self):
        """Connect to Memgraph and initialize AI models"""
        try:
            # Connect to Memgraph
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
                session.run("RETURN 1 as test")
                logger.info("Successfully connected to Memgraph")
            
            # Initialize AI models
            self.embedding_model = TextEmbeddingModel.from_pretrained(EMBEDDING_MODEL)
            self.chat_model = GenerativeModel(CHAT_MODEL)
            logger.info("Successfully initialized AI models")
                
        except Exception as e:
            logger.error(f"Failed to connect to services: {e}")
            raise
    
    async def get_query_embedding(self, query: str) -> List[float]:
        """Get embedding for the query"""
        try:
            if query in self.embedding_cache:
                return self.embedding_cache[query]
            
            embeddings = self.embedding_model.get_embeddings([query])
            
            if embeddings and len(embeddings) > 0:
                embedding_vector = embeddings[0].values
                self.embedding_cache[query] = embedding_vector
                return embedding_vector
            else:
                logger.warning(f"No embedding returned for query: {query}")
                return [0.0] * 768
                
        except Exception as e:
            logger.error(f"Error getting query embedding: {e}")
            return [0.0] * 768
    
    def find_similar_incidents(self, session, query_embedding: List[float], 
                             max_incidents: int, similarity_threshold: float) -> List[Dict[str, Any]]:
        """Find incidents with similar embeddings using vector similarity"""
        try:
            # Get all incidents with embeddings
            cypher_query = """
            MATCH (i:Incident)
            WHERE i.embedding IS NOT NULL
            RETURN i.id, i.description, i.event_type, i.severity_level, 
                   i.location_name, i.area_category, i.coordinates, 
                   i.timestamp, i.priority_score, i.embedding,
                   i.event_status, i.assigned_department, i.weather_condition,
                   i.traffic_density, i.actual_duration, i.estimated_duration
            LIMIT 2000
            """
            
            result = session.run(cypher_query)
            similar_incidents = []
            
            for record in result:
                incident_embedding = record["i.embedding"]
                if incident_embedding and len(incident_embedding) == len(query_embedding):
                    try:
                        # Calculate cosine similarity
                        dot_product = np.dot(query_embedding, incident_embedding)
                        norm_query = np.linalg.norm(query_embedding)
                        norm_incident = np.linalg.norm(incident_embedding)
                        
                        if norm_query > 0 and norm_incident > 0:
                            similarity = dot_product / (norm_query * norm_incident)
                            
                            if similarity >= similarity_threshold:
                                incident_data = {
                                    "id": record["i.id"],
                                    "description": record["i.description"],
                                    "event_type": record["i.event_type"],
                                    "severity_level": record["i.severity_level"],
                                    "location_name": record["i.location_name"],
                                    "area_category": record["i.area_category"],
                                    "coordinates": record["i.coordinates"],
                                    "timestamp": record["i.timestamp"].isoformat() if record["i.timestamp"] else None,
                                    "priority_score": record["i.priority_score"],
                                    "event_status": record["i.event_status"],
                                    "assigned_department": record["i.assigned_department"],
                                    "weather_condition": record["i.weather_condition"],
                                    "traffic_density": record["i.traffic_density"],
                                    "actual_duration": record["i.actual_duration"],
                                    "estimated_duration": record["i.estimated_duration"],
                                    "similarity_score": float(similarity)
                                }
                                similar_incidents.append(incident_data)
                                
                    except Exception as e:
                        logger.warning(f"Error calculating similarity for incident {record['i.id']}: {e}")
                        continue
            
            # Sort by similarity score and return top incidents
            similar_incidents.sort(key=lambda x: x["similarity_score"], reverse=True)
            return similar_incidents[:max_incidents]
            
        except Exception as e:
            logger.error(f"Error finding similar incidents: {e}")
            return []
    
    def expand_graph_context(self, session, incident_ids: List[str], 
                           expand_hops: int, spatial_radius_m: int) -> Dict[str, Any]:
        """Expand context by traversing graph relationships"""
        try:
            if not incident_ids:
                return {}
            
            # Build Cypher query for graph expansion
            incident_ids_str = "', '".join(incident_ids)
            
            cypher_query = f"""
            MATCH (seed:Incident)
            WHERE seed.id IN ['{incident_ids_str}']
            
            // Find similar incidents
            OPTIONAL MATCH (seed)-[sim:SIMILAR]-(similar:Incident)
            WHERE sim.score >= 0.8
            
            // Find nearby incidents
            OPTIONAL MATCH (seed)-[nearby:NEARBY]-(spatial:Incident)
            WHERE nearby.distance_m <= {spatial_radius_m}
            
            // Find incidents in same location
            OPTIONAL MATCH (seed)-[:IN_LOCATION]->(loc:Location)<-[:IN_LOCATION]-(same_loc:Incident)
            
            // Find incidents with same keywords
            OPTIONAL MATCH (seed)-[:HAS_KEYWORD]->(kw:Keyword)<-[:HAS_KEYWORD]-(same_kw:Incident)
            
            // Collect all related incidents
            WITH seed, 
                 collect(DISTINCT similar) as similar_incidents,
                 collect(DISTINCT spatial) as nearby_incidents,
                 collect(DISTINCT same_loc) as location_incidents,
                 collect(DISTINCT same_kw) as keyword_incidents
            
            // Get location and keyword statistics
            OPTIONAL MATCH (seed)-[:IN_LOCATION]->(location:Location)
            OPTIONAL MATCH (seed)-[:HAS_KEYWORD]->(keyword:Keyword)
            
            RETURN seed.id as seed_id,
                   seed.event_type as event_type,
                   seed.area_category as area_category,
                   location.name as location_name,
                   collect(DISTINCT keyword.word) as keywords,
                   similar_incidents,
                   nearby_incidents,
                   location_incidents,
                   keyword_incidents
            """
            
            result = session.run(cypher_query)
            
            graph_context = {
                "seed_incidents": [],
                "similar_incidents": [],
                "nearby_incidents": [],
                "location_incidents": [],
                "keyword_incidents": [],
                "location_stats": {},
                "keyword_stats": {},
                "pattern_insights": []
            }
            
            for record in result:
                seed_data = {
                    "id": record["seed_id"],
                    "event_type": record["event_type"],
                    "area_category": record["area_category"],
                    "location_name": record["location_name"],
                    "keywords": record["keywords"] or []
                }
                graph_context["seed_incidents"].append(seed_data)
                
                # Process related incidents
                for similar in record["similar_incidents"] or []:
                    if similar:
                        graph_context["similar_incidents"].append({
                            "id": similar["id"],
                            "event_type": similar["event_type"],
                            "severity_level": similar["severity_level"],
                            "timestamp": similar["timestamp"].isoformat() if similar["timestamp"] else None
                        })
                
                for nearby in record["nearby_incidents"] or []:
                    if nearby:
                        graph_context["nearby_incidents"].append({
                            "id": nearby["id"],
                            "event_type": nearby["event_type"],
                            "location_name": nearby["location_name"],
                            "coordinates": nearby["coordinates"]
                        })
            
            # Calculate pattern insights
            graph_context["pattern_insights"] = self.calculate_pattern_insights(session, incident_ids)
            
            return graph_context
            
        except Exception as e:
            logger.error(f"Error expanding graph context: {e}")
            return {}
    
    def calculate_pattern_insights(self, session, incident_ids: List[str]) -> List[Dict[str, Any]]:
        """Calculate pattern insights from the graph"""
        try:
            insights = []
            
            if not incident_ids:
                return insights
            
            incident_ids_str = "', '".join(incident_ids)
            
            # Pattern 1: Resolution time patterns
            resolution_query = f"""
            MATCH (i:Incident)
            WHERE i.id IN ['{incident_ids_str}']
            AND i.actual_duration IS NOT NULL
            WITH i.event_type as event_type, 
                 avg(i.actual_duration) as avg_duration,
                 count(i) as incident_count
            WHERE incident_count >= 2
            RETURN event_type, avg_duration, incident_count
            ORDER BY avg_duration DESC
            """
            
            result = session.run(resolution_query)
            for record in result:
                insights.append({
                    "type": "resolution_pattern",
                    "event_type": record["event_type"],
                    "avg_duration_minutes": round(record["avg_duration"], 1),
                    "incident_count": record["incident_count"]
                })
            
            # Pattern 2: Spatial clustering
            spatial_query = f"""
            MATCH (i:Incident)
            WHERE i.id IN ['{incident_ids_str}']
            WITH i.area_category as area, count(i) as incident_count
            WHERE incident_count >= 2
            RETURN area, incident_count
            ORDER BY incident_count DESC
            """
            
            result = session.run(spatial_query)
            for record in result:
                insights.append({
                    "type": "spatial_pattern",
                    "area_category": record["area"],
                    "incident_count": record["incident_count"]
                })
            
            # Pattern 3: Temporal patterns
            temporal_query = f"""
            MATCH (i:Incident)
            WHERE i.id IN ['{incident_ids_str}']
            WITH i.peak_hours as is_peak, count(i) as incident_count
            RETURN is_peak, incident_count
            """
            
            result = session.run(temporal_query)
            for record in result:
                insights.append({
                    "type": "temporal_pattern",
                    "peak_hours": record["is_peak"],
                    "incident_count": record["incident_count"]
                })
            
            return insights
            
        except Exception as e:
            logger.error(f"Error calculating pattern insights: {e}")
            return []
    
    def build_context_string(self, similar_incidents: List[Dict[str, Any]], 
                           graph_context: Dict[str, Any]) -> str:
        """Build context string for AI model"""
        try:
            context_parts = []
            
            # Add similar incidents
            if similar_incidents:
                context_parts.append("=== SIMILAR INCIDENTS ===")
                for incident in similar_incidents[:10]:  # Limit to top 10
                    context_parts.append(
                        f"ID: {incident['id']}\n"
                        f"Type: {incident['event_type']}\n"
                        f"Severity: {incident['severity_level']}\n"
                        f"Location: {incident['location_name']}\n"
                        f"Description: {incident['description'][:200]}...\n"
                        f"Status: {incident['event_status']}\n"
                        f"Duration: {incident['actual_duration'] or incident['estimated_duration']} minutes\n"
                        f"Similarity: {incident['similarity_score']:.3f}\n"
                    )
            
            # Add graph insights
            if graph_context.get("pattern_insights"):
                context_parts.append("\n=== PATTERN INSIGHTS ===")
                for insight in graph_context["pattern_insights"]:
                    if insight["type"] == "resolution_pattern":
                        context_parts.append(
                            f"Resolution Pattern: {insight['event_type']} incidents "
                            f"average {insight['avg_duration_minutes']} minutes to resolve "
                            f"(based on {insight['incident_count']} incidents)"
                        )
                    elif insight["type"] == "spatial_pattern":
                        context_parts.append(
                            f"Spatial Pattern: {insight['incident_count']} incidents "
                            f"in {insight['area_category']} areas"
                        )
                    elif insight["type"] == "temporal_pattern":
                        peak_str = "peak hours" if insight["peak_hours"] else "off-peak hours"
                        context_parts.append(
                            f"Temporal Pattern: {insight['incident_count']} incidents "
                            f"during {peak_str}"
                        )
            
            return "\n".join(context_parts)
            
        except Exception as e:
            logger.error(f"Error building context string: {e}")
            return "Error building context"
    
    async def generate_prediction(self, query: str, context: str) -> Tuple[str, float, str]:
        """Generate AI prediction using Gemini"""
        try:
            prompt = f"""
You are a City Operations Analyst for Bengaluru city with expertise in urban incident management and predictive analytics.

QUERY: {query}

HISTORICAL CONTEXT:
{context}

Based on the historical incidents and patterns above, provide:
1. A specific prediction answering the query
2. A confidence score (0.0 to 1.0)
3. Clear reasoning explaining your prediction

Format your response as JSON:
{{
    "prediction": "Your specific prediction here",
    "confidence": 0.85,
    "reasoning": "Detailed explanation of your reasoning based on the data"
}}

Guidelines:
- Be specific and actionable in your predictions
- Base confidence on the quality and quantity of historical data
- Mention specific patterns, locations, or timeframes when relevant
- If insufficient data, state this clearly and lower confidence
- Focus on practical insights for city operations
"""

            response = self.chat_model.generate_content(prompt)
            
            if response and response.text:
                try:
                    # Try to parse JSON response
                    response_text = response.text.strip()
                    if response_text.startswith("```json"):
                        response_text = response_text.split("```json")[1].split("```")[0]
                    elif response_text.startswith("```"):
                        response_text = response_text.split("```")[1].split("```")[0]
                    
                    result = json.loads(response_text)
                    
                    return (
                        result.get("prediction", "Unable to generate prediction"),
                        float(result.get("confidence", 0.5)),
                        result.get("reasoning", "No reasoning provided")
                    )
                    
                except json.JSONDecodeError:
                    # Fallback: parse text response
                    return (
                        response.text[:500],
                        0.6,
                        "Generated from text response (JSON parsing failed)"
                    )
            else:
                return (
                    "Unable to generate prediction",
                    0.0,
                    "No response from AI model"
                )
                
        except Exception as e:
            logger.error(f"Error generating prediction: {e}")
            return (
                f"Error generating prediction: {str(e)}",
                0.0,
                "AI model error"
            )

# Global orchestrator instance
orchestrator = RAGOrchestrator()

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    try:
        # Test Memgraph connection
        with orchestrator.driver.session() as session:
            session.run("RETURN 1")
        
        return {
            "status": "healthy",
            "timestamp": datetime.utcnow().isoformat(),
            "memgraph": "connected",
            "ai_models": "initialized"
        }
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Service unhealthy: {e}")

@app.post("/query", response_model=PredictionResponse)
async def process_query(request: QueryRequest):
    """Process RAG query and return prediction"""
    start_time = datetime.utcnow()
    
    try:
        logger.info(f"Processing query: {request.query}")
        
        # Step 1: Get query embedding
        query_embedding = await orchestrator.get_query_embedding(request.query)
        
        # Step 2: Find similar incidents using vector similarity
        with orchestrator.driver.session() as session:
            similar_incidents = orchestrator.find_similar_incidents(
                session, 
                query_embedding, 
                request.max_incidents,
                request.similarity_threshold
            )
            
            # Step 3: Expand graph context
            incident_ids = [inc["id"] for inc in similar_incidents[:50]]  # Limit for graph expansion
            graph_context = orchestrator.expand_graph_context(
                session, 
                incident_ids, 
                request.expand_hops,
                request.spatial_radius_m
            )
        
        # Step 4: Build context string
        context_string = orchestrator.build_context_string(similar_incidents, graph_context)
        
        # Step 5: Generate AI prediction
        prediction, confidence, reasoning = await orchestrator.generate_prediction(
            request.query, 
            context_string
        )
        
        # Calculate response time
        end_time = datetime.utcnow()
        response_time_ms = int((end_time - start_time).total_seconds() * 1000)
        
        return PredictionResponse(
            prediction=prediction,
            confidence=confidence,
            reasoning=reasoning,
            context_incidents=similar_incidents[:20],  # Return top 20 for response
            graph_insights=graph_context,
            response_time_ms=response_time_ms
        )
        
    except Exception as e:
        logger.error(f"Error processing query: {e}")
        logger.error(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Error processing query: {e}")

@app.get("/stats")
async def get_stats():
    """Get service statistics"""
    try:
        with orchestrator.driver.session() as session:
            # Get basic counts
            incident_count = session.run("MATCH (i:Incident) RETURN count(i) as count").single()["count"]
            
            # Get recent activity
            recent_query = """
            MATCH (i:Incident)
            WHERE i.timestamp > datetime() - duration('P1D')
            RETURN count(i) as recent_count
            """
            recent_count = session.run(recent_query).single()["recent_count"]
            
            return {
                "total_incidents": incident_count,
                "recent_incidents_24h": recent_count,
                "embedding_cache_size": len(orchestrator.embedding_cache),
                "timestamp": datetime.utcnow().isoformat()
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error getting stats: {e}")

@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown"""
    if orchestrator.driver:
        orchestrator.driver.close()

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8080")),
        log_level="info"
    )
