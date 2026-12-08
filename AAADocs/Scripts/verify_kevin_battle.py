"""@file verify_kevin_battle.py
@brief 从单份连续交战日志核追击、切阶段、空连落地、普攻死亡和清理；画面须另行查看。
"""
import json
import math
import re
import sys
from pathlib import Path

folder = Path(sys.argv[1])
log = (folder/'editor.log').read_text(encoding='utf-8', errors='replace')
events = []
for line in log.splitlines():
    match = re.search(r'KEVIN_BATTLE_(\w+) (\{.*\})', line)
    if match:
        events.append((match[1], json.loads(match[2])))


def rows(kind):
    return [value for name, value in events if name == kind]


def require(value, message):
    if not value:
        raise RuntimeError(message)


def verify_combat_turns(turns):
    episodes = []
    episode = None
    for i, row in enumerate(turns):
        if not row['montage'] and row['turn_from'] in ('AM_Kevin_DashF_KVB', 'AM_Kevin_Ice03_KVB'):
            if episode is None or episode['source'] != row['turn_from']:
                episode = dict(source=row['turn_from'], errors=[], steps=[], frames=[])
            episode['errors'].append(abs(row['target_error']))
            if i and row['frame'] == turns[i-1]['frame'] + 1:
                prev = turns[i-1]
                step = abs((row['yaw'] - prev['yaw'] + 180) % 360 - 180)
                dt = row['game_time'] - prev['game_time']
                if row['focused'] or prev['focused']:
                    require(step <= row['rate'] * dt + 0.25, f"转向超过 CMC 角预算 {row['game_time']:.3f}")
                    if step > 0.05:
                        episode['steps'].append(step)
                        episode['frames'].append(row['frame'])
        elif episode and row['montage']:
            prev = turns[i-1]
            step = abs((row['yaw'] - prev['yaw'] + 180) % 360 - 180)
            consecutive = row['frame'] == prev['frame'] + 1
            if consecutive and row['montage_position'] < 0.25:
                require(step <= row['rate'] * (row['game_time'] - prev['game_time']) + 0.25, '起手帧朝向跳变')
                if episode['steps'] and max(episode['errors']) >= 90:
                    episodes.append(dict(source=episode['source'], next=row['montage'], peak_error=max(episode['errors']),
                                         moving_frames=len(episode['steps']), max_step=max(episode['steps']), start_step=step))
            episode = None
    for source in ('AM_Kevin_DashF_KVB', 'AM_Kevin_Ice03_KVB'):
        require(any(e['source'] == source and e['moving_frames'] >= 2 and
                    (source != 'AM_Kevin_Ice03_KVB' or e['next'] == 'AM_Kevin_Ice02_KVB') for e in episodes),
                '缺少大角度连续转身至起手的同场样本 ' + source)
    return episodes


def verify_pose_transitions(samples, first_dash_end, second_dash_start):
    """读取有明确技能上下文的 ABP 样本。采样间隔内的混合由同场画面复核。"""
    require(all(type(s.get('air_hold_selected')) is bool for s in samples), '缺少 Kevin ABP 空中姿态实值')
    observed = {}
    for s in samples:
        if s['health'] <= 0:
            continue
        falling = 'MOVE_FALLING' in s['movement']
        walking = 'MOVE_WALKING' in s['movement']
        abilities = s['abilities']
        falling_without_montage = falling and not s['montage']
        if first_dash_end <= s['seconds'] < second_dash_start and not abilities and not s['montage']:
            case, expected = 'chase_gap', False
        elif falling_without_montage and 'BP_GA_Kevin_DashF_KVB_C' in abilities:
            case, expected = 'dash_end', False
        elif falling_without_montage and any(a in abilities for a in ('BP_GA_Kevin_Ice02_KVB_C', 'BP_GA_Kevin_Ice03_KVB_C')):
            case, expected = 'ground_attack_end', False
        elif falling_without_montage and any('AirChain' in a for a in abilities):
            case, expected = 'air_chain_fall', True
        elif walking and s['montage'] == 'AM_Kevin_LandingRecovery_KVB':
            case, expected = 'landing_recovery', False
        else:
            continue
        require(s['air_hold_selected'] == expected, f"{case} 在游戏时间 {s['game_time']:.3f} 秒选错基础姿态")
        observed[case] = observed.get(case, 0) + 1
    for case in ('dash_end', 'chase_gap', 'ground_attack_end', 'air_chain_fall', 'landing_recovery'):
        require(case in observed, f'缺少 {case} 的战斗样本')
    return observed


