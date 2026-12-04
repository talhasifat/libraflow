# Week 1 — Planning and Application Readiness

**Talha Hossain SIfat | Trainee 30260 | 01–04 December 2026**

> **Done:**
>
> 1. Application selection (#658905 — Resolved); private repository (#658911 — Submitted); Redmine setup reported.
> 2. Guideline analysis, BRD and Project Plan (#659106, #659108, #659110 — prior Submitted); revised planning package, WBS, technical specification, ADRs and full monthly Redmine plan prepared for review on Dec 4. New submission and approval unconfirmed.
> 3. Dockerization completed: five multi-stage non-root images; eight healthy Compose containers; two concurrent borrow/return workflows passed. Idle RAM about 606 MiB. Borrow replay fix verified.
> 4. Databricks account and AWS access available. Loan PostgreSQL source identified; manual JSONL upload and SQL validation passed (1 loan, 1 borrow, 1 return, RETURNED; checksum matched).
>
> **Next:**
>
> 1. Submit revised planning documents and [Checkpoint 1 evidence page](09_Checkpoint1_Evidence.md); confirm lead review and actual ticket/time records.
> 2. Complete the repeatable exporter, private S3 raw retention from code after approval, and defined Databricks processing job. If incomplete at CP1, report and agree recovery before CP2.
> 3. Week 2: create DEV VM and AWS infrastructure from code; deploy Kubernetes in both; measure CPU/RAM and replica/surge capacity; automate daily shutdown/startup.
>
> **Blockers / dependencies:**
>
> S3 provisioning deliberately deferred pending engineer approval; job execution and full CP1 data path outstanding. Region/CIDR/budget and exact AWS permissions need confirmation. CP1 result and Redmine closure unconfirmed. Previous mini-project PDFs not accessible for format comparison. No other technical failure reported.

Status is based on the engineer's reported tests; attach actual evidence and record the lead's checkpoint decision in Redmine. Do not mark the Epic closed until the acceptance requirements and child tickets are complete.
