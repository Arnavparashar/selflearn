r"""Build one normalized, deterministic SQLite database from OTRF JSON-lines files (PRD D1, D2).

Field mapping, confirmed by profiling the 7 downloaded datasets (~15,000 records). Channel names
are matched case-insensitively (one dataset writes ``security`` in lowercase) and stored as
``Security`` for that channel. A source value of ``-`` or an empty string is stored as NULL.
A file name is the text after the last backslash or slash of a path (the whole value when it
has neither). Process ids and ports are stored as INTEGER: hex strings (``0x12d8``) and decimal
strings are both parsed. Process guids are stored as Sysmon writes them (braces, lowercase;
consistent in every Sysmon field of every dataset), so guid columns join across tables as they are.

=========================== ================================================================
Target                      Source (``Channel`` / ``EventID`` -> columns from record fields)
=========================== ================================================================
``process_events``          Sysmon 1: source=``sysmon``, user=``User``,
                            process_guid=``ProcessGuid``, process_path=``Image``,
                            process_name=file name of ``Image``,
                            process_id=``ProcessId`` (absent in 3 of 7 datasets, then NULL),
                            parent_process_guid=``ParentProcessGuid``,
                            parent_process_path=``ParentImage``,
                            parent_process_name=file name of ``ParentImage``,
                            parent_process_id=``ParentProcessId``, command_line=``CommandLine``.
                            Security 4688: source=``security``, process_guid and
                            parent_process_guid NULL, user=``TargetDomainName\TargetUserName``
                            or, when that is ``-``, ``SubjectDomainName\SubjectUserName``;
                            process_path=``NewProcessName``, process_name=its file name,
                            process_id=``NewProcessId`` (hex),
                            parent_process_path=``ParentProcessName``,
                            parent_process_name=its file name,
                            parent_process_id=``ProcessId`` (hex, the creating process),
                            command_line=``CommandLine``.
                            When both are audited a launch appears twice; filter on ``source``.
``network_events``          Sysmon 3: process_guid=``ProcessGuid``, process_id=``ProcessId``,
                            src_ip=``SourceIp``, src_port=``SourcePort``,
                            dst_ip=``DestinationIp``, dst_port=``DestinationPort``,
                            protocol=``Protocol``.
``logon_events``            Security 4624 (status=``success``) and 4625 (status=``failure``):
                            user=``TargetDomainName\TargetUserName``, logon_type=``LogonType``,
                            source_ip=``IpAddress``. 4625 does not occur in the downloaded
                            data; it is mapped with the same field names as 4624 and covered by
                            a synthetic test.
``file_events``             Sysmon 11 (action=``create``), 23 (``delete``), 26
                            (``delete_detected``): process_guid=``ProcessGuid``,
                            process_id=``ProcessId``, file_path=``TargetFilename``. 26 does not
                            occur in the downloaded data; it uses the same fields as 23.
``registry_events``         Sysmon 12, 13, 14: process_guid=``ProcessGuid``,
                            process_id=``ProcessId``, key_path=``TargetObject``. action comes
                            from ``EventType`` (CreateKey, DeleteKey, DeleteValue, SetValue,
                            RenameKey -> create_key, ...). When ``EventType`` is missing (older
                            datasets only carry ``INFO``) 13 -> ``set_value``, 14 ->
                            ``rename_key`` and 12 -> NULL. For set_value and delete_value the
                            last path component of ``TargetObject`` is split into value_name.
                            14 does not occur in the downloaded data.
``process_access_events``   Sysmon 10: source_process_guid=``SourceProcessGUID``,
                            source_process_id=``SourceProcessId``,
                            source_image=``SourceImage``,
                            target_process_guid=``TargetProcessGUID``,
                            target_process_id=``TargetProcessId``,
                            target_image=``TargetImage``, granted_access=``GrantedAccess``
                            (text such as ``0x1410``), call_trace=``CallTrace``. Present in all
                            7 datasets.
``raw_events``              Every record: channel, windows_event_id=``EventID``, host, ts and the
                            full record as sorted-key JSON. Sysmon 7 and other unmapped events
                            are only here.
=========================== ================================================================

``host`` is ``Hostname`` (the machine that wrote the event), not ``host`` (the log collector).

``ts`` is UTC text ``YYYY-MM-DD HH:MM:SS.fff``:

1. Sysmon records carry a true UTC ``UtcTime``, which is used as is.
2. Security records only carry a local-time stamp (``EventTime`` with second precision, or
   ``TimeCreated`` with milliseconds in the LSASS dataset). The UTC offset of each host is learned
   from that host's Sysmon records, which carry both stamps, and added to the local stamp.
3. Fallback source: the collector's ``@timestamp``. It is true UTC with millisecond precision, but
   it records when the collector received the event, typically a second or two after the event
   happened. It is used when a record has no local stamp, or when its host has no Sysmon records
   to learn an offset from (in the downloaded data this is the domain controller ``MORDORDC`` in
   3 datasets). Such records are counted in ``LoadReport.collector_timestamp_records``. A local
   stamp is never treated as UTC: a record that has neither a learnable offset nor an
   ``@timestamp`` is skipped as ``no_timestamp``.
"""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from huntloop.data.schema import PAGE_SIZE, TABLES, TYPED_COLUMNS, index_statements

