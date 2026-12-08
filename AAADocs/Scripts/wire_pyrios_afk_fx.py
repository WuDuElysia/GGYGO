"""@file wire_pyrios_afk_fx.py
@brief 将长待机起手和循环共用的原尘粒窗口、武器闪光写入角色蓝图与动作曲线。
"""
import unreal as ue
from wire_pyrios_weapon_forms import animation_path, put_curve, save

BP = '/Game/BP/Character/Player/BP_PC_Pyrios'
DUST = 'PyriosAFKDust'
FLASH = 'PyriosAFKWeaponFlash'
ROOT = '/Game/Characters/Player/Pyrios/FX/Skill/NS_Eff_Pyrois_Idle_AFK_01_Loop_'
EFFECTS = ((DUST, ROOT + '02_Dust_18a426213ab7', 'None'),
           (FLASH, ROOT + '01_Flash_6baa586ee7e4', 'Ctr_Weapon_A_01'))


def apply():
    """仅在标准 Editor 非 PIE 调用，重复执行核对已有配置。"""
    bp = ue.load_asset(BP)
    jobs = [(ue.load_asset(animation_path('Movement/Idle_AFK')), {DUST: [(0, 0), (149, 1)]}),
            (ue.load_asset(animation_path('Movement/Idle_AFK_Loop')), {DUST: [(0, 1)], FLASH: [(0, 1)]})]
    if not isinstance(bp, ue.Blueprint) or any(not isinstance(seq, ue.AnimSequence) for seq, _ in jobs):
        raise ValueError('缺长待机身体动作或角色蓝图')
    dirty = ue.EditorLoadingAndSavingUtils.get_dirty_content_packages()
    if ue.EditorLevelLibrary.get_pie_worlds(True) or any(o.get_outermost() in dirty for o in [bp, *(s for s, _ in jobs)]):
        raise RuntimeError('角色或动作有未保存改动，或 PIE 正在运行')
    lib = ue.SubobjectDataBlueprintFunctionLibrary
    sub = ue.get_engine_subsystem(ue.SubobjectDataSubsystem)
    handles = sub.k2_gather_subobject_data_for_blueprint(bp)
    objects = [lib.get_object(lib.get_data(h)) for h in handles]
    character = ue.get_default_object(bp.generated_class())
    if not character.mesh.does_socket_exist(EFFECTS[1][2]):
        raise ValueError('角色 Mesh 缺原武器 A 挂点')
    rows = []
    for curve, path, socket in EFFECTS:
        system = ue.load_asset(path)
        if not isinstance(system, ue.NiagaraSystem):
            raise ValueError('缺已制作的 Niagara '+path)
        rows.append(ue.GGYGOAnimationCurveFX(curve=curve,system=system,socket=socket,local_transform=ue.Transform()))
    components = [obj for obj in objects if isinstance(obj, ue.GGYGOAnimationCurveFXComponent)]
    if len(components) > 1:
        raise ValueError('本角色有多个持续曲线特效组件')
    component = components[0] if components else None
    if component is not None:
        # 用户可以在蓝图中增加其它效果，也可以单独调整挂点和局部变换。
        existing = component.get_editor_property('effects')
        for row in rows:
            matches = [item for item in existing if item.curve == row.curve]
            if len(matches) != 1 or matches[0].system != row.system:
                raise ValueError('已有曲线的系统绑定需要核对 '+str(row.curve))
    for seq, curves in jobs:
        rate = seq.get_editor_property('DataModelInterface').get_frame_rate()
        if rate.numerator != 60 * rate.denominator:
            raise ValueError('动作非原采样率 '+seq.get_path_name())
        changed = False
        for name, keys in curves.items():
            before = []
            if ue.AnimationLibrary.does_curve_exist(seq,name,ue.RawCurveTrackTypes.RCT_FLOAT):
                times, values = ue.AnimationLibrary.get_float_keys(seq,name)
                before = list(zip([round(t*60) for t in times], values))
            if before != keys:
                put_curve(seq,name,keys)
                changed = True
        if changed:
            save(seq)
    if component is not None:
        return
    handle, reason = sub.add_new_subobject(ue.AddNewSubobjectParams(parent_handle=handles[0],
        new_class=ue.GGYGOAnimationCurveFXComponent.static_class(),blueprint_context=bp))
    if not lib.is_handle_valid(handle):
        raise RuntimeError('添加动画曲线特效组件失败 '+str(reason))
    component = lib.get_object(lib.get_data(handle))
    component.set_editor_property('effects', rows)
    if not ue.BlueprintEditorLibrary.compile_blueprint(bp):
        raise RuntimeError('长待机特效蓝图编译失败')
    save(bp)
