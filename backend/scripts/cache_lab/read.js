import http from 'k6/http';
import { check, fail } from 'k6';
import exec from 'k6/execution';
export const options = {
 discardResponseBodies: true,
 scenarios: {reads: {executor:'constant-arrival-rate', rate:Number(__ENV.RATE || 160), timeUnit:'1s', duration:__ENV.DURATION || '30s', preAllocatedVUs:Number(__ENV.LOAD_WORKERS || 1000), maxVUs:Number(__ENV.LOAD_WORKERS || 1000)}},
 thresholds: {'http_req_failed{phase:measured}':['rate<0.01'], checks:['rate>0.99'], 'http_req_duration{phase:measured}':['p(95)<500'], dropped_iterations:['count<1']},
 summaryTrendStats:['avg','med','p(95)','p(99)','max'],
};
function warm(path) { const r=http.get(__ENV.TARGET+path,{tags:{phase:'warmup'}}); if(r.status!==200) fail('Warmup failed: '+path+' '+r.status); }
export function setup() {
 for (let i=0;i<22;i++) warm(`/api/projects/lab-project-${String(i).padStart(2,'0')}`);
 warm('/api/projects');
 warm('/api/analytics/profile');
}
export default function () {
 const iteration=exec.scenario.iterationInTest;
 const n=iteration%10;
 const path=n===0?'/api/projects':n===1?'/api/analytics/profile':`/api/projects/lab-project-${String(iteration%22).padStart(2,'0')}`;
 const res=http.get(__ENV.TARGET+path,{timeout:'3s',tags:{phase:'measured',name:n===0?'list':n===1?'profile':'detail'}});
 check(res,{'public read succeeds': r=>r.status===200});
}
export function handleSummary(data) {return {[`/results/${__ENV.RUN}.json`]:JSON.stringify(data,null,2)};}
