// 全局音乐律动信号（T24b）：播放器（GalaxyPlayer）播放中每帧写入低频能量 0..1，
// 初始页渲染器（BlogHero → binaryEarth）每帧读取，让月球 0/1 随节奏微微跳动。
// 模块级单例即可（极轻量，无需 Pinia）；播放权互斥保证同一时刻只有一个写入者，未播放时恒为 0。
let beat = 0

export function setMusicBeat(v: number): void {
  beat = v < 0 ? 0 : v > 1 ? 1 : v
}

export function getMusicBeat(): number {
  return beat
}
