local events = {
    ["request completed"] = true,
    ["unhandled request error"] = true,
    ["listening"] = true,
    ["loan event processed"] = true,
    ["notification processing deferred"] = true,
    ["notification consumer will reconnect"] = true,
    ["outbox publish failed"] = true,
    ["outbox worker will retry"] = true,
    ["loan reconciliation will retry"] = true,
}

local function uuid(value)
    if type(value) == "string" and #value == 36 and
        value:match("^%x%x%x%x%x%x%x%x%-%x%x%x%x%-%x%x%x%x%-%x%x%x%x%-%x%x%x%x%x%x%x%x%x%x%x%x$") then
        return value
    end
end

function approved_fields(tag, timestamp, record)
    local service = tag:match("^[^.]+")
    if service == "host" then
        return 2, timestamp, {service = "k3s", event = "journal", priority = tonumber(record.PRIORITY)}
    end
    if service == "frontend" then
        local status = (record.log or ""):match('^%S+ %S+ %S+ %[[^%]]+%] "%u+ %S+ HTTP/[%d.]+" (%d%d%d) ')
        return 2, timestamp, {service = service, event = status and "request" or "process", status_code = tonumber(status)}
    end
    local message = record.message or record.msg
    return 2, timestamp, {
        service = service,
        event = events[message] and message or "process",
        status_code = tonumber(record.status_code),
        duration_ms = tonumber(record.duration_ms),
        request_id = uuid(record.request_id),
        correlation_id = uuid(record.correlation_id),
    }
end
