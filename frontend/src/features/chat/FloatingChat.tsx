
import { Button } from 'antd';
import { MessageOutlined, CloseOutlined } from '@ant-design/icons';
import { ChatPanel } from './ChatPanel';

import './FloatingChat.css';

export function FloatingChat({ projectId, health, onRefresh, onFilter, isOpen, setIsOpen }: { projectId: string | null; health: any; onRefresh: () => void; onFilter?: (tech: string[] | null) => void; isOpen: boolean; setIsOpen: (o: boolean) => void; }) {

  return (
    <div className="floating-chat-wrapper">
      {isOpen && (
        <div className="floating-chat-container">
          <div className="floating-chat-header">
            <h3>Portfolio Assistant</h3>
            <Button type="text" icon={<CloseOutlined />} onClick={() => setIsOpen(false)} />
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
        icon={isOpen ? <CloseOutlined /> : <MessageOutlined />} 
        onClick={() => setIsOpen(!isOpen)} 
      />
    </div>
  );
}
