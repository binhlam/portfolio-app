import asyncio
import json
from google import genai
from google.genai import types
from app.config import Settings
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text
import sys

async def main():
    settings = Settings()
    api_key = settings.gemini_api_key.get_secret_value()
    client = genai.Client(api_key=api_key)
    
    pdf_path = "/home/author/.gemini/antigravity/brain/888a3539-8400-4c7c-9b24-ce5044e7f457/.user_uploaded/media_1790709800143.pdf"
    with open(pdf_path, 'rb') as f:
        contents = f.read()

    prompt = """
    Extract the following information from the uploaded CV PDF:
    - experience: A list of objects, each with 'period' (e.g. '08/2024 - PRESENT'), 'role', 'company', but DO NOT extract any description or bullet points for the role.
    - education: A list of objects, each with 'period', 'degree', 'institution', and 'details'.
    - tech_stack: A list of objects, each with 'category' (e.g. 'Programming', 'Databases') and 'items' (a list of strings).
    - name: Full name
    - title: Professional title
    - email: Email address
    - linkedin: LinkedIn URL
    - github: GitHub URL
    
    Respond STRICTLY in JSON format matching this exact structure.
    """
    
    print("Calling Gemini...")
    response = await client.aio.models.generate_content(
        model=settings.gemini_models.split(",")[0],
        contents=[
            types.Part.from_bytes(data=contents, mime_type="application/pdf"),
            prompt
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
        )
    )
    
    data = json.loads(response.text)
    data["body"] = [
        "I am a software engineer with over 5 years of experience building highly scalable systems and leading technical initiatives across various domains including e-commerce, core platforms, and AI.",
        "Currently at Li & Fung, I develop agentic automation workflows and AI capabilities using models like GPT-4, Gemini, and DinoV2. Before that, I worked at Employment Hero where I focused on Core Platform Security, implementing RBAC and data retention features. Earlier in my career at Tiki Corporation and Momo, I designed and migrated large-scale services handling inventory, order lifecycle, and high-volume marketing events.",
        "My technical expertise lies in Python, Go, Node.js, and Java, supported by extensive experience with PostgreSQL, MongoDB, Redis, and Kafka. I am passionate about system architecture, cloud-native deployments (AWS, GCP), and adopting DevOps best practices."
    ]
    data["name"] = "Thái Bình Lâm"
    data["resume_url"] = None
    data["photo_base64"] = None
    
    print("Writing to database...")
    engine = create_async_engine(settings.database_url.get_secret_value())
    
    async with engine.begin() as conn:
        await conn.execute(
            text("""
            UPDATE about_profile 
            SET name = :name, title = :title, body = :body, email = :email, 
                linkedin = :linkedin, github = :github, experience = :experience, 
                education = :education, tech_stack = :tech_stack
            WHERE id = 'main'
            """),
            {
                "name": data.get("name"),
                "title": data.get("title"),
                "body": json.dumps(data.get("body", [])),
                "email": data.get("email"),
                "linkedin": data.get("linkedin"),
                "github": data.get("github"),
                "experience": json.dumps(data.get("experience", [])),
                "education": json.dumps(data.get("education", [])),
                "tech_stack": json.dumps(data.get("tech_stack", []))
            }
        )
    await engine.dispose()
    print("Data restored successfully.")

if __name__ == "__main__":
    asyncio.run(main())
