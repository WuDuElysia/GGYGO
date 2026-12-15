"""@file bake_eden_ecology.py
@brief 将星庭 PCG 原图的编辑器生成结果保存在所属子图。保留原节点、种子和可编辑的关联。"""

import csv
import os
import sys
import time
import traceback
from collections import Counter
from pathlib import Path

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_blueprints import AS, need
from eden_pcg import INNER_LAYERS, LAYERS, read_points
from eden_level_mode import GARDEN, LEVEL
from eden_residency import PLANTS, ecology, sample_plants
from eden_streaming import GS, inspect, plant_source

OUT = Path(os.environ["GGYGO_EDEN_OUTPUT"])


def patch_grass_points(graph):
    """只替换原图中两个近地层，按每点种子、密度及厘米坐标核对前后版本。"""
    source = OUT.parent / "FBX"

    def load(filename):
        data = {key: [] for key in INNER_LAYERS}
        read_points(source / filename, data)
        return data

    def point_values(points):
        for point in points:
            v = point.transform.translation
            yield (point.seed, point.density, v.x, v.y, v.z)

    old, new = load("EdenPlanting.csv"), load("EdenMeadow.csv")
    titles = {LAYERS[key][0] + " · 地表候选点": key for key in INNER_LAYERS}
    found, changes, targets = set(), [], {}
    for node in graph.nodes:
        title = str(node.get_editor_property("node_title"))
        if title not in titles:
            continue
        key = titles[title]
        settings = node.get_settings()
        need(key not in found and isinstance(settings, ue.PCGCreatePointsSettings), title)
        found.add(key)
        current = list(point_values(settings.get_editor_property("points_to_create")))
        desired = list(point_values(new[key]))
        need(len(desired) == len(old[key]) and len(desired) > 0, "点表缺失 " + key)
        if current != desired:
            need(current == list(point_values(old[key])), "现有点位有其他修改 " + key)
            changes.append((settings, new[key]))
        mesh, = LAYERS[key][-1]
        targets[mesh] = sum(row[1] >= LAYERS[key][1] for row in desired)
    need(found == INNER_LAYERS, "原 PCG 图缺少草或花的候选层")
    if changes:
        graph.modify()
    for settings, points in changes:
        settings.modify()
        settings.set_editor_property("points_to_create", points)
    return bool(changes), targets


def placements(path):
    """近地层核对根部世界位置，其余原型逐项核对完整变换，数量相同也能检出移动。"""
    roots = {}
    fixed = Counter()
    names = {"SM_Eden_" + mesh for key in INNER_LAYERS for mesh in LAYERS[key][-1]}
    with path.open(encoding="utf8", newline="") as f:
        for row in csv.DictReader(f):
            if row["Mesh"] in names:
                roots.setdefault(row["Mesh"], Counter())[position(row)] += 1
            else:
                fixed[tuple(row.values())] += 1
    return roots, fixed


def position(row):
    # 输入点表保留 0.01 cm，PCG 实例是浮点变换。1 mm 分辨率涵盖当前场地。
    return tuple(round(float(row[axis]), 1) for axis in ("X", "Y", "Z"))


def meadow_roots():
    roots = {}
    with (OUT.parent / "FBX/EdenMeadow.csv").open(encoding="utf8", newline="") as f:
        for row in csv.DictReader(f):
            key = row["Layer"]
            if key in INNER_LAYERS and float(row["Density"]) >= LAYERS[key][1]:
                mesh, = LAYERS[key][-1]
                roots.setdefault("SM_Eden_" + mesh, Counter())[position(row)] += 1
    return roots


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
    patch = "-EdenMeadowPatch" in ue.SystemLibrary.get_command_line()
    changed = not generated
    graph_changed = False
    if patch:
        need(generated, "正式草场须在已有布景上更新")
        _, previous, pond = ecology(world)
        sample_plants(world, OUT, "before.csv")
        old_roots, fixed = placements(OUT / "before.csv")
        new_roots = meadow_roots()
        graph_changed, targets = patch_grass_points(pcg.get_graph())
        expected = dict(previous, **targets)
        changed = graph_changed or previous != expected or old_roots != new_roots
    if changed:
        completed = []

        def on_generated(component):
            if component == pcg:
                completed.append(True)

        callback = pcg.get_editor_property("on_pcg_graph_generated_external")
        callback.add_callable(on_generated)
        try:
            pcg.call_method("GenerateLocal", (True,))
            start = time.monotonic()
            while not completed:
                need(time.monotonic() - start < 120., "生态图尚未完成本轮生成")
                yield
        finally:
            callback.remove_callable(on_generated)
    yield
    need(not pcg.get_editor_property("dirty_generated"), "生态图在检查前再次变化")
    layer, counts, points = ecology(world)
    ue.log(f"EDEN_BAKE_READ {layer} counts={counts}")
    need(layer == GARDEN and set(counts) == PLANTS and min(counts.values()) > 0, "物种缺失")
    need(len(points) == 1292, "核对针叶林与浮叶布置后再烘焙")
    if patch:
        need(counts == expected and points == pond, "重排后的物种计数或池岸变换不符")
        ue.log(f"EDEN_MEADOW_PATCH original={previous} result={counts} pond={len(pond)}")
    sample_plants(world, OUT)
    if patch:
        roots, actual_fixed = placements(OUT / "placements.csv")
        need(roots == new_roots, "草花实际根部位置与正式点表不符")
        need(actual_fixed == fixed, "其他群落的实例变换发生变化")
        ue.log(f"EDEN_MEADOW_POSITIONS fixed={sum(fixed.values())} roots={sum(sum(v.values()) for v in roots.values())}")
    if changed:
        need(levels.get_current_level().get_outermost().get_name() == GARDEN, "当前关卡不符")
        if graph_changed:
            need(AS.save_loaded_asset(pcg.get_graph(), False), "庭园 PCG 图保存失败")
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
