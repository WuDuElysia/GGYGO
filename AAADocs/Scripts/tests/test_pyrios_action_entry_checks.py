"""只调用制作入口实际使用的校验函数，不启动 Unreal 或改动资产。"""
import copy
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from verify_pyrios_original_nodes_offline import ROOT, check_playback, check_resource_references, functions, read_handbook, require
import verify_pyrios_formal_inputs as formal
import verify_pyrios_combat_resources as combat


class CombatResourceTests(unittest.TestCase):
    def test_single_target_no_substitute_for_confirmed_loss(self):
        result = combat.read(combat.OUT / "blend/net5.json")
        combat.check_pair(result)
        for kind in ("漏扣血", "旁人中招", "只在服务器扣费", "重复命中"):
            with self.subTest(kind=kind), self.assertRaises(RuntimeError):
                data = copy.deepcopy(result)
                if kind == "漏扣血":
                    data["hits"].pop(0)
                elif kind == "旁人中招":
                    data["rows"][10]["host_health"] -= 1
                elif kind == "只在服务器扣费":
                    for r in data["rows"]:
                        if r["client"]["m"] == combat.EX:
                            r["client"]["energy"] = 35
                else:
                    data["hits"].append(data["hits"][0])
                combat.check_pair(data)

    def test_closed_branch_no_debit_or_pending_ability(self):
        result = combat.read(combat.OUT / "blend/closed.json")
        combat.check_pair(result, closed=True)
        for side in ("server", "client"):
            for kind in ("扣除未开放动作费用", "原能力延迟退出"):
                with self.subTest(side=side, kind=kind), self.assertRaises(RuntimeError):
                    data = copy.deepcopy(result)
                    for row in data["rows"]:
                        r = row[side]
                        if r["m"] == combat.FIRST:
                            if kind == "原能力延迟退出":
                                r["active"][combat.SKILL] = 0
                            else:
                                r["charge"] = 0
                    combat.check_pair(data, closed=True)


class Fields:
    def __init__(self, **fields):
        self.fields = fields

    def get_editor_property(self, key):
        return self.fields[key]


class Window(Fields):
    pass


def tag(name):
    return NS(export_text=lambda: name)


