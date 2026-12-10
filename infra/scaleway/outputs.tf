output "registry" {
  description = "Where ops/hosting.py pushes images for this environment."
  value       = scaleway_registry_namespace.web.endpoint
}

output "container_url" {
  description = "Scaleway's own address of the web server (works before DNS is set)."
  value       = scaleway_container.web.public_endpoint
}

output "public_url" {
  value = local.public_url
}

output "dns_target" {
  description = "The CNAME target for hostname."
  value       = trimprefix(scaleway_container.web.public_endpoint, "https://")
}

output "database_host" {
  value = local.db_public == null ? "" : local.db_public.hostname
}

output "image" {
  description = "The image running now (ops/hosting.py plan uses it)."
  value       = var.image
}

output "version_label" {
  value = var.version_label
}

output "backup_bucket" {
  value = scaleway_object_bucket.backups.name
}

output "infra_hash" {
  value = var.infra_hash
}
