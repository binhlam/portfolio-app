import { useState, useEffect, useRef, useMemo } from 'react';
import { Alert, Button, Input, Upload, Form, message, Card, Space, Select, Modal, Divider, Switch } from 'antd';
import { UploadOutlined } from '@ant-design/icons';
import type { Project } from '../../shared/api/client';
import { useParams, useNavigate } from 'react-router-dom';
import _ReactQuill from 'react-quill-new';
import 'react-quill-new/dist/quill.snow.css';

const ReactQuill = _ReactQuill as unknown as any; // hack for vite CJS interop if needed
const QuillComponent = ReactQuill.default ? ReactQuill.default : ReactQuill;

// Quill 2.0.3 getSemanticHTML() writes every space as &nbsp;; store ordinary spaces instead.
const toStoredHtml = (html: string) => html.replaceAll('&nbsp;', ' ');
// Quill has no table module here, so loading a table into it flattens the table.
const containsTable = (html: string) => /<table[\s>]/i.test(html);

export function AdminProjectEditor({ onProjectSaved }: { onProjectSaved?: (project: Project) => void }) {
  const { id } = useParams();
  const isNew = !id || id === 'new';
  const navigate = useNavigate();
  const quillRef = useRef<any>(null);
  const [form] = Form.useForm();
  
  // editorHtml is what Quill shows. storedBodyHtml is body_html exactly as loaded; it is sent
  // back unchanged unless the user really edits the body (editedBodyHtml !== null).
  const [editorHtml, setEditorHtml] = useState('');
  const [storedBodyHtml, setStoredBodyHtml] = useState('');
  const [editedBodyHtml, setEditedBodyHtml] = useState<string | null>(null);
  const bodyLocked = containsTable(storedBodyHtml);
  const [articleData, setArticleData] = useState<{revision:number;contributions:string[];sections:Project["sections"];evidence:Project["evidence"];limitations:string[]}>({ revision:0,contributions: [], sections: [], evidence: [], limitations: [] });
  const [refresh,setRefresh]=useState(0);
  useEffect(()=>{const handler=()=>setRefresh(v=>v+1);window.addEventListener('portfolio:projects-updated',handler);return()=>window.removeEventListener('portfolio:projects-updated',handler);},[]);
  const [thumbnailUrl, setThumbnailUrl] = useState('');
  const [isVideoModalOpen, setIsVideoModalOpen] = useState(false);
  const [videoUrl, setVideoUrl] = useState('');
  const [videoSelection, setVideoSelection] = useState<any>(null);

  useEffect(() => {
    if (!isNew && id) {
      fetch(`/api/projects/${id}`)
        .then(res => res.json())
        .then(data => {
          form.setFieldsValue({
            id: data.id,
            title: data.title,
            summary: data.summary,
            year: data.year,
            context: data.context,
            project_type: data.project_type || 'Academic project',
            status: data.status || 'published',
            archive: data.archive ?? false,
            technologies: (data.technologies || []).join(', '),
          });
          
          let html = data.body_html || '';
          if (!html && (data.sections?.length > 0 || data.contributions?.length > 0)) {
            if (data.contributions?.length > 0) {
              html += `<h3>My Contribution</h3><ul>` + data.contributions.map((c: string) => `<li>${c}</li>`).join('') + `</ul>`;
            }
            if (data.sections?.length > 0) {
              html += data.sections.map((sec: any) => `<h2>${sec.heading}</h2>` + sec.paragraphs.map((p: string) => `<p>${p}</p>`).join('')).join('');
            }
          }
          
          setArticleData({ revision: data.revision, contributions: data.contributions || [], sections: data.sections || [], evidence: data.evidence || [], limitations: data.limitations || [] });
          setStoredBodyHtml(data.body_html || '');
          setEditedBodyHtml(null);
          setEditorHtml(html);
          setThumbnailUrl(data.thumbnail || '');
        });
    }
  }, [id, isNew, form,refresh]);

  const imageHandler = () => {
    const input = document.createElement('input');
    input.setAttribute('type', 'file');
    input.setAttribute('accept', 'image/*');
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
          editor.insertEmbed(range ? range.index : 0, 'image', data.url, 'user');
        }
      } catch (err) {
        message.error('Image upload failed');
      }
    };
  };

  const videoHandler = () => {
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
        const match = videoUrl.match(/\/d\/([a-zA-Z0-9_-]+)/);
        if (match) {
          embedUrl = `https://drive.google.com/file/d/${match[1]}/preview`;
        }
      }
      editor.insertEmbed(videoSelection ? videoSelection.index : 0, 'video', embedUrl, 'user');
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
          editor.clipboard.dangerouslyPasteHTML(videoSelection ? videoSelection.index : 0, `<br/><video controls src="${data.url}" style="max-width: 100%; border-radius: 8px;"></video><br/>`, 'user');
        }
      } catch (err) {
        message.error('Video upload failed');
      }
    };
  };

  const modules = useMemo(() => ({
    toolbar: {
      container: [
        [{ 'header': [1, 2, 3, false] }],
        ['bold', 'italic', 'underline', 'strike', 'blockquote'],
        [{'list': 'ordered'}, {'list': 'bullet'}],
        ['link', 'image', 'video'],
        ['clean']
      ],
      handlers: {
        image: imageHandler,
        video: videoHandler
      }
    }
  }), []);

  const onBodyChange = (html: string, _delta: unknown, source: string) => {
    setEditorHtml(html);
    // Quill also fires on load and on programmatic updates (source 'api'); only a user edit
    // makes the body dirty. Once dirty, later changes are tracked too.
    if (bodyLocked) return;
    setEditedBodyHtml(prev => (source === 'user' || prev !== null ? toStoredHtml(html) : prev));
  };

  const onFinish = async (values: any) => {
    const payload = {
      ...values,
      id: isNew ? values.title.toLowerCase().replace(/[^a-z0-9]+/g, '-') : values.id,
      technologies: values.technologies ? values.technologies.split(',').map((s: string) => s.trim()) : [],
      thumbnail: thumbnailUrl,
      ...articleData,
      archive: values.archive ?? false,
      // Always send body_html: when it is missing, the backend rebuilds the body from sections.
      body_html: bodyLocked || editedBodyHtml === null ? storedBodyHtml : editedBodyHtml
    };

    try {
      const res = await fetch(`/api/projects/${payload.id}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({...payload, revision: articleData.revision})
      });
      if (!res.ok) {
        const errorData = await res.json().catch(() => ({}));
        throw new Error(errorData.detail?.[0]?.msg || 'Failed to save');
      }
      const saved: Project = await res.json();
      onProjectSaved?.(saved);
      message.success('Project saved!');
      navigate(`/projects/${payload.id}`);
    } catch (err: any) {
      message.error(err.message || 'Failed to save');
    }
  };

  const uploadProps = {
    customRequest: async (options: any) => {
      const { file, onSuccess, onError } = options;
      const formData = new FormData();
      formData.append('file', file);
      try {
        const res = await fetch('/api/upload', { method: 'POST', body: formData });
        const data = await res.json();
        setThumbnailUrl(data.url);
        onSuccess(data);
      } catch (err) {
        onError(err);
      }
    },
    showUploadList: false
  };

  return (
    <Card className="admin-post-editor" title={isNew ? "Create New Post" : "Edit Post"} style={{ maxWidth: 1000, margin: '0 auto' }}>
      <Form form={form} layout="vertical" onFinish={onFinish} initialValues={{ status: 'draft', archive: false }}>
        {!isNew && <Form.Item name="id" hidden><Input /></Form.Item>}
        
        <Form.Item name="title" label="Topic / Title" rules={[{ required: true }]}>
          <Input size="large" placeholder="Enter post title..." />
        </Form.Item>

        <Form.Item label="Thumbnail">
          <Upload {...uploadProps}>
            <Button icon={<UploadOutlined />}>Click to Upload Thumbnail</Button>
          </Upload>
          {thumbnailUrl && <img src={thumbnailUrl} alt="Thumbnail" style={{ marginTop: 10, maxHeight: 150, display: 'block' }} />}
        </Form.Item>

        <Space className="admin-project-metadata" style={{ width: '100%', marginBottom: 16 }}>
          <Form.Item name="year" label="Year" style={{ width: 120 }}>
            <Input placeholder="e.g. 2024" />
          </Form.Item>
          <Form.Item name="project_type" label="Project Type" style={{ width: 200 }}>
            <Select 
              options={[
                { value: 'Academic project', label: 'Academic project' }, 
                { value: 'Professional project', label: 'Professional project' },
                { value: 'Personal project', label: 'Personal project' }
              ]} 
              placeholder="Select project type" 
            />
          </Form.Item>
          <Form.Item name="status" label="Status" style={{ width: 150 }}>
            <Select options={[{ value: 'draft', label: 'Draft' }, { value: 'published', label: 'Published' }]} />
          </Form.Item>
          <Form.Item name="technologies" label="Technologies (comma separated)" style={{ width: 300 }}>
            <Input />
          </Form.Item>
        </Space>

        <Form.Item name="archive" label="Archive post" valuePropName="checked" extra="Archived posts stay saved and are hidden from the public project list.">
          <Switch checkedChildren="Archived" unCheckedChildren="Active" />
        </Form.Item>

        <Form.Item name="summary" label="Summary (Short description)">
          <Input.TextArea rows={2} />
        </Form.Item>
        
        <Form.Item name="context" label="Context (Background)">
          <Input.TextArea rows={2} />
        </Form.Item>

        <Form.Item label="Body Content">
          {bodyLocked && (
            <Alert
              type="warning"
              showIcon
              style={{ marginBottom: 12 }}
              message="Body editing is disabled for this post"
              description="The body contains an HTML table, which this editor cannot preserve. Saving keeps the stored body unchanged; the preview below may not show the tables correctly."
            />
          )}
          <div style={{ background: '#fff' }}>
            <QuillComponent 
              ref={quillRef}
              theme="snow" 
              value={editorHtml} 
              onChange={onBodyChange}
              readOnly={bodyLocked}
              modules={modules}
              style={{ height: '600px', marginBottom: '60px' }}
            />
          </div>
        </Form.Item>

        <Form.Item style={{ marginTop: 40, textAlign: 'right' }}>
          <Space>
            <Button onClick={() => navigate('/admin')}>Cancel</Button>
            <Button type="primary" htmlType="submit" size="large">Save Post</Button>
          </Space>
        </Form.Item>
      </Form>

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
    </Card>
  );
}
