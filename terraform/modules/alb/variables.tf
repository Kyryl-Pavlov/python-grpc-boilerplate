variable "app_name" { type = string }
variable "environment" { type = string }
variable "vpc_id" { type = string }
variable "public_subnet_ids" { type = list(string) }
variable "security_group_id" { type = string }
variable "certificate_arn" { type = string }
variable "health_check_path" { type = string }
variable "target_group_port" { type = number }
# AWS ALB native gRPC routing (protocol_version = "GRPC") requires an HTTPS listener —
# ALB only negotiates HTTP/2 over TLS. Dev runs HTTP-only (no certificate_arn), so dev
# stays on "HTTP1" and its target group health check against the gRPC-only backend will
# never pass — that's accepted: dev gRPC testing goes through ECS exec / VPN, not the
# ALB. See terraform/main.tf for how this is set per environment.
variable "target_group_protocol_version" {
  type    = string
  default = "HTTP1"
}
variable "health_check_matcher" {
  type    = string
  default = "200"
}
