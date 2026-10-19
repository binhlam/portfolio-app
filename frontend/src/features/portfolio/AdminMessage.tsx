import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

/** Agent output is untrusted Markdown; raw HTML and remote images stay disabled. */
export function AdminMessage({ text }: { text: string }) {
  return <div className="admin-message-content">
    <Markdown remarkPlugins={[remarkGfm]} skipHtml disallowedElements={['img', 'input']}
      components={{ a: ({ href, children }) => href
        ? <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>
        : <span>{children}</span> }}>
      {text}
    </Markdown>
  </div>;
}
