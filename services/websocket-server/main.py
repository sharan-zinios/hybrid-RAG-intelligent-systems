"""
City Pulse WebSocket Server
Real-time incident updates and notifications
"""

import os
import json
import logging
import asyncio
from datetime import datetime
from typing import Dict, List, Set, Optional, Any
import traceback

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import websockets
from google.cloud import pubsub_v1
from google.cloud import firestore
import threading
import queue

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Environment variables
PROJECT_ID = os.getenv("PROJECT_ID", "city-pulse-467118")
REGION = os.getenv("REGION", "us-central1")
ENVIRONMENT = os.getenv("ENVIRONMENT", "dev")

# Pub/Sub configuration
INCIDENTS_SUBSCRIPTION = f"incidents-websocket-{ENVIRONMENT}"
WEBSOCKET_UPDATES_SUBSCRIPTION = f"websocket-updates-sub-{ENVIRONMENT}"

# Initialize clients
app = FastAPI(title="City Pulse WebSocket Server", version="1.0.0")
subscriber = pubsub_v1.SubscriberClient()
firestore_client = firestore.Client(project=PROJECT_ID)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ConnectionManager:
    def __init__(self):
        # Active WebSocket connections
        self.active_connections: Dict[str, WebSocket] = {}
        # Client subscriptions (client_id -> set of filters)
        self.client_subscriptions: Dict[str, Dict[str, Any]] = {}
        # Message queue for broadcasting
        self.message_queue: queue.Queue = queue.Queue()
        
    async def connect(self, websocket: WebSocket, client_id: str):
        """Accept new WebSocket connection"""
        await websocket.accept()
        self.active_connections[client_id] = websocket
        logger.info(f"Client {client_id} connected. Total connections: {len(self.active_connections)}")
        
        # Send welcome message
        welcome_msg = {
            "type": "connection_established",
            "client_id": client_id,
            "timestamp": datetime.utcnow().isoformat(),
            "message": "Connected to City Pulse real-time updates"
        }
        await self.send_personal_message(welcome_msg, websocket)
    
    def disconnect(self, client_id: str):
        """Remove WebSocket connection"""
        if client_id in self.active_connections:
            del self.active_connections[client_id]
        if client_id in self.client_subscriptions:
            del self.client_subscriptions[client_id]
        logger.info(f"Client {client_id} disconnected. Total connections: {len(self.active_connections)}")
    
    async def send_personal_message(self, message: dict, websocket: WebSocket):
        """Send message to specific WebSocket"""
        try:
            await websocket.send_text(json.dumps(message))
        except Exception as e:
            logger.error(f"Error sending personal message: {e}")
    
    async def broadcast(self, message: dict):
        """Broadcast message to all connected clients"""
        if not self.active_connections:
            return
        
        disconnected_clients = []
        for client_id, websocket in self.active_connections.items():
            try:
                # Check if client is subscribed to this type of message
                if self.should_send_to_client(client_id, message):
                    await websocket.send_text(json.dumps(message))
            except WebSocketDisconnect:
                disconnected_clients.append(client_id)
            except Exception as e:
                logger.error(f"Error broadcasting to client {client_id}: {e}")
                disconnected_clients.append(client_id)
        
        # Clean up disconnected clients
        for client_id in disconnected_clients:
            self.disconnect(client_id)
    
    def should_send_to_client(self, client_id: str, message: dict) -> bool:
        """Check if message should be sent to specific client based on subscriptions"""
        if client_id not in self.client_subscriptions:
            return True  # Send all messages if no specific subscription
        
        filters = self.client_subscriptions[client_id]
        
        # Check event type filter
        if "event_types" in filters:
            if message.get("data", {}).get("event_type") not in filters["event_types"]:
                return False
        
        # Check severity filter
        if "severity_levels" in filters:
            if message.get("data", {}).get("severity_level") not in filters["severity_levels"]:
                return False
        
        # Check area filter
        if "area_categories" in filters:
            if message.get("data", {}).get("area_category") not in filters["area_categories"]:
                return False
        
        # Check location filter (radius-based)
        if "location_filter" in filters:
            location_filter = filters["location_filter"]
            incident_coords = message.get("data", {}).get("coordinates")
            if incident_coords and len(incident_coords) == 2:
                from geopy.distance import geodesic
                distance = geodesic(
                    (location_filter["lat"], location_filter["lon"]),
                    (incident_coords[0], incident_coords[1])
                ).meters
                if distance > location_filter["radius_m"]:
                    return False
        
        return True
    
    def set_client_subscription(self, client_id: str, filters: Dict[str, Any]):
        """Set subscription filters for a client"""
        self.client_subscriptions[client_id] = filters
        logger.info(f"Updated subscription for client {client_id}: {filters}")

