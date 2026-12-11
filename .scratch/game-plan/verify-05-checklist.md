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
  - 4.4 判据（2026-12-11 改判）：按同一时刻存活数差分判定，不再用「等时长」。`Tools/out/ab44-20261211-172125.txt` 两组各 20 个采样点，间隔约 0.38 秒、相互偏移 ≤0.06 秒，双方都在跑且 alive 不同的对照点共 11 个：最早 t≈0.41 是 A(damage=20) 10 / B(damage=999) 9，最后可比点 t≈4.23 是 A 9 / B 1。两组 `TotalSpawned` 全程 10，只改伤害，B 组当场开始掉人、A 组不动。
  - 4.4 收尾状态：A 组玩家 t=4.61 阵亡（ended=True），B 组全程存活、t=4.66 场上归零。更正一处：A 组 alive 从 10 掉到 9 发生在 t=2.31、当时仍在运行，不是结算后的静态存量。两组 `Kills` 全程 0，击杀计数未接死亡事件，属 06 的缺陷。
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

## 未验证项

只记「代码看着对、但没跑过」的条目。写在这里的东西不进验收结论，也不能被引用成「已验证」。

- `arena_problems` 的符号链接分支
  - 是什么：地图被换成符号链接时判 FAIL 的那支，`Tools/check_cleanup.py` 里排在 `is_file()` 之前。
  - 为什么验不了：本机 `New-Item -ItemType SymbolicLink` 报 `WinError 1314 客户端没有所需的特权`，`mklink` 要管理员。只有代码读数，`Tools/test_arena_check.py` 对应用例打 SKIP，SKIP 不算通过。
  - 影响面：只覆盖「用链接替换地图」这一条路。清空、截断、garbage、LFS 指针、实例名都已实测拦得住。
  - 需要什么：开发者模式或管理员权限下建一次链接，跑 `test_arena_check`，看那条 SKIP 变 ok。

- 硬链接不被识别
  - 是什么：`Path.is_symlink()` 对硬链接返回 False，硬链接会被当普通文件读。
  - 为什么验不了：建硬链接要先能替换目标文件，且跨卷建不了（仓库在 D:、TEMP 在 C:），本机范围内造不出「地图是硬链接、内容干净」的现场。
  - 影响面：能做硬链接的人本来就有写权限、可直接覆盖文件，不构成额外的越权路径。结论是不加判据，留档即可。
  - 需要什么：无，按约定不验。

- `Content/Game/Waves/BP_WaveSpawner.uasset` 字节未验
  - 是什么：磁盘字节与 HEAD 不一致。HEAD 的 LFS oid `d8c30329…`、247649 字节；现盘 `289F1210…`、254355 字节（2026-12-11 17:31:40 落盘，门禁 short 跑写入临时值再还原留下的）。再往前一轮是 `F23654E8…`、247649 字节——同一份资产在两次门禁之间既换过字节也换过尺寸。
  - 为什么验不了：`UnrealEditor` pid 36604 从 14:47 一直持有该资产，`git checkout` 报 `unable to unlink`。编辑器开着时只能判运行时值。
  - 影响面：运行时值已读回正式默认 `WaveInterval=60`、`WaveCount=8`、`InitialEnemyCount=10`、`EnemyCountPerWave=5`，`EnemyClass` 仍是 `BP_Enemy_Boss_C`。不影响当前玩法，但资产字节不可信，不能当基线。
  - 需要什么：关掉编辑器后 `git checkout -- Content/Game/Waves/BP_WaveSpawner.uasset` 回到 `d8c30329…`，再起编辑器跑一次 `verify_gate`，确认四项值与三项 PASS。

- `EnemyClass` 读不到的失败分支（已移出本节）
  - 2026-12-11 已由内存注入验过：读不到类 → `FAIL 敌人：BP_WaveSpawner 的 EnemyClass 读不到，无法按类计数`，exit 1。
  - 口径：验的是分支行为，不是资产层。注入只改进程内那条查询的返回值，没有让资产真的缺字段，也没有存盘。

