# AENX BrokenWorld

NeoForge **1.21.1** 的「破碎世界」地形模组，从 [Maixr Core](https://github.com/Maixr/maixr-core) 2.4.0 拆分而来。

- **modid**：`aenx_brokenworld`
- **资源命名空间**：`aenx_brokenworld`
- **版本**：1.1.0
- **依赖**：Minecraft 1.21.1、NeoForge ≥21.1.0（开发环境 21.1.234）
  - **不依赖 AE2**（从 Maixr Core 拆出时已剥离）
  - **可选**：SkyblockBuilder —— 仅 `broken_skyblock` 生成器与遗留维度
    `aenx_brokenworld:overworld_broken` 需要；未安装时该生成器不注册，其余地形功能正常

> **玩偶与 `/maixr` 命令不在这里** —— 它们留在 Maixr Core 3.0.0+。两个模组可同时安装。

---

## 从 Maixr Core 2.4.0 升级（重要）

破碎世界的地形 id 全部换了命名空间（`maixr:` → `aenx_brokenworld:`）。
NeoForge 1.21.1 已移除 `MissingMappingsEvent`，无法在线重映射，**旧存档必须离线迁移**。

**不迁移的后果**：世界会因为找不到 `aenx_brokenworld:broken_overworld` 生成器而无法进入
（不是崩溃，是「未知生成器」拒绝加载）。

### 步骤

1. **备份存档**（整目录复制一份）。
2. 跑迁移工具（只需 Python 3.9+，无第三方依赖）：

   ```bash
   # 先看报告，不写任何文件
   python _tools/migrate_maixr_save.py "<存档目录>" --dry-run

   # 确认后输出到 <存档目录>-migrated
   python _tools/migrate_maixr_save.py "<存档目录>"
   ```

3. 把 `<存档目录>-migrated` 改名后放进 `saves/`（或删掉旧目录再改名）。
4. 安装 **AENX-BrokenWorld** + **Maixr Core 3.0.0+**，进游戏。

工具做了什么（严格白名单，不会误伤玩偶）：

| 位置 | 动作 |
|---|---|
| `level.dat` 与所有 `.dat` 的 NBT 字符串 / Compound 键名 | 仅替换 12 个地形 id：`broken_overworld` / `broken_skyblock` / `broken_world_marker` / `fracture` / `plate_field` / `plate_displace` / `sky_stone_cluster` / `crack` / `broken` / `overworld_broken` / `void_geode_blocks` |
| `dimensions/maixr/overworld_broken/` | → `dimensions/aenx_brokenworld/overworld_broken/` |
| `data/maixr_road_network.dat` | → `data/aenx_brokenworld_road_network.dat` |
| 玩偶 / 配方 / 变身附件（仍是 `maixr:*`） | **完全不动** |

### 配置迁移

原 `config/maixr-common.toml` 里的三项地形配置已移到 `config/aenx_brokenworld-common.toml`，
**键名不变**，把值抄过来即可：

| 键 | 默认 | 含义 |
|---|---|---|
| `uniformBand` | `2.0` | 全图统一碎裂水平（0–3，越大越碎；只影响未生成区块） |
| `bridgesEnabled` | `false` | 碎片连桥（加载期 A* 道路网，会明显拖慢加载） |
| `geodeCleanupEnabled` | `false` | 区块加载时清理悬空晶洞/岩浆 |

---

## 主要功能

### 1. 破碎世界类型（`aenx_brokenworld:broken`）

逐方块**碎裂场**生成的破碎世界（**碎裂场仅作用于主世界**；下界/末地为原版生成）。

**全图统一碎裂水平**（无安全平静区）：裂缝毛边网络 + 板块碎裂散落 + 垂直漂移与断层错位。
碎裂场随种子变化；震中区域炸坑状加重侵蚀（幽匿块/脉络，**绝不生成潜声装置**）；
保证一座「被炸毁的倒数第二基地」叙事地标（距静滞锚点东北 45°、2896 格）。
地形与结构完全解耦：村庄/要塞/末地传送门在无地形区域照常完整落地（悬空遗迹）。

详见 [`_docs/破碎世界.md`](_docs/破碎世界.md)。

### 2. 天空结构

y ≥ 201 处，任意已注册结构（原版或模组）都可能浮在天空，默认约每 100 区块一座。
走原版 `StructureStart` 注册路径；结构的地形适配（Beardifier）在生成期间临时屏蔽，
避免被压成薄板。

### 3. 天隙矿脉（`aenx_brokenworld:sky_stone_cluster`）

y = -50 到 300 的细长裂缝状石脉，每 4×4 区块一条，长 96–224 格，跨区块无缝衔接。
宿主随高度分带：y ≤ 8 深板岩、y < 180 石头、y ≥ 180 有 15% 概率
**`minecraft:smooth_basalt`**（拆出前是 `ae2:sky_stone_block`，现已去 AE2 化）。
矿囊按已装模组过滤（铁/铜/金/钻石/锌/锇/铅/锡/铀/硅/银/钨/铝/钛等）。

### 4. 通行与伴生岛

- **裂缝桥**：生成期必定启用，每区块最多 6 座石砖桥，跨 2–12 格裂缝，仅在地面 y ≤ 100 处
- **碎片道路网**：可选（`bridgesEnabled`，默认关），A* 寻路 + SavedData 去重
- **伴生浮岛**：y = 250–300，六种普通型 + 外岛权重池（cooking 0.8 / anvi 0.4 / frame 0.2 / lush 1.0；grt 模板保留未启用），约每 6 区块一座，带净空检测避免与天空结构/矿脉重叠；另有绕主岛 y=200 的低空环绕圈 8 座（同一权重池）
- **晶洞清理**：生成期强制清理；加载期扫描由 `geodeCleanupEnabled` 控制（默认关）

### 5. 出生点接管

取消原版出生点搜索，改为三级搜索，保证玩家落在平静区地表而非虚空。

---

## 构建

```bash
./gradlew build
```

- 输出：`build/libs/AENX-BrokenWorld-1.21.1-1.1.0.jar`
- JDK 21 + ModDevGradle 2.0.146
- `libs/` 需要（编译期 `compileOnly`，不进 jar）：
  - `[空岛建立者] SkyblockBuilder-21.1.37.jar`（仅 `broken_skyblock` 生成器用）
  - `LibX-1.21.1-6.0.15.jar`（上者的传递依赖）
- `_maven/` 离线镜像**存在才启用**，缺失时走在线解析
- dev 运行从 `run/mods/` 发现模组，`syncDevMods` 任务自动同步

## 目录

```
src/main/java/com/aenx/brokenworld/   地形全部代码（24 个类）
src/main/resources/data/aenx_brokenworld/   worldgen / dimension / structure 数据包
_tools/migrate_maixr_save.py          旧存档迁移工具
_docs/破碎世界.md                      设计与踩坑全记录
_docs/生成性能测量.md                  性能测量口径（bench 命令在 Maixr Core）
```

## License

MIT，作者 Maixr。见 [LICENSE](LICENSE)。