_SYSMON = "microsoft-windows-sysmon/operational"
_SECURITY = "security"
_TS_FORMAT = "%Y-%m-%d %H:%M:%S.%f"

_FILE_ACTIONS = {11: "create", 23: "delete", 26: "delete_detected"}
_REGISTRY_ACTIONS = {
    "CreateKey": "create_key",
    "DeleteKey": "delete_key",
    "DeleteValue": "delete_value",
    "SetValue": "set_value",
    "RenameKey": "rename_key",
}
_REGISTRY_DEFAULT_ACTIONS = {13: "set_value", 14: "rename_key"}
_VALUE_ACTIONS = frozenset({"set_value", "delete_value"})

Record = dict[str, Any]
Row = dict[str, object]


class LoadReport(BaseModel):
    """What a database build produced."""

    out_path: Path
    records_read: int
    rows: dict[str, int]
    skipped: dict[str, int]
    collector_timestamp_records: int


@dataclass(frozen=True)
class _Source:
    """A parsed record with its origin."""

    file: Path
    line: int
    record: Record
    channel: str
    event_id: int
    host: str | None


def _text(record: Record, key: str) -> str | None:
    """Return a stripped string field, with ``-`` and empty strings as None."""
    value = record.get(key)
    if value is None:
        return None
    text = str(value).strip()
    return None if text in ("", "-") else text


def _int(record: Record, key: str) -> int | None:
    """Parse a decimal or ``0x`` hex integer field."""
    text = _text(record, key)
    if text is None:
        return None
    try:
        return int(text, 16) if text.lower().startswith("0x") else int(text)
    except ValueError:
        return None


def _file_name(path: str | None) -> str | None:
    """Return the file name of a Windows path: the text after the last backslash or slash."""
    if path is None:
        return None
    return path[max(path.rfind("\\"), path.rfind("/")) + 1 :] or path


def _user(record: Record, domain_key: str, name_key: str) -> str | None:
    r"""Join a domain and user name as ``DOMAIN\name``."""
    name = _text(record, name_key)
    if name is None:
        return None
    domain = _text(record, domain_key)
    return name if domain is None else f"{domain}\\{name}"


