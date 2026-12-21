from prometheus_client import Gauge, Counter


website_up = Gauge(
    "website_up",
    "Website availability: 1 for UP, 0 for DOWN",
    ["url"]
)

website_response_time = Gauge(
    "website_response_time_seconds",
    "Website response time in seconds",
    ["url"]
)

website_checks_total = Counter(
    "website_checks_total",
    "Total number of website checks",
    ["url"]
)

website_failures_total = Counter(
    "website_failures_total",
    "Total number of failed website checks",
    ["url"]
)


def update_metrics(result):
    url = result["url"]

    website_checks_total.labels(url=url).inc()

    website_failures_total.labels(url=url)

    if result["status"] == "UP":
        website_up.labels(url=url).set(1)
    else:
        website_up.labels(url=url).set(0)
        website_failures_total.labels(url=url).inc()

    if result["response_time_ms"] is not None:
        website_response_time.labels(url=url).set(
            result["response_time_ms"] / 1000
        )
    else:
        website_response_time.labels(url=url).set(float("nan"))

def clear_target():
    for metric in (website_up, website_response_time, website_checks_total,
                   website_failures_total):
        metric.clear()
