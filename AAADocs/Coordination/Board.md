# 需求看板

统筹维护需求列表；所有人自己维护占用表。规则见 [TaskWorkflow](../Rules/TaskWorkflow.md)。

**2026-11-11 交接**：Kiro 这一批到此结束，剩余工作交给 Codex，先读 [Codex 交接](Handover_Codex.md)。证据文件在 `.agents/` 和 `Saved/` 下，只在本机，不入库。

## 需求

每个需求一行。详情只写在需求记录里，这里不复制。

| 需求 | 负责人 | 状态 | 需求记录 |
| --- | --- | --- | --- |
| 残虹战斗角色 | Codex | 常态五连、第二形态四连、双终结技及切形态均已单机打靶命中。136 条有系统路径的特效通知已挂回动作，七条缺失路径。常态首刀已按源发射器重建并实机打靶，原版独立收刀待对照。[连段接口](https://github.com/WuDuElysia/GGYGO_Source/commit/c18cf22) | [残虹战斗角色](../需求文档/残虹战斗角色.md) |
| 工程整理与 055 Kuhara 特效 | Codex | 工程入口、工具目录和改键菜单已整理。055 的 54 份分层学习系统和四处直接通知已演示。「情报猎手」已补吸附、五发弹道与命中反馈，完成单机整招实拍；原网格、材质与其它通知仍有缺项。[情报猎手修复](https://github.com/WuDuElysia/GGYGO/commit/c31f1f9f8e5a669b1ce52d344b2cb07948144dfc) | [工程整理与 055 特效](../需求文档/工程整理与055特效.md) |
| 月坑环站加载与地图资源管理 | Codex | 已交付。22 件静态装饰合为 3 组，环站与 P3 按主资产登记，上层折返过门实打通过。[命中粒子复用](https://github.com/WuDuElysia/GGYGO_Source/commit/50ced2dbb9b107c1c74eb11cb89dac4f41965af5) | [月坑环站灰盒试玩](../需求文档/月坑环站灰盒试玩.md) |
| Pyrios 战斗特效与急转返修 | Codex | [三段普攻、特殊技及强化特殊技已接回原包特效曲线](https://github.com/WuDuElysia/GGYGO/commit/4adb01184523b8a94ee92cd2da4fd1fdea0ccac1)。单机打靶分别命中 3、3、5 次，四层落地材质按粒子寿命播放。[空中三斩已修正高光时点与原色](https://github.com/WuDuElysia/GGYGO/commit/5f7210f0f3b097ded96da2323378050d05ce58ed)，实打可见三道峰值。第三道蓝晕仍收得较快，落地竖弧仍偏淡。[三连刀光受光与脚底爆点已交付](https://github.com/WuDuElysia/GGYGO/commit/c0ffd9e)。正式工程重开后，砸地爆闪和裂缝中心离地 0.5 厘米，三段实打将靶生命从 1000 降至 940。[首刀横劈已按原片从右前方入刃并扫向左侧](https://github.com/WuDuElysia/GGYGO/commit/70f22df)，打靶复验通过。此前已交付 119 段身体动作、17 段镜头与七套处决预演。 | [原包核对与实机慢放](../需求文档/fx_audio_wiring.md) |
| UE 5.9 副本迁移 | System 原会话（Codex） | UE 5.9 的两个桌面入口已恢复。GGYGO 快捷方式直达工程，月坑环站已进入 PIE，原引擎快捷方式可打开项目浏览器。[启动修复](https://github.com/WuDuElysia/GGYGO/commit/e625fd4)。V8 普通启动返修已核收并推送（[修复提交](https://github.com/WuDuElysia/GGYGO/commit/fdf1e76)）：两份 Target 升 V8、59 个测试编译输入保留，Editor 构建与普通启动实拍通过，自有 UE 已退出。原迁移已完成并推送父子 codex/ue59-migration 分支：编译、资产、玩家／换人、Kevin 完整战斗与死亡清理、最小联机通过，统筹实拍核收和 GameFeature 差分评审通过。可用副本 F:/ue_project/GGYGO_UE59；原 5.8 工程保留。启动诊断／运行告警及 Cook、设备、性能、完整网络、非空受管 GF 未验范围保持，无在途。[迁移提交](https://github.com/WuDuElysia/GGYGO/commit/22566e2) | [ue59_migration](../需求文档/ue59_migration.md) |
| 普攻第一段主弧与冷首击 | Kiro | 已完成：共享网格角点错位重导入后主弧连续可见；未预热首击等资源就绪后出刀，FX 同帧可见（[主弧证据](../../.agents/tasks/requirements-closeout/evidence/I01.md)、[冷首击证据](../../.agents/tasks/requirements-closeout/evidence/I02.md)） | [normal01_first_strike](../需求文档/normal01_first_strike.md) |
| 普攻连段生产冒烟与活尾 | Codex（待统筹指定） | 需用户：攻击接续点之前的按下要不要存起来留到下一段？A 接受现状并改 spec 措辞，B 另立需求接回预输入。冒烟 22／24 通过，2 例按约定保留失败（[证据](../../.agents/tasks/requirements-closeout/evidence/I08.md)） | [normal01_first_strike](../需求文档/normal01_first_strike.md) |
| 走跑与转身：生产镜头侧倾和取景 | Codex（待统筹指定） | 需用户：起步／停步各有一次骨盆单帧跳变，A 接受，B 另开动画修复？20° 档侧倾按骨盆算达标（19.8°）、按头部算超出（22.7°），按哪个算？60° 档、纯方向键换向、TurnBack 已通过；取景已选 A（[证据](../../.agents/tasks/requirements-closeout/evidence/I04.md)） | [walkrun_turnback_production_camera](../需求文档/walkrun_turnback_production_camera.md) |
| 普攻第三段音效 | FX 原会话（Codex，随玩家视听返修） | 返修受阻：已排除两份声音素材导串或旧缓存失配；原解包咨询已结束，尚无已证声音调用载体。两份素材待用户辨认具体多余声音，原选用条件和时点仍缺；当前无解包任务在途。未改 Notify 或用户手改资产，声音语义及听感未验收 | [normal03_audio](../需求文档/normal03_audio.md) |
| 特效与音效接线（普攻、技能、冲刺、转身） | FX 原会话（Codex） | 攻击 FX 实现及挂点入口修复已交付、集成通过。连段 Abort 画面已核原证据并推送：取消前弧光／残影可见，取消后下一自然 Draw 消失，7 个当前段系统 Abort 及最终清理通过；无 UE 重跑或生产修改。发布 spec 5.3 仍缺 TurnBack 烟雾；外观由用户后调，音效／Rush／LeftShift 待定、独立挂点联机／Cook 未验，整体需求不签完成。[验收记录](https://github.com/WuDuElysia/GGYGO/commit/ce879df) | [fx_audio_wiring](../需求文档/fx_audio_wiring.md) |
| 改键页面迁共享 UMG（蓝图分层 B06） | Kiro | 已完成：生产 Controller 使用 `WBP_KeySettings`，真实前台两轮 PIE 走通改键、冲突、恢复默认、存档读回、关页不卡键（[证据](../../.agents/tasks/requirements-closeout/evidence/I03.md)） | [blueprint_layering_followups](../需求文档/blueprint_layering_followups.md)、[审查明细](Blueprint_Layering_Audit.md) |
| 死亡自动替补迁共享蓝图（蓝图分层 B08） | Kiro | 已完成：C++ 只发布死亡事实，`BP_PlayerState` 请求替补；联机死亡自动换人、后台死亡不切换、无人存活不假成功三类断言通过（[集中 RHI 回执](../../Saved/Kiro/abilitysystem-redundancy-cleanup/Verify_R2/RHI_Integrated_R1/return.json)） | [blueprint_layering_followups](../需求文档/blueprint_layering_followups.md)、[审查明细](Blueprint_Layering_Audit.md) |
| 蓝图分层 Q02～Q05 资产图读回 | System 原会话（Codex） | 已完成并 push：四项保存图、配置和直接引用审查通过，未新增分层问题；特殊技能／过渡授予和移动 FX 配置边界已记，运行视听未验。[审查提交](https://github.com/WuDuElysia/GGYGO/commit/2d07708) | [blueprint_layering_followups](../需求文档/blueprint_layering_followups.md) |
| 角色受光与阴影（倒下帧条纹、换人拖影、正背对照） | Kiro | 已完成：条纹是 VSM 缓存残影，`BP_PC_Pyrios` Mesh `BoundsScale` 设为 11、对象阴影宽度除回倍率后修掉，联机客户端倒下帧无条纹；拖影是换人相机跳变的运动模糊。`BP_PC_Pyrios` 依赖地图里唯一带 `GGYGO.KeyLight` Tag 的平行光，原验证地图为 `L_Movement_Test`（[证据](../../.agents/tasks/requirements-closeout/evidence/I10.md)）；11-13 Kevin P3 的唯一主灯、投影和环境补光已另行读回及看图核收 | [refactor_and_squad_switch](../需求文档/refactor_and_squad_switch.md)「角色受光与阴影」 |
| Kevin Boss 完整组装 | BossAI 原会话（Codex） | UE 5.9 已在 P3 实拍四个地面火招、两条空连共九个窗口。首刀准时起火，刃尖点亮、贴刃流焰、轨迹和余烬随挥刀变化。[火刃精修实现](https://github.com/WuDuElysia/GGYGO/commit/28e6323)。已完成最终连续交战：完整 Dash_F、50% 切池、两条空连环境落地、生产普攻胜利及原死亡清理同场通过，玩家剩 30 血；死亡残影按 Mesh BoundsScale 根因修复，独立死亡场景默认缓存画面已清空。单机、P3 照明、禁互踩和最小联机专项保持通过；独立进程、完整网络／联机死亡、Cook／性能／设备试听及原版视听还原仍未验。[交付提交](https://github.com/WuDuElysia/GGYGO/commit/ec2d090)、[模块笔记](https://github.com/WuDuElysia/Lyra_Learn_note/commit/43427ab) | [kevin_boss_assembly](../需求文档/kevin_boss_assembly.md) |
| 最小联机：纠正重放与特效晚加入 | AbilitySystem 原会话（Codex） | 已完成并分仓 push：最终编译、17 项回归、六场景及活尾专项通过，统筹已核活窗、重获与活尾实拍；Movement／FX 评审无阻塞，自有 UE／UBT 已退出。Cook、性能、物理输入设备、完整网络矩阵和代理独立 RMS 导入未验。[交付提交](https://github.com/WuDuElysia/GGYGO/commit/32ab282) | [minimal_multiplayer](../需求文档/minimal_multiplayer.md) |
| 消息路由失效监听清理与 SyncMarker 工具归位 | System 原会话（Codex） | 已完成并分仓 push：编译、3 项相关自动化及 Python 绑定通过，Messages／Animation 差分评审无阻塞；Cook 和历史蓝图包重载未验。[实现提交](https://github.com/WuDuElysia/GGYGO/commit/6d4fb73) | [refactor_and_squad_switch](../需求文档/refactor_and_squad_switch.md)「消息路由与 SyncMarker 工具」 |
| PIE 退出输入映射清理 | Input 原会话（Codex） | 验收完成并分仓推送：两轮生产 PIE 中三份映射各移除一次，原输入对象仍匹配，最终全空；无生产修改，自有 UE 已退出。NullRHI 不代验视觉、设备、联机或 Cook。[验证记录提交](https://github.com/WuDuElysia/GGYGO/commit/1d168d8)、[Input 笔记](https://github.com/WuDuElysia/Lyra_Learn_note/commit/98896eb) | [refactor_and_squad_switch](../需求文档/refactor_and_squad_switch.md)「PIE 退出输入映射清理」 |
| CR-R7 剩余候选盘点 | AbilitySystem 原会话（Codex） | 已完成并分仓 push：修复同 Spec 嵌套 Try 借用输入重试来源，编译和六项回归通过，统筹／Input 消费侧评审无阻塞；优化与延期玩法保留。[实现提交](https://github.com/WuDuElysia/GGYGO_Source/commit/7acd129) | [refactor_and_squad_switch](../需求文档/refactor_and_squad_switch.md)、[修复清单](Module_Audit_Repair_Ledger.md) |
| 死亡结束后的 Pawn 处理改由蓝图决定 | Character 原会话（Codex） | 已完成并分仓 push：三份共享模板、四份既有蓝图接线；编译和 10 项回归通过，含 D3D12 联机死亡替补，Teams 接口评审无阻塞；独立进程、Cook 未验。[实现提交](https://github.com/WuDuElysia/GGYGO/commit/42d42aa) | [refactor_and_squad_switch](../需求文档/refactor_and_squad_switch.md)「死亡结束后的 Pawn 处理」 |
| 动画层去掉 ZZZ 兼容层 | Codex（待统筹指定） | 未开始，等走跑起停跳变的用户回答 | [zzz_anim_compat_layer_removal](../需求文档/zzz_anim_compat_layer_removal.md) |
| 各 spec 勾选状态回写 | AbilitySystem 原会话（Codex） | 已完成并 push：七份 spec 与需求状态表已按现有证据回写并核收，未覆盖、原失败和用户待定项保持；用户明确授权后两笔文档提交已推送 origin/main，无 UE／构建在途。[交付提交](https://github.com/WuDuElysia/GGYGO/commit/a87d2aa) | [refactor_and_squad_switch](../需求文档/refactor_and_squad_switch.md) |
| 激活生命周期：Editor 动画测试组补齐 | Animation 资产生产原会话（Codex） | 验收完成并推送：完整 `GGYGO.Editor.Animation` 9／9 通过，Requirement 9.2 与任务 8 缺口已补齐；无生产修改，自有 UE 正常退出。启动诊断、原失败及其它未覆盖边界保持。[验证记录提交](https://github.com/WuDuElysia/GGYGO/commit/2d0f642) | [refactor_and_squad_switch](../需求文档/refactor_and_squad_switch.md)、[规格](../../.kiro/specs/abilitysystem-activation-lifecycle/tasks.md) |
| HealthSet：死亡两端一致性与单机表现 | AbilitySystem 原会话（Codex） | 死亡专项通过、已分仓推送；双端数值／广播和单机、双端死亡前后段已核收。生产入口已核清：普攻命中声音已配，已授予的 GA_HitReact 无触发且为空图，破韧动作未接；统筹已询问 Pyrios 受击打断规则，待原答复，不重复问。Requirement 5.3 保持部分完成，无 UE／UBT 在途。[测试提交](https://github.com/WuDuElysia/GGYGO_Source/commit/7408f98)、[死亡验收](https://github.com/WuDuElysia/GGYGO/commit/07d0963)、[配置核查](https://github.com/WuDuElysia/GGYGO/commit/c684e0a) | [refactor_and_squad_switch](../需求文档/refactor_and_squad_switch.md)、[规格](../../.kiro/specs/abilitysystem-healthset-repnotify/tasks.md) |
| 输入请求：组占用排队与截止 | Input 原会话（Codex） | 验收完成并分仓推送：共享构建成功，四项机制＋两项 D3D12 生产输入链 PIE 全通过，原截止前一次重试、过期零激活及重按正控成立，自有 UE 已退出。PIE 使用临时占组夹具；预输入、设备／失焦及默认多能力玩法未签完成。[测试提交](https://github.com/WuDuElysia/GGYGO_Source/commit/a7a2534)、[验收记录](https://github.com/WuDuElysia/GGYGO/commit/29b260b)、[Input 笔记](https://github.com/WuDuElysia/Lyra_Learn_note/commit/4c8d33a) | [refactor_and_squad_switch](../需求文档/refactor_and_squad_switch.md)、[规格](../../.kiro/specs/abilitysystem-input-request/tasks.md) |
| Avatar 绑定：第三端观察换人 | AbilitySystem 原会话（Codex） | Requirement 7.4 缺口已补齐、已分仓推送：增量构建、同一 Editor 真实三端 D3D12 专项通过；客户端 0→1→0 后三端角色／可见性／ASC 绑定一致，服务器和另一客户端六图已核收，原 Slot／ASC 保持，自有 UE 已退出。范围为两个 Pyrios 实例；不同角色、独立进程和网络扰动未验，复活仍未实现。[测试提交](https://github.com/WuDuElysia/GGYGO_Source/commit/a3716a6)、[验收记录](https://github.com/WuDuElysia/GGYGO/commit/72b2c71) | [refactor_and_squad_switch](../需求文档/refactor_and_squad_switch.md)、[规格](../../.kiro/specs/combatants-avatar-binding/tasks.md) |
| 旧 ZZZ 动画 spec 残余任务 | Kiro | 已完成：用户 11-10 决定不管，三个旧 spec 关闭 | [zzz_legacy_anim_spec_closeout](../需求文档/zzz_legacy_anim_spec_closeout.md) |

## 占用表

开工前登记，做完删除。只登记会和别人冲突的东西：要改的文件／目录、要写的共享资产、正在进行的构建。

| 负责人 | 需求 | 占用内容 | 开始时间 |
| --- | --- | --- | --- |
