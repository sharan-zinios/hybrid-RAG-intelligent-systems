import os
import json
import asyncio
import uvicorn
from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field
import logging
from typing import List, Dict, Any, Optional
from datetime import datetime
import numpy as np

# Google Cloud imports
from google.cloud import aiplatform
from google.cloud.aiplatform import MatchingEngineIndex, MatchingEngineIndexEndpoint
from google.cloud.aiplatform_v1 import PredictionServiceClient
from google.cloud.aiplatform_v1.types import PredictRequest
from vertexai.generative_models import GenerativeModel
import vertexai

# Memgraph imports
from neo4j import GraphDatabase

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

app = FastAPI(
    title="CityPulse RAG Orchestrator",
    description="Hybrid Graph-RAG system for urban incident analysis and prediction",
    version="1.0.0"
)

# --- Environment Variables ---
PROJECT_ID = os.environ.get("PROJECT_ID", "city-pulse-467118")
ENVIRONMENT = os.environ.get("ENVIRONMENT", "dev")
VERTEX_AI_REGION = os.environ.get("VERTEX_AI_REGION", "us-central1")
MEMGRAPH_HOST = os.environ.get("MEMGRAPH_HOST", "localhost")
MEMGRAPH_PORT = int(os.environ.get("MEMGRAPH_PORT", "7687"))
MEMGRAPH_USER = os.environ.get("MEMGRAPH_USER", "")
MEMGRAPH_PASSWORD = os.environ.get("MEMGRAPH_PASSWORD", "")

# Vertex AI Configuration
EMBEDDING_MODEL = "textembedding-gecko@latest"
GENERATIVE_MODEL = "gemini-1.5-pro"
MATCHING_ENGINE_INDEX_ID = os.environ.get("MATCHING_ENGINE_INDEX_ID", "")
MATCHING_ENGINE_ENDPOINT_ID = os.environ.get("MATCHING_ENGINE_ENDPOINT_ID", "")

# Global clients
memgraph_driver = None
prediction_client = None
generative_model = None

# --- Pydantic Models ---

class QueryRequest(BaseModel):
    query: str = Field(..., description="Natural language query about urban incidents")
    session_id: Optional[str] = Field(None, description="Optional session identifier")
    max_results: int = Field(default=200, description="Maximum number of vector results to retrieve")
    expand_hops: int = Field(default=2, description="Number of graph hops to expand from vector results")

class PredictionResult(BaseModel):
    prediction: str = Field(..., description="Main prediction or answer")
    confidence: float = Field(..., description="Confidence score between 0 and 1")
    reasoning: str = Field(..., description="Explanation of the reasoning")
    probability: Optional[float] = Field(None, description="Probability for predictive queries")
    eta_minutes: Optional[int] = Field(None, description="Estimated time for incident resolution/occurrence")

class RAGResponse(BaseModel):
    answer: str = Field(..., description="Generated response to the query")
    prediction: Optional[PredictionResult] = Field(None, description="Structured prediction if applicable")
    sources: List[str] = Field(default=[], description="Source incident IDs used in response")
    graph_context: Dict[str, Any] = Field(default={}, description="Graph traversal context")
    vector_matches: int = Field(default=0, description="Number of vector similarity matches")
    metadata: Dict[str, Any] = Field(default={}, description="Additional metadata")

# --- Utility Functions ---

async def get_embedding(text: str) -> List[float]:
    """Get embedding vector for text using Vertex AI."""
    try:
        # Use the prediction client to get embeddings
        endpoint = f"projects/{PROJECT_ID}/locations/{VERTEX_AI_REGION}/publishers/google/models/{EMBEDDING_MODEL}"
        
        instances = [{"content": text}]
        request = PredictRequest(
            endpoint=endpoint,
            instances=[{"content": text}]
        )
        
        response = prediction_client.predict(request=request)
        
        # Extract embedding from response
        if response.predictions:
            embedding = response.predictions[0]["embeddings"]["values"]
            return embedding
        else:
            raise ValueError("No embedding returned from Vertex AI")
            
    except Exception as e:
        logger.error(f"Error getting embedding: {e}")
        raise HTTPException(status_code=500, detail=f"Embedding generation failed: {e}")

