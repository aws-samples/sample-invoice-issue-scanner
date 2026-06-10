<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# IAM Permissions for Deployment

This document lists the AWS IAM permissions required for the person deploying the Invoice Management system.

---

## PoC Deployment (Recommended)

For proof-of-concept deployment by a trusted operator, attach a single managed policy:

| Policy | ARN |
|--------|-----|
| **AdministratorAccess** | `arn:aws:iam::aws:policy/AdministratorAccess` |

**Why AdministratorAccess for PoC:**

- Deploy scripts create IAM roles, VPC endpoints, CloudFront distributions, Aurora clusters, and EventBridge rules
- You'd need 6+ managed policies plus custom policies to cover all actions piecemeal
- `PowerUserAccess` is insufficient — it blocks `iam:CreateRole` and `iam:PassRole` which the Lambda deploy scripts require
- PoC environments are short-lived and operated by a single trusted deployer

**Attach to:** The IAM user or assumed role running the deploy scripts.

---

## Production Deployment (Least Privilege)

For production, scope permissions down to exactly what each deploy script requires. The deployer role should have **only** the following actions:

### RDS (Aurora)

Used by: `deploy_aurora.py`

```
rds:CreateDBCluster
rds:CreateDBInstance
rds:DescribeDBClusters
rds:DescribeDBInstances
rds:ModifyDBCluster
rds:DeleteDBCluster
rds:DeleteDBInstance
```

### Secrets Manager

Used by: `deploy_aurora.py`, seed scripts

```
secretsmanager:CreateSecret
secretsmanager:GetSecretValue
secretsmanager:DeleteSecret
secretsmanager:PutSecretValue
```

### EC2 (VPC, Security Groups, Endpoints)

Used by: `deploy_s3_inbox.py`, `deploy_lambda_api.py`

```
ec2:DescribeVpcs
ec2:DescribeSubnets
ec2:DescribeSecurityGroups
ec2:DescribeRouteTables
ec2:CreateSecurityGroup
ec2:AuthorizeSecurityGroupIngress
ec2:AuthorizeSecurityGroupEgress
ec2:RevokeSecurityGroupIngress
ec2:RevokeSecurityGroupEgress
ec2:CreateVpcEndpoint
ec2:DescribeVpcEndpoints
ec2:ModifyVpcEndpoint
ec2:DeleteVpcEndpoints
ec2:DeleteSecurityGroup
ec2:CreateTags
```

### Lambda

Used by: `deploy_s3_inbox.py`, `deploy_lambda_api.py`

```
lambda:CreateFunction
lambda:UpdateFunctionCode
lambda:UpdateFunctionConfiguration
lambda:GetFunction
lambda:GetFunctionConfiguration
lambda:DeleteFunction
lambda:PublishLayerVersion
lambda:GetLayerVersion
lambda:ListLayerVersions
lambda:DeleteLayerVersion
lambda:AddPermission
lambda:RemovePermission
```

### IAM (Role Management)

Used by: `deploy_s3_inbox.py`, `deploy_lambda_api.py`

```
iam:CreateRole
iam:GetRole
iam:DeleteRole
iam:AttachRolePolicy
iam:DetachRolePolicy
iam:PutRolePolicy
iam:GetRolePolicy
iam:ListRolePolicies
iam:ListAttachedRolePolicies
iam:DeleteRolePolicy
iam:PassRole
```

### S3

Used by: `deploy_s3_inbox.py`, `deploy_frontend.py`

```
s3:CreateBucket
s3:PutObject
s3:GetObject
s3:DeleteObject
s3:ListBucket
s3:DeleteBucket
s3:PutBucketPolicy
s3:GetBucketPolicy
s3:PutBucketCors
s3:PutBucketNotificationConfiguration
s3:PutBucketWebsite
s3:PutPublicAccessBlock
s3:ListObjectVersions
s3:DeleteObjects
```

### EventBridge

Used by: `deploy_s3_inbox.py`

```
events:PutRule
events:PutTargets
events:ListTargetsByRule
events:RemoveTargets
events:DeleteRule
events:DescribeRule
```

### API Gateway v2 (HTTP API)

Used by: `deploy_lambda_api.py`

```
apigatewayv2:CreateApi
apigatewayv2:GetApis
apigatewayv2:DeleteApi
apigatewayv2:CreateIntegration
apigatewayv2:CreateRoute
apigatewayv2:CreateStage
apigatewayv2:GetStages
```

### CloudFront

Used by: `deploy_frontend.py`

```
cloudfront:CreateDistribution
cloudfront:GetDistribution
cloudfront:GetDistributionConfig
cloudfront:UpdateDistribution
cloudfront:DeleteDistribution
cloudfront:CreateInvalidation
cloudfront:CreateOriginAccessControl
cloudfront:ListDistributions
```

### SSM Parameter Store

Used by: `sync_config.py`, all deploy scripts

```
ssm:PutParameter
ssm:GetParameter
ssm:GetParametersByPath
ssm:DeleteParameter
ssm:DeleteParameters
```

### Bedrock

Used by: Pipeline (via Lambda execution role), seed scripts

```
bedrock:InvokeModel
bedrock:InvokeModelWithResponseStream
```

### STS

Used by: Account ID lookups

```
sts:GetCallerIdentity
```

### CloudWatch Logs

Used by: Debugging, Lambda auto-creates log groups

```
logs:CreateLogGroup
logs:DescribeLogGroups
logs:FilterLogEvents
logs:GetLogEvents
```

---

## Resource Constraints (Production)

For production, add resource-level constraints to limit scope:

```json
{
  "Effect": "Allow",
  "Action": "s3:*",
  "Resource": [
    "arn:aws:s3:::inv-mgmt-*",
    "arn:aws:s3:::inv-mgmt-*/*"
  ]
}
```

```json
{
  "Effect": "Allow",
  "Action": "lambda:*",
  "Resource": "arn:aws:lambda:us-west-2:ACCOUNT_ID:function:inv-mgmt-*"
}
```

```json
{
  "Effect": "Allow",
  "Action": "iam:PassRole",
  "Resource": "arn:aws:iam::ACCOUNT_ID:role/inv-mgmt-*"
}
```

---

## Teardown Permissions

The `deploy/teardown_all.py` script requires all of the above **Delete/Remove** actions. If using a separate teardown role, ensure it has at minimum:

- `rds:DeleteDBCluster`, `rds:DeleteDBInstance`
- `lambda:DeleteFunction`, `lambda:DeleteLayerVersion`
- `s3:DeleteObject`, `s3:DeleteBucket`, `s3:ListObjectVersions`
- `ec2:DeleteVpcEndpoints`, `ec2:DeleteSecurityGroup`
- `events:RemoveTargets`, `events:DeleteRule`
- `apigatewayv2:DeleteApi`
- `cloudfront:UpdateDistribution`, `cloudfront:DeleteDistribution`
- `ssm:DeleteParameters`
- `iam:DeleteRole`, `iam:DetachRolePolicy`, `iam:DeleteRolePolicy`
- `secretsmanager:DeleteSecret`
