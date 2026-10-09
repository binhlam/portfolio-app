import re

with open('frontend/src/features/chat/ChatPanel.tsx', 'r') as f:
    content = f.read()

suggestions_code = """
const PROJECT_EXAMPLES: Record<string, string[]> = {
  'li-fung-plm-ai-workflow': [
    'How did you implement vector search for the PLM data?',
    'What data integration challenges did you face in this project?'
  ],
  'employment-hero-security-services': [
    'How did you design the role-based authorization system?',
    'What security best practices were implemented in this service?'
  ],
  'tiki-inventory-smart-logistic': [
    'How did the smart logistic system optimize inventory for Tiki?',
    'What was your approach to handling high-throughput orders?'
  ],
  'github-actions-ci-migration': [
    'Why did you migrate the CI/CD pipeline to GitHub Actions?',
    'How did you automate database migrations in the pipeline?'
  ],
  'azure-devops-security-scan': [
    'How did you integrate security scanning into the Azure DevOps pipeline?',
    'What types of vulnerabilities does the pipeline scan catch?'
  ],
  'ai-data-dimensional-modeling': [
    'How does the AI chatbot assist in dimensional modeling?',
    'What AWS services were used to build this data workflow?'
  ],
  'nyc-airbnb-interactive-dashboard': [
    'What insights does the NYC Airbnb dashboard provide?',
    'What data visualization tools were used for this dashboard?'
  ]
};
"""

# Insert dictionary before EXAMPLES
content = content.replace("const EXAMPLES = [", suggestions_code + "\nconst EXAMPLES = [")

# In ChatPanel component, define actual suggestions
# Find: {EXAMPLES.map(example => (
# Replace: {suggestions.map(example => (
content = content.replace("{EXAMPLES.map(example => (", "{(projectId && PROJECT_EXAMPLES[projectId] ? PROJECT_EXAMPLES[projectId] : EXAMPLES).map(example => (")

with open('frontend/src/features/chat/ChatPanel.tsx', 'w') as f:
    f.write(content)