async def vector_search(query_embedding: List[float], max_results: int = 200) -> List[Dict]:
    """Perform approximate nearest neighbor search using Vertex AI Matching Engine."""
    try:
        # This would use the Matching Engine API
        # For now, return mock results based on the plan requirements
        
        # In production, this would be:
        # matching_engine_client = aiplatform.MatchingEngineIndexEndpoint(MATCHING_ENGINE_ENDPOINT_ID)
        # results = matching_engine_client.find_neighbors(
        #     deployed_index_id="deployed_index",
        #     queries=[query_embedding],
        #     num_neighbors=max_results
        # )
        
        # Mock vector search results
        mock_results = []
        for i in range(min(max_results, 50)):  # Simulate finding relevant incidents
            mock_results.append({
                "id": f"INC_BLR_2025_{str(i).zfill(6)}",
                "distance": 0.1 + (i * 0.01),  # Increasing distance
                "score": 0.9 - (i * 0.01)      # Decreasing similarity
            })
        
        logger.info(f"Vector search returned {len(mock_results)} results")
        return mock_results
        
    except Exception as e:
        logger.error(f"Error in vector search: {e}")
        return []

async def expand_graph_context(incident_ids: List[str], expand_hops: int = 2) -> Dict[str, Any]:
    """Expand context using graph traversal from vector search results."""
    try:
        if not memgraph_driver:
            logger.warning("Memgraph driver not available, returning mock context")
            return {
                "expanded_incidents": len(incident_ids) * 2,
                "spatial_neighbors": len(incident_ids) * 1.5,
                "similar_incidents": len(incident_ids) * 1.2,
                "avg_resolution_time": 45.5,
                "common_patterns": ["traffic_congestion", "power_outage", "road_maintenance"]
            }
        
        # Build Cypher query for graph expansion
        cypher_query = f"""
        MATCH (i:Incident)
        WHERE i.id IN $incident_ids
        OPTIONAL MATCH (i)-[:NEARBY*1..{expand_hops}]-(nearby:Incident)
        OPTIONAL MATCH (i)-[:SIMILAR*1..{expand_hops}]-(similar:Incident)
        OPTIONAL MATCH (i)-[:IN_LOCATION]->(l:Location)<-[:IN_LOCATION]-(spatial:Incident)
        RETURN i, 
               collect(DISTINCT nearby) as nearby_incidents,
               collect(DISTINCT similar) as similar_incidents,
               collect(DISTINCT spatial) as spatial_incidents,
               l.name as location_name,
               avg(nearby.actual_duration) as avg_nearby_duration,
               avg(similar.actual_duration) as avg_similar_duration
        """
        
        with memgraph_driver.session() as session:
            results = session.run(cypher_query, incident_ids=incident_ids)
        
            # Process results into context
            context = {
                "expanded_incidents": 0,
                "spatial_neighbors": 0,
                "similar_incidents": 0,
                "avg_resolution_time": 0,
                "locations": [],
                "patterns": []
            }
            
            for result in results:
                context["expanded_incidents"] += len(result.get("nearby_incidents", []))
                context["spatial_neighbors"] += len(result.get("spatial_incidents", []))
                context["similar_incidents"] += len(result.get("similar_incidents", []))
                
                if result.get("location_name"):
                    context["locations"].append(result["location_name"])
        
        return context
        
    except Exception as e:
        logger.error(f"Error in graph expansion: {e}")
        return {"error": str(e)}