# Global connection manager
manager = ConnectionManager()

class SubscriptionRequest(BaseModel):
    event_types: Optional[List[str]] = None
    severity_levels: Optional[List[str]] = None
    area_categories: Optional[List[str]] = None
    location_filter: Optional[Dict[str, Any]] = None  # {lat, lon, radius_m}

class IncidentProcessor:
    def __init__(self):
        self.processed_incidents = set()  # To avoid duplicate processing
    
    async def process_incident_message(self, incident_data: Dict[str, Any]):
        """Process incoming incident and broadcast to WebSocket clients"""
        try:
            incident_id = incident_data.get("id")
            if not incident_id:
                logger.warning("Received incident without ID")
                return
            
            # Avoid processing duplicates
            if incident_id in self.processed_incidents:
                return
            
            self.processed_incidents.add(incident_id)
            
            # Create WebSocket message
            websocket_message = {
                "type": "incident_update",
                "timestamp": datetime.utcnow().isoformat(),
                "data": incident_data,
                "metadata": {
                    "source": "pubsub",
                    "processed_at": datetime.utcnow().isoformat()
                }
            }
            
            # Broadcast to all connected clients
            await manager.broadcast(websocket_message)
            
            logger.info(f"Broadcasted incident {incident_id} to {len(manager.active_connections)} clients")
            
        except Exception as e:
            logger.error(f"Error processing incident message: {e}")
            logger.error(traceback.format_exc())
    
    async def process_system_message(self, message_data: Dict[str, Any]):
        """Process system messages (alerts, notifications, etc.)"""
        try:
            websocket_message = {
                "type": "system_update",
                "timestamp": datetime.utcnow().isoformat(),
                "data": message_data,
                "metadata": {
                    "source": "system",
                    "processed_at": datetime.utcnow().isoformat()
                }
            }
            
            await manager.broadcast(websocket_message)
            logger.info(f"Broadcasted system message to {len(manager.active_connections)} clients")
            
        except Exception as e:
            logger.error(f"Error processing system message: {e}")

# Global incident processor
processor = IncidentProcessor()

def incidents_callback(message):
    """Callback for incident messages from Pub/Sub"""
    try:
        data = json.loads(message.data.decode('utf-8'))
        
        # Process incident asynchronously
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(processor.process_incident_message(data))
        loop.close()
        
        message.ack()
        
    except Exception as e:
        logger.error(f"Error in incidents callback: {e}")
        message.nack()

def websocket_updates_callback(message):
    """Callback for WebSocket update messages from Pub/Sub"""
    try:
        data = json.loads(message.data.decode('utf-8'))
        
        # Process system message asynchronously
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(processor.process_system_message(data))
        loop.close()
        
        message.ack()
        
    except Exception as e:
        logger.error(f"Error in websocket updates callback: {e}")
        message.nack()

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "active_connections": len(manager.active_connections),
        "subscriptions": len(manager.client_subscriptions)
    }

@app.get("/stats")
async def get_stats():
    """Get WebSocket server statistics"""
    return {
        "active_connections": len(manager.active_connections),
        "client_subscriptions": len(manager.client_subscriptions),
        "processed_incidents": len(processor.processed_incidents),
        "timestamp": datetime.utcnow().isoformat()
    }

