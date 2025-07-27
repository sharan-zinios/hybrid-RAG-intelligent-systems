import asyncio
import json
import logging
import os
import time
from datetime import datetime
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from google.cloud import pubsub_v1
from pydantic import BaseModel
import uvicorn

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="City Pulse Data Feeder", version="1.0.0")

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
DATA_FILE = os.getenv("DATA_FILE", "/app/data/bengaluru_urban_incidents_10k.jsonl")
FEED_INTERVAL = int(os.getenv("FEED_INTERVAL", "5"))
INCIDENTS_TOPIC = os.getenv("INCIDENTS_TOPIC", "city-incidents")

# Global state
class DataFeederState:
    def __init__(self):
        self.is_running = False
        self.current_index = 0
        self.total_records = 0
        self.data_records: List[Dict] = []
        self.start_time: Optional[datetime] = None
        self.records_sent = 0
        
    def reset(self):
        self.current_index = 0
        self.records_sent = 0
        self.start_time = None

state = DataFeederState()

# Pub/Sub client
publisher = pubsub_v1.PublisherClient()
topic_path = publisher.topic_path(PROJECT_ID, INCIDENTS_TOPIC)

class FeedControlRequest(BaseModel):
    interval: Optional[int] = None

class StatsResponse(BaseModel):
    is_running: bool
    current_index: int
    total_records: int
    records_sent: int
    uptime_seconds: Optional[float] = None
    records_per_second: Optional[float] = None

def load_data():
    """Load JSONL data from file"""
    try:
        if not os.path.exists(DATA_FILE):
            logger.error(f"Data file not found: {DATA_FILE}")
            return []
            
        records = []
        with open(DATA_FILE, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                line = line.strip()
                if line:
                    try:
                        record = json.loads(line)
                        # Add metadata
                        record['_feed_timestamp'] = datetime.utcnow().isoformat()
                        record['_feed_index'] = line_num - 1
                        records.append(record)
                    except json.JSONDecodeError as e:
                        logger.warning(f"Invalid JSON on line {line_num}: {e}")
                        continue
                        
        logger.info(f"Loaded {len(records)} records from {DATA_FILE}")
        return records
        
    except Exception as e:
        logger.error(f"Error loading data: {e}")
        return []

def publish_incident(incident: Dict):
    """Publish incident to Pub/Sub"""
    try:
        # Add current timestamp
        incident['published_at'] = datetime.utcnow().isoformat()
        
        # Convert to JSON bytes
        message_data = json.dumps(incident).encode('utf-8')
        
        # Publish message
        future = publisher.publish(topic_path, message_data)
        message_id = future.result()
        
        logger.info(f"Published incident {incident.get('incident_id', 'unknown')} with message ID: {message_id}")
        return message_id
        
    except Exception as e:
        logger.error(f"Error publishing incident: {e}")
        raise

async def data_feeding_loop():
    """Main data feeding loop"""
    global state
    
    logger.info("Starting data feeding loop")
    state.start_time = datetime.utcnow()
    
    while state.is_running:
        try:
            if state.current_index >= len(state.data_records):
                logger.info("Reached end of data, cycling back to beginning")
                state.current_index = 0
                
            # Get current record
            record = state.data_records[state.current_index].copy()
            
            # Publish to Pub/Sub
            publish_incident(record)
            
            # Update state
            state.current_index += 1
            state.records_sent += 1
            
            logger.info(f"Fed record {state.current_index}/{len(state.data_records)} - {record.get('event_type', 'unknown')} in {record.get('location', 'unknown')}")
            
            # Wait for next interval
            await asyncio.sleep(FEED_INTERVAL)
            
        except Exception as e:
            logger.error(f"Error in feeding loop: {e}")
            await asyncio.sleep(1)  # Brief pause before retry
            
    logger.info("Data feeding loop stopped")

@app.on_event("startup")
async def startup_event():
    """Initialize the service"""
    logger.info("Starting City Pulse Data Feeder")
    
    # Create Pub/Sub topic if it doesn't exist
    try:
        publisher.create_topic(request={"name": topic_path})
        logger.info(f"Created topic: {topic_path}")
    except Exception as e:
        logger.info(f"Topic {topic_path} already exists or error creating: {e}")
    
    # Load data
    state.data_records = load_data()
    state.total_records = len(state.data_records)
    
    if state.total_records == 0:
        logger.error("No data loaded! Service will not function properly.")
    else:
        logger.info(f"Service ready with {state.total_records} records")

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "data-feeder",
        "timestamp": datetime.utcnow().isoformat(),
        "data_loaded": len(state.data_records) > 0,
        "total_records": state.total_records
    }

@app.get("/stats", response_model=StatsResponse)
async def get_stats():
    """Get feeding statistics"""
    uptime = None
    rps = None
    
    if state.start_time:
        uptime = (datetime.utcnow() - state.start_time).total_seconds()
        if uptime > 0:
            rps = state.records_sent / uptime
    
    return StatsResponse(
        is_running=state.is_running,
        current_index=state.current_index,
        total_records=state.total_records,
        records_sent=state.records_sent,
        uptime_seconds=uptime,
        records_per_second=rps
    )

@app.post("/start")
async def start_feeding(background_tasks: BackgroundTasks, request: Optional[FeedControlRequest] = None):
    """Start data feeding"""
    if state.is_running:
        raise HTTPException(status_code=400, detail="Data feeding is already running")
    
    if state.total_records == 0:
        raise HTTPException(status_code=400, detail="No data loaded")
    
    # Update interval if provided
    global FEED_INTERVAL
    if request and request.interval:
        FEED_INTERVAL = request.interval
        logger.info(f"Updated feed interval to {FEED_INTERVAL} seconds")
    
    state.is_running = True
    background_tasks.add_task(data_feeding_loop)
    
    logger.info(f"Started data feeding with interval {FEED_INTERVAL}s")
    return {
        "status": "started",
        "interval": FEED_INTERVAL,
        "total_records": state.total_records,
        "current_index": state.current_index
    }

@app.post("/stop")
async def stop_feeding():
    """Stop data feeding"""
    if not state.is_running:
        raise HTTPException(status_code=400, detail="Data feeding is not running")
    
    state.is_running = False
    logger.info("Stopped data feeding")
    
    return {
        "status": "stopped",
        "records_sent": state.records_sent,
        "final_index": state.current_index
    }

@app.post("/reset")
async def reset_feeding():
    """Reset feeding to beginning"""
    was_running = state.is_running
    state.is_running = False
    
    # Wait a moment for loop to stop
    await asyncio.sleep(1)
    
    state.reset()
    logger.info("Reset data feeding to beginning")
    
    return {
        "status": "reset",
        "was_running": was_running,
        "current_index": state.current_index
    }

@app.get("/sample")
async def get_sample_record():
    """Get a sample record"""
    if state.total_records == 0:
        raise HTTPException(status_code=404, detail="No data available")
    
    sample_index = min(state.current_index, len(state.data_records) - 1)
    return {
        "sample_record": state.data_records[sample_index],
        "index": sample_index,
        "total_records": state.total_records
    }

@app.get("/schema")
async def get_data_schema():
    """Get the data schema"""
    if state.total_records == 0:
        return {"schema": "No data loaded"}
    
    # Get first record to show schema
    sample = state.data_records[0]
    schema = {}
    
    for key, value in sample.items():
        schema[key] = {
            "type": type(value).__name__,
            "example": value
        }
    
    return {
        "schema": schema,
        "total_fields": len(schema),
        "sample_record_index": 0
    }

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8084"))
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=port,
        reload=True,
        log_level="info"
    )
