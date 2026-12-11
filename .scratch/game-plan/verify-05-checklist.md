# 任务 05 验收清单

对象：把已定数值收进 BP_GameConfig，两个 GameMode 各持引用，GI 不持、不算价。

判定分两档。静态项现在就能判，看不懂的标「待 MCP」。所有实测项都要先满足门禁条件：编辑器已开本工程、控制台已执行 `ModelContextProtocol.StartServer 8000`、`IsPIERunning=False`。

每一项通过后在 [ ] 打 x，并在「实测/证据」写一句看到什么。测完必须把临时值恢复正式默认，再跑一次 `python Tools/playcheck.py`。

## 1 配置引用

- [ ] 1.1 BP_GameConfig 存在且 CDO 含 14 个正式字段
  - 方法：MCP 读 `/Game/Game/Data/BP_GameConfig.Default__BP_GameConfig_C`
  - 通过：OpeningProjectileDamage 20、OpeningProjectileSpeed 1800、EnemyMaxHealth 100、EnemyMoveSpeed 200、WaveInterval 60、WaveCount 8、InitialEnemyCount 10、EnemyCountPerWave 5、EnemyContactDamage 5、EnemyContactInterval 0.5、EnemyContactRadius 160、PlayerMaxHealth 100、BaseXPToLevel 5、EnemyXP 1
  - 实测/证据：
- [ ] 1.2 BP_GameMode 持有 GameConfig 引用
  - 三层判据，逐层看，别跳
    - a 有变量：BP_GameMode 的变量表里存在类型为 BP_GameConfig 的属性，不是局部变量
    - b 指同一份：该变量默认值是对象引用，指向 `/Game/Game/Data/BP_GameConfig`。指向这个路径就是对的
    - c 不是副本：没有把 14 个字段复制成 GameMode 自己的变量，也没有第二个配置资产
  - 为什么 b 这样判：「各持一份引用」指两个 GameMode 类各有一条指向同一资产的属性，不是各自内嵌一份数值。全工程只有一个配置资产，两个类引用同一路径是正确形态；出现两个配置资产或字段副本才是错
  - 已得：BP_GameMode.uasset 里 `/Game/Game/Data/BP_GameConfig` 出现 1 次，`BP_GameConfig_C` 类引用 1 次
  - 实测/证据：
- [ ] 1.3 BP_MenuGameMode 持有 GameConfig 引用
  - 判据同 1.2 的 a、b、c
  - 已得：BP_MenuGameMode.uasset 里 `/Game/Game/Data/BP_GameConfig` 1 次，`BP_GameConfig_C` 1 次
  - 实测/证据：
- [ ] 1.4 没有第二份配置资产
  - 已得：全工程文件名含 GameConfig 的资产只有 `Content/Game/Data/BP_GameConfig.uasset` 一个，37,757 字节，2026-12-08 15:39
  - 实测/证据：
- [ ] 1.5 GI_GameInstance 不持配置
  - 方法：读 GI 变量表与 CDO
  - 通过：没有 BP_GameConfig 类型变量，也没有数值字段副本
  - 已得：GI_GameInstance.uasset 里 `/Game/Game/Data/BP_GameConfig` 与 `BP_GameConfig_C` 均 0 命中
  - 实测/证据：
- [ ] 1.6 执行节不写死数值
  - 方法：BP_GameMode、BP_WaveSpawner、BP_Projectile、BP_DummyEnemy、BP_PlayerCharacter 内搜数值字面量 20、1800、100、200
  - 通过：上述数值只出现在配置读取之后，没有直接接在伤害/速度引脚上
  - 实测/证据：
- [ ] 1.7 静态旁证：其它蓝图确实按引用读配置
  - 已得：BP_WaveSpawner、BP_DummyEnemy、BP_PlayerCharacter、BP_OpeningProjectile 的资产名表里都有配置字段名，符合「取引用」而非各写一份
  - 实测/证据：

## 2 EnemyCap 不生效

- [ ] 2.1 配置里没有 EnemyCap 字段
  - 已得：全工程 uasset 名表扫 `EnemyCap`，命中 0 个文件
  - 实测/证据：
- [ ] 2.2 刷怪逻辑没有人口上限拦截
  - 方法：MCP 读 BP_WaveSpawner 事件图，找 SpawnActor 前后有无计数比较或 Gate
  - 通过：只有波次计数，没有活跃敌人数量比较
  - 实测/证据：
