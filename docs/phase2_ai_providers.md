# Phase 2: AI Provider Setup (Groq & Ollama on Windows)

## 1. Groq Free-Tier Limits & Pricing Verification Notes

Based on Groq's published self-serve plans (subject to change — always verify in **Settings → Limits** inside the [Groq Console](https://console.groq.com/)):

- **Free Tier:** No credit card required; organization-level limits shared across API keys.
  - Typical baseline limits for self-serve text models (e.g., `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen`):
    - **RPM:** ~30 requests/minute
    - **RPD:** ~1,000–2,000 requests/day
    - **TPM:** ~8,000 tokens/minute (often the main bottleneck for long prompts)
    - **TPD:** ~200,000 tokens/day
- **Developer / Paid Tier:** Pay-as-you-go per million tokens (no monthly base fee) with higher RPM/TPM caps when you exceed free-tier quotas (HTTP `429` or `413`).
- Because model availability and quotas change, `GROQ_MODEL` is read from `.env` so you can switch models without changing code.

## 2. Installing & Running Ollama on Windows (Optional Local Fallback)

### Step A: Install Ollama
Download and run the Windows installer (`OllamaSetup.exe`) from:
https://ollama.com/download/windows

Or install via PowerShell:
```powershell
irm https://ollama.com/install.ps1 | iex
```

Verify installation:
```powershell
ollama --version
```

### Step B: Pull and Run a Local Model
Ollama runs as a background Windows service listening on `http://localhost:11434`.

```powershell
# Download and start an interactive test with a lightweight model
ollama run llama3.2

# List downloaded models
ollama list

# Stop the model from memory when done
ollama stop llama3.2
```

### Step C: Enable Fallback in `.env` (Later Before Testing)
```env
AI_PRIMARY_PROVIDER=groq
AI_FALLBACK_PROVIDER=ollama
OLLAMA_ENABLED=true
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.2
```
If `AI_FALLBACK_PROVIDER` is blank or `OLLAMA_ENABLED=false`, Ollama will not be called on Groq failure.
