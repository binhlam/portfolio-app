import { useEffect, useRef } from 'react';
import { Button } from 'antd';
import { MessageOutlined, CloseOutlined } from '@ant-design/icons';
import type { Health } from '../../shared/api/client';
import { ChatPanel } from './ChatPanel';
import './FloatingChat.css';

export function FloatingChat({ projectId, health, onRefresh, onFilter, isOpen, setIsOpen }: {
  projectId: string | null; health: Health | null; onRefresh: () => void;
  onFilter?: (tech: string[] | null) => void; isOpen: boolean; setIsOpen: (open: boolean) => void;
}) {
  const wrapper = useRef<HTMLDivElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);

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
    <div ref={wrapper} className={`floating-chat-wrapper${isOpen ? ' is-open' : ''}`}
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
      <Button ref={toggle} className="floating-chat-toggle" type="primary" size="large"
        aria-label={isOpen ? 'Close Portfolio Assistant' : 'Open Portfolio Assistant'}
        title={isOpen ? 'Close AI chat' : 'Ask the AI about my work'}
        aria-expanded={isOpen} aria-controls={isOpen ? 'portfolio-assistant' : undefined}
        icon={isOpen ? <CloseOutlined /> : <MessageOutlined />}
        onClick={() => setIsOpen(!isOpen)}>
        {!isOpen && <span className="floating-chat-label">AI chat</span>}
      </Button>
    </div>
  );
}
