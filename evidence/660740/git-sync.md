# Gold reporting workspace synchronization | #660740

The existing local commit `d0afbaf140eee9101676401bb153f62c4e199ecb` contains the Gold notebook, AI/BI dashboard and redacted four-task job definition. The live workspace already runs these components. Review the Bronze/Silver source branch for #660736 first so all referenced notebooks have a versioned implementation. The validator is already on main.

Independent SQL reconciled the report and the controlled failure delivered Gmail. The automatic four-task exporter run and named reviewer permissions remain open. [Published report](https://dbc-c1a34bef-fdf6.cloud.databricks.com/dashboardsv3/01f1fa9cd92e15c28a901e091c300903/published) · [Report verification](https://redmine.bjitgroup.com/issues/660740) · [Replay and recovery follow-up](https://redmine.bjitgroup.com/issues/660745)
