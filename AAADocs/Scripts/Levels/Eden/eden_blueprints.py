"""@file eden_blueprints.py
@brief 在可编辑的蓝图中制作踏面循环和白光传送。Python 只在建图时执行。"""

import unreal as ue
from eden_route import BEHIND, COUNT, FIRST_X, FIRST_Z, LANDING, RISE, STRIDE, VISIBLE

BP = ue.BlueprintEditorLibrary
AS = ue.EditorAssetLibrary
ROOT = '/Game/Map/Eden'
STAIR = ROOT + '/Blueprints/BP_EdenStep'
EXIT = ROOT + '/Blueprints/BP_EdenLightGate'


def need(result, reason):
    if not result:
        raise RuntimeError(reason)
    return result


class Graph:
    def __init__(self, path, base, event):
        self.path = path
        self.asset = need(BP.create_blueprint_asset_with_parent(path, base.static_class()), path)
        self.graph = ue.BlueprintGraphEditor.get_graph_editor(BP.find_event_graph(self.asset))
        self.event = self.graph.find_event_node(event) or BP.add_event_override(
            self.asset, event, ue.IntPoint(0, 0)
        )
        need(self.event, event).set_node_pos(ue.IntPoint(0, 0))

    def call(builder, fn, x, y, **pins):
        n = need(builder.graph.add_call_function_node('/Script/Engine.' + fn), fn)
        n.set_node_pos(ue.IntPoint(x, y))
        for name, value in pins.items():
            dst = need(n.find_input_pin(name), fn + '.' + name)
            if isinstance(value, tuple):
                start, key = value
                need(need(start.find_output_pin(key), fn + ' ' + key).try_create_connection(dst), fn + ' ' + name)
            else:
                need(dst.set_pin_value(str(value)), fn + ' ' + name + '=' + str(value))
        return n

    def math(self, fn, x, y, **pins):
        return self.call('KismetMathLibrary.' + fn, x, y, **pins), 'ReturnValue'

    def branch(self, x, y, event, cond):
        n = need(self.graph.add_branch_node(), '判断')
        n.set_node_pos(ue.IntPoint(x, y))
        for dest, (src, key) in [('execute', event), ('Condition', cond)]:
            need(src.find_output_pin(key).try_create_connection(n.find_input_pin(dest)), dest)
        return n

    def finish(self):
        need(BP.compile_blueprint(self.asset), self.path + ' 编译未通过')
        need(AS.save_loaded_asset(self.asset, False), self.path + ' 保存失败')
        return self.asset.generated_class()


def step_blueprint():
    if AS.does_asset_exist(STAIR):
        return AS.load_asset(STAIR).generated_class()
    g = Graph(STAIR, ue.StaticMeshActor, 'ReceiveTick')
    pawn = g.call('GameplayStatics.GetPlayerPawn', 0, 260)
    valid = g.call('KismetSystemLibrary.IsValid', 330, 125, Object=(pawn, 'ReturnValue'))
    start = g.branch(610, 0, (g.event, 'then'), (valid, 'ReturnValue'))

    def foot(actor, y):
        p = g.call('Actor.K2_GetActorLocation', 550, y, **actor)
        v = g.call('KismetMathLibrary.BreakVector', 840, y, InVec=(p, 'ReturnValue'))
        d = g.math('Subtract_DoubleDouble', 1070, y, A=(v, 'X'), B=FIRST_X)
        q = g.math('Divide_DoubleDouble', 1290, y, A=d, B=STRIDE)
        return g.math('Round', 1510, y, A=q)

    player = foot({'self': (pawn, 'ReturnValue')}, 310)
    own = foot({}, 650)
    # 前后端整体平移窗口。用当前级的余数保留踏板的固定槽号，跨帧跳级也能一次归位。
    low = g.math('Subtract_IntInt', 1720, 310, A=player, B=BEHIND)
    first = g.math('Clamp', 1930, 310, Value=low, Min=0, Max=COUNT - VISIBLE)
    diff = g.math('Subtract_IntInt', 2160, 530, A=own, B=first)
    positive = g.math('Add_IntInt', 2370, 530, A=diff, B=COUNT)
    residue = g.math('Percent_IntInt', 2580, 530, A=positive, B=VISIBLE)
    target = g.math('Add_IntInt', 2810, 310, A=first, B=residue)
    changed = g.math('NotEqual_IntInt', 3060, 210, A=target, B=own)
    move = g.branch(3320, 0, (start, 'then'), changed)

    def axis(y, stride, offset):
        relative = g.math('Multiply_IntInt', 3270, y, A=target, B=stride)
        coord = g.math('Add_IntInt', 3490, y, A=relative, B=offset)
        return g.math('Conv_IntToDouble', 3690, y, InInt=coord)

    xyz = g.math('MakeVector', 3920, 340, X=axis(340, STRIDE, FIRST_X), Z=axis(550, RISE, FIRST_Z))
    g.call(
        'Actor.K2_SetActorLocation',
        4210,
        0,
        execute=(move, 'then'),
        NewLocation=xyz,
        bSweep='false',
        bTeleport='true',
    )
    # 玩家抵达草场后关闭每块踏板的更新，楼梯不消耗后续战斗帧。
    done = g.math('Greater_IntInt', 3560, -300, A=player, B=COUNT + 10)
    stop = g.branch(3920, -360, (move, 'else'), done)
    g.call('Actor.SetActorTickEnabled', 4220, -360, execute=(stop, 'then'), bEnabled='false')
    return g.finish()


