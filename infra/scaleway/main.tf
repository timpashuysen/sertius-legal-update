locals {
  name = "sertius-${var.env}"

  # Sizes per environment. Production keeps one instance warm; dev and staging sleep when nobody looks.
  size = {
    dev        = { min_scale = 0, max_scale = 2, cpu = 560, mem_mb = 1024, backup_days = 7, db_gb = 10 }
    staging    = { min_scale = 0, max_scale = 2, cpu = 560, mem_mb = 1024, backup_days = 7, db_gb = 10 }
    production = { min_scale = 1, max_scale = 5, cpu = 1000, mem_mb = 2048, backup_days = 14, db_gb = 20 }
  }[var.env]

  # The server knows development, staging and production. A hosted dev behaves like staging: real sign-in,
  # https, never public.
  server_env = var.env == "production" ? "production" : "staging"

  # The address the server builds sign-in return addresses from. Before the container exists its own address
  # is unknown; a placeholder lets it start, and ops/hosting.py applies again with the real one.
  public_url = (var.hostname != "" && var.dns_ready ? "https://${var.hostname}"
  : var.default_url != "" ? var.default_url : "https://pending.invalid")

  tags = ["sertius", var.env]
}

# ---- Images -------------------------------------------------------------------------------------------------

resource "scaleway_registry_namespace" "web" {
  name        = local.name
  description = "Web server images for ${var.env}"
  is_public   = false
}

# ---- Network ------------------------------------------------------------------------------------------------

resource "scaleway_vpc_private_network" "main" {
  name = local.name
  tags = local.tags
}

# ---- Database -----------------------------------------------------------------------------------------------

# Letters, digits and URL-safe signs only, so the password can stand in a connection address as it is.
resource "random_password" "db_admin" {
  length           = 40
  special          = true
  override_special = "-_~"
  min_upper        = 2
  min_lower        = 2
  min_numeric      = 2
  min_special      = 2
}

resource "random_password" "db_owner" {
  length           = 40
  special          = true
  override_special = "-_~"
  min_upper        = 2
  min_lower        = 2
  min_numeric      = 2
  min_special      = 2
}

resource "random_password" "db_app" {
  length           = 40
  special          = true
  override_special = "-_~"
  min_upper        = 2
  min_lower        = 2
  min_numeric      = 2
  min_special      = 2
}

resource "scaleway_rdb_instance" "db" {
  name               = local.name
  node_type          = "DB-DEV-S"
  engine             = "PostgreSQL-16"
  is_ha_cluster      = false
  volume_type        = "sbs_5k"
  volume_size_in_gb  = local.size.db_gb
  user_name          = "sx_admin"
  password           = random_password.db_admin.result
  encryption_at_rest = true
  tags               = local.tags

  # Scaleway's own daily snapshots, kept in Paris. The logical dumps of db/backup.py come on top.
  disable_backup            = false
  backup_schedule_frequency = 24
  backup_schedule_retention = local.size.backup_days
  backup_same_region        = true

  private_network {
    pn_id       = scaleway_vpc_private_network.main.id
    enable_ipam = true
  }
  # a public endpoint only when db_public is on (provider 2.94 calls it a load balancer endpoint)
  dynamic "load_balancer" {
    for_each = var.db_public ? [1] : []
    content {}
  }

  lifecycle {
    prevent_destroy = true
  }
}

resource "scaleway_rdb_acl" "db" {
  count       = var.db_public ? 1 : 0
  instance_id = scaleway_rdb_instance.db.id
  lifecycle {
    precondition {
      condition     = length(var.db_public_cidrs) > 0
      error_message = "db_public needs db_public_cidrs: write down who may reach the database (infra/scaleway/environments.json)."
    }
  }
  dynamic "acl_rules" {
    for_each = var.db_public_cidrs
    content {
      ip          = acl_rules.value
      description = "listed in environments.json"
    }
  }
}

resource "scaleway_rdb_database" "sertius" {
  instance_id = scaleway_rdb_instance.db.id
  name        = "sertius"
}

# Two accounts, neither of them an instance admin (sx_admin, made with the instance, is used by nobody):
# - sx_owner owns the tables: it creates and changes them. The server's start-up step (server/init_db.py) uses it
#   once and drops it before the web server starts; jobs outside Scaleway (the collection, once db_public is on)
#   use it because they load whole tables.
# - sx_app is the web server: read and write rows, nothing else. init_db grants it the tables sx_owner makes.
resource "scaleway_rdb_user" "owner" {
  instance_id = scaleway_rdb_instance.db.id
  name        = "sx_owner"
  password    = random_password.db_owner.result
  is_admin    = false
}

