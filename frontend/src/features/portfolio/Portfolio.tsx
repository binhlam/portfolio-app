import { VisitorChatHistory } from "./VisitorChatHistory";
import { useLiveProject } from "./useLiveProject";
import { sanitizeArticleHtml } from "../../shared/api/articleHtml";
import { AdminResourcePage } from './AdminDashboard';
import { useEffect, useRef, useState } from 'react';
import { Alert, Avatar, Button, Dropdown, Skeleton, Space, Tag, Row, Col, message } from 'antd';
import { GoogleOAuthProvider, GoogleLogin } from '@react-oauth/google';
import { ArrowLeftOutlined, ArrowRightOutlined, AppstoreOutlined, DashboardOutlined, GithubOutlined, LinkedinOutlined, LogoutOutlined, MailOutlined, MessageOutlined, PhoneOutlined, UserOutlined } from '@ant-design/icons';
import { Link, NavLink, Navigate, Route, Routes, useLocation, useNavigate, useParams } from 'react-router-dom';
import { ProjectCard } from './ProjectCard';
import { StartHere } from './StartHere';
import { ArticleReader } from './ArticleReader';
import { request, type Health, type Project } from '../../shared/api/client';
import { AdminProjects } from './AdminProjects';
import { orderedProjects, projectCategories, categoryHeading } from '../../shared/api/projectOrder';
import { AdminProjectEditor } from './AdminProjectEditor';
import { AdminProfileEditor } from './AdminProfileEditor';
import { ErrorBoundary } from '../../ErrorBoundary';

const SITE_DESCRIPTION = "Thai Binh Lam's portfolio: software architecture, backend integration, and applied AI workflows.";
const PROJECTS_DESCRIPTION = "Projects by Thai Binh Lam: Python backend services, system integration, data pipelines, and applied AI.";

// Each page describes itself to search engines; the static tag in index.html is the fallback.
function setMetaDescription(text: string) {
  document.querySelector('meta[name="description"]')?.setAttribute('content', text);
}

