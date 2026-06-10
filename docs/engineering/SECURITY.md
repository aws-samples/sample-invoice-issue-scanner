<!-- Copyright Amazon.com, Inc. or its affiliates. All Rights Reserved. -->
<!-- SPDX-License-Identifier: MIT-0 -->

# Security Guidelines

> Per-service security posture, shared responsibility boundaries, and best-practice references.
>
> **AI Role Clarification:** This system uses AI to *flag* potential duplicate invoices for human review only. No automated payment decisions, approvals, or rejections are made by the AI. All recommendations require human validation before action.

---

## PoC Network Posture

This PoC has **no internet-facing endpoints**:

- All user access is **localhost-only** (React on :3000, API on :8000)
- Aurora's `PubliclyAccessible` flag enables direct TCP from the deployer's IP via a security-group allowlist — it does not expose the database to the open internet
- No API Gateway, CloudFront, or load balancer is deployed in PoC mode
- Production architecture diagrams in [ARCHITECTURE-1.md](ARCHITECTURE-1.md) show the *target* state, not current deployment

---

## Shared Responsibility Model

| Responsibility | AWS | Customer |
|---|---|---|
| Infrastructure security | Physical data centers, hypervisor, managed service engines | n/a |
| Network controls | VPC infrastructure, DNS, DDoS protection | Security group rules, NACLs, VPC endpoint config |
| Data encryption | Service-side encryption mechanisms | Key management, enabling encryption, rotation policy |
| Identity & access | IAM service, Cognito infrastructure | IAM policies, user management, least-privilege enforcement |
| Application security | n/a | Input validation, auth, secrets handling, code scanning |
| Compliance | SOC/ISO/FedRAMP for underlying services | Audit logging, data classification, regulatory controls |

---

## Per-Service Security Guidelines