resource "scaleway_rdb_privilege" "owner" {
  instance_id   = scaleway_rdb_instance.db.id
  user_name     = scaleway_rdb_user.owner.name
  database_name = scaleway_rdb_database.sertius.name
  permission    = "all" # Scaleway: read/write plus creating schemas and tables
}

resource "scaleway_rdb_user" "app" {
  instance_id = scaleway_rdb_instance.db.id
  name        = "sx_app"
  password    = random_password.db_app.result
  is_admin    = false
}

resource "scaleway_rdb_privilege" "app" {
  instance_id   = scaleway_rdb_instance.db.id
  user_name     = scaleway_rdb_user.app.name
  database_name = scaleway_rdb_database.sertius.name
  permission    = "readwrite"
  depends_on    = [scaleway_rdb_privilege.owner]
}

locals {
  db_private = one(scaleway_rdb_instance.db.private_network)
  db_public  = one(scaleway_rdb_instance.db.load_balancer)
  app_cred   = "${scaleway_rdb_user.app.name}:${urlencode(random_password.db_app.result)}"
  owner_cred = "${scaleway_rdb_user.owner.name}:${urlencode(random_password.db_owner.result)}"
  db_name    = scaleway_rdb_database.sertius.name
  # sslmode=require: the connection is encrypted; the private one never leaves Scaleway's network either way.
  database_url_private = "postgresql://${local.app_cred}@${local.db_private.ip}:${local.db_private.port}/${local.db_name}?sslmode=require"
  schema_url_private   = "postgresql://${local.owner_cred}@${local.db_private.ip}:${local.db_private.port}/${local.db_name}?sslmode=require"
  # for jobs outside Scaleway that load whole tables: the owner account, over the public endpoint
  database_url_public = local.db_public == null ? "" : "postgresql://${local.owner_cred}@${local.db_public.hostname}:${local.db_public.port}/${local.db_name}?sslmode=require"
}

# ---- Secrets made here ---------------------------------------------------------------------------------------
# Kept in Secret Manager so jobs outside this stack (the collection, backups) can read them with the same key.

resource "random_password" "session_key" {
  length  = 64
  special = false
}

resource "scaleway_secret" "database_url" {
  count       = var.db_public ? 1 : 0
  name        = "DATABASE_URL"
  path        = "/sertius/${var.env}/generated"
  description = "Database address (owner account, public endpoint) for jobs outside Scaleway. Made by OpenTofu; do not edit."
  tags        = local.tags
}

resource "scaleway_secret_version" "database_url" {
  count     = var.db_public ? 1 : 0
  secret_id = scaleway_secret.database_url[0].id
  data      = local.database_url_public
}

# ---- Backups (db/backup.py writes its daily dumps here) -------------------------------------------------------

resource "random_id" "bucket" {
  byte_length = 4
}

resource "scaleway_object_bucket" "backups" {
  name = "${local.name}-backups-${random_id.bucket.hex}"
  tags = { app = "sertius", env = var.env }
  versioning {
    enabled = true
  }
  lifecycle {
    prevent_destroy = true
  }
}

resource "scaleway_secret" "backup_bucket" {
  name        = "BACKUP_S3_BUCKET"
  path        = "/sertius/${var.env}/generated"
  description = "Bucket for db/backup.py (endpoint https://s3.fr-par.scw.cloud, region fr-par). Made by OpenTofu."
  tags        = local.tags
}

resource "scaleway_secret_version" "backup_bucket" {
  secret_id = scaleway_secret.backup_bucket.id
  data      = scaleway_object_bucket.backups.name
}

# ---- Web server ---------------------------------------------------------------------------------------------

resource "scaleway_container_namespace" "web" {
  name        = local.name
  description = "Sertius Legal Update, ${var.env}"
  tags        = local.tags
}

