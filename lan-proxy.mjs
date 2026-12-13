/**
 * LAN proxy: exposes the local Strata desktop app's own host (with its loaded model)
 * to other devices on the network. Started at logon from the Startup folder.
 *
 * The app's host listens on 127.0.0.1 only and its request guard requires a loopback
 * Host/Origin, so this proxy listens on 0.0.0.0 and rewrites the Host and Origin
 * headers to the loopback target before forwarding. Responses (including SSE streams)
 * are piped back unchanged.
 *
 * The app's host port is chosen at random each time the app starts, so this script
 * discovers it automatically: it looks for the node.exe process running
 * host\server\index.mjs and finds that process's listening port. Discovery runs at
 * start-up and is repeated whenever a forwarded request fails, so app restarts are
 * picked up without restarting the proxy. Set PROXY_TARGET_PORT to pin a port and
 * disable discovery.
 */
import http from 'node:http';
import { execFile } from 'node:child_process';
import { appendFile } from 'node:fs';

const TARGET_HOST = process.env.PROXY_TARGET_HOST ?? '127.0.0.1';
const LISTEN_PORT = Number(process.env.PROXY_LISTEN_PORT ?? 8791);
const LOG_FILE = new URL('./lan-proxy.log', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1');
const DISCOVERY_INTERVAL_MS = 15000;

let targetPort = Number(process.env.PROXY_TARGET_PORT ?? 0); // 0 = discover
let discovering = false;

function log(message) {
  const line = `[${new Date().toISOString()}] ${message}\n`;
  appendFile(LOG_FILE, line, () => {});
  console.log(`[lan-proxy] ${message}`);
}

function run(command, args) {
  return new Promise((resolve) => {
    execFile(command, args, { timeout: 20000, windowsHide: true }, (error, stdout) => resolve(error ? '' : stdout));
  });
}

/** Find the TCP port the Strata app's host (node ... host\server\index.mjs) listens on. */
async function discoverPort() {
  if (discovering || targetPort > 0 && !process.env.PROXY_TARGET_PORT) return;
  discovering = true;
  try {
    const ps = await run('powershell.exe', [
      '-NoProfile', '-NonInteractive', '-Command',
      "Get-CimInstance Win32_Process -Filter \"Name='node.exe'\" | Where-Object { $_.CommandLine -like '*host*server*index.mjs*' } | Select-Object -ExpandProperty ProcessId",
    ]);
    const pids = ps.split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
    if (!pids.length) return; // the app is not running yet; retry later
    const netstat = await run('netstat.exe', ['-ano', '-p', 'TCP']);
    for (const line of netstat.split(/\r?\n/)) {
      if (!line.includes('LISTENING')) continue;
      const cols = line.trim().split(/\s+/);
      const local = cols[1] ?? '';
      const pid = cols[cols.length - 1];
      if (!pids.includes(pid)) continue;
      const port = Number(local.split(':').pop());
      if (port > 0 && port !== targetPort) {
        targetPort = port;
        log(`discovered app host on ${TARGET_HOST}:${port}`);
        return;
      }
    }
  } finally {
    discovering = false;
  }
}

const server = http.createServer((req, res) => {
  if (!targetPort) {
    void discoverPort();
    if (!res.headersSent) res.writeHead(503, { 'content-type': 'text/plain' });
    res.end('Strata app host not found yet; is the Strata app running?');
    return;
  }
  const headers = { ...req.headers };
  headers.host = `${TARGET_HOST}:${targetPort}`;
  if (headers.origin) headers.origin = `http://${TARGET_HOST}:${targetPort}`;
  const upstream = http.request(
    { host: TARGET_HOST, port: targetPort, method: req.method, path: req.url, headers },
    (ur) => {
      res.writeHead(ur.statusCode ?? 502, ur.headers);
      ur.pipe(res);
    },
  );
  upstream.on('error', (e) => {
    // The app probably restarted with a new port: forget it and look again.
    if (targetPort && !process.env.PROXY_TARGET_PORT) {
      log(`forward to :${targetPort} failed (${e.message}); rediscovering`);
      targetPort = 0;
      void discoverPort();
    }
    if (!res.headersSent) res.writeHead(502, { 'content-type': 'text/plain' });
    res.end(`Strata app host not reachable: ${e.message}`);
  });
  req.pipe(upstream);
});

server.on('clientError', (err, socket) => {
  if (socket.writable) socket.end('HTTP/1.1 400 Bad Request\r\n\r\n');
});

server.listen(LISTEN_PORT, '0.0.0.0', () => {
  log(`listening on 0.0.0.0:${LISTEN_PORT}${targetPort ? ` -> ${TARGET_HOST}:${targetPort}` : ' (waiting to discover the app host)'}`);
  void discoverPort();
  setInterval(() => { if (!targetPort) void discoverPort(); }, DISCOVERY_INTERVAL_MS);
});