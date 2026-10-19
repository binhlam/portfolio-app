import type { Project } from './client';

export function orderedProjects(projects: Project[]): Project[] {
  return [...projects].sort((a, b) => (a.display_order ?? 0) - (b.display_order ?? 0));
}

export function moveVisibleProject(projects: Project[], sourceId: string, targetId: string, showArchived: boolean): Project[] {
  const all = orderedProjects(projects);
  const visible = all.filter(p => showArchived || !p.archive);
  const from = visible.findIndex(p=>p.id===sourceId), to = visible.findIndex(p=>p.id===targetId);
  if(from<0||to<0)return all;
  visible.splice(to,0,visible.splice(from,1)[0]);
  let index=0;
  return all.map(p=>(showArchived||!p.archive)?visible[index++]:p).map((p,i)=>({...p,display_order:i}));
}
