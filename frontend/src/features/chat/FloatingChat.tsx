import { useEffect, useRef, useState } from 'react';
import { Button } from 'antd';
import { MessageOutlined, CloseOutlined } from '@ant-design/icons';
import type { Health } from '../../shared/api/client';
import { ChatPanel } from './ChatPanel';
import './FloatingChat.css';

const HINT_KEY = 'portfolio-chat-hint-dismissed';
const readHintDismissed = () => { try { return sessionStorage.getItem(HINT_KEY) === '1'; } catch { return false; } };

export function FloatingChat({ projectId, health, onRefresh, onFilter, isOpen, setIsOpen, docked = false }: {
  projectId: string | null; health: Health | null; onRefresh: () => void;
  onFilter?: (tech: string[] | null) => void; isOpen: boolean; setIsOpen: (open: boolean) => void; docked?: boolean;
}) {
  const wrapper = useRef<HTMLDivElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  // The closed button alone is easy to miss, so a short label points to it until it is used or dismissed.
  const [hintDismissed, setHintDismissed] = useState(() => readHintDismissed());
  const dismissHint = () => { setHintDismissed(true); try { sessionStorage.setItem(HINT_KEY, '1'); } catch { /* storage may be blocked */ } };
  useEffect(() => { if (isOpen) dismissHint(); }, [isOpen]);
  // The label floats over the page, so it steps aside while the visitor is reading further down.
  const [scrolledAway, setScrolledAway] = useState(false);
  useEffect(() => {
    // The page scrolls on <body> (html and body both clip overflow-x), so read both and listen in the capture phase.
    const update = () => setScrolledAway(Math.max(window.scrollY, document.body.scrollTop) > 160);
    update();
    document.addEventListener('scroll', update, { passive: true, capture: true });
    return () => document.removeEventListener('scroll', update, { capture: true });
  }, []);

  // Browser chrome and the keyboard can shrink the visual viewport separately.
  useEffect(() => {
    const viewport = window.visualViewport;
    const update = () => {
      const height = viewport?.height ?? window.innerHeight;
      const bottom = Math.max(0, window.innerHeight - height - (viewport?.offsetTop ?? 0));
      wrapper.current?.style.setProperty('--chat-viewport-height', `${height}px`);
      wrapper.current?.style.setProperty('--chat-viewport-bottom', `${bottom}px`);
      if (wrapper.current) wrapper.current.dataset.compact = String(height < 500);
    };
    update();
    viewport?.addEventListener('resize', update);
    viewport?.addEventListener('scroll', update);
    window.addEventListener('resize', update);
    return () => {
      viewport?.removeEventListener('resize', update);
      viewport?.removeEventListener('scroll', update);
      window.removeEventListener('resize', update);
    };
  }, []);

  const close = () => { setIsOpen(false); requestAnimationFrame(() => toggle.current?.focus()); };

  return (
    <div ref={wrapper} className={`floating-chat-wrapper${isOpen ? ' is-open' : ''}${docked ? ' is-docked' : ''}`}
      onKeyDown={event => { if (isOpen && event.key === 'Escape') { event.stopPropagation(); close(); } }}>
      {isOpen && (
        <div id="portfolio-assistant" className="floating-chat-container" role="region" aria-labelledby="portfolio-assistant-title">
          <div className="floating-chat-header">
            <h3 id="portfolio-assistant-title"><MessageOutlined aria-hidden="true" /> Portfolio Assistant <span>AI</span></h3>
            <Button type="text" aria-label="Close Portfolio Assistant" icon={<CloseOutlined />} onClick={close} />
          </div>
          <div className="floating-chat-body">
            <ChatPanel key={projectId || 'home'} projectId={projectId} health={health} onRefresh={onRefresh} onFilter={onFilter} />
          </div>
        </div>
      )}
      {!isOpen && !hintDismissed && !scrolledAway && (
        <div className="floating-chat-hint">
          <button type="button" className="floating-chat-hint-text" onClick={() => setIsOpen(true)}>Ask the AI about Binh&rsquo;s work</button>
          <button type="button" className="floating-chat-hint-close" aria-label="Dismiss chat hint" onClick={dismissHint}><CloseOutlined aria-hidden="true" /></button>
        </div>
      )}
      <Button ref={toggle} className="floating-chat-toggle" type="primary" size="large"
        aria-label={isOpen ? 'Close Portfolio Assistant' : 'Open Portfolio Assistant'}
        title={isOpen ? 'Close AI chat' : "Ask the AI about Binh's work"}
        aria-expanded={isOpen} aria-controls={isOpen ? 'portfolio-assistant' : undefined}
        icon={isOpen ? <CloseOutlined /> : <MessageOutlined />}
        onClick={() => setIsOpen(!isOpen)} />
    </div>
  );
}