def gate_blueprint(progress):
    if AS.does_asset_exist(EXIT):
        return AS.load_asset(EXIT).generated_class()
    g = Graph(EXIT, ue.TriggerBox, 'ReceiveActorBeginOverlap')
    pawn = g.call('GameplayStatics.GetPlayerPawn', 0, 230)
    active = g.math('EqualEqual_ObjectObject', 360, 175, A=(g.event, 'OtherActor'), B=(pawn, 'ReturnValue'))
    entry = g.branch(670, 0, (g.event, 'then'), active)
    # 一份材质进度，读取同一个 Pawn 的连续坐标，避免相机臂长影响台阶升降。
    tick = g.graph.find_event_node('ReceiveTick') or BP.add_event_override(
        g.asset, 'ReceiveTick', ue.IntPoint(0, -680)
    )
    need(tick, '光门进度更新').set_node_pos(ue.IntPoint(0, -680))
    tracked = g.call('GameplayStatics.GetPlayerPawn', 0, -400)
    valid = g.call('KismetSystemLibrary.IsValid', 375, -480, Object=(tracked, 'ReturnValue'))
    update = g.branch(690, -680, (tick, 'then'), (valid, 'ReturnValue'))
    loc = g.call('Actor.K2_GetActorLocation', 630, -330, self=(tracked, 'ReturnValue'))
    axis = g.call('KismetMathLibrary.BreakVector', 950, -330, InVec=(loc, 'ReturnValue'))
    dist = g.math('Subtract_DoubleDouble', 1190, -330, A=(axis, 'X'), B=FIRST_X)
    index = g.math('Divide_DoubleDouble', 1430, -330, A=dist, B=STRIDE)
    g.call(
        'KismetMaterialLibrary.SetScalarParameterValue',
        1930,
        -680,
        execute=(update, 'then'),
        Collection=progress.get_path_name(),
        ParameterName='Progress',
        ParameterValue=index,
    )
    once = g.call(
        'Actor.SetActorEnableCollision', 930, 0, execute=(entry, 'then'), bNewActorEnableCollision='false'
    )

    def fade(previous, x, fade_in):
        camera = g.call('GameplayStatics.GetPlayerCameraManager', x, 420)
        return g.call(
            'PlayerCameraManager.StartCameraFade',
            x,
            0,
            self=(camera, 'ReturnValue'),
            execute=(previous, 'then'),
            FromAlpha='1.0' if fade_in else '0.0',
            ToAlpha='0.0' if fade_in else '1.0',
            Duration='1.05' if fade_in else '0.40',
            Color='(R=1.0,G=1.0,B=1.0,A=1.0)',
            bShouldFadeAudio='false',
            bHoldWhenFinished='false' if fade_in else 'true',
        )

    cover = fade(once, 1260, False)
    wait = g.call('KismetSystemLibrary.Delay', 1660, 0, execute=(cover, 'then'), Duration='0.46')
    arrive = g.call(
        'Actor.K2_TeleportTo',
        2010,
        0,
        execute=(wait, 'then'),
        self=(g.event, 'OtherActor'),
        DestLocation='(X=%d,Y=%d,Z=%d)' % LANDING,
        DestRotation='(Pitch=0,Yaw=0,Roll=0)',
    )
    ok = g.branch(2390, 0, (arrive, 'then'), (arrive, 'ReturnValue'))
    stop = g.call('Actor.SetActorTickEnabled', 2620, 0, execute=(ok, 'then'), bEnabled='false')
    settle = g.call('KismetSystemLibrary.Delay', 2940, 0, execute=(stop, 'then'), Duration='0.16')
    fade(settle, 3270, True)
    again = g.call(
        'Actor.SetActorEnableCollision', 2650, 790, execute=(ok, 'else'), bNewActorEnableCollision='true'
    )
    fail = g.call(
        'KismetSystemLibrary.PrintString',
        3030,
        790,
        execute=(again, 'then'),
        InString='伊甸星庭落点被阻挡，传送未执行',
    )
    fade(fail, 3460, True)
    return g.finish()
