package com.aenx.brokenworld;

import net.minecraft.core.registries.Registries;
import net.minecraft.world.level.chunk.ChunkGenerator;
import net.neoforged.bus.api.IEventBus;
import net.neoforged.neoforge.registries.DeferredRegister;

import com.mojang.serialization.MapCodec;

/** 注册自定义区块生成器 codec（供数据包维度 json 引用 maixr:broken_overworld）。 */
public final class ChunkGenerators {
    /**
     * 【1.21.1 修正】注册表的值类型必须是 {@code MapCodec<? extends ChunkGenerator>}，
     * <b>不能</b>写成 {@code Codec<...>}。
     *
     * <p>1.21.1 的 {@code Registries.CHUNK_GENERATOR} 实际是
     * {@code Registry<MapCodec<? extends ChunkGenerator>>}。若注册成父类型 {@code Codec}，
     * 反序列化时会把 {@code MapCodec.MapCodecCodec} 当作 {@code MapCodec} 强转，
     * 直接抛 {@code ClassCastException: MapCodec$MapCodecCodec cannot be cast to MapCodec}，
     * 表现为「世界生成页面卡住 / Failed to parse maixr:dimension/overworld_broken.json」。
     */
    public static final DeferredRegister<MapCodec<? extends ChunkGenerator>> CHUNK_GENERATORS =
            DeferredRegister.create(
                    (net.minecraft.resources.ResourceKey<? extends net.minecraft.core.Registry<MapCodec<? extends ChunkGenerator>>>)
                            (Object) Registries.CHUNK_GENERATOR,
                    AenxBrokenWorldMod.NS);

    private ChunkGenerators() {}

    public static void register(IEventBus modBus) {
        CHUNK_GENERATORS.register("broken_overworld", () -> BrokenOverworldChunkGenerator.CODEC);
        // 破碎世界（aenx_brokenworld:overworld_broken）专用：空岛平台 + 95% 虚空，但建筑遗迹照常生成。
        // ★ 继承 SkyblockBuilder 的生成器，未装该模组时类加载会失败 —— 用 ModList 守卫条件注册。
        if (net.neoforged.fml.ModList.get().isLoaded("skyblockbuilder")) {
            CHUNK_GENERATORS.register("broken_skyblock", () -> BrokenSkyblockChunkGenerator.CODEC);
        } else {
            AenxBrokenWorldMod.LOGGER.warn(
                    "[AENX-BrokenWorld] 未安装 SkyblockBuilder，跳过 broken_skyblock 生成器注册"
                            + "（遗留维度 aenx_brokenworld:overworld_broken 将不可用，其余地形功能正常）");
        }
        // 「破碎」世界类型的标记生成器：行为与原版主世界完全一致。
        // ★ 现行方案里类型标记由 broken_overworld 兼任，本生成器未被任何 json 引用，仅注册备用
        CHUNK_GENERATORS.register("broken_world_marker", () -> BrokenWorldMarkerGenerator.CODEC);
        CHUNK_GENERATORS.register(modBus);
    }
}
