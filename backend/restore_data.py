import httpx
import json
import os
from dotenv import load_dotenv

load_dotenv("backend/.env")

pdf_path = "/home/author/.gemini/antigravity/brain/888a3539-8400-4c7c-9b24-ce5044e7f457/.user_uploaded/media_1790709800143.pdf"

print("Uploading CV to parse-cv...")
with open(pdf_path, 'rb') as f:
    files = {'file': ('resume.pdf', f, 'application/pdf')}
    headers = {'Authorization': 'Bearer ltp0374-admin-token'}
    with httpx.Client() as client:
        res = client.post('http://127.0.0.1:8000/api/analytics/parse-cv', files=files, headers=headers, timeout=60.0)

if res.status_code != 200:
    print("Error parsing CV:", res.text)
    exit(1)

data = res.json()

data["body"] = [
    "I am a software engineer with over 5 years of experience building highly scalable systems and leading technical initiatives across various domains including e-commerce, core platforms, and AI.",
    "Currently at Li & Fung, I develop agentic automation workflows and AI capabilities using models like GPT-4, Gemini, and DinoV2. Before that, I worked at Employment Hero where I focused on Core Platform Security, implementing RBAC and data retention features. Earlier in my career at Tiki Corporation and Momo, I designed and migrated large-scale services handling inventory, order lifecycle, and high-volume marketing events.",
    "My technical expertise lies in Python, Go, Node.js, and Java, supported by extensive experience with PostgreSQL, MongoDB, Redis, and Kafka. I am passionate about system architecture, cloud-native deployments (AWS, GCP), and adopting DevOps best practices."
]
data["name"] = "Thái Bình Lâm"

print("Updating profile...")
put_headers = {
    'Authorization': 'Bearer ltp0374-admin-token',
    'Content-Type': 'application/json'
}
with httpx.Client() as client:
    res = client.put('http://127.0.0.1:8000/api/analytics/profile', headers=put_headers, json=data)

if res.status_code == 200:
    print("Profile restored successfully.")
else:
    print("Error updating profile:", res.text)
