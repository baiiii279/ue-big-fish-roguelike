# #142 评论反馈修复记录（2026-12-23）

分支 `r6/142-feedback`，基线 `07bcbda`。修复前后日志在 `logs/`，实现决策见 ADR-0033。

## 根因与修复

- 朝向：模型视觉正面是本地 -Y（glTF 预览正面 +Z 经 #135 映射到 UE -Y），actor 前向是 +X。原来 BodyMesh 世界旋转 = CurrentYawRot × Lean，视觉正面比子弹偏 90°。修复：在 3 条 BodyMesh `SetWorldRotation` 链上把常量 Yaw +90° 夹在 CurrentYawRot 与 Lean 之间：`Rz90 × (Rzψ × Lean)`。子弹方向、`GetWeaponFacingDirection`、WASD/方向键规则不动。
- 经验球：敌人 actor z=0、玩家 z=100，经验球按敌人位置生成也在 z=0，三维 `GetDistanceTo` 最小 100cm > 50cm，永远不入账。修复：`BP_XPGem.EventGraph` 用 `GetHorizontalDistanceTo`；`GemMesh` 相对 z -10→18（球半径 18 落地）。
- 塔血量与受刃系数：50/70/100/170/240/400/640/920 与 0.057/0.041/0.033/0.030/0.025/0.020/0.020/0.020；满命中口径 ≤10 秒，首塔 50 血 = 攻击力 5 时 10 发。
- 塔血条：`ABigFishTargetTower.TowerHealthBar` UWidgetComponent（260×52，+170，Screen），`WBP_TowerHPBar` 的 BarHP + TxtHP；InitializeTower/TakeHit 后刷新 percent 与 `%d/%d`。
- 塔提示：`TxtTowerToast` 移入新 `TowerToastBox` Border（圆角金边深底、padding 26/10、顶部居中 top=24、z=10、HitTestInvisible、自动尺寸）；字号 24→34，粗体淡金；5 秒/x/8/暂停冻结沿用。

## 关键前后证据

- 朝向（PIE 瞄 +Y）：修复前子弹 yaw=90°、身体视觉正面=0°（差 90°）；最终 `round2_check --phases bodyfacing` 导弹 8 样本最大差 0.00°；镰刀持续速度 -Y 时身体视觉正面=270.46°、差 0.46°，与瞄准 +Y 夹角 179.5°。日志 `logs/r6_142_facediag.log`、`logs/r6_142_bodyfacing_final.log`。
- 经验球（PIE 自然刷怪→镰刀击杀→CharacterMovement 走近）：修复前 dz=100、水平 201.4、走过后 XP 仍 0；修复后 dz=100、球在 z=0、水平 205.7→49.9、XP 0→1、bLevelUpOpen=True（BaseXPToLevel=1 PropsLease）。日志 `logs/r6_142_xpdiag.log`、`logs/r6_142_xpdiag_after.log`、`logs/r6_142_final_clean.log`。
- 塔：首塔默认 50/50；玩家子弹打一发后 Health=45/50，BarHP.percent=0.900、TxtHP="45/50"；数字字号 20。模型 seed112 满命中：导弹 9.72/9.72/8.51/9.59/8.10/8.91/9.32/8.64 秒，镰刀 9.0/9.25/9.0/9.0/9.0/9.25/9.0/9.25 秒；4/8 133.5s、余量 46.5s、3/8 超时、20 种子 4/8 20/20、3/8 0/20、100 种子 4/8 97/100。
- 提示框：`round2_check --phases toastui` 用 C++ `HudToastLayoutReport` 读真实 UMG 几何（Viewport/RootCanvas/TowerToastBox/TxtTowerToast 的 allotted/desired）：设计宽 440.66、高 72.78，文字渲染不溢出，方框居中顶部，文字 `目标塔出现（1/8）`，5 秒消失，4 行 problems=0。

## 门禁

- `round2_gate.py`：`ROUND2_STATIC PASS problems=0`；新增 `BODY_FACING graphs=2 model_front=-Y offset_yaw=90 问题=0`、`TOWER_HEALTHBAR bar=1 txt=1 widget=1 问题=0`；`R6_137_UI ... 问题=0`。`logs/r6_142_round2_gate.log`。
- `round2_check --phases bodyfacing,xpnatural,towerbar,toastui --tag r6_142_final_clean`：**34/34 PASS**，`logs/r6_142_final_clean.log` 与 `round2_check_r6_142_final_clean_*.txt`。
- 单测：`test_balance_model` 121/0、`test_tower_loop` 243/0、`test_eight_towers` 100/0、`test_editor_121_script` 87/0、`test_ui137_check` failures=0（新增 toast 几何样例与负例）。
- `python Tools/playcheck.py` → PASS（27 步）；`logs/playcheck.log`。
- `round2_check --phases aim,xp,tower,ui137 --tag r6_142_existing`：87 项中 85 PASS，仅 ui137 两条旧断言受隐藏小窗口 DPI（1284×594，DPI≈0.549）与 Boss 切帧竞态影响；修测试后 `--phases ui137` 18/18 PASS（`logs/r6_142_ui137_final.log`），aim/xp/tower 在该次合并跑中已全过。修法：`ui137_check.layout_problems` 归一 allotted 几何但保留 desired 的设计单位；Boss 越界后等 0.25s 再采样视图。
- 资产字节基线：`record --force` → `backup` → `verify` → `RESULT PASS checked=40 manifest=3E246DB8673C75190D872BC409DEA8EECBBE0CDAB791BAA0F5080D00F7BEB6E1`；WBP_TowerHPBar 已入 `check_asset_hash.ASSETS` 与 `Tools/out/backup`。
- `verify_gate.py --skip-pie --skip-sim --tag r6_142_final_static2` → **PASS**（`logs/verify_gate_static2.log`；曾因 PIE PropsLease 留内存 dirty 报 1 条“BP_GameConfig 未保存”，重启干净编辑器后同一命令 PASS；磁盘资产基线 verify 一直 PASS）。

## 未验

- 隐藏 InViewport 没有 Preview 窗口，带 Slate HUD 的实机截图缺失；UMG 文字/方框几何由 C++ 报告与静态属性核对，观感与手感仍待用户实机确认。
- 镰刀 PIE 夹具在 PIE 实例上关掉 CharacterMovement 制动以保持 -Y 速度（不改资产/CDO）；真实 WASD 手感与停下保持仍按 ADR-0024 的静态/输入规则及旧检查。
- 经验球自然拾取 PIE 用 BaseXPToLevel=1（PropsLease 借用并还原）以便一颗球就触发升级面板；默认 5 级曲线的整套自然升级仍待默认配置长跑。
