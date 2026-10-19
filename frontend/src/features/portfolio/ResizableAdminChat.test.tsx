import { act, fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, expect, it, vi } from 'vitest';
import { useAdminViewportHeight, useResizableAdminChat } from './ResizableAdminChat';
function Harness() {
  const split = useResizableAdminChat('qa-width', () => 400);
  const height = useAdminViewportHeight();
  return <div ref={split.containerRef} style={split.style} data-testid="split">
    <div {...split.handle} aria-controls="chat" />
    <aside id="chat">Chat</aside><output>{height}</output>
  </div>;
}
beforeEach(() => { localStorage.clear(); Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1366 }); });
function pointer(node: HTMLElement, name: string, x: number) {
  const event = new MouseEvent(name, { bubbles: true, clientX: x, button: 0 });
  Object.defineProperty(event, 'pointerId', { value: 1 });
  fireEvent(node, event);
}
it('drags both panes, bounds the width, stops after release and resets', () => {
  render(<Harness />);
  const handle = screen.getByRole('separator', { name: 'Resize Admin Agent' });
  handle.setPointerCapture = vi.fn(); handle.releasePointerCapture = vi.fn(); handle.hasPointerCapture = () => true;
  pointer(handle, 'pointerdown', 900);
  expect(handle).toHaveFocus();
  pointer(handle, 'pointermove', 680);
  expect(handle).toHaveAttribute('aria-valuenow', '620');
  expect(screen.getByTestId('split')).toHaveStyle('--admin-chat-width: 620px');
  pointer(handle, 'pointerup', 680); pointer(handle, 'pointermove', 300);
  expect(handle).toHaveAttribute('aria-valuenow', '620');
  fireEvent.doubleClick(handle);
  expect(handle).toHaveAttribute('aria-valuenow', '400');
});
it('supports keyboard resizing with bounds and restores the saved preference', () => {
  const mounted = render(<Harness />);
  let handle = screen.getByRole('separator');
  fireEvent.keyDown(handle, { key: 'ArrowLeft' });
  expect(handle).toHaveAttribute('aria-valuenow', '420');
  fireEvent.keyDown(handle, { key: 'ArrowRight', shiftKey: true });
  expect(handle).toHaveAttribute('aria-valuenow', '360');
  fireEvent.keyDown(handle, { key: 'Home' });
  expect(handle).toHaveAttribute('aria-valuenow', '280');
  fireEvent.keyDown(handle, { key: 'End' });
  expect(handle).toHaveAttribute('aria-valuenow', '720');
  mounted.unmount(); render(<Harness />); handle = screen.getByRole('separator');
  expect(handle).toHaveAttribute('aria-valuenow', '720');
});
it('clamps a saved desktop width on smaller screens without losing the preference', () => {
  localStorage.setItem('qa-width', '620'); render(<Harness />);
  act(() => { Object.defineProperty(window, 'innerWidth', { configurable: true, value: 900 }); window.dispatchEvent(new Event('resize')); });
  expect(screen.getByRole('separator')).toHaveAttribute('aria-valuenow', '488');
  act(() => { Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1366 }); window.dispatchEvent(new Event('resize')); });
  expect(screen.getByRole('separator')).toHaveAttribute('aria-valuenow', '620');
});
it('updates the mobile working height when the visual viewport changes', () => {
  const viewport = new EventTarget();
  Object.defineProperty(viewport, 'height', { configurable: true, value: 852 });
  vi.stubGlobal('visualViewport', viewport); render(<Harness />);
  expect(screen.getByRole('status')).toHaveTextContent('852');
  act(() => { Object.defineProperty(viewport, 'height', { configurable: true, value: 430 }); viewport.dispatchEvent(new Event('resize')); });
  expect(screen.getByRole('status')).toHaveTextContent('430');
});
