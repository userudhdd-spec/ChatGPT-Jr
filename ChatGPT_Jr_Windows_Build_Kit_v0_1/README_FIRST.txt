CHATGPT JR. — WINDOWS BUILD KIT

This package prepares a standalone Windows .exe. You do NOT need Python on your own PC.

Important limitation:
This workspace cannot compile a native Windows executable directly. The included GitHub Actions workflow builds it on a temporary Windows build machine. Python is installed only on that build machine, not on your computer.

HOW TO GET THE EXE
1. Sign in to GitHub and create a new repository.
2. Upload the contents of this ZIP to that repository (keep the .github folder).
3. Open the repository's Actions tab.
4. Select "Build ChatGPT Jr for Windows".
5. Click "Run workflow".
6. When the run finishes, open it and download the "ChatGPT-Jr-Windows" artifact.
7. Extract the artifact. Run ChatGPTJr.exe.

The EXE and config.json must stay together in the same folder.

AI ENGINE NOTE
This build includes the desktop app, not a bundled language model. For local AI chat, the prototype currently connects to Ollama at localhost:11434. Ollama and a compatible model must be installed separately. Without Ollama, the character and interface still launch, but AI replies will explain that the local engine is unavailable.

SAFETY / SCOPE
This prototype does not inspect files, capture your screen, record keystrokes, or control other apps. Its autonomy is currently a safe placeholder heartbeat. Real computer actions and persistent personal memory are not implemented yet.