- 门禁自身可能改动资产（原因待定位）
  - 是什么：`Content/Game/Waves/BP_WaveSpawner.uasset` 在 17:18 → 17:31 两轮门禁之间既换了字节又涨了尺寸：`F23654E8…`/247649 → `289F1210…`/254355，多出 6706 字节。此前 `L_Arena.umap` 也被每轮重存过一次，那次的元凶是 `load_level`，已修。
  - 为什么验不了：具体哪一次 `save_assets` 或编译后存盘触发的还没定位到；`UnrealEditor` pid 36604 持有资产，关不掉编辑器就做不了干净的前后对照。
  - 影响面：门禁的职责是判断，不是写入。定位前这份资产的字节不能当基线，也不能拿它的哈希判断门禁是否正常。
  - 需要什么：等 `verify_gate` 的资产零漂移检查落地，用它的前后差集把触发的那一轮钉出来，再关编辑器做一次对照。

- `BP_GameConfig.uasset` 字节不可信（在漂移白名单里，但豁免不等于可信）
  - 是什么：同一份资产在两次保存之间尺寸会跳，已见两个值——45126 字节 / `3C34A691…`、45162 字节 / `68056C22…`。
  - 为什么验不了：它是短局唯一允许写入的资产，被 `verify_gate` 的漂移白名单豁免，门禁不会报它；编辑器又持有资产，做不了关编辑器前后的一次干净对照。
  - 影响面：白名单豁免的是「漂移检查」，不是「字节可信」，这份资产的哈希与尺寸同样不能当基线。连带后果：`Tools/out/asset-baseline.json` 里记的还是 37757 字节 / `0D85EEAF…`，那是加 8 个升级变量之前的字节，2026-12-11 实跑 `python Tools/check_asset_hash.py verify` 已经 exit=1（`got 3C34A691… want 0D85EEAF…`）。
  - 需要什么：关编辑器后重录一次基线，并把「资产有意改动后由谁重录基线」写进流程；否则这道门禁会长期红着，红灯变成噪音。

## 已知语义陷阱

记在这儿的节点，形状核对（数量、方向、组别）看不出错，只有引脚上的值或行为验证能判。

- `InRange_IntInt`（蓝图「In Range (Integer)」）：`Max` 引脚默认 **10**，不显式写 `2147483647` 时「金币 999、价格 15」会被判成不在范围内，节点数、方向、组别全对，只有结果错。`InclusiveMin=false` 表达的是 `>` 不是 `>=`（金币恰好等于价格时买不了）；`InclusiveMax=false` 表达的是 `<` 不是 `<=`。用这个节点必须五个入脚全部显式赋值。
- `CompareInt`（`Math|Integer|CompareInt`）：带 `Exec` 输入、无执行输出，是 impure 宏，不接到执行链上就不求值，三个输出恒为 false——与「判定正确且结果为 false」表现完全相同。

## 已知偏离与守卫

偏离是「规格这么写、工具做不到、经批准换做法」，每条必须绑一个机器能查的守卫，否则将来会悄悄失控。

- `BP_MenuGameMode` 里 `Get Class Defaults` 的 `Class` 脚填**类引用字面量** `/Game/Game/Data/BP_GameConfig.BP_GameConfig_C`，不读 `GameConfigClass` 变量。
  - 原因：`GameConfigClass` 是类引用（`TSubclassOf`），这个工具建不出它的 getter；`|GetGameConfigClass`、`变量|默认|获取GameConfigClass`、`变量|默认|获取Game Config Class`、`|GetGame Config Class` 四种拼法全部 `does not exist`，而 `find_node_types` 四个过滤词（`UIFlow`/`ShowCat`/`ConfigClass`/`GameConfig`）全返回 0，说明蓝图变量 getter 不进类型目录。
  - 守卫：用 MCP 读 `BP_MenuGameMode` 的 `GameConfigClass` CDO 值，断言它等于引脚上那个字面量；不等即红。将来换配置类必须两处同时改。
  - 关键性质未变：五个价格仍来自 `BP_GameConfig` 的类默认，不是常量，也不是 `LoadSave` 里那三个字面量。

