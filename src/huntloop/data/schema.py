"""SQLite schema for a normalized log database (PRD D1; PRD section 5.2).

Seven tables. ``event_id`` is the record's position after deterministic sorting. It is the
primary key of ``raw_events`` and is shared by the typed-table row built from the same record, so
``JOIN raw_events USING (event_id)`` recovers the channel and Windows event id of any typed row.

Process identity: ``process_id`` can be reused by Windows and is missing from some Sysmon
records, so rows also carry Sysmon's ``process_guid``, which is unique. Join on guids when both
sides have one.

Image paths: ``process_name`` and ``parent_process_name`` hold only the file name (``cmd.exe``);
``process_path`` and ``parent_process_path`` hold the full path as logged.
"""

from __future__ import annotations

PAGE_SIZE = 4096

TABLES: dict[str, str] = {
    "process_events": """
        CREATE TABLE process_events (
            event_id INTEGER PRIMARY KEY,
            ts TEXT NOT NULL,
            host TEXT,
            source TEXT NOT NULL,
            user TEXT,
            process_guid TEXT,
            process_name TEXT,
            process_path TEXT,
            process_id INTEGER,
            parent_process_guid TEXT,
            parent_process_name TEXT,
            parent_process_path TEXT,
            parent_process_id INTEGER,
            command_line TEXT
        )""",
    "network_events": """
        CREATE TABLE network_events (
            event_id INTEGER PRIMARY KEY,
            ts TEXT NOT NULL,
            host TEXT,
            process_guid TEXT,
            process_id INTEGER,
            src_ip TEXT,
            src_port INTEGER,
            dst_ip TEXT,
            dst_port INTEGER,
            protocol TEXT
        )""",
    "logon_events": """
        CREATE TABLE logon_events (
            event_id INTEGER PRIMARY KEY,
            ts TEXT NOT NULL,
            host TEXT,
            user TEXT,
            logon_type INTEGER,
            source_ip TEXT,
            status TEXT
        )""",
    "file_events": """
        CREATE TABLE file_events (
            event_id INTEGER PRIMARY KEY,
            ts TEXT NOT NULL,
            host TEXT,
            process_guid TEXT,
            process_id INTEGER,
            file_path TEXT,
            action TEXT
        )""",
    "registry_events": """
        CREATE TABLE registry_events (
            event_id INTEGER PRIMARY KEY,
            ts TEXT NOT NULL,
            host TEXT,
            process_guid TEXT,
            process_id INTEGER,
            key_path TEXT,
            value_name TEXT,
            action TEXT
        )""",
    "process_access_events": """
        CREATE TABLE process_access_events (
            event_id INTEGER PRIMARY KEY,
            ts TEXT NOT NULL,
            host TEXT,
            source_process_guid TEXT,
            source_process_id INTEGER,
            source_image TEXT,
            target_process_guid TEXT,
            target_process_id INTEGER,
            target_image TEXT,
            granted_access TEXT,
            call_trace TEXT
        )""",
    "raw_events": """
        CREATE TABLE raw_events (
            event_id INTEGER PRIMARY KEY,
            ts TEXT NOT NULL,
            host TEXT,
            channel TEXT,
            windows_event_id INTEGER,
            raw_json TEXT NOT NULL
        )""",
}

# Typed tables and their columns after ``event_id``, in the order the loader inserts them.
TYPED_COLUMNS: dict[str, tuple[str, ...]] = {
    "process_events": (
        "ts",
        "host",
        "source",
        "user",
        "process_guid",
        "process_name",
        "process_path",
        "process_id",
        "parent_process_guid",
        "parent_process_name",
        "parent_process_path",
        "parent_process_id",
        "command_line",
    ),
    "network_events": (
        "ts",
        "host",
        "process_guid",
        "process_id",
        "src_ip",
        "src_port",
        "dst_ip",
        "dst_port",
        "protocol",
    ),
    "logon_events": ("ts", "host", "user", "logon_type", "source_ip", "status"),
    "file_events": ("ts", "host", "process_guid", "process_id", "file_path", "action"),
    "registry_events": (
        "ts",
        "host",
        "process_guid",
        "process_id",
        "key_path",
        "value_name",
        "action",
    ),
    "process_access_events": (
        "ts",
        "host",
        "source_process_guid",
        "source_process_id",
        "source_image",
        "target_process_guid",
        "target_process_id",
        "target_image",
        "granted_access",
        "call_trace",
    ),
}

_INDEXED_COLUMNS = (
    "ts",
    "host",
    "process_id",
    "parent_process_id",
    "process_guid",
    "parent_process_guid",
    "source_process_id",
    "target_process_id",
    "source_process_guid",
    "target_process_guid",
)


def index_statements() -> list[str]:
    """Build the CREATE INDEX statements.

    Returns:
        One statement per (table, column) pair for the time, host, process id and process guid
        columns, where the table has that column, in a fixed order.
    """
    statements: list[str] = []
    for table in TABLES:
        columns = TYPED_COLUMNS.get(table, ("ts", "host"))
        statements.extend(
            f"CREATE INDEX idx_{table}_{column} ON {table} ({column})"
            for column in _INDEXED_COLUMNS
            if column in columns
        )
    return statements
