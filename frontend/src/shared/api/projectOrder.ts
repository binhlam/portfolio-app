import type { Project } from './client';

export function orderedProjects(projects: Project[]): Project[] {
  return [...projects].sort((a, b) => (a.display_order ?? 0) - (b.display_order ?? 0));
}
