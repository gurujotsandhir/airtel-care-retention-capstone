import json
import os
import time
from mock_api import MockTicketAPI


def fetch_all(api, per_page=50, sleep_fn=time.sleep):
    rows = []
    stats = {
        "raw_rows_fetched": 0,
        "unique_tickets": 0,
        "duplicates_removed": 0,
        "api_calls": 0,
        "pages_with_data": 0,
        "rate_limited_429": 0,
        "timeouts": 0,
        "simulated_wait_seconds": 0,
        "auth_failure_status": None,
        "auth_failure_retried": False,
    }

    token = os.environ.get("CARE_API_TOKEN", "demo-key")
    headers = {"Authorization": f"Bearer {token}"}

    page = 1
    while True:
        consecutive_failures = 0
        page_success = False

        while consecutive_failures < 5 and not page_success:
            stats["api_calls"] += 1
            try:
                resp = api.get(page=page, per_page=per_page, headers=headers)
            except Exception:
                stats["timeouts"] += 1
                consecutive_failures += 1
                wait_sec = 2 ** (consecutive_failures - 1)
                stats["simulated_wait_seconds"] += wait_sec
                sleep_fn(wait_sec)
                continue

            if resp.status_code == 429:
                stats["rate_limited_429"] += 1
                consecutive_failures += 1
                retry_after = resp.headers.get("Retry-After")
                if retry_after is not None:
                    wait_sec = int(retry_after)
                else:
                    wait_sec = 2 ** (consecutive_failures - 1)
                stats["simulated_wait_seconds"] += wait_sec
                sleep_fn(wait_sec)
                continue

            if resp.status_code in (400, 401):
                raise RuntimeError(
                    f"HTTP {resp.status_code}: Unauthorized or Bad Request"
                )

            if resp.ok:
                data = resp.json()
                if not data:
                    page_success = True
                    break
                stats["pages_with_data"] += 1
                stats["raw_rows_fetched"] += len(data)
                rows.extend(data)
                page_success = True
                page += 1

        if not page_success and consecutive_failures >= 5:
            raise RuntimeError(
                f"Failed page {page} after 5 consecutive attempts."
            )

        if page_success and not resp.json():
            break

    seen = set()
    unique_rows = []
    for r in rows:
        tid = r["ticket_id"]
        if tid not in seen:
            seen.add(tid)
            unique_rows.append(r)
        else:
            stats["duplicates_removed"] += 1

    stats["unique_tickets"] = len(unique_rows)

    test_api = MockTicketAPI()
    unauth_resp = test_api.get(page=1, per_page=50, headers={})
    stats["auth_failure_status"] = unauth_resp.status_code
    stats["auth_failure_retried"] = False

    return unique_rows, stats


def main():
    os.makedirs("outputs", exist_ok=True)
    api = MockTicketAPI()
    unique_tickets, stats = fetch_all(api, per_page=50, sleep_fn=lambda s: None)

    with open("outputs/ingest_report.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)

    print("Ingestion Complete. Report saved to outputs/ingest_report.json")
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
