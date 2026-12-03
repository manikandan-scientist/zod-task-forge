import { spawn, type ChildProcess } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import dotenv from 'dotenv';
import express from 'express';

dotenv.config();

function resolveAppPort(): number {
  const idx = process.argv.indexOf('--port');
  if (idx !== -1 && process.argv[idx + 1]) {
    const parsed = Number(process.argv[idx + 1]);
    if (Number.isFinite(parsed) && parsed > 0) return parsed;
  }
  return Number(process.env.DEFAULT_APP_PORT || 3000);
}

const PORT = resolveAppPort();
const BACKEND_HOST = '127.0.0.1';
const CONTROL_PLANE_PORT = Number(process.env.CONTROL_PLANE_PORT || 8000);
const rawBackendPort = Number(process.env.TASKFORGE_BACKEND_PORT || 8088);
const BACKEND_PORT =
  rawBackendPort === CONTROL_PLANE_PORT || rawBackendPort === PORT
    ? 8088
    : rawBackendPort;

const ROOT_DIR = process.cwd();
const BACKEND_DIR = path.resolve(ROOT_DIR, 'backend');
const BOOTSTRAP_SCRIPT = path.resolve(ROOT_DIR, 'scripts', 'bootstrap_backend.sh');

let backendProcess: ChildProcess | null = null;
let bootstrapping = false;
let shuttingDown = false;

function resolvePythonExecutable(): string | null {
  const venvPython = path.resolve(BACKEND_DIR, '.venv', 'bin', 'python');
  if (fs.existsSync(venvPython)) {
    return venvPython;
  }
  return null;
}

function startPythonBackend(): void {
  if (shuttingDown || backendProcess || bootstrapping) return;

  const pythonBin = resolvePythonExecutable();
  if (!pythonBin) {
    bootstrapping = true;
    console.log('[fastapi] backend/.venv not found; running scripts/bootstrap_backend.sh...');
    const boot = spawn('bash', [BOOTSTRAP_SCRIPT], {
      cwd: ROOT_DIR,
      env: process.env,
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    boot.stdout?.on('data', (c: Buffer) => process.stdout.write(c.toString()));
    boot.stderr?.on('data', (c: Buffer) => process.stderr.write(c.toString()));
    boot.on('exit', (code) => {
      bootstrapping = false;
      if (code === 0 && !shuttingDown) {
        startPythonBackend();
      } else {
        console.error(`[fastapi] bootstrap exited with code=${code}`);
        if (!shuttingDown) {
          setTimeout(() => startPythonBackend(), 5000);
        }
      }
    });
    return;
  }

  const extraPath = [
    path.resolve(BACKEND_DIR, '.venv', 'bin'),
    '/root/.local/bin',
    process.env.PATH || '',
  ]
    .filter(Boolean)
    .join(':');

  backendProcess = spawn(
    pythonBin,
    [
      '-m',
      'uvicorn',
      'app.main:app',
      '--host',
      BACKEND_HOST,
      '--port',
      String(BACKEND_PORT),
    ],
    {
      cwd: BACKEND_DIR,
      env: {
        ...process.env,
        PATH: extraPath,
        PYTHONUNBUFFERED: '1',
      },
      stdio: ['ignore', 'pipe', 'pipe'],
    },
  );

  backendProcess.stdout?.on('data', (chunk: Buffer) => {
    process.stdout.write(`[fastapi] ${chunk.toString()}`);
  });
  backendProcess.stderr?.on('data', (chunk: Buffer) => {
    process.stderr.write(`[fastapi] ${chunk.toString()}`);
  });
  backendProcess.on('exit', (code, signal) => {
    console.error(`[fastapi] exited with code=${code} signal=${signal}`);
    backendProcess = null;
    if (!shuttingDown) {
      setTimeout(() => startPythonBackend(), 1500);
    }
  });
}

function proxyApiRequest(req: express.Request, res: express.Response): void {
  if (bootstrapping) {
    res.status(503).json({
      detail: 'Python backend environment is bootstrapping; retry in a few seconds.',
    });
    return;
  }

  const headers: Record<string, string | string[]> = {};
  for (const [k, v] of Object.entries(req.headers)) {
    if (v !== undefined && k.toLowerCase() !== 'host') {
      headers[k] = v;
    }
  }

  const proxyReq = http.request(
    {
      hostname: BACKEND_HOST,
      port: BACKEND_PORT,
      path: req.originalUrl,
      method: req.method,
      headers,
      timeout: 300000,
    },
    (proxyRes) => {
      res.status(proxyRes.statusCode || 502);
      for (const [k, v] of Object.entries(proxyRes.headers)) {
        if (v !== undefined) {
          res.setHeader(k, v);
        }
      }
      proxyRes.pipe(res);
    },
  );

  proxyReq.on('error', (err) => {
    if (!res.headersSent) {
      res.status(503).json({
        detail: `FastAPI backend starting or unavailable: ${err.message}`,
      });
    }
  });

  req.pipe(proxyReq);
}

async function main(): Promise<void> {
  const app = express();
  app.use('/api', proxyApiRequest);

  if (process.env.NODE_ENV === 'production') {
    const distDir = path.resolve(ROOT_DIR, 'dist');
    app.use(express.static(distDir));
    app.get('/{*splat}', (_req, res) => {
      res.sendFile(path.join(distDir, 'index.html'));
    });
  } else {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: {
        middlewareMode: true,
        hmr: process.env.DISABLE_HMR !== 'true',
      },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  }

  const server = app.listen(PORT, '0.0.0.0', () => {
    console.log(
      `ZOD TASKFORGE AI server listening on http://0.0.0.0:${PORT} (FastAPI target :${BACKEND_PORT})`,
    );
    startPythonBackend();
  });

  const shutdown = () => {
    shuttingDown = true;
    server.close();
    if (backendProcess && !backendProcess.killed) {
      backendProcess.kill('SIGTERM');
    }
    process.exit(0);
  };
  process.on('SIGINT', shutdown);
  process.on('SIGTERM', shutdown);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
