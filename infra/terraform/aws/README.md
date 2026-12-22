# LibraFlow AWS infrastructure

Run the Terraform root that owns the resources you intend to manage. The foundation roots use the same [project tags](project-tags.json) and separate state.

| Root | Scope | State |
| --- | --- | --- |
| `infra/terraform/aws` | Existing `trainee-30260-libraflow-s3-data-raw` bucket for Redmine #659880 | Existing local state |
| [`bootstrap`](bootstrap) | Dedicated state bucket, if needed for Redmine #660719 | Local state |
| [`prod`](prod) | Network, EC2, ECR, power schedules, monitoring and backup controls | S3 backend with native locking |
| [ci-publisher](ci-publisher) | Jenkins publishing identity | Dedicated PROD S3 key |
| [dev-ecr-pull](dev-ecr-pull) | DEV registry reader | Dedicated DEV S3 key |

For production setup, approvals and handover, follow the [AWS foundation runbook](../../../docs/660719-aws-foundation.md). The instructions below cover the existing raw-data root.

| Path | Purpose |
| --- | --- |
| [`providers.tf`](providers.tf) and [`variables.tf`](variables.tf) | Account guard and one selected AWS region |
| [`locals.tf`](locals.tf) | BJIT project tags and name prefix |
| [`main.tf`](main.tf) | Calls the raw S3 module |
| [`modules/s3-raw`](modules/s3-raw) | Private bucket, AES256 encryption, bucket-owner-enforced ownership, versioning, and destroy protection |
| [`outputs.tf`](outputs.tf) | Bucket name, ARN, and region |

## BJIT AWS guideline

- Provision through Terraform in one selected region using your own IAM user with MFA. Keep AWS keys out of Terraform and Git.
- Use `trainee-30260-libraflow-<type>-<role>[-<nn>]` for resource names and the `Name` tag. Use lowercase letters, numbers and hyphens, keep names under 63 characters, and start optional numbering at `01`. Systems Manager parameter and CloudWatch log group paths follow `/trainee-30260/libraflow/<name>`.
- Every taggable resource needs `Name`, `Owner`, `Project`, `Environment` and `CostCenter`. The AWS provider applies the four shared project tags. Set the resource-specific `Name` tag and check the effective tags in the plan. The operator confirmed group-level tagging is permitted for the application security group's inline rules. Creating S3 buckets with tags requires `s3:TagResource`. [AWS S3 tag-on-create documentation](https://docs.aws.amazon.com/AmazonS3/latest/userguide/bucket-create-tag.html)
- Future provisioning is limited to the services in the guideline. Use at most one `t3a.medium` with gp3 storage up to 30 GB. NAT gateways, Elastic IPs and load balancers are prohibited. Every new IAM role needs the five tags and the `BJIT-ACADEMY-YSD6-DEVOPS-CLOUD-TRAINEES-BOUNDARY` permissions boundary.
- For future compute and logging, automate the server stop and start around working days, use Parameter Store for secrets, retain logs for seven days and check Cost Explorer twice weekly. Include the raw bucket and its versions in planned handover cleanup. The bucket is protected against accidental Terraform destruction during the project.

Add future production runtime resources in service-specific files in `prod/`. Put reusable module code under `modules/` when two or more resource groups need it. Use `local.name_prefix` to build resource names.

The bucket retains all object versions. S3 charges for each stored version and for requests.

## Prepare and review the plan

Copy [`terraform.tfvars.example`](terraform.tfvars.example) to `terraform.tfvars` and fill in the BJIT account ID and `us-east-2` for the existing bucket. The local file is ignored by Git. Use your BJIT IAM user's AWS CLI profile and the same account ID and region for the preflight checks below.

```powershell
$env:AWS_PROFILE = '<approved AWS profile>'
$accountId = '<assigned 12-digit account ID>'
$region = 'us-east-2'

aws sts get-caller-identity --query Account --output text
aws iam get-user --query "User.Tags[?Key=='Owner'].Value" --output text
aws iam list-mfa-devices --query 'length(MFADevices)' --output text
aws s3api head-bucket --bucket trainee-30260-libraflow-s3-data-raw --expected-bucket-owner $accountId --region $region

terraform fmt -check -recursive
terraform init
terraform validate
terraform plan -input=false '-out=aws.tfplan'
```

Compare the caller account with the BJIT account. The IAM user for this project has the `trainee-30260` Owner tag. Check that at least one MFA device is registered. If `head-bucket` succeeds on a first deployment, review the bucket and its Terraform state ownership before creating or importing anything. Investigate a `403` as an access or ownership issue. The plan shows the intended configuration. AWS checks create and tag permissions at apply. If AWS refuses the operation, check the name prefix and Owner tag, then share the exact error with the trainer if it remains blocked.

Terraform uses local state for this root. Keep the state and saved plan private, preserve the state between runs, and use the same state on subsequent runs.

## Apply and verify after approval

After the owner approves the current plan from this root, run `terraform apply aws.tfplan`. A new plan requires review before apply. Verify the live bucket with `terraform output` and the AWS CLI.

```powershell
$bucket = terraform output -raw bucket_name
$region = terraform output -raw bucket_region
$bucketArgs = @('--bucket', $bucket, '--expected-bucket-owner', $accountId, '--region', $region)

aws s3api head-bucket @bucketArgs
aws s3api get-bucket-location @bucketArgs
aws s3api get-bucket-tagging @bucketArgs
aws s3api get-public-access-block @bucketArgs
aws s3api get-bucket-encryption @bucketArgs
aws s3api get-bucket-ownership-controls @bucketArgs
aws s3api get-bucket-versioning @bucketArgs
```