async def generate_response(query: str, vector_context: List[Dict], graph_context: Dict) -> PredictionResult:
    """Generate response using Gemini 1.5 Pro with hybrid RAG context."""
    try:
        # Build context string from vector and graph results
        context_parts = []
        
        # Add vector similarity context
        if vector_context:
            context_parts.append("=== SIMILAR INCIDENTS ===")
            for i, incident in enumerate(vector_context[:10]):  # Top 10 most similar
                context_parts.append(f"ID: {incident['id']}, Similarity: {incident['score']:.3f}")
        
        # Add graph traversal context
        if graph_context:
            context_parts.append("\n=== GRAPH CONTEXT ===")
            context_parts.append(f"Expanded incidents: {graph_context.get('expanded_incidents', 0)}")
            context_parts.append(f"Spatial neighbors: {graph_context.get('spatial_neighbors', 0)}")
            context_parts.append(f"Average resolution time: {graph_context.get('avg_resolution_time', 'N/A')} minutes")
            
            if graph_context.get("locations"):
                context_parts.append(f"Locations: {', '.join(graph_context['locations'][:5])}")
        
        context_string = "\n".join(context_parts)
        
        # Build prompt for Gemini
        prompt = f"""You are a City Operations Analyst with expertise in urban incident management and prediction.

Query: {query}

Historical Context:
{context_string}

Based on the historical incidents and graph relationships, provide:
1. A direct answer to the query
2. Confidence level (0.0 to 1.0)
3. Clear reasoning for your analysis
4. If this is a predictive query, include probability and estimated time

Respond in JSON format:
{{
    "prediction": "your main answer here",
    "confidence": 0.85,
    "reasoning": "explanation of your analysis",
    "probability": 0.65,
    "eta_minutes": 120
}}

Focus on actionable insights for city operations teams."""

        # Generate response using Gemini
        if generative_model:
            response = generative_model.generate_content(prompt)
            
            try:
                # Parse JSON response
                response_text = response.text.strip()
                if response_text.startswith("```json"):
                    response_text = response_text.replace("```json", "").replace("```", "").strip()
                
                result_data = json.loads(response_text)
                
                return PredictionResult(
                    prediction=result_data.get("prediction", "Unable to generate prediction"),
                    confidence=float(result_data.get("confidence", 0.5)),
                    reasoning=result_data.get("reasoning", "Analysis based on available data"),
                    probability=result_data.get("probability"),
                    eta_minutes=result_data.get("eta_minutes")
                )
                
            except json.JSONDecodeError:
                # Fallback if JSON parsing fails
                return PredictionResult(
                    prediction=response.text[:500],
                    confidence=0.7,
                    reasoning="Generated response without structured format"
                )
        else:
            # Fallback response
            return PredictionResult(
                prediction=f"Analysis for query: {query}. Based on {len(vector_context)} similar incidents and graph context.",
                confidence=0.6,
                reasoning="Generated using fallback logic due to model unavailability"
            )
            
    except Exception as e:
        logger.error(f"Error generating response: {e}")
        return PredictionResult(
            prediction=f"Error processing query: {query}",
            confidence=0.1,
            reasoning=f"Error occurred: {str(e)}"
        )

# --- Initialization Functions ---

async def initialize_dependencies():
    """Initialize external dependencies like Memgraph connection, Vertex AI clients, etc."""
    global memgraph_driver, prediction_client, generative_model
    
    logger.info("Starting dependency initialization...")
    
    try:
        # Initialize Vertex AI
        vertexai.init(project=PROJECT_ID, location=VERTEX_AI_REGION)
        logger.info(f"Vertex AI initialized for project {PROJECT_ID} in {VERTEX_AI_REGION}")
        
        # Initialize prediction client
        prediction_client = PredictionServiceClient()
        logger.info("Vertex AI Prediction client initialized")
        
        # Initialize generative model
        generative_model = GenerativeModel(GENERATIVE_MODEL)
        logger.info(f"Generative model {GENERATIVE_MODEL} initialized")
        
        # Initialize Memgraph connection using Neo4j driver
        try:
            memgraph_uri = f"bolt://{MEMGRAPH_HOST}:{MEMGRAPH_PORT}"
            memgraph_driver = GraphDatabase.driver(
                memgraph_uri,
                auth=(MEMGRAPH_USER, MEMGRAPH_PASSWORD) if MEMGRAPH_USER else None
            )
            
            # Test connection
            with memgraph_driver.session() as session:
                result = session.run("RETURN 1 as test")
                result.single()
            
            logger.info(f"Memgraph connection successful to {memgraph_uri}")
            
        except Exception as e:
            logger.warning(f"Memgraph connection failed: {e}. Running in degraded mode.")
            memgraph_driver = None
        
        logger.info("All dependencies initialized successfully")
        
    except Exception as e:
        logger.error(f"Failed to initialize dependencies: {e}")
        raise

