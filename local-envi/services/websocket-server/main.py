import asyncio
import json
import logging
import os
import time
from datetime import datetime
from typing import Dict, List, Set, Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from google.cloud import pubsub_v1, firestore
from pydantic import BaseModel
import uvicorn

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="City Pulse WebSocket Server", version="1.0.0")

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

# Topics to subscribe to
INCIDENTS_TOPIC = os.getenv("INCIDENTS_TOPIC", "city-incidents")
INSIGHTS_TOPIC = os.getenv("INSIGHTS_TOPIC", "insights-updates")

# Global state
class WebSocketManager:
    def __init__(self):
        self.active_connections: Set[WebSocket] = set()
        self.connection_count = 0
        self.messages_sent = 0
        self.start_time = datetime.utcnow()
        
    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.add(websocket)
        self.connection_count += 1
        logger.info(f"WebSocket connected. Total connections: {len(self.active_connections)}")
        
        # Send welcome message
        await self.send_personal_message({
            "type": "connection",
            "message": "Connected to City Pulse real-time updates",
            "timestamp": datetime.utcnow().isoformat(),
            "connection_id": id(websocket)
        }, websocket)
        
    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)
        logger.info(f"WebSocket disconnected. Total connections: {len(self.active_connections)}")
        
    async def send_personal_message(self, message: Dict[str, Any], websocket: WebSocket):
        try:
            await websocket.send_text(json.dumps(message))
            self.messages_sent += 1
        except Exception as e:
            logger.error(f"Error sending personal message: {e}")
            await self.disconnect_websocket(websocket)
            
    async def broadcast(self, message: Dict[str, Any]):
        if not self.active_connections:
            return
            
        logger.info(f"Broadcasting message to {len(self.active_connections)} connections")
        
        # Create a copy of connections to avoid modification during iteration
        connections_copy = self.active_connections.copy()
        
        for connection in connections_copy:
            try:
                await connection.send_text(json.dumps(message))
                self.messages_sent += 1
            except Exception as e:
                logger.error(f"Error broadcasting to connection: {e}")
                await self.disconnect_websocket(connection)
                
    async def disconnect_websocket(self, websocket: WebSocket):
        try:
            await websocket.close()
        except:
            pass
        self.disconnect(websocket)

manager = WebSocketManager()

# Global connections
subscriber = None
firestore_client = None

class ConnectionStats(BaseModel):
    active_connections: int
    total_connections: int
    messages_sent: int
    uptime_seconds: float

def init_connections():
    """Initialize external connections"""
    global subscriber, firestore_client
    
    try:
        # Initialize Pub/Sub subscriber
        subscriber = pubsub_v1.SubscriberClient()
        logger.info("Initialized Pub/Sub subscriber")
        
        # Initialize Firestore client
        firestore_client = firestore.Client(project=PROJECT_ID)
        logger.info("Connected to Firestore emulator")
        
        return True
        
    except Exception as e:
        logger.error(f"Error initializing connections: {e}")
        return False

def incident_message_callback(message):
    """Callback for incident messages from Pub/Sub"""
    try:
        # Parse incident data
        incident_data = json.loads(message.data.decode('utf-8'))
        
        # Create WebSocket message
        ws_message = {
            "type": "incident",
            "data": incident_data,
            "timestamp": datetime.utcnow().isoformat(),
            "source": "data-feeder"
        }
        
        # Broadcast to all connected clients
        asyncio.create_task(manager.broadcast(ws_message))
        
        # Acknowledge message
        message.ack()
        logger.info(f"Broadcasted incident: {incident_data.get('incident_id', 'unknown')}")
        
    except Exception as e:
        logger.error(f"Error processing incident message: {e}")
        message.nack()

def insights_message_callback(message):
    """Callback for insights messages from Pub/Sub"""
    try:
        # Parse insights data
        insights_data = json.loads(message.data.decode('utf-8'))
        
        # Create WebSocket message
        ws_message = {
            "type": "insight",
            "data": insights_data,
            "timestamp": datetime.utcnow().isoformat(),
            "source": "ai-insights-agent"
        }
        
        # Broadcast to all connected clients
        asyncio.create_task(manager.broadcast(ws_message))
        
        # Acknowledge message
        message.ack()
        logger.info(f"Broadcasted insight: {insights_data.get('type', 'unknown')} - {insights_data.get('title', 'No title')}")
        
    except Exception as e:
        logger.error(f"Error processing insights message: {e}")
        message.nack()

