import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { useState } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { FloatingChat } from './FloatingChat';

function Harness() {
  const [open, setOpen] = useState(false);
  return <MemoryRouter><FloatingChat projectId={null} health={null} onRefresh={() => {}} isOpen={open} setIsOpen={setOpen} /></MemoryRouter>;
}
afterEach(() => vi.unstubAllGlobals());

it('opens the chat from an accessible icon button and restores focus after Escape', async () => {
  render(<Harness />);
  const launcher = screen.getByRole('button', { name: 'Open Portfolio Assistant' });
  expect(launcher).toHaveTextContent(/^$/);
  fireEvent.click(launcher);
  expect(screen.getByRole('region', { name: 'Portfolio Assistant AI' })).toBeVisible();
  fireEvent.keyDown(screen.getByRole('textbox'), { key: 'Escape' });
  expect(screen.queryByRole('region', { name: 'Portfolio Assistant AI' })).not.toBeInTheDocument();
  await waitFor(() => expect(launcher).toHaveFocus());
});

it('tracks keyboard height and viewport panning without reopening a closed chat', () => {
  const viewport = Object.assign(new EventTarget(), { height: 700, offsetTop: 0 });
  vi.stubGlobal('visualViewport', viewport);
  vi.stubGlobal('innerHeight', 800);
  const { container, unmount } = render(<Harness />);
  const frame = container.querySelector('.floating-chat-wrapper') as HTMLElement;
  expect(frame.style.getPropertyValue('--chat-viewport-height')).toBe('700px');
  act(() => { viewport.height = 330; viewport.offsetTop = 100; viewport.dispatchEvent(new Event('resize')); });
  expect(frame.style.getPropertyValue('--chat-viewport-height')).toBe('330px');
  expect(frame.style.getPropertyValue('--chat-viewport-bottom')).toBe('370px');
  expect(frame.dataset.compact).toBe('true');
  expect(screen.getByRole('button', { name: 'Open Portfolio Assistant' })).toHaveAttribute('aria-expanded', 'false');
  act(() => { viewport.offsetTop = 120; viewport.dispatchEvent(new Event('scroll')); });
  expect(frame.style.getPropertyValue('--chat-viewport-bottom')).toBe('350px');
  const remove = vi.spyOn(viewport, 'removeEventListener');
  unmount();
  expect(remove).toHaveBeenCalledWith('resize', expect.any(Function));
  expect(remove).toHaveBeenCalledWith('scroll', expect.any(Function));
});
