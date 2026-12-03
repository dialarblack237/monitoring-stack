# InstanceDown

**Severity:** critical

## What it means

Prometheus failed to scrape a target (`up == 0`) for 2 minutes.

## Alert expression (summary)

`up == 0`

Source of truth: `prometheus/rules/`. Thresholds and `for` durations live there.

## Triage

1. Identify the target from the `instance` and `job` labels in the alert.
2. Prometheus UI, *Status > Targets* shows the scrape error (connection refused, timeout, 404...).
3. `docker compose ps` and `docker compose logs --tail=100 <service>`: is the container running or restarting?
4. Test from inside the network: `docker compose exec prometheus wget -qO- http://app:8000/metrics | head`.
5. Blackbox-probe targets: `up == 0` there means the *exporter* is unreachable; `probe_success == 0` means the probed endpoint failed.

## Mitigation

Restart the service (`docker compose restart <service>`), fix its config, or free resources. Critical InstanceDown inhibits warning alerts for the same `instance`.

## Resolution

`up` returns to 1.
