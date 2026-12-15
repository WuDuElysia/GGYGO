"""@file profile_eden_load.py
@brief 在独立空白编辑器中按依赖顺序读星庭资产，定位重复读取。只测本进程，不写入资产。
"""

import ctypes
import json
import os
import sys
import time
import traceback
from collections import deque
from pathlib import Path

import unreal as ue

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eden_level_mode import GARDEN, LEVEL

ROOT = LEVEL.rsplit("/", 1)[0] + "/"
OUT = Path(os.environ["GGYGO_EDEN_OUTPUT"])


def io_sample():
    # Windows IO_COUNTERS，第三方驱动与缓存都会影响计数。ReadTransferCount 不代表磁盘吞吐。
    counters = (ctypes.c_ulonglong * 6)()
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    if not kernel.GetProcessIoCounters(ctypes.c_void_p(-1), ctypes.byref(counters)):
        raise ctypes.WinError(ctypes.get_last_error())
    return time.perf_counter(), counters[0], counters[3]


def measure_entry(editor):
    """从已打开但未运行的星庭，单独测首次读项目默认 GameMode 的开销。"""
    key = "s.EditorLoadPrecacheSizeKB"
    expected = int(os.environ["GGYGO_EDEN_PRECACHE_KB"])
    actual = ue.SystemLibrary.get_console_variable_int_value(key)
    assert expected == -1 or actual == expected, (key, expected, actual)
    header = ue.SystemLibrary.get_console_variable_int_value("cook.SkipAsyncLoaderForCookedData")
    expected_header = int(os.environ["GGYGO_EDEN_SYNC_HEADER"])
    assert expected_header == -1 or header == expected_header, (header, expected_header)
    cooked = ue.SystemLibrary.get_console_variable_int_value("cook.AllowCookedDataInEditorBuilds")
    ue.log(f"EDEN_ENTRY_CONFIG syncHeader={header} cooked={cooked} precacheKB={actual}")
    maps = ue.get_default_object(ue.load_class(None, "/Script/EngineSettings.GameMapsSettings"))
    config = json.loads(ue.ToolsetLibrary.get_object_properties(maps, ["GlobalDefaultGameMode"]))
    path = config["GlobalDefaultGameMode"]["refPath"]
    assert path.startswith("/Game/"), path
    levels = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
    assert levels.load_level(LEVEL)
    world = editor.get_editor_world()
    assert world.get_outermost().get_name() == LEVEL
    assert not world.get_world_settings().get_editor_property("default_game_mode")
    assert not ue.find_object(None, path), f"开图已加载 {path}"
    ue.log(f"EDEN_ENTRY_BEGIN package={path} precacheKB={actual}")
    start, before_calls, before_bytes = io_sample()
    game_mode = ue.load_class(None, path)
    end, calls, size = io_sample()
    assert game_mode and game_mode.get_path_name() == path
    ue.log(
        f"EDEN_ENTRY_OK precacheKB={actual} wall={end-start:.3f}s reads={calls-before_calls} "
        f"readMiB={(size-before_bytes)/1048576:.1f}"
    )


def dependencies(registry, options, root):
    """按依赖顺序返回星庭包，避免大循环或重复计量共享资产。"""
    visited = set()
    ordered = []

    def gather(path):
        if path in visited or not path.startswith(ROOT):
            return
        visited.add(path)
        for dep in sorted(map(str, registry.get_dependencies(path, options) or [])):
            gather(dep)
        ordered.append(path)

    gather(root)
    assert len(ordered) > 1 and ordered[-1] == root
    return ordered


def measure_layers(registry, options):
    from eden_soil_layers import TEXTURES

    ordered = dependencies(registry, options, LEVEL)
    base = set(ordered)
    garden = set(dependencies(registry, options, GARDEN))
    soft = ue.AssetRegistryDependencyOptions()
    soft.set_editor_property("include_hard_package_references", False)
    soft.set_editor_property("include_soft_package_references", True)
    linked = GARDEN in map(str, registry.get_dependencies(LEVEL, soft) or [])
    ue.log(f"EDEN_LAYER_LINK hard={GARDEN in base} soft={linked}")
    assert GARDEN not in base and LEVEL not in garden and linked, "检查两张地图的硬、软引用"
    assert ROOT + "Meshes/SM_Meadow" in base & garden, "碰撞与显示必须共用同一份地形"
    assert ROOT + "Meshes/SM_Ripples" not in base | garden, "旧静态碎光仍在场景硬引用中"
    surfaces = {ROOT + "Textures/" + name for name in TEXTURES}
    surfaces.add(ROOT + "Materials/M_Eden_Turf")
    assert surfaces <= garden - base, f"地表未随庭园独立加载 {sorted(surfaces - (garden - base))}"
    pond = {ROOT + entry for entry in ("PCG/PCG_Eden_Garden", "Materials/M_Eden_Water",
                                       "Textures/T_EdenTreeline", "Textures/T_EdenPondShade",
                                       "Textures/T_EdenCaustics")}
    assert pond <= garden-base, f"林带或池水未随庭园加载 {sorted(pond - (garden-base))}"
    project = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_content_dir()))
    with (OUT / "layers.log").open("w", encoding="utf-8") as report:
        for group, names in (("Main", base - garden), ("Shared", base & garden), ("Garden", garden - base)):
            total = 0
            for name in sorted(names):
                suffix = ".umap" if name in (LEVEL, GARDEN) else ".uasset"
                size = (project / (name[6:] + suffix)).stat().st_size
                total += size
                report.write(f"{group} {size} {name}\n")
            ue.log(f"EDEN_LAYER_PACKAGES {group} count={len(names)} sizeMiB={total/2**20:.2f}")
    return ordered


