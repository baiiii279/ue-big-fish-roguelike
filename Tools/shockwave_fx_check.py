# -*- coding: utf-8 -*-
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEADER = Path("Source/BigFishRoguelike/Public/PlayerFeedbackActor.h")
FEEDBACK = Path("Source/BigFishRoguelike/Private/PlayerFeedbackActor.cpp")
WEAPON = Path("Source/BigFishRoguelike/Private/BigFishWeaponLibrary.cpp")


def _compact(text: str) -> str:
    return "".join(text.split())


def _block(text: str, marker: str) -> str:
    start = text.find(marker)
    if start < 0:
        return ""
    brace = text.find("{", start)
    if brace < 0:
        return ""
    depth = 0
    in_string = False
    escaped = False
    for index in range(brace, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    return ""


def _require(problems: list[str], text: str, token: str, message: str) -> None:
    if token not in text:
        problems.append(message)


def source_problems(root: Path = ROOT) -> list[str]:
    root = Path(root)
    header_path = root / HEADER
    feedback_path = root / FEEDBACK
    weapon_path = root / WEAPON
    problems: list[str] = []
    for path in (header_path, feedback_path, weapon_path):
        if not path.is_file():
            problems.append("缺文件 " + path.relative_to(root).as_posix())
    if problems:
        return problems

    header = header_path.read_text(encoding="utf-8")
    feedback = feedback_path.read_text(encoding="utf-8-sig")
    weapon = weapon_path.read_text(encoding="utf-8-sig")
    header_flat = _compact(header)
    feedback_flat = _compact(feedback)

    for token, message in (
        ("voidPlayShockwave(constFVector&Center,floatRadius);", "头文件缺 PlayShockwave(Center, Radius) 公共接口"),
        ("int32ShockwaveFxCount=0;", "缺累计释放计数 ShockwaveFxCount"),
        ("int32ActiveShockwaveCount=0;", "缺活动槽计数 ActiveShockwaveCount"),
        ("TArray<float>ShockwaveFxScales;", "缺可读缩放数组 ShockwaveFxScales"),
        ("TArray<float>ShockwaveFxOpacities;", "缺可读材质透明度数组 ShockwaveFxOpacities"),
        ("TArray<TObjectPtr<UStaticMeshComponent>>ShockwaveRings;", "缺独立 ShockwaveRings 槽位声明"),
        ("floatShockwaveFxLifetime=0.4f;", "ShockwaveFxLifetime 应默认为 0.4"),
        ("TObjectPtr<UMaterialInstanceDynamic>>ShockwaveMaterials;", "缺独立 ShockwaveMaterials MID 数组"),
    ):
        _require(problems, header_flat, token, message)

    ctor = _compact(_block(feedback, "ABigFishArenaFeedback::ABigFishArenaFeedback()"))
    for token, message in (
        ("TEXT(\"DustRing%d\")", "尘圈槽名被改动"),
        ("DustStartTimes.Init(-100.0f,4);", "脚步尘圈槽数应保持 4"),
        ("TEXT(\"HitSpark%d\")", "命中火星槽名被改动"),
        ("HitSparkStartTimes.Init(-100.0f,10);", "命中火星槽数应保持 10"),
        ("TEXT(\"ShockwaveRing%d\")", "缺独立 ShockwaveRing 组件"),
        ("ShockwaveRings.Add(Ring);", "ShockwaveRing 组件未加入独立池"),
        ("ComponentTags.Add(TEXT(\"ShockwaveFx\"));", "ShockwaveRing 缺 ShockwaveFx 标签"),
        ("ShockwaveElapsed.Init(-1.0f,4);", "冲击波活动槽应初始化 4 个"),
        ("ShockwaveTargetScales.Init(1.0f,4);", "冲击波目标缩放应初始化 4 个"),
        ("ShockwaveFxScales.Init(0.0f,4);", "冲击波可读缩放应初始化 4 个"),
        ("ShockwaveFxOpacities.Init(0.0f,4);", "冲击波可读透明度应初始化 4 个"),
    ):
        _require(problems, ctor, token, message)
    shock_start = ctor.find("TEXT(\"ShockwaveRing%d\")")
    shock_end = ctor.find("ShockwaveRings.Add(Ring);", shock_start)
    shock_loop = ctor[shock_start:shock_end] if shock_start >= 0 and shock_end > shock_start else ""
    for token, message in (
        ("SetCollisionEnabled(ECollisionEnabled::NoCollision);", "冲击波环未关闭碰撞"),
        ("SetGenerateOverlapEvents(false);", "冲击波环未关闭重叠事件"),
        ("SetCastShadow(false);", "冲击波环不应投影"),
        ("SetVisibility(false);", "冲击波环初始应隐藏"),
        ("SetCanEverAffectNavigation(false);", "冲击波环不应影响导航"),
    ):
        _require(problems, shock_loop, token, message)

    begin = _compact(_block(feedback, "void ABigFishArenaFeedback::BeginPlay()"))
    for token, message in (
        ("/Game/Game/Art/Env/SM_DustRing.SM_DustRing", "未复用 SM_DustRing"),
        ("/Game/Game/Art/Env/M_DustRing.M_DustRing", "未复用 M_DustRing"),
        ("ShockwaveRings[Index]->SetStaticMesh(Mesh);", "冲击波槽未绑定共享环网格"),
        ("ShockwaveMaterials.Add(Instance);", "冲击波槽未保存独立 MID"),
        ("ShockwaveRings[Index]->SetMaterial(0,Instance);", "冲击波槽未应用独立 MID"),
    ):
        _require(problems, begin, token, message)
    if begin.count("UMaterialInstanceDynamic::Create(Material,this)") != 3:
        problems.append("尘圈、火星、冲击波应各自创建独立 MID")

    play = _compact(_block(feedback, "void ABigFishArenaFeedback::PlayShockwave("))
    for token, message in (
        ("if(ShockwaveRings.Num()==0||Radius<=0.0f)", "PlayShockwave 缺空池/非法半径保护"),
        ("NextShockwaveIndex=(NextShockwaveIndex+1)%ShockwaveRings.Num();", "PlayShockwave 未环形复用槽位"),
        ("ShockwaveRings[Index]->SetWorldLocation(FVector(Center.X,Center.Y,2.0f));", "冲击波环未贴地放在中心"),
        ("ShockwaveRings[Index]->SetWorldRotation(FRotator::ZeroRotator);", "冲击波环面向被改动"),
        ("ShockwaveTargetScales[Index]=FMath::Max(Radius/50.0f,0.01f);", "冲击波终态缩放未按半径/50 计算"),
        ("ShockwaveElapsed[Index]=0.0f;", "PlayShockwave 未重置槽寿命"),
        ("++ShockwaveFxCount;", "PlayShockwave 未累计释放次数"),
        ("UpdateShockwaves(0.0f,true);", "PlayShockwave 未立即刷新槽状态"),
    ):
        _require(problems, play, token, message)
    if "DustRings" in play or "HitSparks" in play:
        problems.append("PlayShockwave 复用了脚步尘圈或命中火星槽")

    update = _compact(_block(feedback, "void ABigFishArenaFeedback::UpdateShockwaves("))
    for token, message in (
        ("ActiveShockwaveCount=0;", "UpdateShockwaves 未重置活动计数"),
        ("constfloatLifetime=FMath::Max(ShockwaveFxLifetime,0.01f);", "UpdateShockwaves 未保护寿命下限"),
        ("if(!bFrozen&&ShockwaveElapsed[Index]>=0.0f)", "UpdateShockwaves 未按门控冻结且可能唤醒空闲槽"),
        ("ShockwaveElapsed[Index]+=DeltaSeconds;", "UpdateShockwaves 未按世界 Delta 推进"),
        ("if(Age<0.0f||Age>=Lifetime)", "UpdateShockwaves 缺寿命回收分支"),
        ("ShockwaveRings[Index]->SetVisibility(false);", "冲击波到期未隐藏"),
        ("ShockwaveFxScales[Index]=0.0f;", "冲击波到期未清缩放读数"),
        ("ShockwaveFxOpacities[Index]=0.0f;", "冲击波到期未清透明度读数"),
        ("ApplyShockwaveVisual(Index,Alpha);", "UpdateShockwaves 未更新活动环视觉"),
        ("++ActiveShockwaveCount;", "UpdateShockwaves 未统计活动槽"),
    ):
        _require(problems, update, token, message)
    if "DustRings" in update or "HitSparks" in update:
        problems.append("UpdateShockwaves 操作了脚步尘圈或命中火星槽")

    visual = _compact(_block(feedback, "void ABigFishArenaFeedback::ApplyShockwaveVisual("))
    for token, message in (
        ("FMath::Lerp(Target*0.15f,Target,Alpha)", "冲击波缩放未随 Alpha 扩散"),
        ("ShockwaveRings[Index]->SetWorldScale3D(FVector(Scale,Scale,1.0f));", "冲击波未写 XY 缩放"),
        ("ShockwaveRings[Index]->SetVisibility(true);", "活动冲击波未显示"),
        ("ShockwaveFxScales[Index]=Scale;", "冲击波未写可读缩放"),
        ("ShockwaveFxOpacities[Index]=Opacity;", "冲击波未写可读材质透明度"),
        ("SetScalarParameterValue(TEXT(\"Opacity\"),Opacity);", "冲击波 MID 未设置 Opacity 参数"),
    ):
        _require(problems, visual, token, message)

    tick = _compact(_block(feedback, "void ABigFishArenaFeedback::Tick("))
    update_call = "UpdateShockwaves(DeltaSeconds,UBigFishRunLibrary::IsCombatBlocked(this));"
    if update_call not in tick:
        problems.append("Tick 未按世界 Delta 与 IsCombatBlocked 驱动冲击波")
    else:
        call_at = tick.find(update_call)
        pawn_guard_at = tick.find("if(!Pawn)")
        if pawn_guard_at < 0 or call_at > pawn_guard_at:
            problems.append("冲击波更新必须放在找不到 Pawn 的提前 return 之前")
    for token, message in (
        ("UpdateDust(DeltaSeconds,TimeNow);", "既有尘圈更新被删除"),
        ("UpdateHitSparks(DeltaSeconds,TimeNow);", "既有火星更新被删除"),
        ("NextEnemyHitSpark(GetWorld()", "既有火星事件读取被删除"),
        ("SocketOffset.Z=BaseSocketOffsetZ+ShakeOffsetZ;", "既有轻震写回被删除"),
    ):
        _require(problems, tick, token, message)

    shock = _compact(_block(weapon, "bool UBigFishWeaponLibrary::TryFireShockwave("))
    if '#include"PlayerFeedbackActor.h"' not in _compact(weapon.split("bool UBigFishWeaponLibrary::TryFireShockwave(")[0]):
        problems.append("BigFishWeaponLibrary.cpp 未包含 PlayerFeedbackActor.h")
    gate_at = shock.find("if(UBigFishRunLibrary::IsCombatBlocked(Pawn))")
    ready_at = shock.find("if(Now<ReadyTime)")
    cooldown_at = shock.find("WriteDoubleField(GameMode,TEXT(\"RunShockwaveReadyTime\"),Now+Cooldown)")
    fx_at = shock.find("It->PlayShockwave(Pawn->GetActorLocation(),static_cast<float>(Radius));")
    if gate_at < 0:
        problems.append("TryFireShockwave 缺战斗门控")
    if ready_at < 0:
        problems.append("TryFireShockwave 缺冷却判定")
    if cooldown_at < 0:
        problems.append("TryFireShockwave 缺冷却写回")
    if "TActorIterator<ABigFishArenaFeedback>It(World)" not in shock or fx_at < 0:
        problems.append("TryFireShockwave 未调用 ABigFishArenaFeedback::PlayShockwave")
    elif shock.count("It->PlayShockwave(") != 1:
        problems.append("TryFireShockwave 应只触发一次冲击波视觉")
    elif not (gate_at >= 0 and ready_at >= 0 and cooldown_at >= 0 and gate_at < cooldown_at < fx_at and ready_at < fx_at):
        problems.append("冲击波视觉必须在通过门控与冷却并成功写冷却后触发")
    if "returnHits>0;" in shock:
        problems.append("TryFireShockwave 仍用命中数决定释放结果")
    final_return = shock.rfind("returntrue;")
    if final_return < 0 or (fx_at >= 0 and final_return < fx_at):
        problems.append("TryFireShockwave 成功释放应返回 true")
    if "S_SFX_Shockwave" not in shock or "LogHitFxOnce(World,TEXT(\"soundkind=shockwave\"))" not in shock:
        problems.append("TryFireShockwave 既有音效或日志被破坏")

    return problems


def main() -> int:
    problems = source_problems(ROOT)
    for problem in problems:
        print("FAIL", problem)
    print("SHOCKWAVE_FX", "PASS" if not problems else "FAIL", "problems=%d" % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
