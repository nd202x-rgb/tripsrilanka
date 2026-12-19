# tripsrilanka
a game of driving

## Rendering

The default desktop renderer is Godot **GL Compatibility** (`renderer/rendering_method="gl_compatibility"`). This is an evidence-quality decision, not a hardware limitation: side-by-side Round-6 probes showed that Compatibility retained the warmer cinematic Belfast cloud structure and stronger contrast, while Forward+ — even after exposure/ambient/sky-fog/color-grade rebalancing — looked flatter and its restrained SSAO contact benefit was subtle at the evidence scale. Forward+ also costs several times longer to capture under llvmpipe.

Gameplay and the asset set are identical in either renderer. Vulkan/Forward+ remains available as an explicit experimental high-end probe path:

```bash
godot4 --rendering-method forward_plus --rendering-driver vulkan
```

The Forward+ path enables restrained SSAO automatically; the default GL path uses the stronger cinematic compatibility grade validated in the final evidence.
