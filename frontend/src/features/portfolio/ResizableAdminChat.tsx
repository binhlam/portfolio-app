import { useEffect, useRef, useState } from 'react';
import type { CSSProperties, KeyboardEvent, PointerEvent } from 'react';

const minimum = 280;
const defaults = 400;
const clamp = (value: number, max: number) => Math.round(Math.min(max, Math.max(minimum, value)));

export function useResizableAdminChat(key: string, reserve: (width: number) => number) {
  const [container, setContainer] = useState<HTMLElement | null>(null);
  const [available, setAvailable] = useState(() => window.innerWidth);
  const [preferred, setPreferred] = useState(() => {
    try { const value = Number(localStorage.getItem(key)); return value >= minimum && value <= 720 ? value : defaults; }
    catch { return defaults; }
  });
  const drag = useRef<{ id: number; x: number; width: number } | null>(null);
  const maximum = Math.max(minimum, Math.min(720, available - reserve(available) - 12));
  const width = clamp(preferred, maximum);
  useEffect(() => {
    if (!container) return;
    const measure = () => setAvailable(container.getBoundingClientRect().width || window.innerWidth);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(container);
    window.addEventListener('resize', measure);
    return () => { observer.disconnect(); window.removeEventListener('resize', measure); };
  }, [container]);
  const update = (value: number) => {
    const next = clamp(value, maximum);
    setPreferred(next);
    try { localStorage.setItem(key, String(next)); } catch { /* Storage can be unavailable in private mode. */ }
  };
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const delta = event.shiftKey ? 60 : 20;
    const next = event.key === 'ArrowLeft' ? width + delta : event.key === 'ArrowRight' ? width - delta
      : event.key === 'Home' ? minimum : event.key === 'End' ? maximum : null;
    if (next !== null) { event.preventDefault(); update(next); }
  };
  const stop = (event: PointerEvent<HTMLDivElement>) => {
    if (drag.current?.id !== event.pointerId) return;
    drag.current = null;
    if (event.currentTarget.hasPointerCapture?.(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId);
  };
  return {
    containerRef: setContainer,
    style: { '--admin-chat-width': `${width}px` } as CSSProperties,
    handle: {
      role: 'separator' as const, tabIndex: 0, 'aria-orientation': 'vertical' as const,
      'aria-label': 'Resize Admin Agent', 'aria-valuemin': minimum,
      'aria-valuemax': maximum, 'aria-valuenow': width, 'aria-valuetext': `${width} pixels`,
      title: 'Drag to resize chat. Use Left/Right arrows, Home/End, or double-click to reset.',
      onKeyDown,
      onDoubleClick: () => update(defaults),
      onPointerDown: (event: PointerEvent<HTMLDivElement>) => {
        if (event.button !== 0) return;
        event.preventDefault();
        event.currentTarget.focus();
        drag.current = { id: event.pointerId, x: event.clientX, width };
        event.currentTarget.setPointerCapture(event.pointerId);
      },
      onPointerMove: (event: PointerEvent<HTMLDivElement>) => {
        if (drag.current?.id === event.pointerId) update(drag.current.width + drag.current.x - event.clientX);
      },
      onPointerUp: stop, onPointerCancel: stop,
      onLostPointerCapture: () => { drag.current = null; },
    },
  };
}

export function useAdminViewportHeight() {
  const [height, setHeight] = useState(() => window.visualViewport?.height || window.innerHeight);
  useEffect(() => {
    const viewport = window.visualViewport;
    const update = () => setHeight(viewport?.height || window.innerHeight);
    viewport?.addEventListener('resize', update);
    window.addEventListener('resize', update);
    return () => { viewport?.removeEventListener('resize', update); window.removeEventListener('resize', update); };
  }, []);
  return height;
}