## C++ 路线（ADR-0011）落地状态

B 段改走 `UBigFishMenuLibrary::BuildMenuFromConfig`，绕过类引用 getter、`Get Class Defaults` 的 `Class` 脚、跨类 Target 三条工具限制。以下是 2026-12-11 21:0x 的实测状态。

**已落地**

- `Source/` 七个文件齐全：两个 Target.cs、Build.cs、模块 h/cpp、`BigFishMenuLibrary.h/.cpp`
- `.uproject` 已加 `Modules` 段（`BigFishRoguelike`、Runtime、Default、Engine+CoreUObject），工程文件已改名为 `BigFishRoguelike.uproject`（旧名文件已删除，无 .bak 回退点；回退靠 git）
- 字段名逐条核对过，不是照抄文档：

```
GI_GameInstance.uasset    PriceHealth 1  PriceSharp 1  PriceStep 1
                          PriceHeadStart 1  MaxUpgradeLevel 1  BuildMenuView 6
BP_GameConfig.uasset      UpgradePrice 4（四个 UpgradePrice_* 字段）  MaxUpgradeLevel 1
BP_MenuGameMode.uasset    GameConfigClass 1
```

五个参数名与 C++ 里 `MenuEntries` 的五项一一对应，五个来源字段名也对应。

**编译受阻**

```
Build.bat BigFishRoguelikeEditor Win64 Development -project="D:\项目管理\大三上期末课设\ue课设-新\BigFishRoguelike.uproject"
→ No valid Visual C++ toolchain was found (minimum version 14.38.33130, preferred version 14.50.35717)
→ Visual Studio x64 must be installed in order to build this target.
→ Result: Failed (OtherCompilationError)，43 秒
```

**根因不是版本低，是 VS 安装元数据被清空**

```
C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Tools\MSVC\14.44.35207\bin\Hostx64\x64\cl.exe   存在
VC\Auxiliary\Build\vcvars64.bat、MSBuild\Current\Bin\MSBuild.exe、Common7\Tools\VsDevCmd.bat                全部存在
lib\x64 108 个 lib、Windows Kits 10.0.26100.0\um\x64 481 个 lib                                          完整
C:\ProgramData\Microsoft\VisualStudio\Packages\_Instances\                                                 空目录
C:\Program Files (x86)\Microsoft Visual Studio\Installer\                                                 0 个文件，vswhere.exe 不在
HKLM\SOFTWARE\Microsoft\VisualStudio\Setup                                                                只剩 SharedInstallationPath 与 CachePath
```

14.44 > 14.38，版本本身够。UBT 靠 Setup Configuration 枚举 VS 实例，实例表是空的，所以「找不到」，不是「版本不够」。

**补法**

```
winget install --id Microsoft.VisualStudio.2022.BuildTools --accept-package-agreements --accept-source-agreements --override "--add Microsoft.VisualStudio.Workload.VCTools --includeRecommended --quiet --wait"
```

装完重跑 `Build.bat`。winget 在本机 `%LOCALAPPDATA%\Microsoft\WindowsApps\winget.exe`，v1.30.320。

**当前风险**

`.uproject` 带 `Modules` 段而模块未编译，编辑器打开工程会弹「模块缺失，是否重建」。点「否」仍能打开资产，但蓝图里看不到 `BuildMenuFromConfig` 节点。装完编译器前，手画五个节点仍然是唯一能在编辑器里生效的路。

## 未定项，本清单不碰

- 失败条件是否单列（生命归零接结算已可跑，正式失败条件仍待确认）
- GLM 出场时机、第 8 波是否刷 45 个小怪、精英 Grok 出场时机
- 局外购买价格字段、先机效果
