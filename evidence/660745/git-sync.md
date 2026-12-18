# Data replay and rejection verification | #660745

The recorded Databricks runs covered a duplicate-safe date replay, December 4 recovery, a repeated recovery and two rejected inputs. The production checkpoint stayed unchanged. The preserved SQL harness uses an isolated synthetic table and the same newer-`updated_at` update rule used in Silver. The branch contains the historical run and count evidence. No raw export files, user IDs, tokens or checkpoint database are included. Review #660736 and #660740 before using the versioned workflow this task verifies.

[Runtime verification](README.md) · [Sanitized results](verification.json) · [Checkpoint readback](prod-checkpoint-readback.json)
