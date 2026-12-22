import unittest
from collections import Counter
from pse.features import (
    Clock, Interval, count_event, intervals_for, role_at, reconstruct_team,
)
from pse.build import Row, output_row, occupancy


def event(typ, p, time, index, **kwargs):
    return {"type":{"name":typ},"period":p,"timestamp":time,"index":index,"team":{"id":1},**kwargs}


def lineup(players):
    return {"lineup":[{"player":{"id":pid},"position":{"id":pos}} for pid,pos in players]}


def clocks():
    return [event("Half End",1,"00:48:00.000",991),
            event("Half End",2,"00:50:00.000",992)]


class ClockTests(unittest.TestCase):
    def test_halftime_added_time(self):
        c=Clock.from_events(clocks())
        self.assertEqual(c.total,98*60)
        self.assertEqual(c.lineup_time("45:00",2),48*60)
        self.assertEqual(c.lineup_time("47:00",1),47*60)
        self.assertEqual(c.event_time(event("Pass",2,"00:03:00.000",1)),51*60)

    def test_extra_time(self):
        c=Clock.from_events(clocks()+[event("Half End",3,"00:16:00.000",993),event("Half End",4,"00:17:00.000",994)])
        self.assertEqual(c.total,131*60)
        self.assertEqual(c.lineup_time("105:00",4),114*60)

    def test_missing_end_rejected(self):
        with self.assertRaises(ValueError):
            Clock.from_events([clocks()[0],event("Pass",2,"00:00:00.000",3)])

    def test_provider_negative_segment(self):
        c=Clock.from_events(clocks())
        player={"positions":[{"position_id":23,"from":"45:00","from_period":2,"to":"47:00","to_period":1,"end_reason":"Tactical Shift"}]}
        with self.assertRaisesRegex(ValueError,"Negative"):
            intervals_for(player,c)

    def test_provider_overlapping_segment(self):
        c=Clock.from_events(clocks())
        player={"positions":[{"position_id":23,"from":"00:00","from_period":1,"to":"45:00","to_period":2,"end_reason":"Tactical Shift"},{"position_id":23,"from":"47:00","from_period":1,"to":None,"to_period":None,"end_reason":"Final Whistle"}]}
        with self.assertRaisesRegex(ValueError,"Overlapping"):
            intervals_for(player,c)


class StateTests(unittest.TestCase):
    def test_out_of_order_events_substitution_tactics_and_temporary_off(self):
        e=clocks()+[
            event("Starting XI",1,"00:00:00.000",1,tactics=lineup([(i,23) for i in range(1,12)])),
            event("Tactical Shift",2,"00:00:00.000",8,tactics=lineup([(i,19 if i==12 else 23) for i in range(2,13)])),
            event("Substitution",2,"00:00:00.000",7,player={"id":1},substitution={"replacement":{"id":12}}),
            event("Tactical Shift",1,"00:47:00.000",6,tactics=lineup([(i,21 if i==1 else 23) for i in range(1,12)])),
            event("Player Off",1,"00:10:00.000",2,player={"id":2}),
            event("Player On",1,"00:11:00.000",3,player={"id":2}),
            event("Foul Committed",2,"00:15:00.000",10,player={"id":3},foul_committed={"card":{"name":"Red Card"}}),
        ]
        c=Clock.from_events(e)
        a=Counter()
        h=reconstruct_team(e,1,set(range(1,13)),c,a)
        self.assertEqual(h[1],[Interval(0,47*60,23),Interval(47*60,48*60,21)])
        self.assertEqual(h[12],[Interval(48*60,c.total,19)])
        self.assertEqual(sum(i.end-i.start for i in h[2]),97*60)
        self.assertEqual(h[3][-1].end,63*60)
        self.assertEqual(a["substitutions"],1)
        self.assertEqual(a["on_field_dismissals"],1)
        peak,over,total=occupancy([i for v in h.values() for i in v],c)
        self.assertEqual((peak,over),(11,0))
        self.assertEqual(total,11*c.total-60-35*60)

    def test_tactics_cannot_activate_a_bench_player(self):
        e=clocks()+[
            event("Starting XI",1,"00:00:00.000",1,tactics=lineup([(i,23) for i in range(1,12)])),
            event("Tactical Shift",1,"00:05:00.000",2,tactics=lineup([(i,23) for i in range(2,13)])),
        ]
        a=Counter()
        h=reconstruct_team(e,1,set(range(1,13)),Clock.from_events(e),a)
        self.assertEqual(h[12],[])
        self.assertEqual(a["tactical_lineup_membership_mismatch"],1)

    def test_duplicate_substitution_rejected(self):
        e=clocks()+[
            event("Starting XI",1,"00:00:00.000",1,tactics=lineup([(i,23) for i in range(1,12)])),
            event("Substitution",1,"00:05:00.000",2,player={"id":1},substitution={"replacement":{"id":2}}),
        ]
        with self.assertRaisesRegex(ValueError,"Invalid substitution"):
            reconstruct_team(e,1,set(range(1,13)),Clock.from_events(e),Counter())

    def test_role_at_boundary_and_outside(self):
        i=[Interval(0,100,23),Interval(100,200,21)]
        self.assertEqual(role_at(i,100,21),("W","exact"))
        self.assertEqual(role_at(i,100,23),("ST","rounded"))
        self.assertEqual(role_at(i,204,21),(None,"outside_exposure"))
        self.assertEqual(role_at(i,50,21),("ST","position_mismatch"))


