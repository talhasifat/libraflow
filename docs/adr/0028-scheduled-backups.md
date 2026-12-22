# ADR 0028 · Schedule PROD backups on the existing host

Version 0.3 · 2026-12-18 · Redmine #660748

Run the existing collector through one systemd timer and one service on the PROD host. Use 08:00, 14:00 and 20:00 Asia/Dhaka on the project's operating dates, with a final timer entry at 23:45. The December 22 change to 18:30 stops prevents both evening attempts. Only 14:00 falls within a 09:00?18:30 operating window. The timer skips missed runs and uses the collector's existing locks and exporter checks.

Use one policy on the existing boundary-constrained app role for encrypted writes and current-object reads of matching archives. The read must return the version ID and SHA-256 reported by the PUT. The original operator-based exact-version verification remains available. Keep S3 retention disabled pending approval.

The existing direct EC2 stop remains independent. Failed or missed backups appear in the service journal and can leave the day without a final verified recovery point. The earlier proposal for custom SSM Automation and Scheduler resources was discarded. [Restore and verification](../07-recovery.md)
