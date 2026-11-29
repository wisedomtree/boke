// 外观令牌纯函数单测：重点覆盖「文字颜色与透明度解耦」这条铁律（第50轮用户需求 2/3）。
// 为什么必须测：文字色是最容易被「玻璃/通透度」顺手改掉的变量，历史上就发生过
// （开玻璃时把 --ink-2/3 向主墨色混合 35%/45%）。这里把「输入同 → 输出同」「alpha 不进文字」钉成断言。
import { describe, expect, it } from 'vitest'
import { computeAppearance, resolveTextPalette, TEXT_TIERS, type AppearanceInput } from './appearance'
import { PRESETS } from './presets'
import { defaultTextColors, type TextColors } from '@/stores/ui'

function baseInput(patch: Partial<AppearanceInput> = {}): AppearanceInput {
  return {
    accent: 'vermilion',
    accentCustom: '#B23A2E',
    stylePreset: 'apple',
    theme: 'light',
    textColors: defaultTextColors(),
    radius: 'md',
    density: 'comfy',
    fs: 'md',
    pad: 100,
    mainGap: 1,
    bgStrength: 55,
    bgEffect: 'on',
    l2Opacity: 96,
    l3Opacity: 100,
    l4Opacity: 100,
    l2Tint: 8,
    cols: { bl: 300, br: 300, b_l: 300, b_r: 300, sc_l: 300 },
    blogCap: 2000,
    fx: { l2GlassEnabled: false, l3GlassEnabled: false, l4GlassEnabled: false, l2GlassBlur: 10, l2GlassSheen: 0.5 },
    ...patch,
  }
}
function enabledColors(): TextColors {
  const c = defaultTextColors()
  c.enabled = true
  return c
}

describe('resolveTextPalette', () => {
  const preset = PRESETS.apple.light

  it('未启用自定义时严格等于预设', () => {
    const out = resolveTextPalette(preset, defaultTextColors(), 'light')
    expect(out).toEqual({ ink: preset.ink, ink2: preset.ink2, ink3: preset.ink3, ink4: preset.ink4 })
  })

  it('启用后逐档覆盖，未填的档回落预设', () => {
    const tc = enabledColors()
    tc.light.ink = '#112233'
    tc.light.ink3 = '#445566'
    const out = resolveTextPalette(preset, tc, 'light')
    expect(out.ink).toBe('#112233')
    expect(out.ink3).toBe('#445566')
    expect(out.ink2).toBe(preset.ink2)
    expect(out.ink4).toBe(preset.ink4)
  })

  it('深浅主题分别取值，互不串色', () => {
    const tc = enabledColors()
    tc.light.ink = '#AAAAAA'
    tc.dark.ink = '#BBBBBB'
    expect(resolveTextPalette(PRESETS.apple.light, tc, 'light').ink).toBe('#AAAAAA')
    expect(resolveTextPalette(PRESETS.apple.dark, tc, 'dark').ink).toBe('#BBBBBB')
  })

  it('非法值（简写/非 hex/空串）回落到预设', () => {
    const tc = enabledColors()
    tc.light.ink = '#fff'
    tc.light.ink2 = 'red'
    tc.light.ink3 = ''
    const out = resolveTextPalette(preset, tc, 'light')
    expect(out.ink).toBe(preset.ink)
    expect(out.ink2).toBe(preset.ink2)
    expect(out.ink3).toBe(preset.ink3)
  })
})

describe('computeAppearance', () => {
  it('文字变量不随任何图层通透度变化（铁律）', () => {
    const solid = computeAppearance(baseInput({ l2Opacity: 100, l3Opacity: 100, l4Opacity: 100 }), 'high').vars
    const clear = computeAppearance(baseInput({ l2Opacity: 0, l3Opacity: 0, l4Opacity: 0 }), 'high').vars
    for (const tier of TEXT_TIERS) {
      const key = tier === 'ink' ? '--ink' : `--${tier === 'ink2' ? 'ink-2' : tier === 'ink3' ? 'ink-3' : 'ink-4'}`
      expect(clear[key]).toBe(solid[key])
    }
    // 同时确认 alpha 确实只落在面变量上
    expect(clear['--l2-a']).toBe('0')
    expect(clear['--l3-a']).toBe('0')
    expect(clear['--l4-a']).toBe('0')
  })

  it('玻璃开关不改变文字色，只改变玻璃边/内高光', () => {
    const off = computeAppearance(baseInput(), 'high').vars
    const on = computeAppearance(baseInput({ fx: { ...baseInput().fx, l2GlassEnabled: true, l3GlassEnabled: true } }), 'high').vars
    expect(on['--ink']).toBe(off['--ink'])
    expect(on['--ink-2']).toBe(off['--ink-2'])
    expect(on['--glass-glow']).not.toBe(off['--glass-glow'])
    expect(on['--glass-edge']).not.toBe(off['--glass-edge'])
  })

  it('自定义文字色进入根变量', () => {
    const tc = enabledColors()
    tc.light.ink = '#101010'
    const vars = computeAppearance(baseInput({ textColors: tc }), 'high').vars
    expect(vars['--ink']).toBe('#101010')
  })

  it('根属性随开关下发，供 CSS 白名单选择器消费', () => {
    const a = computeAppearance(baseInput({ fx: { ...baseInput().fx, l3GlassEnabled: true, l4GlassEnabled: true } }), 'high').attrs
    expect(a['data-glass3']).toBe('on')
    expect(a['data-glass4']).toBe('on')
    expect(a['data-theme']).toBe('light')
  })
  // 第52轮：文字包边已移除，外观变量不得再产出 --text-halo（body 也不再消费它）
  it('不再下发文字包边变量', () => {
    expect(computeAppearance(baseInput(), 'high').vars).not.toHaveProperty('--text-halo')
  })
  // 第58轮：知识库三栏层次（color-mix 冷色叠底）已删除——用户改为「只用框区分可点击性」。
  // 这里守住变量不再回流，否则某天有人把 --kb-depth-* 加回来，三栏会重新「发灰」而没人察觉。
  it('不再下发知识库三栏层次变量', () => {
    expect(computeAppearance(baseInput(), 'high').vars).not.toHaveProperty('--kb-depth-l')
    expect(computeAppearance(baseInput(), 'high').vars).not.toHaveProperty('--kb-depth-r')
  })
})
