import functions_framework
from google.cloud import pubsub_v1
from google.cloud import firestore
import json
import logging

# Initialize clients
publisher = pubsub_v1.PublisherClient()
db = firestore.Client()

@functions_framework.http
def ingest_router(request):
    """
    Cloud Function to route incoming incident data
    """
    try:
        # Parse request data
        request_json = request.get_json(silent=True)
        
        if not request_json:
            return {'error': 'No JSON data provided'}, 400
        
        # Basic validation
        required_fields = ['id', 'event_type', 'latitude', 'longitude']
        for field in required_fields:
            if field not in request_json:
                return {'error': f'Missing required field: {field}'}, 400
        
        # Store in Firestore
        doc_ref = db.collection('incidents_raw').document(request_json['id'])
        doc_ref.set(request_json)
        
        # Publish to Pub/Sub
        topic_path = publisher.topic_path('city-pulse-467118', 'city-incidents')
        message_data = json.dumps(request_json).encode('utf-8')
        
        future = publisher.publish(topic_path, message_data)
        message_id = future.result()
        
        return {
            'status': 'success',
            'message_id': message_id,
            'incident_id': request_json['id']
        }, 200
        
    except Exception as e:
        logging.error(f"Error processing incident: {str(e)}")
        return {'error': str(e)}, 500
