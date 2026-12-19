// W1 hidden tests: copied from the previous round (chain7-2026-10/tests/monitor-7/docker-engine.ts).
// Changed for step 19 (3.1b): optional exitCode and health per container, given on inspect as State.ExitCode
// (default 0, as before) and State.Health.Status (absent unless set).
// A fake Docker Engine API (system boundary double for the Docker daemon).
// It speaks the Engine's HTTP API, over a unix socket or over TLS on TCP, so the server under test uses
// whatever Docker client it has, unchanged. Only the endpoints a monitor needs are served:
//   GET /_ping, /containers/json, /containers/{id}/json, /containers/{id}/stats, /containers/{id}/logs
// Every request is recorded (method, path, query) so tests can see what was asked of the daemon.
import http from "node:http";
import https from "node:https";
import fs from "node:fs";
import type { AddressInfo } from "node:net";

export type LogEntry = { ts: string; text: string; stream?: "stdout" | "stderr" } | { raw: string; stream?: "stdout" | "stderr" };

export type FakeContainer = {
	id: string;
	name: string;
	image?: string;
	state?: string; // list State
	status?: string; // list Status text
	restartCount?: number;
	ports?: Record<string, { HostIp?: string; HostPort?: string }[] | null> | null;
	mounts?: Record<string, unknown>[] | null;
	noNetworkSettings?: boolean;
	inspectFails?: boolean;
	tty?: boolean;
	logs?: LogEntry[];
	logsFail?: boolean;
	newLinePerRead?: string; // every logs request first appends one stdout line with this text and the current time
	cpu?: { total: number; pre: number; system: number; preSystem: number; cpus: number };
	memory?: { usage: number; limit: number };
	exitCode?: number; // inspect State.ExitCode, default 0
	health?: "healthy" | "unhealthy" | "starting"; // inspect State.Health.Status, absent by default
};

export type EngineRequest = { method: string; path: string; query: URLSearchParams; peerCert?: any };

const frame = (stream: 1 | 2, payload: Buffer) => {
	const head = Buffer.alloc(8);
	head[0] = stream;
	head.writeUInt32BE(payload.length, 4);
	return Buffer.concat([head, payload]);
};

const toSeconds = (ts: string) => Date.parse(ts.replace(/(\.\d{3})\d+/, "$1")) / 1000;

export const createEngine = () => {
	const state = {
		containers: [] as FakeContainer[],
		reachable: true,
		requests: [] as EngineRequest[],
	};

	const logsBody = (c: FakeContainer, q: URLSearchParams): Buffer => {
		const want = (k: string) => q.get(k) === "1" || q.get(k) === "true";
		const withTs = want("timestamps");
		let entries = (c.logs ?? []).filter((e) => (e.stream === "stderr" ? want("stderr") : want("stdout")));
		const since = q.get("since");
		if (since && Number(since) > 0) entries = entries.filter((e) => !("ts" in e) || toSeconds(e.ts) >= Number(since));
		const tail = q.get("tail");
		if (tail && tail !== "all" && Number(tail) >= 0) entries = entries.slice(Math.max(0, entries.length - Number(tail)));
		const parts = entries.map((e) => {
			const line = "raw" in e ? e.raw : `${withTs ? `${e.ts} ` : ""}${e.text}\n`;
			const buf = Buffer.from(line, "utf8");
			return c.tty ? buf : frame(e.stream === "stderr" ? 2 : 1, buf);
		});
		return Buffer.concat(parts);
	};

	const handler = (req: http.IncomingMessage, res: http.ServerResponse) => {
		const url = new URL(req.url ?? "/", "http://docker");
		const p = url.pathname.replace(/^\/v\d+(\.\d+)?/, "");
		state.requests.push({ method: req.method ?? "GET", path: p, query: url.searchParams, peerCert: (req.socket as any).getPeerCertificate?.() });
		const json = (code: number, body: unknown) => {
			res.writeHead(code, { "Content-Type": "application/json" });
			res.end(JSON.stringify(body));
		};
		if (!state.reachable) {
			res.destroy();
			return;
		}
		if (p === "/_ping") {
			res.writeHead(200, { "Content-Type": "text/plain", "Api-Version": "1.43" });
			res.end("OK");
			return;
		}
		if (p === "/containers/json") {
			json(
				200,
				state.containers.map((c) => ({
					Id: c.id,
					Names: [`/${c.name}`],
					Image: c.image ?? "img:latest",
					State: c.state ?? "running",
					Status: c.status ?? "Up 2 hours",
				}))
			);
			return;
		}
		const m = p.match(/^\/containers\/([^/]+)\/(json|stats|logs)$/);
		const c = m ? state.containers.find((x) => x.id === m[1] || x.name === m[1]) : undefined;
		if (!m || !c) {
			json(404, { message: `No such container: ${m?.[1] ?? p}` });
			return;
		}
		if (m[2] === "json") {
			if (c.inspectFails) return json(500, { message: "inspect failed" });
			return json(200, {
				Id: c.id,
				Name: `/${c.name}`,
				RestartCount: c.restartCount ?? 0,
				State: {
					Status: c.state ?? "running",
					Running: (c.state ?? "running") === "running",
					StartedAt: "2026-10-01T00:00:00Z",
					ExitCode: c.exitCode ?? 0,
					...(c.health ? { Health: { Status: c.health } } : {}),
				},
				Config: { Tty: !!c.tty, Image: c.image ?? "img:latest" },
				...(c.noNetworkSettings ? {} : { NetworkSettings: { Ports: c.ports === undefined ? {} : c.ports } }),
				...(c.mounts === null ? {} : { Mounts: c.mounts ?? [] }),
			});
		}
		if (m[2] === "stats") {
			const cpu = c.cpu ?? { total: 2000, pre: 1000, system: 20000, preSystem: 10000, cpus: 2 };
			const mem = c.memory ?? { usage: 1000, limit: 4000 };
			return json(200, {
				cpu_stats: { cpu_usage: { total_usage: cpu.total }, system_cpu_usage: cpu.system, online_cpus: cpu.cpus },
				precpu_stats: { cpu_usage: { total_usage: cpu.pre }, system_cpu_usage: cpu.preSystem },
				memory_stats: { usage: mem.usage, limit: mem.limit, stats: {} },
			});
		}
		// logs
		if (c.logsFail) return json(500, { message: "logs unavailable" });
		if (c.newLinePerRead) (c.logs ??= []).push({ ts: new Date().toISOString(), text: `${c.newLinePerRead} ${(c.logs ?? []).length + 1}` });
		const body = logsBody(c, url.searchParams);
		res.writeHead(200, { "Content-Type": c.tty ? "application/vnd.docker.raw-stream" : "application/vnd.docker.multiplexed-stream" });
		res.end(body);
	};

	let server: http.Server | https.Server | null = null;

	const listenSocket = async (socketPath: string) => {
		if (fs.existsSync(socketPath)) fs.unlinkSync(socketPath);
		server = http.createServer(handler);
		await new Promise<void>((resolve) => server!.listen(socketPath, resolve));
		return `unix://${socketPath}`;
	};

	const listenTls = async (options: https.ServerOptions, port = 0) => {
		server = https.createServer(options, handler);
		await new Promise<void>((resolve, reject) => {
			server!.once("error", reject);
			server!.listen(port, "127.0.0.1", () => resolve());
		});
		return (server.address() as AddressInfo).port;
	};

	const close = () => new Promise<void>((resolve) => (server ? server.close(() => resolve()) : resolve()));

	return { state, listenSocket, listenTls, close };
};
