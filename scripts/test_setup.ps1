# City Pulse Setup Test Script (PowerShell)
# This script tests your GCP and Terraform setup step by step

param(
    [Parameter(Mandatory=$true)]
    [string]$ProjectId
)

Write-Host "🚀 City Pulse Setup Test Script" -ForegroundColor Green
Write-Host "Testing setup for project: $ProjectId" -ForegroundColor Yellow
Write-Host ""

# Function to test command availability
function Test-Command {
    param([string]$Command)
    try {
        Get-Command $Command -ErrorAction Stop | Out-Null
        return $true
    } catch {
        return $false
    }
}

# Function to run test with status
function Run-Test {
    param(
        [string]$TestName,
        [scriptblock]$TestCommand
    )
    
    Write-Host "Testing: $TestName" -ForegroundColor Cyan
    try {
        $result = & $TestCommand
        if ($LASTEXITCODE -eq 0 -or $result) {
            Write-Host "✅ PASS: $TestName" -ForegroundColor Green
            return $true
        } else {
            Write-Host "❌ FAIL: $TestName" -ForegroundColor Red
            return $false
        }
    } catch {
        Write-Host "❌ ERROR: $TestName - $($_.Exception.Message)" -ForegroundColor Red
        return $false
    }
    Write-Host ""
}

# Test 1: Check if required tools are installed
Write-Host "=== STEP 1: Tool Installation Check ===" -ForegroundColor Magenta

$gcloudInstalled = Run-Test "Google Cloud CLI" {
    Test-Command "gcloud"
}

$terraformInstalled = Run-Test "Terraform" {
    Test-Command "terraform"
}

if (-not $gcloudInstalled) {
    Write-Host "❌ Please install Google Cloud CLI: https://cloud.google.com/sdk/docs/install" -ForegroundColor Red
    exit 1
}

if (-not $terraformInstalled) {
    Write-Host "❌ Please install Terraform: https://www.terraform.io/downloads" -ForegroundColor Red
    exit 1
}

# Test 2: Check GCP Authentication
Write-Host "=== STEP 2: GCP Authentication Check ===" -ForegroundColor Magenta

$authTest = Run-Test "GCP Authentication" {
    $accounts = gcloud auth list --filter=status:ACTIVE --format="value(account)" 2>$null
    return $accounts.Count -gt 0
}

if (-not $authTest) {
    Write-Host "❌ Please authenticate with GCP:" -ForegroundColor Red
    Write-Host "   gcloud auth login" -ForegroundColor Yellow
    Write-Host "   gcloud auth application-default login" -ForegroundColor Yellow
    exit 1
}

# Test 3: Check Project Access
Write-Host "=== STEP 3: Project Access Check ===" -ForegroundColor Magenta

$projectTest = Run-Test "Project Access" {
    gcloud config set project $ProjectId 2>$null
    $project = gcloud projects describe $ProjectId --format="value(projectId)" 2>$null
    return $project -eq $ProjectId
}

if (-not $projectTest) {
    Write-Host "❌ Cannot access project: $ProjectId" -ForegroundColor Red
    Write-Host "   Please check project ID and permissions" -ForegroundColor Yellow
    exit 1
}

# Test 4: Check Billing
Write-Host "=== STEP 4: Billing Check ===" -ForegroundColor Magenta

$billingTest = Run-Test "Billing Enabled" {
    $billing = gcloud billing projects describe $ProjectId --format="value(billingEnabled)" 2>$null
    return $billing -eq "True"
}

if (-not $billingTest) {
    Write-Host "⚠️  Billing may not be enabled. Some services might not work." -ForegroundColor Yellow
    Write-Host "   Enable billing: https://console.cloud.google.com/billing" -ForegroundColor Yellow
}

# Test 5: Check Terraform Configuration
Write-Host "=== STEP 5: Terraform Configuration Check ===" -ForegroundColor Magenta

