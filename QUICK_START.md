# City Pulse - Quick Start Guide

## Prerequisites Setup

### 1. Install Required Tools

**Google Cloud CLI:**
```bash
# Download and install from: https://cloud.google.com/sdk/docs/install
# Or use package manager:
# Windows (using Chocolatey): choco install gcloudsdk
# macOS: brew install --cask google-cloud-sdk
```

**Terraform:**
```bash
# Download from: https://www.terraform.io/downloads
# Or use package manager:
# Windows (using Chocolatey): choco install terraform
# macOS: brew install terraform
```

**Verify installations:**
```bash
gcloud --version
terraform --version
```

## Step-by-Step Setup

### Step 1: GCP Project Setup

1. **Create a new GCP project** (or use existing):
```bash
# List existing projects
gcloud projects list

# Create new project (optional)
gcloud projects create YOUR_PROJECT_ID --name="City Pulse"

# Set the project
gcloud config set project YOUR_PROJECT_ID
```

2. **Enable billing** (required for most services):
```bash
# List billing accounts
gcloud billing accounts list

# Link billing to project
gcloud billing projects link YOUR_PROJECT_ID --billing-account=BILLING_ACCOUNT_ID
```

### Step 2: Authentication

1. **Authenticate with GCP:**
```bash
# Login to GCP
gcloud auth login

# Set application default credentials for Terraform
gcloud auth application-default login
```

2. **Verify authentication:**
```bash
gcloud auth list
gcloud config list
```

### Step 3: Configure Terraform

1. **Navigate to terraform directory:**
```bash
cd c:\Users\Admin\Desktop\new-code\city-pulse\terraform
```

2. **Create terraform.tfvars file:**
```bash
# Copy the example file
copy terraform.tfvars.example terraform.tfvars

# Edit terraform.tfvars with your project details
```

3. **Update terraform.tfvars:**
```hcl
project_id = "your-actual-project-id"
region     = "us-central1"
zone       = "us-central1-a"
environment = "dev"
```

### Step 4: Initialize and Test Terraform

1. **Initialize Terraform:**
```bash
terraform init
```

2. **Validate configuration:**
```bash
terraform validate
```

3. **Plan deployment (dry run):**
```bash
terraform plan -var-file="terraform.tfvars"
```

4. **Apply infrastructure (if plan looks good):**
```bash
terraform apply -var-file="terraform.tfvars"
```

## Testing Your Setup

### Test 1: Verify GCP Connection
```bash
# Test gcloud connection
gcloud projects describe YOUR_PROJECT_ID

# List enabled APIs
gcloud services list --enabled
```

### Test 2: Terraform Validation
```bash
cd terraform/
terraform validate
terraform fmt -check
```

### Test 3: Infrastructure Plan
```bash
# This should show what will be created without actually creating it
terraform plan -var-file="terraform.tfvars"
```

### Test 4: Small Resource Test
Create a simple test to verify everything works:

```bash
# Create a simple storage bucket first to test
terraform apply -target=google_storage_bucket.citypulse_data_lake -var-file="terraform.tfvars"
```

## Common Issues and Solutions

### Issue 1: Authentication Errors
```bash
# Re-authenticate
gcloud auth login
gcloud auth application-default login

# Check current authentication
gcloud auth list
```

### Issue 2: API Not Enabled
```bash
# Enable required APIs manually
gcloud services enable aiplatform.googleapis.com
gcloud services enable firestore.googleapis.com
gcloud services enable pubsub.googleapis.com
gcloud services enable bigquery.googleapis.com
gcloud services enable run.googleapis.com
gcloud services enable cloudbuild.googleapis.com
gcloud services enable container.googleapis.com
gcloud services enable compute.googleapis.com
```

### Issue 3: Billing Not Enabled
- Go to GCP Console → Billing
- Ensure billing is enabled for your project
- Check quotas and limits

### Issue 4: Permission Errors
```bash
# Check your IAM roles
gcloud projects get-iam-policy YOUR_PROJECT_ID

# You need these roles:
# - Editor or Owner
# - Or specific roles: Compute Admin, Storage Admin, BigQuery Admin, etc.
```

## Quick Verification Commands

After successful deployment, verify with these commands:

```bash
# Check created resources
gcloud compute networks list
gcloud pubsub topics list
gcloud firestore databases list
gcloud container clusters list

# Check Terraform state
terraform show
terraform output
```

## Next Steps After Infrastructure is Ready

1. **Deploy Memgraph on GKE**
2. **Build and deploy Cloud Run services**
3. **Process historical data**
4. **Build React frontend**
5. **Set up monitoring**

## Emergency Cleanup

If something goes wrong and you need to clean up:

```bash
# Destroy all infrastructure (BE CAREFUL!)
terraform destroy -var-file="terraform.tfvars"

# Or destroy specific resources
terraform destroy -target=RESOURCE_NAME -var-file="terraform.tfvars"
```

## Getting Help

- Check Terraform logs: `terraform apply -var-file="terraform.tfvars" -auto-approve 2>&1 | tee terraform.log`
- GCP Console: https://console.cloud.google.com
- Terraform Documentation: https://registry.terraform.io/providers/hashicorp/google/latest/docs