async def start_subscriptions():
    """Start Pub/Sub subscriptions"""
    try:
        # Create subscriptions for incidents
        incidents_subscription_path = subscriber.subscription_path(PROJECT_ID, f"{INCIDENTS_TOPIC}-websocket")
        incidents_topic_path = subscriber.topic_path(PROJECT_ID, INCIDENTS_TOPIC)
        
        try:
            subscriber.create_subscription(
                request={"name": incidents_subscription_path, "topic": incidents_topic_path}
            )
            logger.info(f"Created incidents subscription: {incidents_subscription_path}")
        except Exception as e:
            logger.info(f"Incidents subscription already exists or error creating: {e}")
        
        # Create subscriptions for insights
        insights_subscription_path = subscriber.subscription_path(PROJECT_ID, f"{INSIGHTS_TOPIC}-websocket")
        insights_topic_path = subscriber.topic_path(PROJECT_ID, INSIGHTS_TOPIC)
        
        try:
            subscriber.create_subscription(
                request={"name": insights_subscription_path, "topic": insights_topic_path}
            )
            logger.info(f"Created insights subscription: {insights_subscription_path}")
        except Exception as e:
            logger.info(f"Insights subscription already exists or error creating: {e}")
        
        # Start pulling messages
        logger.info("Starting Pub/Sub subscriptions...")
        
        # Configure flow control
        flow_control = pubsub_v1.types.FlowControl(max_messages=100)
        
        # Start incidents subscription
        incidents_future = subscriber.subscribe(
            incidents_subscription_path,
            callback=incident_message_callback,
            flow_control=flow_control
        )
        
        # Start insights subscription
        insights_future = subscriber.subscribe(
            insights_subscription_path,
            callback=insights_message_callback,
            flow_control=flow_control
        )
        
        logger.info("WebSocket subscriptions started")
        
        # Keep subscriptions running
        try:
            await asyncio.gather(
                asyncio.create_task(asyncio.to_thread(incidents_future.result)),
                asyncio.create_task(asyncio.to_thread(insights_future.result))
            )
        except KeyboardInterrupt:
            incidents_future.cancel()
            insights_future.cancel()
            logger.info("Subscriptions cancelled")
            
    except Exception as e:
        logger.error(f"Error in subscriptions: {e}")

async def send_periodic_stats():
    """Send periodic statistics to connected clients"""
    while True:
        try:
            await asyncio.sleep(30)  # Send stats every 30 seconds
            
            if manager.active_connections:
                stats_message = {
                    "type": "stats",
                    "data": {
                        "active_connections": len(manager.active_connections),
                        "total_connections": manager.connection_count,
                        "messages_sent": manager.messages_sent,
                        "uptime_seconds": (datetime.utcnow() - manager.start_time).total_seconds()
                    },
                    "timestamp": datetime.utcnow().isoformat(),
                    "source": "websocket-server"
                }
                
                await manager.broadcast(stats_message)
                
        except Exception as e:
            logger.error(f"Error sending periodic stats: {e}")

@app.on_event("startup")
async def startup_event():
    """Initialize the service"""
    logger.info("Starting City Pulse WebSocket Server")
    
    # Initialize connections
    if not init_connections():
        logger.error("Failed to initialize connections")
        return
    
    # Start subscriptions in background
    asyncio.create_task(start_subscriptions())
    
    # Start periodic stats
    asyncio.create_task(send_periodic_stats())
    
    logger.info("WebSocket Server ready")

