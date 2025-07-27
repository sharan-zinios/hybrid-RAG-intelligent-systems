#!/usr/bin/env python3
"""
City Pulse Historical Data Processing Script

This script processes the bengaluru_urban_incidents_10k.jsonl file and:
1. Validates data against the schema
2. Uploads to Cloud Storage
3. Loads into BigQuery
4. Publishes to Pub/Sub for real-time processing
5. Generates embeddings using Vertex AI
"""

import json
import logging
import os
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Dict, List, Optional

from google.cloud import bigquery, pubsub_v1, storage
from google.cloud.exceptions import GoogleCloudError

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

class CityPulseDataProcessor:
    """Processes historical incident data for City Pulse system"""
    
    def __init__(self, project_id: str, environment: str = "dev"):
        self.project_id = project_id
        self.environment = environment
        
        # Initialize clients
        self.storage_client = storage.Client(project=project_id)
        self.bigquery_client = bigquery.Client(project=project_id)
        self.publisher = pubsub_v1.PublisherClient()
        
        # Resource names
        self.bucket_name = f"{project_id}-citypulse-data-{environment}"
        self.dataset_id = f"citypulse_{environment}"
        self.table_id = "incidents"
        self.topic_path = self.publisher.topic_path(
            project_id, f"city-incidents-{environment}"
        )
        
        # Schema validation
        self.required_fields = [
            'id', 'event_type', 'description', 'coordinates', 
            'location_name', 'timestamp', 'severity_level'
        ]
    
    def validate_incident(self, incident: Dict) -> bool:
        """Validate incident data against schema"""
        try:
            # Check required fields
            for field in self.required_fields:
                if field not in incident:
                    logger.warning(f"Missing required field '{field}' in incident {incident.get('id', 'unknown')}")
                    return False
            
            # Validate data types
            if not isinstance(incident['coordinates'], list) or len(incident['coordinates']) != 2:
                logger.warning(f"Invalid coordinates format in incident {incident['id']}")
                return False
            
            # Validate timestamp format
            try:
                datetime.fromisoformat(incident['timestamp'].replace('Z', '+00:00'))
            except ValueError:
                logger.warning(f"Invalid timestamp format in incident {incident['id']}")
                return False
            
            return True
            
        except Exception as e:
            logger.error(f"Error validating incident: {e}")
            return False
    
    def clean_incident_data(self, incident: Dict) -> Dict:
        """Clean and normalize incident data"""
        # Ensure keywords is a list
        if isinstance(incident.get('keywords'), str):
            incident['keywords'] = [incident['keywords']]
        elif not isinstance(incident.get('keywords'), list):
            incident['keywords'] = []
        
        # Ensure coordinates are floats
        if 'coordinates' in incident:
            incident['coordinates'] = [float(coord) for coord in incident['coordinates']]
        
        # Convert timestamp to proper format
        if 'timestamp' in incident:
            # Handle different timestamp formats
            timestamp_str = incident['timestamp']
            if timestamp_str.endswith('Z'):
                timestamp_str = timestamp_str[:-1] + '+00:00'
            incident['timestamp'] = timestamp_str
        
        # Ensure numeric fields are proper types
        numeric_fields = ['ward_number', 'estimated_duration', 'actual_duration', 
                         'impact_radius', 'verification_count']
        for field in numeric_fields:
            if field in incident and incident[field] is not None:
                try:
                    incident[field] = int(incident[field])
                except (ValueError, TypeError):
                    logger.warning(f"Invalid {field} value in incident {incident['id']}")
                    incident[field] = None
        
        float_fields = ['priority_score', 'verified']
        for field in float_fields:
            if field in incident and incident[field] is not None:
                try:
                    incident[field] = float(incident[field])
                except (ValueError, TypeError):
                    logger.warning(f"Invalid {field} value in incident {incident['id']}")
                    incident[field] = None
        
        return incident
    
    def load_jsonl_file(self, file_path: str) -> List[Dict]:
        """Load and validate JSONL file"""
        logger.info(f"Loading data from {file_path}")
        
        incidents = []
        invalid_count = 0
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                for line_num, line in enumerate(f, 1):
                    try:
                        incident = json.loads(line.strip())
                        incident = self.clean_incident_data(incident)
                        
                        if self.validate_incident(incident):
                            incidents.append(incident)
                        else:
                            invalid_count += 1
                            
                    except json.JSONDecodeError as e:
                        logger.error(f"JSON decode error on line {line_num}: {e}")
                        invalid_count += 1
                    except Exception as e:
                        logger.error(f"Error processing line {line_num}: {e}")
                        invalid_count += 1
        
        except FileNotFoundError:
            logger.error(f"File not found: {file_path}")
            return []
        except Exception as e:
            logger.error(f"Error reading file: {e}")
            return []
        
        logger.info(f"Loaded {len(incidents)} valid incidents, {invalid_count} invalid")
        return incidents
    
    def upload_to_storage(self, incidents: List[Dict], blob_name: str) -> bool:
        """Upload incidents to Cloud Storage"""
        logger.info(f"Uploading data to gs://{self.bucket_name}/{blob_name}")
        
        try:
            bucket = self.storage_client.bucket(self.bucket_name)
            blob = bucket.blob(blob_name)
            
            # Convert to JSONL format
            jsonl_data = '\n'.join(json.dumps(incident) for incident in incidents)
            
            blob.upload_from_string(jsonl_data, content_type='application/json')
            logger.info(f"Successfully uploaded {len(incidents)} incidents to Cloud Storage")
            return True
            
        except GoogleCloudError as e:
            logger.error(f"Error uploading to Cloud Storage: {e}")
            return False
    
    def load_to_bigquery(self, incidents: List[Dict]) -> bool:
        """Load incidents into BigQuery"""
        logger.info(f"Loading data to BigQuery table {self.dataset_id}.{self.table_id}")
        
        try:
            table_ref = self.bigquery_client.dataset(self.dataset_id).table(self.table_id)
            
            # Configure load job
            job_config = bigquery.LoadJobConfig(
                write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
                source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
                autodetect=False,  # Use predefined schema
            )
            
            # Convert incidents to JSONL string
            jsonl_data = '\n'.join(json.dumps(incident) for incident in incidents)
            
            # Start load job
            job = self.bigquery_client.load_table_from_json(
                incidents, table_ref, job_config=job_config
            )
            
            # Wait for job to complete
            job.result()
            
            logger.info(f"Successfully loaded {len(incidents)} incidents to BigQuery")
            return True
            
        except GoogleCloudError as e:
            logger.error(f"Error loading to BigQuery: {e}")
            return False
    
    def publish_to_pubsub(self, incidents: List[Dict], batch_size: int = 100) -> bool:
        """Publish incidents to Pub/Sub for real-time processing"""
        logger.info(f"Publishing {len(incidents)} incidents to Pub/Sub")
        
        try:
            futures = []
            
            for i in range(0, len(incidents), batch_size):
                batch = incidents[i:i + batch_size]
                
                for incident in batch:
                    # Add processing metadata
                    incident['_processing'] = {
                        'source': 'historical_load',
                        'timestamp': datetime.utcnow().isoformat()
                    }
                    
                    # Publish message
                    message_data = json.dumps(incident).encode('utf-8')
                    future = self.publisher.publish(self.topic_path, message_data)
                    futures.append(future)
                
                # Wait for batch to complete
                for future in futures[-len(batch):]:
                    future.result()
                
                logger.info(f"Published batch {i//batch_size + 1}/{(len(incidents) + batch_size - 1)//batch_size}")
            
            logger.info(f"Successfully published all {len(incidents)} incidents to Pub/Sub")
            return True
            
        except GoogleCloudError as e:
            logger.error(f"Error publishing to Pub/Sub: {e}")
            return False
    
    def process_file(self, file_path: str, upload_storage: bool = True, 
                    load_bigquery: bool = True, publish_pubsub: bool = True) -> bool:
        """Process the complete JSONL file"""
        logger.info("Starting historical data processing...")
        
        # Load and validate data
        incidents = self.load_jsonl_file(file_path)
        if not incidents:
            logger.error("No valid incidents found to process")
            return False
        
        success = True
        
        # Upload to Cloud Storage
        if upload_storage:
            blob_name = f"historical/{datetime.now().strftime('%Y%m%d_%H%M%S')}_incidents.jsonl"
            if not self.upload_to_storage(incidents, blob_name):
                success = False
        
        # Load to BigQuery
        if load_bigquery:
            if not self.load_to_bigquery(incidents):
                success = False
        
        # Publish to Pub/Sub (for embedding generation and graph updates)
        if publish_pubsub:
            if not self.publish_to_pubsub(incidents):
                success = False
        
        if success:
            logger.info("Historical data processing completed successfully!")
        else:
            logger.error("Historical data processing completed with errors")
        
        return success

def main():
    """Main execution function"""
    # Get configuration from environment or command line
    project_id = os.getenv('PROJECT_ID')
    environment = os.getenv('ENVIRONMENT', 'dev')
    file_path = os.getenv('JSONL_FILE_PATH', 'bengaluru_urban_incidents_10k.jsonl')
    
    if len(sys.argv) > 1:
        project_id = sys.argv[1]
    if len(sys.argv) > 2:
        file_path = sys.argv[2]
    
    if not project_id:
        logger.error("PROJECT_ID must be provided as environment variable or command line argument")
        sys.exit(1)
    
    if not os.path.exists(file_path):
        logger.error(f"File not found: {file_path}")
        sys.exit(1)
    
    # Process the data
    processor = CityPulseDataProcessor(project_id, environment)
    success = processor.process_file(file_path)
    
    sys.exit(0 if success else 1)

if __name__ == "__main__":
    main()
