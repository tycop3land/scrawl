import subprocess

CRON_MARKER = "scrawl-sync"
CRON_CMD_TEMPLATE = "cd {install_dir} && {uv_path} run python scripts/cron_sync.py >> {install_dir}/logs/sync.log 2>&1"


def _get_install_dir() -> str:
    from scrawl.config import PROJECT_ROOT
    return str(PROJECT_ROOT)


def _get_uv_path() -> str:
    result = subprocess.run(["which", "uv"], capture_output=True, text=True)
    return result.stdout.strip() or "uv"


def _parse_schedule(cron_line: str) -> dict | None:
    parts = cron_line.strip().split()
    if len(parts) < 6:
        return None
    return {
        "minute": parts[0],
        "hour": parts[1],
        "day_of_month": parts[2],
        "month": parts[3],
        "day_of_week": parts[4],
        "enabled": True,
    }


def _format_days(day_of_week: str) -> str:
    """Human-readable cron day-of-week field: "*", "1-5" (range) or "1,3,5" (list)."""
    day_map = {"0": "Sun", "1": "Mon", "2": "Tue", "3": "Wed", "4": "Thu", "5": "Fri", "6": "Sat", "7": "Sun"}
    if day_of_week == "*":
        return "Every day"
    if "-" in day_of_week and "," not in day_of_week:
        start, _, end = day_of_week.partition("-")
        return f"{day_map.get(start, start)}-{day_map.get(end, end)}"
    return ", ".join(day_map.get(d, d) for d in day_of_week.split(","))


def get_cron_schedule() -> dict:
    try:
        result = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
        if result.returncode != 0:
            return {"enabled": False, "schedule": None}

        for line in result.stdout.strip().split("\n"):
            if CRON_MARKER in line or "cron_sync.py" in line:
                is_disabled = line.strip().startswith("#")
                clean_line = line.lstrip("# ")
                schedule = _parse_schedule(clean_line)
                if schedule:
                    schedule["enabled"] = not is_disabled
                    schedule["days_display"] = _format_days(schedule["day_of_week"])
                    schedule["time_display"] = f"{int(schedule['hour'])}:{schedule['minute'].zfill(2)}"
                    schedule["raw"] = line.strip()
                    return schedule
    except FileNotFoundError:
        pass
    return {"enabled": False, "schedule": None}


def set_cron_schedule(hour: int, minute: int, days: str, enabled: bool = True) -> dict:
    install_dir = _get_install_dir()
    uv_path = _get_uv_path()
    cmd = CRON_CMD_TEMPLATE.format(install_dir=install_dir, uv_path=uv_path)
    cron_line = f"{minute} {hour} * * {days} {cmd} # {CRON_MARKER}"

    if not enabled:
        cron_line = f"# {cron_line}"

    _update_crontab(cron_line)
    return get_cron_schedule()


def toggle_cron(enabled: bool) -> dict:
    current = get_cron_schedule()
    if not current.get("hour"):
        return {"error": "No cron schedule configured yet"}

    return set_cron_schedule(
        hour=int(current["hour"]),
        minute=int(current["minute"]),
        days=current["day_of_week"],
        enabled=enabled,
    )


def remove_cron() -> dict:
    try:
        result = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
        if result.returncode != 0:
            return {"enabled": False}

        lines = [
            line for line in result.stdout.strip().split("\n")
            if CRON_MARKER not in line and "cron_sync.py" not in line
        ]
        new_crontab = "\n".join(lines) + "\n" if lines else ""
        subprocess.run(["crontab", "-"], input=new_crontab, text=True, check=True)
    except FileNotFoundError:
        pass
    return {"enabled": False}


def _update_crontab(new_line: str):
    try:
        result = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
        existing = result.stdout.strip().split("\n") if result.returncode == 0 and result.stdout.strip() else []
    except FileNotFoundError:
        existing = []

    lines = [
        line for line in existing
        if CRON_MARKER not in line and "cron_sync.py" not in line
    ]
    lines.append(new_line)
    new_crontab = "\n".join(lines) + "\n"

    subprocess.run(["crontab", "-"], input=new_crontab, text=True, check=True)
