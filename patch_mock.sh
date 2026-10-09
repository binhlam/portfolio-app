for file in frontend/src/features/portfolio/AdminProfileEditor.test.tsx frontend/src/features/portfolio/AdminProjects.test.tsx; do
  cat << 'INEOF' > temp.tsx
import { render, screen, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { BrowserRouter } from 'react-router-dom';
import userEvent from '@testing-library/user-event';

const { mockNavigate } = vi.hoisted(() => {
  return { mockNavigate: vi.fn() };
});

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual('react-router-dom');
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});
INEOF
  # Tail everything after vi.mock
  awk '/describe\(/{flag=1} flag' $file >> temp.tsx
  
  # For AdminProfileEditor we need fireEvent
  if [[ "$file" == *"AdminProfileEditor"* ]]; then
    sed -i '' 's/import { render, screen, waitFor } from/import { render, screen, fireEvent, waitFor } from/g' temp.tsx
    sed -i '' '1a\
import { AdminProfileEditor } from "./AdminProfileEditor";\
' temp.tsx
  else
    sed -i '' '1a\
import { AdminProjects } from "./AdminProjects";\
' temp.tsx
  fi

  mv temp.tsx $file
done
