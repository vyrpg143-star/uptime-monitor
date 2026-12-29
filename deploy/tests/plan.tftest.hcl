# Runs with pretend providers, so it needs no account and costs nothing.
mock_provider "aws" {
  mock_data "aws_availability_zones" {
    defaults = { names = ["us-east-1a", "us-east-1b", "us-east-1c"] }
  }
  mock_data "aws_iam_policy_document" {
    defaults = { json = "{\"Version\":\"2012-10-17\",\"Statement\":[]}" }
  }
}

variables {
  allowed_cidr = "203.0.113.7/32"
  image_tag    = "abc123"
}

run "only_the_allowed_address_gets_in" {
  command = plan

  assert {
    condition     = aws_vpc_security_group_ingress_rule.alb.cidr_ipv4 == "203.0.113.7/32"
    error_message = "The load balancer must only accept allowed_cidr."
  }

  assert {
    condition     = aws_db_instance.main.publicly_accessible != true && aws_db_instance.main.storage_encrypted
    error_message = "The database must be private and encrypted."
  }
}

run "never_two_checkers" {
  command = plan

  assert {
    condition     = aws_ecs_service.checker.desired_count == 1 && aws_ecs_service.checker.deployment_maximum_percent == 100
    error_message = "Two checkers would check every website twice."
  }
}

run "opening_to_everyone_is_rejected" {
  command = plan

  variables {
    allowed_cidr = "0.0.0.0/0"
  }

  expect_failures = [var.allowed_cidr]
}
