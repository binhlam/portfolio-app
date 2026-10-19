import { useEffect, useState } from 'react';
import { Form, Input, Button, message, Upload, Row, Col, Card, Select, Space } from 'antd';
import { UploadOutlined, ArrowLeftOutlined, SaveOutlined, FilePdfOutlined, PlusOutlined, DeleteOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';

export function AdminProfileEditor() {
  const [form] = Form.useForm();
  const [revision,setRevision]=useState(0);
  const [refresh,setRefresh]=useState(0);
  useEffect(()=>{const handler=()=>setRefresh(v=>v+1);window.addEventListener('portfolio:admin-updated',handler);return()=>window.removeEventListener('portfolio:admin-updated',handler);},[]);
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);
  const [parsing, setParsing] = useState(false);
  const [photoBase64, setPhotoBase64] = useState<string | null>(null);

  useEffect(() => {
    fetch('/api/analytics/profile')
      .then(res => res.json())
      .then(data => {
        setRevision(data.revision || 0);
        form.setFieldsValue({
          ...data,
          body: data.body ? data.body.join('\n\n') : '',
        });
        if (data.photo_base64) {
          setPhotoBase64(data.photo_base64);
        }
      });
  }, [form,refresh]);

  const onFinish = async (values: any) => {
    setLoading(true);
    try {
      const payload = {
        ...values,
        revision,
        body: values.body ? values.body.split('\n\n') : [],
        experience: values.experience || [],
        education: values.education || [],
        tech_stack: values.tech_stack || [],
        photo_base64: photoBase64
      };

      const res = await fetch('/api/analytics/profile', {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${localStorage.getItem('admin-token')}`
        },
        body: JSON.stringify(payload)
      });
      
      if (res.ok) {
        const saved=await res.json();setRevision(saved.revision);
        message.success('Profile updated successfully');
      } else {
        message.error('Failed to update profile');
      }
    } catch (e) {
      message.error('Error saving profile');
    }
    setLoading(false);
  };

  const handleUploadPhoto = (file: File) => {
    const reader = new FileReader();
    reader.onload = () => {
      setPhotoBase64(reader.result as string);
    };
    reader.readAsDataURL(file);
    return false; // Prevent auto upload
  };

  const handleParseCV = async (file: File) => {
    if (file.type !== 'application/pdf') {
      message.error('Please upload a PDF file.');
      return false;
    }

    setParsing(true);
    const formData = new FormData();
    formData.append('file', file);

    try {
      const res = await fetch('/api/analytics/parse-cv', {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('admin-token')}`
        },
        body: formData
      });

      if (!res.ok) {
        throw new Error('Failed to parse CV');
      }

      const data = await res.json();
      
      // Update form with parsed data
      form.setFieldsValue({
        name: data.name || form.getFieldValue('name'),
        title: data.title || form.getFieldValue('title'),
        email: data.email || form.getFieldValue('email'),
        phone: data.phone || form.getFieldValue('phone'),
        linkedin: data.linkedin || form.getFieldValue('linkedin'),
        github: data.github || form.getFieldValue('github'),
        experience: data.experience || form.getFieldValue('experience'),
        education: data.education || form.getFieldValue('education'),
        tech_stack: data.tech_stack || form.getFieldValue('tech_stack'),
      });
      message.success('CV parsed and fields populated!');
    } catch (e) {
      message.error('Error parsing CV');
    } finally {
      setParsing(false);
    }

    return false; // Prevent default upload
  };

  return (
    <div className="admin-profile-editor" style={{ maxWidth: '1200px', width: '100%', margin: '40px auto', padding: '0 24px' }}>
      <div className="admin-profile-toolbar" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '40px' }}>
        <Button 
          type="link" 
          icon={<ArrowLeftOutlined />} 
          onClick={() => navigate('/admin')}
          style={{ paddingLeft: 0, fontSize: '16px' }}
        >
          Back to Admin
        </Button>
        <Space>
          <Upload beforeUpload={handleParseCV} showUploadList={false} accept=".pdf">
            <Button icon={<FilePdfOutlined />} loading={parsing} size="large">
              Upload CV & Auto-fill
            </Button>
          </Upload>
          <Button 
            type="primary" 
            icon={<SaveOutlined />}
            onClick={() => form.submit()} 
            loading={loading} 
            size="large"
          >
            Save Profile
          </Button>
        </Space>
      </div>
      
      <Form form={form} layout="vertical" onFinish={onFinish} className="about-page" style={{ padding: 0 }}>
        <Row gutter={[64, 48]}>
          {/* Left Column: Photo & Intro */}
          <Col xs={24} md={10}>
            <div style={{ marginBottom: '24px', display: 'flex', flexDirection: 'column', gap: '12px' }}>
              <img 
                src={photoBase64 || "/profile.jpg"} 
                alt="Profile" 
                style={{ width: '100%', maxWidth: '300px', borderRadius: '16px', objectFit: 'cover', boxShadow: '0 4px 12px rgba(0,0,0,0.08)' }} 
              />
              <Upload beforeUpload={handleUploadPhoto} showUploadList={false} accept="image/*">
                <Button icon={<UploadOutlined />} style={{ width: '100%', maxWidth: '300px' }}>Change Photo</Button>
              </Upload>
            </div>
            
            <p className="eyebrow" style={{ marginTop: '32px' }}>ABOUT</p>
            <Form.Item name="name" style={{ marginBottom: '12px' }}>
              <Input size="large" placeholder="Full Name" style={{ fontSize: '28px', fontWeight: 500, padding: '4px 12px' }} />
            </Form.Item>
            
            <Form.Item name="title" style={{ marginBottom: '24px' }}>
              <Input size="large" placeholder="Professional Title" style={{ fontSize: '18px', color: '#666' }} />
            </Form.Item>
            
            <Form.Item name="body" label={<span style={{ fontWeight: 600 }}>About Me</span>} style={{ marginBottom: '32px' }}>
              <Input.TextArea rows={8} placeholder="Paragraphs separated by blank line" style={{ fontSize: '15px' }} />
            </Form.Item>
            
            <div style={{ padding: '20px', background: '#f8f9fa', borderRadius: '12px', border: '1px solid #eee' }}>
              <h3 style={{ fontSize: '14px', textTransform: 'uppercase', marginBottom: '16px', color: '#555' }}>Social Links</h3>

              <Form.Item name="email" label="Email" style={{ marginBottom: '12px' }}>
                <Input />
              </Form.Item>
              <Form.Item name="phone" label="Phone" style={{ marginBottom: '12px' }}>
                <Input placeholder="e.g. +84 123 456 789" />
              </Form.Item>
              <Form.Item name="linkedin" label="LinkedIn URL" style={{ marginBottom: '12px' }}>
                <Input />
              </Form.Item>
              <Form.Item name="github" label="GitHub URL" style={{ marginBottom: 0 }}>
                <Input />
              </Form.Item>
            </div>
          </Col>

          {/* Right Column: Experience, Education, Tech Stack */}
          <Col xs={24} md={14}>
            <div className="about-section">
              <h2 style={{ fontSize: '14px', textTransform: 'uppercase', letterSpacing: '1px', color: '#666', borderBottom: '1px solid #eaeaea', paddingBottom: '8px', marginBottom: '24px' }}>
                Experience
              </h2>
              <Form.List name="experience">
                {(fields, { add, remove }) => (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '16px', marginBottom: '40px' }}>
                    {fields.map(({ key, name, ...restField }) => (
                      <Card key={key} size="small" extra={<Button type="text" danger icon={<DeleteOutlined />} onClick={() => remove(name)} />}>
                        <Row gutter={16}>
                          <Col xs={24} sm={12}>
                            <Form.Item {...restField} name={[name, 'period']} label="Period" style={{ marginBottom: '12px' }}>
                              <Input placeholder="e.g. 08/2024 - PRESENT" />
                            </Form.Item>
                          </Col>
                          <Col xs={24} sm={12}>
                            <Form.Item {...restField} name={[name, 'company']} label="Company" style={{ marginBottom: '12px' }}>
                              <Input placeholder="Company Name" />
                            </Form.Item>
                          </Col>
                        </Row>
                        <Row gutter={16}>
                          <Col xs={24} sm={12}>
                            <Form.Item {...restField} name={[name, 'role']} label="Role" style={{ marginBottom: '12px' }}>
                              <Input placeholder="Job Title" />
                            </Form.Item>
                          </Col>
                          <Col xs={24} sm={12}>
                            <Form.Item {...restField} name={[name, 'location']} label="Location" style={{ marginBottom: '12px' }}>
                              <Input placeholder="e.g. Ho Chi Minh City, Vietnam" />
                            </Form.Item>
                          </Col>
                        </Row>
                        
                      </Card>
                    ))}
                    <Button type="dashed" onClick={() => add()} block icon={<PlusOutlined />}>
                      Add Experience Block
                    </Button>
                  </div>
                )}
              </Form.List>
            </div>

            <div className="about-section">
              <h2 style={{ fontSize: '14px', textTransform: 'uppercase', letterSpacing: '1px', color: '#666', borderBottom: '1px solid #eaeaea', paddingBottom: '8px', marginBottom: '24px' }}>
                Education
              </h2>
              <Form.List name="education">
                {(fields, { add, remove }) => (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '16px', marginBottom: '40px' }}>
                    {fields.map(({ key, name, ...restField }) => (
                      <Card key={key} size="small" extra={<Button type="text" danger icon={<DeleteOutlined />} onClick={() => remove(name)} />}>
                        <Row gutter={16}>
                          <Col xs={24} sm={12}>
                            <Form.Item {...restField} name={[name, 'period']} label="Period" style={{ marginBottom: '12px' }}>
                              <Input placeholder="e.g. 2024 - Present" />
                            </Form.Item>
                          </Col>
                          <Col xs={24} sm={12}>
                            <Form.Item {...restField} name={[name, 'degree']} label="Degree" style={{ marginBottom: '12px' }}>
                              <Input placeholder="M.Sc. Software Engineering" />
                            </Form.Item>
                          </Col>
                        </Row>
                        <Row gutter={16}>
                          <Col xs={24} sm={12}>
                            <Form.Item {...restField} name={[name, 'institution']} label="Institution" style={{ marginBottom: '12px' }}>
                              <Input placeholder="University Name" />
                            </Form.Item>
                          </Col>
                          <Col xs={24} sm={12}>
                            <Form.Item {...restField} name={[name, 'location']} label="Location" style={{ marginBottom: '12px' }}>
                              <Input placeholder="e.g. Heilbronn, Germany" />
                            </Form.Item>
                          </Col>
                        </Row>
                        <Form.Item {...restField} name={[name, 'details']} label="Details" style={{ marginBottom: '12px' }}>
                          <Input.TextArea rows={2} placeholder="GPA, Scholarships..." />
                        </Form.Item>
                        <Form.Item
                          {...restField}
                          name={[name, 'achievement']}
                          label="Achievement (optional)"
                          style={{ marginBottom: 0 }}
                          extra={<span style={{ fontSize: 12, color: '#999' }}>Only displayed publicly when filled in.</span>}
                        >
                          <Input placeholder="e.g. Graduated with Distinction, Dean's List" />
                        </Form.Item>
                      </Card>
                    ))}
                    <Button type="dashed" onClick={() => add()} block icon={<PlusOutlined />}>
                      Add Education Block
                    </Button>
                  </div>
                )}
              </Form.List>
            </div>

            <div className="about-section">
              <h2 style={{ fontSize: '14px', textTransform: 'uppercase', letterSpacing: '1px', color: '#666', borderBottom: '1px solid #eaeaea', paddingBottom: '8px', marginBottom: '24px' }}>
                Tech Stack & Skills
              </h2>
              <Form.List name="tech_stack">
                {(fields, { add, remove }) => (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '16px', marginBottom: '40px' }}>
                    {fields.map(({ key, name, ...restField }) => (
                      <Card key={key} size="small" extra={<Button type="text" danger icon={<DeleteOutlined />} onClick={() => remove(name)} />}>
                        <Form.Item {...restField} name={[name, 'category']} label="Category Name" style={{ marginBottom: '12px' }}>
                          <Input placeholder="e.g. Programming, Databases" />
                        </Form.Item>
                        <Form.Item {...restField} name={[name, 'items']} label="Tags (Type and press Enter)" style={{ marginBottom: 0 }}>
                          <Select mode="tags" style={{ width: '100%' }} placeholder="e.g. Python, React" />
                        </Form.Item>
                      </Card>
                    ))}
                    <Button type="dashed" onClick={() => add()} block icon={<PlusOutlined />}>
                      Add Tech Stack Category
                    </Button>
                  </div>
                )}
              </Form.List>
            </div>
          </Col>
        </Row>
      </Form>
    </div>
  );
}
