param(
    [string]$Region = "us-east-1",
    [string]$FunctionName = "shaadi-solver-direct",
    [string]$ApiName = "shaadi-solver-direct-api",
    [string]$RoleName = "shaadi-solver-direct-role"
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$DistDir = Join-Path $RepoRoot "dist"
$BuildDir = Join-Path $DistDir "lambda_pkg"
$ZipPath = Join-Path $DistDir "shaadi_solver_lambda.zip"

Write-Host "1. Packaging src/shadhi_solver + pydantic (Python 3.12 x86_64)..."
if (Test-Path $BuildDir) { Remove-Item -Recurse -Force $BuildDir }
if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
New-Item -ItemType Directory -Force -Path $BuildDir | Out-Null

python -m pip install `
    --platform manylinux2014_x86_64 `
    --target $BuildDir `
    --implementation cp `
    --python-version 3.12 `
    --only-binary=:all: `
    --upgrade pydantic | Out-Null

Copy-Item -Recurse -Force (Join-Path $RepoRoot "src\shadhi_solver") (Join-Path $BuildDir "shadhi_solver")
Compress-Archive -Path (Join-Path $BuildDir "*") -DestinationPath $ZipPath -Force
Write-Host "   Created package: $ZipPath"

Write-Host "2. Ensuring IAM execution role '$RoleName'..."
$AccountId = (aws sts get-caller-identity --query "Account" --output text).Trim()
$RoleArn = "arn:aws:iam::${AccountId}:role/${RoleName}"

$RoleExists = $true
try {
    aws iam get-role --role-name $RoleName | Out-Null
} catch {
    $RoleExists = $false
}

if (-not $RoleExists) {
    $TrustPolicy = '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}'
    aws iam create-role --role-name $RoleName --assume-role-policy-document $TrustPolicy | Out-Null
    aws iam attach-role-policy --role-name $RoleName --policy-arn "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole" | Out-Null
    Write-Host "   Waiting 10s for IAM role propagation..."
    Start-Sleep -Seconds 10
}

Write-Host "3. Deploying Lambda '$FunctionName' directly via ZIP (no S3 required)..."
$LambdaExists = $true
try {
    aws lambda get-function --function-name $FunctionName --region $Region | Out-Null
} catch {
    $LambdaExists = $false
}

if ($LambdaExists) {
    aws lambda update-function-code `
        --function-name $FunctionName `
        --zip-file "fileb://$ZipPath" `
        --region $Region | Out-Null
    aws lambda wait function-updated --function-name $FunctionName --region $Region
    aws lambda update-function-configuration `
        --function-name $FunctionName `
        --runtime python3.12 `
        --handler shadhi_solver.handler.lambda_handler `
        --memory-size 512 `
        --timeout 30 `
        --region $Region | Out-Null
} else {
    aws lambda create-function `
        --function-name $FunctionName `
        --runtime python3.12 `
        --role $RoleArn `
        --handler shadhi_solver.handler.lambda_handler `
        --zip-file "fileb://$ZipPath" `
        --memory-size 512 `
        --timeout 30 `
        --architectures x86_64 `
        --region $Region | Out-Null
    aws lambda wait function-active --function-name $FunctionName --region $Region
}

$LambdaArn = (aws lambda get-function --function-name $FunctionName --region $Region --query "Configuration.FunctionArn" --output text).Trim()

Write-Host "4. Configuring HTTP API Gateway '$ApiName' (POST /solve & GET /health)..."
$ExistingApiId = (aws apigatewayv2 get-apis --region $Region --query "Items[?Name=='$ApiName'].ApiId | [0]" --output text).Trim()

if (-not $ExistingApiId -or $ExistingApiId -eq "None") {
    $CorsJson = '{"AllowOrigins":["*"],"AllowMethods":["GET","POST","OPTIONS"],"AllowHeaders":["Content-Type","Authorization"]}'
    $ExistingApiId = (aws apigatewayv2 create-api `
        --name $ApiName `
        --protocol-type HTTP `
        --cors-configuration $CorsJson `
        --region $Region `
        --query "ApiId" --output text).Trim()
}

$IntegrationId = (aws apigatewayv2 get-integrations --api-id $ExistingApiId --region $Region --query "Items[0].IntegrationId" --output text).Trim()
if (-not $IntegrationId -or $IntegrationId -eq "None") {
    $IntegrationId = (aws apigatewayv2 create-integration `
        --api-id $ExistingApiId `
        --integration-type AWS_PROXY `
        --integration-uri $LambdaArn `
        --payload-format-version 2.0 `
        --region $Region `
        --query "IntegrationId" --output text).Trim()
}

$ExistingRoutes = aws apigatewayv2 get-routes --api-id $ExistingApiId --region $Region --query "Items[].RouteKey" --output text
foreach ($RouteKey in @("POST /solve", "GET /health")) {
    if ($ExistingRoutes -notmatch [regex]::Escape($RouteKey)) {
        aws apigatewayv2 create-route `
            --api-id $ExistingApiId `
            --route-key $RouteKey `
            --target "integrations/$IntegrationId" `
            --region $Region | Out-Null
    }
}

$StageExists = $true
try {
    aws apigatewayv2 get-stage --api-id $ExistingApiId --stage-name '$default' --region $Region | Out-Null
} catch {
    $StageExists = $false
}

$DefaultRouteSettings = '{"ThrottlingRateLimit":20,"ThrottlingBurstLimit":40}'
if (-not $StageExists) {
    aws apigatewayv2 create-stage `
        --api-id $ExistingApiId `
        --stage-name '$default' `
        --auto-deploy `
        --default-route-settings $DefaultRouteSettings `
        --region $Region | Out-Null
} else {
    aws apigatewayv2 update-stage `
        --api-id $ExistingApiId `
        --stage-name '$default' `
        --auto-deploy `
        --default-route-settings $DefaultRouteSettings `
        --region $Region | Out-Null
}

try {
    aws lambda add-permission `
        --function-name $FunctionName `
        --statement-id "apigw-invoke-$ExistingApiId" `
        --action lambda:InvokeFunction `
        --principal apigateway.amazonaws.com `
        --source-arn "arn:aws:execute-api:${Region}:${AccountId}:${ExistingApiId}/*/*" `
        --region $Region | Out-Null
} catch {
    # Permission already exists
}

$Endpoint = "https://${ExistingApiId}.execute-api.${Region}.amazonaws.com"
Write-Host ""
Write-Host "Deployment complete!"
Write-Host "ApiEndpoint: $Endpoint"
Write-Host "HealthCheck: $Endpoint/health"
Write-Host "SolveRoute:  $Endpoint/solve"
