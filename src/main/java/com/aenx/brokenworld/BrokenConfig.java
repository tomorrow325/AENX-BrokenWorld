package com.aenx.brokenworld;

import net.neoforged.neoforge.common.ModConfigSpec;

/**
 * AENX BrokenWorld 配置（{@code config/aenx_brokenworld-common.toml}，COMMON —— 单人与服务器共用）。
 *
 * <p>三项全部来自 Maixr Core 的 {@code maixr-common.toml}，键名保持不变，
 * 从 2.4.0 升级时把旧值抄过来即可（见 README「从 2.4.0 升级」）。</p>
 *
 * <ul>
 *   <li>{@code uniformBand}：全图统一碎裂水平的带进度（越大越碎；只影响未生成区块）</li>
 *   <li>{@code bridgesEnabled}：碎片连桥（旧版落脚点逻辑），默认关闭，会明显拖慢世界加载</li>
 *   <li>{@code geodeCleanupEnabled}：区块加载时清理悬空晶洞与悬空岩浆，默认关闭</li>
 * </ul>
 */
public final class BrokenConfig {

    private static final ModConfigSpec.Builder BUILDER = new ModConfigSpec.Builder();

    /**
     * 碎片连桥（旧的那套「寻找落脚点」逻辑：沿碎片中心连线采样、吸附端点、A* 寻路）。
     *
     * <p>★ <b>默认关闭</b>：实测它在区块加载阶段要读跨区块高度，绝大多数尝试以
     * 「端点不合格 / 邻区块未加载」失败（日志：尝试 1000 / 建成 0），同时是进入世界
     * 卡顿的主要来源。需要时可在配置里打开。</p>
     */
    public static final ModConfigSpec.BooleanValue BRIDGES_ENABLED =
            BUILDER.comment("碎片连桥（旧版落脚点逻辑）：默认关闭，会明显拖慢世界加载")
                    .define("bridgesEnabled", false);

    /** 区块加载时清理悬空晶洞/岩浆（较重的方块扫描）。 */
    public static final ModConfigSpec.BooleanValue GEODE_CLEANUP_ENABLED =
            BUILDER.comment("区块加载时清理悬空晶洞与悬空岩浆：关闭可加快世界加载")
                    .define("geodeCleanupEnabled", false);

    public static final ModConfigSpec.DoubleValue UNIFORM_BAND =
            BUILDER.comment("破碎世界全图统一碎裂水平的带进度（越大越碎；改动只影响未生成区块）")
                    .defineInRange("uniformBand", FractureDensityFunction.UNIFORM_BAND, 0.0D, 3.0D);

    public static final ModConfigSpec SPEC = BUILDER.build();

    /** 碎片连桥是否启用（默认 false）。 */
    public static boolean bridgesEnabled() {
        return SPEC.isLoaded() && BRIDGES_ENABLED.get();
    }

    /** 区块加载时是否清理悬空晶洞/岩浆（默认 false，重扫描会拖慢世界加载）。 */
    public static boolean geodeCleanupEnabled() {
        return SPEC.isLoaded() && GEODE_CLEANUP_ENABLED.get();
    }

    /**
     * {@code uniformBand} 的静态原语缓存 —— 密度求值热路径（bandProgress 被逐列/
     * 逐点调用）直接走 {@link ModConfigSpec.ConfigValue#get()} 实测占 worker 时间
     * ~4-6%（JFR 2026-10-25，见 {@code _docs/生成性能测量.md}），改为配置事件刷新。
     * 值恒等：缓存值即配置值（COMMON 配置不热更，Loading/Reloading 事件兜底刷新）。
     */
    private static volatile double cachedUniformBand = FractureDensityFunction.UNIFORM_BAND;

    /** 配置加载/重载事件回调（AenxBrokenWorldMod 在 mod 总线注册）。非本模组配置直接忽略。 */
    public static void refreshCache(net.neoforged.fml.config.ModConfig config) {
        if (config != null && config.getSpec() == SPEC) {
            cachedUniformBand = UNIFORM_BAND.get();
            AenxBrokenWorldMod.LOGGER.info("[AENX-BrokenWorld] uniformBand 缓存已刷新 = {}", cachedUniformBand);
        }
    }

    /** 统一碎裂带进度（配置未加载时回退默认值；加载后走静态缓存，值恒等）。 */
    public static double uniformBand() {
        return SPEC.isLoaded() ? cachedUniformBand : FractureDensityFunction.UNIFORM_BAND;
    }

    private BrokenConfig() {}
}