def _parse_local(text: object) -> datetime | None:
    """Parse ``YYYY-MM-DD HH:MM:SS[.fff]`` into a naive datetime."""
    if not isinstance(text, str):
        return None
    for fmt in (_TS_FORMAT, "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text.strip(), fmt)
        except ValueError:
            continue
    return None


def _parse_iso_utc(text: object) -> datetime | None:
    """Parse an ISO 8601 stamp into a naive UTC datetime."""
    if not isinstance(text, str):
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(UTC).replace(tzinfo=None)
    return parsed


def _local_time(record: Record) -> datetime | None:
    """Return the record's local-time stamp, from ``EventTime`` or ``TimeCreated``."""
    return _parse_local(record.get("EventTime")) or _parse_local(record.get("TimeCreated"))


def _modal(counter: Counter[int]) -> int:
    """Return the most common value; ties go to the smaller value."""
    return max(counter.items(), key=lambda item: (item[1], -item[0]))[0]


def _read_sources(raw_files: Sequence[Path], skipped: Counter[str]) -> list[_Source]:
    """Read JSON-lines files, counting lines that cannot be used."""
    sources: list[_Source] = []
    for path in raw_files:
        with path.open(encoding="utf-8-sig") as handle:
            for line_no, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    skipped["malformed_json"] += 1
                    continue
                if not isinstance(record, dict):
                    skipped["not_a_json_object"] += 1
                    continue
                channel = record.get("Channel")
                try:
                    event_id = int(record["EventID"])
                except (KeyError, TypeError, ValueError):
                    event_id = None
                if not isinstance(channel, str) or event_id is None:
                    skipped["missing_channel_or_event_id"] += 1
                    continue
                if channel.lower() == _SECURITY:
                    channel = "Security"
                host = _text(record, "Hostname") or _text(record, "host")
                sources.append(_Source(path, line_no, record, channel, event_id, host))
    return sources


def _learn_offsets(sources: Sequence[_Source]) -> dict[str | None, int]:
    """Learn each host's UTC offset (seconds, whole minutes) from records with both stamps.

    Returns:
        ``{host: offset}`` for every host that has at least one such record.
    """
    by_host: dict[str | None, Counter[int]] = {}
    for source in sources:
        utc = _parse_local(source.record.get("UtcTime"))
        local = _local_time(source.record)
        if utc is None or local is None:
            continue
        offset = round((utc - local).total_seconds() / 60) * 60
        by_host.setdefault(source.host, Counter())[offset] += 1
    return {host: _modal(counter) for host, counter in by_host.items()}


def _timestamp(source: _Source, offsets: dict[str | None, int]) -> tuple[str | None, bool]:
    """Return the record's UTC timestamp text and whether the collector stamp was used.

    Order: Sysmon ``UtcTime``; the local stamp plus the host's learned offset; the collector's
    ``@timestamp``. A local stamp is never treated as UTC.

    Returns:
        ``(ts, used_collector_stamp)``; ``ts`` is None if the record has no usable stamp.
    """
    moment = _parse_local(source.record.get("UtcTime"))
    if moment is None:
        local = _local_time(source.record)
        offset = offsets.get(source.host)
        if local is not None and offset is not None:
            moment = local + timedelta(seconds=offset)
    if moment is not None:
        return moment.strftime(_TS_FORMAT)[:-3], False
    collector = _parse_iso_utc(source.record.get("@timestamp"))
    if collector is None:
        return None, False
    return collector.strftime(_TS_FORMAT)[:-3], True


def _map_record(source: _Source, ts: str) -> tuple[str, Row] | None:
    """Map a record to ``(typed table, column values)``, or None if unmapped."""
    rec, host, eid = source.record, source.host, source.event_id
    channel = source.channel.lower()
    base: Row = {"ts": ts, "host": host}

    if channel == _SYSMON:
        if eid == 1:
            return "process_events", {
                **base,
                "source": "sysmon",
                "user": _text(rec, "User"),
                "process_guid": _text(rec, "ProcessGuid"),
                "process_name": _file_name(_text(rec, "Image")),
                "process_path": _text(rec, "Image"),
                "process_id": _int(rec, "ProcessId"),
                "parent_process_guid": _text(rec, "ParentProcessGuid"),
                "parent_process_name": _file_name(_text(rec, "ParentImage")),
                "parent_process_path": _text(rec, "ParentImage"),
                "parent_process_id": _int(rec, "ParentProcessId"),
                "command_line": _text(rec, "CommandLine"),
            }
        process = {"process_guid": _text(rec, "ProcessGuid"), "process_id": _int(rec, "ProcessId")}
        if eid == 3:
            return "network_events", {
                **base,
                **process,
                "src_ip": _text(rec, "SourceIp"),
                "src_port": _int(rec, "SourcePort"),
                "dst_ip": _text(rec, "DestinationIp"),
                "dst_port": _int(rec, "DestinationPort"),
                "protocol": _text(rec, "Protocol"),
            }
        if eid in _FILE_ACTIONS:
            return "file_events", {
                **base,
                **process,
                "file_path": _text(rec, "TargetFilename"),
                "action": _FILE_ACTIONS[eid],
            }
        if eid in (12, 13, 14):
            target = _text(rec, "TargetObject")
            action = _REGISTRY_ACTIONS.get(_text(rec, "EventType") or "")
            action = action or _REGISTRY_DEFAULT_ACTIONS.get(eid)
            key_path, value_name = target, None
            if target is not None and action in _VALUE_ACTIONS and "\\" in target:
                key_path, _, value_name = target.rpartition("\\")
            return "registry_events", {
                **base,
                **process,
                "key_path": key_path,
                "value_name": value_name,
                "action": action,
            }
        if eid == 10:
            return "process_access_events", {
                **base,
                "source_process_guid": _text(rec, "SourceProcessGUID"),
                "source_process_id": _int(rec, "SourceProcessId"),
                "source_image": _text(rec, "SourceImage"),
                "target_process_guid": _text(rec, "TargetProcessGUID"),
                "target_process_id": _int(rec, "TargetProcessId"),
                "target_image": _text(rec, "TargetImage"),
                "granted_access": _text(rec, "GrantedAccess"),
                "call_trace": _text(rec, "CallTrace"),
            }

    if channel == _SECURITY:
        if eid == 4688:
            user = _user(rec, "TargetDomainName", "TargetUserName") or _user(
                rec, "SubjectDomainName", "SubjectUserName"
            )
            return "process_events", {
                **base,
                "source": "security",
                "user": user,
                "process_guid": None,
                "process_name": _file_name(_text(rec, "NewProcessName")),
                "process_path": _text(rec, "NewProcessName"),
                "process_id": _int(rec, "NewProcessId"),
                "parent_process_guid": None,
                "parent_process_name": _file_name(_text(rec, "ParentProcessName")),
                "parent_process_path": _text(rec, "ParentProcessName"),
                "parent_process_id": _int(rec, "ProcessId"),
                "command_line": _text(rec, "CommandLine"),
            }
        if eid in (4624, 4625):
            return "logon_events", {
                **base,
                "user": _user(rec, "TargetDomainName", "TargetUserName"),
                "logon_type": _int(rec, "LogonType"),
                "source_ip": _text(rec, "IpAddress"),
                "status": "success" if eid == 4624 else "failure",
            }
    return None


def build_database(raw_files: Sequence[Path], out_path: Path) -> LoadReport:
    """Build a normalized SQLite database from JSON-lines files.

    The build is deterministic: records are sorted by ``(ts, source file name, line number)``,
    the page size is fixed, no load-time values are stored and the file is vacuumed, so building
    the same input twice gives byte-identical files.

    Args:
        raw_files: OTRF JSON-lines files (one record per line).
        out_path: SQLite file to write; replaced if it exists.

    Returns:
        Row counts per table, skipped records per reason, and how many records got their ``ts``
        from the collector's ``@timestamp`` (the fallback for a host with no Sysmon records).
    """
    skipped: Counter[str] = Counter()
    sources = _read_sources(raw_files, skipped)
    records_read = len(sources) + sum(skipped.values())
    offsets = _learn_offsets(sources)

    stamped: list[tuple[str, _Source]] = []
    collector_records = 0
    for source in sources:
        ts, used_collector_stamp = _timestamp(source, offsets)
        if ts is None:
            skipped["no_timestamp"] += 1
            continue
        collector_records += used_collector_stamp
        stamped.append((ts, source))
    stamped.sort(key=lambda item: (item[0], item[1].file.name, item[1].line))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.unlink(missing_ok=True)
    counts = dict.fromkeys(TABLES, 0)

    con = sqlite3.connect(out_path)
    try:
        con.execute(f"PRAGMA page_size = {PAGE_SIZE}")
        con.execute("PRAGMA journal_mode = DELETE")
        for ddl in TABLES.values():
            con.execute(ddl)
        for event_id, (ts, source) in enumerate(stamped, start=1):
            raw_json = json.dumps(
                source.record, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            )
            con.execute(
                "INSERT INTO raw_events VALUES (?, ?, ?, ?, ?, ?)",
                (event_id, ts, source.host, source.channel, source.event_id, raw_json),
            )
            counts["raw_events"] += 1
            mapped = _map_record(source, ts)
            if mapped is not None:
                table, values = mapped
                columns = TYPED_COLUMNS[table]
                placeholders = ", ".join("?" * (len(columns) + 1))
                con.execute(
                    f"INSERT INTO {table} (event_id, {', '.join(columns)}) VALUES ({placeholders})",  # noqa: S608 - names come from constants
                    (event_id, *(values[column] for column in columns)),
                )
                counts[table] += 1
        for statement in index_statements():
            con.execute(statement)
        con.commit()
        con.execute("VACUUM")
    finally:
        con.close()

    return LoadReport(
        out_path=out_path,
        records_read=records_read,
        rows=counts,
        skipped=dict(sorted(skipped.items())),
        collector_timestamp_records=collector_records,
    )