- [ ] 2.3 实测不被 30 截断
  - 方法：控制台或短局把 InitialEnemyCount 临时改成 40（`EnemyCountPerWave` 不动），开一局
  - 通过：场上敌人明显超过 30 个且不消失、不停止生成
  - 实测/证据：
  - 收尾：改回 10

## 3 RunDuration 不作为结束条件

- [ ] 3.1 配置里没有 RunDuration 字段
  - 已得：BP_GameConfig 名表无 RunDuration
  - 实测/证据：
- [ ] 3.2 BP_GameMode 里出现的 RunDuration 不参与判定
  - 已得：`RunDuration` 只在 BP_GameMode.uasset 名表出现一次，用途待查
  - 方法：MCP 读 BP_GameMode 变量与胜负判定节点
  - 通过：要么没有该变量，要么只残留未接线的变量，判定分支里没有 Elapsed >= RunDuration
  - 实测/证据：
- [ ] 3.3 实测到点不结算
  - 方法：临时把 RunDuration 设 20 秒（若变量存在），站着不动跑到 25 秒
  - 通过：25 秒时仍在打，没弹结算
  - 实测/证据：
  - 收尾：恢复 480 或删除

## 4 正式值 20/1800 与 100/200 生效

- [ ] 4.1 导弹伤害 20
  - 方法：CDO 读 20；实测打木桩敌人看掉血 1/5
  - 实测/证据：
- [ ] 4.2 导弹速度 1800
  - 方法：CDO 读 1800；实测清场后向默认前方射出，飞完约 1 秒内
  - 实测/证据：
- [ ] 4.3 敌人生命 100、移动 200
  - 方法：CDO 读 100/200；实测 5 发打死、移动速度慢于角色
  - 实测/证据：
- [ ] 4.4 改值可见（05 的核心证据）
  - 方法：把 OpeningProjectileDamage 临时改 999，开新局
  - 通过：一发打死木桩敌人。恢复 20 后再开一局，恢复 5 发
  - 实测/证据：
- [ ] 4.5 改值可见（刷怪侧）
  - 方法：WaveInterval 临时改 15，开新局
  - 通过：第二波约 15 秒出现。恢复 60 后第二波回到约 60 秒
  - 实测/证据：
- [ ] 4.6 正式默认已恢复
  - 判据分两段，见第 6 组
    - 实验期间（编辑器开着）：读回 20/60、不 dirty、A/B 有差异
    - 收工后（编辑器关闭）：restore 或 git checkout，verify exit 0，磁盘回到 0D85EEAF…240F2
  - 只做完第一段，只能写「运行时值已恢复，字节未验」
  - 为什么不只靠 playcheck：check_cleanup 的 KEY_CHECKS 读 `设计/GameConfig数值.json`，不读蓝图 CDO，且不含 OpeningProjectileDamage 与 WaveInterval。改完这两个字段 playcheck 照样绿，量不到
  - 为什么不只靠 hash 或 CDO 读数：MCP 改 CDO 后编辑器保存重编，改回原值也回不到原字节；CDO 读数由被验证对象自述，可伪造。两者都只当旁证
  - 实测/证据：

## 门禁

- [ ] 5.1 `python Tools/verify_gate.py` exit=0
  - 条件：MCP 已起、无人试玩
  - 实测/证据：
- [ ] 5.2 脚本绿不等于验收，手感与画面仍要人看

## 6 资产基线与还原

判据分两段，各在能生效的时候生效。两段都完成才算「全程恢复正式默认」。

**第一段·实验期间（编辑器开着，每轮都验）**

- `get_properties` 读回 `OpeningProjectileDamage=20`、`WaveInterval=60`，值取自 `Tools/formal_defaults.py`
- 资产 `is_dirty=False`
- 行为 A/B 有差异，方向合理

编辑器持有 uasset 时，`restore` 报 `WinError 32`，`git checkout` 报 `unable to unlink old`，文件级还原物理上做不到。所以实验期间只判上面三条，不判字节。只做了这一段，措辞只能是「运行时值已恢复，字节未验」。

**第二段·收工后（编辑器关闭，只做一次）**

- `restore` 或 `git checkout --` 后 `verify` exit 0
- 磁盘 sha256 回到 `0D85EEAF…240F2`，37757 字节
- `git status` 干净

可信度要说清：失败路径全部为红；成功路径第一段已在 4.4/4.5 实跑过，第二段在 2026-12-11 编辑器关闭后跑过一次。

