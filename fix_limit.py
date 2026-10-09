with open('backend/app/application/use_cases/answer_project_question.py', 'r') as f:
    lines = f.readlines()

new_lines = []
skip = False
for line in lines:
    if line.startswith('LIMITATION ='):
        new_lines.append('LIMITATION = "I can answer questions about Binh\'s portfolio projects. Try asking what Binh built in the AI workflow project."\n\n')
        skip = True
    elif skip and line.startswith('@dataclass(frozen=True)'):
        skip = False
        new_lines.append(line)
    elif not skip:
        new_lines.append(line)

with open('backend/app/application/use_cases/answer_project_question.py', 'w') as f:
    f.writelines(new_lines)