class ActionEntryChecks(unittest.TestCase):
    def test_cross_action_points(self):
        events = [NS(stock_notify_name="EvadeFrontMove", time=.4, state_class=None)]
        facts = NS(succeeded=True, error="", notifies=events)
        ue = NS(GGYGOLinearMontageAuthorLibrary=NS(read_montage_timeline_facts=lambda _: facts))
        check = functions("wire_pyrios_original_input_windows.py", {"check_points"},
                          dict(require=require, ue=ue))["check_points"]
        montage = NS(get_name=lambda: "前闪")
        expected = [("EvadeFrontMove", 24)]
        self.assertEqual(check(montage, expected), [])
        for time, state in ((.3, None), (.4, "窗口")):
            events[0].time, events[0].state_class = time, state
            with self.assertRaises(RuntimeError):
                check(montage, expected)
        events.clear()
        self.assertEqual(check(montage, expected), expected)

    def test_formal_interrupt_rejects_missing_or_late_terminal(self):
        good = formal.read("special_break_ground/result.json")
        def verify(data):
            formal.check_action(data, "J", [formal.SPECIAL, formal.BACK], [990], 2)
        verify(good)
        for defect in ("late", "foreign", "missing", "grant", "hit", "key", "motion", "audio"):
            data = copy.deepcopy(good)
            events = data["fx"]["records"]
            terminal = next(e for e in events if e["kind"] == "TerminalDispatched")
            if defect == "late":
                terminal["native_event_frame"] = str(int(terminal["native_event_frame"]) + 1)
            elif defect == "foreign":
                terminal["avatar"] = "另一角色"
            elif defect == "missing":
                events.remove(terminal)
            elif defect == "grant":
                data["specs"].remove(formal.SKILL)
            elif defect == "hit":
                data["hits"][0][3] = "另一角色"
            elif defect == "key":
                data["keys"][0][2] = formal.LIGHT
            elif defect == "motion":
                data["rows"][-1]["motion"] = True
            else:
                for row in data["rows"]:
                    row["audio"] = {}
            with self.subTest(defect=defect), self.assertRaises(RuntimeError):
                verify(data)

    def test_manual_switch_needs_denial_and_exit(self):
        scenes = formal.read("switches_ground.json")
        formal.check_switches(scenes)
        for name, scene in scenes.items():
            for defect in ("early", "late", "fx"):
                changed = copy.deepcopy(scene)
                for row in changed["rows"]:
                    if defect == "early" and changed["early"] < row[0] < changed["late"]:
                        row[2] = 1
                    if row[0] > changed["late"]:
                        if defect == "late":
                            row[2] = 0
                        elif defect == "fx":
                            row[7] = ["残留"]
                with self.subTest(name=name, defect=defect), self.assertRaises(RuntimeError):
                    formal.check_switches({**scenes, name: changed})

    def setUp(self):
        point = lambda name, frame: NS(notify=Fields(notify_name=name), notify_state_class=None, time=frame/60)
        self.events = [point("attack", 35), point("move", 45)]
        for frame in (5, 18):
            state = Window(begin_event_tag=tag("Event.Montage.HitWindowBegin"),
                           end_event_tag=tag("Event.Montage.HitWindowEnd"), notify_state_behavior_flags=1)
            event = Fields(montage_tick_type="Queued")
            event.notify, event.notify_state_class = None, state
            event.time, event.duration = frame/60, 6/60
            self.events.append(event)
        anim = NS(get_animation_notify_events=lambda _: self.events,
                  get_anim_notify_event_trigger_time=lambda e: e.time, get_anim_notify_event_duration=lambda e: e.duration)
        ue = NS(AnimNotify_PlayMontageNotify=Fields, GGYGOAnimNotifyState_GameplayEventWindow=Window,
                MontageNotifyTickType=NS(QUEUED="Queued"))
        self.check = functions("wire_pyrios_original_attack_nodes.py", {"check_rush_notifies"},
                               dict(ue=ue, ANIM=anim, ATTACK="attack", MOVE="move", tag=tag, require=require))["check_rush_notifies"]

    def test_rush_existing_and_new(self):
        self.assertEqual(self.check(None), ([], []))
        self.events.clear()
        self.assertEqual(self.check(None, allow_missing=True), ([("attack", 35), ("move", 45)], [(5, 6), (18, 6)]))
        with self.assertRaises(RuntimeError):
            self.check(None)

    def test_existing_fourth_step_is_checked_from_entry_points(self):
        class Asset:
            def __init__(self, name):
                self.name = name

            def get_name(self):
                return self.name

            def get_outermost(self):
                return self

            def generated_class(self):
                return self

        bp, rush = Asset("combo"), Asset("rush")
        rows = [Fields(montage=Asset(f"AM_Pyrios_Attack_Normal_0{i}")) for i in (1, 2, 3)]
        for row in rows:
            row.export_text = lambda: "已有普攻"
        rows.append(Fields(montage=rush))
        defaults = Fields(combo_steps=rows)
        ue = NS(EditorLevelLibrary=NS(get_pie_worlds=lambda _: []), load_asset={"combo": bp, "rush": rush}.get,
                EditorLoadingAndSavingUtils=NS(get_dirty_content_packages=lambda: []), get_default_object=lambda _: defaults)
        run = functions("wire_pyrios_original_attack_nodes.py", {"run"}, dict(
            ue=ue, GA="combo", RUSH="rush", require=require, BP=NS(find_graph=lambda *_: True),
            check_rush_notifies=self.check))["run"]
        primary = functions("wire_pyrios_gameplay_branches.py", {"primary_attack"}, dict(
            GA="combo", asset=lambda _: bp, combo_montages=lambda _: [r.get_editor_property("montage") for r in rows],
            check_rush_notifies=self.check))["primary_attack"]
        run()
        self.events[2].notify_state_class.fields["end_event_tag"] = tag("Event.Other")
        for entry in (run, primary):
            with self.subTest(entry=entry.__name__), self.assertRaisesRegex(RuntimeError, "Begin/End"):
                entry()

    def test_rush_rejects_conflicts_before_authoring(self):
        original = self.events
        for bad in ("begin", "end", "half_frame", "duration", "tick", "merge", "partial", "duplicate", "attack_point"):
            with self.subTest(bad=bad):
                self.events = copy.deepcopy(original)
                event = self.events[2]
                if bad in ("begin", "end"):
                    event.notify_state_class.fields[bad + "_event_tag"] = tag("Event.Other")
                elif bad == "half_frame":
                    event.time += .4/60
                elif bad == "duration":
                    event.duration += .4/60
                elif bad == "tick":
                    event.fields["montage_tick_type"] = "BranchingPoint"
                elif bad == "merge":
                    event.notify_state_class.fields["notify_state_behavior_flags"] = 0
                elif bad == "partial":
                    self.events.pop()
                elif bad == "duplicate":
                    self.events.append(event)
                else:
                    self.events[0].time = 45/60
                with self.assertRaises(RuntimeError):
                    self.check(None, allow_missing=True)

    def test_evade_point_kind_slot_and_time(self):
        montage = object()
        point = NS(stock_notify_name="run", state_class=None, time=.3)
        segment = NS(slot_name="FullBody", start_pos=0, end_pos=1)
        facts = NS(succeeded=True, error="", sections=[NS(section_name="Default", time=0)],
                   play_length=1, segments=[segment], notifies=[point])
        ue = NS(AnimMontage=object, GGYGOLinearMontageAuthorLibrary=NS(read_montage_timeline_facts=lambda _: facts))
        check = functions("wire_pyrios_gameplay_branches.py", {"movement_point"},
                          dict(ue=ue, asset=lambda _: montage, writable=lambda _: None, cdo=lambda x: x,
                               require=require))["movement_point"]
        bp = Fields(motion_section="Default", motion_slot="FullBody")
        self.assertIs(check(bp, "front", "run", 18/60), montage)
        for time, slot, kind in [(19/60, "FullBody", None), (.3, "UpperBody", None), (.3, "FullBody", "Window")]:
            with self.subTest(time=time, slot=slot, kind=kind), self.assertRaises(RuntimeError):
                point.time, segment.slot_name, point.state_class = time, slot, kind
                check(bp, "front", "run", 18/60)
        point.time, segment.slot_name, point.state_class = 38/60, "FullBody", None
        self.assertIs(check(bp, "back", "run", 38/60), montage)

    def test_skill_receipts_require_grant_hit_socket_and_cleanup(self):
        file = ROOT / "Saved/Codex/PyriosAllActionFX_20261208/SkillPlayback/ExSpecial/observations.json"
        original = json.loads(file.read_text("utf-8-sig"))
        self.assertEqual(check_playback("ExSpecial", original), 950)
        for bad in ("grant", "restore", "health", "socket", "release", "terminal", "cancel", "sound"):
            with self.subTest(bad=bad):
                row = copy.deepcopy(original)
                if bad in ("grant", "restore"):
                    field = "test_grant" if bad == "grant" else "test_grant_configuration_restored"
                    row["events"] = [e for e in row["events"] if field not in e]
                elif bad == "health":
                    row["hits"][1]["old"] = 1000
                elif bad == "socket":
                    for item in row["niagara"].values():
                        item["attach_socket"] = "None"
                elif bad == "release":
                    row["remaining_fx"] = ["live"]
                elif bad == "terminal":
                    records = row["fx_observation"]["records"]
                    next(r for r in records if r["kind"] == "TerminalDispatched")["occurrence"] = "unrelated"
                elif bad == "cancel":
                    row["action_observation"]["original_exit_cancelled"] = True
                else:
                    row["audio"].clear()
                with self.assertRaises(RuntimeError):
                    check_playback("ExSpecial", row)

    def test_separate_resource_gains(self):
        rules = read_handbook()["rules"]
        check_resource_references(rules)
        for field, value in (("Amount", 40), ("Amount", "%AS_AddedPersonalResource"), ("Predicates", [])):
            with self.subTest(field=field, value=value):
                modified = copy.deepcopy(rules)
                row, = (r for r in modified["Attack_ExSpecial_01"] if r["config"] == "Pyrois_CardS3_Base_03"
                        and r["rule"].get("Frame") == 41)
                recover, = (a for a in row["rule"]["ActionList"] if a["$type"] == "RecoverSPAction")
                recover[field] = value
                with self.assertRaises(RuntimeError):
                    check_resource_references(modified)


if __name__ == "__main__":
    unittest.main()
