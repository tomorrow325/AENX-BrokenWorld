package com.aenx.brokenworld;

import com.mojang.logging.LogUtils;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.level.levelgen.feature.Feature;
import net.minecraft.world.level.levelgen.feature.configurations.NoneFeatureConfiguration;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.fml.ModList;
import net.neoforged.fml.common.Mod;
import net.neoforged.neoforge.common.NeoForge;
import net.neoforged.neoforge.registries.DeferredHolder;
import net.neoforged.neoforge.registries.DeferredRegister;
import org.slf4j.Logger;

/**
 * AENX BrokenWorld（NeoForge 1.21.1）——「破碎」世界类型。
 *
 * <p>从 Maixr Core 2.4.0 拆出的纯世界生成模块：逐方块碎裂场（静滞四带渐变 +
 * 裂缝噪声 + Voronoi 板块 + 震中）三维度应用、天空结构、空域浮岩与天隙矿脉、
 * 碎片连桥与道路网、出生点接管。</p>
 *
 * <h2>★ 命名空间</h2>
 * <p>本模组的 <b>mod id</b> 是 {@code aenx_brokenworld}，但所有<b>注册表与数据包
 * id</b> 一律使用 {@link #NS} 指定的 {@code aenx_brokenworld} 命名空间。二者在本模组
 * 里保持一致；拆出前是 {@code maixr}，旧存档需用 {@code _tools/migrate_maixr_save.py}
 * 迁移（NeoForge 1.21.1 已移除 MissingMappingsEvent，无法在线重映射）。</p>
 *
 * <h2>依赖</h2>
 * <ul>
 *   <li>必需：NeoForge / Minecraft</li>
 *   <li>可选：SkyblockBuilder —— 仅 {@code broken_skyblock} 生成器与遗留维度
 *       {@code aenx_brokenworld:overworld_broken} 需要；未安装时该生成器不注册</li>
 *   <li><b>无 AE2 依赖</b>：天空石改用原版方块承载（见 {@link SkyStoneClusterFeature}）</li>
 * </ul>
 */
@Mod(AenxBrokenWorldMod.MODID)
public class AenxBrokenWorldMod {

    public static final String MODID = "aenx_brokenworld";

    /**
     * 注册表 / 数据包命名空间。
     *
     * <p>与 {@link #MODID} 同为 {@code aenx_brokenworld}。保留这个独立常量是因为
     * 「mod id」和「资源命名空间」在 NeoForge 里是两个概念，写清楚可避免以后
     * 想给命名空间换值（例如做存档兼容分支）时四处搜字符串。</p>
     */
    public static final String NS = "aenx_brokenworld";

    public static final Logger LOGGER = LogUtils.getLogger();

    /** 世界生成 Feature（空域浮岩 + 天隙矿脉）。 */
    public static final DeferredRegister<Feature<?>> FEATURES =
            DeferredRegister.create(BuiltInRegistries.FEATURE, NS);

    public static final DeferredHolder<Feature<?>, Feature<NoneFeatureConfiguration>> SKY_STONE_CLUSTER =
            FEATURES.register("sky_stone_cluster", () -> new SkyStoneClusterFeature(
                    NoneFeatureConfiguration.CODEC));

    public AenxBrokenWorldMod(IEventBus modBus, net.neoforged.fml.ModContainer container) {
        // 配置：config/aenx_brokenworld-common.toml（统一碎裂水平 / 连桥 / 加载期清理）
        container.registerConfig(net.neoforged.fml.config.ModConfig.Type.COMMON, BrokenConfig.SPEC);
        modBus.addListener((net.neoforged.fml.event.config.ModConfigEvent.Loading e) -> BrokenConfig.refreshCache(e.getConfig()));
        modBus.addListener((net.neoforged.fml.event.config.ModConfigEvent.Reloading e) -> BrokenConfig.refreshCache(e.getConfig()));
        FEATURES.register(modBus);
        // 自定义区块生成器（数据包以 aenx_brokenworld:broken_overworld 引用）
        ChunkGenerators.register(modBus);
        // 自定义密度函数类型（noise_settings JSON 以 aenx_brokenworld:xxx 引用）
        DensityFunctions.register(modBus);
        // 碎片连桥：区块加载后由碎片道路网建桥（生成阶段建桥会因跨区块读高度而崩服）
        NeoForge.EVENT_BUS.addListener(BridgeEvents::onChunkLoad);
        // 道路网重试队列：服务端 tick 尾补建「邻区块未加载」的碎片（队列空时零开销）
        NeoForge.EVENT_BUS.addListener(
                (net.neoforged.neoforge.event.tick.ServerTickEvent.Post event) ->
                        event.getServer().getAllLevels().forEach(FragmentRoadNetwork::tick));
        // 破碎世界出生点接管（两段挂点都在游戏总线：CreateSpawnPosition 只取消
        // vanilla 搜索，真正的三级搜索延后到 ServerStarted —— 见 BrokenSpawnSearch）
        NeoForge.EVENT_BUS.addListener(BrokenSpawnSearch::onCreateSpawnPosition);
        NeoForge.EVENT_BUS.addListener(BrokenSpawnSearch::onServerStarted);
        LOGGER.info("AENX BrokenWorld (NeoForge 1.21.1) loaded. namespace={}", NS);
    }
}
