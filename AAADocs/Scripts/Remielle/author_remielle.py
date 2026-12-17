"""全新导入制作入口。在独立 Editor 中运行，现有角色只读验证使用 check_import.check()。"""

from pathlib import Path
import sys
import unreal as u


def build():
    here = Path(__file__).resolve().parent
    for folder in (here.parent, here):
        if str(folder) not in sys.path:
            sys.path.insert(0, str(folder))
    import rem_assets
    import rem_graph
    import rem_playable
    import rem_pose
    import rem_render
    import check_import

    editor = u.get_editor_subsystem(u.UnrealEditorSubsystem)
    if editor.get_game_world() or u.EditorLoadingAndSavingUtils.get_dirty_content_packages():
        raise RuntimeError("请使用无 PIE 且无待保存资产的独立实例")
    home = rem_assets.HOME
    if rem_assets.A.does_directory_exist(home) and rem_assets.A.list_assets(home):
        raise RuntimeError("角色目录已有资产。请从对应制作脚本定向修改，避免覆盖手调。")
    base = rem_assets.load(rem_playable.HERO)
    driver = u.get_default_object(base.generated_class()).mesh.skeletal_mesh_asset
    mesh = rem_assets.model()
    check_import.check()
    rem_render.build(mesh)
    target = rem_pose.setup(driver, mesh)
    rem_graph.build(mesh, target)
    return rem_playable.build()


if __name__ == "__main__":
    u.log(build().get_path_name())
