"""Independent tail inputs keep replicas and application groups separate."""
SERVICES = ("frontend", "user-service", "book-service", "loan-service", "notification-service")
BASE = "/var/lib/libraflow-fluent-bit"
print(f"""[SERVICE]
    Flush                15
    Log_Level            warn
    storage.path         {BASE}/chunks
    storage.max_chunks_up 16
    Parsers_File         /etc/libraflow-monitoring/parsers.conf
""")
for name in SERVICES:
    print(f"""[INPUT]
    Name              tail
    Tag               {name}.*
    Path              /var/log/containers/libraflow-{name}-*_libraflow-prod_{name}-*.log
    Multiline.Parser  cri
    DB                {BASE}/{name}.db
    Mem_Buf_Limit     2MB
    Skip_Long_Lines   On
    Refresh_Interval  10
    storage.type      filesystem
""")
print(f"""[INPUT]
    Name              systemd
    Tag               host.k3s
    Systemd_Filter    _SYSTEMD_UNIT=k3s.service
    DB                {BASE}/host.db
    Read_From_Tail    On
    storage.type      filesystem

""")
print("""[FILTER]
    Name              parser
    Match_Regex       ^(user|book|loan|notification)-service[.]
    Key_Name          log
    Parser            libraflow_json

[FILTER]
    Name              lua
    Match             *
    Script            /etc/libraflow-monitoring/log-fields.lua
    Call              approved_fields
""")
for name in (*SERVICES, "host"):
    print(f"""[OUTPUT]
    Name                 cloudwatch_logs
    Match                {name}.*
    region               us-east-2
    log_group_name       /trainee-30260/libraflow/prod/{name}
    log_stream_prefix    k3s-
    auto_create_group    false
    storage.total_limit_size 12M
    Retry_Limit          4
""")
