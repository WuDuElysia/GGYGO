"""从九原 Montage 与 GA 的引用直接编排「情报猎手」学习演示。"""
import math
import unreal as u
from kuhara_source import ROOT, read
from kuhara_hunt_visuals import V, bolt, helix, material, strip

ABILITY = ROOT / "Blueprints/Abilities/Player/Ability_055_Kuhara"
KEVIN = "/Game/Characters/Boss/Kevin/DemonBattle"
SYSTEMS = "/Game/Characters/Player/055_kuhara/FX/Study/Systems/NS_055_"
FPS = 60


def resolve(objects, ref):
    return objects[int(ref["ObjectPath"].rsplit(".", 1)[1])].get("Properties", {})


def props(objects, kind):
    return next(o["Properties"] for o in objects if o["Type"] == kind)


def events():
    montage = read(ROOT / "Characters/Player/055_kuhara/animation/skill/Kuhara_Skill.json")
    ga = read(ABILITY / "GA_Kuhara_Skill.json")
    entries = next(o["Properties"]["SpawnActorMaps"] for o in ga if "SpawnActorMaps" in o.get("Properties", {}))
    by_tag = {m["Key"]["TagName"]: resolve(ga, m["Value"]) for m in entries}
    for marker in props(montage, "AnimMontage")["Notifies"]:
        ref = marker.get("Notify") or marker.get("NotifyStateClass")
        if not ref:
            continue
        notify = montage[int(ref["ObjectPath"].rsplit(".", 1)[1])]
        if notify["Type"] != "BP_SendGamePlayEvent_C":
            continue
        tag = notify["Properties"]["TriggerEventTag"]["TagName"]
        if tag not in by_tag:
            continue
        spawn = by_tag[tag]
        setting = spawn.get("SpawnActorsInfo") or spawn["SpawnDamageTriggerActorsInfo"]
        for row in setting["SpawnArray"]:
            cls = (row.get("SpawnClass") or row["SapwnActorClass"])["ObjectPath"].rsplit("/", 1)[1].split(".")[0]
            offset = resolve(ga, row["SpawnLocationObj"]).get("LocationOffset", {})
            yield marker["LinkValue"], cls, V(*(offset.get(k, 0) for k in "XYZ"))


def curve_value(keys, x):
    if x <= keys[0]["Time"]:
        return keys[0]["Value"]
    for a, b in zip(keys, keys[1:]):
        if x <= b["Time"]:
            span = b["Time"] - a["Time"]
            t = (x - a["Time"]) / span
            if a["InterpMode"] == "RCIM_Linear":
                return a["Value"]*(1-t) + b["Value"]*t
            return ((2*t**3-3*t*t+1)*a["Value"] + (t**3-2*t*t+t)*span*a["LeaveTangent"]
                    + (-2*t**3+3*t*t)*b["Value"] + (t**3-t*t)*span*b["ArriveTangent"])
    return keys[-1]["Value"]


def trajectory(data, origin, target):
    delta = target - origin
    bezier = next((o["Properties"] for o in data if o["Type"] == "HTProjectileBezierPath"), None)
    if not bezier:
        duration = delta.length() / props(data, "HTProjectileMovementComponent")["InitialSpeed"]
        return [origin+delta*(i/96) for i in range(97)], duration
    curve = bezier["DistToTargetScaleCurve"]
    if curve.get("ExternalCurve"):
        path = curve["ExternalCurve"]["ObjectPath"].split(".")[0].removeprefix("/Game/")
        keys = props(read(ROOT / (path + ".json")), "CurveFloat")["FloatCurve"]["Keys"]
    else:
        keys = curve["EditorCurveData"]["Keys"]
    strength = curve_value(keys, delta.length())
    right = delta.normal().cross(V(0, 0, 1)).normal()
    up = right.cross(delta.normal()).normal()
    controls = []
    for entry in bezier["ControlPointParams"]:
        angle = math.radians(entry["RandAngleAround"]["X"])
        radial = right*math.cos(angle) + up*math.sin(angle)
        controls.append(origin + delta*entry["LocationRange"]["X"] + radial*(entry["OffLineRange"]["X"]*strength))
    a, b = controls
    points = []
    for i in range(97):
        t = i/96
        points.append(origin*((1-t)**3) + a*(3*t*(1-t)**2) + b*(3*t*t*(1-t)) + target*t**3)
    return points, bezier["LerpTime"]


