"""@file bake_eden_ecology.py
@brief 将星庭 PCG 原图的编辑器生成结果保存在所属子图。保留原节点、种子和可编辑的关联。"""

import os
import sys
import time
import traceback
from pathlib import Path

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_blueprints import need
from eden_level_mode import GARDEN, LEVEL
from eden_residency import PLANTS, ecology, sample_plants
from eden_streaming import GS, inspect, plant_source

OUT = Path(os.environ["GGYGO_EDEN_OUTPUT"])


def bake():
    levels = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
    editor = ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
    need(not editor.get_game_world(), "不能在游戏中生成")
    need(editor.get_editor_world().get_path_name().startswith("/Temp/Untitled_"), "请通过独立空白编辑器运行")
    need(not ue.EditorLoadingAndSavingUtils.get_dirty_map_packages(), "已有未保存地图")
    need(levels.load_level(LEVEL), "加载星庭失败")
    world = editor.get_editor_world()
    stream = need(GS.get_streaming_level(world, GARDEN), GARDEN)
    inspect(world, stream)
    actor, (_, seed) = plant_source(world)
    need(actor.get_outermost().get_name() == GARDEN, "请先将生态体积移入庭园")
    pcg = actor.get_component_by_class(ue.PCGComponent)
    generated = pcg.get_editor_property("generated")
    dirty = pcg.get_editor_property("dirty_generated")
    ue.log(f"EDEN_PCG_SOURCE seed={seed} generated={generated} dirty={dirty}")
    need(not (generated and dirty), "已有生成结果但 PCG 图已变更，请在编辑器内重新生成并核对")
    need(not ue.EditorLoadingAndSavingUtils.get_dirty_map_packages(), "冷载存在未保存地图")
    ue.EditorLevelUtils.make_level_current(stream)
    changed = not generated
    if changed:
        pcg.call_method("GenerateLocal", (True,))
        start = time.monotonic()
        while not pcg.get_editor_property("generated"):
            need(time.monotonic()-start < 90., "生态图未生成")
            yield
    yield
    need(not pcg.get_editor_property("dirty_generated"), "生态图在检查前再次变化")
    layer, counts, points = ecology(world)
    ue.log(f"EDEN_BAKE_READ {layer} counts={counts}")
    need(layer == GARDEN and set(counts) == PLANTS and min(counts.values()) > 0, "物种缺失")
    need(len(points) == 1292, "核对针叶林与浮叶布置后再烘焙")
    sample_plants(world, OUT)
    if changed:
        need(levels.get_current_level().get_outermost().get_name() == GARDEN, "当前关卡不符")
        need(levels.save_current_level(), "庭园子图保存失败")
    ue.log(f"EDEN_BAKE_OK changed={changed} total={sum(counts.values())}")


def tick(delta):
    try:
        next(work)
        return
    except StopIteration:
        pass
    except Exception:
        ue.log_error(traceback.format_exc())
    ue.unregister_slate_post_tick_callback(handle)
    ue.SystemLibrary.quit_editor()


if __name__ == "__main__":
    work = bake()
    handle = ue.register_slate_post_tick_callback(tick)
