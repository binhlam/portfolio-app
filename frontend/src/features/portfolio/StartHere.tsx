import { ArrowRightOutlined } from '@ant-design/icons';
import { Link } from 'react-router-dom';
import type { Project } from '../../shared/api/client';
import './StartHere.css';

// Three case studies for a first-time reader, in reading order. Only the IDs live
// here; titles and summaries come from the database, and a missing, unpublished
// or archived ID is skipped.
export const START_HERE_PROJECT_IDS = [
  'li-fung-image-document-similarity',
  'building-my-portfolio-part-3-optimizing-performance-with-nginx-keepalive-and-redis',
  'tiki-product-data-synchronization',
];

export function startHereProjects(projects: Project[]): Project[] {
  return START_HERE_PROJECT_IDS
    .map(id => projects.find(project => project.id === id))
    .filter((project): project is Project => !!project && !project.archive);
}

export function StartHere({ projects }: { projects: Project[] }) {
  const picks = startHereProjects(projects);
  if (picks.length === 0) return null;
  return (
    <section className="start-here" aria-labelledby="start-here-heading">
      <div className="section-rule">
        <h2 id="start-here-heading">Start here</h2>
        <span className="muted">{picks.length} case {picks.length === 1 ? 'study' : 'studies'} to read first</span>
      </div>
      <ol className="start-here-list">
        {picks.map(project => (
          <li key={project.id}>
            <span className="small-label">{(project.project_type || 'Academic project').toUpperCase()} · {project.year}</span>
            <Link className="start-here-title" to={`/projects/${project.id}`}>{project.title}</Link>
            <p className="start-here-summary">{project.summary}</p>
            <Link className="start-here-link" to={`/projects/${project.id}`} aria-label={`Read case study: ${project.title}`}>
              Read case study <ArrowRightOutlined aria-hidden="true" />
            </Link>
          </li>
        ))}
      </ol>
    </section>
  );
}
