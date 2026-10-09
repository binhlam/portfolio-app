with open("frontend/src/features/portfolio/Portfolio.tsx", "r") as f:
    content = f.read()

import re

# Remove email state and manual login logic
content = re.sub(r'const \[email, setEmail\] = useState\(\'\'\);\n\s*', '', content)
content = re.sub(r'const handleManualLogin = async \(e: any\) => \{.*?\};\n\s*', '', content, flags=re.DOTALL)
content = re.sub(r'const submitToServer = async \(payload: \{ email\?: string, credential\?: string \}\) => \{', r'const submitToServer = async (payload: { credential?: string }) => {', content)

# Replace the render method
new_render = """
  const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || "YOUR_CLIENT_ID.apps.googleusercontent.com";
  
  return (
    <GoogleOAuthProvider clientId={GOOGLE_CLIENT_ID}>
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '60vh' }}>
        <div style={{ width: '100%', maxWidth: '500px', padding: '48px', background: 'white', borderRadius: '16px', boxShadow: '0 12px 32px rgba(0,0,0,0.1)', textAlign: 'center' }}>
          <h2 style={{ fontSize: '28px', marginBottom: '16px', color: '#1f2937' }}>Welcome Back</h2>
          <p style={{ color: '#6b7280', marginBottom: '32px', fontSize: '16px' }}>Sign in to access the Admin Portal</p>
          
          <div style={{ display: 'flex', justifyContent: 'center' }}>
            <GoogleLogin 
              onSuccess={handleGoogleSuccess} 
              onError={() => alert('Google login failed')}
              useOneTap
              shape="pill"
              size="large"
            />
          </div>
          
          {GOOGLE_CLIENT_ID.includes('YOUR_CLIENT_ID') && (
            <div style={{ marginTop: '24px', fontSize: '14px', color: '#ef4444', lineHeight: 1.5, background: '#fef2f2', padding: '12px', borderRadius: '8px' }}>
              ⚠️ Missing Google Client ID in .env. Please configure it to use Google Sign-In.
            </div>
          )}
        </div>
      </div>
    </GoogleOAuthProvider>
  );
"""

# Strip out the old render
content = re.sub(r'const GOOGLE_CLIENT_ID = import\.meta\.env.*?</GoogleOAuthProvider>\n\s*\);\n', new_render + '\n', content, flags=re.DOTALL)

with open("frontend/src/features/portfolio/Portfolio.tsx", "w") as f:
    f.write(content)