@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown"""
    global subscriber, firestore_client
    
    # Close all WebSocket connections
    for connection in manager.active_connections.copy():
        await manager.disconnect_websocket(connection)
    
    if subscriber:
        subscriber.close()
    
    logger.info("WebSocket Server shutdown complete")

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    try:
        # Check Firestore connection
        firestore_client.collection('test').limit(1).get()
        
        return {
            "status": "healthy",
            "service": "websocket-server",
            "timestamp": datetime.utcnow().isoformat(),
            "connections": {
                "firestore": "connected",
                "pubsub": "connected" if subscriber else "disconnected"
            },
            "websocket_stats": {
                "active_connections": len(manager.active_connections),
                "total_connections": manager.connection_count,
                "messages_sent": manager.messages_sent
            }
        }
    except Exception as e:
        return {
            "status": "unhealthy",
            "service": "websocket-server",
            "timestamp": datetime.utcnow().isoformat(),
            "error": str(e)
        }

@app.get("/stats", response_model=ConnectionStats)
async def get_stats():
    """Get WebSocket connection statistics"""
    uptime = (datetime.utcnow() - manager.start_time).total_seconds()
    
    return ConnectionStats(
        active_connections=len(manager.active_connections),
        total_connections=manager.connection_count,
        messages_sent=manager.messages_sent,
        uptime_seconds=uptime
    )

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """Main WebSocket endpoint for real-time updates"""
    await manager.connect(websocket)
    
    try:
        while True:
            # Wait for messages from client
            data = await websocket.receive_text()
            
            try:
                message = json.loads(data)
                message_type = message.get("type", "unknown")
                
                if message_type == "ping":
                    # Respond to ping with pong
                    await manager.send_personal_message({
                        "type": "pong",
                        "timestamp": datetime.utcnow().isoformat()
                    }, websocket)
                    
                elif message_type == "subscribe":
                    # Handle subscription requests
                    topics = message.get("topics", [])
                    await manager.send_personal_message({
                        "type": "subscription_confirmed",
                        "topics": topics,
                        "timestamp": datetime.utcnow().isoformat()
                    }, websocket)
                    
                elif message_type == "get_recent_incidents":
                    # Send recent incidents from Firestore
                    try:
                        incidents_ref = firestore_client.collection('incidents')
                        query = incidents_ref.order_by('timestamp', direction=firestore.Query.DESCENDING).limit(10)
                        docs = query.stream()
                        
                        incidents = []
                        for doc in docs:
                            incident_data = doc.to_dict()
                            incident_data['firestore_id'] = doc.id
                            incidents.append(incident_data)
                        
                        await manager.send_personal_message({
                            "type": "recent_incidents",
                            "data": incidents,
                            "count": len(incidents),
                            "timestamp": datetime.utcnow().isoformat()
                        }, websocket)
                        
                    except Exception as e:
                        await manager.send_personal_message({
                            "type": "error",
                            "message": f"Error fetching recent incidents: {str(e)}",
                            "timestamp": datetime.utcnow().isoformat()
                        }, websocket)
                        
                elif message_type == "get_recent_insights":
                    # Send recent insights from Firestore
                    try:
                        insights_ref = firestore_client.collection('insights')
                        query = insights_ref.order_by('timestamp', direction=firestore.Query.DESCENDING).limit(5)
                        docs = query.stream()
                        
                        insights = []
                        for doc in docs:
                            insight_data = doc.to_dict()
                            insight_data['firestore_id'] = doc.id
                            insights.append(insight_data)
                        
                        await manager.send_personal_message({
                            "type": "recent_insights",
                            "data": insights,
                            "count": len(insights),
                            "timestamp": datetime.utcnow().isoformat()
                        }, websocket)
                        
                    except Exception as e:
                        await manager.send_personal_message({
                            "type": "error",
                            "message": f"Error fetching recent insights: {str(e)}",
                            "timestamp": datetime.utcnow().isoformat()
                        }, websocket)
                        
                else:
                    # Echo unknown messages
                    await manager.send_personal_message({
                        "type": "echo",
                        "original_message": message,
                        "timestamp": datetime.utcnow().isoformat()
                    }, websocket)
                    
            except json.JSONDecodeError:
                await manager.send_personal_message({
                    "type": "error",
                    "message": "Invalid JSON format",
                    "timestamp": datetime.utcnow().isoformat()
                }, websocket)
                
    except WebSocketDisconnect:
        manager.disconnect(websocket)
        logger.info("WebSocket client disconnected")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        manager.disconnect(websocket)

@app.post("/broadcast")
async def broadcast_message(message: Dict[str, Any]):
    """Manually broadcast a message to all connected clients"""
    try:
        broadcast_msg = {
            "type": "manual_broadcast",
            "data": message,
            "timestamp": datetime.utcnow().isoformat(),
            "source": "manual"
        }
        
        await manager.broadcast(broadcast_msg)
        
        return {
            "status": "broadcasted",
            "connections_reached": len(manager.active_connections),
            "message": message
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error broadcasting message: {e}")

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8080"))
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=port,
        reload=True,
        log_level="info"
    )
