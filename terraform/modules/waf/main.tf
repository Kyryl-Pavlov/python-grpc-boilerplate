locals {
  prefix = "${var.app_name}-${var.environment}"
}

resource "aws_wafv2_web_acl" "main" {
  name  = local.prefix
  scope = "REGIONAL"

  default_action {
    allow {}
  }

  # 1 — Block known bad inputs (log4j, path traversal, etc.)
  rule {
    name     = "KnownBadInputs"
    priority = 1

    override_action {
      none {}
    }

    statement {
      managed_rule_group_statement {
        name        = "AWSManagedRulesKnownBadInputsRuleSet"
        vendor_name = "AWS"
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "${local.prefix}-known-bad-inputs"
      sampled_requests_enabled   = true
    }
  }

  # 2 — OWASP Top 10 (XSS, SQLi, etc.) — note: SQLi is also covered by rule 3
  rule {
    name     = "CommonRules"
    priority = 2

    override_action {
      none {}
    }

    statement {
      managed_rule_group_statement {
        name        = "AWSManagedRulesCommonRuleSet"
        vendor_name = "AWS"

        # SizeRestrictions_BODY blocks any body > 8 KB, which breaks file uploads.
        # The app enforces a 50 MB cap itself via the gRPC server's
        # grpc.max_receive_message_length option, so WAF's check is redundant here.
        rule_action_override {
          name = "SizeRestrictions_BODY"
          action_to_use {
            count {}
          }
        }

        # No carve-out for CrossSiteScripting_BODY: gRPC bodies are opaque protobuf
        # binary over HTTP/2, not text-pattern-matchable markup, so the XSS body
        # scanner has nothing to false-positive against — full enforcement is the
        # safe default here. Monitor the WAF CloudWatch logs
        # (aws-waf-logs-${local.prefix}) after rollout and add a scoped override
        # only if real false positives show up.
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "${local.prefix}-common-rules"
      sampled_requests_enabled   = true
    }
  }

  # 3 — SQL injection protection
  # No scope-down statement: gRPC paths carry no XML-like markup (binary protobuf
  # body), so full enforcement applies to all paths. See the CommonRules comment
  # above for the same reasoning and the monitoring follow-up.
  rule {
    name     = "SQLiProtection"
    priority = 3

    override_action {
      none {}
    }

    statement {
      managed_rule_group_statement {
        name        = "AWSManagedRulesSQLiRuleSet"
        vendor_name = "AWS"
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "${local.prefix}-sqli"
      sampled_requests_enabled   = true
    }
  }

  # 4 — Per-IP rate limit (DDoS / brute-force mitigation)
  rule {
    name     = "RateLimit"
    priority = 4

    action {
      block {}
    }

    statement {
      rate_based_statement {
        limit              = var.rate_limit
        aggregate_key_type = "IP"
      }
    }

    visibility_config {
      cloudwatch_metrics_enabled = true
      metric_name                = "${local.prefix}-rate-limit"
      sampled_requests_enabled   = true
    }
  }

  visibility_config {
    cloudwatch_metrics_enabled = true
    metric_name                = local.prefix
    sampled_requests_enabled   = true
  }
}

resource "aws_wafv2_web_acl_association" "alb" {
  resource_arn = var.alb_arn
  web_acl_arn  = aws_wafv2_web_acl.main.arn
}

# WAF log group name must start with "aws-waf-logs-" — AWS requirement.
resource "aws_cloudwatch_log_group" "waf" {
  name              = "aws-waf-logs-${local.prefix}"
  retention_in_days = 90
}

resource "aws_wafv2_web_acl_logging_configuration" "main" {
  log_destination_configs = [aws_cloudwatch_log_group.waf.arn]
  resource_arn            = aws_wafv2_web_acl.main.arn
}