// ─── Home ─────────────────────────────────────────────────────────
export function Home({ projects }: { projects: Project[] }) {
  const [activeFilter, setActiveFilter] = useState<string | null>(null);

  const visibleProjects = projects.filter(project => !project.archive);
  const projectTypes = Array.from(
    new Set(visibleProjects.map(p => p.project_type || 'Academic project'))
  ).sort((a, b) => {
    const rank = (type: string) => {
      const index = projectCategories.indexOf(type);
      return index === -1 ? projectCategories.length : index;
    };
    return rank(a) - rank(b) || a.localeCompare(b);
  });

  const filteredProjects = activeFilter 
    ? visibleProjects.filter(p => (p.project_type || 'Academic project') === activeFilter)
    : visibleProjects;

  return <>
    <header className="page-heading"><p className="eyebrow">THAI BINH LAM / PORTFOLIO</p><h1>Projects</h1>
      <p>Software architecture, backend integration,<br className="desktop-break" /> and the workflows that connect them.</p></header>
    
    {activeFilter === null && <StartHere projects={visibleProjects} />}

    {projectTypes.length > 0 && (
      <div className="project-filters" style={{ marginBottom: '24px', display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
        <Tag.CheckableTag 
          checked={activeFilter === null} 
          onChange={() => setActiveFilter(null)}
          style={{ padding: '4px 12px', fontSize: '14px', border: activeFilter === null ? '1px solid transparent' : '1px solid #d9d9d9', background: activeFilter === null ? '#000' : 'transparent', color: activeFilter === null ? '#fff' : 'inherit', borderRadius: '16px' }}
        >
          All
        </Tag.CheckableTag>
        {projectTypes.map(type => (
          <Tag.CheckableTag
            key={type}
            checked={activeFilter === type}
            onChange={() => setActiveFilter(type)}
            style={{ padding: '4px 12px', fontSize: '14px', border: activeFilter === type ? '1px solid transparent' : '1px solid #d9d9d9', background: activeFilter === type ? '#000' : 'transparent', color: activeFilter === type ? '#fff' : 'inherit', borderRadius: '16px' }}
          >
            {type}
          </Tag.CheckableTag>
        ))}
      </div>
    )}

    {projectTypes.map(type => {
      const categoryProjects = orderedProjects(filteredProjects.filter(project => (project.project_type || 'Academic project') === type));
      if (categoryProjects.length === 0) return null;
      const heading = categoryHeading(type);
      const headingId = `category-${encodeURIComponent(type)}`;
      return <section key={type} className="project-category-section" aria-labelledby={headingId}>
        <div className="section-rule">
          <h2 id={headingId}>{heading}</h2>
          <span className="muted">{categoryProjects.length} case {categoryProjects.length === 1 ? 'study' : 'studies'}</span>
        </div>
        <div className="project-grid">
          {categoryProjects.map(project => <ProjectCard key={project.id} project={project} />)}
        </div>
      </section>;
    })}
    {filteredProjects.length === 0 && <p className="empty-state">No case studies found for this category.</p>}
    <section className="home-note"><span className="small-label">BEHIND THE WORK</span><h2>From systems to practical questions.</h2>
      <p>My experience includes Python backend services, data integration, and workflow automation. I am interested in how software architecture makes these systems reliable.</p>
      <Link to="/about">A little about me <ArrowRightOutlined /></Link></section>
  </>;
}

// ─── Project Detail ───────────────────────────────────────────────
function ProjectDetail({ onAsk }: { onAsk: () => void }) {
  const { projectId } = useParams();
  const [attempt, setAttempt] = useState(0);
  const { project, error, updated } = useLiveProject(projectId, attempt);
  useEffect(()=>{const refresh=()=>setAttempt(v=>v+1);window.addEventListener('portfolio:projects-updated',refresh);return()=>window.removeEventListener('portfolio:projects-updated',refresh);},[]);
  useEffect(() => {
    if (!project) return;
    document.title = `${project.title} | Thai Binh Lam`;
    setMetaDescription(project.summary);
  }, [project]);

  if (error) return <Alert type="warning" title="This case study couldn't be loaded" description={error}
    action={<Space><Link to="/projects">All projects</Link><Button onClick={() => setAttempt(value => value + 1)}>Retry</Button></Space>} />;
  if (!project) return <Skeleton active paragraph={{ rows: 8 }} />;

  return <ArticleReader key={project.id} contentKey={project}>
    {updated && <div role="status" aria-live="polite" style={{ position: 'fixed', top: '50%', left: '50%', transform: 'translate(-50%, -50%)', width: 'max-content', maxWidth: 'calc(100vw - 32px)', boxSizing: 'border-box', zIndex: 2000, background: '#172b36', color: '#fff', padding: '16px 24px', borderRadius: 12, boxShadow: '0 6px 30px #0003', pointerEvents: 'none' }}>This article has been updated. You are reading the latest version.</div>}
    <Link to="/" className="back-link"><ArrowLeftOutlined /> All projects</Link>
    {project.thumbnail && <img className="case-study-cover" src={project.thumbnail} alt="" style={{ width: '100%', maxHeight: '400px', objectFit: 'contain', background: '#f1f5ef', borderRadius: '12px', marginBottom: '2rem' }} />}
    <header><p className="eyebrow">{project.project_type ? project.project_type.toUpperCase() : (project.context.includes('Academic') ? 'ACADEMIC PROJECT' : 'PROFESSIONAL EXPERIENCE')} / {project.year}</p><h1>{project.title}</h1><p className="case-summary">{project.summary}</p>
      <div className="case-byline"><Avatar size={40} src="/profile.jpg" alt="Thai Binh Lam" /><div><strong>Thai Binh Lam</strong><span>{project.context}</span></div>
      </div>
    </header>
    <div className="case-toolbar"><div>{project.technologies.map(technology => <Tag key={technology} bordered={false}>{technology}</Tag>)}</div>
      <Button type="text" icon={<MessageOutlined />} onClick={onAsk}>Ask about this project</Button></div>
    {/* A personal project is the author's own work as a whole, so only academic and professional projects show the box. */}
    {(project.project_type || 'Academic project') !== 'Personal project' && project.contributions.length > 0 && <section className="contribution-summary"><span className="small-label">MY CONTRIBUTION</span>
      <ul>{project.contributions.map(contribution => <li key={contribution}>{contribution}</li>)}</ul></section>}
    <div className="article-body">
      {project.body_html ? (
        <div dangerouslySetInnerHTML={{ __html: sanitizeArticleHtml(project.body_html) }} />
      ) : (
        project.sections.map(section => <section key={section.heading}><h2>{section.heading}</h2>{section.paragraphs.map(paragraph => <p key={paragraph}>{paragraph}</p>)}</section>)
      )}
    </div>
    <footer className="case-study-footer" aria-label="End of case study">
      <div><span className="small-label">END OF CASE STUDY</span><p>Thai Binh Lam</p></div>
      <Link to="/projects">All projects <ArrowRightOutlined /></Link>
    </footer>
  </ArticleReader>;
}

// ─── About ────────────────────────────────────────────────────────

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const [authenticated,setAuthenticated]=useState<boolean|null>(null);
  useEffect(()=>{let alive=true;fetch('/api/analytics/session',{credentials:'same-origin'}).then(r=>{if(alive)setAuthenticated(r.ok);}).catch(()=>{if(alive)setAuthenticated(false);});return()=>{alive=false;};},[]);
  if(authenticated===null)return <Skeleton active/>;
  if(!authenticated)return <Navigate to="/admin/login" replace/>;
  return children;
}

function About({ projects = [] }: { projects?: Project[] }) {
  const [profile, setProfile] = useState<any>(null);
  const [profileRefresh,setProfileRefresh]=useState(0);
  useEffect(()=>{const refresh=()=>setProfileRefresh(v=>v+1);window.addEventListener('portfolio:admin-updated',refresh);return()=>window.removeEventListener('portfolio:admin-updated',refresh);},[]);

  useEffect(() => {
    fetch('/api/analytics/profile')
      .then(res => res.json())
      .then(data => setProfile(data));
  }, [profileRefresh]);

  if (!profile) return <Skeleton active paragraph={{ rows: 10 }} />;

  return (
    <article className="about-page">
      <Row gutter={[48, 48]}>
        {/* Left Column: Photo & Intro */}
        <Col xs={24} md={10}>
          <div className="about-photo">
            <img 
              src={profile.photo_base64 || "/profile.jpg"} 
              alt={profile.name} 
            />
          </div>
          <p className="eyebrow">ABOUT</p>
          <h1 className="about-name">{profile.name}</h1>
          <p className="about-lead">{profile.title}</p>
          
          <div className="about-links">
            {profile.email && <a href={`mailto:${profile.email}`} className="about-social-link"><MailOutlined /> {profile.email}</a>}
            {profile.phone && <a href={`tel:${profile.phone.replace(/[^0-9+]/g, '')}`} className="about-social-link"><PhoneOutlined /> {profile.phone}</a>}
            {profile.linkedin && <a href={profile.linkedin} target="_blank" rel="noreferrer" className="about-social-link"><LinkedinOutlined /> LinkedIn</a>}
            {profile.github && <a href={profile.github} target="_blank" rel="noreferrer" className="about-social-link"><GithubOutlined /> GitHub</a>}
          </div>

          <div className="article-body about-introduction">
            {profile.body && profile.body.map((p: string, i: number) => (
              <p key={i}>{p}</p>
            ))}
          </div>
          <StartHere projects={projects} />
        </Col>

        {/* Right Column: Experience, Education, Tech Stack */}
        <Col xs={24} md={14}>
          <div className="about-section">
            <h2 style={{ fontSize: '14px', textTransform: 'uppercase', letterSpacing: '1px', color: '#666', borderBottom: '1px solid #eaeaea', paddingBottom: '8px', marginBottom: '24px' }}>
              Experience & Education
            </h2>
            
            {profile.experience && profile.experience.map((exp: any, i: number) => (
              <div className="timeline-item" key={`exp-${i}`}>
                <div className="timeline-date">{exp.period}</div>
                <div className="timeline-content">
                  <h3>{exp.role}</h3>
                  <p>{exp.company}</p>
                  {exp.location && <span className="muted">📍 {exp.location}</span>}
                </div>
              </div>
            ))}
            
            {profile.education && profile.education.map((edu: any, i: number) => (
              <div className="timeline-item" key={`edu-${i}`}>
                <div className="timeline-date">{edu.period}</div>
                <div className="timeline-content">
                  <h3>{edu.degree}</h3>
                  <p>{edu.institution}</p>
                  {edu.location && <span className="muted">📍 {edu.location}</span>}
                  <div style={{ marginTop: '4px' }}>
                    <span className="muted" style={{ whiteSpace: 'pre-wrap' }}>{edu.details}</span>
                  </div>
                  {edu.achievement && (
                    <div style={{ 
                      marginTop: '8px', 
                      color: '#475569', /* softer slate gray */
                      fontSize: '13px', 
                      fontWeight: 500,
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: '6px',
                      background: '#f8fafc',
                      padding: '4px 10px',
                      borderRadius: '12px',
                      border: '1px solid #e2e8f0'
                    }}>
                      🏆 {edu.achievement}
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>

          <div className="about-section about-skills">
            <h2 style={{ fontSize: '14px', textTransform: 'uppercase', letterSpacing: '1px', color: '#666', borderBottom: '1px solid #eaeaea', paddingBottom: '8px', marginBottom: '24px' }}>
              Tech Stack & Skills
            </h2>
            
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              {profile.tech_stack && profile.tech_stack.map((stack: any, i: number) => (
                <div key={`stack-${i}`}>
                  <strong style={{ display: 'block', marginBottom: '8px', fontSize: '14px' }}>{stack.category}</strong>
                  <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
                    {stack.items && stack.items.map((item: string, j: number) => <Tag key={j}>{item}</Tag>)}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </Col>
      </Row>
    </article>
  );
}

// ─── Root Layout ──────────────────────────────────────────────────
import { FloatingChat } from '../chat/FloatingChat';
import { AdminLayout, AnalyticsDashboard } from './AdminLayout';

function AdminAvatar() {
  const navigate = useNavigate();
  const handleLogout = async () => {
    try {
      const response = await fetch('/api/analytics/logout', { method: 'POST' });
      if (!response.ok) throw new Error('Logout failed');
      localStorage.removeItem('admin-token');
      navigate('/admin/login');
    } catch {
      message.error('Sign-out could not be completed. Please try again.');
    }
  };
  const menuItems = [
    { key: 'admin', icon: <DashboardOutlined />, label: 'Admin Portal', onClick: () => navigate('/admin') },
    { type: 'divider' as const },
    { key: 'logout', icon: <LogoutOutlined />, label: 'Logout', danger: true, onClick: handleLogout },
  ];
  return (
    <Dropdown menu={{ items: menuItems }} placement="bottomRight" trigger={['click']}>
      <Avatar className="header-avatar" src="/profile.jpg" alt="Admin" style={{ cursor: 'pointer' }} />
    </Dropdown>
  );
}

const CHAT_DOCK_QUERY = '(min-width: 1280px)';

export function Portfolio() {
  // Wide screens have room for the assistant beside the page, so it starts open and docked there.
  const [isWideScreen, setIsWideScreen] = useState(() => window.matchMedia?.(CHAT_DOCK_QUERY).matches ?? false);
  const [isChatOpen, setIsChatOpen] = useState(() => window.matchMedia?.(CHAT_DOCK_QUERY).matches ?? false);
  const [activeChatProjectId, setActiveChatProjectId] = useState<string | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [health, setHealth] = useState<Health | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  const location = useLocation();
  const [activeFilter, setActiveFilter] = useState<string[] | null>(null);

  const isAdminRoute = location.pathname.startsWith('/admin');
  const previousPath = useRef(location.pathname);
  const onProjectSaved = (saved: Project) => {
    setProjects(items => {
      const visible = items.filter(item => item.id !== saved.id);
      if (saved.archive || (saved.status && saved.status !== 'published')) return visible;
      const index = items.findIndex(item => item.id === saved.id);
      if (index === -1) return [...visible, saved];
      return items.map(item => item.id === saved.id ? saved : item);
    });
  };

  useEffect(() => {
    const returningToProjects = location.pathname === '/projects' && previousPath.current !== '/projects';
    previousPath.current = location.pathname;
    if (location.pathname !== '/projects') return;
    let controller: AbortController | undefined;
    const refresh = () => {
      controller?.abort();
      controller = new AbortController();
      const signal = controller.signal;
      request<Project[]>('/projects', { signal })
        .then(items => { if (!signal.aborted) setProjects(items); })
        .catch(() => {});
    };
    if (returningToProjects) refresh();
    window.addEventListener('focus', refresh);
    window.addEventListener('portfolio:projects-updated', refresh);
    return () => {
      controller?.abort();
      window.removeEventListener('focus', refresh);
      window.removeEventListener('portfolio:projects-updated', refresh);
    };
  }, [location.pathname]);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError('');
    request<Project[]>('/projects', { signal: controller.signal }).then(setProjects)
      .catch(error => { if (!controller.signal.aborted) setError(error.message); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    request<Health>('/health', { signal: controller.signal }).then(setHealth)
      .catch(() => { if (!controller.signal.aborted) setHealth(null); });
    return () => controller.abort();
  }, [attempt]);

  useEffect(() => {
    document.title = location.pathname === '/about' ? 'About | Thai Binh Lam' : location.pathname === '/projects' ? 'Projects | Thai Binh Lam' : 'Thai Binh Lam | Portfolio';
    setMetaDescription(location.pathname === '/projects' ? PROJECTS_DESCRIPTION : SITE_DESCRIPTION);
    window.scrollTo({ top: 0 });
    import('../../shared/api/client').then(m => m.trackView(location.pathname));
  }, [location.pathname]);

  useEffect(() => {
    const query = window.matchMedia?.(CHAT_DOCK_QUERY);
    if (!query) return;
    const update = () => setIsWideScreen(query.matches);
    query.addEventListener('change', update);
    return () => query.removeEventListener('change', update);
  }, []);
  const isChatDocked = isChatOpen && isWideScreen && !isAdminRoute;

  const urlProjectId = location.pathname.startsWith('/projects/') ? location.pathname.split('/')[2] : null;

  useEffect(() => {
    if (location.pathname === '/' || location.pathname === '/about') {
      setActiveChatProjectId(null);
    }
  }, [location.pathname]);

  return (
    <div className={`portfolio-app${isAdminRoute ? ' portfolio-app--admin' : ''}${isChatDocked ? ' portfolio-app--chat-docked' : ''}`}>
    <a className="skip-link" href="#main-content">Skip to content</a>
    <header className="site-header"><Link className="wordmark" to="/" aria-label="binhlam, home">binhlam<span>.</span></Link>{isAdminRoute ? <span className="header-admin-badge">Admin</span> : <span className="header-caption">Notes on building software</span>}
      <div className="header-actions">
        {!isAdminRoute && localStorage.getItem('admin-token') && <AdminAvatar />}
      </div>
    </header>
    <div className={`page-grid${location.pathname === '/' ? ' page-grid--projects' : ''}`}>
            {!isAdminRoute && <SideNav />}
    <main id="main-content" className="main-content" tabIndex={-1} style={{ gridColumn: '2 / -1', maxWidth: location.pathname.startsWith('/admin') ? '1680px' : location.pathname.startsWith('/projects/') ? '1000px' : (location.pathname === '/' ? 'none' : '1200px'), margin: '0 auto', width: '100%' }}>
      {!isAdminRoute && error ? <Alert type="error" title="The portfolio couldn't be loaded" description={error} showIcon action={<Button onClick={() => setAttempt(value => value + 1)}>Retry</Button>} /> : !isAdminRoute && loading ? <Skeleton active paragraph={{ rows: 8 }} /> :
        <Routes>
          <Route path="/" element={<Navigate to="/about" replace />} />
          <Route path="/projects" element={<Home projects={activeFilter ? projects.filter(p => p.technologies.some(t => activeFilter.includes(t)) || p.summary.toLowerCase().includes(activeFilter[0]?.toLowerCase() ?? '')) : projects} />} />
          <Route path="/projects/:projectId" element={<ProjectDetail onAsk={() => { setIsChatOpen(true); setActiveChatProjectId(urlProjectId); }} />} />
          <Route path="/about" element={<About projects={projects} />} />
          <Route path="/admin/login" element={<Login />} />
          <Route path="/admin" element={<ProtectedRoute><AdminLayout /></ProtectedRoute>}>
            <Route index element={<Navigate to="analytics" replace />} />
            <Route path="projects" element={<AdminProjects onProjectSaved={onProjectSaved} onProjectsReordered={items => items.forEach(onProjectSaved)} />} />
            <Route path="analytics" element={<AnalyticsDashboard />} />
            <Route path="visitor-chat" element={<VisitorChatHistory />} />
            <Route path="diagrams" element={<AdminResourcePage kind="diagrams" />} />
            <Route path="monitoring" element={<AdminResourcePage kind="monitoring" />} />
            <Route path="observability" element={<AdminResourcePage kind="observability" />} />
            <Route path="profile" element={<ErrorBoundary><AdminProfileEditor /></ErrorBoundary>} />
            <Route path="projects/new" element={<ErrorBoundary><AdminProjectEditor onProjectSaved={onProjectSaved} /></ErrorBoundary>} />
            <Route path="projects/:id/edit" element={<ErrorBoundary><AdminProjectEditor onProjectSaved={onProjectSaved} /></ErrorBoundary>} />
          </Route>
          <Route path="*" element={<div className="not-found"><h1>Page not found</h1><Link to="/">Return to projects</Link></div>} />
        </Routes>}
      
    </main>
    </div>
    {!isAdminRoute && <FloatingChat projectId={activeChatProjectId} health={health} onRefresh={() => setAttempt(value => value + 1)} onFilter={setActiveFilter} isOpen={isChatOpen} setIsOpen={setIsChatOpen} docked={isChatDocked} />}
  </div>
  );
}

// ─── Sidebar ──────────────────────────────────────────────────────
function SideNav() {
  return (
    <nav className="side-nav" aria-label="Main navigation"><div className="nav-links">
      <NavLink to="/about"><UserOutlined /> About</NavLink><NavLink to="/projects"><AppstoreOutlined /> Projects</NavLink>
    </div>
    <div className="nav-bottom"><span>Software engineer<br />Master's student</span>
    </div>
  </nav>
  );
}


export function Login() {
  const [errorMsg, setErrorMsg] = useState('');
  const [devLogin,setDevLogin]=useState(false);
  const [googleClientId, setGoogleClientId] = useState('');
  const [loadingOptions, setLoadingOptions] = useState(true);
  const [optionsError, setOptionsError] = useState('');
  useEffect(() => {
    let active = true;
    fetch('/api/analytics/login-options', { cache: 'no-store', signal: AbortSignal.timeout(10000) })
      .then(async response => {
        if (!response.ok) throw new Error('Login settings unavailable');
        const options = await response.json();
        if (typeof options.dev_login !== 'boolean' || typeof options.google_client_id !== 'string') {
          throw new Error('Invalid login settings');
        }
        if (active) {
          setDevLogin(options.dev_login);
          setGoogleClientId(options.google_client_id);
        }
      })
      .catch(() => {
        if (active) setOptionsError('Sign-in settings could not be loaded. Please refresh the page to try again.');
      })
      .finally(() => { if (active) setLoadingOptions(false); });
    return () => { active = false; };
  }, []);

  const submitToServer = async (payload: { credential?: string }) => {
    setErrorMsg('');
    try {
      const res = await fetch('/api/analytics/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (res.ok) {
        await res.json();
        localStorage.setItem('admin-token', 'signed-in');
        const returnTo = new URLSearchParams(window.location.search).get('returnTo');
        window.location.href = returnTo && (returnTo === '/diagrams/index.html' || /^\/admin(?:\/[a-zA-Z0-9/-]*)?$/.test(returnTo)) ? returnTo : '/admin';
      } else {
        setErrorMsg('Unauthorized email. Access denied.');
      }
    } catch(err) {
      setErrorMsg('Login failed. Please try again.');
    }
  };

  const handleGoogleSuccess = (credentialResponse: any) => {
    submitToServer({ credential: credentialResponse.credential });
  };
  
  const content = (<>
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '60vh' }}>
        <div className="admin-login-card" style={{ width: '100%', maxWidth: '500px', padding: '48px', background: 'white', borderRadius: '16px', boxShadow: '0 12px 32px rgba(0,0,0,0.1)', textAlign: 'center' }}>
          <h2 style={{ fontSize: '28px', marginBottom: '16px', color: '#1f2937' }}>Welcome Back</h2>
          <p style={{ color: '#6b7280', marginBottom: '32px', fontSize: '16px' }}>Sign in to access the Admin Portal</p>

          {errorMsg && (
            <p style={{ color: '#dc2626', fontSize: '14px', marginBottom: '16px', fontWeight: 500 }}>
              ⛔ {errorMsg}
            </p>
          )}

          {loadingOptions ? <p role="status">Loading sign-in settings…</p> : optionsError ? (
            <p role="alert">{optionsError}</p>
          ) : devLogin ? (
            <div style={{ marginTop: '16px' }}>
              <p style={{ color: '#4b5563', marginBottom: '16px', fontSize: '14px' }}>
                Local development sign-in is enabled on this server.
              </p>
              <Button
                type="primary"
                size="large"
                style={{ width: '100%', height: '44px', borderRadius: '22px' }}
                onClick={() => void submitToServer({ credential: 'dev-local-admin' })}
              >
                Enter Admin Portal
              </Button>
            </div>
          ) : googleClientId ? (
            <div style={{ display: 'flex', justifyContent: 'center' }}>
              <GoogleLogin 
                onSuccess={handleGoogleSuccess} 
                onError={() => setErrorMsg('Google sign-in failed. Please try again.')}
                useOneTap
                shape="pill"
                size="large"
              />
            </div>
          ) : null}
          
          {!loadingOptions && !optionsError && !devLogin && !googleClientId && (
            <div style={{ marginTop: '24px', fontSize: '14px', color: '#ef4444', lineHeight: 1.5, background: '#fef2f2', padding: '12px', borderRadius: '8px' }}>
              <span role="alert">Google sign-in is not configured. Please contact the administrator.</span>
            </div>
          )}
        </div>
      </div>
    </>);
  return googleClientId && !devLogin && !loadingOptions && !optionsError
    ? <GoogleOAuthProvider key={googleClientId} clientId={googleClientId}>{content}</GoogleOAuthProvider>
    : content;

}



