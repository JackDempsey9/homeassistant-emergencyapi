"""The highest warning level among nearby incidents, from what DataQuoll publishes.

An incident carries `warningLevel` only as the agency states it, and `warningLevelStated` says why it has the level it
has (DataQuoll API, IncidentFeature.warningLevelStated):
  - `stated`: the agency gives this level.
  - `not_stated`: the agency gives no warning level for this record, so `warningLevel` is `none` or absent. From
    DataQuoll's Stage C (11 January 2027) it is absent: a level the agency does not state is left out, never `none`.
  - `not_confirmed`: DataQuoll cannot confirm the level the agency gives, so `warningLevel` is absent.

The rule mirrors DataQuoll's own /events maximum (warningOverIncidents in the API):
  - Per incident (the NSW RFS GeoJSON record and its CAP twin, and the two ACT ESA records, are one incident): the
    highest level any of its records states. A `not_stated` record states nothing and hides nothing, so it neither
    settles nor withholds its incident's level. The incident is unknown only when no record states a level and one is
    `not_confirmed`.
  - Over the incidents: the highest stated level, known only when no incident is unknown or a stated level is already
    an Emergency Warning. Where no incident states a level and none is unknown, the maximum is `none` while DataQuoll
    still publishes `none` for a not-stated record (before Stage C), and absent (None) after it, with status
    `not_stated`.

A record with no `warningLevelStated` (an older API, or an API rollback), or with a value this version does not know,
is read exactly as v1.0.4 read every record: a level it carries counts as stated, and no level is unknown, never none.

Pure Python, no Home Assistant import, so tests/test_levels.py runs on its own.
"""
from __future__ import annotations

WARNING_PRIORITY = {"none": 0, "advice": 1, "watch_and_act": 2, "emergency_warning": 3}
TOP = "emergency_warning"
STATED_VALUES = ("stated", "not_stated", "not_confirmed")

# DataQuoll's SAME_INCIDENT_GROUPS (packages/api/src/lib/map-rules.ts): one incident from two feeds.
SAME_INCIDENT_GROUPS = (
    ("act", ("act-current-", "act-all-")),
    ("nsw-rfs", ("nsw-rfs-cap-", "nsw-rfs-")),
)


def incident_key(feature_id: str) -> str:
    for group, prefixes in SAME_INCIDENT_GROUPS:
        for prefix in prefixes:
            if feature_id.startswith(prefix):
                return f"{group}:{feature_id[len(prefix):]}"
    return feature_id


def record_level(feature: dict) -> tuple[str | None, str, bool]:
    """(level, status, published_status) for one record.

    `level` is the published level when it is one this version knows, else None. `status` is the record's
    warningLevelStated, or, where it is missing or unknown, the v1.0.4 reading: `stated` when a known level is there,
    `not_confirmed` when it is not. `published_status` says whether the API sent a value this version knows.
    """
    props = feature.get("properties") or {}
    raw = props.get("warningLevel")
    level = raw if raw in WARNING_PRIORITY else None
    published = props.get("warningLevelStated")
    if published in STATED_VALUES:
        # A `stated` record with no level we can read cannot say what the level is: unknown, as v1.0.4 reads it.
        if published == "stated" and level is None:
            return None, "not_confirmed", True
        return level, published, True
    return level, ("stated" if level is not None else "not_confirmed"), False


def warning_over(features: list[dict]) -> tuple[str | None, str | None]:
    """(max_warning_level, max_warning_level_stated) over the features.

    The level is the highest stated level, `none` where only not-stated records publish `none` (before Stage C), or
    None when there is no level to report or it cannot be known. The status is DataQuoll's maxWarningLevelStated value
    (`stated`, `not_stated` or `not_confirmed`), or None when no record carries warningLevelStated (an older API) or
    there are no features.
    """
    if not features:
        return None, None
    incidents: dict[str, dict] = {}
    any_status = False
    any_stated = False
    not_stated_none = False
    for i, f in enumerate(features):
        key = incident_key(str(f.get("id") or f"#{i}"))
        level, status, published = record_level(f)
        any_status = any_status or published
        cur = incidents.setdefault(key, {"best": None, "withheld": False})
        if status == "stated":
            any_stated = True
            if cur["best"] is None or WARNING_PRIORITY[level] > WARNING_PRIORITY[cur["best"]]:
                cur["best"] = level
        elif status == "not_confirmed":
            cur["withheld"] = True
        elif level == "none":
            # not_stated: publishes nothing for its incident. Before Stage C DataQuoll still writes `none` on it, and
            # then an answer made only of such records has the maximum `none`, as DataQuoll's /events gives it.
            not_stated_none = True
    stated = [c["best"] for c in incidents.values() if c["best"] is not None]
    unknown = any(c["best"] is None and c["withheld"] for c in incidents.values())
    best = max(stated, key=lambda w: WARNING_PRIORITY[w]) if stated else None
    if unknown and best != TOP:
        return None, ("not_confirmed" if any_status else None)
    if best is None and not_stated_none:
        best = "none"
    if not any_status:
        return best, None
    return best, ("stated" if any_stated else "not_stated")


def max_warning_level(features: list[dict]) -> str | None:
    """The highest stated level, or None when there is none to report or it cannot be known."""
    return warning_over(features)[0]
