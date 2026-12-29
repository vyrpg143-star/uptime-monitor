variable "region" {
  type    = string
  default = "us-east-1"
}

variable "allowed_cidr" {
  description = "Who can open the dashboard, such as 203.0.113.7/32 for one address. The app has no login."
  type        = string

  validation {
    condition     = can(cidrhost(var.allowed_cidr, 0)) && !endswith(var.allowed_cidr, "/0")
    error_message = "Use an address range such as 203.0.113.7/32. Opening the app to everyone (/0) is not allowed."
  }
}

variable "image_tag" {
  description = "Tag of the image pushed to ECR. Use the commit ID."
  type        = string
}

variable "check_interval_seconds" {
  type    = number
  default = 60
}
