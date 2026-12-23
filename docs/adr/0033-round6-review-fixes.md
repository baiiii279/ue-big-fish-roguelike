# 0033 改版 6 试玩反馈：身体朝向、经验球平面拾取、塔血条与塔提示框

## 状态

已采用，2026-12-23。取代 ADR-0029/0032 的 30–45 秒塔血与塔受刃系数目标；沿用 ADR-0018/0024 的朝向规则与 ADR-0030 的 50 厘米单次入账。

## 背景

PR #142 评论：角色移动时视觉朝向与子弹相差 90°；塔提示字太小；经验球捡不起来、升不了级；塔要显示血条，塔血要降到约 10 秒打完（攻击力 5 约 10 下≈50 血）。

## 决策

- 朝向：模型视觉正面是本地 -Y（glTF 预览正面 +Z，#135 导入映射 glTF +Z→UE -Y），actor 前向是 +X。不改 `GetWeaponFacingDirection` 或子弹，只在 `BP_PlayerCharacter.UpdateRunAnim/UpdateIdleAnim` 的 3 条 BodyMesh `SetWorldRotation` 路径上叠加常量 +90° Yaw。导弹仍朝 AimDirection（未设瞄准时保持 CurrentYawRot），镰刀朝 WASD 水平速度、停步保持，方向键不改镰刀。
- 朝向门禁：`round2_gate.body_facing_check` 检查两条动画图的 BodyMesh 世界旋转链都含 Yaw=90 的 MakeRotator，并检查导入映射仍为 +Z→-Y；`round2_check --phases bodyfacing` 用 BodyMesh 实际 RelativeRotation + actor yaw 算出视觉正面（本地 -Y 经世界旋转），导弹局与子弹 actor yaw 比；镰刀局用 CharacterMovement 速度推玩家并与速度比，另核方向键瞄准不改镰刀朝向、停步保持。修复前实测：瞄 +Y 时子弹 yaw=90、身体视觉正面 yaw=0（差 90°）；修复后 0.1°。
- 经验球：根因是敌人 actor 在 z=0、玩家在 z=100，`BP_EnemyBase:TakeHit` 按敌人 actor location 生成经验球也在 z=0；`BP_XPGem` 的三维 `GetDistanceTo` 最小 100cm > 50cm，永远不入账。旧 PIE 把球传送到玩家 z=100 再测，掩盖了问题。`BP_XPGem.EventGraph` 改用 `GetHorizontalDistanceTo`；`GemMesh` 相对 z 从 -10 调到 18（球半径 18cm 正好落地）。50 厘米半径、单次入账、动画、门控不变。门禁：`xp_orb_check` 禁 `GetDistanceTo`、要 `GetHorizontalDistanceTo` 与球心不低于半径；`round2_check --phases xpnatural` 自然刷怪→镰刀击杀→球落 z=0→CharacterMovement 走向球→XP 0→1→bLevelUpOpen（BaseXPToLevel=1 借用）。
- 塔血与塔受刃系数：TowerMaxHealth1..8 = 50、70、100、170、240、400、640、920；TowerBladeDamageScale1..8 = 0.057、0.041、0.033、0.030、0.025、0.020、0.020、0.020。判定口径改为满命中击杀时间（导弹 = fight_s × aim_uptime_boss 0.9 × tower_focus_share 0.6；镰刀 = fight_s）≤10 秒（`balance_model.MAX_TOWER_FULL_HIT_SECONDS`）；首塔 50 血，攻击力 5 时 10 发。seed112 满命中：导弹 9.72/9.72/8.51/9.59/8.10/8.91/9.32/8.64 秒，镰刀 9.0/9.25/9.0/9.0/9.0/9.25/9.0/9.25 秒。4/8、3/8 结果与 20/100 种子胜率不变（4/8 133.5s、余量 46.5s；3/8 超时；20 种子 4/8 20/20、3/8 0/20；100 种子 4/8 97/100）。
- 塔血条：`ABigFishTargetTower` 增加 `TowerHealthBar` UWidgetComponent（Screen，260×52，+170cm，WidgetClass 由 `BP_TargetTower.TowerHealthBarClass` 指向 WBP_TowerHPBar）。WBP_TowerHPBar 由 WBP_EnemyHPBar 复制，Overlay 内 BarHP + TxtHP；C++ 在 InitializeTower 与 TakeHit 后 RefreshTowerHealthBar：BarHP.SetPercent(Health/MaxHealth)，TxtHP = `%d/%d`。门禁：`round2_gate.tower_healthbar_check` 与 `round2_check --phases towerbar`（50/50 掉血后 percent 与 text 同步、字号可读）。
- 塔提示：WBP_HUD 的 TxtTowerToast 套进新 Border `TowerToastBox`（RoundedBox、金描边 1.5、深底 alpha 0.9、内边距 26/10、顶部居中 top=24、z=10、HitTestInvisible、自动尺寸），字号 24→34、粗体淡金色；文字与方框对比度 >4.5。5 秒、x/8、暂停/选卡冻结沿用 ApplyHUDView/TowerToastSeconds。`UBigFishRunLibrary::CaptureHudToastLayout` 每帧写 `HudToastLayoutReport`（Viewport/TowerToastBox/TxtTowerToast 的 allotted/desired 几何、可见性、文本）。`round2_check --phases toastui` 用真实 UMG 几何断言方框居中、不越界、文字不溢出、字号与 x/8，并核 5 秒消失与暂停冻结；`r6_137_ui_check` 同步改查方框样式、字号≥30、对比度。
- `formal_defaults`、`balance_r5.json`、`balance_r5_report.md`、`BP_GameConfig` CDO 同步；无新增 BP_GameConfig 成员（179 项），`spawn_pacing_check` 非节奏字段指纹更新。

## 后果

- 不再要求塔战 30–45 秒；`test_balance_model` 改为满命中 ≤10 秒，并仍断言 4/8 与 3/8 的胜负分布不变。
- 新增资产 WBP_TowerHPBar；WBP_HUD、BP_GameConfig、BP_TargetTower、BP_XPGem、BP_PlayerCharacter 字节变化入资产基线。
- 隐藏 InViewport 无 Preview 窗口，带 Slate HUD 的截图仍缺；UMG 几何走 C++ Capture 报告。视觉观感仍待用户实机确认。
