# SSLCertExpiringSoon

**Severity:** warning

## What it means

A probed HTTPS certificate expires in fewer than 14 days.

## Alert expression (summary)

`(probe_ssl_earliest_cert_expiry - time()) / 86400 < 14`

Source of truth: `prometheus/rules/`. Thresholds and `for` durations live there.

## Triage

1. `instance` is the probed URL. Confirm with `echo | openssl s_client -connect host:443 -servername host 2>/dev/null | openssl x509 -noout -enddate`.
2. Check why automatic renewal (certbot/ACME/CDN) did not run: logs, DNS challenge, rate limits.
3. Make sure every node/load balancer serves the renewed certificate (probe reports the earliest expiry in the chain).

## Mitigation

Renew and deploy the certificate; reload the TLS terminator.

## Resolution

The probe sees a certificate with more than 14 days left.
