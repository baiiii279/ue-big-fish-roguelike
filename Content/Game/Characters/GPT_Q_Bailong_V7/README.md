# GPT_Q_Bailong_V7

唯一保留的白龙外观。网格 `SM_GPT_Q_Bailong_V7`：12,868 三角面、1 级 LOD、包围盒 Z 0–111.627；材质 `bailong_v7_textured_material_0` 引用 3 张 V7 贴图。

普通、快速、重型与 GPT 只继承 `BP_EnemyBase` 的共用 Body：`RelativeScale3D` 1.612513（世界高 180cm），`CastShadow=false`。GPT 通过 `BP_Enemy_GPT.BodyScale=1.25` 放大到约 225cm；子类不保留自己的 `Body_0`。

源 GLB：`设计/美术/Q版AI娘/3D/bailong_v7_textured.glb`。R5 与 Hunyuan 旧白龙的来源、许可与生成记录见 `设计/美术/Q版AI娘/3D/白龙文字档案/README.md`。
