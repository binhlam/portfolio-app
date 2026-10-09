import { Avatar, Card, Tag } from 'antd';
import { ArrowRightOutlined, EyeOutlined } from '@ant-design/icons';
import { Link } from 'react-router-dom';
import type { Project } from '../../shared/api/client';
import './ProjectCard.css';

// Accept optional viewCount from parent; avoids each card fetching independently.
export function ProjectCard({ project, viewCount }: { project: Project; viewCount?: number }) {
  const projectUrl = `/projects/${project.id}`;

  return (
    <article className="project-card-item" aria-labelledby={`project-${project.id}`}>
      <Card
        className="project-card"
        cover={
          <Link to={projectUrl} className="project-card-cover" tabIndex={-1} aria-hidden="true">
            {project.thumbnail ? (
              <img src={project.thumbnail} alt={project.title} style={{ width: '100%', height: '140px', objectFit: 'cover' }} />
            ) : (
              <>
                <span className="project-card-cover-label">{project.technologies.slice(0, 2).join(' / ')}</span>
                <span className="project-card-cover-title">{project.title}</span>
              </>
            )}
          </Link>
        }
      >
        <div className="project-card-category"><Tag bordered={false}>{project.project_type || 'Academic project'}</Tag></div>
        <Link className="project-card-title" to={projectUrl}>
          <h2 id={`project-${project.id}`}>{project.title}</h2>
        </Link>
        <p className="project-card-summary">{project.summary}</p>
        <div className="project-card-technologies">{project.technologies.join(' · ')}</div>
        <div className="project-card-footer">
          <div className="project-card-byline">
            <Avatar size={24} src="/profile.jpg" alt="Thai Binh Lam" />
            <span>Thai Binh Lam <span className="muted">· {project.year}</span></span>
            {viewCount !== undefined && viewCount > 0 && (
              <span className="view-count-badge">
                <EyeOutlined /> {viewCount}
              </span>
            )}
          </div>
          <Link className="project-card-link" to={projectUrl} aria-label={`Read case study: ${project.title}`}>
            Read case study <ArrowRightOutlined aria-hidden="true" />
          </Link>
        </div>
      </Card>
    </article>
  );
}
