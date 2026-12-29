# "Ephemeral" and "_wo" (write-only) values are used once and never saved, so the
# password is not in the Terraform state file. To change it, raise the version.
locals {
  password_version = 1
}

ephemeral "random_password" "database" {
  length  = 32
  special = false
}

resource "aws_secretsmanager_secret" "database" {
  name_prefix             = "${local.name}-database-"
  recovery_window_in_days = 0 # "terraform destroy" removes it at once
}

resource "aws_secretsmanager_secret_version" "database" {
  secret_id                = aws_secretsmanager_secret.database.id
  secret_string_wo         = ephemeral.random_password.database.result
  secret_string_wo_version = local.password_version
}

# Read back what was stored, so the secret and the database always match.
ephemeral "aws_secretsmanager_secret_version" "database" {
  secret_id = aws_secretsmanager_secret_version.database.secret_id
}

resource "aws_db_subnet_group" "main" {
  name       = local.name
  subnet_ids = [for s in aws_subnet.private : s.id]
}

resource "aws_db_parameter_group" "main" {
  name   = local.name
  family = "mysql8.4"

  parameter {
    name  = "require_secure_transport"
    value = "1"
  }
}

resource "aws_db_instance" "main" {
  identifier             = local.name
  engine                 = "mysql"
  engine_version         = "8.4"
  instance_class         = "db.t4g.micro"
  allocated_storage      = 20
  storage_type           = "gp3"
  storage_encrypted      = true
  db_name                = "uptime"
  username               = "uptime"
  password_wo            = ephemeral.aws_secretsmanager_secret_version.database.secret_string
  password_wo_version    = local.password_version
  parameter_group_name   = aws_db_parameter_group.main.name
  db_subnet_group_name   = aws_db_subnet_group.main.name
  vpc_security_group_ids = [aws_security_group.main["database"].id]

  # Demo settings, so "terraform destroy" works. Real data needs the opposite.
  backup_retention_period = 1
  deletion_protection     = false
  skip_final_snapshot     = true
}
