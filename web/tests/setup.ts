// 在任何模块读取语言之前固定为简体中文，测试里的文案断言按中文写。
localStorage.setItem('video-turbo-locale', 'zh-Hans')
// jsdom 不内置 matchMedia；theme.ts 在模块加载时会监听系统深浅色。
if (typeof window !== 'undefined' && typeof window.matchMedia !== 'function') {
  window.matchMedia = (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addEventListener: () => {},
    removeEventListener: () => {},
    addListener: () => {},
    removeListener: () => {},
    dispatchEvent: () => false,
  }) as MediaQueryList
}
