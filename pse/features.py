"""Time exposure, position mapping and transparent event feature definitions."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from math import hypot, isfinite

OFFSETS = {1: 0, 2: 45*60, 3: 90*60, 4: 105*60}
ROLE_BY_POSITION = {
    1: "GK", 2: "FB", 3: "CB", 4: "CB", 5: "CB", 6: "FB", 7: "FB", 8: "FB",
    9: "DM", 10: "DM", 11: "DM", 12: "W", 13: "CM", 14: "CM", 15: "CM",
    16: "W", 17: "W", 18: "AM", 19: "AM", 20: "AM", 21: "W",
    22: "ST", 23: "ST", 24: "ST", 25: "ST",
}
METRICS = (
    "passes", "completed_passes", "open_passes", "open_completed_passes",
    "progressive_passes", "final_third_passes", "box_entry_passes", "long_passes",
    "crosses", "shot_assists", "carries", "progressive_carries", "final_third_carries",
    "box_entry_carries", "dribbles", "completed_dribbles", "nonpenalty_shots",
    "nonpenalty_xg", "nonpenalty_goals", "pressures", "tackles", "interceptions",
    "blocks", "clearances", "recoveries", "dispossessed", "miscontrols",
)
# These event types contribute to at least one feature. Other provider events
# are retained in the source audit but not treated as player actions.
ACTIONS = {"Pass", "Carry", "Dribble", "Shot", "Pressure", "Duel",
           "Interception", "Block", "Clearance", "Ball Recovery", "Dispossessed", "Miscontrol"}


def name(obj, key):
    return (obj.get(key) or {}).get("name")


def timestamp_seconds(value: str) -> float:
    h, m, s = value.split(":")
    result = int(h)*3600 + int(m)*60 + float(s)
    if not isfinite(result) or result < 0:
        raise ValueError("Invalid event timestamp")
    return result


def lineup_seconds(value: str) -> float:
    m, s = value.split(":")
    result = int(m)*60 + float(s)
    if not isfinite(result) or result < 0:
        raise ValueError("Invalid lineup timestamp")
    return result


@dataclass(frozen=True)
class Clock:
    ends: dict[int, float]
    starts: dict[int, float]

    @classmethod
    def from_events(cls, events):
        ends = {}
        periods = {int(e["period"]) for e in events if int(e["period"]) in OFFSETS}
        if periods not in ({1, 2}, {1, 2, 3, 4}):
            raise ValueError(f"Unexpected match periods: {periods}")
        for p in sorted(periods):
            candidates = [timestamp_seconds(e["timestamp"]) for e in events
                          if e["period"] == p and name(e, "type") == "Half End"]
            if not candidates or max(candidates) <= 0:
                raise ValueError("Missing or invalid Half End")
            ends[p] = max(candidates)
        starts = {p: sum(ends[i] for i in ends if i < p) for p in ends}
        return cls(ends, starts)

    @property
    def total(self):
        return sum(self.ends.values())

    def lineup_time(self, stamp, period):
        if stamp is None:
            if period is not None:
                raise ValueError("Null lineup timestamp with nonnull period")
            return self.total
        if period not in self.ends:
            raise ValueError("Invalid lineup period")
        local = lineup_seconds(stamp) - OFFSETS[period]
        # Lineup periods are represented at whole-second resolution; tolerate
        # at most 1s rounding at the period boundary, never inflate exposure.
        if local < -1 or local > self.ends[period]+1:
            raise ValueError("Endpoint outside period")
        return self.starts[period] + min(max(local, 0), self.ends[period])

    def event_time(self, event):
        p = event["period"]
        t = timestamp_seconds(event["timestamp"])
        if p not in self.ends or t > self.ends[p]+1:
            raise ValueError("Event beyond recorded period")
        return self.starts[p] + min(t, self.ends[p])


@dataclass(frozen=True)
class Interval:
    start: float
    end: float
    position: int

    @property
    def role(self):
        return ROLE_BY_POSITION[self.position]


def intervals_for(player, clock):
    """Intervals use provider lineup position segments, including player-off gaps."""
    out = []
    for pos in player["positions"]:
        position = int(pos["position_id"])
        if position not in ROLE_BY_POSITION:
            raise ValueError(f"Unmapped position {position}")
        if pos["from"] is None or (pos["to"] is None and pos["end_reason"] != "Final Whistle"):
            raise ValueError("Invalid open interval")
        start = clock.lineup_time(pos["from"], pos["from_period"])
        end = clock.lineup_time(pos["to"], pos["to_period"])
        if end < start - 1e-6:
            raise ValueError("Negative lineup interval")
        if end > start:
            out.append(Interval(start, end, position))
    out.sort(key=lambda i: (i.start, i.end))
    if any(b.start < a.end - 1e-6 for a, b in zip(out, out[1:])):
        raise ValueError("Overlapping player position intervals")
    return out


def role_at(intervals, time, position):
    """Use half-open intervals. At a rounded boundary use the event's position
    if it matches an interval within one second. Return a status for auditing.
    """
    exact = [i for i in intervals if i.start <= time < i.end]
    near = [i for i in intervals if i.start-1 <= time <= i.end+1]
    matches = [i for i in near if i.position == position]
    if matches:
        chosen = next((i for i in matches if i in exact), matches[0])
        return chosen.role, "exact" if chosen in exact else "rounded"
    if exact:
        return exact[0].role, "position_mismatch"
    return None, "outside_exposure"


def xy(coord):
    if not isinstance(coord, list) or len(coord) < 2:
        return None
    x, y = coord[:2]
    if not isinstance(x, (int, float)) or not isinstance(y, (int, float)) or not isfinite(x) or not isfinite(y):
        return None
    # Out-of-pitch provider coordinates are not silently clipped.
    return (x, y) if 0 <= x <= 120 and 0 <= y <= 80 else None


def progression(start, end):
    return hypot(120-start[0], 40-start[1]) - hypot(120-end[0], 40-end[1])


def in_box(p):
    return p[0] >= 102 and 18 <= p[1] <= 62


def movement_counts(c, prefix, start, end, audit):
    if start is None or end is None:
        audit["missing_or_invalid_movement_coordinates"] += 1
        return
    if progression(start, end) >= 10:
        c[f"progressive_{prefix}"] += 1
    if start[0] < 80 <= end[0]:
        c[f"final_third_{prefix}"] += 1
    if not in_box(start) and in_box(end):
        c[f"box_entry_{prefix}"] += 1


def count_event(event, audit):
    c = Counter()
    typ = name(event, "type")
    if typ == "Pass":
        p = event["pass"]
        complete = p.get("outcome") is None
        c["passes"] += 1
        c["completed_passes"] += complete
        # Exclude restart deliveries (not all subsequent actions in a restart play pattern).
        open_pass = name(p, "type") not in {"Corner", "Free Kick", "Goal Kick", "Kick Off", "Throw-in"}
        if open_pass:
            c["open_passes"] += 1
            c["open_completed_passes"] += complete
            if complete:
                movement_counts(c, "passes", xy(event.get("location")), xy(p.get("end_location")), audit)
            if isinstance(p.get("length"), (float, int)) and p["length"] >= 30:
                c["long_passes"] += 1
            if p.get("cross"):
                c["crosses"] += 1
        if p.get("shot_assist") or p.get("goal_assist"):
            c["shot_assists"] += 1
    elif typ == "Carry":
        c["carries"] += 1
        movement_counts(c, "carries", xy(event.get("location")), xy(event["carry"].get("end_location")), audit)
    elif typ == "Dribble":
        c["dribbles"] += 1
        c["completed_dribbles"] += name(event["dribble"], "outcome") == "Complete"
    elif typ == "Shot":
        shot = event["shot"]
        if name(shot, "type") != "Penalty":
            c["nonpenalty_shots"] += 1
            xg = shot.get("statsbomb_xg")
            if not isinstance(xg, (int, float)) or not 0 <= xg <= 1:
                raise ValueError("Non-penalty shot without valid xG")
            c["nonpenalty_xg"] += xg
            c["nonpenalty_goals"] += name(shot, "outcome") == "Goal"
    elif typ == "Duel":
        c["tackles"] += name(event["duel"], "type") == "Tackle"
    elif typ == "Ball Recovery":
        c["recoveries"] += not event.get("ball_recovery", {}).get("recovery_failure", False)
    else:
        metric = {"Pressure": "pressures", "Interception": "interceptions", "Block": "blocks",
                  "Clearance": "clearances", "Dispossessed": "dispossessed", "Miscontrol": "miscontrols"}.get(typ)
        if metric:
            c[metric] += 1
    return c


def reconstruct_team(events, team_id, roster_ids, clock, audit):
    """Chronological state machine; positions never activate absent players.

    Starting XI establishes the eleven registered slots, substitutions replace
    slots, dismissals remove slots, and Player Off/On closes/reopens exposure.
    Tactical Shift only changes positions of registered players. This avoids
    provider lineup segments whose order crosses half/extra-time boundaries.
    """
    registered: dict[int, int] = {}
    open_since: dict[int, float] = {}
    history: dict[int, list[Interval]] = {pid: [] for pid in roster_ids}
    started = False

    def close(pid, t):
        if pid in open_since:
            start = open_since.pop(pid)
            if t < start:
                raise ValueError("Nonmonotonic event reconstruction")
            if t > start:
                history[pid].append(Interval(start, t, registered[pid]))

    def open_player(pid, t):
        if pid in open_since:
            raise ValueError("Duplicate opening")
        open_since[pid] = t

    def tactics(e):
        entries = e["tactics"]["lineup"]
        d = {int(p["player"]["id"]): int(p["position"]["id"]) for p in entries}
        if len(d) != len(entries) or not set(d) <= roster_ids or not set(d.values()) <= set(ROLE_BY_POSITION):
            raise ValueError("Invalid tactical lineup or roster")
        return d

    for e in sorted((e for e in events if e["period"] in clock.ends and int(e["team"]["id"])==team_id),
                    key=lambda e:(e["period"],timestamp_seconds(e["timestamp"]),e["index"])):
        typ = name(e,"type")
        if typ not in ("Starting XI","Tactical Shift","Substitution","Player Off","Player On","Foul Committed","Bad Behaviour"):
            continue
        if typ in ("Foul Committed","Bad Behaviour"):
            card = name(e.get("foul_committed",e.get("bad_behaviour",{})),"card")
            if card not in ("Red Card","Second Yellow"):
                continue
        t = clock.event_time(e)
        if typ == "Starting XI":
            if started or t!=0:
                raise ValueError("Unexpected Starting XI")
            registered = tactics(e)
            if len(registered)!=11:
                raise ValueError("Starting XI does not have 11 players")
            for pid in registered:
                open_player(pid,t)
            started = True
            audit["starting_xi"] += 1
            continue
        if not started:
            raise ValueError("State event before Starting XI")
        if typ == "Tactical Shift":
            new = tactics(e)
            if set(new)!=set(registered):
                # Do not infer substitution, return or red card from a diagram.
                audit["tactical_lineup_membership_mismatch"] += 1
            for pid in set(new)&set(registered):
                if new[pid]!=registered[pid]:
                    active=pid in open_since
                    close(pid,t)
                    registered[pid]=new[pid]
                    if active:
                        open_player(pid,t)
            audit["tactical_shifts"] += 1
            continue
        pid = int(e["player"]["id"])
        if typ == "Substitution":
            replacement=int(e["substitution"]["replacement"]["id"])
            if pid not in registered or replacement in registered or replacement not in roster_ids:
                raise ValueError("Invalid substitution membership")
            position=registered[pid]
            close(pid,t)
            del registered[pid]
            registered[replacement]=position
            open_player(replacement,t)
            audit["substitutions"] += 1
        elif typ=="Player Off":
            if pid in open_since:
                close(pid,t)
                audit["temporary_off"] += 1
            else:
                audit["redundant_player_off"] += 1
        elif typ=="Player On":
            if pid in registered and pid not in open_since:
                open_player(pid,t)
                audit["temporary_on"] += 1
            else:
                audit["unresolved_player_on"] += 1
        else:  # Red card / second yellow
            if pid in registered:
                close(pid,t)
                del registered[pid]
                audit["on_field_dismissals"] += 1
            else:
                audit["off_field_dismissals"] += 1
        if len(registered)>11 or len(open_since)>len(registered):
            raise ValueError("Team exceeds available slots")
    if not started:
        raise ValueError("Missing Starting XI")
    for pid in list(open_since):
        close(pid,clock.total)
    for pid, intervals in history.items():
        if any(b.start<a.end-1e-6 for a,b in zip(intervals,intervals[1:])):
            raise ValueError("Overlapping reconstructed intervals")
    return history
