import re

with open('backend/app/adapters/inbound/http/routes.py', 'r') as f:
    content = f.read()

# First, remove the bad patch
content = re.sub(
    r'        # Post-process body_html to ensure Google Drive and YouTube links are iframes.*?\n\n    import shutil',
    r'    import shutil',
    content,
    flags=re.DOTALL
)

# Then inject the processing BEFORE Project(...)
def replacement_func(m):
    return """        import re
        body_html = body.body_html
        if body_html:
            body_html = re.sub(
                r'<a[^>]*href="(https://drive\.google\.com/file/d/[a-zA-Z0-9_-]+/preview)"[^>]*>.*?</a>',
                r'<br/><iframe class="ql-video" src="\\1" style="width: 100%; height: 450px; border-radius: 8px; border: none;"></iframe><br/>',
                body_html
            )
            body_html = re.sub(
                r'<a[^>]*href="(https://www\.youtube\.com/embed/[a-zA-Z0-9_-]+)"[^>]*>.*?</a>',
                r'<br/><iframe class="ql-video" src="\\1" style="width: 100%; height: 450px; border-radius: 8px; border: none;"></iframe><br/>',
                body_html
            )
            
        project = Project("""

content = re.sub(
    r'        project = Project\(',
    replacement_func,
    content
)

# And replace body.body_html with body_html in Project(...)
content = content.replace("body_html=body.body_html\n        )", "body_html=body_html\n        )")

with open('backend/app/adapters/inbound/http/routes.py', 'w') as f:
    f.write(content)
