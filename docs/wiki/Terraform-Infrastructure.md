# Terraform Infrastructure

All AWS infrastructure is declared in `terraform/`. Terraform is an **infra-owner operation** — run manually when provisioning or changing infrastructure. The CI/CD pipeline handles all ongoing app deployments.

## Module structure

```
terraform/
├── bootstrap/            # One-time: creates S3 state bucket + DynamoDB lock table
├── environments/
│   ├── dev.tfvars        # Small sizes, no HTTPS, relaxed WAF
│   └── prod.tfvars       # Multi-AZ RDS, deletion protection, HTTPS, 2 ECS tasks
├── modules/
│   ├── networking        # VPC, subnets, NAT gateway, 5 security groups, VPC flow logs
│   ├── ecr               # ECR repos; scan on push; keep last 10 images
│   ├── iam               # ECS task execution role, task role, Lambda role, GitHub OIDC
│   ├── rds               # PostgreSQL 16 encrypted; DATABASE_URL in Secrets Manager
│   ├── elasticache       # Redis 7 replication group; TLS encrypted
│   ├── s3                # Media bucket; public access blocked; HTTPS-only policy
│   ├── sqs               # events queue + DLQ; SSE; redrive after 3 failures
│   ├── alb               # ALB; HTTP→HTTPS redirect; TLS 1.3; gRPC target group
│   ├── waf               # OWASP Top 10, bad inputs, SQLi, per-IP rate limit
│   ├── ecs               # Fargate cluster; task def with Secrets Manager injection
│   └── lambda            # Container image function in VPC; SQS event source mapping
├── main.tf               # Wires all modules; creates JWT + Flask secrets
├── variables.tf          # All inputs (sizes, flags, image URIs, GitHub org/repo)
├── outputs.tf            # All values needed for GitHub environment vars
└── versions.tf           # AWS ~> 5.0, random ~> 3.0; partial S3 backend
```

## State management

State is stored in S3 with DynamoDB locking. The bootstrap module creates these with local state — the only exception to "never use local state".

`backend.hcl` (gitignored — fill in after bootstrap):

```hcl
bucket         = "myorg-python-grpc-boilerplate-tfstate"
key            = "terraform.tfstate"
region         = "us-east-1"
dynamodb_table = "terraform-lock"
```

## Bootstrap and first deploy

```bash
# 1. Create state infrastructure (once per AWS account)
cd terraform/bootstrap
terraform init
terraform apply -var="bucket_name=myorg-python-grpc-boilerplate-tfstate"
# Copy outputs → fill in backend.hcl and environments/*.tfvars

# 2. Init main module
cd ../
terraform init -backend-config=backend.hcl

# 3. Create ECR repos first (images must exist before ECS/Lambda can be created)
terraform apply -target=module.ecr -var-file=environments/dev.tfvars

# 4. Push initial images to ECR, then set app_image and worker_image in dev.tfvars

# 5. Full apply
terraform apply -var-file=environments/dev.tfvars

# 6. Populate GitHub environment vars
terraform output
```

## Modules in detail

### networking

- VPC with public and private subnets (multi-AZ in prod)
- NAT gateway for outbound internet access from private subnets
- 5 security groups: ALB, ECS tasks, Lambda, RDS, Redis
- VPC flow logs for network traffic auditing

### ecr

- Two ECR repositories: `app` and `worker`
- Image scan on push enabled
- Lifecycle policy: keep last 10 images

### iam

| Role | Principal | Key permissions |
|---|---|---|
| `ecs-task-execution` | ECS agent | ECR pull, CloudWatch logs, read specific Secrets Manager ARNs |
| `ecs-task` | Flask app container | S3 read/write (media bucket), SQS send, CloudWatch logs |
| `lambda` | Lambda service | SQS consume + delete, S3 read/write, Secrets Manager read, VPC networking |
| `github-actions` | GitHub OIDC | ECR push, ECS update, Lambda update, register task def, S3 state R/W, DynamoDB lock |

GitHub Actions uses OIDC — no long-lived AWS credentials stored in GitHub. Trust policy scoped to the specific repo and `main`/`develop` branches only.

### rds

