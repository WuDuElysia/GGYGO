"""离线核对 observe_pyrios_action_steps.py 的正式按键及逐端回执。参数为各次输出目录。"""
from itertools import groupby
import json
from pathlib import Path
import sys

FRONT = 'AM_Pyrios_Sprint'
BACK = 'AM_Pyrios_Evade_Back'
RUSH = 'Rush_01'
NORMAL = [RUSH, 'Normal_02', 'Normal_03']
EXPECTED = {
    'start_release': ['Normal_01'],
    'walk': [], 'control': [FRONT], 'turn': [FRONT], 'turn_interrupt': [FRONT, FRONT],
    'rush_release': [FRONT,RUSH], 'rush_hold': [FRONT,*NORMAL], 'rush_mid': [FRONT,*NORMAL],
    'special_release': [FRONT,'Special_01'], 'special_hold': [FRONT,'Special_01'],
    'evade': [FRONT, FRONT], 'cancel': [FRONT, RUSH, BACK],
    'dodge_attack': [FRONT, FRONT, RUSH], 'enhanced': [FRONT,'ExSpecial_01'],
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def verify(file):
    data = json.loads(file.read_text(encoding='utf8'))
    case = data['case']
    require(not data['error'],data['error'])
    require(data['players'] in (1,3) and data['keys'] and data['frames'], '缺场次或输入')
    sides = ('owner',) if data['players']==1 else ('owner','server','observer')
    result = {}
    for side in sides:
        rows = [r[side] for r in data['frames']]
        sequence = [k for k,_ in groupby(r['m'] for r in rows) if k]
        if case == 'enhanced':
            # 同一 Montage 可在相邻帧直接重入。校验真实按键、片时钟回起点和每次命中后的属性变化。
            starts = [i for i,r in enumerate(rows) if r['m']=='Normal_01'
                      and (i==0 or rows[i-1]['m']!=r['m'] or r['pos'] < rows[i-1]['pos'])]
            require(len(starts)==8 and sum(key=='LeftMouseButton' and down for _,key,down in data['keys'])==8,
                    '有效普攻蓄能路径缺失')
            require([v for v,_ in groupby(r['energy'] for r in data['frames'])]==[*range(0,41,5),0],
                    '强化能量不符')
            sequence = [k for k,_ in groupby(r['m'] for r in rows[starts[-1]:]) if k][1:]
        require(sequence == EXPECTED[case], f'{side} 实际动作 {sequence}')
        foot = [(i,s) for i,r in enumerate(rows) for s in r['sounds'] if 'Footstep' in s[1]]
        require(foot, f'{side} 未观察到正向脚步')
        sounds = {s[1] for r in rows for s in r['sounds']}
        if case in ('rush_hold', 'rush_mid'):
            require({'SW_Pyrios_Skill_Attack_Normal_02_1','SW_Pyrios_Skill_Attack_Normal_03_1'} <= sounds,
                    f'{side} 缺少连击动作声')
        if case.startswith('special'):
            require('SW_Pyrios_Skill_Attack_Special_01_1' in sounds, f'{side} 缺少特殊技动作声')
        leaks = [(i,rows[i]['m'],s) for i,s in foot if rows[i]['active'] or rows[i]['m']]
        require(not leaks, f'{side} 接管中新增移动音源 {leaks[:3]}')
        require(not any(rows[i]['motion']=='NONE' for i,_ in foot), f'{side} 无移动段时产生脚步')
        require(not any(r['action'] and r['motion']!='NONE' for r in rows),
                f'{side} 动作位移仍携带移动段')
        if case == 'start_release':
            require(any(r['motion']=='WALK_START' for r in rows), '缺实际起步')
        elif case != 'walk':
            require(any(r['gait']=='RUN' and r['motion']=='WALK_RUN' for r in rows), f'{side} 缺实际跑步')
        if case in ('rush_mid','rush_release','special_release','enhanced','start_release'):
            end = max(i for i,r in enumerate(rows) if r['m'])
            require(not any(r['motion'].endswith('STOP') for r in rows[end:]), f'{side} 松键后错误收步')
            require(not any(i>end for i,_ in foot), f'{side} 攻击结束后多余落脚')
        if case in ('rush_hold','special_hold','evade'):
            end = max(i for i,r in enumerate(rows) if r['m'])
            require(any(r['gait'] in ('WALK','RUN') for r in rows[end:]), f'{side} 持方向未恢复')
            require(any(i>end and rows[i]['motion'] in ('WALK_START','WALK_RUN') for i,_ in foot),
                    f'{side} 方向仍在但未恢复脚步')
        if case.startswith('turn'):
            turns = [i for i,r in enumerate(rows) if r['turn']=='TURNING' and (not i or rows[i-1]['turn']!='TURNING')]
            if case == 'turn_interrupt':
                # 首次反向被前闪中断；保持反向接跑仍需转身，然后再次主动反向。
                switch = max(frame for frame,key,down in data['keys'] if key=='W' and down)
                require(len(turns)==3 and data['frames'][turns[1]]['frame'] < switch < data['frames'][turns[2]]['frame']
                        and any(r['m']==FRONT for r in rows[turns[0]:turns[1]]), f'{side} 转身重入异常 {turns}')
            else:
                require(len(turns)==1, f'{side} 转身次数 {len(turns)}')
        require(not rows[-1]['m'] and not rows[-1]['active'] and not rows[-1]['anim_walk_run']
                and rows[-1]['motion']=='NONE' and rows[-1]['speed']<1.,
                f'{side} 未回待机')
        if case in ('control','walk'):
            require(any(r['motion'].endswith('STOP') for r in rows),'缺正常收步')
        result[side]=len(foot)
    return result


if __name__ == '__main__':
    bad = []
    for directory in sys.argv[1:]:
        root = Path(directory)
        files = sorted(root.glob('*/result.json'))
        require(files and (root/'done').exists(),f'{directory} 未完成')
        for file in files:
            try:
                print(file.parent,verify(file))
            except (ValueError,KeyError) as exc:
                bad.append((file.parent.name,str(exc)))
    if bad or len(sys.argv)<2:
        raise SystemExit(str(bad) if bad else '需要回执目录')
