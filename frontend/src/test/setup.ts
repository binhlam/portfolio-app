import { message, notification } from 'antd';
import '@testing-library/jest-dom/vitest';
import { afterEach, vi } from 'vitest';
import { cleanup } from '@testing-library/react';

const localStorageMock = (function() {
  let store: Record<string, string> = {};
  return {
    getItem: function(key: string) { return store[key] || null; },
    setItem: function(key: string, value: string) { store[key] = value.toString(); },
    removeItem: function(key: string) { delete store[key]; },
    clear: function() { store = {}; }
  };
})();
Object.defineProperty(window, 'localStorage', { value: localStorageMock });

Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  }),
});

Element.prototype.scrollIntoView = () => {};
globalThis.ResizeObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
};
window.scrollTo = () => {};
const getComputedStyle = window.getComputedStyle;
window.getComputedStyle = element => {
  const style = getComputedStyle(element);
  if (element.tagName !== 'TEXTAREA') return style;
  return new Proxy(style, {
    get(target, property) {
      if (property === 'getPropertyValue') return (name: string) => {
        const value = target.getPropertyValue(name);
        if (/^(padding-|border-.*width)/.test(name) && !Number.isFinite(parseFloat(value))) return '0px';
        return value;
      };
      const value = Reflect.get(target, property);
      return typeof value === 'function' ? value.bind(target) : value;
    },
  });
};
afterEach(async () => {
  message.destroy(); notification.destroy();
  cleanup();
  // Drain React 18 Scheduler immediate tasks before JSDOM environment is torn down
  await new Promise(resolve => {
    if (typeof (globalThis as any).setImmediate === 'function') {
      (globalThis as any).setImmediate(resolve);
    } else {
      setTimeout(resolve, 20);
    }
  });
  await new Promise(resolve=>setTimeout(resolve,30));
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});
