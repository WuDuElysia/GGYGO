"""在独立编辑器的 Entry 地图实拍，所有场景物体皆为临时实例。"""
import runpy
from pathlib import Path
import unreal as ue

FX = runpy.run_path(str(Path(__file__).resolve().parents[1] / "asset_set.py"))["FX"] + "/"
actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
world = ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_editor_world()
if world.get_path_name() != '/Engine/Maps/Entry.Entry':
    raise RuntimeError('只在独立 Entry 地图录制')
vec, rot = ue.Vector, ue.Rotator
live = []


def spawn(cls, pos, rotation=rot(0,0,0)):
    actor = actors.spawn_actor_from_class(cls, pos, rotation, transient=True)
    live.append(actor)
    return actor


def record(out, frames, action, width=1920, fps=120, fov=40., elevation=40., tilt=-9., yaw=182., roll=10., dx=0., dy=34.):
    if max(frames)<0 or any((out/f'Arc{i:03d}.png').exists() for i in frames):
        raise RuntimeError('请使用空的录制目录和有效帧号')
    out.mkdir(exist_ok=True,parents=True)
    rt = None
    try:
        stage = spawn(ue.StaticMeshActor, vec(630,0,elevation), rot(0,90,0))
        plane = stage.static_mesh_component
        plane.set_mobility(ue.ComponentMobility.MOVABLE)
        plane.set_static_mesh(ue.load_asset('/Engine/BasicShapes/Plane'))
        plane.set_material(0,ue.load_asset('/Game/FX/StarArc/Preview/M_StarArc_Dusk'))
        stage.set_actor_scale3d(vec(11.,19.56,1.))
        actor = spawn(ue.NiagaraActor,vec(dx,dy,0),rot(roll,tilt,yaw))
        niagara = actor.niagara_component
        system = ue.load_asset(FX+('Set/NS_BlueArc_'+action if action else 'NS_BlueArc'))
        if not system:
            raise RuntimeError('缺少蓝焰刀弧系统')
        niagara.set_asset(system)
        camera = spawn(ue.SceneCapture2D,vec(-800,0,elevation)).capture_component2d
        camera.set_editor_properties(dict(capture_every_frame=False, capture_on_movement=False, fov_angle=fov,
            capture_source=ue.SceneCaptureSource.SCS_FINAL_COLOR_LDR))
        post = camera.get_editor_property('post_process_settings')
        for prop,val in [('auto_exposure_method',ue.AutoExposureMethod.AEM_MANUAL),
                         ('auto_exposure_apply_physical_camera_exposure',False),
                         ('auto_exposure_bias',0.),('motion_blur_amount',0.),('bloom_intensity',.84),
                         ('vignette_intensity',.25)]:
            post.set_editor_property('override_'+prop,True)
            post.set_editor_property(prop,val)
        camera.set_editor_property('post_process_settings',post)
        rt = ue.RenderingLibrary.create_render_target2d(world,width,width*9//16,ue.TextureRenderTargetFormat.RTF_RGBA8)
        camera.set_editor_property('texture_target', rt)
        niagara.activate(True)
        for i in range(max(frames)+1):
            niagara.advance_simulation(1,1/fps)
            if i in frames:
                camera.capture_scene()
                ue.RenderingLibrary.export_render_target(world,rt,str(out),f'Arc{i:03d}.png')
    finally:
        for actor in reversed(live):
            actors.destroy_actor(actor)
        live.clear()
        if rt:
            ue.RenderingLibrary.release_render_target2d(rt)


SHOTS={
    'Rise': (5,60,[51,75,-12,10,-59,20,27]),
    'Crash': (36,139,[64,148,7,27,5,0,-39]),
    'Rush': (2,75,[46,112,-4,-11,-3,0,-33]),
    'Special': (8,138,[50,110,7,26,-7,0,0]),
    'ExSpecial': (0,218,[64,164,-16,15,-8,0,-8]),
}


def record_set(out):
    for name,(lo,hi,camera) in SHOTS.items():
        record(out/name,range(lo,hi),name,1920,120,*camera)
