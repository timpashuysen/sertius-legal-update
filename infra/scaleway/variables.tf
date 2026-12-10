variable "env" {
  description = "dev, staging or production"
  type        = string
  validation {
    condition     = contains(["dev", "staging", "production"], var.env)
    error_message = "env must be dev, staging or production."
  }
}

variable "image" {
  description = "The web server image to run, as pushed by ops/hosting.py (registry address with tag)."
  type        = string
}

variable "version_label" {
  description = "Commit and build shown in the X-Sertius-Version header, so a deploy can check what is live."
  type        = string
  default     = ""
}

variable "hostname" {
  description = "The address people use, e.g. legalupdate.sertius.be. Empty: only Scaleway's own address."
  type        = string
  default     = ""
}

variable "default_url" {
  description = "Scaleway's own address of the container, once known (ops/hosting.py passes it after the first apply)."
  type        = string
  default     = ""
}

variable "dns_ready" {
  description = "True once the CNAME for hostname points at the container (Scaleway checks it when linking)."
  type        = bool
  default     = false
}

variable "app_secrets" {
  description = "Secret settings from Secret Manager under /sertius/<env> (sign-in keys and the like), by name."
  type        = map(string)
  default     = {}
  sensitive   = true
}

variable "app_settings" {
  description = "Plain settings for the server, merged over the defaults below (e.g. SX_SITE_PUBLIC)."
  type        = map(string)
  default     = {}
}

variable "db_public" {
  description = "Give the database a public endpoint too (for the collection on GitHub). Off by default."
  type        = bool
  default     = false
}

variable "db_public_cidrs" {
  description = <<-EOT
    Who may reach the database's public endpoint when db_public is on: address ranges, each one written down on
    purpose in infra/scaleway/environments.json. Empty by default, and db_public is refused while it is empty.
    The web server uses the private network and needs none of this.
  EOT
  type        = list(string)
  default     = []
  validation {
    condition     = alltrue([for c in var.db_public_cidrs : can(cidrhost(c, 0))])
    error_message = "db_public_cidrs takes address ranges such as 203.0.113.0/24."
  }
}

variable "alert_email" {
  description = "Where Scaleway's own alerts go (production stack only; it covers the whole project)."
  type        = string
  default     = ""
}

variable "rvvb_job" {
  description = <<-EOT
    Run the scheduled tribunal job (server/rvvb_job.py: rulings from dbrc.be, committed to main as the release
    app). Production only; off until switched on in infra/scaleway/environments.json, and only made when the release app's id and key
    are passed (release_app_id, release_app_key).
  EOT
  type        = bool
  default     = false
}

variable "release_app_id" {
  description = "The release app's id (GitHub variable RELEASE_APP_ID), for the tribunal job. Production only."
  type        = string
  default     = ""
}

variable "release_app_key" {
  description = "The release app's private key (GitHub secret RELEASE_APP_KEY), for the tribunal job. Production only."
  type        = string
  default     = ""
  sensitive   = true
}

variable "infra_hash" {
  description = "Fingerprint of the infrastructure files and inputs besides the image (ops/hosting.py); kept as an output so infra-only changes are applied."
  type        = string
  default     = ""
}