class FeatureTests(unittest.TestCase):
    def test_progressive_completed_pass_and_restart(self):
        a=Counter()
        p={"type":{"name":"Pass"},"location":[60,40],"pass":{"end_location":[90,40],"length":30}}
        c=count_event(p,a)
        self.assertEqual((c["passes"],c["progressive_passes"],c["final_third_passes"],c["long_passes"]),(1,1,1,1))
        p["pass"]["type"]={"name":"Free Kick"}
        c=count_event(p,a)
        self.assertEqual((c["passes"],c["open_passes"],c["progressive_passes"]),(1,0,0))

    def test_incomplete_pass_not_progressive(self):
        p={"type":{"name":"Pass"},"location":[70,40],"pass":{"end_location":[100,40],"length":30,"outcome":{"name":"Incomplete"}}}
        c=count_event(p,Counter())
        self.assertEqual(c["completed_passes"],0)
        self.assertEqual(c["progressive_passes"],0)

    def test_movement_bad_coordinate_audited(self):
        a=Counter()
        c=count_event({"type":{"name":"Carry"},"location":[90,40],"carry":{"end_location":[121,40]}},a)
        self.assertEqual(c["carries"],1)
        self.assertEqual(c["progressive_carries"],0)
        self.assertEqual(a["missing_or_invalid_movement_coordinates"],1)

    def test_nonpenalty_shot(self):
        e={"type":{"name":"Shot"},"shot":{"type":{"name":"Penalty"},"statsbomb_xg":.76,"outcome":{"name":"Goal"}}}
        self.assertEqual(count_event(e,Counter())["nonpenalty_shots"],0)
        e["shot"]["type"]["name"]="Open Play"
        self.assertEqual(count_event(e,Counter())["nonpenalty_goals"],1)

    def test_zero_denominators_and_eligibility(self):
        r=Row(1,"Test",2,"Test team","world-cup","CB",seconds=16200,matches={1,2,3},counts=Counter(passes=20,completed_passes=16))
        d=output_row(r)
        self.assertTrue(d["eligible_exposure"])
        self.assertEqual(d["pass_completion_pct"],80)
        self.assertIsNone(d["dribble_completion_pct"])
        self.assertEqual(d["passes_per90"],round(20/3,8))
        r.role="GK"
        self.assertFalse(output_row(r)["eligible_exposure"])


if __name__=="__main__":
    unittest.main()
