# Independent service delivery and rollback | #660743

The frontend-only demonstration commits `0bd0769` and `c1b2f91` are merged in [PR #25](https://github.com/talhasifat/libraflow/pull/25) and [PR #26](https://github.com/talhasifat/libraflow/pull/26). Build #17 exercised changed-image DEV recovery. Build #18 delivered the independent frontend change to PROD and recorded 6,370/6,370 successful samples. The changed-image PROD recovery and rollback during an in-flight borrow followed by same-key retry remain unverified. The same-image PROD rehearsal evidence and the observer's helper source are on the #660739 evidence branch. Review that branch before using this historical observer.

[Completion and traffic evidence](completion.md) · [Build #17 recovery](rb02-rb03/build-17-dev-recovery.json) · [Build #18 trace](rb02-rb03/build-18-final.json)
