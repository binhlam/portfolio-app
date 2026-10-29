
import { Button } from 'antd';
import { PlusOutlined, CloseOutlined } from '@ant-design/icons';
import { ChatPanel } from './ChatPanel';

import './FloatingChat.css';

export function FloatingChat({ projectId, health, onRefresh, onFilter, isOpen, setIsOpen }: { projectId: string | null; health: any; onRefresh: () => void; onFilter?: (tech: string[] | null) => void; isOpen: boolean; setIsOpen: (o: boolean) => void; }) {

  return (
    <div className="floating-chat-wrapper">
      {isOpen && (
        <div id="portfolio-assistant" className="floating-chat-container">
          <div className="floating-chat-header">
            <h3>Portfolio Assistant</h3>
            <Button type="text" aria-label="Close Portfolio Assistant" icon={<CloseOutlined />} onClick={() => setIsOpen(false)} />
          </div>
          <div className="floating-chat-body">
            <ChatPanel key={projectId || "home"} projectId={projectId} health={health} onRefresh={onRefresh} onFilter={onFilter} />
          </div>
        </div>
      )}
      <Button 
        className="floating-chat-toggle" 
        type="primary" 
        shape="circle" 
        size="large"
        aria-label={isOpen ? 'Close Portfolio Assistant' : 'Open Portfolio Assistant'}
        aria-expanded={isOpen}
        aria-controls={isOpen ? 'portfolio-assistant' : undefined}
        icon={isOpen ? <CloseOutlined /> : <PlusOutlined />}
        onClick={() => setIsOpen(!isOpen)} 
      />
    </div>
  );
}
