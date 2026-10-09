import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy import text

engine = create_async_engine("postgresql+psycopg://portfolio_owner:REMOVED_DB_PASSWORD@localhost:5432/portfolio")
sessions = async_sessionmaker(engine, expire_on_commit=False)

HTML_CONTENT = """<h3>My Contribution</h3>
<ul>
  <li>Integrated Trivy and Software Composition Analysis (SCA) into an Azure DevOps lab pipeline to scan project dependencies and images during pull-request builds.</li>
  <li>Configured the security scan job to act as a preventive control, failing when Trivy detects HIGH or CRITICAL vulnerabilities (e.g., Log4Shell).</li>
  <li>Explored runtime security mechanisms, including admission controllers and Microsoft Defender for Containers on AKS for monitoring suspicious activities.</li>
</ul>

<h2>Cloud-Native Security (The 4Cs)</h2>
<p>Modern software security requires a holistic approach across the 4Cs of Cloud-Native Security:</p>
<ul>
  <li><strong>Code:</strong> Catching vulnerabilities in source code or third-party libraries (e.g., SQL injection, outdated components).</li>
  <li><strong>Container:</strong> Avoiding insecure or outdated base images.</li>
  <li><strong>Cluster:</strong> Preventing misconfigurations in orchestration platforms like Kubernetes (e.g., excessive permissions).</li>
  <li><strong>Cloud:</strong> Fixing infrastructure misconfigurations (e.g., over-permissive IAM roles).</li>
</ul>

<h2>Shift-Left Security & The Log4j Example</h2>
<p>A prime example of why early detection is critical is the <strong>Log4j (Log4Shell) attack lifecycle</strong>. In such an attack, adversaries sweep the internet for exposed servers, sending malicious HTTP requests. The victim server interpolates the string, queries a malicious LDAP server, and downloads payloads leading to cryptomining, remote shell access, or ransomware.</p>
<p><img src="/images/log4j_attack.png" alt="Log4j attack lifecycle" style="max-width: 100%; border-radius: 8px;" /></p>
<p>To mitigate these risks proactively, this DevOps lab demonstrates a <strong>shift-left security approach</strong>. By embedding vulnerability scanning directly into the CI/CD pipeline using Azure DevOps Pipelines, I integrated the Trivy scanner to automatically analyze project dependencies and base images during pull requests.</p>

<h2>Defense-in-Depth Architecture</h2>
<p>Beyond early threat detection, a comprehensive security posture requires defense in depth across the deployment lifecycle:</p>
<p><img src="/images/case_study_architecture.png" alt="Azure Security Architecture" style="max-width: 100%; border-radius: 8px;" /></p>
<ul>
  <li><strong>Early Threat Detection (Build phase):</strong> SCA and image scanning to find and fix risky code and known vulnerabilities before deployment.</li>
  <li><strong>Preventive Controls (Deploy phase):</strong> Admission control policies (like Gatekeeper) block unsafe deployments, enforcing security rules before applications are launched onto the cluster.</li>
  <li><strong>Runtime Security and Response (Runtime phase):</strong> An agent on each server, such as Microsoft Defender for Containers, monitors for suspicious activity and unusual behavior, providing a final layer of defense against sophisticated attacks.</li>
</ul>
"""

async def main():
    async with sessions() as session:
        async with session.begin():
            await session.execute(
                text("UPDATE projects SET body_html = :html WHERE id = 'azure-devops-security-scan'"),
                {"html": HTML_CONTENT}
            )
    print("Project updated successfully with images.")

asyncio.run(main())
