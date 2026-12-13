"""@file eden_route.py
@brief 玻璃阶梯的关卡制作尺寸和蓝图窗口验算。长度单位为厘米。"""

FIRST_X = -20000
FIRST_Z = 9000
STRIDE = 62
RISE = 24
PILLARS = (14, 44, 74)
COUNT = 100
VISIBLE = 20
BEHIND = 9
GOAL_X = FIRST_X + (COUNT - 1) * STRIDE
GOAL_Z = FIRST_Z + (COUNT - 1) * RISE
LANDING = (0, 0, 106)


def position(index):
    return (FIRST_X + index * STRIDE, 0, FIRST_Z + index * RISE)


def step_for_slot(index, slot):
    """按玩家脚下的序号计算同一块踏板应落在哪一级。"""
    first = max(0, min(index - BEHIND, COUNT - VISIBLE))
    return first + (slot - first + COUNT) % VISIBLE


def verify():
    assert COUNT % VISIBLE == 0
    steps = list(range(VISIBLE))
    updates = 0
    for index in list(range(COUNT)) + list(range(COUNT - 1, -1, -1)):
        next_steps = [step_for_slot(index, v % VISIBLE) for v in steps]
        low = max(0, min(index - 9, 80))
        assert set(next_steps) == set(range(low, low + 20))
        assert index in next_steps
        diff = set(steps) ^ set(next_steps)
        assert len(diff) in (0, 2)
        updates += sum(m != n for m, n in zip(steps, next_steps))
        steps = next_steps
    assert updates == 160 and steps == list(range(20))
    for a in range(COUNT):
        old = [step_for_slot(a, k) for k in range(VISIBLE)]
        for b in range(COUNT):
            current = sorted(step_for_slot(b, k % VISIBLE) for k in old)
            assert len(set(current)) == 20 and current[-1] - current[0] == 19
            assert b in current and current[0] >= 0 and current[-1] <= 99
    print('EDEN_RANGE_OK forward=100 reverse=100 jumps=10000 moves=160')


if __name__ == '__main__':
    verify()
