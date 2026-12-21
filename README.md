# Website Uptime Monitor

**ESOF401 · Software Deployment and Maintenance**  
Mohammed Alnasrawi · 20232022008

This FastAPI service checks `https://example.com` at startup and waits 30 seconds after each check before starting the next one. Grafana displays availability, response time, checks and failures. Loki stores the JSON logs so you can investigate a failed check.

## Use the website monitor

After startup, open [Uptime Monitor](http://localhost:8001/), enter `www.google.com` and choose **Start monitoring**. The server checks one site immediately and waits 30 seconds after each result. Closing the tab leaves monitoring active. **Stop** cancels scheduled checks and retains the last session in the UI. Starting again resets the session for all tabs. Restarting the app restores example.com.

Uptime is the percentage of successful checks in this session. The timeline shows up to 40 checks. Earlier URLs may remain in Prometheus history and Loki. Allow a scrape and dashboard refresh after switching.

Use public HTTP or HTTPS sites on standard ports. Bare hostnames use HTTPS. Redirects count as responses and are not followed. Credentials, query strings, fragments and private addresses are rejected. Do not put secrets in paths. Keep this single-worker demo on loopback. Its controls are shared and unauthenticated.

`GET /monitor` returns the session. `POST /monitor` accepts JSON such as `{"url":"www.google.com"}`. `DELETE /monitor` stops the scheduler. [Control tests](tests/test_controls.py) cover target changes, stopping, DNS validation and request handling.

## Run the project

Use Git and Docker Desktop with Linux containers, or Docker Engine with Compose. Start Docker and make sure local ports 8001, 9090, 3000 and 3100 are free. The first build needs internet access. The monitor also needs outbound HTTPS access to the target.

Run these commands in PowerShell from the directory where you want to clone the repository.

```powershell
git clone --branch feature/monitor-ui https://github.com/Nasrawy1/ESOF401-Uptime-Monitor.git
Set-Location ESOF401-Uptime-Monitor
docker compose config -q
docker compose up -d --build
docker compose ps
```

Expect five running services. Allow about a minute for startup and the first samples. Compose loads [the base configuration](docker-compose.yml) and [the dashboard override](docker-compose.override.yml) together. Keep both files in the project root.

| Open | What to check |
| --- | --- |
| [API health](http://localhost:8001/health) | The API returns `healthy` even if the monitored website is unreachable. |
| [Latest result](http://localhost:8001/status) | Look for `checked_at`, `status` and `response_time_ms`. The first result may still be pending. |
| [Prometheus targets](http://localhost:9090/targets) | The `uptime-monitor` target should be UP when Prometheus can read the API metrics. |
| [Grafana dashboards](http://localhost:3000/dashboards) | Open **ESOF401 → Website Uptime Monitor**. On a fresh volume, sign in with `admin` / `admin` and change the password when prompted. |
| [Loki readiness](http://localhost:3100/ready) | Wait for `ready` before checking logs. |

## How data moves

```mermaid
flowchart LR
    Repo[GitHub repository] --> CI[GitHub Actions]
    CI -->|Build and test| Image[Docker image on CI runner]
    Repo -->|Clone and build locally| Compose[Docker Compose]
    Compose -->|Start monitor| API[FastAPI]
    API -->|HTTPS GET| Site[example.com]
    API -->|Metrics scraped every 15 s| Prom[Prometheus]
    API -->|JSON lines| File[Shared app.log]
    File -->|Read only| Alloy[Grafana Alloy]
    Alloy -->|Push logs| Loki[Loki]
    Prom -->|Metrics| UI[Grafana]
    Loki -->|Logs| UI
```

The [monitor](app/monitor.py) treats HTTP responses below 400 as UP. HTTP 4xx/5xx responses and request errors count as DOWN. A response above 1,000 ms can still be UP and generate a WARNING. The [logger](app/logger.py) writes connection errors at ERROR level.

### Inspect the API and metrics

Use [Swagger UI](http://localhost:8001/docs) to try the endpoints. [GET /check](http://localhost:8001/check) runs a one-off request. Only scheduled checks update `/status`, the monitoring counters and the check log.

[GET /metrics](http://localhost:8001/metrics) exposes the following series. Select **Last 15 minutes** in Grafana to see recent activity.

| Panel | PromQL | Meaning |
| --- | --- | --- |
| Website Status | `website_up` | 1 for ONLINE, 0 for OFFLINE |
| Response Time | `website_response_time_seconds * 1000` | Milliseconds, with a gap when no response was received |
| Total Checks | `website_checks_total` | Scheduled checks in the current session |
| Total Failures | `website_failures_total` | Failed scheduled checks in the current session |

The counters reset when the app restarts. Prometheus retains older samples in its own volume. Changing the time range changes the visible history, not the starting point of the counters.

## Demonstrate a failure and recovery

Run the next command from the repository root. The [failure override](docker-compose.failure.yml) directs the app's HTTPS traffic to an unavailable proxy inside its own container. This simulates a connection failure from the monitor's perspective. It does not change the external website.

```powershell
docker compose -f docker-compose.yml -f docker-compose.override.yml -f docker-compose.failure.yml up -d --force-recreate app
Start-Sleep -Seconds 45
Invoke-RestMethod http://localhost:8001/status
docker compose logs --tail 10 app
```

Check for DOWN, a connection error and a rising failure count. The dashboard should display OFFLINE while the API health endpoint remains healthy.

**Restore normal monitoring** by recreating the app without the failure override.

```powershell
docker compose up -d --force-recreate app
Start-Sleep -Seconds 45
Invoke-RestMethod http://localhost:8001/status
```

With the target reachable, expect UP and a new response time. Confirm that the next scheduled check advances `checked_at`.

### Find the error in Grafana

Open [Explore](http://localhost:3000/explore), select **Loki**, choose **Code** and set the time range to include the failure. Run each query separately.

Search for a connection failure by message.

```logql
{job="uptime-monitor"} |= "Website connection failed"
```

Parse the JSON and filter by severity.

```logql
{job="uptime-monitor"} | json | level=~"WARNING|ERROR"
```

To inspect successful checks after recovery, use `{job="uptime-monitor"} | json | level="INFO"`. A WARNING appears only when a check meets a warning condition.

## Tests and CI

For local tests on Windows, use Python 3.14 from the project root. The Docker setup above needs no local Python installation.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -v
```

The [three API tests](tests/test_main.py) cover health and mocked UP/DOWN responses. Use the failure exercise above to verify the live monitoring path.

The [GitHub Actions workflow](.github/workflows/ci.yml) runs on pushes and pull requests to main, or by manual trigger. It installs and checks dependencies, compiles the app, runs pytest, validates Compose and builds a Docker image tagged with the commit SHA. The image stays on the runner. The workflow does not publish an image or deploy a remote service.

## Configuration and troubleshooting

- **Change the target** in the [monitor](http://localhost:8001/) without rebuilding Docker.
- **Missing dashboard** — check [the provider](monitoring/dashboard-provider.yml), [dashboard JSON](monitoring/dashboards/uptime-dashboard.json) and [Prometheus source](monitoring/prometheus-source.yml). Run `docker compose logs --tail 50 grafana` to check provisioning.
- **Empty charts** — check [the scrape target](monitoring/prometheus.yml). Containers reach the app at `app:8000`. The host uses port 8001.
- **Missing logs** — run `docker compose exec app tail -5 /var/log/uptime/app.log` and `docker compose logs --tail 30 alloy`. [Alloy](monitoring/config.alloy) scans the shared directory every five seconds so it can discover a file created after startup. Check [Loki storage](monitoring/loki-config.yml) and [the Grafana connection](monitoring/loki-source.yml) if the file has entries but Explore is empty.

## Stop and restart

Run `docker compose down` to remove the containers and network while keeping named volumes. Run `docker compose up -d` to restart. Avoid `down -v` if you need your dashboards, logs or metrics history.

This is a local demonstration. The published ports bind to loopback and Loki authentication is disabled. Grafana, Prometheus and Alloy use floating image tags, so fresh pulls may differ from the tested environment.
