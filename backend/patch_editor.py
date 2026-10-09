import re

with open('../frontend/src/features/portfolio/AdminProjectEditor.tsx', 'r') as f:
    content = f.read()

# 1. Update imports
content = content.replace("import { Button, Input, Upload, Form, message, Card, Space, Select } from 'antd';", "import { Button, Input, Upload, Form, message, Card, Space, Select, Modal, Divider } from 'antd';")

# 2. Add state
state_code = """  const [bodyHtml, setBodyHtml] = useState('');
  const [thumbnailUrl, setThumbnailUrl] = useState('');
  const [isVideoModalOpen, setIsVideoModalOpen] = useState(false);
  const [videoUrl, setVideoUrl] = useState('');
  const [videoSelection, setVideoSelection] = useState<any>(null);"""
content = content.replace("  const [bodyHtml, setBodyHtml] = useState('');\n  const [thumbnailUrl, setThumbnailUrl] = useState('');", state_code)

# 3. Replace videoHandler and add new handlers
old_handler = """  const videoHandler = () => {
    const url = prompt('Enter video URL (e.g. YouTube, Vimeo), or leave blank and click OK to upload a video file from your computer:');
    if (url) {
      const editor = quillRef.current?.getEditor();
      if (editor) {
        const range = editor.getSelection();
        let embedUrl = url;
        if (url.includes('youtube.com/watch?v=')) {
          const videoId = new URL(url).searchParams.get('v');
          embedUrl = `https://www.youtube.com/embed/${videoId}`;
        } else if (url.includes('youtu.be/')) {
          const videoId = url.split('youtu.be/')[1].split('?')[0];
          embedUrl = `https://www.youtube.com/embed/${videoId}`;
        } else if (url.includes('drive.google.com/file/d/')) {
          const match = url.match(/\\/d\\/([a-zA-Z0-9_-]+)/);
          if (match) {
            embedUrl = `https://drive.google.com/file/d/${match[1]}/preview`;
          }
        }
        editor.insertEmbed(range ? range.index : 0, 'video', embedUrl);
      }
      return;
    }
    if (url === null) return;

    const input = document.createElement('input');
    input.setAttribute('type', 'file');
    input.setAttribute('accept', 'video/*');
    input.click();

    input.onchange = async () => {
      const file = input.files ? input.files[0] : null;
      if (!file) return;

      const formData = new FormData();
      formData.append('file', file);

      try {
        const res = await fetch('/api/upload', {
          method: 'POST',
          body: formData
        });
        const data = await res.json();
        
        const editor = quillRef.current?.getEditor();
        if (editor) {
          const range = editor.getSelection();
          editor.clipboard.dangerouslyPasteHTML(range ? range.index : 0, `<br/><video controls src="${data.url}" style="max-width: 100%; border-radius: 8px;"></video><br/>`);
        }
      } catch (err) {
        message.error('Video upload failed');
      }
    };
  };"""

new_handler = """  const videoHandler = () => {
    const editor = quillRef.current?.getEditor();
    if (editor) {
      setVideoSelection(editor.getSelection());
    }
    setIsVideoModalOpen(true);
  };

  const handleVideoUrlSubmit = () => {
    if (!videoUrl) return;
    const editor = quillRef.current?.getEditor();
    if (editor) {
      let embedUrl = videoUrl;
      if (videoUrl.includes('youtube.com/watch?v=')) {
        const videoId = new URL(videoUrl).searchParams.get('v');
        embedUrl = `https://www.youtube.com/embed/${videoId}`;
      } else if (videoUrl.includes('youtu.be/')) {
        const videoId = videoUrl.split('youtu.be/')[1].split('?')[0];
        embedUrl = `https://www.youtube.com/embed/${videoId}`;
      } else if (videoUrl.includes('drive.google.com/file/d/')) {
        const match = videoUrl.match(/\\/d\\/([a-zA-Z0-9_-]+)/);
        if (match) {
          embedUrl = `https://drive.google.com/file/d/${match[1]}/preview`;
        }
      }
      editor.insertEmbed(videoSelection ? videoSelection.index : 0, 'video', embedUrl);
    }
    setIsVideoModalOpen(false);
    setVideoUrl('');
  };

  const handleVideoFileUpload = () => {
    setIsVideoModalOpen(false);
    const input = document.createElement('input');
    input.setAttribute('type', 'file');
    input.setAttribute('accept', 'video/*');
    input.click();

    input.onchange = async () => {
      const file = input.files ? input.files[0] : null;
      if (!file) return;

      const formData = new FormData();
      formData.append('file', file);

      try {
        const res = await fetch('/api/upload', {
          method: 'POST',
          body: formData
        });
        const data = await res.json();
        
        const editor = quillRef.current?.getEditor();
        if (editor) {
          editor.clipboard.dangerouslyPasteHTML(videoSelection ? videoSelection.index : 0, `<br/><video controls src="${data.url}" style="max-width: 100%; border-radius: 8px;"></video><br/>`);
        }
      } catch (err) {
        message.error('Video upload failed');
      }
    };
  };"""

content = content.replace(old_handler, new_handler)

# 4. Add modal HTML
modal_html = """
      <Modal title="Insert Video" open={isVideoModalOpen} onCancel={() => setIsVideoModalOpen(false)} footer={null}>
        <p>Paste a YouTube, Vimeo, or Google Drive URL:</p>
        <Space.Compact style={{ width: '100%' }}>
          <Input placeholder="https://..." value={videoUrl} onChange={e => setVideoUrl(e.target.value)} onPressEnter={handleVideoUrlSubmit} />
          <Button type="primary" onClick={handleVideoUrlSubmit}>Insert Link</Button>
        </Space.Compact>
        <Divider>OR</Divider>
        <Button block icon={<UploadOutlined />} onClick={handleVideoFileUpload}>
          Upload Video File (.mp4, .webm)
        </Button>
      </Modal>
    </Card>"""
content = content.replace("    </Card>", modal_html)

with open('../frontend/src/features/portfolio/AdminProjectEditor.tsx', 'w') as f:
    f.write(content)
