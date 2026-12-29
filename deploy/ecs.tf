resource "aws_ecr_repository" "app" {
  name                 = local.name
  image_tag_mutability = "IMMUTABLE" # a tag always means the same image
  force_delete         = true        # lets "terraform destroy" remove the images
}

resource "aws_cloudwatch_log_group" "app" {
  name              = "/ecs/${local.name}"
  retention_in_days = 14
}

data "aws_iam_policy_document" "trust" {
  statement {
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["ecs-tasks.amazonaws.com"]
    }
  }
}

# Used by ECS to start the containers. The app itself gets no AWS permissions.
resource "aws_iam_role" "execution" {
  name               = "${local.name}-execution"
  assume_role_policy = data.aws_iam_policy_document.trust.json
}

data "aws_iam_policy_document" "execution" {
  statement {
    actions   = ["ecr:GetAuthorizationToken"] # AWS does not support limiting this one
    resources = ["*"]
  }

  statement {
    actions   = ["ecr:BatchCheckLayerAvailability", "ecr:BatchGetImage", "ecr:GetDownloadUrlForLayer"]
    resources = [aws_ecr_repository.app.arn]
  }

  statement {
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.app.arn}:*"]
  }

  statement {
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [aws_secretsmanager_secret.database.arn]
  }
}

resource "aws_iam_role_policy" "execution" {
  name   = "start-containers"
  role   = aws_iam_role.execution.id
  policy = data.aws_iam_policy_document.execution.json
}

locals {
  # The same settings docker-compose.yml passes to each container.
  container = {
    image = "${aws_ecr_repository.app.repository_url}:${var.image_tag}"
    environment = [
      { name = "DB_HOST", value = aws_db_instance.main.address },
      { name = "DB_NAME", value = aws_db_instance.main.db_name },
      { name = "DB_USER", value = aws_db_instance.main.username },
      { name = "DB_SSL_CA", value = "/etc/ssl/rds.pem" },
    ]
    secrets = [{ name = "DB_PASSWORD", valueFrom = aws_secretsmanager_secret.database.arn }]
  }
  logs = { for name in ["init-db", "web", "checker"] : name => {
    logDriver = "awslogs"
    options = {
      awslogs-group         = aws_cloudwatch_log_group.app.name
      awslogs-region        = var.region
      awslogs-stream-prefix = name
    }
  } }
}

resource "aws_ecs_cluster" "main" {
  name = local.name
}

resource "aws_ecs_task_definition" "web" {
  family                   = "${local.name}-web"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.execution.arn

  container_definitions = jsonencode([
    # Creates the tables and exits. The web container waits for it to succeed.
    merge(local.container, {
      name             = "init-db"
      command          = ["python", "-m", "app.init_db"]
      essential        = false
      logConfiguration = local.logs["init-db"]
    }),
    merge(local.container, {
      name             = "web"
      essential        = true
      portMappings     = [{ containerPort = 8000 }]
      dependsOn        = [{ containerName = "init-db", condition = "SUCCESS" }]
      logConfiguration = local.logs["web"]
    }),
  ])
}

resource "aws_ecs_task_definition" "checker" {
  family                   = "${local.name}-checker"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = 256
  memory                   = 512
  execution_role_arn       = aws_iam_role.execution.arn

  container_definitions = jsonencode([
    merge(local.container, {
      name      = "checker"
      command   = ["python", "-m", "app.checker"]
      essential = true
      environment = concat(local.container.environment, [
        { name = "CHECK_INTERVAL_SECONDS", value = tostring(var.check_interval_seconds) },
        { name = "HEARTBEAT_FILE", value = "/tmp/heartbeat" },
      ])
      # Unlike Docker Compose, ECS replaces an unhealthy container.
      healthCheck = {
        command     = ["CMD", "python", "-c", "import os, time; assert time.time() - os.path.getmtime('/tmp/heartbeat') < 600"]
        interval    = 30
        timeout     = 5
        retries     = 3
        startPeriod = 120
      }
      stopTimeout      = 30
      logConfiguration = local.logs["checker"]
    }),
  ])
}

resource "aws_ecs_service" "web" {
  name            = "web"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.web.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  health_check_grace_period_seconds = 120
  wait_for_steady_state             = true

  deployment_circuit_breaker {
    enable   = true
    rollback = true
  }

  network_configuration {
    subnets          = [for s in aws_subnet.public : s.id]
    security_groups  = [aws_security_group.main["web"].id]
    assign_public_ip = true
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.web.arn
    container_name   = "web"
    container_port   = 8000
  }

  depends_on = [
    aws_lb_listener.http,
    aws_iam_role_policy.execution,
    aws_vpc_security_group_ingress_rule.database,
    aws_vpc_security_group_egress_rule.outgoing,
    aws_route_table_association.public,
  ]
}

resource "aws_ecs_service" "checker" {
  name            = "checker"
  cluster         = aws_ecs_cluster.main.id
  task_definition = aws_ecs_task_definition.checker.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  # Stop the old checker before starting a new one: two would check every website twice.
  deployment_minimum_healthy_percent = 0
  deployment_maximum_percent         = 100

  network_configuration {
    subnets          = [for s in aws_subnet.public : s.id]
    security_groups  = [aws_security_group.main["checker"].id]
    assign_public_ip = true
  }

  # The web service creates the tables.
  depends_on = [aws_ecs_service.web]
}
