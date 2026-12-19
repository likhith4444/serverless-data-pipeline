# Serverless Data Processing Pipeline

[![CI](https://github.com/likhith4444/serverless-data-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/likhith4444/serverless-data-pipeline/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![AWS Lambda](https://img.shields.io/badge/AWS-Lambda-FF9900?logo=awslambda&logoColor=white)
![DynamoDB](https://img.shields.io/badge/AWS-DynamoDB-4053D6?logo=amazondynamodb&logoColor=white)
![Terraform](https://img.shields.io/badge/IaC-Terraform-7B42BC?logo=terraform&logoColor=white)

An event-driven pipeline on AWS that ingests order data as CSV files, validates and transforms each row, stores clean records in DynamoDB, keeps real-time daily aggregates, and exposes everything through a REST API. All infrastructure is defined in Terraform, and CI runs on GitHub Actions.

## Architecture

```mermaid
flowchart LR
    Client([Client]) -->|POST /uploads| APIGW[API Gateway<br/>HTTP API]
    APIGW --> API[API Lambda]
    API -->|pre-signed URL| Client
    Client -->|PUT CSV| S3[(S3<br/>raw/)]
    S3 -->|ObjectCreated event| PROC[Processor Lambda]
    PROC -->|valid rows<br/>conditional put| ORD[(DynamoDB<br/>orders)]
    PROC -->|atomic ADD| STATS[(DynamoDB<br/>daily-stats)]
    PROC -->|rejected rows + reason| Q[(S3<br/>quarantine/)]
    PROC -. failed after retries .-> DLQ[[SQS DLQ]]
    Client -->|GET /orders/:id<br/>GET /stats/:date| APIGW
    API --> ORD
    API --> STATS
    DLQ --> CW[CloudWatch Alarms → SNS]
```

**Flow**

1. A client calls `POST /uploads` and gets a short-lived **pre-signed S3 URL**. Files go straight to S3, so the API never handles large payloads.
2. The upload lands in `raw/` and triggers the **processor Lambda**.
3. The processor streams the CSV row by row. Each row is validated (dates, numbers, status values) and normalised (prices rounded to cents, totals computed).
4. Valid orders are written to DynamoDB with a **conditional write**, which makes processing **idempotent**. S3 retries or duplicate uploads never create duplicate orders or double-count revenue.
5. Daily totals (order count, units, revenue) are updated with DynamoDB's atomic `ADD`, so concurrent files don't race each other.
6. Invalid rows are written to `quarantine/` along with the line number and the reason, so no data is silently dropped.
7. If a file still fails after Lambda's retries, the event goes to an **SQS dead-letter queue** and a **CloudWatch alarm** fires.

## Engineering Highlights

| Concern | How it's handled |
|---|---|
| **Idempotency** | `attribute_not_exists(order_id)` conditional writes; aggregates are only updated for new orders |
| **Concurrency** | Atomic `UpdateItem ADD` counters, with no read-modify-write races |
| **Data quality** | Per-row validation; bad rows are quarantined with reasons instead of failing the whole file |
| **Security** | Separate least-privilege IAM role per Lambda, scoped to S3 prefixes; private encrypted bucket; filename validation on uploads; OIDC deploys with no stored AWS keys |
| **Reliability** | Async retries → DLQ, point-in-time recovery on tables, versioned bucket |
| **Observability** | Structured JSON logs, X-Ray tracing, API access logs, alarms for Lambda errors / DLQ depth / API 5xx |
| **Cost** | Fully serverless and pay-per-request; ARM64 (Graviton) Lambdas; S3 lifecycle tiering and expiry |

## Tech Stack

- **Compute:** AWS Lambda (Python 3.12, arm64)
- **API:** Amazon API Gateway (HTTP API)
- **Storage:** Amazon S3, Amazon DynamoDB (on-demand, GSI for customer lookups)
- **Messaging / Ops:** Amazon SQS (DLQ), CloudWatch, SNS, X-Ray
- **IaC:** Terraform
- **CI/CD:** GitHub Actions (lint, test, `terraform validate`, OIDC deploy)
- **Testing:** pytest + moto (in-memory AWS mocks), 98% coverage

## Project Structure

```
.
├── src/pipeline/
│   ├── processor.py     # S3-triggered Lambda: validate → store → aggregate → quarantine
│   ├── api.py           # API Gateway Lambda: uploads, order lookup, daily stats
│   ├── validation.py    # Row parsing and validation rules
│   ├── repository.py    # DynamoDB access (idempotent writes, atomic counters)
│   └── config.py        # Settings from environment variables
├── tests/               # pytest suite using moto to mock S3 and DynamoDB
├── infra/               # Terraform: S3, DynamoDB, Lambda, API Gateway, IAM, SQS, alarms
├── sample-data/         # Example CSV with both valid and invalid rows
└── .github/workflows/   # CI and manual deploy pipelines
```

## Getting Started

### Run the tests locally (no AWS account needed)

```bash
python -m venv .venv && source .venv/bin/activate
make install
make test
```

### Deploy to AWS

Requires Terraform ≥ 1.6 and AWS credentials configured.

```bash
make deploy
# or: terraform -chdir=infra apply -var="environment=dev" -var="alarm_email=you@example.com"
```

Terraform prints the `api_url` when it finishes.

### Try it out

```bash
API=$(terraform -chdir=infra output -raw api_url)

# 1. Ask for an upload URL
UPLOAD=$(curl -s -X POST "$API/uploads" -d '{"filename":"orders.csv"}')
URL=$(echo "$UPLOAD" | jq -r .upload_url)

# 2. Upload the sample file straight to S3
curl -s -X PUT -H "Content-Type: text/csv" --upload-file sample-data/orders_sample.csv "$URL"

# 3. A few seconds later, query the results
curl -s "$API/orders/ORD-1004" | jq
curl -s "$API/stats/2026-11-29" | jq
```

The sample file has 10 rows: 7 get processed and 3 (a bad date, a zero quantity and a non-numeric price) go to `quarantine/` with their reasons.

### Tear down

```bash
make destroy
```

## API Reference

| Method | Path | Description | Response |
|---|---|---|---|
| `POST` | `/uploads` | Body `{"filename": "x.csv"}`. Returns a pre-signed PUT URL (15 min) | `201` |
| `GET` | `/orders/{orderId}` | A single processed order | `200` / `404` |
| `GET` | `/stats/{date}` | Daily aggregates for `YYYY-MM-DD` | `200` / `400` |

Example `GET /stats/2026-11-29`:

```json
{ "order_date": "2026-11-29", "order_count": 3, "units_sold": 5, "revenue": 420.0 }
```

## CSV Format

| Column | Required | Rules |
|---|---|---|
| `order_id` | ✅ | Unique key |
| `customer_id` | ✅ | |
| `order_date` | ✅ | `YYYY-MM-DD` |
| `product` | ✅ | |
| `quantity` | ✅ | Positive integer |
| `unit_price` | ✅ | Non-negative number, rounded to cents |
| `status` | | `PLACED` (default), `SHIPPED`, `DELIVERED`, `CANCELLED` |

## Roadmap

- [ ] Step Functions orchestration for very large files (chunked processing)
- [ ] Athena / Glue catalog over the raw zone for ad-hoc SQL
- [ ] Cognito or API-key auth on the HTTP API
- [ ] React dashboard for daily revenue

## License

MIT