- PostgreSQL 16, encrypted at rest
- `DATABASE_URL` stored in AWS Secrets Manager (injected into ECS containers at startup)
- `recovery_window_in_days = 7` — never set to 0 in committed code

### elasticache

- Redis 7 replication group
- `transit_encryption_enabled = true` — output URL uses `rediss://` (double-s)
- Private subnet only — accessible via security group, not public internet

### s3

- Media upload bucket
- Public access blocked at bucket and account level
- HTTPS-only bucket policy (denies non-SSL requests)

### sqs

- Events queue + dead-letter queue
- SSE (server-side encryption)
- Redrive policy: move to DLQ after 3 receive failures

### alb

- Application Load Balancer
- HTTP → HTTPS redirect (port 80 → 443)
- TLS 1.3 policy, `drop_invalid_header_fields = true`
- gRPC target group: `protocol_version = "GRPC"` when `certificate_arn` is set

**Dev note:** `dev.tfvars` sets `certificate_arn = ""` (no HTTPS). The target group falls back to `HTTP1` — the ALB health check will never pass and no real traffic reaches ECS via the dev ALB. Dev gRPC testing goes through `aws ecs execute-command` port-forwarding or direct VPC access.

### waf

- AWS WAF v2 attached to the ALB
- Rules: OWASP Top 10, bad inputs, SQLi, per-IP rate limit
- CloudWatch log group `aws-waf-logs-{prefix}`, 90-day retention

### ecs

- Fargate cluster
- Task definition with `secrets` field pulling from Secrets Manager at startup (not environment variables — the ECS agent fetches them)
- Service with `ignore_changes = [task_definition, desired_count]` (CI/CD manages these)

### lambda

- Container image function running in the VPC
- SQS event source mapping (polls the events queue)
- `ignore_changes = [image_uri]` (CI/CD manages this)

## Secrets management

All sensitive values are generated by Terraform and stored in AWS Secrets Manager:

| Secret | How generated |
|---|---|
| `DATABASE_URL` | Constructed from RDS endpoint + random password |
| `JWT_SECRET_KEY` | 64-char random string |
| `SECRET_KEY` (Flask) | 64-char random string |

The app reads them as plain environment variables — no Secrets Manager SDK calls needed in app code. The ECS task execution role has permission to read only the specific secret ARNs for this application.

## Security group rules

| From | To | Port | Protocol |
|---|---|---|---|
| Internet | ALB | 80, 443 | TCP |
| ALB | ECS tasks | 50051 (gRPC) | TCP |
| ECS tasks | RDS | 5432 | TCP |
| ECS tasks | Redis | 6379 | TCP |
| ECS tasks | Internet | 443 | TCP (ECR, Secrets Manager, CloudWatch) |
| Lambda | RDS | 5432 | TCP |
| Lambda | Redis | 6379 | TCP |
| Lambda | Internet | 443 | TCP (AWS APIs) |

ECS tasks and Lambda have no inbound rules from the internet. RDS and Redis have no outbound rules.

## Lifecycle rules

| Resource | Rule | Reason |
|---|---|---|
| `aws_ecs_service` | `ignore_changes = [task_definition, desired_count]` | CI/CD manages these after initial deploy |
| `aws_lambda_function` | `ignore_changes = [image_uri]` | CI/CD manages this |
| State S3 bucket (bootstrap) | `prevent_destroy = true` | Protects state from accidental deletion |
| DynamoDB lock table (bootstrap) | `prevent_destroy = true` | Same |

## Environment differences

| Setting | dev | prod |
|---|---|---|
| RDS instance | `db.t3.micro` | `db.t3.small` (Multi-AZ) |
| ECS desired count | 1 | 2 |
| `certificate_arn` | `""` (HTTP only) | Required (enables TLS + gRPC routing) |
| Deletion protection (RDS) | `false` | `true` |
| WAF rate limit | Relaxed | Strict |

## Outputs (used for GitHub env vars)

After `terraform apply`, run `terraform output` to get all values labelled for direct copy-paste into GitHub environment settings:

```bash
terraform output github_actions_role_arn
terraform output ecs_cluster_name
terraform output ecs_service_name
terraform output app_task_family
terraform output vpc_private_subnet_ids
terraform output ecs_task_security_group_id
terraform output lambda_function_name
```
