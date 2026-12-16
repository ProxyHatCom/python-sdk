"""List your sub-users with their traffic use.

export PROXYHAT_API_KEY=...
python examples/list_sub_users.py
"""

from proxyhat import GB, ProxyHat


def main() -> None:
    with ProxyHat() as client:
        users = client.sub_users.list()
        print(f"{len(users)} sub-users")
        for u in users:
            used = u.used_traffic / GB
            limit = "cut off" if u.traffic_limit == 0 else f"{u.traffic_limit / GB:.2f} GB"
            state = "suspended" if u.suspended_at else u.lifecycle_status
            print(f"  {u.name or '-':20} {u.proxy_username:30} {used:8.2f} GB used of {limit:12} [{state}]")
        if users.meta:
            print("account totals:", users.meta)


if __name__ == "__main__":
    main()