require('KEVIN_BATTLE_FAILURE' not in log, '脚本运行错误')
require(len(rows('READY')) == 1 and len(rows('FINISH')) == 1, '不是一份连续试次')
require(rows('FINISH')[0]['reason'] == 'boss_removed', '没有完成 Boss 生产死亡')
ready = rows('READY')[0]
require(ready['health'] == 1200 and ready['player_health'] == 100, '原生产初始数值不符')
intervention = rows('INTERVENTIONS')[0]
require(all(intervention[k] is False for k in ('direct_boss_activation','health_writes','actor_position_writes','bt_stopped')),
        '存在超出玩家输入和诊断相机的干预')
dash = rows('DASH_END')[:2]
require(len(dash) == 2, '缺两次追击')
for d in dash:
    require(abs(math.hypot(*d['displacement'][:2])-711.144) < 1, '追击未覆盖完整原轨迹')
    require(d['boss_health_delta'] == d['player_health_delta'] == 0, '追击期间发生伤害')
    require(math.sqrt(sum(v*v for v in d['player_displacement'])) < .001, '前两段追击时玩家未保持静止')
health = rows('HEALTH')
require(health and health[-1]['new'] == 0, '没有生产伤害降到零血')
require(all(x['new'] < x['old'] and x['instigator'] and 'GGYGOCharacterSlot' in x['instigator'] for x in health),
        '伤害链不全来自玩家 Slot')
require(any(x['old'] > 600 and x['new'] <= 600 for x in health), '没有 50% 阈值穿越')
phase = rows('PHASE')
require(len(phase) == 1 and 'Kevin.Two' in phase[0]['phase'] and phase[0]['health'] <= 600, '切阶段事实不符')
samples = rows('SAMPLE')
require(samples[-1]['player_health'] > 0, '玩家未存活')
air = [x for x in rows('LANDED') if any('AirChain' in a for a in x.get('active_abilities', []))]
require({a for x in air for a in x['active_abilities'] if 'AirChain' in a} == {'BP_GA_Kevin_AirChain01_KVB_C','BP_GA_Kevin_AirChain02_KVB_C'}, '缺一条空连的当栈落地事实')
require(air and all(not x['character'] and 'StaticMeshActor_0' in x['actor'] for x in air), '空连缺当栈 GA／环境落地')
require(not any(x['character'] for x in rows('LANDED')), '仍有角色 Landed')
require(rows('PLAYER_QUIET') and not rows('PLAYER_QUIET')[-1]['active'] and not rows('PLAYER_QUIET')[-1]['action_motion'], '玩家自身能力未完成收尾')
require('LogGGYGOAbilitySystem: Error:' not in log, '仍有 AbilitySystem 运行错误')
require(rows('DEATH_FINISHED') and rows('CLEANUP_WAIT')[-1]['game_seconds'] >= 5, '缺死亡完成或五秒游戏时间清理')
cleanup = rows('CLEANUP')[-1]
require(cleanup['death_finished'] and not cleanup['boss_avatar'] and not cleanup['resources'], '死亡资源清理不完整')
images = rows('IMAGE')
require(images and all(x['saved'] and x['readback'] and 'COMPLETE' in x['status'] for x in images), '截图读回失败')
result = dict(passed=True, first_two_dash_cm=[math.hypot(*x['displacement'][:2]) for x in dash],
    phase_change=phase[0], air_landings=[dict(game_time=x['game_time'], abilities=x['active_abilities'], actor=x['actor']) for x in air],
    boss_health=health[-1]['new'], player_health=samples[-1]['player_health'],
    cleanup_game_seconds=rows('CLEANUP_WAIT')[-1]['game_seconds'], images=len(images),
    observed=rows('FINISH')[0]['observed'], input_policy_changes=rows('INPUT_POLICY'), visual_review='required')
if '--pose-transitions' in sys.argv[2:]:
    starts = rows('DASH_BEGIN')
    require(len(starts) >= 2, '缺少前两段追击的起手记录')
    gap = starts[1]['game_time'] - dash[0]['game_time']
    require(0.0 < gap < 1.165, '首两段续追空档未短于旧 P3 样本')
    result['dash_gap_game_seconds'] = gap
    result['combat_turns'] = verify_combat_turns(rows('TURN'))
    result['pose_transitions'] = verify_pose_transitions(samples, dash[0]['seconds'], starts[1]['seconds'])
(folder/'checks.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False,indent=2))
