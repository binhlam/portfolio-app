import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy import text
from app.config import Settings
import json

async def seed():
    settings = Settings()
    engine = create_async_engine(settings.database_url.get_secret_value())
    sessions = async_sessionmaker(engine)
    
    cv_data = {
        "id": "main",
        "name": "Thai Binh Lam",
        "title": "Software Engineer | M.Sc. Student",
        "body": [
            "As a DAAD-supported Master's student in Software Engineering and Business Information Systems, I have a strong interest in data engineering, event-driven pipelines, and system monitoring.",
            "My experience includes Python backend services, PostgreSQL database integration, event-driven processing with Kafka, and initial experience with Grafana dashboard configuration and metric tracking.",
            "I am seeking a Working Student position in Data Engineering & Analytics and am available for up to 20 hours per week."
        ],
        "email": "binhlam.dev@gmail.com",
        "linkedin": "https://linkedin.com/in/binh-lam-942114131",
        "github": "https://github.com/binhlam",
        "resume_url": "/resume.pdf",
        "photo_base64": "/profile.jpg", # We'll just store the local path here for now, or we can use base64 if they upload a new one. The frontend can just use this as `src`.
        "experience": [
            {
                "period": "08/2024 - 03/2026",
                "role": "Software Engineer (Applied AI team)",
                "company": "Li & Fung Limited | Hong Kong | Remote",
                "description": "• Built endpoint decorators to monitor selected APIs and log events asynchronously in a central database for troubleshooting.\n• Automated a SharePoint file workflow with Power Automate and Azure Logic Apps, converting Excel uploads to PDFs, sending them to an extraction service, and notifying users of updates.\n• Developed Python backend services to retrieve PLM data through REST APIs and store it in PostgreSQL.\n• Implemented similarity search for images and documents using DINOv2, OpenAI embeddings, and cosine similarity in PostgreSQL."
            },
            {
                "period": "07/2023 - 07/2024",
                "role": "Software Engineer (Security team)",
                "company": "Employment Hero | New South Wales, Australia | Remote",
                "description": "• Implemented role assignment in an admin portal and integrating role-based authorization controls across backend services, supporting read-only and read-write permissions.\n• Implementing components of an employee data-retention service, including snapshot generation, personal and payroll data extraction, data retrieval APIs, and automated cleanup workflows.\n• Implementing backend APIs for an account-recovery workflow, including request review, file cleanup, and user notifications."
            },
            {
                "period": "08/2018 - 11/2022",
                "role": "Senior Software Engineer (Inventory Smart Logistic team)",
                "company": "Tiki Corporation | Ho Chi Minh City, Vietnam | Hybrid",
                "description": "• Developing Python backend services and Kafka consumers to process order lifecycle events across warehouse systems.\n• Developing an event-driven Go service for high-volume product data synchronization across ERP, catalog, and inventory systems.\n• Designing and developing a Python inventory-replenishment service that generated purchase suggestions from large CSV datasets, covering replenishment calculations and supplier ordering constraints."
            }
        ],
        "education": [
            {
                "period": "03/2026 - Present",
                "degree": "M.Sc. in Software Engineering",
                "institution": "Heilbronn University of Applied Sciences",
                "details": "• VGU-HHN double-degree master's program.\n• DAAD scholarship for study at Heilbronn University, Winter Semester 2026/27."
            },
            {
                "period": "09/2024 - Present",
                "degree": "M.Sc. in Business Information Systems",
                "institution": "Vietnamese-German University",
                "details": "• Current grade average: 1.2 (German scale); 84 ECTS completed.\n• VGU Merit Scholarship, Summer Semester 2026."
            },
            {
                "period": "2012 - 2017",
                "degree": "B.Sc. in Computer Science",
                "institution": "International University - VNU HCMC",
                "details": "• CGPA: 7.24/10.0.\n• Bachelor's thesis: Developing a Point of Sale Promotion System in Odoo.\n• Thesis grade: 3.5/4.0 (US scale)."
            }
        ],
        "tech_stack": [
            {
                "category": "Programming",
                "items": ["Python", "Ruby", "Go"]
            },
            {
                "category": "Databases & Event Processing",
                "items": ["PostgreSQL", "Kafka", "n8n"]
            },
            {
                "category": "Data Visualization & Monitoring",
                "items": ["Grafana", "PromQL", "Tableau"]
            },
            {
                "category": "Cloud & DevOps",
                "items": ["Azure Cloud", "AWS EC2", "Docker", "Git", "Linux", "CI/CD"]
            },
            {
                "category": "Applied AI",
                "items": ["Gemini SDK", "OpenAI embeddings", "DINOv2"]
            }
        ]
    }
    
    async with sessions() as session:
        await session.execute(
            text("""
            INSERT INTO about_profile (id, name, title, body, email, linkedin, github, resume_url, photo_base64, experience, education, tech_stack)
            VALUES (:id, :name, :title, :body, :email, :linkedin, :github, :resume_url, :photo_base64, :experience, :education, :tech_stack)
            ON CONFLICT (id) DO UPDATE SET
                name = EXCLUDED.name,
                title = EXCLUDED.title,
                body = EXCLUDED.body,
                experience = EXCLUDED.experience,
                education = EXCLUDED.education,
                tech_stack = EXCLUDED.tech_stack
            """),
            {
                "id": cv_data["id"],
                "name": cv_data["name"],
                "title": cv_data["title"],
                "body": json.dumps(cv_data["body"]),
                "email": cv_data["email"],
                "linkedin": cv_data["linkedin"],
                "github": cv_data["github"],
                "resume_url": cv_data["resume_url"],
                "photo_base64": cv_data["photo_base64"],
                "experience": json.dumps(cv_data["experience"]),
                "education": json.dumps(cv_data["education"]),
                "tech_stack": json.dumps(cv_data["tech_stack"]),
            }
        )
        await session.commit()
    print("Seeded successfully")

asyncio.run(seed())