| AWS Service | Security Guideline | Reference |
|---|---|---|
| **Amazon Aurora** | Encryption at rest (KMS), enforce SSL (`sslmode=require`), private subnet in production, Secrets Manager for credentials, automated backups | [Aurora Security](https://docs.aws.amazon.com/AmazonRDS/latest/AuroraUserGuide/UsingWithRDS.html) |
| **Amazon Bedrock** | IAM scoped to specific model ARNs, no customer data used for training, CloudTrail logging of all invocations, Amazon Bedrock Guardrails for content filtering | [Amazon Bedrock Security](https://docs.aws.amazon.com/bedrock/latest/userguide/security.html) |
| **AWS Lambda** | Least-privilege execution role, VPC attachment for DB access, environment variable encryption (KMS), 60s timeout to bound cost | [Lambda Security](https://docs.aws.amazon.com/lambda/latest/dg/lambda-security.html) |
| **Amazon S3** | Block Public Access enabled, SSE-S3 encryption at rest, bucket policy enforcing `aws:SecureTransport`, versioning for audit trail | [S3 Security](https://docs.aws.amazon.com/AmazonS3/latest/userguide/security.html) |
| **Amazon CloudFront** | HTTPS-only viewer policy, Origin Access Control (OAC) for S3, TLS 1.2+, security headers (CSP, HSTS) | [CloudFront Security](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/security.html) |
| **Amazon API Gateway** | Cognito JWT authorizer, throttling/rate limiting, CloudWatch access logging, WAF integration | [API Gateway Security](https://docs.aws.amazon.com/apigateway/latest/developerguide/security.html) |
| **Amazon EventBridge** | Resource-based policy restricting event bus access, encryption at rest (AWS-managed key) | [EventBridge Security](https://docs.aws.amazon.com/eventbridge/latest/userguide/eb-security.html) |
| **AWS Secrets Manager** | Automatic rotation (90-day schedule), IAM scoped to specific secret ARNs, CloudTrail logging | [Secrets Manager Security](https://docs.aws.amazon.com/secretsmanager/latest/userguide/security.html) |
| **Amazon Cognito** | MFA enforcement, strong password policy, token expiration settings, user pool groups for RBAC | [Cognito Security](https://docs.aws.amazon.com/cognito/latest/developerguide/security.html) |
| **Amazon VPC** | Private subnets for compute/data, VPC endpoints for AWS service access (no NAT required), Flow Logs for network monitoring | [VPC Security](https://docs.aws.amazon.com/vpc/latest/userguide/security.html) |

---

## Threat Model

| Threat | Impact | Mitigation | Residual Risk |
|---|---|---|---|
| **SQL injection via invoice data** | Data exfiltration, DB corruption | All queries use parameterized statements (`%s` placeholders); no string interpolation in SQL | Low — ORM-free but strictly parameterized |
| **Prompt injection via invoice descriptions** | Manipulated AI analysis | Input bounded by schema validation; output validated against JSON schema; AI is advisory only (human decides) | Low — worst case is a misleading similarity score that a human reviewer would catch |
| **Credential exposure** | Unauthorized AWS access | Secrets Manager for DB creds; env vars for demo login; `.gitignore` excludes all config files with ARNs/endpoints | Low — no secrets in source control |
| **Unauthorized API access** | Data leakage | PoC: localhost-only. Production: Amazon Cognito JWT + API Gateway authorizer | Medium (PoC) / Low (production) |
| **Denial of service (cost)** | Unexpected Amazon Bedrock charges | Pass 1 filters 90%+ before expensive LLM calls; Lambda timeout (60s); budget alarms | Low — cost bounded by architecture |
| **Data exfiltration via AI model** | Vendor/invoice data leaked to model training | Amazon Bedrock does not train on customer data; no data leaves the AWS account boundary | Low — contractual + technical guarantee |
| **XSS via AI-generated content** | Session hijack, UI manipulation | All AI output HTML-escaped before rendering (`dangerouslySetInnerHTML` pre-escapes `<`, `>`, `&`) | Low — defense-in-depth escaping |
| **Network interception** | Data in transit compromised | TLS everywhere: Aurora `sslmode=require`, HTTPS-only bucket policies, Amazon CloudFront TLS 1.2+, VPC endpoints (no public internet) | Low — no unencrypted channels |

---

## AI Security Controls

| Control | Implementation |
|---|---|
| **Human-in-the-loop** | All AI flags require human review before action. No automated decisions. |
| **Input handling** | Invoice descriptions are passed as structured data within XML-delimited prompt sections. Descriptions are bounded by length and schema validation at ingestion. |
| **Output validation** | Pass 2 (Judge) responses are validated against a JSON schema. Malformed responses are rejected and logged. |
| **Model access** | IAM policies scope `bedrock:InvokeModel` to the two specific models used (Amazon Titan Embeddings v2, Claude Sonnet). |
| **Audit trail** | All Amazon Bedrock API calls are logged via AWS CloudTrail. Similarity results are persisted in Amazon Aurora with timestamps. |
| **Cost controls** | Pass 1 (vector math) filters 90%+ of candidates before expensive LLM calls. Budget alarms on Amazon Bedrock spend. |
| **No training on customer data** | Amazon Bedrock does not use customer inputs/outputs to train foundation models. |

---

## Data Classification

| Data Type | Classification | Storage | Encryption |
|---|---|---|---|
| Invoice amounts, vendor details, site addresses | Confidential | Aurora PostgreSQL | At rest (KMS), in transit (TLS) |
| Embedding vectors | Internal | Aurora PostgreSQL (pgvector) | At rest (KMS), in transit (TLS) |
| AI similarity scores and analysis | Internal | Aurora PostgreSQL | At rest (KMS), in transit (TLS) |
| Pipeline metrics, batch stats | Internal | CloudWatch Logs | At rest (AWS-managed), in transit (TLS) |
| Static UI assets | Public | S3 + CloudFront | In transit (HTTPS) |

---

## PoC vs. Production Security Gaps

| Area | PoC (current) | Production (required) |
|---|---|---|
| Authentication | Hardcoded demo credentials (localhost only) | Amazon Cognito with MFA |
| Network | Localhost + SG-locked Aurora | Private VPC, no public endpoints |
| IAM | AdministratorAccess for deployer | Least-privilege scoped policies |
| Secrets rotation | Manual | Automated (90-day via Secrets Manager) |
| Logging | Console output | CloudTrail + CloudWatch + S3 access logs |
| WAF | None (no public endpoints) | AWS WAF on API Gateway + CloudFront |

These gaps are intentional for rapid PoC iteration and are addressed in [PRODUCTION.md](PRODUCTION.md).