def profile():
    editor = ue.get_editor_subsystem(ue.UnrealEditorSubsystem)
    world = editor.get_editor_world()
    assert "Untitled" in world.get_name() and not editor.get_game_world(), world
    registry = ue.AssetRegistryHelpers.get_asset_registry()
    registry.wait_for_completion()
    if OUT.name.startswith("Entry_"):
        measure_entry(editor)
        return
    options = ue.AssetRegistryDependencyOptions()
    options.set_editor_property("include_hard_package_references", True)
    options.set_editor_property("include_soft_package_references", False)
    ordered = measure_layers(registry, options)
    maps = ue.get_default_object(ue.load_class(None, "/Script/EngineSettings.GameMapsSettings"))
    ue.log(
        "EDEN_CONFIG "
        + ue.ToolsetLibrary.get_object_properties(
            maps, ["GlobalDefaultGameMode", "GlobalDefaultServerGameMode", "GameModeMapPrefixes"]
        )
    )
    ue.log(
        "EDEN_EXTERNAL "
        + str(
            [
                str(p)
                for p in registry.get_dependencies(LEVEL, options)
                if str(p).startswith("/Game/") and not str(p).startswith(ROOT)
            ]
        )
    )
    mode = "/Game/BP/GamePlay/BP_GameMode"
    trace_mode = mode in map(str, registry.get_dependencies(LEVEL, options))
    if trace_mode:
        queue = deque([(mode,)])
        seen = set()
        project = Path(ue.Paths.convert_relative_path_to_full(ue.Paths.project_content_dir()))
        while queue:
            stack = queue.popleft()
            current = stack[-1]
            if current in seen or not current.startswith("/Game/"):
                continue
            seen.add(current)
            package = project / (current[6:] + ".uasset")
            if current.endswith("/BP_PC_Pyrios") or (
                package.is_file() and package.stat().st_size > 12 * 1024**2
            ):
                ue.log("EDEN_PATH " + " -> ".join(stack))
            for dep in registry.get_dependencies(current, options) or []:
                queue.append((*stack, str(dep)))
        ue.log(f"EDEN_CHAIN count={len(seen)}")
        ordered.insert(-1, mode)
    ue.log(f"EDEN_LOAD_START count={len(ordered)}")
    assets = []
    levels = ue.get_editor_subsystem(ue.LevelEditorSubsystem)
    with (OUT / "load.log").open("w", encoding="utf-8", buffering=1) as report:
        report.write("WallSeconds ReadCalls ReadBytes Package\n")
        for path in ordered:
            if path == mode:
                ue.SystemLibrary.execute_console_command(
                    world,
                    f'Trace.File "{(OUT / "Loading.utrace").as_posix()}" cpu,frame,bookmark,loadtime,file',
                )
            t, calls, size = io_sample()
            if path == LEVEL:
                assert levels.load_level(path), path
                assert editor.get_editor_world().get_outermost().get_name() == path
            else:
                asset = ue.load_asset(path)
                assert asset, path
                assets.append(asset)
            now, operations, end = io_sample()
            report.write(f"{now - t:.6f} {operations - calls} {end - size} {path}\n")
    if trace_mode:
        ue.SystemLibrary.execute_console_command(editor.get_editor_world(), "Trace.Stop")
    settings = editor.get_editor_world().get_world_settings()
    override = settings.get_editor_property("default_game_mode")
    ue.log(f"EDEN_OVERRIDE {override}")
    if not trace_mode:
        assert not override, override
        assert not ue.find_object(None, mode + ".BP_GameMode_C"), "打开星庭时已载入 GameMode"
    ue.log(f"EDEN_LOAD_OK count={len(ordered)}")


def tick(delta):
    ue.unregister_slate_post_tick_callback(handle)
    try:
        profile()
    except Exception:
        ue.log_error(traceback.format_exc())
    finally:
        ue.SystemLibrary.quit_editor()


if __name__ == "__main__":
    handle = ue.register_slate_post_tick_callback(tick)