resource "scaleway_container" "web" {
  name                   = "web"
  namespace_id           = scaleway_container_namespace.web.id
  description            = "Web server: site, sign-in, management (${var.env})"
  image                  = var.image
  port                   = 8000
  protocol               = "http1"
  privacy                = "public"
  https_connections_only = true
  cpu_limit              = local.size.cpu
  memory_limit_bytes     = local.size.mem_mb * 1024 * 1024
  min_scale              = local.size.min_scale
  max_scale              = local.size.max_scale
  timeout                = 60
  private_network_id     = scaleway_vpc_private_network.main.id
  tags                   = local.tags

  environment_variables = merge({
    SX_ENV         = local.server_env
    SX_PUBLIC_URL  = local.public_url
    SX_SITE_PUBLIC = var.env == "production" ? "true" : "false"
    SX_VERSION     = var.version_label
    SX_INIT_SCHEMA = "1"
    SX_DB_APP_USER = scaleway_rdb_user.app.name
    # FORWARDED_ALLOW_IPS stays at the image's 127.0.0.1: trusting every sender would let a visitor write any
    # address into the sign-in log through X-Forwarded-For. See ops/HOSTING.md.
  }, var.app_settings)

  secret_environment_variables = merge(var.app_secrets, {
    SX_SECRET    = random_password.session_key.result
    DATABASE_URL = local.database_url_private # sx_app: rows only
    # sx_owner, for server/init_db.py at start; the Dockerfile removes it before the web server runs
    SX_SCHEMA_DATABASE_URL = local.schema_url_private
  })

  depends_on = [scaleway_rdb_privilege.app]

  liveness_probe {
    http {
      path = "/healthz"
    }
    failure_threshold = 3
    interval          = "30s"
    timeout           = "5s"
  }
}

resource "scaleway_container_domain" "web" {
  count        = var.hostname != "" && var.dns_ready ? 1 : 0
  container_id = scaleway_container.web.id
  hostname     = var.hostname
}

# ---- Tribunal job (production only) -------------------------------------------------------------------------
# dbrc.be refuses GitHub's servers, so the Flemish permit tribunal's rulings are collected here: the web server's
# image with its own command, every three hours, one request to dbrc.be per 10 seconds (server/rvvb_job.py). It
# commits to main as the release app. The app's id and key come from GitHub (variable RELEASE_APP_ID, secret
# RELEASE_APP_KEY, passed by the deploy job) and are kept in Secret Manager under /sertius/production/generated,
# from where the job reads them. No database, no network but the internet.

locals {
  rvvb_job = var.env == "production" && var.rvvb_job && var.release_app_id != "" && nonsensitive(var.release_app_key != "")
}

resource "scaleway_secret" "release_app_id" {
  count       = local.rvvb_job ? 1 : 0
  name        = "SX_GITHUB_APP_ID"
  path        = "/sertius/${var.env}/generated"
  description = "Release app id, for the tribunal job. Made by OpenTofu from GitHub; do not edit."
  tags        = local.tags
}

resource "scaleway_secret_version" "release_app_id" {
  count     = local.rvvb_job ? 1 : 0
  secret_id = scaleway_secret.release_app_id[0].id
  data      = var.release_app_id
}

resource "scaleway_secret" "release_app_key" {
  count       = local.rvvb_job ? 1 : 0
  name        = "SX_GITHUB_APP_KEY"
  path        = "/sertius/${var.env}/generated"
  description = "Release app private key, for the tribunal job. Made by OpenTofu from GitHub; do not edit."
  tags        = local.tags
}

resource "scaleway_secret_version" "release_app_key" {
  count     = local.rvvb_job ? 1 : 0
  secret_id = scaleway_secret.release_app_key[0].id
  data      = var.release_app_key
}

resource "scaleway_job_definition" "rvvb" {
  count                  = local.rvvb_job ? 1 : 0
  name                   = "${local.name}-rvvb"
  description            = "Rulings of the Raad voor Vergunningsbetwistingen (dbrc.be), committed to main"
  image_uri              = var.image
  startup_command        = ["python", "-m", "server.rvvb_job"]
  cpu_limit              = 280
  memory_limit           = 512
  local_storage_capacity = 1024
  timeout                = "60m"

  env = {
    RVVB_MINUTES = "50"
  }

  cron {
    schedule = "20 */3 * * *"
    timezone = "Europe/Brussels"
  }

  secret_reference {
    secret_id      = scaleway_secret.release_app_id[0].id
    secret_version = scaleway_secret_version.release_app_id[0].revision
    environment    = "SX_GITHUB_APP_ID"
  }

  secret_reference {
    secret_id      = scaleway_secret.release_app_key[0].id
    secret_version = scaleway_secret_version.release_app_key[0].revision
    environment    = "SX_GITHUB_APP_KEY"
  }
}

# ---- Scaleway's own alerts (one alert manager per project: the production stack owns it) ---------------------

data "scaleway_cockpit_preconfigured_alert" "all" {
  count = var.env == "production" && var.alert_email != "" ? 1 : 0
}

resource "scaleway_cockpit_alert_manager" "main" {
  count = var.env == "production" && var.alert_email != "" ? 1 : 0
  # every ready-made rule Scaleway offers; the project holds only this service, so all of them concern it
  preconfigured_alert_ids = [for a in data.scaleway_cockpit_preconfigured_alert.all[0].alerts : a.preconfigured_rule_id]
  contact_points {
    email = var.alert_email
  }
}
