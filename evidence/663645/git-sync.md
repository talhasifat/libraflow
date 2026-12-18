# Browser borrowing release verification | #663645

The HTTP-compatible `getRandomValues()` fix and its regression tests are merged in [PR #27](https://github.com/talhasifat/libraflow/pull/27). The Frontend runtime security update is merged in [PR #28](https://github.com/talhasifat/libraflow/pull/28). Strict Trivy blocked Build #19 and passed Build #20. After human approval, Build #20 promoted the DEV-tested digest to PROD. Browser evidence shows zero requests on the old bundle and exactly one loan after a same-key retry on deployed DEV and PROD. Both browser returns restored inventory. These summaries preserve the key and loan equality checks without publishing their identifiers.

[Build #20](http://192.168.56.57:8080/job/libraflow-main-ci/20/) · [Baseline summary](baseline-browser-summary.json) · [DEV summary](dev-browser-summary.json) · [PROD summary](prod-browser-summary.json) · [PROD screenshots and verification](https://redmine.bjitgroup.com/issues/663645)
