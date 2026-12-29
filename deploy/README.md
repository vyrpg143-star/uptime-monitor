# Run it on AWS

Terraform files that run the same image on AWS, with a managed database.

> **This costs money from the moment you create it.** About $0.09 per hour, or $64 per month.
> [Remove it](#remove-everything) when you finish.

## What it creates

```mermaid
flowchart LR
    You -->|your address only| ALB[Load balancer] --> Web[web]
    Web --> RDS[(RDS MySQL)]
    Checker[checker] --> RDS
    Checker --> Sites[Websites]
    ECR -.->|image| Web
    ECR -.->|image| Checker
```

| In Docker Compose | On AWS | About, per month |
|---|---|---|
| `web`, `checker` | Two ECS Fargate services | $18 |
| `init-db` | Runs before `web`, in the same task | Included |
| `db` | RDS MySQL (`db.t4g.micro`) | $14 |
| Port 8000 | Application Load Balancer | $17 |
| `.env` | Secrets Manager | Less than $1 |
| | Four public addresses | $15 |

These are us-east-1 list prices without tax. Check them with the
[AWS calculator](https://calculator.aws/), and set a budget alert first.

## Create it

You need Terraform 1.11 or newer, Docker, the AWS CLI, and a login that can create all of this.

1. In this folder, create `terraform.tfvars`. Find your address at <https://checkip.amazonaws.com>. The
   tag is the ID of a commit whose pipeline has passed.

   ```
   allowed_cidr = "203.0.113.7/32"
   image_tag    = "FULL_COMMIT_ID"
   ```

2. Create only the image storage, because the containers cannot start without an image:

   ```
   terraform init
   terraform apply -target=aws_ecr_repository.app
   ```

3. Copy the tested image from GitHub to AWS:

   ```
   TAG=FULL_COMMIT_ID
   REPO=$(terraform output -raw ecr_repository)
   aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin "${REPO%%/*}"
   docker pull --platform linux/amd64 "ghcr.io/vyrpg143-star/uptime-monitor:$TAG"
   docker tag "ghcr.io/vyrpg143-star/uptime-monitor:$TAG" "$REPO:$TAG"
   docker push "$REPO:$TAG"
   ```

   If `docker pull` answers `denied`, the image is private: run `docker login ghcr.io` first.

4. Create the rest. This takes about 15 minutes, mostly for the database.

   ```
   terraform apply
   ```

5. Open the address it prints.

**To update,** push the new image as in step 3, change `image_tag`, and run `terraform apply`. If the
new `web` container does not become healthy, ECS goes back to the previous one.

## Remove everything

This **deletes the database and all results**, with no final backup.

```
terraform destroy
```

Then check that nothing is left. Both should print `[]`:

```
aws rds describe-db-instances --region us-east-1 --query "DBInstances[?DBInstanceIdentifier=='uptime-monitor'].DBInstanceIdentifier"
aws elbv2 describe-load-balancers --region us-east-1 --query "LoadBalancers[?LoadBalancerName=='uptime-monitor'].LoadBalancerName"
```

Terraform keeps its record of what it created in `terraform.tfstate`, in this folder. Do not delete
that file while anything is running, or Terraform can no longer remove it.

## Why it is built this way

| Choice | Reason |
|---|---|
| ECS, not Kubernetes | Two containers do not need a cluster that costs $73 per month |
| Containers have public addresses | The checker needs the internet, and a NAT gateway costs $33 per month. The firewall rules still block incoming connections |
| `allowed_cidr` is required and cannot be everyone | The app has no login |
| Only one `checker`, stopped before it is replaced | Two would check every website twice |
| The password is not in the state file | Terraform creates it, stores it in Secrets Manager and forgets it |
| The load balancer uses `/healthz`, not `/readyz` | Replacing the container would not repair a broken database |

## If it fails

| Problem | What to do |
|---|---|
| `terraform apply` waits a long time on `aws_ecs_service.web` | Read the logs: `aws logs tail /ecs/uptime-monitor --since 15m` |
| `CannotPullContainerError` | The image is not in ECR. Repeat step 3 and check `image_tag` |
| The page does not load | Your address changed. Update `allowed_cidr` and apply again |
| `503` from the load balancer | `web` is still starting, or it stopped. Read the logs |

## Limits

- The page uses plain HTTP, because HTTPS needs a domain name. Browsers also do not send
  `Sec-Fetch-Site` over plain HTTP, so the app's protection against forms from other websites does not
  work here. Use this for demos, not for real monitoring.
- The database is in one zone and has one day of backups.
- The app uses the database's main user.
