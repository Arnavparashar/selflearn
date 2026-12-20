"""Tests for huntloop.data.loader and huntloop.data.schema."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from huntloop.data.loader import build_database
from huntloop.data.schema import TABLES, TYPED_COLUMNS

SYSMON = "Microsoft-Windows-Sysmon/Operational"
CMD_GUID = "{aaaaaaaa-0000-0000-0000-000000000001}"
EXPLORER_GUID = "{aaaaaaaa-0000-0000-0000-000000000002}"
WHOAMI_GUID = "{aaaaaaaa-0000-0000-0000-000000000003}"
LSASS_GUID = "{aaaaaaaa-0000-0000-0000-000000000004}"
OLD_GUID = "{aaaaaaaa-0000-0000-0000-000000000005}"


def _sysmon(eid: int, utc: str, local: str, **fields: Any) -> dict[str, Any]:
    return {
        "Channel": SYSMON,
        "EventID": eid,
        "Hostname": "WS5.lab.local",
        "host": "collector",
        "UtcTime": utc,
        "EventTime": local,
        **fields,
    }


def _records() -> list[dict[str, Any]]:
    # Local time is UTC-4 on this host.
    return [
        _sysmon(
            1,
            "2020-01-01 10:00:00.250",
            "2020-01-01 06:00:00",
            User="LAB\\bob",
            Image="C:\\Windows\\System32\\cmd.exe",
            ProcessGuid=CMD_GUID,
            ProcessId="100",
            ParentImage="C:\\Windows\\explorer.exe",
            ParentProcessGuid=EXPLORER_GUID,
            ParentProcessId="50",
            CommandLine="cmd.exe /c whoami",
        ),
        _sysmon(
            3,
            "2020-01-01 10:00:01.000",
            "2020-01-01 06:00:01",
            ProcessGuid=CMD_GUID,
            ProcessId="100",
            SourceIp="10.0.0.5",
            SourcePort="50000",
            DestinationIp="10.0.0.9",
            DestinationPort="443",
            Protocol="tcp",
        ),
        _sysmon(
            11,
            "2020-01-01 10:00:02.000",
            "2020-01-01 06:00:02",
            ProcessGuid=CMD_GUID,
            ProcessId="100",
            TargetFilename="C:\\temp\\a.dll",
        ),
        _sysmon(
            23,
            "2020-01-01 10:00:03.000",
            "2020-01-01 06:00:03",
            ProcessId="100",
            TargetFilename="C:\\temp\\a.dll",
        ),
        _sysmon(
            26,
            "2020-01-01 10:00:04.000",
            "2020-01-01 06:00:04",
            ProcessId="100",
            TargetFilename="C:\\temp\\b.dll",
        ),
        _sysmon(
            12,
            "2020-01-01 10:00:05.000",
            "2020-01-01 06:00:05",
            ProcessGuid=CMD_GUID,
            ProcessId="100",
            EventType="CreateKey",
            TargetObject="HKLM\\Software\\Run",
        ),
        _sysmon(
            13,
            "2020-01-01 10:00:06.000",
            "2020-01-01 06:00:06",
            ProcessGuid=CMD_GUID,
            ProcessId="100",
            EventType="SetValue",
            TargetObject="HKLM\\Software\\Run\\Updater",
        ),
        _sysmon(  # guid but no ProcessId, as in the older datasets
            13,
            "2020-01-01 10:00:07.000",
            "2020-01-01 06:00:07",
            ProcessGuid=OLD_GUID,
            TargetObject="HKLM\\Software\\Old",
            EventTypeOrignal="INFO",
        ),
        _sysmon(
            12,
            "2020-01-01 10:00:08.000",
            "2020-01-01 06:00:08",
            TargetObject="HKLM\\Software\\Unknown",
        ),
        _sysmon(
            14, "2020-01-01 10:00:09.000", "2020-01-01 06:00:09", TargetObject="HKLM\\Software\\X"
        ),
        _sysmon(7, "2020-01-01 10:00:10.000", "2020-01-01 06:00:10", Image="unmapped.exe"),
        _sysmon(  # Sysmon 1 without ProcessId, but with both guids
            1,
            "2020-01-01 10:00:10.500",
            "2020-01-01 06:00:10",
            User="LAB\\amy",
            Image="C:\\Windows\\System32\\whoami.exe",
            ProcessGuid=WHOAMI_GUID,
            ParentProcessGuid=CMD_GUID,
            ParentProcessId="100",
            CommandLine="whoami",
        ),
        _sysmon(
            10,
            "2020-01-01 10:00:10.750",
            "2020-01-01 06:00:10",
            SourceProcessGUID=CMD_GUID,
            SourceProcessId="100",
            SourceImage="C:\\Windows\\System32\\cmd.exe",
            TargetProcessGUID=LSASS_GUID,
            TargetProcessId="756",
            TargetImage="C:\\Windows\\System32\\lsass.exe",
            GrantedAccess="0x1410",
            CallTrace="C:\\Windows\\SYSTEM32\\ntdll.dll+9c534|C:\\Windows\\System32\\KERNELBASE.dll+6aec5",
        ),
        {  # Security 4688 with hex pids and only a local stamp
            "Channel": "Security",
            "EventID": 4688,
            "Hostname": "WS5.lab.local",
            "EventTime": "2020-01-01 06:00:11",
            "NewProcessName": "C:\\Windows\\System32\\rundll32.exe",
            "NewProcessId": "0x12d8",
            "ProcessId": "0x17d4",
            "ParentProcessName": "C:\\Windows\\System32\\powershell.exe",
            "CommandLine": "rundll32.exe x",
            "SubjectUserName": "bob",
            "SubjectDomainName": "LAB",
            "TargetUserName": "-",
            "TargetDomainName": "-",
        },
        {  # lowercase channel; 4624 with a TargetUserName
            "Channel": "security",
            "EventID": 4624,
            "Hostname": "WS5.lab.local",
            "EventTime": "2020-01-01 06:00:12",
            "TargetUserName": "bob",
            "TargetDomainName": "LAB",
            "LogonType": "3",
            "IpAddress": "-",
        },
        {
            "Channel": "Security",
            "EventID": 4625,
            "Hostname": "WS5.lab.local",
            "EventTime": "2020-01-01 06:00:13",
            "TargetUserName": "eve",
            "TargetDomainName": "LAB",
            "LogonType": "10",
            "IpAddress": "1.2.3.4",
        },
        {  # TimeCreated-only stamp (milliseconds)
            "Channel": "Security",
            "EventID": 4688,
            "Hostname": "WS5.lab.local",
            "TimeCreated": "2020-01-01 06:00:14.500",
            "NewProcessId": "0x10",
            "ProcessId": "0x20",
        },
        {  # no local stamp; falls back to @timestamp
            "Channel": "Security",
            "EventID": 4624,
            "Hostname": "OTHER",
            "@timestamp": "2020-01-01T10:00:15.123Z",
            "TargetUserName": "amy",
        },
        {  # Security-only host: no Sysmon records to learn an offset from -> use @timestamp
            "Channel": "Security",
            "EventID": 4624,
            "Hostname": "DC1",
            "EventTime": "2020-01-01 06:00:20",
            "@timestamp": "2020-01-01T10:00:20.400Z",
            "TargetUserName": "svc",
            "TargetDomainName": "LAB",
            "LogonType": "5",
            "IpAddress": "-",
        },
        {
            "Channel": "Security",
            "EventID": 4688,
            "Hostname": "DC1",
            "TimeCreated": "2020-01-01 06:00:21.250",
            "@timestamp": "2020-01-01T10:00:21.600Z",
            "NewProcessName": "C:\\Windows\\System32\\svchost.exe",
            "NewProcessId": "0x300",
            "ProcessId": "0x4",
        },
        {"Channel": "Security", "EventID": 4624, "Hostname": "OTHER"},  # no timestamp at all
        {"Channel": "Security"},  # no EventID
    ]


def _write(path: Path, records: list[dict[str, Any]], extra_lines: tuple[str, ...] = ()) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(r) for r in records] + list(extra_lines)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


@pytest.fixture
def raw_file(tmp_path: Path) -> Path:
    return _write(tmp_path / "raw" / "a.json", _records(), ("{not json", "[1, 2]", "", "   "))


def _rows(db: Path, sql: str, params: tuple[Any, ...] = ()) -> list[tuple[Any, ...]]:
    con = sqlite3.connect(db)
    try:
        return con.execute(sql, params).fetchall()
    finally:
        con.close()


def test_report_counts(raw_file: Path, tmp_path: Path) -> None:
    report = build_database([raw_file], tmp_path / "out.sqlite")
    assert report.rows == {
        "process_events": 5,
        "network_events": 1,
        "logon_events": 4,
        "file_events": 3,
        "registry_events": 5,
        "process_access_events": 1,
        "raw_events": 20,
    }
    assert report.skipped == {
        "malformed_json": 1,
        "missing_channel_or_event_id": 1,
        "no_timestamp": 1,
        "not_a_json_object": 1,
    }
    assert report.records_read == 24
    assert report.collector_timestamp_records == 3  # amy (no local stamp) and the two DC1 records


def test_schema_has_exactly_the_seven_tables(raw_file: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.sqlite"
    build_database([raw_file], out)
    names = [r[0] for r in _rows(out, "SELECT name FROM sqlite_master WHERE type='table'")]
    assert sorted(names) == sorted(TABLES)
    assert len(names) == 7
    assert _rows(out, "PRAGMA page_size") == [(4096,)]
    assert _rows(out, "PRAGMA journal_mode") == [("delete",)]


def test_created_columns_match_the_declared_columns(raw_file: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.sqlite"
    build_database([raw_file], out)
    for table, columns in TYPED_COLUMNS.items():
        created = [r[1] for r in _rows(out, f"PRAGMA table_info({table})")]
        assert created == ["event_id", *columns]


def test_process_routing(raw_file: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.sqlite"
    build_database([raw_file], out)
    rows = _rows(
        out,
        "SELECT ts, host, source, user, process_guid, process_name, process_path, process_id, "
        "parent_process_guid, parent_process_name, parent_process_path, parent_process_id, "
        "command_line FROM process_events ORDER BY event_id",
    )
    assert len(rows) == 5
    assert rows[0] == (
        "2020-01-01 10:00:00.250",
        "WS5.lab.local",
        "sysmon",
        "LAB\\bob",
        CMD_GUID,
        "cmd.exe",
        "C:\\Windows\\System32\\cmd.exe",
        100,
        EXPLORER_GUID,
        "explorer.exe",
        "C:\\Windows\\explorer.exe",
        50,
        "cmd.exe /c whoami",
    )
    # Security 4688: no guids, hex pids parsed, user falls back to the subject, and the local
    # stamp plus the learned host offset gives UTC.
    assert rows[2][:5] == ("2020-01-01 10:00:11.000", "WS5.lab.local", "security", "LAB\\bob", None)
    assert (rows[2][7], rows[2][8], rows[2][11]) == (0x12D8, None, 0x17D4)
    # Security rows get the file name and the full path from NewProcessName / ParentProcessName.
    assert rows[2][5:7] == ("rundll32.exe", "C:\\Windows\\System32\\rundll32.exe")
    assert rows[2][9:11] == ("powershell.exe", "C:\\Windows\\System32\\powershell.exe")
    # TimeCreated keeps its milliseconds.
    assert rows[3][0] == "2020-01-01 10:00:14.500"
    assert (rows[3][2], rows[3][7], rows[3][11]) == ("security", 0x10, 0x20)


def test_sysmon_process_with_guid_but_no_pid(raw_file: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.sqlite"
    build_database([raw_file], out)
    row = _rows(
        out,
        "SELECT source, process_guid, process_id, parent_process_guid, parent_process_id "
        "FROM process_events WHERE process_name LIKE '%whoami.exe'",
    )
    assert row == [("sysmon", WHOAMI_GUID, None, CMD_GUID, 100)]
    # The guid still links the child to its parent row.
    parent = _rows(
        out,
        "SELECT p.process_name, p.process_path FROM process_events c JOIN process_events p "
        "ON p.process_guid = c.parent_process_guid WHERE c.process_guid = ?",
        (WHOAMI_GUID,),
    )
    assert parent == [("cmd.exe", "C:\\Windows\\System32\\cmd.exe")]


def test_source_column_tells_duplicate_launches_apart(raw_file: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.sqlite"
    build_database([raw_file], out)
    assert _rows(out, "SELECT source, count(*) FROM process_events GROUP BY source") == [
        ("security", 3),
        ("sysmon", 2),
    ]
    assert _rows(
        out,
        "SELECT count(*) FROM process_events WHERE source = 'security' AND "
        "(process_guid IS NOT NULL OR parent_process_guid IS NOT NULL)",
    ) == [(0,)]


def test_network_file_registry_routing(raw_file: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.sqlite"
    build_database([raw_file], out)
    assert _rows(
        out,
        "SELECT process_guid, process_id, src_ip, src_port, dst_ip, dst_port, protocol "
        "FROM network_events",
    ) == [(CMD_GUID, 100, "10.0.0.5", 50000, "10.0.0.9", 443, "tcp")]
    assert _rows(
        out, "SELECT process_guid, file_path, action FROM file_events ORDER BY event_id"
    ) == [
        (CMD_GUID, "C:\\temp\\a.dll", "create"),
        (None, "C:\\temp\\a.dll", "delete"),  # no ProcessGuid in the record
        (None, "C:\\temp\\b.dll", "delete_detected"),
    ]
    assert _rows(
        out,
        "SELECT process_guid, process_id, key_path, value_name, action FROM registry_events "
        "ORDER BY event_id",
    ) == [
        (CMD_GUID, 100, "HKLM\\Software\\Run", None, "create_key"),
        (CMD_GUID, 100, "HKLM\\Software\\Run", "Updater", "set_value"),
        # No ProcessId and no EventType (older datasets): the guid survives, 13 defaults to
        # set_value, 12 stays unknown.
        (OLD_GUID, None, "HKLM\\Software", "Old", "set_value"),
        (None, None, "HKLM\\Software\\Unknown", None, None),
        (None, None, "HKLM\\Software\\X", None, "rename_key"),
    ]


def test_process_access_routing(raw_file: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.sqlite"
    build_database([raw_file], out)
    assert _rows(
        out,
        "SELECT ts, host, source_process_guid, source_process_id, source_image, "
        "target_process_guid, target_process_id, target_image, granted_access, call_trace "
        "FROM process_access_events",
    ) == [
        (
            "2020-01-01 10:00:10.750",
            "WS5.lab.local",
            CMD_GUID,
            100,
            "C:\\Windows\\System32\\cmd.exe",
            LSASS_GUID,
            756,
            "C:\\Windows\\System32\\lsass.exe",
            "0x1410",
            "C:\\Windows\\SYSTEM32\\ntdll.dll+9c534|C:\\Windows\\System32\\KERNELBASE.dll+6aec5",
        )
    ]
    # Sysmon 10 also stays in raw_events; Sysmon 7 is only there.
    assert _rows(out, "SELECT count(*) FROM raw_events WHERE windows_event_id IN (7, 10)") == [(2,)]
    assert _rows(out, "SELECT count(*) FROM process_access_events") == [(1,)]


def test_process_access_joins_process_events_on_guid(raw_file: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.sqlite"
    build_database([raw_file], out)
    rows = _rows(
        out,
        "SELECT p.command_line, p.parent_process_name, p.parent_process_path "
        "FROM process_access_events a "
        "JOIN process_events p ON p.process_guid = a.source_process_guid",
    )
    assert rows == [("cmd.exe /c whoami", "explorer.exe", "C:\\Windows\\explorer.exe")]


def test_host_with_no_sysmon_records_lines_up_with_collector_timestamp(
    raw_file: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out.sqlite"
    build_database([raw_file], out)
    # DC1 has only Security records and local time is 4h behind UTC. Its ts must equal the
    # record's @timestamp, not the local stamp (which would be 4 hours early).
    assert _rows(out, "SELECT ts FROM logon_events WHERE user = 'LAB\\svc'") == [
        ("2020-01-01 10:00:20.400",)
    ]
    assert _rows(out, "SELECT ts FROM process_events WHERE host = 'DC1'") == [
        ("2020-01-01 10:00:21.600",)
    ]
    for ts, raw in _rows(out, "SELECT ts, raw_json FROM raw_events WHERE host = 'DC1'"):
        assert ts.replace(" ", "T") + "Z" == json.loads(raw)["@timestamp"]
    # DC1's events now sort next to the workstation's events from the same moment.
    ordered = _rows(
        out, "SELECT host FROM raw_events WHERE ts >= '2020-01-01 10:00:12' ORDER BY ts"
    )
    assert ordered[-2:] == [("DC1",), ("DC1",)]


def test_hosts_with_sysmon_use_the_learned_offset_not_the_collector_stamp(
    raw_file: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out.sqlite"
    build_database([raw_file], out)
    # WS5 has Sysmon records, so its Security records get the learned +4h offset.
    assert _rows(out, "SELECT ts FROM logon_events WHERE user = 'LAB\\bob'") == [
        ("2020-01-01 10:00:12.000",)
    ]


def test_local_stamp_is_never_treated_as_utc(tmp_path: Path) -> None:
    only_local = {
        "Channel": "Security",
        "EventID": 4624,
        "Hostname": "DC9",
        "EventTime": "2020-01-01 06:00:00",
        "TargetUserName": "x",
    }
    src = _write(tmp_path / "a.json", [only_local])
    report = build_database([src], tmp_path / "out.sqlite")
    assert report.skipped == {"no_timestamp": 1}
    assert report.rows["raw_events"] == 0
    assert report.collector_timestamp_records == 0


def test_no_collector_stamps_when_every_host_has_sysmon(tmp_path: Path) -> None:
    recs = [r for r in _records() if r.get("Hostname") == "WS5.lab.local" or "UtcTime" in r]
    src = _write(tmp_path / "a.json", recs)
    assert build_database([src], tmp_path / "out.sqlite").collector_timestamp_records == 0


def test_offset_is_learned_per_host_across_files(tmp_path: Path) -> None:
    sysmon = _write(tmp_path / "a.json", [_records()[0]])
    security = _write(
        tmp_path / "b.json",
        [
            {
                "Channel": "Security",
                "EventID": 4624,
                "Hostname": "WS5.lab.local",
                "EventTime": "2020-01-01 06:30:00",
                "TargetUserName": "x",
            }
        ],
    )
    out = tmp_path / "out.sqlite"
    report = build_database([sysmon, security], out)
    assert report.collector_timestamp_records == 0
    assert _rows(out, "SELECT ts FROM logon_events") == [("2020-01-01 10:30:00.000",)]


def test_logon_routing(raw_file: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.sqlite"
    build_database([raw_file], out)
    assert _rows(
        out, "SELECT user, logon_type, source_ip, status FROM logon_events ORDER BY event_id"
    ) == [
        ("LAB\\bob", 3, None, "success"),
        ("LAB\\eve", 10, "1.2.3.4", "failure"),
        ("amy", None, None, "success"),
        ("LAB\\svc", 5, None, "success"),
    ]


def test_raw_events_cover_everything_and_share_event_id(raw_file: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.sqlite"
    build_database([raw_file], out)
    assert _rows(out, "SELECT channel, count(*) FROM raw_events GROUP BY channel ORDER BY 1") == [
        (SYSMON, 13),
        ("Security", 7),
    ]
    joined = _rows(
        out,
        "SELECT r.windows_event_id FROM process_events p JOIN raw_events r USING (event_id) "
        "ORDER BY p.event_id",
    )
    assert joined == [(1,), (1,), (4688,), (4688,), (4688,)]
    assert _rows(out, "SELECT min(event_id), max(event_id) FROM raw_events") == [(1, 20)]
    raw = json.loads(_rows(out, "SELECT raw_json FROM raw_events WHERE event_id = 1")[0][0])
    assert raw["CommandLine"] == "cmd.exe /c whoami"


def test_timestamp_fallback_to_collector_stamp(raw_file: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.sqlite"
    build_database([raw_file], out)
    ts = _rows(out, "SELECT ts FROM logon_events WHERE user = 'amy'")
    assert ts == [("2020-01-01 10:00:15.123",)]


def test_indexes_exist(raw_file: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.sqlite"
    build_database([raw_file], out)
    names = {r[0] for r in _rows(out, "SELECT name FROM sqlite_master WHERE type='index'")}
    assert "idx_process_events_parent_process_id" in names
    assert "idx_network_events_process_id" in names
    assert "idx_raw_events_ts" in names
    assert "idx_logon_events_process_id" not in names
    for expected in (
        "idx_process_events_process_guid",
        "idx_process_events_parent_process_guid",
        "idx_network_events_process_guid",
        "idx_file_events_process_guid",
        "idx_registry_events_process_guid",
        "idx_process_access_events_source_process_guid",
        "idx_process_access_events_target_process_guid",
        "idx_process_access_events_source_process_id",
        "idx_process_access_events_target_process_id",
        "idx_process_access_events_ts",
        "idx_process_access_events_host",
    ):
        assert expected in names
    assert "idx_logon_events_process_guid" not in names


def test_rebuild_is_byte_identical(raw_file: Path, tmp_path: Path) -> None:
    first = tmp_path / "one.sqlite"
    second = tmp_path / "two.sqlite"
    build_database([raw_file], first)
    build_database([raw_file], second)
    assert hashlib.sha256(first.read_bytes()).hexdigest() == (
        hashlib.sha256(second.read_bytes()).hexdigest()
    )
    # Rebuilding over an existing file also gives the same bytes.
    build_database([raw_file], first)
    assert first.read_bytes() == second.read_bytes()


def test_input_order_does_not_matter(tmp_path: Path) -> None:
    recs = _records()
    a = _write(tmp_path / "a.json", recs[:8])
    b = _write(tmp_path / "b.json", recs[8:])
    one = tmp_path / "one.sqlite"
    two = tmp_path / "two.sqlite"
    build_database([a, b], one)
    build_database([b, a], two)
    assert one.read_bytes() == two.read_bytes()


def test_ties_break_on_file_name_then_line(tmp_path: Path) -> None:
    rec = _sysmon(1, "2020-01-01 10:00:00.000", "2020-01-01 06:00:00", Image="x")
    first = _write(tmp_path / "a.json", [{**rec, "Image": "from_a"}])
    second = _write(tmp_path / "b.json", [{**rec, "Image": "from_b"}])
    out = tmp_path / "out.sqlite"
    build_database([second, first], out)
    assert _rows(out, "SELECT process_name FROM process_events ORDER BY event_id") == [
        ("from_a",),
        ("from_b",),
    ]


@pytest.mark.parametrize(
    ("image", "name", "path"),
    [
        ("C:\\Windows\\System32\\cmd.exe", "cmd.exe", "C:\\Windows\\System32\\cmd.exe"),
        ("C:/Windows/cmd.exe", "cmd.exe", "C:/Windows/cmd.exe"),
        ("System", "System", "System"),
        ("C:\\Windows\\", "C:\\Windows\\", "C:\\Windows\\"),
        ("-", None, None),
    ],
)
def test_process_name_is_the_file_name_and_path_is_the_full_value(
    tmp_path: Path, image: str, name: str | None, path: str | None
) -> None:
    rec = _sysmon(1, "2020-01-01 10:00:00.000", "2020-01-01 06:00:00", Image=image)
    src = _write(tmp_path / "a.json", [rec])
    out = tmp_path / "out.sqlite"
    build_database([src], out)
    assert _rows(out, "SELECT process_name, process_path FROM process_events") == [(name, path)]


def test_unparseable_ids_become_null(tmp_path: Path) -> None:
    rec = _sysmon(
        3, "2020-01-01 10:00:00.000", "2020-01-01 06:00:00", ProcessId="zzz", SourcePort="-"
    )
    src = _write(tmp_path / "a.json", [rec])
    out = tmp_path / "out.sqlite"
    build_database([src], out)
    assert _rows(out, "SELECT process_id, src_port FROM network_events") == [(None, None)]