def contact(points, target, extent):
    # 靶身近似为直立胶囊；以导出弹盒在水平方向的半径扩张检测范围。
    radius = 26 + max(extent["X"], extent["Y"])
    for i, p in enumerate(points):
        dz = max(target.z-48-p.z, p.z-target.z-48, 0)
        if (p.x-target.x)**2+(p.y-target.y)**2 + max(0, dz-extent["Z"])**2 <= radius**2:
            return i
    return None


def build_hunt(anim, start, end, actor, bind, track, motion, asset, weapons, attach, muzzle_local):
    target = V(35, -95, 0)
    idle = asset(KEVIN+"/Animation/AS_BOSS_411_Ani_StandBy")
    idle_pose = u.AnimPoseExtensions.get_anim_pose_at_time(idle, 0., u.AnimPoseEvaluationOptions())
    chest = u.AnimPoseExtensions.get_bone_pose(idle_pose,"Bip001-Spine2",u.AnimPoseSpaces.WORLD).translation
    aim = target + chest*.75
    linear = u.MovieSceneKeyInterpolation.LINEAR

    def visible(binding, begin, finish):
        s = track(binding, u.MovieSceneVisibilityTrack).add_section()
        ch = s.get_channels_by_type(u.MovieSceneScriptingBoolChannel)[0]
        ch.set_default(False)
        for f, val in ((0, False), (begin, True), (finish, False)):
            ch.add_key(u.FrameNumber(f), val)

    def position(binding, keys, model_scale=1., yaw=0.):
        s = track(binding, u.MovieScene3DTransformTrack).add_section()
        channels = s.get_channels_by_type(u.MovieSceneScriptingDoubleChannel)
        s.set_range(start, end)
        for ch, val in zip(channels[3:], (0.,0.,yaw,model_scale,model_scale,model_scale)):
            ch.set_default(val)
        for f, pos in keys:
            for ch, value in zip(channels[:3], (pos.x, pos.y, pos.z)):
                ch.add_key(u.FrameNumber(f), value, interpolation=linear)

    def surface(name, mesh, mat, begin, peak, finish, pos=V(), scale=1.):
        a = actor(u.StaticMeshActor, name)
        c = a.static_mesh_component
        c.set_mobility(u.ComponentMobility.MOVABLE)
        c.set_static_mesh(mesh)
        c.set_material(0, mat)
        c.set_collision_enabled(u.CollisionEnabled.NO_COLLISION)
        c.set_cast_shadow(False)
        a.set_actor_location(pos, False, False)
        a.set_actor_scale3d(V(scale, scale, scale))
        parent = bind(a, name)
        visible(parent, begin, finish)
        cb = bind(c, name+"_Mesh")
        cb.set_parent(parent)
        mt = track(cb, u.MovieSceneComponentMaterialTrack)
        mt.set_material_index(0)
        section = mt.add_section()
        section.set_range(begin, finish)
        section.add_scalar_parameter_key(u.MaterialParameterInfo(name="Travel"), u.FrameNumber(0), 0., "", "", linear)
        channel = section.get_channels_by_type(u.MovieSceneScriptingFloatChannel)[0]
        for f, val in ((begin, 0.), (peak, 1/1.45), (finish-1, 1.)):
            channel.add_key(u.FrameNumber(f), val, interpolation=linear)

    def niagara(name, system, begin, finish, pos, size, keys=None, gun=None):
        a = actor(u.NiagaraActor, name)
        c = a.niagara_component
        c.set_asset(asset(SYSTEMS + system))
        c.set_editor_property("auto_activate", False)
        c.deactivate()
        a.set_actor_location(pos, False, False)
        c.set_relative_scale3d(V(size,size,size))
        if gun:
            attach(a,gun.skeletal_mesh_component,"Weapon_root")
            c.set_relative_location(muzzle_local,False,False)
            c.set_relative_scale3d(V(size,size,size))
        parent = bind(a, name)
        if keys:
            position(parent, keys)
        visible(parent, begin, finish)
        cb = bind(c, name+"_FX")
        cb.set_parent(parent)
        s = track(cb, u.MovieSceneNiagaraSystemTrack).add_section()
        s.set_range(begin, finish)
        s.set_age_update_mode(u.NiagaraAgeUpdateMode.DESIRED_AGE)
        s.set_section_end_behavior(u.NiagaraSystemSpawnSectionEndBehavior.SET_SYSTEM_INACTIVE)

    dummy = actor(u.SkeletalMeshActor, "055_Hunt_Target")
    sk = dummy.skeletal_mesh_component
    sk.set_mobility(u.ComponentMobility.MOVABLE)
    sk.set_skeletal_mesh_asset(asset(KEVIN+"/Mesh/SK_Kevin_DemonBattle"))
    dummy.set_actor_rotation(u.Rotator(0, 0, 0), False)
    dummy.set_actor_scale3d(V(.75,.75,.75))
    initial = V(85, -155, 0)
    dummy.set_actor_location(initial, False, False)
    parent = bind(dummy, "055_Hunt_Target")
    visible(parent, start, end)
    recoil = track(parent, u.MovieSceneSkeletalAnimationTrack)
    # 命中闪光的平面朝向交战镜头，中心固定在靶身；其余曲面保留世界空间。
    axis = V(-.48,.88,0)
    left, right, up = axis*(-80.), axis*80., V(0,0,80)
    flash_mesh = strip("ImpactStar", [(left-up,left+up),(right-up,right+up)])
    impacts = []
    count = 0
    for seconds, cls, offset in events():
        f = start + round(seconds*FPS)
        data = read(ABILITY / "Actor" / (cls+".json"))
        pose = u.AnimPoseExtensions.get_anim_pose_at_time(anim, seconds, u.AnimPoseEvaluationOptions())
        root = u.AnimPoseExtensions.get_bone_pose(pose, "Bip001", u.AnimPoseSpaces.WORLD).translation
        origin = V(root.x + offset.y, root.y - offset.x, offset.z)
        if cls == "Actor_Kuhara_SkillGather":
            if (initial-origin).length() > props(data,"SphereComponent")["SphereRadius"]:
                raise RuntimeError("靶身超出吸附范围")
            tow = props(data,cls+"_C")["TractionDataInfo"]["TowInitSpeed"]
            position(parent, [(start, initial),(f,initial),(f+math.ceil(FPS*(target-initial).length()/tow),target),(end-1,target)],.75,0.)
            for kind, phase, delay, scale in (("Cyan",.7,0,1.65),("Violet",2.35,2,1.84)):
                surface("055_Hunt_Gather"+kind,strip("Gather"+kind,helix(phase)),material(kind),
                        f+delay,f+delay+15,f+delay+35,target+V(0,0,52),scale)
            continue
        count += 1
        name = "055_Hunt_Shot"+str(count)
        points, duration = trajectory(data, origin, aim)
        extent = props(data,"BoxComponent")["BoxExtent"]
        ix = contact(points, aim, extent)
        if ix is None or ix < 2 or contact(points, aim+V(0,0,1000), extent) is not None:
            raise RuntimeError("靶身接触或未命中对照不成立 "+name)
        hit = f + max(1, math.ceil(duration*ix/96*FPS))
        # 碰撞时弹体消失；表面残迹延迟衰减，冲击位于靶身朝向入射弹的一侧。
        path = points[:ix+1]
        surface(name, strip("Trace"+str(count), bolt([p-origin for p in path], 9 if count==5 else 4.8)),
                material("Bolt"),f,hit,hit+10,origin)
        gun = weapons["L" if count == 4 else "R"]
        niagara(name+"_Muzzle","Muzzle_Flash_01e",f,f+6,origin,.095,gun=gun)
        impact_pos = aim+(path[-1]-aim).normal()*9 + V(4,0,0)
        niagara(name+"_Impact","Bullet_01_hit",hit,hit+(24 if count==5 else 12),impact_pos,.35 if count==5 else .16)
        surface(name+"_Contact",flash_mesh,material("Impact"),hit,hit+3,hit+(22 if count==5 else 11),
                impact_pos,2.1 if count==5 else .55)
        if cls.endswith("Skill6"):
            keys = [(fr, path[round((fr-f)/(hit-f)*ix)]) for fr in range(f,hit+1)]
            niagara(name+"_Head","Bullet_03",f,hit,origin,.115,keys)
        impacts.append(hit)
        u.log(f"K055_HUNT_SHOT {name} {cls} release={f} hit={hit} separation={(aim-origin).length():.1f}")
    if count != 5:
        raise RuntimeError(f"Montage 与 GA 联查只生成 {count} 发，请复查源数据")
    hit_anim = asset(KEVIN+"/Animation/AS_BOSS_411_Ani_Hit_L")
    when = start
    hit_frames = sorted(set(impacts))
    for hit, following in zip(hit_frames,hit_frames[1:]+[end]):
        if when < hit:
            motion(recoil,idle,when,hit)
        until = min(hit+22,following)
        motion(recoil,hit_anim,hit,until)
        when = until
    if when < end:
        motion(recoil,idle,when,end)
