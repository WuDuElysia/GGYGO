# Pyrios 冲刺接跑

UE 5.9 正式玩家 `BP_PC_Pyrios` 在地面点按左 Shift 发起一次前冲，玩家可以在「移动 · 冲刺」修改按键。收尾时仍有方向输入就接跑，无方向输入则收停。

## 实现

原 `IA_Sprint` 通过 `InputTag.Sprint` 激活 `DA_AbilitySet_Pyrios` 授予的 `GA_Pyrios_Sprint`。其 `AM_Pyrios_Sprint` 使用原 `Evade_Front_01` 的第 0 至 97 帧。原前向位移曲线在第 97 帧首次达到峰值，60 fps 下为 1.617 秒、1060.045 厘米。完整源动画长 6.183 秒。

CMC 消费原动作位移。原 Montage 与位移都自然完成时，GA 蓝图读取该 CMC 的 `HasMoveInput`，仅在此时仍有输入的情况下调用 `RequestRunOnNextMove`。正式角色使用 `ABP_Pyrios`，复用原来的 `BS_Pyrios_WalkRun` 和 `WalkRunBlendAlpha`。独立的 `GA_Dodge` 继续占位。

若原 Montage 正在自然混出、同组后继播放在此时接管，原任务向订阅该情形的能力派发一次中断。冲刺按取消结束，后继播放继续，下一次移动按正常步态起步。

## 单机验收

UE 5.9 编辑器目标与冲刺蓝图编译通过。使用 `L_Movement_Test` 中正式 GameMode、玩家输入与角色，完成以下检查。

| 场景 | 实测 |
| --- | --- |
| 点按左 Shift，持续按 W | 平地胶囊前移 1060.05 厘米。以按键为起点，约 1.63 秒达到原曲线终点，约 1.68 秒结束能力，下一次移动更新进入 Run，约 1.86 秒时 BlendSpace 权重达到 1。松开 W 后收停。 |
| 正式菜单改绑 J | 点击冲刺行并输入 J，关页后左 Shift 失效，点按 J 发起冲刺。收尾无方向时保持静止。验收结束后已恢复隔离配置的左 Shift。 |
| 中途取消 | 原能力与位移退出，再按 W 从 Walk 起步。 |
| 位移已结束、原 Montage 正在自然混出时被同组播放打断 | 原冲刺能力退出，后继 Montage 继续播放。再按 W 从 Walk 起步，左 Shift 可再次冲刺。 |

[正式玩家输入与逐帧记录](../../Saved/Codex/PyriosSprint/player_final.json) · [冲刺画面](../../Saved/Codex/PyriosSprint/Sprint_PlayerFinal.png) · [接跑画面](../../Saved/Codex/PyriosSprint/Run_PlayerFinal.png) · [混出中断复验](../../Saved/Codex/PyriosSprint/late_final.json)
