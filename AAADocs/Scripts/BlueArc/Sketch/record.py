"""独立 Entry 地图里按同一个动画时间摆角色和 Niagara，输出快速样片。"""
import json
import traceback
import unreal as ue

V,R = ue.Vector,ue.Rotator


class Take:
    def __init__(self, system, draft, out, frames, views, width=1280):
        self.actors = ue.get_editor_subsystem(ue.EditorActorSubsystem)
        self.world = ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_editor_world()
        if self.world.get_path_name() != '/Engine/Maps/Entry.Entry':
            raise RuntimeError('需要独立 Entry')
        self.live, self.rows, self.out = [], [], out
        self.rt = None
        out.mkdir(parents=True,exist_ok=False)
        self.busy = False
        self.steps = self.sample(system, draft, frames, views, width)
        self.hook = ue.register_slate_post_tick_callback(self.tick)

    def spawn(self, cls, p=V(), rotation=R()):
        actor = self.actors.spawn_actor_from_class(cls,p,rotation,transient=True)
        self.live.append(actor)
        return actor

    def sample(self, system, d, frames, views, width):
        body = self.spawn(ue.SkeletalMeshActor,V(*d['previewOffset'])).get_editor_property('skeletal_mesh_component')
        body.set_skeletal_mesh_asset(ue.load_asset(d['mesh']))
        body.set_animation_mode(ue.AnimationMode.ANIMATION_SINGLE_NODE)
        body.set_editor_property('visibility_based_anim_tick_option',ue.VisibilityBasedAnimTickOption.ALWAYS_TICK_POSE_AND_REFRESH_BONES)
        body.set_forced_lod(1)
        seq = ue.load_asset(d['sequence'])
        body.set_animation(seq)
        body.set_play_rate(0.)
        body.stop()
        body.set_position(0.,False)
        ue.get_editor_subsystem(ue.LevelEditorSubsystem).editor_set_viewport_realtime(True)
        body.set_component_tick_enabled(True)
        body.set_update_animation_in_editor(True)
        body.set_editor_property('enable_update_rate_optimizations',False)
        for angle,power,color in [((-46,-35),7.4,(1.,.94,.90)),((-24,149),5.2,(.56,.78,1.)),((-65,65),4.,(.66,.71,1.))]:
            light = self.spawn(ue.DirectionalLight,V(),R(0,*angle)).light_component
            light.set_mobility(ue.ComponentMobility.MOVABLE)
            light.set_intensity(power)
            light.set_light_color(ue.LinearColor(*color,1.))
        fill = self.spawn(ue.PointLight,V(135,-155,170)).light_component
        fill.set_mobility(ue.ComponentMobility.MOVABLE)
        fill.set_use_inverse_squared_falloff(False)
        fill.set_intensity(13.)
        fill.set_cast_shadows(False)
        fill.set_light_color(ue.LinearColor(.40,.69,1.,1.))
        fx = self.spawn(ue.NiagaraActor).niagara_component
        fx.set_asset(system)
        fx.deactivate()
        plane = self.spawn(ue.StaticMeshActor)
        surface = plane.static_mesh_component
        surface.set_mobility(ue.ComponentMobility.MOVABLE)
        surface.set_static_mesh(ue.load_asset('/Engine/BasicShapes/Plane'))
        surface.set_material(0,ue.load_asset('/Game/FX/StarArc/Preview/M_StarArc_Dusk'))
        plane.set_actor_scale3d(V(22,22,1))
        eye = self.spawn(ue.SceneCapture2D)
        cam = eye.capture_component2d
        self.rt = ue.RenderingLibrary.create_render_target2d(self.world,width,width*9//16,ue.TextureRenderTargetFormat.RTF_RGBA8)
        cam.set_editor_properties(dict(texture_target=self.rt,capture_every_frame=False,capture_on_movement=False,
            capture_source=ue.SceneCaptureSource.SCS_FINAL_COLOR_LDR))
        post = cam.get_editor_property('post_process_settings')
        for k,v in dict(auto_exposure_method=ue.AutoExposureMethod.AEM_MANUAL,auto_exposure_apply_physical_camera_exposure=False,
                        auto_exposure_bias=.15,motion_blur_amount=0.,bloom_intensity=.67,vignette_intensity=.32).items():
            post.set_editor_property('override_'+k,True)
            post.set_editor_property(k,v)
        post.set_editor_property('ambient_cubemap',ue.load_asset('/Engine/MapTemplates/Sky/DaylightAmbientCubemap'))
        post.set_editor_property('override_ambient_cubemap_intensity',True)
        post.set_editor_property('ambient_cubemap_intensity',2.0)
        post.set_editor_property('override_color_gamma_shadows',True)
        post.set_editor_property('color_gamma_shadows',ue.Vector4(1.,1.,1.,1.16))
        cam.set_editor_property('post_process_settings',post)
        for _ in range(25):
            yield
        for name,yaw,pitch,distance,fov,center in views:
            dest = self.out/name
            dest.mkdir()
            aim = V(*center)
            axis = ue.MathLibrary.get_forward_vector(R(0,pitch,yaw))
            eye.set_actor_location_and_rotation(aim-axis*distance,R(0,pitch,yaw),False,False)
            plane.set_actor_location_and_rotation(aim+axis*465,R(0,90+pitch,yaw),False,False)
            cam.set_editor_property('fov_angle',fov)
            for index in frames:
                seconds = index/600.
                body.set_position(seconds,False)
                body.override_animation_data(seq,False,False,seconds,0.)
                yield
                if abs(body.get_position()-seconds)>1.e-5:
                    raise RuntimeError('角色时间与采样时刻不符')
                tip = body.get_socket_transform('Ctr_Weapon_B_05',ue.RelativeTransformSpace.RTS_WORLD)
                p = ue.MathLibrary.transform_location(tip,V(40.55396,-1.86295,0))
                if index == 80 and ((p.x-44.29)**2+(p.y-221.42)**2+(p.z-40.17)**2)**.5 > 1.:
                    raise RuntimeError('F8 骨骼姿态与草绘视口不一致')
                self.rows.append([name,index/10,p.x,p.y,p.z])
                fx.set_paused(False)
                fx.reinitialize_system()
                if index:
                    fx.advance_simulation(index,1/600.)
                fx.set_paused(True)
                cam.capture_scene()
                ue.RenderingLibrary.export_render_target(self.world,self.rt,str(dest),f'Frame{index:03d}.png')
            fx.deactivate()
            yield

    def tick(self,dt):
        if self.busy:
            return
        self.busy = True
        try:
            next(self.steps)
            self.busy = False
            return
        except StopIteration:
            error = ''
        except Exception:
            error = traceback.format_exc()
        ue.unregister_slate_post_tick_callback(self.hook)
        for actor in reversed(self.live):
            self.actors.destroy_actor(actor)
        if self.rt:
            ue.RenderingLibrary.release_render_target2d(self.rt)
        (self.out/'take.json').write_text(json.dumps(dict(error=error,frames=self.rows)),encoding='utf8')
