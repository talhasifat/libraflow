# Final MH07 security review for Redmine #660754

**Date** 21 December 2026, Dhaka time. **Environment** LibraFlow PROD, Ohio, protected revision 37.

Reviewed the BJIT AWS Guideline, sections 1 through 4, and the Deliverables and Timeline, section 5. Project references include the [guideline analysis](01_Guidelines_Analysis.md) and [private deployer access](prod-deployer-access.md). The final Redmine evidence records the test scopes and image scan receipts. [Final evidence](https://redmine.bjitgroup.com/attachments/230824)

| Check | Result | Evidence |
| --- | --- | --- |
| Tracked repository secrets | PASS | A Trivy secret scan of current main returned zero findings. Jenkins source secret gates also passed in Builds 38 and 40. |
| Deployed application images | PASS | All five actual protected image digests match successful publication scans. Build 40 covers Frontend. Build 38 covers the four APIs. The scan receipts match the hashes recorded in the manifests. Secret checks passed, as did the HIGH and CRITICAL vulnerability and Dockerfile gates. |
| Active exporter and datastore images | SCANNED | See the results below for the four exact running image digests. |
| AWS IAM and workload identities | PASS | The three PROD roles have the required BJIT boundary and all five project tags. The node role, exporter role and scheduler have distinct scopes. The exporter trust requires the assigned instance and IMDSv2 role delivery. The Databricks parameter is a SecureString. The operator has an MFA device registered. All five applications disable automatic Kubernetes token mounting, and the exporter uses a dedicated service account with a broker-specific token audience. |
| IMDS isolation | PASS | EC2 requires IMDSv2 with a response hop limit of one. Tokenless host access returned HTTP 401. TCP access to IMDS from Book and User pods was refused. |
| Kubernetes RBAC | PASS | Authorization checks allowed Jenkins to read and patch the Frontend Deployment in PROD. Jenkins could not read secrets or access the tested kube-system resources. The default app identity and exporter were denied the tested Kubernetes secret and workload permissions. The admission bindings are in Deny mode. |
| Kubernetes NetworkPolicies | PASS | Nine live policies apply ingress and egress controls. Book reached MongoDB and was denied PostgreSQL. User reached PostgreSQL as a positive control. |
| AWS ingress and public exposure | PASS | The single attached security group permits only TCP 80 from two office IPv4 host ranges. The office route returned HTTP 200. Representative probes from the workstation did not connect on TCP 443, 6443 or 5432. Application and datastore Services are ClusterIP. Both project data buckets have all four S3 public access blocks enabled. An independent HTTP probe outside the office allowlist was not run. |
| Private Kubernetes API TLS | PASS | The client verified the pinned K3s CA and loopback server identity. TLS 1.3 was negotiated. The certificate expires 9 December 2027 at 04:06:09 UTC. |
| Office application HTTPS | ENVIRONMENTAL CONSTRAINT | The instructor prohibits TLS certificates for the office application. HTTP ingress is restricted to the two approved office IPs. Requests and responses remain unencrypted in transit. |
| PROD protection and health | PASS | The initial review verified deployed and protected revision 37, with no pending deployment. All five running application digests matched the known-good record, all five services were ready, four PVCs were Bound, and all 17 alarms were OK. |

## Active exporter and datastore image scans

Trivy 0.74.0 scanned Linux amd64 images by immutable digest for vulnerabilities and potential secrets, including image configuration. The vulnerability database was updated at 2026-12-21 07:15:08 UTC. Each completed scan matched the image configuration digest recorded by PROD.

| Image | Critical | High | Medium | Low | Unknown | Secret findings |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Loan exporter | 0 | 67 | 102 | 90 | 20 | 0 |
| PostgreSQL | 1 | 34 | 43 | 7 | 1 | 0 |
| MongoDB | 1 | 109 | 167 | 12 | 8 | 0 |
| RabbitMQ | 0 | 13 | 17 | 13 | 0 | 0 |

Counts are package findings, so an advisory can appear against multiple packages. The [detailed Trivy evidence](https://redmine.bjitgroup.com/attachments/230824) lists critical and high advisory IDs, packages and available fixes. The scans did not assess whether affected code is exercised in PROD.

- PostgreSQL had critical findings for CVE-2025-68121.
- MongoDB had critical findings for CVE-2025-68121.

## Remaining risks

The office allowlist limits access. HTTP still leaves credentials, session data and other application traffic without TLS confidentiality or integrity. The instructor restriction applies to the office application. The private Kubernetes API TLS evidence remains valid for the verified endpoint.

Image vulnerabilities remain in the deployed digests. The task changed only the security evidence files. PROD configuration and the earlier verified health checks were left unchanged.
