"""@file duel_eden.py
@brief 在独立 PIE 走过星阶，按正式玩家输入触发临时首战。结束后检查编辑器世界。
"""

import sys
from pathlib import Path

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_capture import DUEL_SHOT, FRAMES
from eden_encounter import BOSS, Battle
from measure_eden import Measure
from walk_eden import GS, OUT


class Duel(Battle, Measure):
    def camera_views(self):
        return {"Cross": DUEL_SHOT}

    def update(self):
        if self.stage != "ReviewEditor":
            super().update()
            return
        if self.editor.get_game_world():
            return
        world = self.editor.get_editor_world()
        assert world and world.get_name() == "L_Eden"
        assert not GS.get_all_actors_of_class(world, ue.GGYGOBossEncounter)
        ue.log(f"EDEN_DUEL_OK editor={world.get_path_name()} samples={FRAMES}")
        self.finish()

    def photo(self, world, tag):
        self.shots[tag] = ue.GGYGOViewportReadbackLibrary.begin_game_viewport_readback_to_file(
            world, str(OUT / (tag + ".png")), 0
        )
        while self.shots:
            yield

    def survey(self, ctx):
        world = ctx[0]
        assert world == self.editor.get_game_world() and world.get_path_name().startswith(
            "/Game/Map/Eden/UEDPIE_"
        )
        while self.shots:
            yield
        self.keys["E"] = ue.Key()
        assert self.keys["E"].import_text("E")
        (camera,) = GS.get_all_actors_of_class_with_tag(world, ue.CameraActor, "EdenView_Cross")
        definition = ue.load_asset(BOSS)
        assert definition
        yield from self.battle(ctx, camera, definition)
        self.stage = "ReviewEditor"
        self.levels.editor_request_end_play()
        yield


if __name__ == "__main__":
    eden_duel = Duel()
