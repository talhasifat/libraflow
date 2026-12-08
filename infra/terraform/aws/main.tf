module "raw_data" {
  source = "./modules/s3-raw"

  bucket_name = "${local.name_prefix}-s3-data-raw"
}
