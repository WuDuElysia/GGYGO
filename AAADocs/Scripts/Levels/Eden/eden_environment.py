"""@file eden_environment.py
@brief 单机 PIE 逐项测草、冠层、落叶、体积雾及局部投影。只操作本次游戏世界。
"""

import unreal as ue

from eden_leaf_fall import LEAF_DISTANCE, SYSTEM, crown_components
from eden_pcg import WIND_MESHES, WIND_STOP_CM

GS = ue.GameplayStatics
# 两处都保持风动。只对比「材质位移是否让虚拟阴影贴图重画」。
CACHE_TESTS = {"Live": (), "Inner": ("BlushingCrown",), "Both": tuple(LEAF_DISTANCE),
               "Vines": ("Wisteria",), "Repeat": ()}


class Environment:
    def __init__(self, world, grass):
        assert world == ue.get_editor_subsystem(ue.UnrealEditorSubsystem).get_game_world()
        assert len(grass) == len(WIND_MESHES)
        self.grass = grass
        for c in grass:
            assert c.get_editor_property("world_position_offset_disable_distance") == WIND_STOP_CM
        self.crown = crown_components(world)
        assert ue.SystemLibrary.get_console_variable_int_value("r.Shadow.Virtual.Enable") == 1
        self.original = {k: c.get_editor_property("shadow_cache_invalidation_behavior") for k, c in self.crown.items()}
        system = ue.load_asset(SYSTEM)
        assert system
        (self.leaves,) = [a.niagara_component for a in GS.get_all_actors_of_class(world, ue.NiagaraActor)
                          if a.niagara_component.get_asset() == system]
        (haze,) = GS.get_all_actors_of_class(world, ue.ExponentialHeightFog)
        self.fog = haze.get_component_by_class(ue.ExponentialHeightFogComponent)
        self.lights = [a.light_component for a in GS.get_all_actors_of_class(world, ue.SpotLight)
                       if a.light_component.get_editor_property("cast_shadows")]
        assert len(self.lights) == 2
        self.verify("Initial")

    def shadow_mode(self, name, mode):
        if mode not in CACHE_TESTS:
            return self.original[name]
        kind = type(self.original[name])
        return kind.RIGID if name in CACHE_TESTS[mode] else kind.AUTO

    def apply(self, mode):
        if mode in CACHE_TESTS:
            for name, c in self.crown.items():
                c.set_editor_property("shadow_cache_invalidation_behavior", self.shadow_mode(name, mode))
            self.verify(mode)
            return
        # 对照停用位移求值，风的强度设零仍会执行着色器。保持原实例、距离设置和 MPC 数据。
        for c in self.grass:
            c.set_evaluate_world_position_offset(mode != "NoGrassWPO")
        for c in self.crown.values():
            c.set_evaluate_world_position_offset(mode != "NoCrownWPO")
        self.leaves.set_paused(mode == "NoLeaves")
        self.leaves.set_visibility(mode != "NoLeaves")
        self.fog.set_volumetric_fog(mode != "NoVolume")
        for light in self.lights:
            light.set_cast_shadows(mode != "NoSpotShadows")
        self.verify(mode)

    def verify(self, mode):
        assert all(c.get_editor_property("evaluate_world_position_offset") == (mode != "NoGrassWPO")
                   for c in self.grass)
        assert all(c.get_editor_property("evaluate_world_position_offset") == (mode != "NoCrownWPO")
                   for c in self.crown.values())
        assert self.leaves.is_active() and self.leaves.is_paused() == (mode == "NoLeaves")
        assert self.leaves.is_visible() == (mode != "NoLeaves")
        assert self.fog.get_editor_property("enable_volumetric_fog") == (mode != "NoVolume")
        assert all(light.get_editor_property("cast_shadows") == (mode != "NoSpotShadows") for light in self.lights)
        policy = {k: c.get_editor_property("shadow_cache_invalidation_behavior") for k, c in self.crown.items()}
        assert policy == {k: self.shadow_mode(k, mode) for k in self.crown}, policy
        ue.log(f"EDEN_ENVIRONMENT {mode} grass={len(self.grass)} crown={len(self.crown)} "
               f"leaves={self.leaves.is_visible()} volume={self.fog.get_editor_property('enable_volumetric_fog')} "
               f"spots={sum(light.get_editor_property('cast_shadows') for light in self.lights)} {policy}")
