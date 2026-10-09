import requests
import json

headers = {
    'Authorization': 'Bearer ltp0374-admin-token',
    'Content-Type': 'application/json'
}

data = {
    "name": "Test Name",
    "title": "Test Title",
    "body": ["Test Body"],
    "experience": [],
    "education": [],
    "tech_stack": []
}

try:
    response = requests.put('http://127.0.0.1:8000/api/analytics/profile', headers=headers, json=data)
    print("PUT /profile response:", response.status_code, response.text)
except Exception as e:
    print("Error:", e)
