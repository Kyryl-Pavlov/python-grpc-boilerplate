# CI/CD and Deployment

## Workflows

Three separate GitHub Actions workflow files in `.github/workflows/`:

| File | Trigger | Purpose |
|---|---|---|
| `ci.yml` | Every push and pull request | Lint, unit/integration tests, e2e tests |
| `deploy-dev.yml` | Manual (or `push: branches: [develop]`) | Deploy to the `dev` environment |
| `deploy-prod.yml` | Manual only | Deploy to the `production` environment |

Dev and prod workflows are intentionally separate files — no branch conditionals. Each file has exactly one purpose. They are structurally identical; differences are the image tag (`develop` vs `main`) and the `environment:` value.

## CI workflow (`ci.yml`)

Three parallel jobs:

```
lint ──────────────────────── ruff format --check + ruff check
test ──────────────────────── pytest unit + integration (SQLite, no Docker)
e2e  ── docker-compose.ci.yml up ── pytest e2e ── docker-compose.ci.yml down
```

The `test` job uses SQLite in-memory and needs no Docker. The `e2e` job spins up the CI stack (`.env.ci` — committed, fake credentials only; LocalStack for S3 and SQS).

## Deploy workflow job graph

```
build  (all images built in parallel to ECR)
  │
  ├── migrate  (runs ALL migrations before any service is touched)
  │     │           ↑ approval gate on prod
  │     ├── deploy          (ECS services, in tier order)
  │     └── deploy-workers  (Lambda workers, parallel with services)
```

### 1. Build

All Docker images are built in parallel and pushed to ECR:

- `services/app/Dockerfile` → ECR app repo (`<tag>: develop` or `main`)
- `lambda/Dockerfile.lambda` → ECR worker repo

**Lambda build flags** (must be present — do not remove):

```yaml
--platform linux/amd64    # Lambda runs on x86_64
--provenance=false         # prevents multi-arch manifest that breaks Lambda
```

### 2. Migrate

Runs ALL service migrations as one-off ECS Fargate tasks before any service is touched. If any migration fails, the entire pipeline stops. Schema is always ahead of code.

The `prod` migrate job has a GitHub environment approval gate — approving it unlocks `deploy` and `deploy-workers` for the same run.

### 3. Deploy (services)

ECS services are updated in tier order within the job:

```
Tier 1: core services (app)
Tier 2: dependents (future microservices that depend on app)
```

Each update registers a new task definition revision with the new image URI and calls `ecs update-service --force-new-deployment`.

### 4. Deploy Workers

Lambda workers are updated in parallel with the service deploy:

```bash
aws lambda update-function-code \
  --function-name $LAMBDA_FUNCTION_NAME \
  --image-uri $ECR_WORKER_URI:$TAG
```

## GitHub configuration

### Required secret (repository-level)

| Name | How to get it |
|---|---|
| `AWS_ROLE_ARN` | `terraform output github_actions_role_arn` |

Authentication uses OIDC (no long-lived AWS credentials stored in GitHub). The trust policy is scoped to the specific repo and `main`/`develop` branches.

### Required variables (per environment: `dev` / `production`)

| Name | How to get it |
|---|---|
| `ECS_CLUSTER` | `terraform output ecs_cluster_name` |
| `ECS_SERVICE` | `terraform output ecs_service_name` |
| `APP_TASK_FAMILY` | `terraform output app_task_family` |
| `VPC_SUBNETS` | `terraform output vpc_private_subnet_ids` |
| `VPC_SECURITY_GROUPS` | `terraform output ecs_task_security_group_id` |
| `LAMBDA_FUNCTION_NAME` | `terraform output lambda_function_name` |

## CI stack (`.env.ci`)

The CI stack uses `.env.ci` (committed to the repo — contains only fake test credentials). It sets `FLASK_ENV=production` to test the production code path. LocalStack provides S3, SQS, and CloudWatch Logs. No real AWS credentials are needed.

## Backward-compatible migrations rule

During a rolling ECS update, old and new task instances run simultaneously against the same database. Every migration must be backward-compatible with the currently-deployed code.

| Safe | Unsafe |
|---|---|
| Add a nullable column | Drop a column the old code still reads |
| Add an index | Rename a column |
| Add a new table | Change a column type non-compatibly |

For breaking changes, use a two-phase approach:

1. First deploy: add the new column (old code ignores it).
2. Second deploy: remove the old column once all instances run the new code.

## Triggering deploys

### Dev (automatic on merge, or manual)

To enable automatic deploys on merge to `develop`, change the trigger in `deploy-dev.yml`:

```yaml
on:
  push:
    branches: [develop]
```

To trigger manually: Actions → `deploy-dev` → Run workflow.

### Prod (manual only)

Actions → `deploy-prod` → Run workflow → Approve the `migrate` job gate → `deploy` and `deploy-workers` run automatically.

## Adding a new microservice to CI/CD

1. Add a build step in `deploy-dev.yml` and `deploy-prod.yml`:
   ```yaml
   - name: Build payments service
     run: |
       docker build \
         --platform linux/amd64 \
         --provenance=false \
         -t $ECR_PAYMENTS_URI:$TAG \
         -f services/payments/Dockerfile .
   ```
2. Add a `run_migration` call in the `migrate` jobs if it has its own DB.
3. Add a `deploy` step at the correct tier.
4. Add its ECR repo and ECS service to Terraform.
5. Output the new GitHub environment vars from `terraform output`.
