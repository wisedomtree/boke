// P9 回归：SettingsPreview 缩略卡令牌与全局 RADII/DENSITIES 同源。
// App.vue 的 applyCssVars 写 --r/--gap 引用同一 tokens 模块（同源保证），
// 此处对预览组件做 3×3 全组合断言，防止未来改动回退为硬编码。
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import SettingsPreview from '@/components/Ui/SettingsPreview.vue'
import { useUiStore, type Density, type Radius } from '@/stores/ui'
import { RADII, DENSITIES } from './tokens'

const RADII_KEYS = Object.keys(RADII) as Radius[]
const DENSITY_KEYS = Object.keys(DENSITIES) as Density[]

describe('SettingsPreview 预览令牌与全局 tokens 同源（P9）', () => {
  it.each(RADII_KEYS.flatMap((r) => DENSITY_KEYS.map((d) => ({ r, d }))))(
    '$r + $d → --pv-r/--pv-gap 与 RADII/DENSITIES 取值一致',
    ({ r, d }) => {
      setActivePinia(createPinia())
      const ui = useUiStore()
      ui.radius = r
      ui.density = d
      const w = mount(SettingsPreview, { shallow: true })
      const el = w.element as HTMLElement
      expect(el.style.getPropertyValue('--pv-r')).toBe(RADII[r].r)
      expect(el.style.getPropertyValue('--pv-gap')).toBe(DENSITIES[d].gap)
      w.unmount()
    },
  )
})
