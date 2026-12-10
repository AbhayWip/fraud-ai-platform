# AWS deployment reference

The supplied Docker image can be deployed to Amazon ECS on Fargate behind an Application Load Balancer.
Recommended production components:
- ECR for the API and MCP container images.
- ECS Fargate services for API and MCP (private subnets for MCP).
- ALB exposing only the FastAPI service.
- RDS PostgreSQL instead of the demo SQLite file.
- Secrets Manager for credentials; CloudWatch Logs and alarms for operations.
- S3 for versioned rule catalogue artifacts if rule governance requires it.

The Terraform starter in this folder provisions an ECR repository only. Network, ECS, ALB,
RDS and IAM should be supplied from the institution's approved landing zone modules.
