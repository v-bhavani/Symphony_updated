# Push to Git (run from another PC)

## 1. Create a remote repository

Create an empty repo on your host (no README, no .gitignore):

- **GitHub**: https://github.com/new → create repo, leave "Add README" unchecked.
- **Azure DevOps**: New project → Repos → New repository (empty).
- **GitLab**: New project → Create blank project.

Copy the repo URL (HTTPS or SSH), e.g. `https://github.com/YOUR_USER/symphony.git`.

## 2. Add remote and push (on this PC)

```bash
cd D:\repos\symphony

# Add remote (replace with your repo URL)
git remote add origin https://github.com/YOUR_USER/symphony.git

# Push (first time: set upstream for master)
git push -u origin master
```

If your default branch is `main` instead of `master`:

```bash
git branch -M main
git remote add origin https://github.com/YOUR_USER/symphony.git
git push -u origin main
```

## 3. On another PC: clone and run

```bash
git clone https://github.com/YOUR_USER/symphony.git
cd symphony
cp .env.example .env
# Edit .env with OPENAI_API_KEY, AZURE_TENANT_ID, AZURE_CLIENT_ID, AZURE_CLIENT_SECRET

# Option A: Docker
docker-compose up --build

# Option B: Local
# Terminal 1
cd mcp-server && pip install -r requirements.txt && uvicorn main:app --port 8000
# Terminal 2
cd web-ui && npm install && npm run dev
```

Open http://localhost:3000 (web UI) and optionally http://localhost:8000/health (MCP server).
