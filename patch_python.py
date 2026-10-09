import re

with open('backend/app/adapters/inbound/http/routes.py', 'r') as f:
    content = f.read()

replacement = """        # Post-process body_html to ensure Google Drive and YouTube links are iframes
        if project.body_html:
            import re
            project.body_html = re.sub(
                r'<a[^>]*href="(https://drive\.google\.com/file/d/[a-zA-Z0-9_-]+/preview)"[^>]*>.*?</a>',
                r'<br/><iframe class="ql-video" src="\\1" style="width: 100%; height: 450px; border-radius: 8px; border: none;"></iframe><br/>',
                project.body_html
            )
            project.body_html = re.sub(
                r'<a[^>]*href="(https://www\.youtube\.com/embed/[a-zA-Z0-9_-]+)"[^>]*>.*?</a>',
                r'<br/><iframe class="ql-video" src="\\1" style="width: 100%; height: 450px; border-radius: 8px; border: none;"></iframe><br/>',
                project.body_html
            )"""

content = re.sub(r'# Post-process body_html to ensure Google Drive and YouTube links are iframes.*?project\.body_html\n\s*\)', replacement, content, flags=re.DOTALL)

with open('backend/app/adapters/inbound/http/routes.py', 'w') as f:
    f.write(content)
