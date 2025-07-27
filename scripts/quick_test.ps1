# Quick Terraform Test Script
param(
    [Parameter(Mandatory=$true)]
    [string]$ProjectId
)

Write-Host "🔧 Quick Terraform Test for City Pulse" -ForegroundColor Green
Write-Host "Project: $ProjectId" -ForegroundColor Yellow

# Navigate to terraform directory
$currentDir = Get-Location
$terraformDir = Join-Path $currentDir "terraform"

# Check if we're already in the right directory
if (Test-Path "main.tf") {
    Write-Host "Already in terraform directory" -ForegroundColor Green
    $terraformDir = $currentDir
} elseif (Test-Path $terraformDir) {
    Write-Host "Navigating to terraform directory: $terraformDir" -ForegroundColor Yellow
    Set-Location $terraformDir
} else {
    # Try going up one level and then to terraform
    $parentDir = Split-Path $currentDir -Parent
    $terraformDir = Join-Path $parentDir "terraform"
    if (Test-Path $terraformDir) {
        Write-Host "Found terraform directory at: $terraformDir" -ForegroundColor Yellow
        Set-Location $terraformDir
    } else {
        Write-Host "❌ Cannot find terraform directory with .tf files" -ForegroundColor Red
        Write-Host "Current directory: $currentDir" -ForegroundColor Yellow
        Write-Host "Please run this script from the project root or terraform directory" -ForegroundColor Yellow
        exit 1
    }
}

Write-Host "`n=== Testing Terraform Configuration ===" -ForegroundColor Magenta

# Test 1: Validate
Write-Host "1. Validating Terraform configuration..." -ForegroundColor Cyan
terraform validate
if ($LASTEXITCODE -eq 0) {
    Write-Host "✅ Terraform validation passed!" -ForegroundColor Green
} else {
    Write-Host "❌ Terraform validation failed!" -ForegroundColor Red
    exit 1
}

# Test 2: Format check
Write-Host "`n2. Checking Terraform formatting..." -ForegroundColor Cyan
terraform fmt -check
if ($LASTEXITCODE -eq 0) {
    Write-Host "✅ Terraform formatting is correct!" -ForegroundColor Green
} else {
    Write-Host "⚠️ Terraform formatting issues found. Running 'terraform fmt' to fix..." -ForegroundColor Yellow
    terraform fmt
    Write-Host "✅ Terraform formatting fixed!" -ForegroundColor Green
}

# Test 3: Plan
Write-Host "`n3. Running Terraform plan..." -ForegroundColor Cyan
terraform plan -var="project_id=$ProjectId" -out=tfplan
if ($LASTEXITCODE -eq 0) {
    Write-Host "✅ Terraform plan completed successfully!" -ForegroundColor Green
} else {
    Write-Host "❌ Terraform plan failed!" -ForegroundColor Red
    exit 1
}

Write-Host "`n🎉 All tests passed! Your Terraform configuration is ready." -ForegroundColor Green
Write-Host "`nNext steps:" -ForegroundColor Cyan
Write-Host "1. Review the plan: terraform show tfplan" -ForegroundColor White
Write-Host "2. Apply the infrastructure: terraform apply tfplan" -ForegroundColor Yellow
Write-Host "3. Check outputs: terraform output" -ForegroundColor White
