# GGYGO 协作规则

中文交流、文档、注释和 commit。代码标识符及 UE 术语保持原文。先确认目标工程与交付结果。按风险选择最有效的方法，可逆的技术选择直接做，证据推翻方案时及时换路。

## 常驻红线

- 权威状态唯一。BossAI 选招请求 GAS，GA 管能力生命周期，CMC 执行胶囊位移，Animation 管姿态及窗口，Combat 查询并去重命中，GA／GE／Execution／AttributeSet 结算伤害。不读写其它模块内部状态，不新增循环依赖或第二套帧调度。
- C++ 只做底层通用机制、接口、权限、校验和资源生命周期。顶层流程、表现层和具体 Boss／角色／招式逻辑用蓝图及可视化资产实现。
- 只改当前需求和必要依赖，修根因。必需配置或资产无效时明确拒绝并诊断。
- 一个需求一位负责人，自管占用，独立实现、验收和交付。统筹只管看板、排期和冲突。项目会话间必要协调已获持续授权。只向[当前统筹](AAADocs/Coordination/Module_Conversation_Routing.md)报告交付或需要其处理的阻塞，正常进展不转发。
- 沿用用户已定的范围和行为。涉及实质歧义、未定玩法／输入／镜头、重大兼容取舍、引擎修改或可能丢失工作时，带具体场景请用户决定。
- 不覆盖用户未保存工作，不 SaveAll。父工程、Source/GGYGO 子仓、Obsidian 分别提交，只暂存本需求改动。

## 按场景读取

| 场景 | 入口 |
| --- | --- |
| 开发、续接、协调 | [TaskWorkflow](AAADocs/Rules/TaskWorkflow.md) 和本工程[看板](AAADocs/Coordination/Board.md)的本需求行及相关占用 |
| 改架构或模块边界 | [ArchitecturePrinciples](AAADocs/Rules/ArchitecturePrinciples.md) |
| 写代码或审代码 | [CodeConventions](AAADocs/Rules/CodeConventions.md) |
| 验证或提交 | [VerificationDelivery](AAADocs/Rules/VerificationDelivery.md) |
| 文档、Obsidian 或上下文管理 | [Documentation](AAADocs/Rules/Documentation.md) |