@app.websocket("/ws/{client_id}")
async def websocket_endpoint(websocket: WebSocket, client_id: str):
    """WebSocket endpoint for real-time updates"""
    await manager.connect(websocket, client_id)
    try:
        while True:
            # Listen for client messages (subscription updates, etc.)
            data = await websocket.receive_text()
            try:
                message = json.loads(data)
                
                if message.get("type") == "subscribe":
                    # Update client subscription
                    filters = message.get("filters", {})
                    manager.set_client_subscription(client_id, filters)
                    
                    # Send confirmation
                    response = {
                        "type": "subscription_updated",
                        "timestamp": datetime.utcnow().isoformat(),
                        "filters": filters
                    }
                    await manager.send_personal_message(response, websocket)
                
                elif message.get("type") == "ping":
                    # Respond to ping with pong
                    pong_response = {
                        "type": "pong",
                        "timestamp": datetime.utcnow().isoformat()
                    }
                    await manager.send_personal_message(pong_response, websocket)
                
            except json.JSONDecodeError:
                logger.warning(f"Invalid JSON received from client {client_id}: {data}")
                
    except WebSocketDisconnect:
        manager.disconnect(client_id)
    except Exception as e:
        logger.error(f"WebSocket error for client {client_id}: {e}")
        manager.disconnect(client_id)

@app.post("/broadcast")
async def broadcast_message(message: dict):
    """API endpoint to broadcast custom messages"""
    try:
        broadcast_msg = {
            "type": "custom_broadcast",
            "timestamp": datetime.utcnow().isoformat(),
            "data": message
        }
        await manager.broadcast(broadcast_msg)
        return {"message": "Broadcast sent", "recipients": len(manager.active_connections)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Broadcast failed: {e}")

@app.on_event("startup")
async def startup_event():
    """Start Pub/Sub subscribers on startup"""
    def start_incidents_subscriber():
        """Start subscriber for incident messages"""
        try:
            subscription_path = subscriber.subscription_path(PROJECT_ID, INCIDENTS_SUBSCRIPTION)
            flow_control = pubsub_v1.types.FlowControl(max_messages=50)
            
            logger.info(f"Starting incidents subscriber: {subscription_path}")
            
            streaming_pull_future = subscriber.subscribe(
                subscription_path,
                callback=incidents_callback,
                flow_control=flow_control
            )
            
            try:
                streaming_pull_future.result()
            except KeyboardInterrupt:
                streaming_pull_future.cancel()
                logger.info("Incidents subscriber cancelled")
                
        except Exception as e:
            logger.error(f"Error starting incidents subscriber: {e}")
    
    def start_websocket_updates_subscriber():
        """Start subscriber for WebSocket update messages"""
        try:
            subscription_path = subscriber.subscription_path(PROJECT_ID, WEBSOCKET_UPDATES_SUBSCRIPTION)
            flow_control = pubsub_v1.types.FlowControl(max_messages=50)
            
            logger.info(f"Starting websocket updates subscriber: {subscription_path}")
            
            streaming_pull_future = subscriber.subscribe(
                subscription_path,
                callback=websocket_updates_callback,
                flow_control=flow_control
            )
            
            try:
                streaming_pull_future.result()
            except KeyboardInterrupt:
                streaming_pull_future.cancel()
                logger.info("WebSocket updates subscriber cancelled")
                
        except Exception as e:
            logger.error(f"Error starting websocket updates subscriber: {e}")
    
    # Start subscribers in background threads
    incidents_thread = threading.Thread(target=start_incidents_subscriber, daemon=True)
    incidents_thread.start()
    
    websocket_updates_thread = threading.Thread(target=start_websocket_updates_subscriber, daemon=True)
    websocket_updates_thread.start()
    
    logger.info("WebSocket server startup complete")

@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown"""
    # Close all WebSocket connections
    for client_id in list(manager.active_connections.keys()):
        try:
            await manager.active_connections[client_id].close()
        except:
            pass
    
    # Close Pub/Sub subscriber
    subscriber.close()
    logger.info("WebSocket server shutdown complete")

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8080")),
        log_level="info"
    )
