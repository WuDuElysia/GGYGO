"""独立游戏验启动入口、角色和正式镜头。按键桥位于 GGYGOEditor，按键验证见 rem_test.py。"""

import time, json, os, traceback
from pathlib import Path
import unreal as u

OUT = Path(os.environ["GGYGO_REMIELLE_TEST"])
G = u.GameplayStatics


def validate():
    (world,) = [
        w for w in u.ObjectIterator(u.World) if w.get_path_name() == "/Game/Map/L_Movement_Test.L_Movement_Test"
    ]
    pc = G.get_player_controller(world, 0)
    for _ in range(95):
        yield
    p = G.get_player_pawn(world, 0)
    assert p and p.get_class().get_name() == "BP_PC_Remielle_C", str(p)
    v = p.get_editor_property("RemielleSurface")
    lib = u.get_default_object(u.load_class(None, "/Script/Engine.SubsystemBlueprintLibrary"))
    sub = lib.call_method(
        "GetLocalPlayerSubSystemFromPlayerController",
        args=(pc, u.EnhancedInputLocalPlayerSubsystem.static_class()),
    )
    lp = sub.get_outer()
    assert lp and pc.get_controlled_pawn() == p and v.get_attach_parent() == p.mesh
    image = OUT / "Play.png"
    u.SystemLibrary.execute_console_command(world, 'Shot -nosuffix filename="' + image.as_posix() + '"', pc)
    for i in range(95):
        yield
        if image.is_file() and image.stat().st_size > 1024:
            break
    record = dict(
        mode=G.get_game_mode(world).get_class().get_name(),
        pawn=p.get_class().get_name(),
        anim=v.get_anim_instance().get_class().get_name(),
        render=p.get_component_by_class(u.GGYGOCharacterRenderComponent).is_active(),
        mesh=v.skeletal_mesh_asset.get_name(),
        image=image.is_file() and image.stat().st_size > 1024,
        player=lp.get_name(),
    )
    record["pelvis_cm"] = float(v.get_socket_location("Bip001-Pelvis").z - p.get_actor_location().z)
    (OUT / "game.json").write_text(json.dumps(record, indent=2))
    assert abs(record["pelvis_cm"]) < 20 and record["mode"] == "BP_RemielleGameMode_C", record
    assert record["image"] and record["render"] and record["anim"] == "ABP_Remielle_C", record


def tick(dt):
    try:
        if time.monotonic() > limit:
            raise RuntimeError("独立游戏验证超时")
        next(test)
        return True
    except StopIteration:
        (OUT / "passed").write_text("ok")
    except Exception:
        (OUT / "error.txt").write_text(traceback.format_exc(), encoding="utf8")
        u.log_error(traceback.format_exc())
    u.EditorPythonScripting.set_keep_python_script_alive(False)
    return False


if __name__ == "__main__":
    limit = time.monotonic() + 85
    test = validate()
    hook = u.register_ticker_callback(tick)
    u.EditorPythonScripting.set_keep_python_script_alive(True)
