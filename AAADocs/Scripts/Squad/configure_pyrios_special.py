"""仅设置佩洛伊斯普通与强化 E 共用能力的换出策略。在没有未保存编辑的专用编辑器运行。"""
import unreal as u


def configure():
    path = "/Game/Characters/Player/Pyrios/Abilities/GA_Pyrios_Attack_Special_01"
    bp = u.EditorAssetLibrary.load_asset(path)
    assert bp, path
    target = u.GGYGOAbilityAvatarExitPolicy.CONTINUE_IN_BACKGROUND
    default = u.get_default_object(bp.generated_class())
    starts = dict(default.get_editor_property("manual_switch_start_seconds"))
    assert {"AM_Pyrios_Attack_Special_01", "AM_Pyrios_Attack_ExSpecial_01"} <= {a.get_name() for a in starts}
    default.set_editor_property("avatar_exit_policy", target)
    assert u.BlueprintEditorLibrary.compile_blueprint(bp)
    default = u.get_default_object(bp.generated_class())
    assert default.get_editor_property("avatar_exit_policy") == target
    assert dict(default.get_editor_property("manual_switch_start_seconds")) == starts
    assert u.EditorAssetLibrary.save_loaded_asset(bp, False)


if __name__ == "__main__":
    configure()