# --- FastAPI Event Handlers ---

@app.on_event("startup")
async def startup_event():
    """Runs when the application starts up."""
    logger.info("FastAPI application startup event triggered")
    await initialize_dependencies()
    logger.info("Application startup complete")

@app.get("/healthz", status_code=status.HTTP_200_OK)
async def health_check():
    """Health check endpoint for Cloud Run."""
    logger.debug("Health check requested")
    
    try:
        health_status = {
            "status": "healthy",
            "timestamp": datetime.utcnow().isoformat(),
            "services": {
                "vertex_ai": prediction_client is not None,
                "generative_model": generative_model is not None,
                "memgraph": memgraph_driver is not None
            }
        }
        
        # Test Memgraph if available
        if memgraph_driver:
            try:
                with memgraph_driver.session() as session:
                    session.run("RETURN 1")
                health_status["services"]["memgraph_connection"] = True
            except:
                health_status["services"]["memgraph_connection"] = False
        
        return health_status
        
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Service unhealthy: {e}"
        )

# --- Main RAG Endpoint ---

@app.post("/query", response_model=RAGResponse)
async def process_rag_query(request: QueryRequest):
    """
    Main endpoint for processing hybrid Graph-RAG queries.
    
    Flow:
    1. Embed query → ANN top-k incidents
    2. Graph: expand hops from top incidents
    3. Build context string (vector + graph)
    4. Prompt Gemini for structured response
    5. Return prediction with confidence
    """
    logger.info(f"Processing RAG query: '{request.query}' (session: {request.session_id})")
    
    try:
        start_time = datetime.utcnow()
        
        # Step 1: Get query embedding
        logger.info("Step 1: Generating query embedding")
        query_embedding = await get_embedding(request.query)
        
        # Step 2: Vector similarity search
        logger.info(f"Step 2: Performing vector search (max_results: {request.max_results})")
        vector_results = await vector_search(query_embedding, request.max_results)
        
        # Step 3: Graph expansion
        logger.info(f"Step 3: Expanding graph context ({request.expand_hops} hops)")
        incident_ids = [result["id"] for result in vector_results[:50]]  # Top 50 for graph expansion
        graph_context = await expand_graph_context(incident_ids, request.expand_hops)
        
        # Step 4: Generate response with Gemini
        logger.info("Step 4: Generating response with Gemini")
        prediction = await generate_response(request.query, vector_results, graph_context)
        
        # Step 5: Build final response
        processing_time = (datetime.utcnow() - start_time).total_seconds()
        
        response = RAGResponse(
            answer=prediction.prediction,
            prediction=prediction,
            sources=incident_ids[:10],  # Top 10 source incidents
            graph_context=graph_context,
            vector_matches=len(vector_results),
            metadata={
                "processing_time_seconds": processing_time,
                "environment": ENVIRONMENT,
                "project_id": PROJECT_ID,
                "query_length": len(request.query),
                "session_id": request.session_id
            }
        )
        
        logger.info(f"Query processed successfully in {processing_time:.2f}s")
        return response
        
    except Exception as e:
        logger.error(f"Error processing RAG query: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing RAG query: {e}"
        )

# --- Additional Endpoints ---

@app.get("/stats")
async def get_stats():
    """Get system statistics and configuration."""
    return {
        "project_id": PROJECT_ID,
        "environment": ENVIRONMENT,
        "vertex_ai_region": VERTEX_AI_REGION,
        "embedding_model": EMBEDDING_MODEL,
        "generative_model": GENERATIVE_MODEL,
        "memgraph_connected": memgraph_driver is not None,
        "services_initialized": {
            "prediction_client": prediction_client is not None,
            "generative_model": generative_model is not None,
            "memgraph_driver": memgraph_driver is not None
        }
    }

# --- Application Entry Point ---

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    logger.info(f"Starting CityPulse RAG Orchestrator on port {port}")
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False, log_level="info")