output "url" {
  value = "http://${aws_lb.main.dns_name}"
}

output "ecr_repository" {
  value = aws_ecr_repository.app.repository_url
}
