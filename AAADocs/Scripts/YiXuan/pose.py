"""建立共享动作到仪玄的运行时 FK 重定向，在输出端让原蒙皮骨负责局部惯性。"""

import unreal as u
from source_assets import A, T, HOME, load, save

DIR = HOME + "/Animation"
BP = u.BlueprintEditorLibrary
RT = u.RetargetSourceOrTarget


def create(name, cls, factory):
    path = DIR + "/" + name
    if A.does_asset_exist(path):
        return load(path)
    obj = T.create_asset(name, DIR, cls, factory)
    if not obj:
        raise RuntimeError(path)
    return obj


def chains():
    out = {"Spine": ("Bip001-Spine", "Bip001-Spine2"), "Neck": ("Bip001-Neck", "Bip001-Head")}
    for side in "LR":
        key = "Bip001-" + side + "-"
        out[side + "Shoulder"] = (key + "Clavicle", key + "Clavicle")
        out[side + "Arm"] = (key + "UpperArm", key + "Hand")
        out[side + "Leg"] = (key + "Thigh", key + "Foot")
        out[side + "Toe"] = (key + "Toe0", key + "Toe0")
        for n in range(5):
            start = key + "Finger" + str(n)
            out[side + "Digit" + str(n)] = (start, start + "2")
    return out


def make_rig(name, mesh):
    rig = create(name, u.IKRigDefinition, u.IKRigDefinitionFactory())
    c = u.IKRigController.get_controller(rig)
    if not c.set_skeletal_mesh(mesh):
        raise RuntimeError("预览网格不兼容")
    c.set_retarget_root("Bip001-Pelvis")
    for ch, (start, end) in chains().items():
        if not any(str(q.get_editor_property("chain_name")) == ch for q in c.get_retarget_chains()):
            if str(c.add_retarget_chain(ch, start, end, "None")) != ch:
                raise RuntimeError(ch)
        if str(c.get_retarget_chain_start_bone(ch)) != start or str(c.get_retarget_chain_end_bone(ch)) != end:
            raise RuntimeError(ch)
    save(rig)
    return rig


def calibrate(rt):
    # 动作网格原点高于脚底。只在重定向分支补偿，保持仪玄原待机和胶囊不变。
    c = u.IKRetargeterController.get_controller(rt)
    op = next(
        c.get_op_controller(i)
        for i in range(c.get_num_retarget_ops())
        if isinstance(c.get_op_controller(i), u.IKRetargetPelvisMotionController)
    )
    cfg = op.get_settings()
    cfg.set_editor_property("translation_offset_global", u.Vector(0, 0, 55.5))
    op.set_settings(cfg)
    save(rt)
    return rt


def setup(driver, target):
    src = make_rig("IK_ActionSource", driver)
    dst = make_rig("IK_YiXuan", target)
    rt = create("RTG_YiXuan", u.IKRetargeter, u.IKRetargetFactory())
    c = u.IKRetargeterController.get_controller(rt)
    for side, rig, mesh in [(RT.SOURCE, src, driver), (RT.TARGET, dst, target)]:
        c.set_ik_rig(side, rig)
        c.set_preview_mesh(side, mesh)
    if not c.get_num_retarget_ops():
        c.add_default_ops()
    c.auto_map_chains(u.AutoMapChainType.EXACT, True)
    for i in range(c.get_num_retarget_ops()):
        name = str(c.get_op_name(i))
        u.log("YiXuan op " + str(i) + " " + name)
        if "IK" in name or "Root Motion" in name or "根运动" in name:
            c.set_retarget_op_enabled(i, False)
    for ch in chains():
        if str(c.get_source_chain(ch)) != ch:
            raise RuntimeError("未映射 " + ch)
    return calibrate(rt)
