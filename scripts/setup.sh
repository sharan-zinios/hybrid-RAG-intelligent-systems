#!/bin/bash

# City Pulse Infrastructure Setup Script
# This script automates the initial setup of the City Pulse infrastructure

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Function to print colored output
print_status() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if required tools are installed
check_prerequisites() {
    print_status "Checking prerequisites..."
    
    # Check gcloud
    if ! command -v gcloud &> /dev/null; then
        print_error "gcloud CLI is not installed. Please install it first."
        exit 1
    fi
    
    # Check terraform
    if ! command -v terraform &> /dev/null; then
        print_error "Terraform is not installed. Please install it first."
        exit 1
    fi
    
    # Check kubectl
    if ! command -v kubectl &> /dev/null; then
        print_error "kubectl is not installed. Please install it first."
        exit 1
    fi
    
    print_status "All prerequisites are installed."
}

# Get project ID from user
get_project_id() {
    if [ -z "$PROJECT_ID" ]; then
        read -p "Enter your GCP Project ID: " PROJECT_ID
    fi
    
    if [ -z "$PROJECT_ID" ]; then
        print_error "Project ID is required."
        exit 1
    fi
    
    print_status "Using project: $PROJECT_ID"
}

# Authenticate with GCP
authenticate_gcp() {
    print_status "Authenticating with GCP..."
    
    # Check if already authenticated
    if ! gcloud auth list --filter=status:ACTIVE --format="value(account)" | grep -q .; then
        print_status "Please authenticate with GCP..."
        gcloud auth login
    fi
    
    # Set project
    gcloud config set project $PROJECT_ID
    
    # Enable Application Default Credentials
    gcloud auth application-default login
    
    print_status "GCP authentication complete."
}

# Enable required APIs
enable_apis() {
    print_status "Enabling required GCP APIs..."
    
    gcloud services enable \
        aiplatform.googleapis.com \
        firestore.googleapis.com \
        pubsub.googleapis.com \
        bigquery.googleapis.com \
        run.googleapis.com \
        cloudbuild.googleapis.com \
        container.googleapis.com \
        compute.googleapis.com \
        cloudfunctions.googleapis.com \
        dlp.googleapis.com \
        monitoring.googleapis.com \
        logging.googleapis.com \
        storage.googleapis.com
    
    print_status "APIs enabled successfully."
}

# Setup Terraform
setup_terraform() {
    print_status "Setting up Terraform..."
    
    cd terraform/
    
    # Create terraform.tfvars from example
    if [ ! -f terraform.tfvars ]; then
        cp terraform.tfvars.example terraform.tfvars
        sed -i "s/your-gcp-project-id/$PROJECT_ID/g" terraform.tfvars
        print_status "Created terraform.tfvars file. Please review and update if needed."
    fi
    
    # Initialize Terraform
    terraform init
    
    print_status "Terraform setup complete."
}

# Deploy infrastructure
deploy_infrastructure() {
    print_status "Deploying infrastructure with Terraform..."
    
    cd terraform/
    
    # Plan deployment
    terraform plan -var="project_id=$PROJECT_ID"
    
    # Ask for confirmation
    read -p "Do you want to proceed with the deployment? (y/N): " confirm
    if [[ $confirm =~ ^[Yy]$ ]]; then
        terraform apply -var="project_id=$PROJECT_ID" -auto-approve
        print_status "Infrastructure deployment complete!"
    else
        print_warning "Deployment cancelled."
        exit 0
    fi
}

# Setup Kubernetes
setup_kubernetes() {
    print_status "Setting up Kubernetes..."
    
    # Get cluster credentials
    gcloud container clusters get-credentials citypulse-cluster-dev --region=us-central1
    
    # Create namespace if it doesn't exist
    kubectl create namespace citypulse --dry-run=client -o yaml | kubectl apply -f -
    
    print_status "Kubernetes setup complete."
}

# Load sample data
load_sample_data() {
    print_status "Loading sample data..."
    
    # Check if the JSONL file exists
    if [ -f "bengaluru_urban_incidents_10k.jsonl" ]; then
        # Upload to Cloud Storage
        BUCKET_NAME="${PROJECT_ID}-citypulse-data-dev"
        gsutil cp bengaluru_urban_incidents_10k.jsonl gs://$BUCKET_NAME/raw/
        
        # Load into BigQuery
        bq load \
            --source_format=NEWLINE_DELIMITED_JSON \
            --autodetect \
            citypulse_dev.incidents \
            gs://$BUCKET_NAME/raw/bengaluru_urban_incidents_10k.jsonl
        
        print_status "Sample data loaded successfully."
    else
        print_warning "Sample data file not found. Skipping data load."
    fi
}

# Main execution
main() {
    print_status "Starting City Pulse infrastructure setup..."
    
    check_prerequisites
    get_project_id
    authenticate_gcp
    enable_apis
    setup_terraform
    deploy_infrastructure
    setup_kubernetes
    load_sample_data
    
    print_status "Setup complete! 🎉"
    print_status "Next steps:"
    echo "1. Deploy Memgraph: kubectl apply -f kubernetes/"
    echo "2. Deploy Cloud Run services: gcloud run deploy ..."
    echo "3. Build and deploy frontend: npm run build && gsutil cp ..."
    echo "4. Configure monitoring and alerts"
    echo ""
    print_status "Check DEPLOYMENT_STRATEGY.md for detailed instructions."
}

# Run main function
main "$@"
