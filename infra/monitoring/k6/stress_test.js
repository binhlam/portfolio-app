import http from 'k6/http';
import { check, group, sleep } from 'k6';

// -------------------------------------------------------------
// STRESS TEST CONFIGURATION & PROGRESSIVE LOAD STAGES
// -------------------------------------------------------------
const MAX_VUS = Number(__ENV.MAX_VUS || 30);
const MID_VUS = Math.max(5, Math.round(MAX_VUS / 2));
const WARM_VUS = Math.max(2, Math.round(MAX_VUS / 5));

export const options = {
  stages: [
    { duration: '10s', target: WARM_VUS }, // Stage 1: Warm-up (default: 6 VUs)
    { duration: '20s', target: MID_VUS },  // Stage 2: Ramp up to medium load (default: 15 VUs)
    { duration: '25s', target: MAX_VUS },  // Stage 3: Stress spike (default: 30 VUs)
    { duration: '15s', target: MID_VUS },  // Stage 4: Sustained soak (default: 15 VUs)
    { duration: '10s', target: 0 },        // Stage 5: Cooldown back to 0
  ],
  thresholds: {
    // 95% of all HTTP requests must complete within 1.2s under load
    http_req_duration: ['p(95)<1200'],
    // Total failure rate (5xx errors or dropped connections) below 5%
    http_req_failed: ['rate<0.05'],
  },
};

const BASE_URL = __ENV.TARGET_URL || 'http://portfolio-frontend:80';

const PROJECT_SLUGS = [
  'ai-data-dimensional-modeling',
  'azure-devops-security-scan',
  'github-actions-ci-migration',
  'nyc-airbnb-interactive-dashboard',
  'li-fung-image-document-similarity',
  'li-fung-sharepoint-file-automation',
  'tiki-replenishment-purchase-suggestions',
  'li-fung-sso-authentication-authorization',
  'eh-employee-data-retention',
  'tiki-product-data-synchronization',
];

export default function () {
  // 1. Browse Project Catalog (Hits Nginx -> FastAPI -> PostgreSQL SELECT query)
  group('Catalog & Projects', () => {
    const resProjects = http.get(`${BASE_URL}/api/projects`, {
      tags: { name: 'GET_projects' },
    });
    check(resProjects, {
      'projects list status is 200': (r) => r.status === 200,
      'has projects array': (r) => r.body.length > 50,
    });

    // Pick a random project to view details
    const slug = PROJECT_SLUGS[Math.floor(Math.random() * PROJECT_SLUGS.length)];
    const resProject = http.get(`${BASE_URL}/api/projects/${slug}`, {
      tags: { name: 'GET_project_detail' },
    });
    check(resProject, {
      'project detail status is 200': (r) => r.status === 200,
    });
  });

  // 2. Query Analytics & Profile
  group('Analytics Engine', () => {
    const resProfile = http.get(`${BASE_URL}/api/analytics/profile`, {
      tags: { name: 'GET_analytics_profile' },
    });
    check(resProfile, {
      'profile status is 200': (r) => r.status === 200,
    });

    const resStats = http.get(`${BASE_URL}/api/analytics/public_stats`, {
      tags: { name: 'GET_analytics_stats' },
    });
    check(resStats, {
      'stats status is 200': (r) => r.status === 200,
    });
  });

  // 3. Health & System Monitoring Diagnostics
  group('System Diagnostics', () => {
    const resHealth = http.get(`${BASE_URL}/api/health`, {
      tags: { name: 'GET_health' },
    });
    check(resHealth, {
      'health check is ok': (r) => r.status === 200,
    });

    const resAdmin = http.get(`${BASE_URL}/api/admin/monitoring`, {
      tags: { name: 'GET_admin_monitoring' },
    });
    check(resAdmin, {
      'admin monitoring status is 200': (r) => r.status === 200,
    });
  });

  // Random pacing sleep between 200ms and 500ms to simulate real user navigation
  sleep(0.2 + Math.random() * 0.3);
}
