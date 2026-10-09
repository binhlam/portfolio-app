cat << 'INEOF' > temp.ts
import '@testing-library/jest-dom/vitest';
import { afterEach, vi } from 'vitest';
import { cleanup } from '@testing-library/react';

// Mock localStorage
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
  value: vi.fn().mockImplementation(query => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: vi.fn(), // Deprecated
    removeListener: vi.fn(), // Deprecated
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(),
  })),
});

Element.prototype.scrollIntoView = vi.fn();
globalThis.ResizeObserver = class {
  observe() {}
  unobserve() {}
  disconnect() {}
};
window.scrollTo = vi.fn();
const getComputedStyle = window.getComputedStyle;
// jsdom does not resolve Ant Design's CSS variables or perform textarea layout.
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
afterEach(() => { cleanup(); vi.restoreAllMocks(); });
INEOF
mv temp.ts frontend/src/test/setup.ts
