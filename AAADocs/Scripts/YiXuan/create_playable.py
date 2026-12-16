"""UE 5.9 编辑器首次制作入口。拒绝覆盖已有角色和手调资产。"""

import sys
from pathlib import Path
import unreal as u


def build():
    folder = Path(__file__).resolve().parent
    sys.path[:0] = [str(folder), str(folder.parent)]
    import source_assets as source
    import anim_graph, pose, surface, playable

    if u.get_editor_subsystem(u.UnrealEditorSubsystem).get_game_world():
        raise RuntimeError("游戏世界中不能制作角色")
    prefix = source.HOME + "/"
    if source.A.does_directory_exist(source.HOME) and source.A.list_assets(source.HOME, True, False):
        raise RuntimeError("目录已有角色资产，停止首次制作 " + prefix)
    if any(o.get_name().startswith(prefix) for o in u.EditorLoadingAndSavingUtils.get_dirty_content_packages()):
        raise RuntimeError("请先保留该目录未保存的工作")
    original = source.load(playable.HERO)
    driver = u.get_default_object(original.generated_class()).mesh.skeletal_mesh_asset
    target, _ = source.model()
    source.textures()
    surface.build(target)
    rt = pose.setup(driver, target)
    anim_graph.build(target, rt)
    return playable.build()


if __name__ == "__main__":
    u.log("仪玄可玩入口 " + build().get_path_name())
