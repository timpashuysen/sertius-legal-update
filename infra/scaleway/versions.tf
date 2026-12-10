# One OpenTofu stack, applied once per environment (dev, staging, production), each with its own state file.
# Run it through ops/hosting.py, never by hand: that script picks the state file, reads the secrets and
# builds the image. See ops/HOSTING.md.
terraform {
  required_version = ">= 1.10"
  required_providers {
    scaleway = {
      source  = "scaleway/scaleway"
      version = "~> 2.94.1" # 2.94.x only: the next release renames the database endpoint (public_exposition)
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.7"
    }
  }
  # bucket and key come from ops/hosting.py (-backend-config); credentials from AWS_ACCESS_KEY_ID and
  # AWS_SECRET_ACCESS_KEY, which hosting.py sets to the Scaleway key. A lock file next to the state (Scaleway
  # supports the conditional writes this needs) keeps two runs on one environment from overlapping.
  backend "s3" {
    region                      = "fr-par"
    endpoints                   = { s3 = "https://s3.fr-par.scw.cloud" }
    skip_credentials_validation = true
    skip_region_validation      = true
    skip_requesting_account_id  = true
    skip_metadata_api_check     = true
    skip_s3_checksum            = true
    use_lockfile                = true
  }
}

provider "scaleway" {
  region = "fr-par"
  zone   = "fr-par-1"
  # access key, secret key and project come from SCW_ACCESS_KEY, SCW_SECRET_KEY, SCW_DEFAULT_PROJECT_ID
}
