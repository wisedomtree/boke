import { describe, expect, it } from 'vitest'
import { currentIndex, parseLrc } from './lrc'

describe('parseLrc', () => {
  it('解析时间标签与文本，并按时间升序排序', () => {
    const lrc = parseLrc('[00:03.50]世界赠予我拥有\n[00:01.20]第一句')
    expect(lrc).toHaveLength(2)
    expect(lrc[0]).toEqual({ time: 1.2, text: '第一句' })
    expect(lrc[1].time).toBeCloseTo(3.5)
    expect(lrc[1].text).toBe('世界赠予我拥有')
  })

  it('一行多时间标签展开为多条歌词行', () => {
    const lrc = parseLrc('[00:01.00][01:02.30]合唱段')
    expect(lrc).toHaveLength(2)
    expect(lrc[0].text).toBe('合唱段')
    expect(lrc[1].time).toBeCloseTo(62.3)
  })

  it('忽略元信息标签与空行', () => {
    const lrc = parseLrc('[ti:测试]\n[ar:某人]\n[offset:500]\n\n[00:01.00]正文')
    expect(lrc).toHaveLength(1)
    expect(lrc[0].text).toBe('正文')
  })

  it('仅时间标签无文本的行视同空行忽略', () => {
    expect(parseLrc('[00:01.00]\n[00:02.00]有词')).toHaveLength(1)
  })

  it('兼容 [mm:ss] 无毫秒与 [mm:ss:xx] 冒号毫秒写法', () => {
    const lrc = parseLrc('[00:10]十分\n[00:20:50]冒号')
    expect(lrc[0].time).toBe(10)
    expect(lrc[1].time).toBeCloseTo(20.5)
  })

  it('毫秒段按位数折算：2 位厘秒、3 位毫秒', () => {
    const lrc = parseLrc('[00:01.5]半百\n[00:02.500]毫秒')
    expect(lrc[0].time).toBeCloseTo(1.5)
    expect(lrc[1].time).toBeCloseTo(2.5)
  })

  it('支持超过 99 分钟的大分值', () => {
    const lrc = parseLrc('[123:05]长曲')
    expect(lrc[0].time).toBe(123 * 60 + 5)
  })
})

describe('currentIndex', () => {
  const lines = parseLrc('[00:01]a\n[00:05]b\n[00:09]c')

  it('早于首行或无歌词返回 -1', () => {
    expect(currentIndex(lines, 0.5)).toBe(-1)
    expect(currentIndex([], 3)).toBe(-1)
  })

  it('返回最后一个 time <= t 的行下标', () => {
    expect(currentIndex(lines, 1)).toBe(0)
    expect(currentIndex(lines, 4.9)).toBe(0)
    expect(currentIndex(lines, 5)).toBe(1)
    expect(currentIndex(lines, 8.99)).toBe(1)
    expect(currentIndex(lines, 100)).toBe(2)
  })
})
