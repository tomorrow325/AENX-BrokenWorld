# AENX BrokenWorld — Agent 指南

Minecraft NeoForge 1.21.1「破碎世界」地形模组（modid `aenx_brokenworld`，v1.0.0）。
Java 21 + ModDevGradle 2.0.146。**从 Maixr Core 2.4.0 拆出**，只含地形，不含玩偶与命令。

## 关键约束

- **modid 与命名空间同为 `aenx_brokenworld`**（`AenxBrokenWorldMod.NS`）。
  与旧版 `maixr` 不兼容 —— 旧存档必须跑 `_tools/migrate_maixr_save.py`，
  NeoForge 1.21.1 无 `MissingMappingsEvent`，无法在线重映射。
- **不依赖 AE2**。拆出时已把 `ae2:sky_stone_block` 换成原版方块
  （`SkyStoneClusterFeature.HIGH_ALTITUDE_HOST` = smooth_basalt，
  `DressingPass.CRYSTAL_BLOCK` = calcite）。加新方块时不要引入 AE2。
- **SkyblockBuilder 是可选依赖**：`ChunkGenerators.register` 里有
  `ModList.isLoaded("skyblockbuilder")` 守卫。若未装，`broken_skyblock`
  不注册，`aenx_brokenworld:overworld_broken` 维度不可用，其余功能正常。
- 自定义区块生成器必须注册 `MapCodec<? extends ChunkGenerator>`（写成 `Codec` 会 ClassCastException）。
- 客户端类引用只允许出现在 `com/aenx/brokenworld/client/`。
- **`FragmentRoadNetwork` 的 SavedData key 是 `aenx_brokenworld_road_network`**，
  改名会让去重状态失效、旧桥重复修。

## 文档

- `_docs/破碎世界.md` — 碎裂场 / 天空结构 / 浮岩 / 连桥的全部设计与踩坑（改地形前必读）
- `_docs/生成性能测量.md` — 测量口径陷阱（`/maixr bench` 命令本体在 Maixr Core）
- `README.md` — 功能概览 + 构建 + **旧存档迁移步骤**

## 构建

```bash
./gradlew build
```

- JDK 21 在 `D:\dev-env\.jdks\ms-21.0.12`，`GRADLE_USER_HOME=D:\dev-env\gradle`
- 输出 `build/libs/AENX-BrokenWorld-1.21.1-1.0.0.jar`
- `libs/` 需要 SkyblockBuilder + LibX（均在 `.gitignore`）
- `_maven/` 离线镜像存在才启用
- dev 运行从 `run/mods/` 发现模组，`syncDevMods` 自动同步

## 验证清单（改地形后至少跑前两项）

1. `./gradlew build` 通过
2. 新世界 `level-type=aenx_brokenworld:broken` 能生成，日志无 codec 解析错误
3. `execute in aenx_brokenworld:overworld_broken run forceload add 0 0` 可解析
4. 不装 AE2、不装 SkyblockBuilder 时启动不崩
5. 迁移工具：`python _tools/migrate_maixr_save.py <旧存档> --dry-run` 报告正确