- [ ] 6.1 备份：`python Tools/check_asset_hash.py backup` exit=0
  - 通过：打印 `RESULT BACKUP ok files=1`，`Tools/out/backup/BP_GameConfig.uasset` 存在，`backup_sha256` 与基线 sha256 相同
  - 已得：37757 字节，sha256 0D85EEAF…240F2
  - 实测/证据：
- [ ] 6.2 第一段·实验：改值后读回 20/60、不 dirty、A/B 有差异
  - 已得 4.4：两组 `totalSpawned` 都是 10，排除「这波没刷怪」。A44（伤害 20、间隔 60、剩余 56.9 s）反推已过 3.1 秒，此时场上 10 个全活；B44（伤害 999、间隔 60、剩余 52.8 s）反推已过 7.2 秒，此时 0 个活。
  - 4.4 缺口：两组时长不等，A 组只覆盖前 3.1 秒，B 组覆盖 7.2 秒。等时长对照未做，A44 需补测到 7.2 秒记一次剩余存活数。现有读数的差异方向成立，但因果强度不足以单独支撑「值接到伤害链」，补测后才算闭合。
  - 已得 4.5：间隔 60 → timeUntilNextWave 56.9 s；间隔 15 → 11.8 s，差 45.1 s 与 60−15 吻合
  - 已得：两次实验后 `get_props` 都读回 20/60，`is_dirty=False`
  - 实测/证据：
- [ ] 6.3 第二段·收工：编辑器关闭后 `restore` exit=0，`verify` exit=0，磁盘 0D85EEAF…240F2，`git status` 干净
  - 已得：2026-12-11 编辑器关闭后执行，restore 与 verify 均 exit 0，磁盘 sha256 回 0D85EEAF…，`git status` 只剩 Review 的两个钩子文件改动
  - 实测/证据：
- [ ] 6.4 第二段·verify exit 0：`python Tools/check_asset_hash.py verify` exit=0
  - 通过：`RESULT PASS checked=1`，manifest 与基线一致
  - 已得：2026-12-11 编辑器关闭后跑过一次，`RESULT PASS checked=1 manifest=15B35990…`，exit 0
  - 实测/证据：
- [ ] 6.5 CDO 旁证（不判）：baseline 的 `cdo_fields` 写入 MCP 读回的 14 项，值从 `Tools/formal_defaults.py` 取，不手写
  - 现状：`cdo_fields` 为空，verify 打 `NOTE cdo_fields empty, byte evidence only`
  - 说明：写进去只作记录，不参与 exit code；填错也不改变判定
  - 实测/证据：
- [ ] 6.6 失败路径七种，全部非 0 退出且打印具体哪条对不上
  - 资产改 1 字节：exit 1，打印 got/want
  - 手改基线 size 或 sha：exit 2，`FAIL baseline tampered`
  - 伪造 `cdo_fields` 或 `backup_path`：exit 2，摘要覆盖后能抓到
  - 基线写成坏 JSON：exit 2，`FAIL baseline unreadable`，无 traceback
  - 基线文件缺失：exit 2
  - 备份被改 1 字节后 restore：exit 2，`FAIL backup file altered`，拒绝拷回
  - 备份缺失后 restore、指定不在基线的资产：exit 2 / exit 1
  - 覆盖面缩减：基线条目未参与本次检查，exit 1，`in baseline but not checked this run`
  - 已得：以上全部实跑过
  - 实测/证据：
- [ ] 6.7 record 不许静默改基线
  - 不带 `--force`：`REFUSE baseline already exists` + 打印旧 sha256 与 size，exit 2
  - 带 `--force` 且基线不自洽：先打 `FAIL baseline tampered` 再覆盖，留痕
  - 已得：两种都实跑过
  - 实测/证据：
- [ ] 6.8 restore 只认 `Tools/out/backup/` 内的备份
  - 机制：`backup_path` 解析后父目录必须等于 `Tools/out/backup`，否则 exit 2
  - 已得：指向外部目录时 exit 2
  - 实测/证据：
- [ ] 6.9 mtime 只记录不判定
  - 已得：只改文件时间戳，verify 仍 exit 0
  - 实测/证据：

## 未定项，本清单不碰

- 失败条件是否单列（生命归零接结算已可跑，正式失败条件仍待确认）
- GLM 出场时机、第 8 波是否刷 45 个小怪、精英 Grok 出场时机
- 局外购买价格字段、先机效果
