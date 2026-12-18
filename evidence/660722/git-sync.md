# Private bootstrap and operations source | #660722

The original node, cloud-init and chart are merged in [PR #9](https://github.com/talhasifat/libraflow/pull/9). This branch preserves the source for the separate operator bootstrap and time-limited private deployer access documented during node provisioning. The established Jenkins delivery continues to use its separately guarded identity. The versioned files generate credentials into protected storage or use SSM at execution time. Kubernetes Secret manifests with values, local kubeconfigs, private keys and credential output are excluded.

[Manual private access runbook](../../docs/prod-deployer-access.md) · [Original provisioning issue](https://redmine.bjitgroup.com/issues/660722)