# Change to terraform directory
$terraformDir = Join-Path $PSScriptRoot "..\terraform"
if (Test-Path $terraformDir) {
    Set-Location $terraformDir
} else {
    Write-Host "❌ Terraform directory not found: $terraformDir" -ForegroundColor Red
    exit 1
}

$tfvarsTest = Run-Test "terraform.tfvars exists" {
    Test-Path "terraform.tfvars"
}

if (-not $tfvarsTest) {
    Write-Host "Creating terraform.tfvars from example..." -ForegroundColor Yellow
    if (Test-Path "terraform.tfvars.example") {
        Copy-Item "terraform.tfvars.example" "terraform.tfvars"
        (Get-Content "terraform.tfvars") -replace "your-gcp-project-id", $ProjectId | Set-Content "terraform.tfvars"
        Write-Host "✅ Created terraform.tfvars with project ID: $ProjectId" -ForegroundColor Green
    } else {
        Write-Host "❌ terraform.tfvars.example not found" -ForegroundColor Red
        exit 1
    }
}

# Test 6: Terraform Initialization
Write-Host "=== STEP 6: Terraform Initialization ===" -ForegroundColor Magenta

$initTest = Run-Test "Terraform Init" {
    terraform init -no-color 2>$null
    return $LASTEXITCODE -eq 0
}

if (-not $initTest) {
    Write-Host "❌ Terraform initialization failed" -ForegroundColor Red
    exit 1
}

# Test 7: Terraform Validation
Write-Host "=== STEP 7: Terraform Validation ===" -ForegroundColor Magenta

$validateTest = Run-Test "Terraform Validate" {
    terraform validate -no-color 2>$null
    return $LASTEXITCODE -eq 0
}

if (-not $validateTest) {
    Write-Host "❌ Terraform validation failed" -ForegroundColor Red
    Write-Host "Run 'terraform validate' to see detailed errors" -ForegroundColor Yellow
    exit 1
}

# Test 8: Terraform Plan (Dry Run)
Write-Host "=== STEP 8: Terraform Plan Test ===" -ForegroundColor Magenta

Write-Host "Running terraform plan (this may take a few minutes)..." -ForegroundColor Yellow
$planTest = Run-Test "Terraform Plan" {
    terraform plan -var-file="terraform.tfvars" -no-color -detailed-exitcode 2>$null
    # Exit code 2 means changes are planned (which is expected)
    return $LASTEXITCODE -eq 2 -or $LASTEXITCODE -eq 0
}

if (-not $planTest) {
    Write-Host "❌ Terraform plan failed" -ForegroundColor Red
    Write-Host "Run 'terraform plan -var-file=terraform.tfvars' to see detailed errors" -ForegroundColor Yellow
    exit 1
}

# Test 9: API Enablement Check
Write-Host "=== STEP 9: Required APIs Check ===" -ForegroundColor Magenta

$requiredApis = @(
    "aiplatform.googleapis.com",
    "firestore.googleapis.com", 
    "pubsub.googleapis.com",
    "bigquery.googleapis.com",
    "run.googleapis.com",
    "compute.googleapis.com"
)

$enabledApis = gcloud services list --enabled --format="value(name)" 2>$null

foreach ($api in $requiredApis) {
    $apiEnabled = $enabledApis -contains $api
    if ($apiEnabled) {
        Write-Host "✅ API Enabled: $api" -ForegroundColor Green
    } else {
        Write-Host "⚠️  API Not Enabled: $api" -ForegroundColor Yellow
    }
}

# Final Summary
Write-Host ""
Write-Host "=== SETUP TEST SUMMARY ===" -ForegroundColor Magenta
Write-Host "✅ All basic tests passed!" -ForegroundColor Green
Write-Host ""
Write-Host "Next Steps:" -ForegroundColor Cyan
Write-Host "1. Review the terraform plan output" -ForegroundColor White
Write-Host "2. Run: terraform apply -var-file=terraform.tfvars" -ForegroundColor Yellow
Write-Host "3. Monitor the deployment progress" -ForegroundColor White
Write-Host ""
Write-Host "🎉 Your setup is ready for deployment!" -ForegroundColor Green
